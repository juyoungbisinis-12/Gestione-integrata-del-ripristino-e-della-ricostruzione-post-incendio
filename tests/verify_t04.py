"""T-04 검증: AppTest로 공통 셸·네비게이션·세션 상태·인증 배지 확인."""
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest
from _nav import UNAUTH_LABEL, auth_label, click_nav, logout_via_auth, open_app

from app.core.auth import get_current_expert, is_authenticated, login_expert, logout_expert

# 1) auth 단위 검증 (dict 상태 주입)
s: dict = {}
assert not is_authenticated(s)
ok, msg = login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr", password="wrong", state=s)
assert not ok and not is_authenticated(s), msg
ok, msg = login_expert(agency_type="지자체", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr", password="forest2025!", state=s)
assert not ok, msg
ok, msg = login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="x@gmail.com", password="forest2025!", state=s)
assert not ok, msg
ok, msg = login_expert(agency_type="산림청", expert_code="kfs-2025-0418", email="minsu.kim@forest.go.kr", password="forest2025!", state=s)
assert ok and is_authenticated(s) and get_current_expert(s)["name"] == "김민수 사무관", msg
logout_expert(s)
assert not is_authenticated(s)
print("auth unit: OK")

# 2) 앱 셸 검증
at = open_app(60)
assert not at.exception, at.exception


def html_text(at):
    return " ".join(m.value for m in at.markdown)


def page(at):
    return at.session_state["current_page"]


def ev(at):
    return at.session_state["selected_event_id"]


assert page(at) == "S-01"
initial_event = ev(at)
assert initial_event == "WF-2025-0322-0192", initial_event
assert auth_label(at) == UNAUTH_LABEL
assert "선택 대상지" in html_text(at)
print("initial:", page(at), initial_event)

# 사이드바 6개 화면 순회
# S-08: T-14 추가 / T-17: S-02·S-07은 S-01 탭으로 통합, 1·2·3단계는 '복원 정보 입력' 묶음
# T-18: 묶음은 처음에 접혀 있다 (PRD 11.6절) / T-19: 산불 발생 등록도 묶음 안 (11.7절)
# T-25: 사이드바 대신 공통 상단 메뉴바 (PRD 15장)
assert not at.sidebar.button
assert [b.key for b in at.button][:10] == [
    "top_logo", "top_home", "top_status_map", "top_status_stats", "top_status_records",
    "top_S-08", "top_S-04", "top_S-05", "top_S-06", "top_login",
]
nav_keys = ["nav_S-01", "nav_S-08", "nav_S-04", "nav_S-05", "nav_S-06", "nav_S-03"]
for key in nav_keys:
    click_nav(at, key)
    assert not at.exception, at.exception
    assert page(at) == key.removeprefix("nav_")
    assert ev(at) == initial_event
    assert auth_label(at) == UNAUTH_LABEL, key
print(f"top menu nav {len(nav_keys)} pages: OK")

# 다른 사건 선택 후 Stepper 이동 시 유지
at.session_state["selected_event_id"] = "WF-2025-0322-0208"
at.run()
# T-21: Stepper는 정보 입력 화면에서만 보이므로(현재 S-03) 입력 화면으로 먼저 이동, 0단계 포함 4단계 순회
assert not any((b.key or "").startswith("stepper_") for b in at.button)
click_nav(at, "nav_S-08")
for key, pid in [("stepper_s04", "S-04"), ("stepper_s05", "S-05"), ("stepper_s06", "S-06"), ("stepper_s08", "S-08")]:
    at.button(key=key).click().run()
    assert not at.exception, at.exception
    assert page(at) == pid and ev(at) == "WF-2025-0322-0208", (page(at), ev(at))
assert "WF-2025-0322-0208" in html_text(at), "context bar must show newly selected event"
print("stepper nav + event persistence: OK (", ev(at), ")")
import warnings  # noqa: E402
src = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
assert "use_container_width" not in src

# 배지 버튼 → S-03
at.button(key="top_login").click().run()
assert page(at) == "S-03"

# 인증 상태 주입 → 배지 전환·이동 후 유지·로그아웃
login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr", password="forest2025!", state=at.session_state)
at.run()
assert "산림청 · 김민수 사무관" in auth_label(at)
for key in ["nav_S-01", "nav_S-08", "nav_S-05"]:
    click_nav(at, key)
    assert "산림청 · 김민수 사무관" in auth_label(at), key
    assert ev(at) == "WF-2025-0322-0208"
logout_via_auth(at)
assert "expert_auth" not in at.session_state and auth_label(at) == UNAUTH_LABEL
print("auth badge switch / persist / logout: OK")
print("ALL T-04 CHECKS PASSED")
