"""UI 디자인 토큰, 공통 CSS 스타일 및 배지/카드 렌더링 헬퍼."""

from __future__ import annotations

from typing import Final

import streamlit as st

TOKENS: Final[dict[str, str]] = {
    "primary": "#022448",
    "primary_container": "#1E3A5F",
    "secondary": "#2C694E",
    "secondary_container": "#AEEECB",
    "on_secondary_container": "#003824",
    "accent": "#C85A17",
    "accent_container": "#FFEDE6",
    "on_accent_container": "#7A3000",
    "surface": "#FAF9FC",
    "surface_card": "#FFFFFF",
    "surface_low": "#F4F3F7",
    "surface_container": "#EEEDF1",
    "border": "#C4C6CF",
    "text": "#1A1C1E",
    "text_muted": "#43474E",
    "error": "#BA1A1A",
    "error_container": "#FFDAD6",
}


def inject_global_styles() -> None:
    """UI 설계서의 색상·타이포그래피·컴포넌트 스타일을 Streamlit 전역 CSS로 주입한다."""
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+KR:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {{
            font-family: 'IBM Plex Sans KR', -apple-system, BlinkMacSystemFont, sans-serif;
            color: {TOKENS['text']};
        }}

        .stApp {{
            background-color: {TOKENS['surface']};
        }}

        /* 기본 Streamlit 페이지 상단 여백 정리 */
        .block-container {{
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }}

        /* 공통 상단 메뉴바 (PRD 15장) — 좌측 사이드바는 모든 화면에서 쓰지 않는다 */
        section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
        [data-testid="stExpandSidebarButton"] {{ display: none !important; }}
        .block-container {{ padding-top: 0.6rem; max-width: 1360px; }}
        .st-key-wf_topbar {{
            background: #FFFFFF; border-radius: 14px; padding: 0.45rem 1.1rem; margin-bottom: 0.6rem;
            box-shadow: 0 1px 6px rgba(20, 50, 30, 0.08);
        }}
        .st-key-wf_topbar button[kind="tertiary"] p {{ font-size: 1rem; font-weight: 600; color: #1A1C1E; }}
        .st-key-wf_topbar button[kind="tertiary"]:hover p {{ color: #1F5B3A; }}
        /* 로고 = 홈 링크 (PRD 15.1절): 로고 위를 덮는 투명 버튼 */
        .st-key-top_logo_link {{ position: relative; gap: 0; }}
        .st-key-top_logo_link .stElementContainer:has(.stButton) {{ position: absolute; inset: 0; z-index: 3; margin: 0; }}
        .st-key-top_logo_link .stButton, .st-key-top_logo_link .stButton > button {{ width: 100%; height: 100%; min-height: 0; }}
        .st-key-top_logo_link .stButton > button {{ opacity: 0; cursor: pointer; }}
        .st-key-top_login button {{ border: 1.5px solid #1F5B3A; border-radius: 9999px; background: #FFFFFF; }}
        .st-key-top_login button p {{ color: #1F5B3A; font-weight: 700; white-space: nowrap; }}
        /* 인증 상태 로그아웃 (이름 버튼 오른쪽, PRD 15.1절) */
        .st-key-top_logout button p {{ color: #5A5F66; font-weight: 600; white-space: nowrap; }}
        .st-key-top_logout button:hover p {{ color: #B3261E; }}
        /* 펼친 하위 메뉴 항목 */
        [data-testid="stPopoverBody"] .stButton > button {{ justify-content: flex-start; border-radius: 8px; }}
        [data-testid="stPopoverBody"] .stButton > button[kind="primary"] {{ background: #1F5B3A; border-color: #1F5B3A; }}

        /* (사용 중지) 좌측 네비게이션 사이드바 (Deep Navy #022448) */
        section[data-testid="stSidebar"] {{
            background-color: {TOKENS['primary']};
            border-right: 1px solid {TOKENS['border']};
        }}
        section[data-testid="stSidebar"] * {{
            color: #FFFFFF;
        }}
        section[data-testid="stSidebar"] .stButton > button {{
            width: 100%;
            justify-content: flex-start;
            text-align: left;
            background-color: transparent;
            border: 1px solid rgba(255, 255, 255, 0.14);
            color: #FFFFFF;
            border-radius: 4px;
            font-weight: 500;
            padding: 0.5rem 0.75rem;
        }}
        section[data-testid="stSidebar"] .stButton > button:hover {{
            background-color: {TOKENS['primary_container']};
            border-color: rgba(255, 255, 255, 0.35);
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
            background-color: #FFFFFF;
            color: {TOKENS['primary']};
            border-color: #FFFFFF;
            font-weight: 700;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] p {{
            color: {TOKENS['primary']};
        }}

        /* 사이드바 브랜드 로고 카드 (PRD 12.3절): 남색 배경 위에서 로고 원래 색이 보이도록 흰 바탕 */
        section[data-testid="stSidebar"] .st-key-sidebar_brand {{
            background: #FFFFFF;
            border-radius: 10px;
            padding: 0.55rem 0.6rem;
        }}

        /* 좌측 메뉴 묶음 (📝 산불 및 복원·복구 정보 입력 ▸/▾ → 펼치면 산불 발생 등록·1·2·3단계, PRD 11.6·11.7절) */
        section[data-testid="stSidebar"] [class*="st-key-nav_sub_"] {{
            margin-left: 0.55rem;
            padding-left: 0.65rem;
            border-left: 2px solid rgba(255, 255, 255, 0.28);
        }}

        /* 카드 & 메트릭 스타일 */
        .wf-card {{
            background-color: {TOKENS['surface_card']};
            border: 1px solid {TOKENS['border']};
            border-radius: 6px;
            padding: 1rem 1.25rem;
        }}
        .wf-kpi-title {{
            font-size: 0.88rem;
            font-weight: 600;
            color: {TOKENS['text_muted']};
        }}
        .wf-kpi-value {{
            font-family: 'IBM Plex Mono', monospace;
            font-size: 1.65rem;
            font-weight: 600;
            font-variant-numeric: tabular-nums;
            color: {TOKENS['text']};
            margin: 0.25rem 0;
        }}
        .wf-kpi-sub {{
            font-size: 0.8rem;
            color: {TOKENS['text_muted']};
        }}
        .wf-mono {{
            font-family: 'IBM Plex Mono', monospace;
            font-variant-numeric: tabular-nums;
        }}
        .wf-badge {{
            display: inline-flex;
            align-items: center;
            gap: 0.25rem;
            padding: 0.15rem 0.55rem;
            border-radius: 9999px;
            font-size: 0.76rem;
            font-weight: 600;
            white-space: nowrap;
        }}
        .wf-badge-neutral {{
            background-color: {TOKENS['surface_container']};
            color: {TOKENS['text_muted']};
        }}
        .wf-badge-accent {{
            background-color: {TOKENS['accent_container']};
            color: {TOKENS['on_accent_container']};
        }}
        .wf-badge-success {{
            background-color: {TOKENS['secondary_container']};
            color: {TOKENS['on_secondary_container']};
        }}
        .wf-badge-primary {{
            background-color: {TOKENS['primary']};
            color: #FFFFFF;
        }}
        .wf-context-target {{
            font-size: 0.85rem;
            color: {TOKENS['text']};
            margin-top: 0.15rem;
        }}
        .wf-context-bar {{
            background-color: {TOKENS['surface_card']};
            border: 1px solid {TOKENS['border']};
            border-radius: 6px;
            padding: 0.85rem 1.15rem;
            margin-bottom: 1rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


HOME_GREEN: Final[str] = "#1F5B3A"  # 홈 시안의 진한 초록 (버튼·강조)


def inject_home_styles() -> None:
    """홈(S-00) 전용 스타일 (PRD 13장): 사이드바 숨김, 상단 메뉴바, 소개 영역, 카드, 현황 패널."""
    st.markdown(
        f"""
        <style>
        .stApp {{ background-color: #F3F6F2; }}

        /* 소개 영역 (배경은 s00_home이 사진/그라데이션으로 지정) */
        .st-key-home_hero {{
            border-radius: 18px; padding: 3.2rem 3.2rem 5.6rem; margin-top: 0.4rem;
            min-height: 430px; justify-content: center;
        }}
        .wf-home-hero-kicker {{ color: #F1F7EE; font-size: 1.45rem; font-weight: 600; }}
        .wf-home-hero-title {{
            color: #FFFFFF; font-size: 3.6rem; font-weight: 800; line-height: 1.15;
            letter-spacing: -0.02em; margin: 0.35rem 0 0.9rem;
        }}
        .wf-home-hero-title span {{ color: #A6E07F; }}
        .wf-home-hero-desc {{ color: #EEF5EA; font-size: 1.15rem; line-height: 1.7; margin-bottom: 1.4rem; }}
        .st-key-home_hero_map button {{
            background: {HOME_GREEN}; border: 2px solid #A6E07F; border-radius: 9999px; padding: 0.6rem 1rem;
        }}
        .st-key-home_hero_map button p {{ color: #FFFFFF; font-weight: 700; font-size: 1.05rem; }}
        .st-key-home_hero_records button {{
            background: #FFFFFF; border: none; border-radius: 9999px; padding: 0.6rem 1rem;
        }}
        .st-key-home_hero_records button p {{ color: {HOME_GREEN}; font-weight: 700; font-size: 1.05rem; }}

        /* 바로가기 카드 4개: 소개 영역 아래쪽에 겹쳐 올린다. 카드 전체가 투명 버튼으로 덮여 있다 */
        .st-key-home_cards {{ margin-top: -4.2rem; padding: 0 1.2rem; position: relative; z-index: 2; }}
        [class*="st-key-home_card_"] {{
            position: relative; background: #FFFFFF; border-radius: 16px; padding: 1.15rem 1.1rem;
            box-shadow: 0 4px 16px rgba(20, 50, 30, 0.10); min-height: 128px; transition: box-shadow .15s, transform .15s;
        }}
        [class*="st-key-home_card_"]:hover {{ box-shadow: 0 8px 22px rgba(20, 50, 30, 0.18); transform: translateY(-2px); }}
        [class*="st-key-home_card_"] .stElementContainer:has(.stButton) {{
            position: absolute; inset: 0; z-index: 3; margin: 0;
        }}
        [class*="st-key-home_card_"] .stButton, [class*="st-key-home_card_"] .stButton > button {{
            width: 100%; height: 100%;
        }}
        [class*="st-key-home_card_"] .stButton > button {{ opacity: 0; cursor: pointer; }}
        .wf-home-card {{ display: flex; gap: 0.85rem; align-items: flex-start; }}
        .wf-home-card-icon {{
            flex: 0 0 52px; height: 52px; border-radius: 50%; background: #EEF5EA;
            display: flex; align-items: center; justify-content: center; font-size: 1.55rem;
        }}
        .wf-home-card-body {{ flex: 1; }}
        .wf-home-card-title {{ font-size: 1.18rem; font-weight: 700; color: #1A1C1E; }}
        .wf-home-card-lock {{ float: right; font-size: 0.95rem; }}
        .wf-home-card-desc {{ font-size: 0.9rem; color: #5A5F66; margin-top: 0.3rem; line-height: 1.5; }}
        .wf-home-card-arrow {{ font-size: 1.6rem; color: #5A5F66; align-self: center; }}
        .wf-home-card-dest {{ font-size: 0.8rem; color: {HOME_GREEN}; font-weight: 700; margin-top: 0.45rem; }}

        /* 현황 요약 안의 누를 수 있는 줄·미니 지도 (PRD 16.2절): 투명 버튼이 줄 전체를 덮는다 */
        .st-key-home_legend_list, .st-key-home_fire_list {{ gap: 0; }}
        [class*="st-key-home_click_"] {{
            position: relative; border-radius: 10px; gap: 0; transition: background .12s;
        }}
        [class*="st-key-home_click_"]:hover {{ background: #F3F8F0; }}
        [class*="st-key-home_click_"] .stElementContainer:has(.stButton) {{
            position: absolute; inset: 0; z-index: 3; margin: 0;
        }}
        [class*="st-key-home_click_"] .stButton, [class*="st-key-home_click_"] .stButton > button {{
            width: 100%; height: 100%; min-height: 0;
        }}
        [class*="st-key-home_click_"] .stButton > button {{ opacity: 0; cursor: pointer; }}
        [class*="st-key-home_click_"] .stMarkdown p {{ margin-bottom: 0; }}
        .wf-home-legend-row .wf-home-go, .wf-home-fire-row .wf-home-go {{ color: #8A8F98; font-size: 1.05rem; }}

        /* 현황 요약 패널 3개 */
        [class*="st-key-home_panel_"] {{
            background: #FFFFFF; border-radius: 16px; padding: 1.1rem 1.2rem; margin-top: 1.2rem;
            box-shadow: 0 2px 10px rgba(20, 50, 30, 0.07); min-height: 330px;
        }}
        [class*="st-key-home_panel_"] button[kind="tertiary"] {{ float: right; }}
        [class*="st-key-home_panel_"] .stElementContainer:has(button[kind="tertiary"]) {{ align-items: flex-end; }}
        .wf-home-panel-title {{ font-size: 1.15rem; font-weight: 700; color: #1A1C1E; }}
        .wf-home-legend-row {{
            display: grid; grid-template-columns: 14px 1fr auto 12px; gap: 0.5rem; align-items: center;
            font-size: 0.9rem; padding: 0.38rem 0.3rem;
        }}
        .wf-home-dot {{ width: 12px; height: 12px; border-radius: 3px; display: inline-block; }}
        .wf-home-fire-row {{
            display: grid; grid-template-columns: 1fr auto auto 12px; gap: 0.7rem; align-items: center;
            padding: 0.7rem 0.3rem; border-top: 1px solid #ECEFEA; font-size: 0.92rem;
        }}
        .wf-home-fire-place {{ font-weight: 600; }}
        .wf-home-fire-period {{ color: #43474E; font-size: 0.8rem; white-space: nowrap; }}
        .wf-home-badge {{ padding: 0.18rem 0.6rem; border-radius: 9999px; font-size: 0.76rem; font-weight: 700; white-space: nowrap; }}
        .wf-home-badge-none {{ background: #EEEDF1; color: #43474E; }}
        .wf-home-badge-s1 {{ background: #FFEDE6; color: #7A3000; }}
        .wf-home-badge-s2 {{ background: #FFF3C4; color: #6B5000; }}
        .wf-home-badge-s3 {{ background: #DDF3D2; color: #1F5B3A; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def inject_mobile_styles() -> None:
    """모바일 버전 전용 스타일 (PRD 17.3·17.4절): 폭 640px, 여백·글자 축소, 홈 소개·카드 세로 배치."""
    st.markdown(
        f"""
        <style>
        .block-container {{
            max-width: 640px !important; padding-left: 0.75rem !important; padding-right: 0.75rem !important;
            padding-top: 0.4rem !important; padding-bottom: 1.5rem !important;
        }}
        /* 상단: 로고 + ☰ */
        .st-key-wf_topbar {{ padding: 0.3rem 0.7rem; border-radius: 12px; margin-bottom: 0.5rem; }}
        .st-key-top_menu_mobile_wrap button {{ border: 1.5px solid #1F5B3A; border-radius: 10px; }}
        .st-key-top_menu_mobile_wrap button p {{ color: #1F5B3A; font-weight: 700; font-size: 1.05rem; white-space: nowrap; }}
        .wf-mobile-menu-head {{ font-size: 0.78rem; font-weight: 700; color: #5A5F66; margin: 0.45rem 0 0.1rem; }}
        /* 컨텍스트 바·KPI */
        .wf-context-target {{ font-size: 0.8rem; }}
        .wf-kpi-title {{ font-size: 0.78rem; }}
        .wf-kpi-value {{ font-size: 1.15rem; }}
        .wf-kpi-sub {{ font-size: 0.74rem; }}
        .wf-card {{ padding: 0.6rem 0.75rem; }}
        h4 {{ font-size: 1.1rem !important; }}
        /* 한국어는 단어 중간에서 줄바꿈하지 않게 */
        .st-key-home_hero, .wf-home-card-desc, .wf-kpi-sub, [data-testid="stCaptionContainer"] {{ word-break: keep-all; }}
        /* 홈 소개 영역 */
        .st-key-home_hero {{ padding: 1.6rem 1.15rem 1.4rem !important; min-height: 0 !important; border-radius: 14px; }}
        .wf-home-hero-kicker {{ font-size: 0.9rem; letter-spacing: -0.02em; }}
        .wf-home-hero-title {{ font-size: 1.9rem; margin: 0.25rem 0 0.6rem; }}
        .wf-home-hero-desc {{ font-size: 0.88rem; line-height: 1.6; margin-bottom: 0.9rem; }}
        /* 홈 카드: 소개 영역에 겹치지 않고 한 줄에 하나 */
        .st-key-home_cards {{ margin-top: 0.7rem !important; padding: 0 !important; }}
        [class*="st-key-home_card_"] {{ min-height: 0 !important; padding: 0.8rem 0.9rem !important; border-radius: 14px; }}
        .wf-home-card-icon {{ flex: 0 0 42px; height: 42px; font-size: 1.25rem; }}
        .wf-home-card-title {{ font-size: 1.02rem; }}
        .wf-home-card-desc {{ font-size: 0.84rem; }}
        [class*="st-key-home_panel_"] {{ min-height: 0 !important; margin-top: 0.8rem; padding: 0.9rem 0.95rem; }}
        /* 주요 산불 줄: 기간을 지역 아래 줄로 */
        .wf-home-fire-row {{
            grid-template-columns: 1fr auto 12px; grid-template-areas: "place badge go" "period badge go"; row-gap: 0.1rem;
        }}
        .wf-home-fire-row .wf-home-fire-place {{ grid-area: place; }}
        .wf-home-fire-row .wf-home-fire-period {{ grid-area: period; }}
        .wf-home-fire-row .wf-home-badge {{ grid-area: badge; }}
        .wf-home-fire-row .wf-home-go {{ grid-area: go; }}
        /* 표·차트가 화면 밖으로 넘치지 않게 */
        [data-testid="stDataFrame"], [data-testid="stPlotlyChart"] {{ max-width: 100%; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


_LANG_IFRAME_TITLE: Final[str] = "wf-page-language"
_PAGE_LANGUAGE_SCRIPT: Final[str] = """
<script>
(() => {
  const doc = (window.parent || window).document;
  const root = doc.documentElement;
  root.setAttribute("lang", "ko");
  root.setAttribute("translate", "no");
  root.classList.add("notranslate");
  if (!doc.head.querySelector('meta[name="google"][content="notranslate"]')) {
    const meta = doc.createElement("meta");
    meta.name = "google";
    meta.content = "notranslate";
    doc.head.appendChild(meta);
  }
})();
</script>
"""


def inject_page_language() -> None:
    """문서 언어를 한국어로 선언하고 브라우저 자동 번역을 막는다 (FR-14, PRD 10장).

    Streamlit 기본 index.html은 lang="en"이라 Chrome·Edge가 한국어 화면을 자동 번역하며
    '피해조사' → '손해조사'처럼 용어를 바꾼다. 패키지 파일은 건드리지 않고 실행 시 속성을 적용한다.
    st.html은 <script>를 DOM에 넣기만 하고 실행하지 않으므로, 같은 출처 iframe(st.iframe)에서
    부모 문서에 적용한다. 스크립트 iframe의 요소 컨테이너는 CSS로 숨겨 레이아웃 공백을 없앤다.
    """
    st.markdown(
        f'<style>.stElementContainer:has(> iframe[title="{_LANG_IFRAME_TITLE}"]){{display:none;}}</style>',
        unsafe_allow_html=True,
    )
    st.iframe(_PAGE_LANGUAGE_SCRIPT, height=1, alt=_LANG_IFRAME_TITLE)


def stage_badge_html(stage_num: int, stage_label: str) -> str:
    """복원 단계 번호에 맞는 스타일 배지 HTML을 반환한다."""
    if stage_num == 3:
        cls = "wf-badge-success"
    elif stage_num in (1, 2):
        cls = "wf-badge-accent"
    else:
        cls = "wf-badge-neutral"
    return f'<span class="wf-badge {cls}">{stage_label}</span>'
