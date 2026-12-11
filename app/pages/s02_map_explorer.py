"""[S-01 지도 탭] 피해지 지도 · 복원 진행도 (구 S-02, UI 설계: ui설계/stitch_/code2.html).

공통 필터는 S-01(s01_dashboard)이 그리고, 이 모듈은 필터 결과로 지도·인스펙터·면적 순 목록을 그린다.
"""

from __future__ import annotations

import math
from typing import Final

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.core.data_loader import SOURCE_USER, format_duration
from app.core.device import columns as device_columns
from app.core.device import is_mobile
from app.core.navigation import apply_pick, extract_clicked_event_id, get_selected_event_id, navigate_to
from app.core.theme import TOKENS, stage_badge_html

ALL: Final[str] = "전체"

AREA_BANDS: Final[dict[str, str]] = {
    ALL: "피해 면적: 전체",
    "ge10000": "10,000 ha 이상 (초대형)",
    "1000to10000": "1,000 ~ 10,000 ha",
    "lt1000": "1,000 ha 미만",
}
STAGE_FILTERS: Final[dict[str, str]] = {
    ALL: "복원 단계: 전체",
    "0": "미착수",
    "1": "1단계: 피해 조사",
    "2": "2단계: 복원 실행",
    "3": "3단계: 사후 관리",
}
METHOD_FILTERS: Final[dict[str, str]] = {
    ALL: "복원 방식: 전체",
    "natural": "자연복원 포함",
    "artificial": "인공복원 포함",
}

# 복원 진행 정도 5단계 (PRD 11.3절): (라벨, 색상) — 범례·지도 트레이스 순서 = 진행 순서
PROGRESS_LEVELS: Final[tuple[tuple[str, str], ...]] = (
    ("미착수", "#8A8F98"),
    ("1단계 피해조사", TOKENS["accent"]),  # #C85A17
    ("2단계 실행 50% 미만", "#D9A21B"),
    ("2단계 실행 50% 이상", "#7FB069"),
    ("3단계 사후관리", TOKENS["secondary"]),  # #2C694E
)
STAGE_PAGE: Final[dict[int, str]] = {0: "S-04", 1: "S-04", 2: "S-05", 3: "S-06"}


# ---------------------------------------------------------------------------
# 필터 (UI 독립 순수 함수)
# ---------------------------------------------------------------------------
def filter_map_events(
    df: pd.DataFrame,
    keyword: str = "",
    area_band: str = ALL,
    stage: str = ALL,
    method: str = ALL,
) -> pd.DataFrame:
    """검색어·피해면적 구간·복원 단계·복원 방식으로 사건을 필터링해 면적 내림차순으로 반환한다."""
    out = df
    kw = (keyword or "").strip()
    if kw:
        haystack = out["place_full"] + " " + out["cause_display"] + " " + out["event_id"]
        out = out[haystack.str.contains(kw, case=False, regex=False)]

    area = out["damage_area_ha"]
    if area_band == "ge10000":
        out = out[area >= 10_000]
    elif area_band == "1000to10000":
        out = out[(area >= 1_000) & (area < 10_000)]
    elif area_band == "lt1000":
        out = out[area < 1_000]

    if stage != ALL:
        out = out[out["stage_num"] == int(stage)]

    if method == "natural":
        out = out[out["has_natural"]]
    elif method == "artificial":
        out = out[out["has_artificial"]]

    return out.sort_values(["damage_area_ha", "event_id"], ascending=[False, True])


def progress_level(stage_num: int, progress_pct: float) -> int:
    """복원 단계·2단계 진행률로 진행 정도 5단계 인덱스(0~4, PROGRESS_LEVELS 순서)를 구한다."""
    stage = int(stage_num)
    if stage <= 0:
        return 0
    if stage == 1:
        return 1
    if stage == 2:
        return 3 if float(progress_pct or 0.0) >= 50.0 else 2
    return 4


def progress_levels(df: pd.DataFrame) -> pd.Series:
    """사건별 진행 정도 인덱스 (stage_num·progress_pct 컬럼 사용)."""
    if df.empty:
        return pd.Series(dtype=int, index=df.index)
    return pd.Series(
        [progress_level(s, p) for s, p in zip(df["stage_num"], df["progress_pct"])], index=df.index, dtype=int
    )


def summarize(filtered: pd.DataFrame) -> str:
    """결과 목록 요약 문자열 (`N개소 · 총 X ha`, 빈 결과는 `0개소 · 0.00 ha`)."""
    if filtered.empty:
        return "0개소 · 0.00 ha"
    return f"{len(filtered):,}개소 · 총 {float(filtered['damage_area_ha'].sum()):,.2f} ha"


