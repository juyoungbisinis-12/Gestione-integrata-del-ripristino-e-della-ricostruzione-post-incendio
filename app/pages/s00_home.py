"""[S-00] 홈 — 사이트 첫 화면 (PRD 13장, 디자인 참고: ui설계/home/home_mockup.png).

상단 메뉴바 · 소개(배경) · 바로가기 카드 4개 · 현황 요약 3개(복원 진행 도넛 / 주요 산불 / 미니 지도).
사이드바와 상단 컨텍스트 바는 그리지 않는다(main.py). 배경 사진은 app/assets/home_hero.* 가 있으면 쓰고,
없으면 초록 그라데이션으로 그린다.
"""

from __future__ import annotations

import base64
import math
from pathlib import Path
from typing import Any, Final
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.core.auth import is_authenticated
from app.core.database import enrich_events_with_status
from app.core.device import columns as device_columns
from app.core.navigation import navigate_to, open_status_map, open_status_tab
from app.pages.s02_map_explorer import PROGRESS_LEVELS, progress_levels

ASSETS_DIR: Final[Path] = Path(__file__).resolve().parents[1] / "assets"
# 사용자가 나중에 제공할 배경 사진 자리 (PRD 13.1절). 파일만 넣으면 코드 수정 없이 적용된다.
HERO_CANDIDATES: Final[tuple[str, ...]] = ("home_hero.jpg", "home_hero.jpeg", "home_hero.png", "home_hero.webp")
_MIME: Final[dict[str, str]] = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}

# 복원 진행 도넛: 지도 진행도 색(PRD 11.3절)과 같은 색
DONUT_PARTS: Final[tuple[tuple[int, str, str], ...]] = (
    (3, "사후 관리 (3단계)", "#2C694E"),
    (2, "복원 실행 중 (2단계)", "#7FB069"),
    (1, "피해 조사·계획 (1단계)", "#C85A17"),
)
STAGE_BADGES: Final[dict[int, tuple[str, str]]] = {
    0: ("미착수", "wf-home-badge-none"),
    1: ("1단계 피해조사", "wf-home-badge-s1"),
    2: ("2단계 복원 실행", "wf-home-badge-s2"),
    3: ("3단계 사후관리", "wf-home-badge-s3"),
}

# 바로가기 카드 (PRD 16.1절): (키, 아이콘, 제목, 설명, 잠금 표시)
CARDS: Final[tuple[tuple[str, str, str, str, bool], ...]] = (
    ("info", "🔥", "산불 정보", "연도·지역별 발생 건수와 피해 면적 통계", False),
    ("progress", "🌱", "복원 진행 현황", "피해지 지도에서 복원 단계·진행률 확인", False),
    ("monitoring", "📊", "산림 회복 모니터링", "3단계 사후 관리: 식생 활착률·토양 유실 점검 기록", False),
    ("manage", "📁", "자료 등록·관리", "산불 발생 등록·1~3단계 복원·복구 정보 입력 (기관 인증)", True),
)
# 미착수(복원·복구 기록 없음) 범례 줄 (PRD 16.2절)
NOT_STARTED_PART: Final[tuple[int, str, str]] = (0, "미착수 (복원·복구 기록 없음)", "#8A8F98")


def card_destination(dest: str, authed: bool) -> str:
    """카드 아래 `→ 이동 화면` 문구 (PRD 16.1절)."""
    if dest == "manage":
        return "→ 산불 발생 등록" if authed else "→ 기관 인증 후 입력"
    return {
        "info": "→ 산불 발생 통계",
        "progress": "→ 피해지 지도 · 복원 진행도",
        "monitoring": "→ 사후 관리 기록",
    }[dest]


# ---------------------------------------------------------------------------
# 이동 (PRD 13.4절)
# ---------------------------------------------------------------------------
def go_destination(dest: str) -> None:
    """홈의 버튼·카드·메뉴가 가리키는 화면(탭)으로 이동 상태를 바꾼다."""
    if dest == "info":
        open_status_tab("stats")
    elif dest == "progress":
        open_status_tab("map")
    elif dest == "records":
        open_status_tab("records")
    elif dest == "monitoring":
        # 일반인이 누르는 조회용 카드 → 입력 화면(S-06)이 아니라 3단계 복원·복구 기록 모아보기 (PRD 16.1절)
        open_status_map(stage="3", tab="records")
    elif dest == "manage":
        navigate_to("S-08" if is_authenticated() else "S-03")
    elif dest == "login":
        navigate_to("S-03")
    else:
        raise ValueError(f"알 수 없는 홈 이동 대상입니다: {dest}")


