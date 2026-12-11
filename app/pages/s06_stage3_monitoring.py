"""[S-06] 3단계: 사후 관리 및 생태 모니터링 (UI 설계: ui설계/stitch_/code7.html)."""

from __future__ import annotations

from datetime import date
from typing import Any, Final

import pandas as pd
import streamlit as st

from app.core.auth import get_current_expert, is_authenticated
from app.core.database import add_monitoring, get_executions, get_monitorings
from app.core.device import columns as device_columns
from app.core.stage_common import render_auth_gate, require_event

VEGETATION_GRADES: Final[dict[str, str]] = {
    "양호": "양호 (활착률 85%↑)",
    "보통": "보통 (일부 보식 필요)",
    "불량": "불량 (재조림 권고)",
}
SOIL_STATUSES: Final[dict[str, str]] = {
    "안정": "안정 (유실 징후 없음)",
    "주의": "주의 (표면 세굴 관찰)",
    "위험": "위험 (사방 보수 필요)",
}
SAVED_FLASH_KEY: Final[str] = "s06_saved_flash"


def validate_monitoring(
    completion_date: date | None,
    inspection_date: date | None,
    vegetation_grade: str | None,
    survival_rate_pct: float | None,
    soil_status: str | None,
    inspector: str,
    note: str,
) -> list[str]:
    """3단계 정합성 검증(입력된 값에 한해 적용): 점검 일자 >= 복원 완료일, 활착률 0~100%.

    필수 항목 검사는 하지 않는다(부분 저장 허용).
    """
    errors: list[str] = []
    if completion_date and inspection_date and inspection_date < completion_date:
        errors.append(
            f"점검 일자({inspection_date.isoformat()})가 복원 완료일({completion_date.isoformat()})보다 빠릅니다. "
            "점검 일자는 복원 완료일 이후여야 합니다."
        )
    if survival_rate_pct is not None and not 0.0 <= float(survival_rate_pct) <= 100.0:
        errors.append("식생 활착률은 0~100% 범위로 입력해 주세요.")
    return errors


def new_info_fields(
    completion_date: date | None,
    default_completion: date | None,
    inspection_date: date | None,
    vegetation_grade: str | None,
    survival_rate_pct: float | None,
    soil_status: str | None,
    note: str,
) -> list[str]:
    """새로 입력된 항목 라벨 목록. 자동 기입되는 점검자·직전 완료일은 새 정보로 보지 않는다."""
    fields: list[str] = []
    if completion_date is not None and completion_date != default_completion:
        fields.append("복원 완료일")
    if inspection_date is not None:
        fields.append("점검 일자")
    if vegetation_grade:
        fields.append("식생 생육 상태")
    if survival_rate_pct is not None:
        fields.append("활착률")
    if soil_status:
        fields.append("토양 유실 상태")
    if note.strip():
        fields.append("점검 소견")
    return fields


def latest_value(logs: list[dict[str, Any]], field: str) -> tuple[Any, dict[str, Any] | None]:
    """최신순 로그에서 해당 항목이 입력된 가장 최근 값과 그 기록을 반환한다."""
    for row in logs:
        v = row.get(field)
        if v is not None and v != "":
            return v, row
    return None, None


def _summary_card(col: Any, title: str, value: str, sub: str, badge: str) -> None:
    col.markdown(
        f'<div class="wf-card"><div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span class="wf-kpi-title">{title}</span>{badge}</div>'
        f'<div class="wf-kpi-value" style="font-size:1.35rem;">{value}</div>'
        f'<div class="wf-kpi-sub">{sub}</div></div>',
        unsafe_allow_html=True,
    )


