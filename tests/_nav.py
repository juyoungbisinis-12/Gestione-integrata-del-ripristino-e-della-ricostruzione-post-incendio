"""검증 스크립트 공통: 상단 메뉴바 클릭 도우미.

T-25 이후 좌측 사이드바가 없어지고 모든 화면이 공통 상단 메뉴바를 쓴다(PRD 15장).
기존 검증이 쓰던 사이드바 메뉴 키(`nav_S-xx`)를 상단 메뉴바 버튼 키로 바꿔 누른다.
하위 메뉴(`st.popover`) 안의 버튼은 AppTest에서 펼치지 않아도 누를 수 있다.
"""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

MAIN = str(Path.cwd() / "app" / "main.py")
# 예전 사이드바 키 → 상단 메뉴바 키
NAV_KEYS = {
    "nav_S-00": "top_home",
    "nav_S-03": "top_login",
    "nav_S-08": "top_S-08",
    "nav_S-04": "top_S-04",
    "nav_S-05": "top_S-05",
    "nav_S-06": "top_S-06",
}
TAB_KEYS = {
    "🗺️ 피해지 지도 · 복원 진행도": "top_status_map",
    "📈 연도·지역별 산불 발생 통계": "top_status_stats",
    "📄 전문가 복원·복구 기록": "top_status_records",
}


def open_app(timeout: int = 120, page: str = "S-01") -> AppTest:
    """앱을 지정 화면에서 시작한다.

    T-23 이후 첫 화면은 홈(S-00)이다(PRD 13.5절). 기존 검증은 S-01에서 시작하던 흐름을 그대로 쓰도록
    시작 화면을 세션에 미리 넣고 실행한다(홈 자체는 verify_t23_home.py가 검증).
    """
    at = AppTest.from_file(MAIN, default_timeout=timeout)
    at.session_state["current_page"] = page
    return at.run()


def top_key(at, key: str) -> str:
    """예전 사이드바 키를 상단 메뉴바 키로 바꾼다. `nav_S-01`은 마지막으로 열린 현황 탭(없으면 지도 탭)."""
    if key == "nav_S-01":
        tab = at.session_state["home_tab"] if "home_tab" in at.session_state else None
        return TAB_KEYS.get(tab, "top_status_map")
    return NAV_KEYS.get(key, key)


UNAUTH_LABEL = "👤 기관 인증"  # 상단 메뉴바 인증 버튼 (미인증), 인증 시 "✓ {기관} · {이름}" (PRD 15.1절)


def auth_label(at) -> str:
    """인증 상태 표시 = 상단 메뉴바 인증 버튼 글자 (T-28: 컨텍스트 바 인증 칸 제거)."""
    return at.button(key="top_login").label


def logout_via_auth(at):
    """T-28: 컨텍스트 바 `로그아웃`이 없어졌으므로 S-03의 로그아웃 버튼으로 로그아웃하고 원래 화면으로 돌아간다."""
    prev = at.session_state["current_page"]
    at.button(key="top_login").click().run()
    at.button(key="auth_logout").click().run()
    at.session_state["current_page"] = prev
    return at.run()


def click_nav(at, key: str):
    """상단 메뉴바의 메뉴(예전 사이드바 키 `nav_S-xx` 또는 `top_*` 키)를 누른다."""
    return at.button(key=top_key(at, key)).click().run()
