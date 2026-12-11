"""[S-05] 2단계: 복원 실행 (UI 설계: ui설계/stitch_/code5.html, code6.html)."""

from __future__ import annotations

from datetime import date
from typing import Any, Final

import pandas as pd
import streamlit as st

from app.core.auth import get_expert_signature, is_authenticated
from app.core.database import (
    get_exec_plan,
    get_executions,
    get_survey,
    replace_executions,
    upsert_exec_plan,
)
from app.core.device import columns as device_columns
from app.core.navigation import navigate_to
from app.core.stage_common import render_auth_gate, require_event

AREA_TOL: Final[float] = 1e-6
SAVED_FLASH_KEY: Final[str] = "s05_saved_flash"

# (대분류, 공법명, 설명, 메모 라벨, 메모 예시) — 공법명은 database.NATURAL/ARTIFICIAL_METHODS와 동일
METHOD_SPECS: Final[dict[str, tuple[tuple[str, str, str, str], ...]]] = {
    "자연복원": (
        ("맹아갱신 (Sprout)", "참나무류 등 활엽수 그루터기에서 발생하는 맹아를 유도해 자연 임분을 형성합니다.",
         "대상 수종 · 구역 메모", "예: 신갈나무·굴참나무 맹아"),
        ("천연하종갱신 (Seeding)", "피해지 내 잔존 모수의 종자 낙하를 통해 자연 발아를 촉진합니다.",
         "모수 수종 · 밀도 메모", "예: 소나무 모수 20본/ha"),
        ("자연천이 유도 (Succession)", "토양 침식 위험이 낮은 완경사 구역을 무간섭 생태 천이 구역으로 보전합니다.",
         "보전 구역 · 경사도 메모", "예: 완경사 15° 미만 보전"),
    ),
    "인공복원": (
        ("인공 조림 (내화수종 식재)", "굴참나무 등 내화성 수종 및 지역 적합 묘목을 직접 식재합니다.",
         "식재 수종 · 규격 메모", "예: 굴참나무 · 상수리나무"),
        ("사방 및 토양안정 공법", "산사태 우려 급경사지에 사방댐, 계간사방, 식생매트를 설치합니다.",
         "주요 시설 · 공종 메모", "예: 산복사방 · 사방댐"),
        ("종자 파종 (항공·인력)", "인력 접근이 어려운 암반·고지대에 초본 및 목본 종자를 파종합니다.",
         "파종 방식 · 종자 메모", "예: 드론 혼합 파종"),
    ),
}


def validate_execution(
    total_ha: float,
    start_date: date | None,
    target_ha: float,
    done_ha: float,
    progress_pct: float,
    methods: list[dict[str, Any]],
) -> list[str]:
    """2단계 정합성 검증(입력된 값에 한해 적용): 세부 공법 면적 합계 <= 목표 복원 면적 <= 총 피해면적.

    시작일·목표 면적·공법 선택 등 필수 항목 검사는 하지 않는다(부분 저장 허용).
    """
    errors: list[str] = []
    if target_ha < 0:
        errors.append("목표 복원 면적은 0 이상이어야 합니다.")
    if target_ha > total_ha + AREA_TOL:
        errors.append(f"목표 복원 면적 {target_ha:,.2f} ha가 총 피해 면적 {total_ha:,.2f} ha를 초과합니다.")
    if not 0 <= progress_pct <= 100:
        errors.append("진행률은 0~100% 범위여야 합니다.")
    if done_ha < 0 or (target_ha > 0 and done_ha > target_ha + AREA_TOL):
        errors.append(f"완료 면적 {done_ha:,.2f} ha는 0 이상, 목표 복원 면적 {target_ha:,.2f} ha 이하여야 합니다.")
    if any(m["allocated_area_ha"] < 0 for m in methods):
        errors.append("공법 배정 면적은 0 이상이어야 합니다.")
    alloc_sum = sum(m["allocated_area_ha"] for m in methods)
    if target_ha > 0 and alloc_sum > target_ha + AREA_TOL:
        errors.append(f"세부 공법 배정 면적 합계 {alloc_sum:,.2f} ha가 목표 복원 면적 {target_ha:,.2f} ha를 초과합니다.")
    elif target_ha <= 0 and alloc_sum > total_ha + AREA_TOL:
        errors.append(f"세부 공법 배정 면적 합계 {alloc_sum:,.2f} ha가 총 피해 면적 {total_ha:,.2f} ha를 초과합니다.")
    return errors


