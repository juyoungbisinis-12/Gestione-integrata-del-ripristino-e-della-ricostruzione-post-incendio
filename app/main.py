"""산불 피해지 복원·복구 관리 시스템 Streamlit 진입점 및 공통 레이아웃 셸."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Final

import pandas as pd
import streamlit as st

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.auth import is_authenticated
from app.core.data_loader import (
    SOURCE_USER,
    apply_corrections,
    build_user_events_frame,
    combine_events,
    load_wildfire_events,
)
from app.core.database import get_public_overrides, init_db, list_user_events
from app.core.navigation import (
    EVENT_SEARCH_KEY,
    EVENT_SEARCH_LABEL,
    INPUT_GROUP_PAGES,
    PAGE_META,
    STEPPER_STEPS,
    build_event_search_labels,
    get_current_page,
    get_selected_event_id,
    init_navigation_state,
    navigate_to,
    persist_home_widget_state,
    set_selected_event_id,
)
from app.core.device import columns as device_columns
from app.core.device import init_view_mode, is_mobile, render_view_toggle
from app.core.theme import inject_global_styles, inject_home_styles, inject_mobile_styles, inject_page_language
from app.core.topbar import render_topbar

HOME_PAGE: Final[str] = "S-00"
PAGE_MODULES: Final[dict[str, str]] = {
    "S-00": "app.pages.s00_home",  # 첫 화면 (PRD 13장)
    "S-01": "app.pages.s01_dashboard",  # 지도(s02)·기록(s07) 탭 포함 통합 화면 (PRD 11장)
    "S-03": "app.pages.s03_expert_auth",
    "S-04": "app.pages.s04_stage1_survey",
    "S-05": "app.pages.s05_stage2_exec",
    "S-06": "app.pages.s06_stage3_monitoring",
    "S-08": "app.pages.s08_event_register",
}


@st.cache_data(show_spinner="산림청 산불통계 데이터를 불러오는 중...")
def get_cached_events() -> pd.DataFrame:
    """원천 CSV 데이터를 1회 로드하여 세션 간 캐시한다."""
    return load_wildfire_events()


def _pick_default_event_id(events_df: pd.DataFrame) -> str:
    if events_df.empty:
        return ""
    if "WF-2025-0322-0192" in set(events_df["event_id"]):
        return "WF-2025-0322-0192"
    largest_idx = events_df["damage_area_ha"].idxmax()
    return str(events_df.loc[largest_idx, "event_id"])


def _render_footer(events_df: pd.DataFrame) -> None:
    """화면 맨 아래 안내 줄: 공공데이터 연동 건수 (PRD 15.2절) + PC/모바일 전환 버튼 (PRD 17.2절)."""
    n_user = int((events_df["source"] == SOURCE_USER).sum()) if "source" in events_df else 0
    st.caption(
        f"산림청 공공통계 · 복원·복구 공정 관리 — 공공데이터 연동: {len(events_df) - n_user:,}건 (2022–2025)"
        + (f" · 전문가 등록 {n_user:,}건" if n_user else "")
    )
    render_view_toggle()

REG_MODE_SET_KEY = "_reg_mode_set"  # S-08 `작업 선택`을 지정 사건 수정으로 바꾸는 예약 키 (s08_event_register)


def _on_event_search(current_page: str) -> None:
    """검색칸에서 산불을 고르면 선택 대상지를 바꾸고 지금 화면에 머문다 (PRD 18.3절).

    `S-08`에서는 그 산불의 `✏️ 수정` 모드로 전환한다(사용자 선택).
    """
    picked = st.session_state.get(EVENT_SEARCH_KEY)
    if not picked or picked == get_selected_event_id():
        return
    set_selected_event_id(picked)
    if current_page == "S-08":
        st.session_state[REG_MODE_SET_KEY] = picked


def _render_event_search(current_page: str, events_df: pd.DataFrame, selected_id: str) -> None:
    """입력 화면 컨텍스트 바 Stepper 아래 산불 검색칸 (PRD 18장): 글자를 치면 걸러지는 선택칸."""
    labels = build_event_search_labels(events_df)
    if not labels:
        return
    # 칸에는 항상 현재 선택 대상지 (다른 화면에서 바꿔도 따라가도록 매 실행 위젯 생성 전에 맞춘다)
    st.session_state[EVENT_SEARCH_KEY] = selected_id if selected_id in labels else next(iter(labels))
    st.selectbox(
        EVENT_SEARCH_LABEL, list(labels), format_func=labels.get, key=EVENT_SEARCH_KEY,
        on_change=_on_event_search, args=(current_page,),
        help="지역명·발생일(예: 2025.03)·사건ID 일부를 입력하면 목록이 걸러집니다. 고르면 이 화면에서 바로 그 산불로 바뀝니다.",
    )


def _render_context_bar(current_page: str, selected_event: pd.Series | None, events_df: pd.DataFrame) -> None:
    meta = PAGE_META[current_page]
    mobile = is_mobile()

    # Quick Stepper는 「산불 및 복원·복구 정보 입력」 화면에서만 보인다 (PRD 11.9절).
    # 인증 상태 칸은 상단 메뉴바 `👤 기관 인증` 버튼과 겹쳐 없앴다 (PRD 15.2절, T-28).
    # 모바일 버전: 부제 생략, Stepper는 제목 아래 2×2 (PRD 17.3절).
    show_stepper = current_page in INPUT_GROUP_PAGES

    with st.container(border=True):
        if show_stepper and not mobile:
            col_title, col_stepper = st.columns([4.2, 5.8], vertical_alignment="center")
        elif show_stepper:
            col_title, col_stepper = st.container(), st.container()
        else:
            col_title, col_stepper = st.container(), None

        with col_title:
            st.markdown(f"#### {meta['title']}")
            if not mobile:
                st.caption(meta["subtitle"])
            if selected_event is not None:
                st.markdown(
                    '<div class="wf-context-target">'
                    '<span class="wf-badge wf-badge-primary">선택 대상지</span> '
                    + (
                        '<span class="wf-badge wf-badge-accent">전문가 등록</span> '
                        if selected_event.get("source") == SOURCE_USER
                        else ""
                    )
                    + (
                        '<span class="wf-badge wf-badge-neutral">✏️ 정보 정정됨</span> '
                        if selected_event.get("corrected_fields")
                        else ""
                    )
                    + f"<strong>{selected_event['place_full']}</strong> "
                    f'<span class="wf-mono">{selected_event["event_id"]} · '
                    f"{float(selected_event['damage_area_ha']):,.2f} ha</span>"
                    "</div>",
                    unsafe_allow_html=True,
                )

        if col_stepper is not None:
            with col_stepper:
                for col, (pid, label) in zip(device_columns(len(STEPPER_STEPS), mobile=2), STEPPER_STEPS):
                    with col:
                        if st.button(
                            label,
                            key=f"stepper_s{pid[-2:]}",
                            type="primary" if current_page == pid else "secondary",
                            width="stretch",
                        ):
                            navigate_to(pid)
                            st.rerun()
                # Stepper 아래 빈 곳: 입력할 산불 검색칸 (PRD 18.2절)
                _render_event_search(
                    current_page, events_df, str(selected_event["event_id"]) if selected_event is not None else ""
                )


def _dispatch_page(
    current_page: str,
    events_df: pd.DataFrame,
    selected_event: pd.Series | None,
) -> None:
    module_name = PAGE_MODULES[current_page]
    try:
        mod = importlib.import_module(module_name)
    except ModuleNotFoundError:
        mod = None

    if mod is not None and hasattr(mod, "render"):
        mod.render(events_df=events_df, selected_event=selected_event)
        return

    meta = PAGE_META[current_page]
    with st.container(border=True):
        st.info(
            f"**{meta['title']} (`{current_page}`)** 화면 모듈(`{module_name}`)은 "
            "후속 작업에서 구현 예정입니다. 현재 공통 셸·컨텍스트 네비게이션·세션 상태가 정상 동작 중입니다."
        )
        if selected_event is not None:
            st.write(
                {
                    "current_page": current_page,
                    "selected_event_id": selected_event["event_id"],
                    "place_full": selected_event["place_full"],
                    "damage_area_ha": float(selected_event["damage_area_ha"]),
                    "authenticated": is_authenticated(),
                }
            )


def main() -> None:
    st.set_page_config(
        page_title="산불 피해지 복원·복구 관리 시스템",
        page_icon="🌲",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    persist_home_widget_state()  # 위젯 생성 전에 호출 (공통 필터·탭 유지)
    mobile = init_view_mode() == "mobile"  # PC/모바일 버전 결정 (PRD 17.2절)
    inject_global_styles()
    if mobile:
        inject_mobile_styles()
    inject_page_language()
    init_db(seed_demo_data=False)

    # 공공 CSV는 캐시, 전문가 등록 사건(S-08)은 매 실행마다 SQLite에서 읽어 등록 즉시 반영
    # 공공데이터 사건에는 근거 기반 정정값(FR-13)을 적용한 사본을 쓴다 (캐시·원본 CSV 무변경)
    events_df = combine_events(
        apply_corrections(get_cached_events(), get_public_overrides()),
        build_user_events_frame(list_user_events()),
    )
    default_id = _pick_default_event_id(events_df)
    init_navigation_state(default_event_id=default_id)

    current_page = get_current_page()
    selected_id = get_selected_event_id(fallback=default_id)
    matched = events_df.loc[events_df["event_id"] == selected_id]
    selected_event = matched.iloc[0] if not matched.empty else (
        events_df.iloc[0] if not events_df.empty else None
    )

    # 모든 화면 공통 상단 메뉴바, 좌측 사이드바 없음 (PRD 15장)
    render_topbar(current_page, mobile=mobile)
    if current_page == HOME_PAGE:
        inject_home_styles()  # 홈은 컨텍스트 바 없이 소개·카드·현황 (PRD 13장)
        if mobile:
            inject_mobile_styles()  # 홈 스타일보다 뒤에 다시 넣어 모바일 크기 규칙이 이기게 한다 (PRD 17.4절)
    else:
        _render_context_bar(current_page, selected_event, events_df)
    _dispatch_page(current_page, events_df, selected_event)
    _render_footer(events_df)


if __name__ == "__main__":
    main()
