"""[S-08] 산불 발생 정보 등록·정정 — 인증 전문가 전용 (PRD FR-12·FR-13, 흐름 C·D)."""

from __future__ import annotations

from datetime import date
from typing import Any, Final

import pandas as pd
import streamlit as st

from app.core.data_loader import SIDO_COORDS, SIGUNGU_COORDS, SOURCE_USER
from app.core.database import get_correction_history, get_public_overrides, has_restoration_records, list_user_events
from app.core.event_registry import (
    FIELD_LABELS,
    EventInput,
    NoChangeError,
    correct_event,
    current_fields,
    diff_changes,
    find_duplicates,
    input_from_event,
    register_event,
    remove_event,
    revert_public_event,
    validate_event,
)
from app.core.device import columns as device_columns
from app.core.navigation import navigate_to, set_selected_event_id
from app.core.stage_common import render_auth_gate

NEW_MODE: Final[str] = "__new__"
MODE_SET_KEY: Final[str] = "_reg_mode_set"  # 다른 화면에서 '발생 정보 수정'으로 진입할 때 대상 사건 ID
NONCE_KEY: Final[str] = "reg_nonce"
FORM_KEY: Final[str] = "reg_form_key"
FLASH_KEY: Final[str] = "reg_flash"


def _sigungu_hint(events_df: pd.DataFrame, sido: str) -> str:
    """선택 시·도에서 쓰이는 시·군·구 표기(지도 좌표 매칭용)를 안내한다."""
    if not sido:
        return ""
    known = {sg for (sd, sg) in SIGUNGU_COORDS if sd == sido}
    if "place_sigungu" in events_df:
        top = (
            events_df.loc[(events_df["place_sido"] == sido) & (events_df["place_sigungu"] != ""), "place_sigungu"]
            .value_counts()
            .head(12)
            .index
        )
        known |= set(top)
    return "지도 좌표 매칭 표기 예: " + ", ".join(sorted(known)[:15]) if known else ""


def _render_form(events_df: pd.DataFrame, defaults: EventInput, fk: str) -> EventInput:
    today = date.today()
    sidos = list(SIDO_COORDS)
    causes = sorted(c for c in events_df.get("cause_category", pd.Series(dtype=str)).unique() if c)

    with st.container(border=True):
        st.markdown('**🔥 기본 정보** <span class="wf-badge wf-badge-accent">필수</span>', unsafe_allow_html=True)
        c1, c2, c3 = device_columns([1, 1, 1])
        occur_date = c1.date_input(
            "발생 일자 *", value=defaults.occur_date, min_value=date(2000, 1, 1),
            max_value=date(today.year + 1, 12, 31), format="YYYY-MM-DD", key=f"reg_occur_date_{fk}",
        )
        sido = c2.selectbox(
            "발생장소 시·도 *", sidos,
            index=sidos.index(defaults.place_sido) if defaults.place_sido in sidos else None,
            placeholder="시·도 선택", key=f"reg_sido_{fk}",
        )
        area = c3.number_input(
            "피해면적 합계 (ha) *", min_value=0.0, value=defaults.damage_area_ha, step=0.1, format="%.2f",
            placeholder="예: 12.50", key=f"reg_area_{fk}",
        )

    with st.container(border=True):
        st.markdown('**📍 상세 정보** <span class="wf-badge wf-badge-neutral">선택</span>', unsafe_allow_html=True)
        c1, c2, c3 = device_columns(3)
        occur_time = c1.text_input("발생 시각 (HH:MM)", value=defaults.occur_time, placeholder="14:30", key=f"reg_occur_time_{fk}")
        ext_date = c2.date_input(
            "진화 종료 일자", value=defaults.extinguish_date, min_value=date(2000, 1, 1),
            max_value=date(today.year + 1, 12, 31), format="YYYY-MM-DD", key=f"reg_ext_date_{fk}",
        )
        ext_time = c3.text_input("진화 종료 시각 (HH:MM)", value=defaults.extinguish_time, placeholder="18:05", key=f"reg_ext_time_{fk}")

        c1, c2, c3, c4 = device_columns(4)
        office = c1.text_input("관서", value=defaults.place_office, placeholder="예: 삼척시", key=f"reg_office_{fk}")
        sigungu = c2.text_input("시·군·구", value=defaults.place_sigungu, placeholder="예: 삼척", key=f"reg_sigungu_{fk}")
        eupmyeon = c3.text_input("읍·면", value=defaults.place_eupmyeon, key=f"reg_eupmyeon_{fk}")
        dongri = c4.text_input("동·리", value=defaults.place_dongri, key=f"reg_dongri_{fk}")
        hint = _sigungu_hint(events_df, sido or "")
        if hint:
            st.caption(hint + " (목록에 없으면 시·도 중심 좌표에 표시됩니다)")

        c1, c2, c3 = device_columns(3)
        cause_opts = ["", *causes]
        cause_cat = c1.selectbox(
            "발생원인 구분", cause_opts,
            index=cause_opts.index(defaults.cause_category) if defaults.cause_category in cause_opts else 0,
            format_func=lambda v: v or "(선택 안 함)", key=f"reg_cause_cat_{fk}",
        )
        cause_detail = c2.text_input("세부원인", value=defaults.cause_detail, placeholder="예: 쓰레기 소각", key=f"reg_cause_detail_{fk}")
        cause_etc = c3.text_input("기타 원인", value=defaults.cause_etc, key=f"reg_cause_etc_{fk}")

    return EventInput(
        occur_date=occur_date, place_sido=sido or "", damage_area_ha=area,
        occur_time=occur_time, extinguish_date=ext_date, extinguish_time=ext_time,
        place_office=office, place_sigungu=sigungu, place_eupmyeon=eupmyeon, place_dongri=dongri,
        cause_category=cause_cat, cause_detail=cause_detail, cause_etc=cause_etc,
    )


