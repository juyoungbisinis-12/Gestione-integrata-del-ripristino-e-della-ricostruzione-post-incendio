"""[S-04] 1단계: 피해 조사 및 계획 (UI 설계: ui설계/stitch_/code4.html)."""

from __future__ import annotations

import hashlib
from typing import Any, Final

import pandas as pd
import streamlit as st

from app.core.auth import get_expert_signature, is_authenticated
from app.core.data_loader import SOURCE_USER, format_duration
from app.core.database import get_survey, recommend_restoration_strategy, upsert_survey
from app.core.device import columns as device_columns
from app.core.navigation import navigate_to
from app.core.stage_common import fmt_dt, render_auth_gate, require_event

BURN_TYPES: Final[tuple[str, ...]] = ("수관화", "지표화", "지중화")
FOREST_TYPES: Final[tuple[str, ...]] = (
    "소나무 단순림 (수관화 취약 · 인공조림 권고)",
    "참나무류 활엽수림 (맹아갱신 자연복원 가능)",
    "침활 혼효림 (자연·인공 병행 권고)",
)
SEVERITY_GRADES: Final[tuple[str, ...]] = (
    "심(Severe) — 수목 고사율 70% 이상",
    "중(Moderate) — 수목 고사율 30~70%",
    "경(Light) — 수목 고사율 30% 미만",
)
LANDSLIDE_RISKS: Final[tuple[str, ...]] = (
    "1등급 (즉시 응급 사방 필요)",
    "2등급 (우기 전 보강 필요)",
    "3등급 (자연 안정화 관찰)",
)
SAVED_FLASH_KEY: Final[str] = "s04_saved_flash"
AREA_TOL: Final[float] = 1e-6


FIELD_LABELS: Final[dict[str, str]] = {
    "cause_supplement": "발생원인 보완",
    "emergency_area_ha": "응급 복구 면적",
    "permanent_area_ha": "항구 복구 면적",
    "national_forest_ha": "국유림 면적",
    "public_forest_ha": "공유림 면적",
    "private_forest_ha": "사유림 면적",
    "burn_types": "연소 유형",
    "forest_type": "피해 임상",
    "severity_grade": "피해 강도",
    "landslide_risk": "산사태 위험도",
}