# ---------------------------------------------------------------------------
# 렌더링
# ---------------------------------------------------------------------------
def build_map_figure(filtered: pd.DataFrame, selected_id: str) -> go.Figure:
    """진행 정도 5단계별 색 트레이스(진행 순서) + 선택 사건 마커로 지도를 만든다 (PRD 11.3절)."""
    max_area = max(float(filtered["damage_area_ha"].max()), 1.0)
    levels = progress_levels(filtered)
    fig = go.Figure()
    for idx, (label, color) in enumerate(PROGRESS_LEVELS):
        part = filtered[levels == idx]
        if part.empty:
            continue
        sizes = [6 + 38 * math.sqrt(max(a, 0.0) / max_area) for a in part["damage_area_ha"]]
        fig.add_trace(
            go.Scattermap(
                lat=part["lat"], lon=part["lon"], mode="markers", name=label,
                marker=dict(size=sizes, color=color, opacity=0.78, sizemode="diameter"),
                customdata=part[["event_id", "place_full", "damage_area_ha", "stage_label", "progress_pct"]].to_numpy(),
                hovertemplate=(
                    "<b>%{customdata[1]}</b><br>%{customdata[0]}<br>"
                    "피해면적 %{customdata[2]:,.2f} ha<br>%{customdata[3]} · 진행률 %{customdata[4]:.1f}%"
                    "<extra></extra>"
                ),
            )
        )

    sel = filtered[filtered["event_id"] == selected_id]
    if not sel.empty:
        r = sel.iloc[0]
        fig.add_trace(
            go.Scattermap(
                lat=[r["lat"]], lon=[r["lon"]], mode="markers", name="선택 대상지",
                marker=dict(size=14, color=TOKENS["primary"], opacity=1.0),
                customdata=[[r["event_id"], r["place_full"], r["damage_area_ha"], r["stage_label"], r["progress_pct"]]],
                hovertemplate="<b>선택: %{customdata[1]}</b><extra></extra>",
            )
        )

    fig.update_layout(
        map=dict(style="carto-positron", center=dict(lat=36.2, lon=127.9), zoom=5.6),
        height=380 if is_mobile() else 520, margin=dict(l=0, r=0, t=0, b=0),  # 모바일 380px (PRD 17.4절)
        showlegend=False,  # 범례는 지도 위 진행도 범례(build_progress_legend_html)로 5단계 모두 표시
        font=dict(family="IBM Plex Sans KR, sans-serif"),
    )
    return fig


def build_progress_legend_html(filtered: pd.DataFrame) -> str:
    """진행 순서대로 5단계 색·이름·개소 수를 모두 보여주는 범례 (0개소 단계도 표시)."""
    counts = progress_levels(filtered).value_counts()
    items = [
        f'<span style="display:inline-flex;align-items:center;gap:0.3rem;margin-right:0.9rem;white-space:nowrap;">'
        f'<span style="width:0.8rem;height:0.8rem;border-radius:50%;background:{color};display:inline-block;"></span>'
        f'{label} <span class="wf-mono" style="color:{TOKENS["text_muted"]};">{int(counts.get(i, 0)):,}</span></span>'
        for i, (label, color) in enumerate(PROGRESS_LEVELS)
    ]
    return (
        '<div class="wf-progress-legend" style="font-size:0.8rem;line-height:1.9;">'
        '<strong style="margin-right:0.6rem;">복원 진행 정도 (개소)</strong>'
        + "".join(items)
        + "</div>"
    )


_apply_pick = apply_pick
_extract_clicked_event_id = extract_clicked_event_id


def _render_inspector(filtered: pd.DataFrame, selected_id: str) -> None:
    with st.container(border=True):
        match = filtered[filtered["event_id"] == selected_id]
        if match.empty:
            st.markdown("**선택 대상지 상세**")
            where = "아래" if is_mobile() else "오른쪽"
            st.caption(f"지도 마커를 클릭하거나 {where} 목록에서 행을 선택하면 상세 현황이 표시됩니다.")
            return

        r = match.iloc[0]
        stage_num = int(r["stage_num"])
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;align-items:center;">'
            f"<strong>📍 {r['place_full']}</strong>{stage_badge_html(stage_num, r['stage_label'])}</div>",
            unsafe_allow_html=True,
        )
        is_user = r.get("source") == SOURCE_USER
        badges = []
        if is_user:
            badges.append(
                f'<span class="wf-badge wf-badge-accent">전문가 등록</span> '
                f'<span class="wf-kpi-sub">{r.get("registered_by", "")}</span>'
            )
        if r.get("corrected_fields"):
            badges.append('<span class="wf-badge wf-badge-neutral">✏️ 정보 정정됨 (근거 이력 있음)</span>')
        if badges:
            st.markdown(" ".join(badges), unsafe_allow_html=True)
        c1, c2, c3 = device_columns(3)  # 모바일: 3칸 요약 세로
        c1.markdown(
            f'<div class="wf-kpi-sub">피해 면적</div><div class="wf-mono" style="font-size:1.2rem;font-weight:600;">'
            f"{float(r['damage_area_ha']):,.2f} ha</div>",
            unsafe_allow_html=True,
        )
        method = r["method_summary"] if r["method_summary"] != "미정" else "미정(2단계 미입력)"
        c2.markdown(
            f'<div class="wf-kpi-sub">복원 방식</div><div style="font-weight:600;">{method}</div>'
            f'<div class="wf-kpi-sub">진행률 {float(r["progress_pct"]):.1f}%</div>',
            unsafe_allow_html=True,
        )
        occur = r["occur_datetime"].strftime("%Y.%m.%d %H:%M") if pd.notna(r["occur_datetime"]) else "-"
        c3.markdown(
            f'<div class="wf-kpi-sub">발생 · 원인</div><div style="font-size:0.85rem;">{occur}<br>{r["cause_display"]}</div>'
            f'<div class="wf-kpi-sub">진화 {format_duration(r["suppression_minutes"], "미입력" if is_user else "산정 불가(원본 시각 오류)")}</div>',
            unsafe_allow_html=True,
        )
        target = STAGE_PAGE.get(stage_num, "S-04")
        stage_name = {"S-04": "1단계 피해 조사", "S-05": "2단계 복원 실행", "S-06": "3단계 사후 관리"}[target]
        if st.button(f"해당 복원 단계 열기 ({stage_name}) →", key="map_open_stage", type="primary", width="stretch"):
            navigate_to(target, event_id=str(r["event_id"]))
            st.rerun()
        if stage_num > 0 and st.button("📄 복원·복구 기록 보기 (1·2·3단계 입력 내용)", key="map_open_records", width="stretch"):
            navigate_to("S-07", event_id=str(r["event_id"]))
            st.rerun()
        if st.button("✏️ 발생 정보 수정 (근거 필요 · 기관 인증)", key="map_edit_event", width="stretch"):
            st.session_state["_reg_mode_set"] = str(r["event_id"])
            navigate_to("S-08", event_id=str(r["event_id"]))
            st.rerun()


