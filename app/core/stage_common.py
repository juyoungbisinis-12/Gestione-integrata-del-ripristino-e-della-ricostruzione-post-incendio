"""1~3단계(S-04~S-06) 입력 화면 공통 UI: 권한 잠금 배너, 대상 사건 헤더."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from app.core.auth import get_current_expert, is_authenticated
from app.core.navigation import navigate_to
from app.core.device import columns as device_columns


def render_auth_gate(page_key: str) -> bool:
    """인증 여부를 반환하고, 미인증이면 읽기 전용 잠금 배너와 인증 이동 버튼을 표시한다."""
    if is_authenticated():
        expert = get_current_expert() or {}
        st.markdown(
            f'<span class="wf-badge wf-badge-success">✓ 입력 권한 활성화 · {expert.get("agency", "")} '
            f'{expert.get("name", "")}</span>',
            unsafe_allow_html=True,
        )
        return True

    with st.container(border=True):
        c1, c2 = device_columns([4, 1.3], vertical_alignment="center")  # 모바일: 안내 아래 버튼
        c1.warning(
            "🔒 **읽기 전용 모드** — 기관 인증 전에는 조회만 가능하며 입력·저장이 잠겨 있습니다. "
            "소속 기관(산림청·지자체·연구기관·수행기관) 인증 후 이용해 주세요."
        )
        if c2.button("기관 인증하기 →", key=f"{page_key}_goto_auth", type="primary", width="stretch"):
            navigate_to("S-03")
            st.rerun()
    return False


def require_event(selected_event: Any) -> pd.Series | None:
    """선택된 사건이 없으면 안내를 표시하고 None을 반환한다."""
    if selected_event is None or (isinstance(selected_event, pd.Series) and selected_event.empty):
        st.info("작업할 산불 사건이 선택되지 않았습니다. `산불 발생 · 복원·복구 현황`의 지도·통계 탭에서 대상지를 선택해 주세요.")
        return None
    return selected_event


def fmt_dt(value: Any) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if pd.notna(value) else ""