def changed_fields(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    """기준값(저장값 또는 빈 기본값) 대비 새로 입력·변경된 항목 라벨 목록 (부분 저장 판단용)."""
    changed: list[str] = []
    for field, label in FIELD_LABELS.items():
        cur, base = current.get(field), baseline.get(field)
        if isinstance(cur, float) or isinstance(base, float):
            if abs(float(cur or 0.0) - float(base or 0.0)) > AREA_TOL:
                changed.append(label)
        elif field == "burn_types":
            if sorted(cur or []) != sorted(base or []):
                changed.append(label)
        elif (cur or "").strip() != (base or "").strip():
            changed.append(label)
    return changed


def validate_survey(
    total_ha: float,
    emergency_ha: float,
    permanent_ha: float,
    national_ha: float,
    public_ha: float,
    private_ha: float,
) -> list[str]:
    """1단계 정합성 검증(입력된 값에 한해 적용). 필수 항목 검사는 하지 않는다(부분 저장 허용)."""
    errors: list[str] = []
    if min(emergency_ha, permanent_ha, national_ha, public_ha, private_ha) < 0:
        errors.append("면적은 0 이상이어야 합니다.")
    if emergency_ha + permanent_ha > total_ha + AREA_TOL:
        errors.append(
            f"응급({emergency_ha:,.2f}) + 항구({permanent_ha:,.2f}) = {emergency_ha + permanent_ha:,.2f} ha가 "
            f"총 피해 면적 {total_ha:,.2f} ha를 초과합니다."
        )
    owner_sum = national_ha + public_ha + private_ha
    if owner_sum > total_ha + AREA_TOL:
        errors.append(f"국·공·사유림 면적 합계 {owner_sum:,.2f} ha가 총 피해 면적 {total_ha:,.2f} ha를 초과합니다.")
    return errors


def _index_of(options: tuple[str, ...], value: str | None) -> int | None:
    return options.index(value) if value in options else None


def _default_cause(ev: pd.Series) -> str:
    return f"{ev['place_office']} · {ev['cause_display']}"


def _vk(base: str, value: str) -> str:
    """읽기 전용 표시 칸의 키에 값 해시를 붙여, 정보 정정 후 같은 세션에서도 새 값이 보이게 한다."""
    return f"{base}_{hashlib.md5(value.encode('utf-8')).hexdigest()[:6]}"


def _render_fire_info(ev: pd.Series, saved: dict[str, Any] | None, key: str, locked: bool) -> str:
    with st.container(border=True):
        is_user = ev.get("source") == SOURCE_USER
        st.markdown(
            "**🔥 1. 산불 발생 정보** "
            + (
                f'<span class="wf-badge wf-badge-accent">전문가 등록 · {ev.get("registered_by", "")}</span>'
                if is_user
                else '<span class="wf-badge wf-badge-neutral">공공데이터 자동 제공</span>'
            )
            + (
                ' <span class="wf-badge wf-badge-neutral">✏️ 정보 정정됨</span>'
                if ev.get("corrected_fields")
                else ""
            ),
            unsafe_allow_html=True,
        )
        c1, c2 = device_columns(2)
        occ_txt = fmt_dt(ev["occur_datetime"])
        c1.text_input("발생일시 (KST · 자동 연동)", value=occ_txt, disabled=True, key=_vk(f"{key}_occ", occ_txt))
        if pd.notna(ev["data_error_flag"]):
            c2.text_input(
                "진화종료일시 (KST · 자동 연동)", value="원본 시각 오류 (산정 제외)", disabled=True,
                key=_vk(f"{key}_ext", "error"),
            )
            c2.markdown(
                f'<span class="wf-badge wf-badge-accent">⚠ 데이터 오류: {ev["data_error_flag"]}</span>',
                unsafe_allow_html=True,
            )
        else:
            ext_txt = fmt_dt(ev["extinguish_datetime"])
            c2.text_input(
                "진화종료일시 (KST · 자동 연동)", value=ext_txt, disabled=True, key=_vk(f"{key}_ext", ext_txt)
            )
        c3, c4 = device_columns(2)
        c3.text_input(
            "발생장소 (전문가 등록)" if is_user else "발생장소 (산림청 CSV 제공)",
            value=ev["place_full"], disabled=True, key=_vk(f"{key}_place", str(ev["place_full"])),
        )
        default_cause = (saved or {}).get("cause_supplement") or _default_cause(ev)
        cause = c4.text_input(
            "관할 관서 및 발생원인 (전문가 보완 가능)", value=default_cause,
            placeholder="세부 원인 보완 입력", disabled=locked, key=f"{key}_cause",
        )
        st.caption("발생 정보가 사실과 다르면 근거 자료와 함께 정정할 수 있습니다 (기관 인증 필요).")
        if st.button("✏️ 발생 정보 수정 (근거 필요)", key=f"{key}_edit_event"):
            st.session_state["_reg_mode_set"] = str(ev["event_id"])
            navigate_to("S-08", event_id=str(ev["event_id"]))
            st.rerun()
    return cause


def render(events_df: pd.DataFrame, selected_event: Any = None) -> None:
    """S-04 1단계 피해 조사 및 계획 화면을 렌더링한다."""
    ev = require_event(selected_event)
    if ev is None:
        return

    authed = render_auth_gate("s04")
    locked = not authed
    event_id = str(ev["event_id"])
    key = f"s04_{event_id}"
    saved = get_survey(event_id)
    total = round(float(ev["damage_area_ha"]), 2)

    if saved:
        st.caption(f"💾 저장된 조사 기록 · 최종 수정 {saved['updated_at']} · {saved['updated_by'] or '-'}")

    left, right = device_columns([1.75, 1])  # 모바일: 요약·저장 칸은 입력 칸 아래 (PRD 17.4절)
    with left:
        cause = _render_fire_info(ev, saved, key, locked)

        with st.container(border=True):
            st.markdown(
                '**📐 2. 피해 면적 상세** <span class="wf-badge wf-badge-neutral">총 면적 제공 · 세부 면적 전문가 입력</span>',
                unsafe_allow_html=True,
            )
            s = saved or {}
            num = dict(min_value=0.0, step=1.0, format="%.2f", disabled=locked)
            st.number_input("총 피해 면적 (ha · CSV 제공)", value=total, disabled=True, format="%.2f", key=f"{key}_total")
            a1, a2 = device_columns(2)
            emergency = a1.number_input("응급 복구 필요 면적 (ha)", value=float(s.get("emergency_area_ha", 0.0)), key=f"{key}_emg", **num)
            permanent = a2.number_input("항구 복구 대상 면적 (ha)", value=float(s.get("permanent_area_ha", 0.0)), key=f"{key}_perm", **num)
            o1, o2, o3 = device_columns(3)
            national = o1.number_input("국유림 면적 (ha)", value=float(s.get("national_forest_ha", 0.0)), key=f"{key}_nat", **num)
            public = o2.number_input("공유림 면적 (ha)", value=float(s.get("public_forest_ha", 0.0)), key=f"{key}_pub", **num)
            private = o3.number_input("사유림 면적 (ha)", value=float(s.get("private_forest_ha", 0.0)), key=f"{key}_pri", **num)
            if emergency + permanent > total + AREA_TOL:
                st.error(f"⚠ 응급 + 항구 복구 면적({emergency + permanent:,.2f} ha)이 총 피해 면적({total:,.2f} ha)을 초과합니다.")

        with st.container(border=True):
            st.markdown(
                '**🧭 3. 피해 유형 및 강도 판정 (전문가 입력)** <span class="wf-badge wf-badge-accent">공공데이터 미제공 · 현장 조사 필수</span>',
                unsafe_allow_html=True,
            )
            saved_burns = set(s.get("burn_types", []))
            st.markdown("산불 연소 유형 (복수 선택)")
            bcols = device_columns(len(BURN_TYPES), mobile=2)  # 모바일: 체크박스 2열
            burns = [
                b for b, col in zip(BURN_TYPES, bcols)
                if col.checkbox(b, value=b in saved_burns, disabled=locked, key=f"{key}_burn_{b}")
            ]
            forest = st.selectbox(
                "주요 피해 임상", FOREST_TYPES, index=_index_of(FOREST_TYPES, s.get("forest_type")),
                placeholder="임상 유형을 선택하세요", disabled=locked, key=f"{key}_forest",
            )
            g1, g2 = device_columns(2)
            severity = g1.selectbox(
                "피해 강도 등급", SEVERITY_GRADES, index=_index_of(SEVERITY_GRADES, s.get("severity_grade")),
                placeholder="피해 강도를 선택하세요", disabled=locked, key=f"{key}_sev",
            )
            landslide = g2.selectbox(
                "산사태 및 토사유출 위험도", LANDSLIDE_RISKS, index=_index_of(LANDSLIDE_RISKS, s.get("landslide_risk")),
                placeholder="위험 등급을 선택하세요", disabled=locked, key=f"{key}_risk",
            )

    with right:
        with st.container(border=True):
            st.markdown("**조사 요약 및 복원·복구 방향**")
            st.caption("입력된 피해 유형 기반 전문가 권고안")
            st.markdown(
                f'<div class="wf-kpi-sub">진화 소요 시간</div>'
                f'<div class="wf-mono" style="font-weight:600;">{format_duration(ev["suppression_minutes"], "미입력 (전문가 등록 사건)" if ev.get("source") == SOURCE_USER else "산정 불가(원본 시각 오류)")}</div>'
                f'<div class="wf-kpi-sub" style="margin-top:0.5rem;">피해 규모 분류</div>'
                f'<div style="font-weight:600;">{"대형 산불 (100ha↑)" if bool(ev["is_large_fire"]) else "중·소형 산불 (100ha 미만)"}</div>',
                unsafe_allow_html=True,
            )
            st.divider()
            if forest and severity and landslide:
                strategy, note = recommend_restoration_strategy(forest, severity, landslide)
                st.markdown('<div class="wf-kpi-sub">권장 복원·복구 전략</div>', unsafe_allow_html=True)
                st.success(f"**{strategy}**")
                st.caption(note)
            else:
                st.caption("임상·피해 강도·산사태 위험도를 모두 선택하면 권장 복원·복구 전략이 표시됩니다.")

        with st.container(border=True):
            if st.button("💾 피해 조사 및 계획 저장", key=f"{key}_save", type="primary", width="stretch", disabled=locked):
                if not is_authenticated():  # 서버측 이중 차단
                    st.error("기관 인증이 필요합니다. 저장이 차단되었습니다.")
                else:
                    current = {
                        "cause_supplement": cause, "emergency_area_ha": emergency, "permanent_area_ha": permanent,
                        "national_forest_ha": national, "public_forest_ha": public, "private_forest_ha": private,
                        "burn_types": burns, "forest_type": forest or "", "severity_grade": severity or "",
                        "landslide_risk": landslide or "",
                    }
                    baseline = saved or {"cause_supplement": _default_cause(ev)}
                    changes = changed_fields(current, baseline)
                    errors = validate_survey(total, emergency, permanent, national, public, private)
                    if not changes:
                        st.info("새로 입력하거나 변경한 항목이 없습니다. 한 항목 이상 입력한 뒤 저장해 주세요.")
                    elif errors:
                        st.error("저장할 수 없습니다.\n\n" + "\n".join(f"- {e}" for e in errors))
                    else:
                        upsert_survey(event_id=event_id, updated_by=get_expert_signature(), **current)
                        st.session_state[SAVED_FLASH_KEY] = (event_id, changes)
                        st.rerun()
            if locked:
                st.caption("🔒 기관 인증 후 저장할 수 있습니다.")
            else:
                st.caption("입력한 항목만 저장됩니다. 비워 둔 항목은 나중에 이어서 입력할 수 있습니다.")

            flash = st.session_state.get(SAVED_FLASH_KEY)
            if flash and flash[0] == event_id:
                st.success(f"✅ 피해 조사 및 계획 데이터가 저장되었습니다. (저장 항목: {', '.join(flash[1])})")
            if saved:
                if st.button("2단계: 복원 실행 계획으로 이동 →", key=f"{key}_next", width="stretch"):
                    st.session_state.pop(SAVED_FLASH_KEY, None)
                    navigate_to("S-05", event_id=event_id)
                    st.rerun()