def _render_duplicates(events_df: pd.DataFrame, data: EventInput, exclude_id: str, fk: str) -> bool:
    """중복 가능 사건이 있으면 경고·목록·확인 체크를 표시하고, 저장 가능 여부를 반환한다."""
    dups = find_duplicates(events_df, data, exclude_id=exclude_id)
    if dups.empty:
        return True
    st.warning(
        f"⚠ **중복 가능성** — 같은 발생 일자·시·도·시·군·구의 사건이 이미 {len(dups)}건 있습니다. "
        "같은 산불이 아닌지 확인해 주세요."
    )
    st.dataframe(
        pd.DataFrame({
            "사건ID": dups["event_id"].to_numpy(),
            "출처": dups["source"].to_numpy(),
            "발생지역": dups["place_full"].to_numpy(),
            "피해면적(ha)": dups["damage_area_ha"].round(2).to_numpy(),
        }),
        hide_index=True, width="stretch",
    )
    return st.checkbox("중복이 아님을 확인했습니다", key=f"reg_dup_ok_{fk}")


def _reset_form(event_id_for_flash: str | None = None, message: str = "") -> None:
    st.session_state[NONCE_KEY] = int(st.session_state.get(NONCE_KEY, 0)) + 1
    if message:
        st.session_state[FLASH_KEY] = {"event_id": event_id_for_flash, "message": message}


def _render_flash() -> None:
    flash = st.session_state.pop(FLASH_KEY, None)
    if not flash:
        return
    st.success(flash["message"])
    if flash.get("event_id"):
        st.session_state["_reg_last_id"] = flash["event_id"]
    last_id = st.session_state.get("_reg_last_id")
    if last_id and st.button("📋 이 사건의 1단계 조사 입력하기 →", key="reg_goto_s04", type="primary"):
        navigate_to("S-04", event_id=last_id)
        st.rerun()


def _render_list(user_events: list[dict[str, Any]]) -> None:
    with st.container(border=True):
        st.markdown(f"**📚 전문가 등록 산불 목록** · {len(user_events):,}건")
        if not user_events:
            st.caption("아직 전문가가 등록한 산불이 없습니다.")
            return
        st.dataframe(
            pd.DataFrame({
                "사건ID": [r["event_id"] for r in user_events],
                "발생일": [f"{r['occur_year']:04d}-{r['occur_month']:02d}-{r['occur_day']:02d}" for r in user_events],
                "발생지역": [" ".join(p for p in (r["place_sido"], r["place_sigungu"], r["place_eupmyeon"], r["place_dongri"]) if p) for r in user_events],
                "피해면적(ha)": [float(r["damage_area_ha"]) for r in user_events],
                "등록자": [r["created_by"] for r in user_events],
                "최종 수정": [r["updated_at"] for r in user_events],
            }),
            hide_index=True, width="stretch",
            column_config={"피해면적(ha)": st.column_config.NumberColumn(format="%.2f")},
        )