def _render_summary(ev: pd.Series, logs: list[dict[str, Any]]) -> None:
    """요약 카드: 항목별로 가장 최근에 입력된 값을 표시 (부분 입력 기록 대응)."""
    cols = device_columns(3)  # 모바일: 요약 카드 세로
    wait = '<span class="wf-badge wf-badge-neutral">입력 대기</span>'
    area_sub = f"공공데이터 제공 면적: {float(ev['damage_area_ha']):,.2f} ha ({ev['place_full']})"

    completion, _ = latest_value(logs, "completion_date")
    if completion:
        _summary_card(cols[0], "복원 완료일 (전문가 입력)", completion, area_sub,
                      '<span class="wf-badge wf-badge-success">🟢 사후 관리 중</span>')
    else:
        _summary_card(cols[0], "복원 완료일 (전문가 입력)", "미입력", area_sub,
                      '<span class="wf-badge wf-badge-success">🟢 사후 관리 중</span>' if logs else wait)

    survival, surv_row = latest_value(logs, "survival_rate_pct")
    grade, _ = latest_value(logs, "vegetation_grade")
    veg_badge = (
        f'<span class="wf-badge {"wf-badge-success" if grade == "양호" else "wf-badge-accent"}">{grade}</span>'
        if grade else wait
    )
    if survival is not None:
        when = (surv_row or {}).get("inspection_date") or "일자 미입력"
        _summary_card(cols[1], "식생 생육 상태", f"{float(survival):.1f} %", f"활착률 · 점검 {when}", veg_badge)
    else:
        _summary_card(cols[1], "식생 생육 상태", "— %", "현장 조사 후 아래 폼에 활착률·등급을 입력하세요", veg_badge)

    soil, _ = latest_value(logs, "soil_erosion_status")
    if soil:
        soil_cls = {"안정": "wf-badge-success", "주의": "wf-badge-accent"}.get(soil, "wf-badge-accent")
        _summary_card(cols[2], "토양 유실 상태", SOIL_STATUSES.get(soil, soil),
                      f"토사 유출·사방 상태 · 누적 점검 {len(logs)}건",
                      f'<span class="wf-badge {soil_cls}">{soil}</span>')
    else:
        _summary_card(cols[2], "토양 유실 상태", "—", "우기·태풍 이후 점검 결과를 기록하세요", wait)


def _render_form(ev: pd.Series, logs: list[dict[str, Any]], key: str, locked: bool) -> None:
    event_id = str(ev["event_id"])
    expert = get_current_expert() or {}
    last_completion, _ = latest_value(logs, "completion_date")
    default_completion = date.fromisoformat(last_completion) if last_completion else None
    default_inspector = f"{expert.get('agency', '')} {expert.get('name', '')}".strip()

    with st.container(border=True):
        st.markdown("**사후 관리 데이터 입력 (전문가)**")
        st.caption("공공데이터에 없는 복원 완료일, 식생 생육, 토양 유실 및 점검 소견을 입력합니다.")
        with st.form(f"{key}_form", clear_on_submit=False, border=False):
            c1, c2 = device_columns(2)
            completion = c1.date_input("복원 완료일", value=default_completion, key=f"{key}_comp",
                                       disabled=locked, format="YYYY-MM-DD")
            inspection = c2.date_input("점검 일자", value=None, key=f"{key}_insp",
                                       disabled=locked, format="YYYY-MM-DD")
            c3, c4 = device_columns(2)
            veg = c3.selectbox("식생 생육 상태", list(VEGETATION_GRADES), format_func=VEGETATION_GRADES.get,
                               index=None, placeholder="생육 등급 선택", key=f"{key}_veg", disabled=locked)
            survival = c4.number_input("식생 활착률 (%)", value=None, step=0.1, format="%.1f",
                                       placeholder="예: 87.4", key=f"{key}_surv", disabled=locked)
            c5, c6 = device_columns(2)
            soil = c5.selectbox("토양 유실 상태", list(SOIL_STATUSES), format_func=SOIL_STATUSES.get,
                                index=None, placeholder="토양 상태 선택", key=f"{key}_soil", disabled=locked)
            inspector = c6.text_input("점검자 (소속/성명)", value=default_inspector, placeholder="예: 김태호 연구관",
                                      key=f"{key}_inspector_{expert.get('expert_code', 'anon')}",  # 인증 전환 시 기본값 갱신
                                      disabled=locked)
            note = st.text_area("사후 점검 소견 및 조치사항", key=f"{key}_note", disabled=locked,
                                placeholder="식생 피복도, 맹아 발아 상태, 사방시설 균열 여부 등을 직접 입력하세요.")
            submitted = st.form_submit_button("💾 사후 점검 기록 등록", type="primary", width="stretch", disabled=locked)

        if submitted:
            if not is_authenticated():
                st.error("기관 인증이 필요합니다. 저장이 차단되었습니다.")
                return
            fields = new_info_fields(completion, default_completion, inspection, veg, survival, soil, note)
            errors = validate_monitoring(completion, inspection, veg, survival, soil, inspector, note)
            if not fields:
                st.info("새로 입력한 항목이 없습니다. 점검 일자·생육·활착률·토양 상태·소견 중 한 항목 이상 입력해 주세요.")
                return
            if errors:
                st.error("등록할 수 없습니다.\n\n" + "\n".join(f"- {e}" for e in errors))
                return
            add_monitoring(
                event_id=event_id,
                completion_date=completion.isoformat() if completion else "",
                inspection_date=inspection.isoformat() if inspection else "",
                vegetation_grade=veg or "",
                survival_rate_pct=None if survival is None else float(survival),
                soil_erosion_status=soil or "",
                inspector_name=inspector,
                inspection_note=note,
            )
            # 등록 완료된 입력값을 비워 같은 기록이 중복 등록되지 않게 한다 (완료일·점검자는 유지)
            for suffix in ("_insp", "_veg", "_surv", "_soil", "_note"):
                st.session_state.pop(f"{key}{suffix}", None)
            st.session_state[SAVED_FLASH_KEY] = (event_id, fields)
            st.rerun()
        if locked:
            st.caption("🔒 기관 인증 후 등록할 수 있습니다.")
        else:
            st.caption("입력한 항목만 기록됩니다. 한 항목만 입력해도 점검 기록으로 누적 등록됩니다.")
        flash = st.session_state.get(SAVED_FLASH_KEY)
        if flash and flash[0] == event_id:
            st.success(
                f"✅ 사후 점검 기록이 등록되었습니다. (입력 항목: {', '.join(flash[1])}) "
                "대시보드 사후 관리 지구 수와 지도 마커(복원 완료)에 즉시 반영됩니다."
            )


