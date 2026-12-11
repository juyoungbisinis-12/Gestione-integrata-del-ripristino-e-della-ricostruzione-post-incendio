"""[S-01] 산불 발생 · 복원·복구 현황 — 공통 필터·KPI + 탭 3개 (PRD 11장, UI 설계: ui설계/stitch_/code1·2.html).

탭: 🗺️ 피해지 지도 · 복원 진행도(s02_map_explorer) / 📈 연도·지역별 산불 발생 통계(이 모듈) /
📄 전문가 복원·복구 기록(s07_restoration_records). 선택한 탭만 그린다.
"""

from __future__ import annotations

import hashlib
from typing import Any, Final

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.core.data_loader import SOURCE_PUBLIC, SOURCE_USER
from app.core.database import enrich_events_with_status, get_platform_summary
from app.core.device import columns as device_columns
from app.core.device import is_mobile
from app.core.navigation import (
    FILTER_DEFAULTS,
    HOME_TAB_KEY,
    HOME_TABS,
    consume_pending_home_tab,
    get_selected_event_id,
    navigate_to,
    set_selected_event_id,
)
from app.core.theme import TOKENS
from app.pages.s02_map_explorer import (
    AREA_BANDS,
    METHOD_FILTERS,
    STAGE_FILTERS,
    filter_map_events,
    render_map_tab,
)
from app.pages.s07_restoration_records import render_records_tab

ALL_YEARS: Final[str] = "전체"
ALL_SIDO: Final[str] = "전체"
ALL_SOURCES: Final[str] = "전체"
STAGE_ICONS: Final[dict[int, str]] = {0: "⚪", 1: "🟠", 2: "🟡", 3: "🟢"}  # 지도 진행도 색과 같은 의미
# 모바일 사건 표에서 숨기는 열 (PRD 17.4절). 표 자체(행 순서·선택)는 PC와 같다
MOBILE_HIDDEN_TABLE_COLUMNS: Final[tuple[str, ...]] = ("사건ID", "출처", "발생일시", "발생원인", "복원 방식")


def active_filter_count() -> int:
    """기본값(전체/빈칸)이 아닌 공통 조회 조건 수 — 모바일 `🔎 조회 조건 · N개 적용 중` 표시용."""
    return sum(
        1 for key, default in FILTER_DEFAULTS.items()
        if str(st.session_state.get(key, default) or "").strip() != default
    )


# ---------------------------------------------------------------------------
# 필터
# ---------------------------------------------------------------------------
def filter_events(
    df: pd.DataFrame,
    year: str | int = ALL_YEARS,
    sido: str = ALL_SIDO,
    keyword: str = "",
    source: str = ALL_SOURCES,
) -> pd.DataFrame:
    """연도·시도·검색어·자료 출처 조건으로 산불 사건을 필터링한다 (UI 독립 순수 함수)."""
    out = df
    if source != ALL_SOURCES and "source" in out:
        out = out[out["source"] == source]
    if year != ALL_YEARS:
        out = out[out["occur_year"] == int(year)]
    if sido != ALL_SIDO:
        out = out[out["place_sido"] == sido]
    kw = (keyword or "").strip()
    if kw:
        haystack = (
            out["place_full"] + " " + out["cause_display"] + " " + out["cause_category"] + " " + out["event_id"]
        )
        out = out[haystack.str.contains(kw, case=False, regex=False)]
    return out