# ---------------------------------------------------------------------------
# 세션 기본값 & 진행률 ↔ 완료 면적 양방향 동기화
# ---------------------------------------------------------------------------
def _baseline(
    key: str,
    saved_rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    survey: dict[str, Any] | None,
) -> dict[str, Any]:
    """위젯 키별 기준값: 저장된 실행 계획/공법 → 없으면 1단계 응급+항구 면적을 목표 기본값으로."""
    first = saved_rows[0] if saved_rows else {}
    if plan is not None:
        start_str, target, pct = plan["start_date"], float(plan["target_area_ha"]), float(plan["progress_pct"])
    else:
        start_str = first.get("start_date", "")
        target = float(first.get("event_target_area_ha", 0.0))
        pct = float(first.get("progress_pct", 0.0))
        if not saved_rows and survey:
            target = round(float(survey["emergency_area_ha"]) + float(survey["permanent_area_ha"]), 2)
    defaults: dict[str, Any] = {
        f"{key}_start": date.fromisoformat(start_str) if start_str else None,
        f"{key}_target": target,
        f"{key}_pct": pct,
        f"{key}_done": round(target * pct / 100.0, 2),
    }
    by_name = {r["method_name"]: r for r in saved_rows}
    for specs in METHOD_SPECS.values():
        for name, *_rest in specs:
            mk = _method_key(key, name)
            row = by_name.get(name)
            defaults[f"{mk}_on"] = row is not None
            defaults[f"{mk}_memo"] = row["species_or_facility_memo"] if row else ""
            defaults[f"{mk}_area"] = float(row["allocated_area_ha"]) if row else 0.0
    return defaults


CHANGE_LABELS: Final[dict[str, str]] = {"_start": "복원 시작일", "_target": "목표 복원 면적", "_pct": "진행률", "_done": "완료 면적"}


def changed_fields(key: str, baseline: dict[str, Any]) -> list[str]:
    """세션 입력값과 기준값을 비교해 새로 입력·변경된 항목 라벨을 반환한다 (부분 저장 판단용)."""
    ss = st.session_state
    changed: list[str] = []
    for suffix, label in CHANGE_LABELS.items():
        k = f"{key}{suffix}"
        cur, base = ss.get(k), baseline.get(k)
        if isinstance(base, float) or isinstance(cur, float):
            if abs(float(cur or 0.0) - float(base or 0.0)) > 1e-4:
                changed.append(label)
        elif cur != base:
            changed.append(label)
    for specs in METHOD_SPECS.values():
        for name, *_rest in specs:
            mk = _method_key(key, name)
            if (
                bool(ss.get(f"{mk}_on")) != bool(baseline[f"{mk}_on"])
                or (ss.get(f"{mk}_on") and (
                    str(ss.get(f"{mk}_memo") or "").strip() != str(baseline[f"{mk}_memo"]).strip()
                    or abs(float(ss.get(f"{mk}_area") or 0.0) - float(baseline[f"{mk}_area"])) > AREA_TOL
                ))
            ):
                changed.append(name)
    return changed


def _init_defaults(key: str, baseline: dict[str, Any]) -> None:
    """위젯 세션 값이 없을 때만 기준값으로 채운다.

    Streamlit은 화면 이동으로 렌더되지 않은 위젯 키를 정리하므로 키별로 확인한다.
    """
    ss = st.session_state
    for k, v in baseline.items():
        if k not in ss:
            ss[k] = v


def _method_key(key: str, name: str) -> str:
    """공법별 고정 위젯 키 (예: s05_<event>_nat0, s05_<event>_art2)."""
    for category, code in (("자연복원", "nat"), ("인공복원", "art")):
        names = [spec[0] for spec in METHOD_SPECS[category]]
        if name in names:
            return f"{key}_{code}{names.index(name)}"
    raise KeyError(name)


def _sync_from_pct(key: str) -> None:
    ss = st.session_state
    ss[f"{key}_done"] = round(float(ss[f"{key}_target"]) * float(ss[f"{key}_pct"]) / 100.0, 2)


def _sync_from_done(key: str) -> None:
    ss = st.session_state
    target = float(ss[f"{key}_target"])
    if target > 0:
        ss[f"{key}_pct"] = round(min(100.0, max(0.0, float(ss[f"{key}_done"]) / target * 100.0)), 1)