def _render_log(logs: list[dict[str, Any]]) -> None:
    with st.container(border=True):
        h1, h2 = device_columns([3, 1], mobile="keep", vertical_alignment="center")
        h1.markdown("**누적 사후 점검 기록**")
        h2.markdown(
            f'<div style="text-align:right;"><span class="wf-badge wf-badge-neutral">총 {len(logs)}건 기록됨</span></div>',
            unsafe_allow_html=True,
        )
        if not logs:
            st.caption("등록된 사후 점검 기록이 없습니다. 위 폼에서 복원 완료일·식생·토양 상태를 입력해 주세요.")
            return
        dash = lambda v: v if v else "—"  # noqa: E731 — 미입력 항목 표기
        st.dataframe(
            pd.DataFrame(
                {
                    "점검일": [dash(r["inspection_date"]) for r in logs],
                    "복원 완료일": [dash(r["completion_date"]) for r in logs],
                    "식생 생육": [dash(r["vegetation_grade"]) for r in logs],
                    "활착률(%)": [None if r["survival_rate_pct"] is None else float(r["survival_rate_pct"]) for r in logs],
                    "토양 유실": [dash(r["soil_erosion_status"]) for r in logs],
                    "점검자": [dash(r["inspector_name"]) for r in logs],
                    "점검 소견": [dash(r["inspection_note"]) for r in logs],
                    "등록 시각": [r["created_at"] for r in logs],
                }
            ),
            hide_index=True, width="stretch",
            column_config={"활착률(%)": st.column_config.NumberColumn(format="%.1f")},
        )


def render(events_df: pd.DataFrame, selected_event: Any = None) -> None:
    """S-06 3단계 사후 관리 및 생태 모니터링 화면을 렌더링한다."""
    ev = require_event(selected_event)
    if ev is None:
        return
    authed = render_auth_gate("s06")
    event_id = str(ev["event_id"])
    key = f"s06_{event_id}"
    logs = get_monitorings(event_id)  # 최신순

    if not get_executions(event_id):
        st.caption("ℹ️ 이 사건의 2단계 복원 실행이 아직 등록되지 않았습니다. (점검 등록은 가능하며, 실행 등록을 권장합니다.)")

    _render_summary(ev, logs)
    st.write("")
    _render_form(ev, logs, key, locked=not authed)
    _render_log(logs)
