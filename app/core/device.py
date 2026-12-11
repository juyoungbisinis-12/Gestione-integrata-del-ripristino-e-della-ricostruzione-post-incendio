"""PC 버전·모바일 버전 구분 (PRD 17장, FR-16).

Streamlit은 화면 너비를 Python에서 알 수 없으므로 접속 기기 정보(User-Agent)로 버전을 고르고,
주소 `?view=mobile|pc`와 화면 맨 아래 전환 버튼으로 바꿀 수 있게 한다.
화면 코드는 한 벌이며, 열 배치를 `columns()`로 만들면 모바일 버전에서 세로로 쌓이거나 2열 격자가 된다.
"""

from __future__ import annotations

import re
from typing import Any, Final

import streamlit as st

PC: Final[str] = "pc"
MOBILE: Final[str] = "mobile"
VIEW_MODES: Final[tuple[str, ...]] = (PC, MOBILE)
VIEW_SESSION_KEY: Final[str] = "view_mode"
VIEW_QUERY_KEY: Final[str] = "view"
# 휴대폰·태블릿 (PRD 17.2절): iPhone·iPod·iPad(구형 UA)·Android(휴대폰·태블릿)·Mobi(기타 휴대폰 브라우저)
_MOBILE_UA: Final[re.Pattern[str]] = re.compile(r"iPhone|iPod|iPad|Android|Mobi", re.IGNORECASE)

TOGGLE_LABELS: Final[dict[str, str]] = {
    PC: "📱 모바일 화면으로 보기",
    MOBILE: "🖥️ PC 화면으로 보기",
}


def detect_from_user_agent(user_agent: str | None) -> str:
    """User-Agent로 버전을 판별한다 (UI 독립 순수 함수). 값이 없으면 PC."""
    return MOBILE if user_agent and _MOBILE_UA.search(user_agent) else PC


def resolve_view_mode(query_view: str | None, session_view: str | None, user_agent: str | None) -> str:
    """버전 결정 우선순위 (PRD 17.2절): 주소 `view` → 세션에서 고른 버전 → User-Agent → PC."""
    if query_view in VIEW_MODES:
        return str(query_view)
    if session_view in VIEW_MODES:
        return str(session_view)
    return detect_from_user_agent(user_agent)


def _user_agent() -> str | None:
    try:
        return st.context.headers.get("User-Agent")
    except Exception:  # noqa: BLE001 — 테스트 실행기 등 헤더가 없는 환경
        return None


def init_view_mode() -> str:
    """이번 실행의 버전을 정해 세션에 기억하고 반환한다 (매 실행 맨 처음 호출)."""
    query_view = st.query_params.get(VIEW_QUERY_KEY)
    mode = resolve_view_mode(query_view, st.session_state.get(VIEW_SESSION_KEY), _user_agent())
    st.session_state[VIEW_SESSION_KEY] = mode
    return mode


def is_mobile() -> bool:
    return st.session_state.get(VIEW_SESSION_KEY) == MOBILE


def set_view_mode(mode: str) -> None:
    """버전을 바꾼다. 주소 `view` 값도 바꿔 새로고침해도 유지된다 (화면·선택 대상지·조회 조건은 그대로)."""
    if mode not in VIEW_MODES:
        raise ValueError(f"알 수 없는 화면 버전입니다: {mode}")
    st.session_state[VIEW_SESSION_KEY] = mode
    st.query_params[VIEW_QUERY_KEY] = mode


def render_view_toggle() -> None:
    """맨 아래 전환 버튼: PC ↔ 모바일 (PRD 17.2절)."""
    current = MOBILE if is_mobile() else PC
    if st.button(TOGGLE_LABELS[current], key="view_toggle", type="tertiary"):
        set_view_mode(PC if current == MOBILE else MOBILE)
        st.rerun()


def columns(spec: int | list[float] | tuple[float, ...], *, mobile: int | str = 1, **kwargs: Any) -> list[Any]:
    """버전별 열 배치 (PRD 17.3절).

    - PC 버전: `st.columns(spec, **kwargs)` 그대로.
    - 모바일 버전 `mobile=1`(기본): 열 대신 위에서 아래로 쌓이는 칸을 돌려준다(입력칸·카드·패널).
    - 모바일 버전 `mobile=N`(2 이상): 한 줄에 N칸씩 접히지 않는 격자(KPI·짧은 버튼 묶음).
    - 모바일 버전 `mobile="keep"`: PC와 같은 비율로 한 줄 유지(제목 + 작은 배지 같은 짧은 줄).
    """
    if not is_mobile():
        return list(st.columns(spec, **kwargs))
    n = spec if isinstance(spec, int) else len(spec)
    if mobile == "keep":
        return list(st.columns(spec, wrap=False, **kwargs))
    if mobile == 1:
        return [st.container() for _ in range(n)]
    per_row = int(mobile)
    row_kwargs = {k: v for k, v in kwargs.items() if k in ("gap", "vertical_alignment")}
    cells: list[Any] = []
    for start in range(0, n, per_row):
        row = st.columns(per_row, wrap=False, **row_kwargs)
        cells.extend(row[: n - start])
    return cells
