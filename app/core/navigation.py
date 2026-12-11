"""화면 전환 및 선택된 산불 사건 컨텍스트 관리 유틸리티."""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any, Final

import streamlit as st

PAGE_SESSION_KEY: Final[str] = "current_page"
EVENT_SESSION_KEY: Final[str] = "selected_event_id"
START_PAGE: Final[str] = "S-00"  # 첫 접속 화면 = 홈 (PRD 13.5절)

PAGE_META: Final[dict[str, dict[str, str]]] = {
    "S-00": {
        "nav_label": "🏠 홈",
        "title": "홈",
        "subtitle": "산불 피해지 복원·복구 관리 시스템 첫 화면 — 원하는 기능을 고릅니다",
    },
    "S-01": {
        "nav_label": "📊 산불 발생 · 복원·복구 현황",
        "title": "산불 발생 · 복원·복구 현황",
        "subtitle": "산림청 산불통계(2022–2025 · 2,020건)와 전문가 복원·복구 기록을 지도·통계·기록으로 함께 확인합니다",
    },
    "S-04": {
        "nav_label": "📋 1. 피해 조사·계획",
        "title": "1단계: 피해 조사 및 계획",
        "subtitle": "공공데이터 자동 연동 항목과 현장 피해 강도·응급/항구 면적을 입력합니다",
    },
    "S-05": {
        "nav_label": "🛠️ 2. 복원 실행",
        "title": "2단계: 복원 실행 (자연·인공 복원)",
        "subtitle": "자연복원·인공복원 공법별 배정 면적과 공정 진행률을 등록·관리합니다",
    },
    "S-06": {
        "nav_label": "✅ 3. 사후 관리",
        "title": "3단계: 사후 관리 및 생태 모니터링",
        "subtitle": "복원 완료 이후 식생 활착률, 토양 유실 상태 및 점검 소견을 누적 기록합니다",
    },
    "S-08": {
        "nav_label": "🔥 0. 산불 발생 등록",  # 1·2·3단계와 번호 통일 (PRD 15.1절, T-29)
        "title": "산불 발생 정보 등록",
        "subtitle": "공공 통계에 아직 없는 산불을 기관 인증 사용자가 직접 등록합니다 (등록 즉시 산불 발생 · 복원·복구 현황에 반영)",
    },
    "S-03": {
        "nav_label": "🔐 기관 인증",
        "title": "산림 복원·복구 기관 인증",
        "subtitle": "피해 조사·복원 실행·사후 관리 입력 권한 활성화를 위한 기관 인증",
    },
}

# 「산불 및 복원·복구 정보 입력」 묶음: 산불 발생 등록 → 1·2·3단계 업무 순서 (PRD 11.7절).
# 상단 메뉴바의 하위 메뉴(PRD 15장)·인증 완료 바로가기(11.8절)·Stepper 표시 화면(11.9절)이 함께 쓴다.
INPUT_GROUP_TITLE: Final[str] = "📝 산불 및 복원·복구 정보 입력"
INPUT_GROUP_PAGES: Final[tuple[str, ...]] = ("S-08", "S-04", "S-05", "S-06")
# 상단 메뉴바 (PRD 15.1절): 하위 메뉴가 있는 두 묶음의 이름
STATUS_MENU_LABEL: Final[str] = "산불 발생 · 복원·복구 현황"
INPUT_MENU_LABEL: Final[str] = "산불 및 복원·복구 정보 입력"
# 상단 Quick Stepper: 정보 입력 화면에서만 보이는 4단계 (PRD 11.9절). 0단계 = 산불 발생 정보 등록(S-08)
STEPPER_STEPS: Final[tuple[tuple[str, str], ...]] = (
    ("S-08", "00 산불정보입력"),
    ("S-04", "01 피해조사"),
    ("S-05", "02 복원실행"),
    ("S-06", "03 사후관리"),
)

