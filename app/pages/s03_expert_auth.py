"""[S-03] 산림 복원·복구 기관 인증 화면 (UI 설계: ui설계/stitch_/code3.html)."""

from __future__ import annotations

from typing import Any, Final

import pandas as pd
import streamlit as st

from app.core.auth import (
    AGENCY_OPTIONS,
    ALLOWED_EMAIL_DOMAINS,
    DEMO_EXPERT_ACCOUNTS,
    get_current_expert,
    is_authenticated,
    login_expert,
    logout_expert,
)
from app.core.navigation import INPUT_GROUP_PAGES, INPUT_GROUP_TITLE, PAGE_META, navigate_to
from app.core.device import columns as device_columns

FLASH_KEY: Final[str] = "auth_flash"
ERROR_KEY: Final[str] = "auth_error"


def _render_header() -> None:
    st.markdown(
        '<div style="text-align:center;margin:0.5rem 0 1rem;">'
        '<div style="font-size:2rem;">🛡️</div>'
        '<h2 style="margin:0.25rem 0;">산림 복원·복구 기관 인증</h2>'
        '<p style="color:#43474E;margin:0;">피해 조사·복원 실행·사후 관리 데이터 입력은 인증된 '
        "산림청·지자체 담당자 및 산림 전문가만 이용할 수 있습니다.</p>"
        "</div>",
        unsafe_allow_html=True,
    )


def _render_success_panel(expert: dict[str, str], *, just_logged_in: bool) -> None:
    with st.container(border=True):
        if just_logged_in:
            st.success("✅ **기관 인증이 완료되었습니다**")
        else:
            st.success("✅ **현재 기관 인증 상태입니다**")
        st.markdown(
            f"- 소속: **{expert['agency_label']}**\n"
            f"- 담당자: **{expert['name']}** ({expert['role']})\n"
            f"- 인증코드: `{expert['expert_code']}` · 이메일: `{expert['email']}`"
        )
        st.caption(
            "이제 산불 발생 등록과 1단계 피해 조사, 2단계 복원 실행, 3단계 사후 관리 데이터를 입력할 수 있습니다. "
            "입력할 화면을 고르세요."
        )
        # 「산불 및 복원·복구 정보 입력」 묶음 바로가기: 좌측 메뉴 묶음과 같은 이름·순서 (PRD 11.8절)
        st.markdown(f"**{INPUT_GROUP_TITLE}**")
        for row_start in range(0, len(INPUT_GROUP_PAGES), 2):
            for col, pid in zip(device_columns(2, mobile=2), INPUT_GROUP_PAGES[row_start:row_start + 2]):
                with col:
                    if st.button(PAGE_META[pid]["nav_label"], key=f"auth_go_{pid}", type="primary", width="stretch"):
                        st.session_state.pop(FLASH_KEY, None)
                        navigate_to(pid)
                        st.rerun()
        if st.button("로그아웃 (열람 전용으로 전환)", key="auth_logout", width="stretch"):
            st.session_state.pop(FLASH_KEY, None)
            logout_expert()
            st.rerun()


def _render_login_form() -> None:
    with st.container(border=True):
        st.markdown(
            '<div style="display:flex;justify-content:space-between;align-items:center;">'
            "<strong>전문가 자격 확인</strong>"
            '<span class="wf-badge wf-badge-accent">입력 권한 필수</span>'
            "</div>",
            unsafe_allow_html=True,
        )
        with st.form("expert_auth_form", clear_on_submit=False):
            agency = st.selectbox(
                "소속 기관 구분 *",
                options=list(AGENCY_OPTIONS.keys()),
                format_func=lambda k: AGENCY_OPTIONS[k],
                index=None,
                placeholder="소속 기관을 선택하세요",
                key="auth_agency",
            )
            code = st.text_input("전문가 등록번호 / 인증코드 *", placeholder="예: KFS-2025-0418", key="auth_code")
            email = st.text_input(
                "기관 이메일 *", placeholder="name@forest.go.kr 또는 @korea.kr", key="auth_email"
            )
            password = st.text_input(
                "비밀번호 *", type="password", placeholder="비밀번호 입력", key="auth_password"
            )
            submitted = st.form_submit_button(
                "🔓 기관 인증 및 입력 권한 활성화", type="primary", width="stretch"
            )

        if submitted:
            ok, message = login_expert(
                agency_type=agency or "",
                expert_code=code,
                email=email,
                password=password,
            )
            if ok:
                st.session_state.pop(ERROR_KEY, None)
                st.session_state[FLASH_KEY] = message
                st.rerun()  # 상단 컨텍스트 바 배지를 즉시 인증 상태로 갱신
            else:
                st.session_state[ERROR_KEY] = message

        error = st.session_state.get(ERROR_KEY)
        if error:
            st.error(f"인증 실패: {error}")

        st.divider()
        st.caption("일반 시민 · 열람 전용")
        if st.button("조회만 이용하기 (산불 발생 · 복원·복구 현황으로 돌아가기)", key="auth_back_dashboard", width="stretch"):
            st.session_state.pop(ERROR_KEY, None)
            navigate_to("S-01")
            st.rerun()


def _render_demo_accounts() -> None:
    with st.expander("ℹ️ 실습용 데모 전문가 계정 안내"):
        rows = [
            {
                "소속 기관": acc["agency"],
                "인증코드": code,
                "이메일": acc["email"],
                "비밀번호": acc["password"],
                "담당자": acc["name"],
            }
            for code, acc in DEMO_EXPERT_ACCOUNTS.items()
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        domains = " / ".join(f"{k}: {', '.join(v)}" for k, v in ALLOWED_EMAIL_DOMAINS.items())
        st.caption(f"허용 이메일 도메인 — {domains}")


def render(events_df: pd.DataFrame, selected_event: Any = None) -> None:
    """S-03 전문가 인증 화면을 렌더링한다."""
    _, center, _ = device_columns([1, 2.2, 1])  # 모바일: 화면 폭 전체 (PRD 17.4절)
    with center:
        _render_header()
        expert = get_current_expert()
        if is_authenticated() and expert is not None:
            flash = st.session_state.get(FLASH_KEY)
            _render_success_panel(expert, just_logged_in=bool(flash))
        else:
            _render_login_form()
            _render_demo_accounts()