# ---------------------------------------------------------------------------
# 렌더링
# ---------------------------------------------------------------------------
def _render_method_tab(key: str, category: str, locked: bool) -> None:
    for name, desc, memo_label, memo_ph in METHOD_SPECS[category]:
        mk = _method_key(key, name)
        with st.container(border=True):
            st.checkbox(f"**{name}**", key=f"{mk}_on", disabled=locked)
            st.caption(desc)
            enabled = (not locked) and bool(st.session_state.get(f"{mk}_on"))
            c1, c2 = device_columns([2, 1])
            c1.text_input(memo_label, placeholder=memo_ph, key=f"{mk}_memo", disabled=not enabled)
            c2.number_input("배정 면적 (ha · 입력)", min_value=0.0, step=10.0, format="%.2f",
                            key=f"{mk}_area", disabled=not enabled)


def _collect_methods(key: str) -> list[dict[str, Any]]:
    ss = st.session_state
    out: list[dict[str, Any]] = []
    for category, specs in METHOD_SPECS.items():
        for name, *_rest in specs:
            mk = _method_key(key, name)
            if ss.get(f"{mk}_on"):
                out.append(
                    {
                        "category": category,
                        "method_name": name,
                        "allocated_area_ha": float(ss.get(f"{mk}_area") or 0.0),
                        "species_or_facility_memo": str(ss.get(f"{mk}_memo") or ""),
                    }
                )
    return out


def _render_exec_table(event_id: str, key: str, has_plan: bool = False) -> None:
    with st.container(border=True):
        h1, h2 = device_columns([3, 1.3], vertical_alignment="center")
        h1.markdown("**등록된 세부 공정 실행 현황**")
        rows = get_executions(event_id)
        if h2.button("3단계: 사후 관리로 이동 →", key=f"{key}_next", width="stretch", disabled=not (rows or has_plan)):
            st.session_state.pop(SAVED_FLASH_KEY, None)
            navigate_to("S-06", event_id=event_id)
            st.rerun()
        if not rows:
            if has_plan:
                st.caption("실행 계획(시작일·목표 면적·진행률)은 저장되어 있으나 아직 세부 공법이 등록되지 않았습니다.")
            else:
                st.caption("아직 등록된 복원 실행 정보가 없습니다. 위에서 시작일·면적·공법 중 하나 이상을 입력한 뒤 '복원 실행 계획 저장'을 눌러 등록하세요.")
            return
        table = pd.DataFrame(
            {
                "대분류": [r["category"] for r in rows],
                "세부 공법": [r["method_name"] for r in rows],
                "복원 시작일": [r["start_date"] for r in rows],
                "계획 면적 (ha)": [float(r["allocated_area_ha"]) for r in rows],
                "완료 면적 (ha)": [float(r["completed_area_ha"]) for r in rows],
                "진행률": [float(r["progress_pct"]) for r in rows],
                "메모": [r["species_or_facility_memo"] for r in rows],
            }
        )
        st.dataframe(
            table, hide_index=True, width="stretch", key=f"{key}_table",
            column_config={
                "계획 면적 (ha)": st.column_config.NumberColumn(format="%.2f"),
                "완료 면적 (ha)": st.column_config.NumberColumn(format="%.2f"),
                "진행률": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
            },
        )
        planned = table["계획 면적 (ha)"].sum()
        done = table["완료 면적 (ha)"].sum()
        st.caption(
            f"합계: 계획 {planned:,.2f} ha · 완료 {done:,.2f} ha "
            f"({(done / planned * 100 if planned else 0):.1f}%) · 최종 수정 {rows[0]['updated_at']} · {rows[0]['updated_by'] or '-'}"
        )