def render(events_df: pd.DataFrame, selected_event: Any = None) -> None:
    """S-08 산불 발생 정보 등록 화면을 렌더링한다."""
    if not render_auth_gate("reg"):
        st.info(
            "🔒 산불 발생 정보 등록은 **기관 인증을 받은 사용자만** 할 수 있습니다. "
            "등록된 산불은 인증 없이 `산불 발생 · 복원·복구 현황`에서 확인할 수 있습니다."
        )
        return

    _render_flash()
    user_events = list_user_events()
    user_ids = [r["event_id"] for r in user_events]

    # 작업 대상: 새 등록 / 현재 선택 대상지(공공데이터 포함) 정정 / 전문가 등록 사건 수정
    options: list[str] = [NEW_MODE]
    sel_id = str(selected_event["event_id"]) if selected_event is not None else ""
    if sel_id and sel_id not in user_ids:
        options.append(sel_id)
    options.extend(user_ids)
    if st.session_state.pop("_reg_mode_reset", False):
        st.session_state["reg_mode"] = NEW_MODE
    target = st.session_state.pop(MODE_SET_KEY, None)
    if target in options:
        st.session_state["reg_mode"] = target
    if st.session_state.get("reg_mode") not in options:
        st.session_state["reg_mode"] = NEW_MODE

    by_id = events_df.set_index("event_id", drop=False) if not events_df.empty else events_df

    def _label(v: str) -> str:
        if v == NEW_MODE:
            return "➕ 새 산불 등록"
        place = by_id.loc[v, "place_full"] if v in by_id.index else ""
        kind = "전문가 등록" if v in user_ids else "공공데이터 정정"
        return f"✏️ 수정 ({kind}): {v} {place}"

    mode = st.selectbox("작업 선택", options, format_func=_label, key="reg_mode")
    fk = f"{mode}_{st.session_state.get(NONCE_KEY, 0)}"
    st.session_state[FORM_KEY] = fk

    editing = mode != NEW_MODE
    if editing and mode not in by_id.index:
        st.error(f"사건을 찾을 수 없습니다: {mode}")
        return
    ev = by_id.loc[mode] if editing else None
    is_public = editing and ev.get("source") != SOURCE_USER
    defaults = input_from_event(ev) if editing else EventInput(occur_date=None, place_sido="", damage_area_ha=None)

    if not editing:
        st.caption(
            "공공 통계에 없는 산불을 등록합니다. 사건 ID는 `WF-YYYY-MMDD-U001` 형식으로 발급되며 수정해도 바뀌지 않습니다. "
            "이미 있는 사건의 정보가 사실과 다르면, `산불 발생 · 복원·복구 현황`에서 사건을 선택한 뒤 여기서 `✏️ 수정`을 고르세요."
        )
    elif is_public:
        st.info(
            "📑 **공공데이터 정정** — 별도 자료로 확인된 다른 사실이 있을 때 근거와 함께 수정합니다. "
            "원본 CSV는 바뀌지 않으며, 정정값이 모든 화면에 우선 적용되고 정정 이력이 남습니다."
        )
        if isinstance(ev.get("data_error_flag"), str) and ev.get("data_error_flag"):
            st.caption(
                f"⚠ 원본 진화 종료 일시 오류(`{ev['data_error_flag']}`)로 진화 종료 칸을 비워 두었습니다. "
                "확인된 값이 있으면 입력하세요."
            )
    else:
        st.info("✏️ **전문가 등록 사건 수정** — 수정 근거를 함께 남기면 이력에 기록됩니다. 사건 ID는 바뀌지 않습니다.")

    data = _render_form(events_df, defaults, fk)
    errors = validate_event(data)
    # 수정 시에는 발생 일자·시·도·시·군·구를 바꿨을 때만 중복 확인
    place_changed = not editing or (
        (data.occur_date, data.place_sido.strip(), data.place_sigungu.strip())
        != (defaults.occur_date, defaults.place_sido.strip(), defaults.place_sigungu.strip())
    )
    dup_ok = _render_duplicates(events_df, data, exclude_id=mode if editing else "", fk=fk) if place_changed else True

    if not editing:
        if st.button("🔥 산불 발생 정보 등록", key="reg_submit", type="primary", width="stretch"):
            if errors:
                for e in errors:
                    st.error(e)
            elif not dup_ok:
                st.error("중복 가능성이 있는 사건이 있습니다. '중복이 아님을 확인했습니다'를 체크한 뒤 등록해 주세요.")
            else:
                try:
                    new_id = register_event(data)
                except (PermissionError, ValueError) as exc:
                    st.error(str(exc))
                else:
                    set_selected_event_id(new_id)
                    _reset_form(new_id, f"✅ 산불 발생 정보가 등록되었습니다 — 사건 ID `{new_id}`. `산불 발생 · 복원·복구 현황`에 바로 반영됩니다.")
                    st.rerun()
    else:
        _render_edit_actions(mode, ev, data, defaults, errors, dup_ok, is_public, fk)
        _render_history(mode)

    _render_list(user_events)