def _render_toolbar(df: pd.DataFrame) -> tuple[str | int, str, str, str, str, str, str]:
    """탭 위 공통 필터 (PRD 11.2절): 연도·시도·출처·검색어 / 피해 면적·복원 단계·복원 방식 + 산불 등록."""
    year_counts = df["occur_year"].value_counts()
    years: list[str | int] = [ALL_YEARS, *sorted(year_counts.index.tolist(), reverse=True)]
    y_min, y_max = int(df["occur_year"].min()), int(df["occur_year"].max())

    sido_area = df.groupby("place_sido")["damage_area_ha"].sum().sort_values(ascending=False)
    sidos = [ALL_SIDO, *sido_area.index.tolist()]

    if is_mobile():
        # 모바일: 접히는 조회 조건, 제목에 적용 중인 조건 수 (PRD 17.4절). key로 펼침 상태 유지
        applied = active_filter_count()
        box = st.expander(
            "🔎 조회 조건" + (f" · {applied}개 적용 중" if applied else " · 전체"), key="dash_filter_box",
        )
    else:
        box = st.container(border=True)
    with box:
        if is_mobile():
            st.caption("아래 지도·통계·복원·복구 기록 탭에 모두 적용됩니다 · 공공데이터 기준일 2025.11.10")
        else:
            head_l, head_r = st.columns([3, 1], vertical_alignment="center")
            head_l.markdown("**조회 조건** · 아래 지도·통계·복원·복구 기록 탭에 모두 적용됩니다")
            head_r.markdown(
                '<div style="text-align:right;"><span class="wf-badge wf-badge-neutral">공공데이터 기준일: 2025.11.10</span></div>',
                unsafe_allow_html=True,
            )
        c1, c2, c4, c3 = device_columns([1.2, 1, 1, 1.6])
        source = c4.selectbox(
            "자료 출처",
            [ALL_SOURCES, SOURCE_PUBLIC, SOURCE_USER],
            format_func=lambda s: "전체 (공공 + 전문가 등록)" if s == ALL_SOURCES else s,
            key="dash_source",
        )
        year = c1.selectbox(
            "연도",
            years,
            format_func=lambda y: f"전체 연도 ({y_min}–{y_max})" if y == ALL_YEARS else f"{y}년 ({year_counts[y]:,}건)",
            key="dash_year",
        )
        sido = c2.selectbox(
            "시·도",
            sidos,
            format_func=lambda s: "전국 시·도" if s == ALL_SIDO else s,
            key="dash_sido",
        )
        keyword = c3.text_input(
            "검색어 (지역·원인·사건ID)",
            placeholder="예: 의성, 소각, WF-2025",
            key="dash_keyword",
        )
        d1, d2, d3, d4 = device_columns([1.2, 1, 1, 1.6], vertical_alignment="bottom")
        band = d1.selectbox("피해 면적", list(AREA_BANDS), format_func=AREA_BANDS.get, key="map_area_band")
        stage = d2.selectbox("복원 단계", list(STAGE_FILTERS), format_func=STAGE_FILTERS.get, key="map_stage")
        method = d3.selectbox("복원 방식", list(METHOD_FILTERS), format_func=METHOD_FILTERS.get, key="map_method")
        if d4.button("🔥 산불 등록 (기관 인증)", key="map_register", width="stretch"):
            navigate_to("S-08")
            st.rerun()
    return year, sido, keyword, source, band, stage, method


# ---------------------------------------------------------------------------
# KPI
# ---------------------------------------------------------------------------
def _kpi_card(col: Any, title: str, badge: str, value: str, unit: str, sub: str) -> None:
    col.markdown(
        f'<div class="wf-card">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span class="wf-kpi-title">{title}</span>{badge}</div>'
        f'<div class="wf-kpi-value">{value} <span style="font-size:0.9rem;font-weight:500;">{unit}</span></div>'
        f'<div class="wf-kpi-sub">{sub}</div></div>',
        unsafe_allow_html=True,
    )


