"""T-05 검증: S-03 전문가 인증 화면 실패/성공/배지/로그아웃 시나리오."""
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest
from _nav import UNAUTH_LABEL, auth_label, logout_via_auth, open_app


def text(at):
    return " ".join(m.value for m in at.markdown)


def submit_btn(at):
    return next(b for b in at.button if "입력 권한 활성화" in b.label)


def fill(at, agency, code, email, pw):
    at.selectbox(key="auth_agency").set_value(agency)
    at.text_input(key="auth_code").input(code)
    at.text_input(key="auth_email").input(email)
    at.text_input(key="auth_password").input(pw)
    submit_btn(at).click().run()
    assert not at.exception, at.exception


at = open_app(60)
at.button(key="top_login").click().run()
assert at.session_state["current_page"] == "S-03"
selected = at.session_state["selected_event_id"]

# 폼 구성 확인
assert list(at.selectbox(key="auth_agency").options) == [
    "산림청 / 지방산림청 담당자", "지방자치단체 산림과 담당자",
    "국립산림과학원 · 산림 연구자", "산림복구 수행기관 · 산림기술사",
]
assert at.text_input(key="auth_password").proto.type == 1  # TextInput.PASSWORD
assert any("데모 전문가 계정" in e.label for e in at.expander)
print("form layout: OK")

# 1) 빈 입력
submit_btn(at).click().run()
assert "expert_auth" not in at.session_state and any("모두 입력" in e.value for e in at.error)

# 2) 실패 케이스
cases = [
    ("산림청", "KFS-9999-0000", "a@forest.go.kr", "forest2025!", "등록되지 않은"),
    ("산림청", "KFS-2025-0418", "minsu.kim@forest.go.kr", "wrong", "비밀번호가 일치하지"),
    ("지자체", "KFS-2025-0418", "minsu.kim@forest.go.kr", "forest2025!", "일치하지 않습니다"),
    ("산림청", "KFS-2025-0418", "minsu@gmail.com", "forest2025!", "허용된 기관 이메일"),
    ("산림청", "KFS-2025-0418", "not-an-email", "forest2025!", "이메일 형식"),
]
for agency, code, email, pw, expect in cases:
    fill(at, agency, code, email, pw)
    errs = [e.value for e in at.error]
    assert "expert_auth" not in at.session_state, code
    assert any(expect in e for e in errs), (expect, errs)
    assert auth_label(at) == UNAUTH_LABEL
    print(f"fail case OK -> {errs[0]}")

# 3) 성공
fill(at, "산림청", "KFS-2025-0418", "minsu.kim@forest.go.kr", "forest2025!")
assert at.session_state["expert_auth"]["authenticated"] is True
assert any("기관 인증이 완료되었습니다" in s.value for s in at.success)
assert "산림청 · 김민수 사무관" in auth_label(at) and auth_label(at) != UNAUTH_LABEL
assert not at.error
print("login success + badge switch: OK")

# 4) 1단계 이동, 컨텍스트 유지
at.button(key="auth_go_S-04").click().run()
assert at.session_state["current_page"] == "S-04"
assert at.session_state["selected_event_id"] == selected
assert "산림청 · 김민수 사무관" in auth_label(at)
print("go stage1 w/ context: OK")

# 5) 로그아웃 (상단 바)
logout_via_auth(at)
assert "expert_auth" not in at.session_state and auth_label(at) == UNAUTH_LABEL
print("logout: OK")

# 6) 다른 기관 계정 + S-03 패널 로그아웃 + 열람 전용 복귀 버튼
at.button(key="top_login").click().run()
fill(at, "수행기관", "fe-2025-0771", "woojin.jung@foresteng.kr", "restore2025!")
assert "수행기관 · 정우진 기술사" in auth_label(at)
at.button(key="auth_logout").click().run()
assert "expert_auth" not in at.session_state
at.button(key="auth_back_dashboard").click().run()
assert at.session_state["current_page"] == "S-01" and not at.exception
print("alt account / panel logout / back to dashboard: OK")
print("ALL T-05 CHECKS PASSED")