def render(events_df: pd.DataFrame, selected_event: Any = None) -> None:
    """S-05 2단계 복원 실행 화면을 렌더링한다."""
    ev = require_event(selected_event)
    if ev is None:
        return

    authed = render_auth_gate("s05")
    locked = not authed
    event_id = str(ev["event_id"])
    key = f"s05_{event_id}"
    total = round(float(ev["damage_area_ha"]), 2)
    saved_rows = get_executions(event_id)
    plan = get_exec_plan(event_id)
    survey = get_survey(event_id)
    baseline = _baseline(key, saved_rows, plan, survey)
    _init_defaults(key, baseline)

    if survey is None:
        st.caption("ℹ️ 이 사건의 1단계 피해 조사가 아직 등록되지 않았습니다. (2단계 입력은 가능하며, 조사 등록을 권장합니다.)")

    with st.container(border=True):
        c1, c2, c3 = device_columns(3)
        c1.date_input("복원 시작일 (전문가 입력)", key=f"{key}_start", disabled=locked, format="YYYY-MM-DD")
        c2.number_input(
            "목표 복원 면적 (ha · 전문가 입력)", min_value=0.0, step=10.0, format="%.2f",
            key=f"{key}_target", disabled=locked, on_change=_sync_from_pct, args=(key,),
            help=f"피해면적 {total:,.2f} ha 이내",
        )
        c3.number_input(
            "현재 완료 면적 (ha · 전문가 입력)", min_value=0.0, step=10.0, format="%.2f",
            key=f"{key}_done", disabled=locked, on_change=_sync_from_done, args=(key,),
        )
        st.slider(
            "전체 진행률 (직접 조정, %)", min_value=0.0, max_value=100.0, step=0.1,
            key=f"{key}_pct", disabled=locked, on_change=_sync_from_pct, args=(key,),
        )
        st.caption(f"총 피해 면적 {total:,.2f} ha · 진행률과 완료 면적은 서로 연동되어 자동 계산됩니다.")

    with st.container(border=True):
        st.markdown(
            '**복원 방법 분류 및 세부 공법 입력** <span class="wf-badge wf-badge-accent">전문가 직접 입력 항목</span>',
            unsafe_allow_html=True,
        )
        st.caption("공공데이터에서 제공되지 않는 복원 방법(자연/인공)과 세부 공법별 면적을 전문가가 직접 선택·입력합니다.")
        tab_nat, tab_art = st.tabs(["🌱 자연복원 (자생력 기반)", "🏗️ 인공복원 (조림·사방)"])
        with tab_nat:
            _render_method_tab(key, "자연복원", locked)
        with tab_art:
            _render_method_tab(key, "인공복원", locked)

        ss = st.session_state
        methods = _collect_methods(key)
        target = float(ss[f"{key}_target"])
        alloc_sum = sum(m["allocated_area_ha"] for m in methods)
        nat = sum(m["allocated_area_ha"] for m in methods if m["category"] == "자연복원")
        st.markdown(
            f'<div class="wf-mono" style="font-size:0.88rem;">배정 합계 {alloc_sum:,.2f} ha / 목표 {target:,.2f} ha / 피해 {total:,.2f} ha'
            f" · 자연 {nat:,.2f} · 인공 {alloc_sum - nat:,.2f}</div>",
            unsafe_allow_html=True,
        )
        if target > 0 and alloc_sum > target + AREA_TOL:
            st.error(f"⚠ 세부 공법 배정 면적 합계({alloc_sum:,.2f} ha)가 목표 복원 면적({target:,.2f} ha)을 초과합니다.")
        if target > total + AREA_TOL:
            st.error(f"⚠ 목표 복원 면적({target:,.2f} ha)이 총 피해 면적({total:,.2f} ha)을 초과합니다.")

        if st.button("💾 복원 실행 계획 저장", key=f"{key}_save", type="primary", width="stretch", disabled=locked):
            if not is_authenticated():
                st.error("기관 인증이 필요합니다. 저장이 차단되었습니다.")
            else:
                pct = float(ss[f"{key}_pct"])
                changes = changed_fields(key, baseline)
                errors = validate_execution(total, ss[f"{key}_start"], target, float(ss[f"{key}_done"]), pct, methods)
                if not changes:
                    st.info("새로 입력하거나 변경한 항목이 없습니다. 한 항목 이상 입력한 뒤 저장해 주세요.")
                elif errors:
                    st.error("저장할 수 없습니다.\n\n" + "\n".join(f"- {e}" for e in errors))
                else:
                    start = ss[f"{key}_start"].isoformat() if ss[f"{key}_start"] else ""
                    signature = get_expert_signature()
                    upsert_exec_plan(
                        event_id=event_id, start_date=start, target_area_ha=target,
                        progress_pct=pct, updated_by=signature,
                    )
                    replace_executions(
                        event_id=event_id,
                        rows=[{**m, "start_date": start, "event_target_area_ha": target, "progress_pct": pct} for m in methods],
                        updated_by=signature,
                    )
                    st.session_state[SAVED_FLASH_KEY] = (event_id, changes)
                    st.rerun()
        if locked:
            st.caption("🔒 기관 인증 후 저장할 수 있습니다.")
        else:
            st.caption("입력한 항목만 저장됩니다. 시작일·면적·공법 중 일부만 입력해도 등록되며, 나머지는 나중에 이어서 입력할 수 있습니다.")
        flash = st.session_state.get(SAVED_FLASH_KEY)
        if flash and flash[0] == event_id:
            st.success(
                f"✅ 2단계 복원 실행 정보가 저장되었습니다. (저장 항목: {', '.join(flash[1])}) 대시보드·지도에 즉시 반영됩니다."
            )

    _render_exec_table(event_id, key, has_plan=plan is not None)