def _nav_button(label: str, dest: str, key: str, **kwargs: Any) -> None:
    if st.button(label, key=key, **kwargs):
        go_destination(dest)
        st.rerun()


# ---------------------------------------------------------------------------
# 현황 요약 데이터 (PRD 13.3절, UI 독립 순수 함수)
# ---------------------------------------------------------------------------
def progress_counts(enriched: pd.DataFrame) -> dict[int, int]:
    """복원 단계별 사건 수 {0: 미착수, 1, 2, 3}."""
    counts = enriched["stage_num"].astype(int).value_counts()
    return {s: int(counts.get(s, 0)) for s in (0, 1, 2, 3)}


def format_period(occur: Any, extinguish: Any) -> str:
    """`YYYY.MM.DD ~ MM.DD` (같은 해), 해가 다르면 `~ YYYY.MM.DD`, 진화일이 없으면 발생일만."""
    if pd.isna(occur):
        return "-"
    start = pd.Timestamp(occur)
    text = start.strftime("%Y.%m.%d")
    if extinguish is None or pd.isna(extinguish):
        return text
    end = pd.Timestamp(extinguish)
    return f"{text} ~ {end.strftime('%m.%d' if end.year == start.year else '%Y.%m.%d')}"


def top_fires(enriched: pd.DataFrame, n: int = 3) -> list[dict[str, Any]]:
    """피해 면적 상위 n건 (지역·기간·단계)."""
    rows = enriched.sort_values("damage_area_ha", ascending=False).head(n)
    return [
        {
            "event_id": str(r["event_id"]),
            "place": str(r["place_full"]),
            "period": format_period(r.get("occur_datetime"), r.get("extinguish_datetime")),
            "area": float(r["damage_area_ha"]),
            "stage": int(r["stage_num"]),
        }
        for _, r in rows.iterrows()
    ]


# ---------------------------------------------------------------------------
# 영역 렌더링
# ---------------------------------------------------------------------------
def _hero_background_css() -> str:
    """배경 사진이 있으면 사진 + 왼쪽 짙은 초록 그라데이션, 없으면 그라데이션 + 산 능선 장식."""
    for name in HERO_CANDIDATES:
        path = ASSETS_DIR / name
        if path.is_file():
            try:
                data = base64.b64encode(path.read_bytes()).decode("ascii")
            except OSError:
                break
            mime = _MIME.get(path.suffix.lower(), "jpeg")
            return (
                "linear-gradient(90deg, rgba(16,52,32,0.92) 0%, rgba(16,52,32,0.78) 38%, rgba(16,52,32,0.15) 72%), "
                f"url('data:image/{mime};base64,{data}') center/cover no-repeat"
            )
    ridges = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1200 300' preserveAspectRatio='none'>"
        "<path d='M0 210 L140 120 L260 190 L400 90 L560 200 L700 110 L860 190 L1000 100 L1200 180 L1200 300 L0 300Z' "
        "fill='#7FB069' fill-opacity='0.22'/>"
        "<path d='M0 250 L180 170 L330 240 L520 150 L690 240 L880 160 L1060 235 L1200 190 L1200 300 L0 300Z' "
        "fill='#A6D785' fill-opacity='0.20'/>"
        "<path d='M0 280 L220 230 L420 275 L640 220 L860 278 L1050 235 L1200 262 L1200 300 L0 300Z' "
        "fill='#D6F0C2' fill-opacity='0.16'/>"
        "</svg>"
    )
    return (
        f"url(\"data:image/svg+xml;utf8,{quote(ridges)}\") bottom/100% 62% no-repeat, "
        "linear-gradient(115deg, #123A24 0%, #1E5A37 42%, #2F7A48 72%, #5E9E5A 100%)"
    )


def _click_row(key: str, html: str, label: str) -> bool:
    """줄 전체를 덮는 투명 버튼이 있는 누를 수 있는 줄 (CSS: `st-key-home_click_*`, PRD 16.2절)."""
    with st.container(key=f"home_click_{key}"):
        st.markdown(html, unsafe_allow_html=True)
        return st.button(label, key=f"home_go_{key}", width="stretch")