def _render_kpis(filtered: pd.DataFrame, full: pd.DataFrame, year: str | int, summary: dict[str, Any]) -> None:
    count = len(filtered)
    area = float(filtered["damage_area_ha"].sum())

    # 누적 발생 보조 문구: 연도 선택 시 전년 대비 증감
    if year != ALL_YEARS:
        prev = int((full["occur_year"] == int(year) - 1).sum())
        cur_all = int((full["occur_year"] == int(year)).sum())
        if prev > 0:
            delta = (cur_all - prev) / prev * 100
            count_sub = f"{year}년 전국 {cur_all:,}건 (전년 대비 {delta:+.1f}%)"
        else:
            count_sub = f"{year}년 전국 {cur_all:,}건"
        period = f"{year}년"
    else:
        latest = int(full["occur_year"].max())
        count_sub = f"{latest}년 발생 {int((filtered['occur_year'] == latest).sum()):,}건"
        period = f"{int(full['occur_year'].min())}–{latest}"

    # 누적 피해 면적 보조 문구: 최대 피해 시도와 점유율
    if count > 0 and area > 0:
        by_sido = filtered.groupby("place_sido")["damage_area_ha"].sum()
        top_sido, top_area = by_sido.idxmax(), float(by_sido.max())
        area_sub = f"{top_sido} {top_area:,.2f} ha (전체의 {top_area / area * 100:.1f}%)"
    else:
        area_sub = "해당 조건의 피해 면적 없음"

    if summary["total_planned_ha"] > 0:
        rate_sub = (
            f"완료 {summary['total_completed_ha']:,.2f} / 계획 {summary['total_planned_ha']:,.2f} ha · "
            f"자연 {summary['natural_ratio_pct']:.1f}% · 인공 {summary['artificial_ratio_pct']:.1f}%"
        )
    else:
        rate_sub = "등록된 복원 실행 계획 없음"

    cols = device_columns(4, mobile=2)  # 모바일: 2×2 (PRD 17.4절)
    _kpi_card(
        cols[0], "누적 산불 발생", f'<span class="wf-badge wf-badge-neutral">{period}</span>',
        f"{count:,}", "건", count_sub,
    )
    _kpi_card(
        cols[1], "누적 피해 면적", '<span class="wf-badge wf-badge-accent">피해 집계</span>',
        f"{area:,.2f}", "ha", area_sub,
    )
    _kpi_card(
        cols[2], "복원 실행률", '<span class="wf-badge wf-badge-primary">공정 진행</span>',
        f"{summary['execution_rate_pct']:.1f}%", "", rate_sub,
    )
    _kpi_card(
        cols[3], "사후 관리 지구", '<span class="wf-badge wf-badge-success">점검 대상</span>',
        f"{summary['monitoring_event_count']:,}", "개소",
        f"복구 대상 {summary['managed_site_count']:,}개소 · 응급 {summary['emergency_site_count']:,} / 항구 {summary['permanent_site_count']:,}",
    )


# ---------------------------------------------------------------------------
# 차트
# ---------------------------------------------------------------------------
def build_yearly_figure(filtered: pd.DataFrame) -> go.Figure:
    yearly = (
        filtered.groupby("occur_year")
        .agg(count=("event_id", "size"), area=("damage_area_ha", "sum"))
        .sort_index()
    )
    x = [f"{y}년" for y in yearly.index]
    fig = go.Figure()
    fig.add_bar(
        x=x, y=yearly["area"], name="피해면적(ha)", marker_color=TOKENS["accent"],
        hovertemplate="%{x}<br>피해면적 %{y:,.2f} ha<extra></extra>",
        text=[f"{v:,.2f}" for v in yearly["area"]], textposition="outside",
    )
    fig.add_scatter(
        x=x, y=yearly["count"], name="발생건수", yaxis="y2", mode="lines+markers+text",
        line=dict(color=TOKENS["primary"], width=2), marker=dict(size=8),
        text=[f"{v:,}건" for v in yearly["count"]], textposition="top center",
        hovertemplate="%{x}<br>발생 %{y:,}건<extra></extra>",
    )
    fig.update_layout(
        height=280 if is_mobile() else 340, margin=dict(l=10, r=10, t=30, b=10),
        plot_bgcolor="white", paper_bgcolor="white",
        font=dict(family="IBM Plex Sans KR, sans-serif", color=TOKENS["text"]),
        legend=dict(orientation="h", y=1.12, x=0),
        yaxis=dict(title="피해면적(ha)", gridcolor=TOKENS["surface_container"], rangemode="tozero"),
        yaxis2=dict(title="발생건수", overlaying="y", side="right", showgrid=False, rangemode="tozero"),
        bargap=0.45,
    )
    return fig


