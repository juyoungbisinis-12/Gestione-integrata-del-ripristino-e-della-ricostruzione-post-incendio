"""T-25 검증: 상단 메뉴바 공통화·좌측 사이드바 제거 (PRD 15.4절 확인 기준 ①~⑥).

사이드바 펼침/접힘 묶음을 검증하던 verify_t18·verify_t19는 기능 제거로 이 파일에 통합했다.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t25.db")

from _nav import open_app

from app.core.auth import login_expert
from app.core.navigation import HOME_TABS, INPUT_MENU_LABEL, STATUS_MENU_LABEL

PAGES = ["S-00", "S-01", "S-08", "S-04", "S-05", "S-06", "S-03"]
SELECTED = "WF-2025-0322-0208"
APP_LOGO = ROOT / "app" / "assets" / "logo.png"


def flex_children(node):
    return [c for c in node.children.values() if getattr(c, "type", "") == "flex_container"]


def topbars(at) -> list:
    """상단 메뉴바(`top_home` 버튼을 가진 맨 위 수준 컨테이너) 목록."""
    return [c for c in flex_children(at.main) if "top_home" in [b.key for b in c.button]]


def popovers(node, found=None) -> list:
    found = [] if found is None else found
    for ch in getattr(node, "children", {}).values():
        if getattr(ch, "type", "") == "popover":
            found.append(ch)
        popovers(ch, found)
    return found


def active_css(at) -> str:
    return " ".join(m.value for m in at.markdown if "st-key-wf_topbar" in m.value and "border-bottom" in m.value
                    or ".st-key-top_login button {" in m.value)


# ① 모든 화면: 상단 메뉴바 1개, 사이드바 없음, 메뉴 구성
for pid in PAGES:
    at = open_app(120, page=pid)
    assert not at.exception, (pid, at.exception)
    bars = topbars(at)
    assert len(bars) == 1, (pid, len(bars))
    assert not at.sidebar.children or len(at.sidebar.button) == 0, pid
    assert not any((b.key or "").startswith(("nav_", "home_nav_")) for b in at.button), pid
    pops = popovers(bars[0])
    assert [p.proto.popover.label for p in pops] == [STATUS_MENU_LABEL, INPUT_MENU_LABEL], pid
    assert [b.key for b in pops[0].button] == ["top_status_map", "top_status_stats", "top_status_records"]
    assert [b.key for b in pops[1].button] == ["top_S-08", "top_S-04", "top_S-05", "top_S-06"]
    assert [b.key for b in bars[0].button][:2] == ["top_logo", "top_home"] and [b.key for b in bars[0].button][-1] == "top_login"
    # T-27: 로고를 누르면 홈
    at.button(key="top_logo").click().run()
    assert not at.exception and at.session_state["current_page"] == "S-00", (pid, at.session_state["current_page"])
print(f"① {len(PAGES)}개 화면 모두 상단 메뉴바 1개(로고·홈·현황 ▾ 3개·정보 입력 ▾ 4개·기관 인증), 사이드바 없음, 로고 클릭 → 홈 OK")

# ② 현황 하위 3개 → S-01 해당 탭 (어느 화면에서든)
for start in ("S-00", "S-04"):
    for tab, label in HOME_TABS.items():
        at = open_app(120, page=start)
        at.button(key=f"top_status_{tab}").click().run()
        assert not at.exception, at.exception
        assert at.session_state["current_page"] == "S-01" and at.session_state["home_tab"] == label, (start, tab)
        assert [t.label for t in at.tabs][:3] == list(HOME_TABS.values())
print("② 현황 하위 메뉴 3개 → S-01 지도·통계·기록 탭 (홈·입력 화면에서) OK")

# ③ 정보 입력 하위 4개 → S-08·S-04·S-05·S-06, 선택 대상지 유지
for pid in ("S-08", "S-04", "S-05", "S-06"):
    at = open_app(120, page="S-01")
    at.session_state["selected_event_id"] = SELECTED
    at.run()
    at.button(key=f"top_{pid}").click().run()
    assert not at.exception, at.exception
    assert at.session_state["current_page"] == pid and at.session_state["selected_event_id"] == SELECTED
print("③ 정보 입력 하위 메뉴 4개 → S-08·S-04·S-05·S-06, 선택 대상지 유지 OK")

# ④ 현재 위치 강조: 상단 메뉴 밑줄 + 하위 항목 강조
EXPECT_CSS = {
    "S-00": ".st-key-top_home button", "S-01": "top_menu_status", "S-08": "top_menu_input",
    "S-04": "top_menu_input", "S-05": "top_menu_input", "S-06": "top_menu_input", "S-03": ".st-key-top_login button",
}
for pid, marker in EXPECT_CSS.items():
    at = open_app(120, page=pid)
    css = active_css(at)
    assert marker in css, (pid, css[:200])
    primaries = [b.key for b in at.button if (b.key or "").startswith("top_") and b.proto.type == "primary"]
    if pid in ("S-08", "S-04", "S-05", "S-06"):
        assert primaries == [f"top_{pid}"], (pid, primaries)
    elif pid == "S-01":
        assert primaries == ["top_status_map"], primaries
    else:
        assert primaries == [], (pid, primaries)
# 현황 탭을 하위 메뉴로 바꾸면 바로 그 항목이 강조된다
at = open_app(120, page="S-01")
at.button(key="top_status_records").click().run()
assert [b.key for b in at.button if (b.key or "").startswith("top_status") and b.proto.type == "primary"] == [
    "top_status_records"]
print("④ 현재 화면이 속한 상단 메뉴 밑줄(홈·현황·정보 입력·기관 인증), 하위 항목 강조(탭 전환 직후 포함) OK")

# 미인증 안내 / 인증 상태 표시
at = open_app(120, page="S-04")
assert any("입력·저장은 기관 인증 후 가능" in c.value for c in popovers(topbars(at)[0])[1].caption)
login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr",
             password="forest2025!", state=at.session_state)
at.run()
assert not popovers(topbars(at)[0])[1].caption
assert at.button(key="top_login").label == "✓ 산림청 · 김민수 사무관"
at.button(key="top_login").click().run()
assert at.session_state["current_page"] == "S-03"
at.button(key="top_home").click().run()
assert at.session_state["current_page"] == "S-00"
print("   미인증 안내 문구 / 인증 시 '✓ 산림청 · 김민수 사무관' → S-03, 홈 → S-00 OK")

# ⑤ 화면 맨 아래 공공데이터 연동 건수
for pid in ("S-00", "S-01", "S-04"):
    at = open_app(120, page=pid)
    assert any("공공데이터 연동: 2,020건 (2022–2025)" in c.value for c in at.caption), pid
print("⑤ 화면 맨 아래 '공공데이터 연동: 2,020건 (2022–2025)' OK")

# ⑥ 로고 파일이 없으면 글자 로고 (검증 후 반드시 복구)
hidden = APP_LOGO.with_name("logo.png.t25bak")
APP_LOGO.rename(hidden)
try:
    at = open_app(120, page="S-04")
    assert not at.exception, at.exception
    bar = topbars(at)[0]
    assert len(bar.get("image")) == 0
    assert any("🌲 산불 피해지 복원·복구 관리 시스템" in m.value for m in bar.markdown)
    at.button(key="top_logo").click().run()  # 글자 로고도 홈 링크
    assert at.session_state["current_page"] == "S-00"
finally:
    hidden.rename(APP_LOGO)
assert APP_LOGO.is_file()
print("⑥ 로고 파일 없을 때 글자 로고 대체·클릭 → 홈, 오류 없음 (파일 복구 확인) OK")

# ⑦ T-28: 컨텍스트 바 인증 칸 없음, 상단 버튼 `👤 기관 인증`, 로그아웃은 S-03에서
for pid in ("S-01", "S-08", "S-04", "S-05", "S-06", "S-03"):
    at = open_app(120, page=pid)
    keys = [b.key for b in at.button]
    assert "ctx_login_btn" not in keys and "ctx_logout" not in keys, pid
    assert not any("미인증 · 기관 인증" in m.value or "인증하러 가기" in m.value for m in at.markdown), pid
    assert not any("인증하러 가기" in (b.label or "") for b in at.button), pid
    assert at.button(key="top_login").label == "👤 기관 인증", pid
at = open_app(120, page="S-04")
login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr",
             password="forest2025!", state=at.session_state)
at.run()
assert "ctx_logout" not in [b.key for b in at.button] and at.button(key="top_login").label == "✓ 산림청 · 김민수 사무관"
at.button(key="top_login").click().run()
at.button(key="auth_logout").click().run()
assert "expert_auth" not in at.session_state and at.button(key="top_login").label == "👤 기관 인증"
assert "top_logout" not in [b.key for b in at.button]  # 미인증이면 상단 로그아웃 버튼 없음
# 상단 `로그아웃`: 인증 상태에서만 이름 옆에 보이고, 누르면 바로 로그아웃·현재 화면 유지(입력 잠금)
at = open_app(120, page="S-04")
login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr",
             password="forest2025!", state=at.session_state)
at.run()
keys = [b.key for b in topbars(at)[0].button]
assert keys[-2:] == ["top_login", "top_logout"] and at.button(key="top_logout").label == "로그아웃", keys
at.button(key="top_logout").click().run()
assert not at.exception, at.exception
assert "expert_auth" not in at.session_state and at.session_state["current_page"] == "S-04"
assert at.button(key="top_login").label == "👤 기관 인증" and "top_logout" not in [b.key for b in at.button]
print("⑦ 컨텍스트 바 인증 칸(미인증 배지·인증하러 가기·로그아웃) 없음, 상단 '👤 기관 인증' / 인증 시 이름 → S-03 로그아웃 OK")
print("   상단 '로그아웃'(인증 시 이름 옆) → 바로 로그아웃, 현재 화면(S-04) 유지 OK")

print("ALL T-25 CHECKS PASSED")
