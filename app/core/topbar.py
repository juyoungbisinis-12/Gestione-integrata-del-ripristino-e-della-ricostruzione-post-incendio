"""모든 화면 공통 상단 메뉴바 (PRD 15장).

[로고] 홈 · 산불 발생 · 복원·복구 현황 ▾ · 산불 및 복원·복구 정보 입력 ▾ · [👤 기관 인증]
하위 메뉴는 클릭하면 펼쳐지는 st.popover. 지금 화면이 속한 상단 메뉴에 밑줄, 하위 메뉴에서는 지금 항목을 강조한다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import streamlit as st

from app.core.auth import get_current_expert, is_authenticated, logout_expert
from app.core.navigation import (
    HOME_TAB_KEY,
    HOME_TAB_PENDING_KEY,
    HOME_TABS,
    INPUT_GROUP_PAGES,
    INPUT_MENU_LABEL,
    PAGE_META,
    STATUS_MENU_LABEL,
    navigate_to,
    open_status_tab,
)

LOGO_PATH: Final[Path] = Path(__file__).resolve().parents[1] / "assets" / "logo.png"
HOME_PAGE: Final[str] = "S-00"
STATUS_PAGE: Final[str] = "S-01"
AUTH_PAGE: Final[str] = "S-03"


def current_section(page: str) -> str:
    """지금 화면이 속한 상단 메뉴 (밑줄 강조 대상): home · status · input · login."""
    if page == HOME_PAGE:
        return "home"
    if page == STATUS_PAGE:
        return "status"
    if page in INPUT_GROUP_PAGES:
        return "input"
    return "login"


def _active_css(section: str) -> str:
    target = {
        "home": ".st-key-top_home button",
        "status": '[class*="st-key-top_menu_status"] button',
        "input": '[class*="st-key-top_menu_input"] button',
        "login": ".st-key-top_login button",
    }[section]
    if section == "login":
        return f"<style>{target} {{ background: #EAF4E4 !important; }}</style>"
    return (
        f"<style>.st-key-wf_topbar {target} {{ border-bottom: 3px solid #1F5B3A !important; border-radius: 0; }}"
        f".st-key-wf_topbar {target} p {{ color: #1F5B3A !important; }}</style>"
    )


def _open_tab() -> tuple[str, int]:
    # 방금 하위 메뉴로 고른 탭은 아직 대기 값이다(S-01이 탭을 그릴 때 적용) → 대기 값을 먼저 본다
    open_tab = st.session_state.get(HOME_TAB_PENDING_KEY) or st.session_state.get(HOME_TAB_KEY, HOME_TABS["map"])
    tab_index = list(HOME_TABS.values()).index(open_tab) if open_tab in HOME_TABS.values() else 0
    return open_tab, tab_index


def _logo_link(width: int) -> None:
    """로고 = 홈 링크 (PRD 15.1절): 로고 위를 덮는 투명 버튼 (CSS: .st-key-top_logo_link)."""
    with st.container(key="top_logo_link"):
        if LOGO_PATH.is_file():
            st.image(str(LOGO_PATH), width=width)
        else:
            st.markdown("**🌲 산불 피해지 복원·복구 관리 시스템**")
        if st.button("홈으로 가기", key="top_logo", width="stretch"):
            navigate_to(HOME_PAGE)
            st.rerun()


def _logout_button() -> None:
    if st.button("로그아웃", key="top_logout", type="tertiary", width="stretch"):
        st.session_state.pop("auth_flash", None)  # 인증 완료 안내가 남지 않게
        logout_expert()
        st.rerun()


def _render_mobile_topbar(current_page: str) -> None:
    """모바일 버전 상단 (PRD 17.3절): 작은 로고 + `☰ 메뉴` 한 개. 펼치면 전체 메뉴 세로 목록.

    버튼 키는 PC 메뉴바와 같다(`top_home`·`top_status_*`·`top_S-xx`·`top_login`·`top_logout`) —
    한 번에 한 버전만 그리므로 겹치지 않고, 이동 동작도 PC와 똑같다.
    """
    open_tab, tab_index = _open_tab()
    expert = get_current_expert() if is_authenticated() else None
    with st.container(key="wf_topbar"):
        logo_c, menu_c = st.columns([3, 1.25], vertical_alignment="center", wrap=False)
        with logo_c:
            _logo_link(170)
        with menu_c, st.container(key="top_menu_mobile_wrap"):
            # 화면(탭)이 바뀌면 새 팝오버로 그려 펼친 메뉴가 닫히도록 키에 현재 위치를 넣는다
            with st.popover("☰ 메뉴", key=f"top_menu_mobile_{current_page}_{tab_index}", width="stretch"):
                def item(label: str, key: str, active: bool) -> bool:
                    return st.button(label, key=key, type="primary" if active else "secondary", width="stretch")

                if item("🏠 홈", "top_home", current_page == HOME_PAGE):
                    navigate_to(HOME_PAGE)
                    st.rerun()
                st.markdown(f'<div class="wf-mobile-menu-head">{STATUS_MENU_LABEL}</div>', unsafe_allow_html=True)
                for tab, label in HOME_TABS.items():
                    if item(label, f"top_status_{tab}", current_page == STATUS_PAGE and open_tab == label):
                        open_status_tab(tab)
                        st.rerun()
                st.markdown(f'<div class="wf-mobile-menu-head">{INPUT_MENU_LABEL}</div>', unsafe_allow_html=True)
                if not is_authenticated():
                    st.caption("🔒 입력·저장은 기관 인증 후 가능 (조회는 누구나)")
                for pid in INPUT_GROUP_PAGES:
                    if item(PAGE_META[pid]["nav_label"], f"top_{pid}", current_page == pid):
                        navigate_to(pid)
                        st.rerun()
                st.divider()
                label = f"✓ {expert['agency']} · {expert['name']}" if expert else "👤 기관 인증"
                if item(label, "top_login", current_page == AUTH_PAGE):
                    navigate_to(AUTH_PAGE)
                    st.rerun()
                if expert:
                    _logout_button()


def render_topbar(current_page: str, mobile: bool = False) -> None:
    """상단 메뉴바를 그린다. 버튼을 누르면 해당 화면(탭)으로 이동하고 다시 그린다.

    `mobile=True`이면 모바일 버전 상단(로고 + ☰)을 그린다 (PRD 17.3절).
    """
    if mobile:
        _render_mobile_topbar(current_page)
        return
    section = current_section(current_page)
    open_tab, tab_index = _open_tab()
    st.markdown(_active_css(section), unsafe_allow_html=True)

    with st.container(key="wf_topbar"):
        logo_c, home_c, status_c, input_c, _, login_c = st.columns(
            [2.5, 0.55, 2.0, 2.2, 0.25, 2.2], vertical_alignment="center"
        )
        with logo_c:
            _logo_link(260)

        with home_c:
            if st.button("홈", key="top_home", type="tertiary"):
                navigate_to(HOME_PAGE)
                st.rerun()

        # 하위 메뉴: 화면(탭)이 바뀌면 새 팝오버로 그려 펼친 메뉴가 닫히도록 키에 현재 위치를 넣는다
        with status_c, st.popover(STATUS_MENU_LABEL, type="tertiary",
                                  key=f"top_menu_status_{current_page}_{tab_index}"):
            for tab, label in HOME_TABS.items():
                active = current_page == STATUS_PAGE and open_tab == label
                if st.button(label, key=f"top_status_{tab}", type="primary" if active else "secondary",
                             width="stretch"):
                    open_status_tab(tab)
                    st.rerun()

        with input_c, st.popover(INPUT_MENU_LABEL, type="tertiary", key=f"top_menu_input_{current_page}"):
            if not is_authenticated():
                st.caption("🔒 입력·저장은 기관 인증 후 가능 (조회는 누구나)")
            for pid in INPUT_GROUP_PAGES:
                if st.button(PAGE_META[pid]["nav_label"], key=f"top_{pid}",
                             type="primary" if current_page == pid else "secondary", width="stretch"):
                    navigate_to(pid)
                    st.rerun()

        with login_c:
            expert = get_current_expert() if is_authenticated() else None
            if expert:
                # 인증 상태: 이름 버튼(→ S-03) + 바로 로그아웃 버튼 (PRD 15.1절, T-28 추가 요청)
                name_c, out_c = st.columns([2.6, 1], vertical_alignment="center", gap="small")
            else:
                name_c, out_c = st.container(), None
            with name_c:
                label = f"✓ {expert['agency']} · {expert['name']}" if expert else "👤 기관 인증"
                if st.button(label, key="top_login", width="stretch"):
                    navigate_to(AUTH_PAGE)
                    st.rerun()
            if out_c is not None:
                with out_c:
                    _logout_button()