def _render_charts(filtered: pd.DataFrame, summary: dict[str, Any]) -> None:
    left, right = device_columns([1.75, 1])
    with left, st.container(border=True):
        st.markdown("**연도별 산불 발생 건수 및 피해 면적**")
        st.caption("막대: 피해 면적(ha, 좌축) · 선: 발생 건수(건, 우축)")
        st.plotly_chart(build_yearly_figure(filtered), width="stretch", key="dash_yearly_chart")

    with right:
        with st.container(border=True):
            st.markdown("**복원 방법 계획 현황 (자연 vs 인공)**")
            total = summary["total_planned_ha"]
            if total > 0:
                st.caption(f"총 복원 계획 면적 {total:,.2f} ha 기준 공법 배분")
                fig = go.Figure(
                    go.Pie(
                        labels=["자연복원", "인공복원"],
                        values=[summary["natural_planned_ha"], summary["artificial_planned_ha"]],
                        hole=0.6, sort=False,
                        marker=dict(colors=[TOKENS["secondary"], TOKENS["primary"]]),
                        texttemplate="%{label}<br>%{percent:.1%}",
                        hovertemplate="%{label}: %{value:,.2f} ha<extra></extra>",
                    )
                )
                fig.update_layout(height=200, margin=dict(l=0, r=0, t=0, b=0), showlegend=False)
                st.plotly_chart(fig, width="stretch", key="dash_method_chart")
                st.markdown(
                    f"- 🌱 **자연복원** {summary['natural_ratio_pct']:.1f}% · `{summary['natural_planned_ha']:,.2f} ha`  \n"
                    "  맹아갱신 · 천연하종 · 자연천이\n"
                    f"- 🏗️ **인공복원** {summary['artificial_ratio_pct']:.1f}% · `{summary['artificial_planned_ha']:,.2f} ha`  \n"
                    "  인공조림 · 사방공법 · 종자파종"
                )
            else:
                st.info("아직 등록된 2단계 복원 실행 계획이 없습니다. 기관 인증 후 `2. 복원 실행`에서 공법별 면적을 입력하면 자동 집계됩니다.")

        with st.container(border=True):
            st.markdown("**주요 시·도별 피해 면적 TOP 3**")
            top3 = filtered.groupby("place_sido")["damage_area_ha"].sum().sort_values(ascending=False).head(3)
            top_max = float(top3.max()) if not top3.empty else 0.0
            if top3.empty or top_max <= 0:
                st.caption("해당 조건의 피해 면적 데이터가 없습니다.")
            for rank, (sido, area) in enumerate(top3.items(), start=1):
                if top_max <= 0:
                    break
                st.markdown(
                    f'<div style="display:flex;justify-content:space-between;font-size:0.88rem;">'
                    f"<span>{rank}. <strong>{sido}</strong></span>"
                    f'<span class="wf-mono">{area:,.2f} ha</span></div>',
                    unsafe_allow_html=True,
                )
                st.progress(min(1.0, float(area) / top_max))


# ---------------------------------------------------------------------------
# 현황 테이블
# ---------------------------------------------------------------------------
def _build_table(filtered: pd.DataFrame) -> pd.DataFrame:
    ordered = filtered.sort_values(["damage_area_ha", "occur_datetime"], ascending=[False, False])
    return pd.DataFrame(
        {
            "사건ID": ordered["event_id"].to_numpy(),
            "출처": [
                f"{s} (정정)" if c else s
                for s, c in zip(
                    ordered["source"] if "source" in ordered else [SOURCE_PUBLIC] * len(ordered),
                    ordered["corrected_fields"] if "corrected_fields" in ordered else [""] * len(ordered),
                )
            ],
            "발생일시": ordered["occur_datetime"].dt.strftime("%Y.%m.%d %H:%M").fillna("").to_numpy(),
            "발생지역": ordered["place_full"].to_numpy(),
            "발생원인": ordered["cause_display"].to_numpy(),
            "피해면적(ha)": ordered["damage_area_ha"].round(2).to_numpy(),
            "복원 방식": ordered["method_summary"].to_numpy(),
            "현재 단계": [
                f"{STAGE_ICONS.get(int(n), '⚪')} {label}"
                for n, label in zip(ordered["stage_num"], ordered["stage_label"])
            ],
            "진행률": ordered["progress_pct"].astype(float).to_numpy(),
        }
    )