# S-01 「산불 발생 · 복원·복구 현황」 탭 (PRD 11.2절). 탭 상태는 HOME_TAB_KEY 위젯 키로 세션에 유지된다.
HOME_TAB_KEY: Final[str] = "home_tab"
HOME_TAB_PENDING_KEY: Final[str] = "_home_tab_pending"
HOME_TABS: Final[dict[str, str]] = {
    "map": "🗺️ 피해지 지도 · 복원 진행도",
    "stats": "📈 연도·지역별 산불 발생 통계",
    "records": "📄 전문가 복원·복구 기록",
}
# 다른 화면에 다녀와도 유지할 S-01 위젯 상태 (공통 필터·기록 검색어·열린 탭, PRD 11.2절)
HOME_PERSIST_KEYS: Final[tuple[str, ...]] = (
    "dash_year", "dash_sido", "dash_source", "dash_keyword",
    "map_area_band", "map_stage", "map_method", "rec_keyword", HOME_TAB_KEY,
)
# 통합 전 화면 ID → S-01 탭 (기존 이동 경로 호환)
PAGE_ALIASES: Final[dict[str, str]] = {"S-02": "map", "S-07": "records"}


def _resolve_state(state: MutableMapping[str, Any] | None) -> MutableMapping[str, Any]:
    return st.session_state if state is None else state


def init_navigation_state(
    default_event_id: str,
    state: MutableMapping[str, Any] | None = None,
) -> None:
    """세션에 기본 페이지와 선택 산불 사건 ID를 초기화한다."""
    store = _resolve_state(state)
    if store.get(PAGE_SESSION_KEY) not in PAGE_META:
        store[PAGE_SESSION_KEY] = START_PAGE
    if not store.get(EVENT_SESSION_KEY):
        store[EVENT_SESSION_KEY] = default_event_id


def get_current_page(state: MutableMapping[str, Any] | None = None) -> str:
    store = _resolve_state(state)
    page = store.get(PAGE_SESSION_KEY, START_PAGE)
    return page if page in PAGE_META else START_PAGE


def open_status_tab(tab: str, state: MutableMapping[str, Any] | None = None) -> None:
    """`S-01` 「산불 발생 · 복원·복구 현황」의 지정 탭(map·stats·records)으로 이동한다 (홈 바로가기, PRD 13.4절)."""
    store = _resolve_state(state)
    store[HOME_TAB_PENDING_KEY] = HOME_TABS[tab]
    store[PAGE_SESSION_KEY] = "S-01"


# 공통 조회 조건의 초기값 (S-01 필터 `전체`/빈칸, PRD 16.2절)
FILTER_DEFAULTS: Final[dict[str, str]] = {
    "dash_year": "전체", "dash_sido": "전체", "dash_source": "전체", "dash_keyword": "",
    "map_area_band": "전체", "map_stage": "전체", "map_method": "전체",
}


def open_status_map(
    stage: str | None = None,
    event_id: str | None = None,
    state: MutableMapping[str, Any] | None = None,
    tab: str = "map",
) -> None:
    """조회 조건을 모두 초기화한 뒤 `S-01`의 탭(기본 지도)을 연다. 단계 필터·선택 대상지를 함께 지정할 수 있다 (PRD 16장).

    필터 위젯이 그려지지 않는 화면(홈)에서 부르므로 위젯 키에 직접 값을 넣어도 된다.
    """
    store = _resolve_state(state)
    for key, value in FILTER_DEFAULTS.items():
        store[key] = value
    if stage is not None:
        store["map_stage"] = stage
    if event_id is not None:
        store[EVENT_SESSION_KEY] = event_id
    open_status_tab(tab, store)


def get_selected_event_id(
    fallback: str = "",
    state: MutableMapping[str, Any] | None = None,
) -> str:
    store = _resolve_state(state)
    return str(store.get(EVENT_SESSION_KEY) or fallback)


def set_selected_event_id(
    event_id: str,
    state: MutableMapping[str, Any] | None = None,
) -> None:
    store = _resolve_state(state)
    store[EVENT_SESSION_KEY] = event_id