def _render_hero() -> None:
    st.markdown(
        f"<style>.st-key-home_hero {{ background: {_hero_background_css()}; }}</style>",
        unsafe_allow_html=True,
    )
    with st.container(key="home_hero"):
        st.markdown(
            '<div class="wf-home-hero-text">'
            '<div class="wf-home-hero-kicker">산불 이후, 숲의 회복을 함께 관리하는</div>'
            '<div class="wf-home-hero-title">산불 피해지 복원·복구 <span>관리 시스템</span></div>'
            '<div class="wf-home-hero-desc">산불 피해지역의 복원·복구 현황과 진행 상황을 한눈에 확인하고,<br>'
            "산림의 회복 과정을 체계적으로 관리하는 서비스입니다.</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        b1, b2, _ = device_columns([1.25, 1.1, 3.2])  # 모바일: 버튼 세로로 꽉 차게 (PRD 17.4절)
        with b1:
            _nav_button("🗺️ 피해지역 지도 보기 ›", "progress", key="home_hero_map", width="stretch")
        with b2:
            _nav_button("복원·복구 현황 확인 ›", "records", key="home_hero_records", width="stretch")


def _render_cards() -> None:
    authed = is_authenticated()
    with st.container(key="home_cards"):
        cols = device_columns(4)  # 모바일: 한 줄에 카드 하나
        for col, (dest, icon, title, desc, locked) in zip(cols, CARDS):
            with col, st.container(key=f"home_card_{dest}"):
                lock = '<span class="wf-home-card-lock">🔒</span>' if locked and not authed else ""
                st.markdown(
                    '<div class="wf-home-card">'
                    f'<div class="wf-home-card-icon">{icon}</div>'
                    f'<div class="wf-home-card-body"><div class="wf-home-card-title">{title}{lock}</div>'
                    f'<div class="wf-home-card-desc">{desc}</div>'
                    f'<div class="wf-home-card-dest">{card_destination(dest, authed)}</div></div>'
                    '<div class="wf-home-card-arrow">›</div>'
                    "</div>",
                    unsafe_allow_html=True,
                )
                # 카드 전체를 덮는 투명 버튼 (CSS: .st-key-home_card_*) — 카드 어디를 눌러도 이동
                _nav_button(f"{title} 열기", dest, key=f"home_go_{dest}", width="stretch")


def _build_donut(counts: dict[int, int]) -> go.Figure:
    total = sum(counts[s] for s, _, _ in DONUT_PARTS)
    fig = go.Figure(
        go.Pie(
            labels=[label for _, label, _ in DONUT_PARTS],
            values=[counts[s] for s, _, _ in DONUT_PARTS],
            marker=dict(colors=[c for _, _, c in DONUT_PARTS], line=dict(color="#FFFFFF", width=2)),
            hole=0.62, sort=False, direction="clockwise", textinfo="none",
            hovertemplate="%{label}: %{value}개소 (%{percent:.1%})<extra></extra>",
        )
    )
    fig.update_layout(
        height=190, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
        annotations=[dict(text=f"전체<br><b>{total:,}개소</b>", showarrow=False, font=dict(size=14, color="#1A1C1E"))],
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _render_progress_panel(enriched: pd.DataFrame) -> None:
    counts = progress_counts(enriched)
    total = sum(counts[s] for s in (1, 2, 3))
    with st.container(key="home_panel_progress"):
        st.markdown('<div class="wf-home-panel-title">🌱 복원 진행 현황</div>', unsafe_allow_html=True)
        if total == 0:
            st.info("아직 복원·복구 기록이 없습니다.")
            if st.button(f"미착수 산불 {counts[0]:,}건 보기 ›", key="home_go_stage_0_empty", type="tertiary"):
                open_status_map(stage="0")
                st.rerun()
            return
        left, right = device_columns([1, 1.25], vertical_alignment="center")  # 모바일: 도넛 위, 범례 아래
        with left:
            st.plotly_chart(_build_donut(counts), width="stretch", key="home_donut",
                            config={"displayModeBar": False})
        with right, st.container(key="home_legend_list"):
            for s, label, color in (*DONUT_PARTS, NOT_STARTED_PART):
                share = f" ({counts[s] / total * 100:.1f}%)" if s else ""
                unit = "건" if s == 0 else "개소"
                html = (
                    f'<div class="wf-home-legend-row"><span class="wf-home-dot" style="background:{color};"></span>'
                    f'<span>{label}</span><span class="wf-mono">{counts[s]:,}{unit}{share}</span>'
                    '<span class="wf-home-go">›</span></div>'
                )
                if _click_row(f"stage_{s}", html, f"{label} 지도에서 보기"):
                    open_status_map(stage=str(s))
                    st.rerun()
        st.caption(f"도넛은 복원·복구 기록이 있는 {total:,}개소 기준 · 줄을 누르면 해당 단계 피해지를 지도에서 봅니다")


def _render_fires_panel(enriched: pd.DataFrame) -> None:
    with st.container(key="home_panel_fires"):
        h1, h2 = device_columns([2.2, 1], mobile="keep", vertical_alignment="center")
        h1.markdown('<div class="wf-home-panel-title">🔥 주요 산불 현황</div>', unsafe_allow_html=True)
        with h2:
            _nav_button("더보기 ›", "info", key="home_more_fires", type="tertiary")
        with st.container(key="home_fire_list"):
            for i, f in enumerate(top_fires(enriched, 3)):
                text, cls = STAGE_BADGES.get(f["stage"], STAGE_BADGES[0])
                html = (
                    '<div class="wf-home-fire-row">'
                    f'<span class="wf-home-fire-place">{f["place"]} 산불</span>'
                    f'<span class="wf-home-fire-period wf-mono">{f["period"]}</span>'
                    f'<span class="wf-home-badge {cls}">{text}</span>'
                    '<span class="wf-home-go">›</span>'
                    "</div>"
                )
                if _click_row(f"fire_{i}", html, f"{f['place']} 산불 지도에서 보기"):
                    open_status_map(event_id=f["event_id"])
                    st.rerun()
        st.caption("피해 면적이 큰 순서 상위 3건 · 줄을 누르면 지도에서 그 산불을 봅니다")


def build_mini_map(top: pd.DataFrame) -> go.Figure:
    """홈 미니 지도: 지도 타일·WebGL 없이 그리는 SVG 지도(연두 육지·하늘색 바다), 진행도 색 마커 (PRD 13.3절)."""
    levels = progress_levels(top)
    max_area = max(float(top["damage_area_ha"].max()), 1.0) if not top.empty else 1.0
    fig = go.Figure()
    for idx, (label, color) in enumerate(PROGRESS_LEVELS):
        part = top[levels == idx]
        if part.empty:
            continue
        fig.add_trace(
            go.Scattergeo(
                lat=part["lat"], lon=part["lon"], mode="markers", name=label,
                marker=dict(
                    size=[8 + 16 * math.sqrt(max(a, 0.0) / max_area) for a in part["damage_area_ha"]],
                    color=color, line=dict(color="#FFFFFF", width=1.2), opacity=0.9,
                ),
            )
        )
    fig.update_geos(
        projection_type="mercator", lataxis_range=[33.0, 38.9], lonaxis_range=[124.6, 130.9],
        showland=True, landcolor="#CFE8BD", showocean=True, oceancolor="#E3F0F6",
        showcountries=True, countrycolor="#FFFFFF", showcoastlines=True, coastlinecolor="#A9CF94",
        showlakes=False, showframe=False, resolution=50, bgcolor="rgba(0,0,0,0)",
    )
    fig.update_layout(height=215, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                      paper_bgcolor="rgba(0,0,0,0)")
    return fig


def _render_map_panel(enriched: pd.DataFrame) -> None:
    with st.container(key="home_panel_map"):
        h1, h2 = device_columns([2.2, 1], mobile="keep", vertical_alignment="center")
        h1.markdown('<div class="wf-home-panel-title">🗺️ 피해지역 지도</div>', unsafe_allow_html=True)
        with h2:
            _nav_button("지도 보기 ›", "progress", key="home_map_open", type="tertiary")
        top = enriched.sort_values("damage_area_ha", ascending=False).head(10)
        # 지도 전체를 덮는 투명 버튼: 지도 어디를 눌러도 지도 탭으로 (PRD 16.2절)
        with st.container(key="home_click_map"):
            st.plotly_chart(build_mini_map(top), width="stretch", key="home_mini_map",
                            config={"staticPlot": True, "displayModeBar": False})
            if st.button("피해지역 지도 크게 보기", key="home_go_map", width="stretch"):
                open_status_map()
                st.rerun()
        st.caption("피해 면적 상위 10곳 · 색은 복원 진행 정도 · 지도를 누르면 크게 봅니다")


def render(events_df: pd.DataFrame, selected_event: Any = None) -> None:
    """S-00 홈: 소개 → 바로가기 카드 → 현황 요약. 상단 메뉴바는 모든 화면 공통(`app.core.topbar`)."""
    enriched = enrich_events_with_status(events_df)
    _render_hero()
    _render_cards()
    p1, p2, p3 = device_columns([1.15, 1.15, 1])  # 모바일: 현황 요약 3개 세로
    with p1:
        _render_progress_panel(enriched)
    with p2:
        _render_fires_panel(enriched)
    with p3:
        _render_map_panel(enriched)