def _render_table(filtered: pd.DataFrame, filter_sig: str) -> None:
    with st.container(border=True):
        st.markdown("**산불 발생지 및 복원 정보 입력 현황**")
        st.caption(
            "발생지역·피해면적은 산림청 데이터에서 자동 연동되며, 복원 방식·단계·진행률은 전문가가 직접 입력합니다. "
            "행을 선택하면 해당 사건이 작업 대상지로 지정됩니다."
        )
        table = _build_table(filtered)
        st.markdown(
            f'<span class="wf-badge wf-badge-neutral">검색 결과 {len(table):,}건 · '
            f'{float(filtered["damage_area_ha"].sum()):,.2f} ha</span>',
            unsafe_allow_html=True,
        )

        if table.empty:
            st.info("🔍 조건에 맞는 산불 사건이 없습니다 (0건). 연도·시도·검색어 조건을 변경해 주세요.")
            return

        column_config: dict[str, Any] = {
            "피해면적(ha)": st.column_config.NumberColumn(format="%.2f"),
            "진행률": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
        }
        if is_mobile():  # 모바일: 발생지역·피해면적·현재 단계·진행률만 (PRD 17.4절)
            column_config.update({c: None for c in MOBILE_HIDDEN_TABLE_COLUMNS})
        event = st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            height=320 if is_mobile() else 380,
            on_select="rerun",
            selection_mode="single-row",
            key=f"dash_table_{filter_sig}",
            column_config=column_config,
        )

        rows = event.selection.rows if event is not None else []
        if rows and rows[0] < len(table):
            picked = str(table.iloc[rows[0]]["사건ID"])
            if picked != get_selected_event_id():
                set_selected_event_id(picked)
                st.rerun()  # 상단 컨텍스트 바를 새 대상지로 갱신

        current_id = get_selected_event_id()
        current = filtered.loc[filtered["event_id"] == current_id]
        if current.empty:
            st.caption("표에서 행을 선택하면 1·2·3단계 바로가기가 활성화됩니다.")
            return

        row = current.iloc[0]
        st.markdown(
            f'<div style="margin-top:0.5rem;"><span class="wf-badge wf-badge-primary">선택 사건</span> '
            f"<strong>{row['place_full']}</strong> "
            f'<span class="wf-mono">{row["event_id"]} · {float(row["damage_area_ha"]):,.2f} ha · {row["stage_label"]}</span></div>',
            unsafe_allow_html=True,
        )
        b1, b2, b3 = device_columns(3)
        for col, pid, label in (
            (b1, "S-04", "📋 1단계 조사 입력"),
            (b2, "S-05", "🛠️ 2단계 공정 입력"),
            (b3, "S-06", "✅ 3단계 점검 기록"),
        ):
            if col.button(label, key=f"dash_go_{pid}", width="stretch"):
                navigate_to(pid, event_id=str(row["event_id"]))
                st.rerun()


# ---------------------------------------------------------------------------
# 진입점
# ---------------------------------------------------------------------------
def _render_stats_tab(filtered: pd.DataFrame, summary: dict[str, Any], filter_sig: str) -> None:
    """`📈 연도·지역별 산불 발생 통계` 탭: 차트·시도별 요약·사건 표."""
    if filtered.empty:
        st.info("🔍 검색 결과 0건 — 조건에 맞는 산불 사건이 없어 차트를 표시하지 않습니다.")
    else:
        _render_charts(filtered, summary)
    _render_table(filtered, filter_sig)


def render(events_df: pd.DataFrame, selected_event: Any = None) -> None:
    """S-01 산불 발생 · 복원·복구 현황: 공통 필터 → KPI → 탭 3개(선택 탭만 렌더링)."""
    enriched = enrich_events_with_status(events_df)
    year, sido, keyword, source, band, stage, method = _render_toolbar(enriched)
    filtered = filter_map_events(filter_events(enriched, year, sido, keyword, source), "", band, stage, method)

    summary = get_platform_summary(event_ids=set(filtered["event_id"]))
    filter_sig = hashlib.md5(
        f"{year}|{sido}|{keyword.strip()}|{source}|{band}|{stage}|{method}".encode("utf-8")
    ).hexdigest()[:8]

    _render_kpis(filtered, enriched, year, summary)
    st.write("")

    consume_pending_home_tab()  # 다른 화면의 '복원·복구 기록 보기' 등으로 예약된 탭 열기
    tab_map, tab_stats, tab_records = st.tabs(list(HOME_TABS.values()), key=HOME_TAB_KEY, on_change="rerun")
    if tab_map.open:
        with tab_map:
            render_map_tab(filtered, filter_sig)
    if tab_stats.open:
        with tab_stats:
            _render_stats_tab(filtered, summary, filter_sig)
    if tab_records.open:
        with tab_records:
            render_records_tab(filtered, filter_sig)
