"""전문가 세션 인증 및 역할 기반 접근 제어(RBAC) 모듈."""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any, Final

import streamlit as st

AUTH_SESSION_KEY: Final[str] = "expert_auth"

AGENCY_OPTIONS: Final[dict[str, str]] = {
    "산림청": "산림청 / 지방산림청 담당자",
    "지자체": "지방자치단체 산림과 담당자",
    "연구기관": "국립산림과학원 · 산림 연구자",
    "수행기관": "산림복구 수행기관 · 산림기술사",
}

ALLOWED_EMAIL_DOMAINS: Final[dict[str, tuple[str, ...]]] = {
    "산림청": ("forest.go.kr", "korea.kr"),
    "지자체": ("korea.kr", "forest.go.kr"),
    "연구기관": ("forest.go.kr", "korea.kr", "ac.kr"),
    "수행기관": ("foresteng.kr", "forest.go.kr", "korea.kr"),
}

# MVP 데모 전문가 계정 테이블 (향후 외부 인증 연동 시 교체 가능하도록 분리)
DEMO_EXPERT_ACCOUNTS: Final[dict[str, dict[str, str]]] = {
    "KFS-2025-0418": {
        "agency": "산림청",
        "name": "김민수 사무관",
        "email": "minsu.kim@forest.go.kr",
        "password": "forest2025!",
        "role": "산림청 산불 복원·복구 담당자",
    },
    "LGG-2025-0322": {
        "agency": "지자체",
        "name": "박서연 주무관",
        "email": "seoyeon.park@korea.kr",
        "password": "korea2025!",
        "role": "지방자치단체 산림과 담당자",
    },
    "NIFOS-2025-0109": {
        "agency": "연구기관",
        "name": "이지은 연구관",
        "email": "jieun.lee@forest.go.kr",
        "password": "science2025!",
        "role": "국립산림과학원 산림연구자",
    },
    "FE-2025-0771": {
        "agency": "수행기관",
        "name": "정우진 기술사",
        "email": "woojin.jung@foresteng.kr",
        "password": "restore2025!",
        "role": "산림복구 수행기관 산림기술사",
    },
}


def _resolve_state(state: MutableMapping[str, Any] | None) -> MutableMapping[str, Any]:
    return st.session_state if state is None else state


def is_authenticated(state: MutableMapping[str, Any] | None = None) -> bool:
    """현재 세션이 인증된 전문가 상태인지 반환한다."""
    store = _resolve_state(state)
    auth_info = store.get(AUTH_SESSION_KEY)
    return bool(isinstance(auth_info, dict) and auth_info.get("authenticated") is True)


def get_current_expert(state: MutableMapping[str, Any] | None = None) -> dict[str, str] | None:
    """현재 인증된 전문가 프로필을 반환하고, 미인증 시 None을 반환한다."""
    if not is_authenticated(state):
        return None
    store = _resolve_state(state)
    return dict(store[AUTH_SESSION_KEY])


def get_expert_signature(state: MutableMapping[str, Any] | None = None) -> str:
    """DB 기록용 인증 전문가 서명 문자열을 반환한다."""
    expert = get_current_expert(state)
    if expert is None:
        return "미인증"
    return f"{expert['agency']} · {expert['name']} ({expert['expert_code']})"


def login_expert(
    *,
    agency_type: str,
    expert_code: str,
    email: str,
    password: str,
    state: MutableMapping[str, Any] | None = None,
) -> tuple[bool, str]:
    """전문가 자격을 검증하고 성공 시 세션에 인증 정보를 저장한다."""
    agency = agency_type.strip()
    code = expert_code.strip().upper()
    mail = email.strip().lower()
    pw = password.strip()

    if not agency or not code or not mail or not pw:
        return False, "소속 기관, 전문가 등록번호, 기관 이메일, 비밀번호를 모두 입력해 주세요."

    if agency not in AGENCY_OPTIONS:
        return False, "유효하지 않은 소속 기관 구분입니다."

    account = DEMO_EXPERT_ACCOUNTS.get(code)
    if account is None:
        return False, "등록되지 않은 전문가 등록번호/인증코드입니다."

    if account["agency"] != agency:
        return (
            False,
            f"선택한 소속 기관({agency})과 인증코드({code})의 등록 기관이 일치하지 않습니다.",
        )

    if "@" not in mail or "." not in mail.split("@")[-1]:
        return False, "올바른 기관 이메일 형식을 입력해 주세요."

    domain = mail.split("@")[-1]
    allowed_domains = ALLOWED_EMAIL_DOMAINS.get(agency, ())
    if mail != account["email"].lower() and not any(
        domain == d or domain.endswith("." + d) for d in allowed_domains
    ):
        return (
            False,
            f"허용된 기관 이메일 도메인({', '.join(allowed_domains)})이 아닙니다.",
        )

    if pw != account["password"]:
        return False, "비밀번호가 일치하지 않습니다."

    store = _resolve_state(state)
    store[AUTH_SESSION_KEY] = {
        "authenticated": True,
        "agency": account["agency"],
        "agency_label": AGENCY_OPTIONS[account["agency"]],
        "expert_code": code,
        "name": account["name"],
        "email": mail,
        "role": account["role"],
    }
    return True, f"{account['agency']} {account['name']} 기관 인증이 완료되었습니다."


def logout_expert(state: MutableMapping[str, Any] | None = None) -> None:
    """현재 세션의 전문가 인증 상태를 해제한다."""
    store = _resolve_state(state)
    store.pop(AUTH_SESSION_KEY, None)