def navigate_to(
    page_id: str,
    event_id: str | None = None,
    state: MutableMapping[str, Any] | None = None,
) -> None:
    """대상 페이지(및 선택적으로 대상 사건 ID)로 화면 상태를 전환한다.

    통합 전 화면 ID(`S-02`·`S-07`)는 `S-01`의 해당 탭으로 연결한다. 탭 위젯 값은 이미 그려진 뒤에는
    바꿀 수 없으므로 대기 값으로 두고, `S-01`이 탭을 그리기 직전에 적용한다(`consume_pending_home_tab`).
    """
    store = _resolve_state(state)
    if page_id in PAGE_ALIASES:
        store[HOME_TAB_PENDING_KEY] = HOME_TABS[PAGE_ALIASES[page_id]]
        page_id = "S-01"
    if page_id not in PAGE_META:
        raise ValueError(f"알 수 없는 페이지 ID입니다: {page_id}")
    store[PAGE_SESSION_KEY] = page_id
    if event_id is not None:
        store[EVENT_SESSION_KEY] = event_id


def persist_home_widget_state() -> None:
    """S-01이 그려지지 않는 실행에서도 공통 필터·탭 값이 지워지지 않게 한다.

    Streamlit은 이번 실행에서 그려지지 않은 위젯의 상태를 정리하므로, 매 실행 시작 시(위젯 생성 전)
    값을 다시 대입해 일반 세션 값으로 보존한다.
    """
    for key in HOME_PERSIST_KEYS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def consume_pending_home_tab(state: MutableMapping[str, Any] | None = None) -> None:
    """예약된 탭이 있으면 탭 위젯을 그리기 전에 적용한다."""
    store = _resolve_state(state)
    pending = store.pop(HOME_TAB_PENDING_KEY, None)
    if pending in HOME_TABS.values():
        store[HOME_TAB_KEY] = pending


EVENT_SEARCH_KEY: Final[str] = "ctx_event_search"  # 입력 화면 컨텍스트 바 산불 검색칸 (PRD 18장)
EVENT_SEARCH_LABEL: Final[str] = "🔎 입력할 산불 찾기 (지역·발생일·사건ID)"


def build_event_search_labels(events_df: Any) -> dict[str, str]:
    """검색칸 목록 {사건ID: 항목 글자}, 발생일 최근 순 (PRD 18.3절, UI 독립 순수 함수).

    항목 글자 `{🆕 }{발생지역} · {YYYY.MM.DD} · {면적} ha · {사건ID}` — 이 글자로 입력 검색이 걸러진다.
    """
    if events_df is None or len(events_df) == 0:
        return {}
    df = events_df.sort_values(["occur_datetime", "event_id"], ascending=[False, False], na_position="last")
    dates = df["occur_datetime"].dt.strftime("%Y.%m.%d").fillna("일자 미상")
    is_user = (df["source"] == "전문가 등록") if "source" in df else [False] * len(df)
    return {
        str(eid): f"{'🆕 ' if user else ''}{place} · {d} · {float(area):,.2f} ha · {eid}"
        for eid, place, d, area, user in zip(df["event_id"], df["place_full"], dates, df["damage_area_ha"], is_user)
    }


def apply_pick(source_key: str, picked: str | None) -> None:
    """지도 클릭·목록 행 선택 등 각 입력원의 '새로운' 선택만 반영해 서로 덮어쓰지 않게 한다.

    입력원별 마지막 처리값(source_key)을 기억하고, 새 선택이면 선택 사건을 바꾼 뒤 화면을 다시 그린다.
    """
    if not picked or st.session_state.get(source_key) == picked:
        return
    st.session_state[source_key] = picked
    if picked != get_selected_event_id():
        set_selected_event_id(picked)
        st.rerun()


def extract_clicked_event_id(event: Any) -> str | None:
    """Plotly 지도 선택 이벤트에서 customdata[0](사건 ID)을 꺼낸다."""
    try:
        points = event.selection.points  # type: ignore[union-attr]
    except AttributeError:
        return None
    for p in points or []:
        cd = p.get("customdata") if isinstance(p, dict) else None
        if cd:
            return str(cd[0])
    return None