def _render_result_list(filtered: pd.DataFrame, filter_sig: str) -> None:
    with st.container(border=True):
        head_l, head_r = device_columns([2, 1], mobile="keep", vertical_alignment="center")
        head_l.markdown("**검색된 피해지 및 면적 목록**")
        head_r.markdown(
            '<div style="text-align:right;"><span class="wf-badge wf-badge-neutral">면적순 정렬</span></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="wf-mono" style="font-weight:600;margin-bottom:0.4rem;">{summarize(filtered)}</div>',
            unsafe_allow_html=True,
        )
        if filtered.empty:
            st.info("🔍 조건에 맞는 피해지가 없습니다. 검색어 또는 필터를 변경해 주세요.")
            return

        table = pd.DataFrame(
            {
                "사건ID": filtered["event_id"].to_numpy(),
                "피해지": [
                    f"🆕 {p}" if s == SOURCE_USER else p
                    for p, s in zip(filtered["place_full"], filtered.get("source", pd.Series([""] * len(filtered))))
                ],
                "피해면적(ha)": filtered["damage_area_ha"].round(2).to_numpy(),
                "단계": filtered["stage_label"].to_numpy(),
                "복원 방식": filtered["method_summary"].to_numpy(),
            }
        )
        mobile = is_mobile()
        event = st.dataframe(
            table, hide_index=True, width="stretch", height=320 if mobile else 560,
            on_select="rerun", selection_mode="single-row",
            key=f"map_list_{filter_sig}",
            column_config={
                "사건ID": None,  # 내부 키 (표시 숨김)
                "피해면적(ha)": st.column_config.NumberColumn(format="%.2f"),
                **({"복원 방식": None} if mobile else {}),  # 모바일: 피해지·면적·단계 (PRD 17.4절)
            },
        )
        rows = event.selection.rows if event is not None else []
        picked = str(table.iloc[rows[0]]["사건ID"]) if rows and rows[0] < len(table) else None
        _apply_pick(f"_map_list_pick_{filter_sig}", picked)


def render_map_tab(filtered: pd.DataFrame, filter_sig: str) -> None:
    """`🗺️ 피해지 지도 · 복원 진행도` 탭: 공통 필터 결과(복원 상태 결합·면적순)로 지도·인스펙터·목록을 그린다."""
    selected_id = get_selected_event_id()

    left, right = device_columns([1.65, 1])  # 모바일: 지도 → 상세 → 목록 세로
    with left:
        with st.container(border=True):
            st.markdown("**대한민국 산불 피해지 · 복원 진행도 지도**")
            st.caption("마커 색은 복원 진행 정도, 원 크기는 피해 면적(ha)입니다. 마커를 클릭하면 아래 상세 현황이 바뀝니다.")
            st.markdown(build_progress_legend_html(filtered), unsafe_allow_html=True)
            if filtered.empty:
                st.info("표시할 피해지가 없습니다 (0개소 · 0.00 ha).")
            else:
                map_event = st.plotly_chart(
                    build_map_figure(filtered, selected_id), width="stretch",
                    on_select="rerun", selection_mode="points", key=f"map_chart_{filter_sig}",
                    config={"scrollZoom": True, "displaylogo": False},
                )
                _apply_pick(f"_map_click_pick_{filter_sig}", _extract_clicked_event_id(map_event))
        _render_inspector(filtered, selected_id)
    with right:
        _render_result_list(filtered, filter_sig)