def _render_edit_actions(
    mode: str, ev: pd.Series, data: EventInput, defaults: EventInput,
    errors: list[str], dup_ok: bool, is_public: bool, fk: str,
) -> None:
    current = current_fields(ev)
    pending = diff_changes(defaults, data, current) if not errors else {}

    with st.container(border=True):
        st.markdown('**📑 수정 근거** <span class="wf-badge wf-badge-accent">필수</span>', unsafe_allow_html=True)
        c1, c2 = device_columns([1, 1.4])
        evidence_source = c1.text_input(
            "근거 자료 (기관·문서·확인 방법)", placeholder="예: 강원도 산불 피해 최종 집계 보도자료(2026-03-20)",
            key=f"reg_evid_src_{fk}",
        )
        evidence_note = c2.text_area(
            "확인 내용 (선택)", placeholder="예: 현장 GPS 측량 결과 피해면적이 공공 통계보다 2.3 ha 큼",
            height=68, key=f"reg_evid_note_{fk}",
        )
        if pending:
            st.caption(
                "변경 예정: "
                + " · ".join(f"{FIELD_LABELS[k]} `{_fmt(o)}` → `{_fmt(n)}`" for k, (o, n) in pending.items())
            )

    locked = has_restoration_records(mode)
    overrides = get_public_overrides().get(mode, {}) if is_public else {}
    b1, b2 = device_columns([3, 1])
    if b1.button("💾 수정 내용 저장 (근거와 함께 기록)", key="reg_update", type="primary", width="stretch"):
        if errors:
            for e in errors:
                st.error(e)
        elif not dup_ok:
            st.error("중복 가능성이 있는 사건이 있습니다. '중복이 아님을 확인했습니다'를 체크한 뒤 저장해 주세요.")
        else:
            try:
                changes = correct_event(mode, data, defaults, current, evidence_source, evidence_note)
            except NoChangeError as exc:
                st.info(str(exc))
            except (PermissionError, ValueError, KeyError) as exc:
                for line in str(exc).split("\n"):
                    st.error(line)
            else:
                names = ", ".join(FIELD_LABELS[k] for k in changes)
                _reset_form(None, f"✅ `{mode}` 정보가 수정되었습니다 ({names}). 근거와 함께 이력에 기록했습니다.")
                st.rerun()

    if is_public:
        if b2.button("↩️ 원본 값으로", key="reg_revert", disabled=not overrides, width="stretch",
                     help="모든 정정값을 걷어내고 공공데이터 원본 값으로 되돌립니다 (근거 필요)"):
            try:
                fields = revert_public_event(mode, current, evidence_source, evidence_note)
            except NoChangeError as exc:
                st.info(str(exc))
            except (PermissionError, ValueError) as exc:
                for line in str(exc).split("\n"):
                    st.error(line)
            else:
                _reset_form(None, f"↩️ `{mode}` 정정 {len(fields)}개 항목을 공공데이터 원본 값으로 되돌렸습니다.")
                st.rerun()
        if overrides:
            st.caption(f"현재 정정 적용 중: {', '.join(FIELD_LABELS.get(f, f) for f in overrides)}")
        st.caption("공공데이터 사건은 삭제할 수 없습니다 (원본 보호).")
        return

    if b2.button("🗑️ 삭제", key="reg_delete", disabled=locked, width="stretch"):
        try:
            remove_event(mode)
        except (PermissionError, ValueError, KeyError) as exc:
            st.error(str(exc))
        else:
            st.session_state.pop("_reg_last_id", None)
            st.session_state["_reg_mode_reset"] = True  # 위젯 생성 후에는 값 변경 불가 → 다음 실행에서 초기화
            _reset_form(None, f"🗑️ `{mode}` 사건을 삭제했습니다.")
            st.rerun()
    if locked:
        st.caption("이 사건에는 1~3단계 복원·복구 기록이 있어 삭제할 수 없습니다 (수정은 가능).")


def _fmt(value: Any) -> str:
    if value is None or value == "":
        return "(빈 값)"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _render_history(event_id: str) -> None:
    history = get_correction_history(event_id)
    with st.container(border=True):
        st.markdown(f"**🕘 정보 수정 이력** · {len(history):,}건")
        if not history:
            st.caption("아직 수정 이력이 없습니다.")
            return
        st.dataframe(
            pd.DataFrame({
                "수정 시각": [h["corrected_at"] for h in history],
                "구분": ["원본 복귀" if h["is_revert"] else "정정" for h in history],
                "항목": [FIELD_LABELS.get(h["field"], h["field"]) for h in history],
                "이전 값": [_fmt(h["old_value"]) for h in history],
                "새 값": [_fmt(h["new_value"]) for h in history],
                "근거 자료": [h["evidence_source"] for h in history],
                "확인 내용": [h["evidence_note"] for h in history],
                "수정자": [h["corrected_by"] for h in history],
            }),
            hide_index=True, width="stretch",
        )
