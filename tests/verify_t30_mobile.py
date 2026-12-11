"""T-30 검증: PC 버전·모바일 버전 구분 (PRD 17.5절 확인 기준 ①~⑥, AC-15).

① User-Agent 판별 (순수 함수)
② 주소 view 값·전환 버튼 우선, 세션 유지 (AppTest)
③ 모바일 버전 모든 화면 오류 없음, PC 메뉴바 대신 ☰ 메뉴 (AppTest, ?view=mobile)
④ ☰ 항목 이동이 PC 메뉴와 같음 (AppTest)
⑤ 모바일 S-01 수치(AC-02·AC-03)·미인증 잠금(AC-04)이 PC와 같음 (AppTest)
⑥ 실행 중인 서비스(WF_BASE_URL)에 휴대폰/PC User-Agent로 Chrome 헤드리스 접속 → 버전 판별·390×844 스크린샷
   (스크린샷: tests/screenshots/t30_*.png, 메뉴바 한 줄·가로 넘침 없음은 스크린샷으로 확인)
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t30.db")

from streamlit.testing.v1 import AppTest  # noqa: E402

from _nav import MAIN  # noqa: E402
from app.core.device import MOBILE, PC, TOGGLE_LABELS, detect_from_user_agent, resolve_view_mode  # noqa: E402
from app.core.navigation import HOME_TABS, INPUT_MENU_LABEL, STATUS_MENU_LABEL  # noqa: E402

BASE_URL = os.environ.get("WF_BASE_URL", "http://localhost:8501")
SELECTED = "WF-2025-0322-0208"
UA_IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
UA_ANDROID_PHONE = ("Mozilla/5.0 (Linux; Android 15; SM-S928N) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36")
UA_ANDROID_TAB = "Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
UA_IPAD_OLD = "Mozilla/5.0 (iPad; CPU OS 12_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"
UA_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
UA_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MOBILE_MENU_KEYS = ["top_home", "top_status_map", "top_status_stats", "top_status_records",
                    "top_S-08", "top_S-04", "top_S-05", "top_S-06", "top_login"]

# ① User-Agent 판별 ------------------------------------------------------------
for ua in (UA_IPHONE, UA_ANDROID_PHONE, UA_ANDROID_TAB, UA_IPAD_OLD):
    assert detect_from_user_agent(ua) == MOBILE, ua
for ua in (UA_WIN, UA_MAC, "", None):
    assert detect_from_user_agent(ua) == PC, ua
assert resolve_view_mode("pc", MOBILE, UA_IPHONE) == PC          # 주소 > 세션 > UA
assert resolve_view_mode(None, PC, UA_IPHONE) == PC              # 세션 > UA
assert resolve_view_mode("이상한값", None, UA_IPHONE) == MOBILE   # 잘못된 주소 값은 무시
assert resolve_view_mode(None, None, None) == PC
print("① UA detection & precedence: OK")


def popovers(node, found=None) -> list:
    found = [] if found is None else found
    for ch in getattr(node, "children", {}).values():
        if getattr(ch, "type", "") == "popover":
            found.append(ch)
        popovers(ch, found)
    return found


def popover_labels(at) -> list[str]:
    return [p.proto.popover.label for p in popovers(at.main)]


def open_mobile(page: str = "S-01") -> AppTest:
    at = AppTest.from_file(MAIN, default_timeout=120)
    at.query_params["view"] = "mobile"
    at.session_state["current_page"] = page
    at.session_state["selected_event_id"] = SELECTED
    return at.run()


def md_text(at) -> str:
    return "\n".join(m.value for m in at.markdown)


# ③ 모바일 버전 모든 화면 --------------------------------------------------------
pages = [("S-00", None), ("S-01", "map"), ("S-01", "stats"), ("S-01", "records"),
         ("S-03", None), ("S-08", None), ("S-04", None), ("S-05", None), ("S-06", None)]
for pid, tab in pages:
    at = open_mobile(pid)
    if tab:
        at.button(key=f"top_status_{tab}").click().run()
    where = f"{pid}/{tab}" if tab else pid
    assert not at.exception, (where, at.exception)
    assert at.session_state["view_mode"] == MOBILE, where
    labels = popover_labels(at)
    assert labels == ["☰ 메뉴"], (where, labels)                      # PC 하위 메뉴 2개 없음
    assert STATUS_MENU_LABEL not in labels and INPUT_MENU_LABEL not in labels
    menu_keys = [b.key for b in popovers(at.main)[0].button]
    assert menu_keys == MOBILE_MENU_KEYS, (where, menu_keys)
    assert at.button(key="view_toggle").label == TOGGLE_LABELS[MOBILE], where   # 🖥️ PC 화면으로 보기
    assert "max-width: 640px" in md_text(at), where                            # 모바일 스타일
    if pid in ("S-08", "S-04", "S-05", "S-06"):
        stepper = [b.label for b in at.button if (b.key or "").startswith("stepper_")]
        assert stepper == ["00 산불정보입력", "01 피해조사", "02 복원실행", "03 사후관리"], (where, stepper)
print(f"③ mobile render: {len(pages)} screens, ☰ menu only, stepper labels kept: OK")

# PC 기본 (주소·UA 없음) → PC 메뉴바
at = AppTest.from_file(MAIN, default_timeout=120)
at.session_state["current_page"] = "S-01"
at.run()
assert not at.exception and at.session_state["view_mode"] == PC
assert popover_labels(at) == [STATUS_MENU_LABEL, INPUT_MENU_LABEL], popover_labels(at)
assert at.button(key="view_toggle").label == TOGGLE_LABELS[PC]
assert "max-width: 640px" not in md_text(at)
print("   PC default: PC top bar, no mobile styles: OK")

# ② 전환 버튼·주소 우선 -----------------------------------------------------------
at.selectbox(key="dash_year").set_value(2025).run()
at.button(key="view_toggle").click().run()                    # PC → 모바일
assert at.session_state["view_mode"] == MOBILE and at.query_params["view"] in ("mobile", ["mobile"]), at.query_params
assert at.session_state["current_page"] == "S-01" and at.selectbox(key="dash_year").value == 2025
assert popover_labels(at) == ["☰ 메뉴"]
at.button(key="top_S-04").click().run()                       # 이동 후에도 모바일 유지
assert at.session_state["current_page"] == "S-04" and popover_labels(at) == ["☰ 메뉴"]
at.button(key="view_toggle").click().run()                    # 모바일 → PC, 화면 유지
assert at.session_state["view_mode"] == PC and at.session_state["current_page"] == "S-04"
assert popover_labels(at) == [STATUS_MENU_LABEL, INPUT_MENU_LABEL]
at.query_params["view"] = "mobile"                            # 주소 값이 세션 선택보다 우선
at.run()
assert at.session_state["view_mode"] == MOBILE
print("② toggle keeps page/filters, persists across navigation; URL view overrides: OK")

# ④ ☰ 항목 이동 ----------------------------------------------------------------
at = open_mobile("S-03")
expect = {
    "top_home": ("S-00", None), "top_status_map": ("S-01", HOME_TABS["map"]),
    "top_status_stats": ("S-01", HOME_TABS["stats"]), "top_status_records": ("S-01", HOME_TABS["records"]),
    "top_S-08": ("S-08", None), "top_S-04": ("S-04", None), "top_S-05": ("S-05", None),
    "top_S-06": ("S-06", None), "top_login": ("S-03", None),
}
for key, (page, tab) in expect.items():
    at.button(key=key).click().run()
    assert not at.exception, (key, at.exception)
    assert at.session_state["current_page"] == page, (key, at.session_state["current_page"])
    if tab:
        assert at.session_state["home_tab"] == tab, (key, at.session_state["home_tab"])
    assert at.session_state["selected_event_id"] == SELECTED, key
at.button(key="top_logo").click().run()
assert at.session_state["current_page"] == "S-00"
print("④ ☰ menu: 9 items + logo navigate like PC menu, selected event kept: OK")

# ⑤ 모바일 수치·잠금 = PC ----------------------------------------------------------
at = open_mobile("S-01")
exp = [e for e in at.expander if "조회 조건" in e.label]
assert len(exp) == 1 and exp[0].label == "🔎 조회 조건 · 전체", [e.label for e in at.expander]
text = md_text(at)
assert "2,020" in text and "134,928.49" in text
at.selectbox(key="dash_year").set_value(2025).run()
text = md_text(at)
assert "397" in text and "105,011.38" in text, "AC-02 2025"
assert [e.label for e in at.expander if "조회 조건" in e.label] == ["🔎 조회 조건 · 1개 적용 중"]
at.selectbox(key="dash_year").set_value("전체").run()
at.selectbox(key="dash_sido").set_value("경북").run()
text = md_text(at)
assert "274" in text and "117,535.91" in text, "AC-02 경북"
at.selectbox(key="dash_sido").set_value("전체").run()
at.selectbox(key="map_area_band").set_value("ge10000").run()
assert "3개소 · 총 115,584.48 ha" in md_text(at), "AC-03"
at.button(key="top_S-04").click().run()
save = [b for b in at.button if (b.key or "").endswith("_save")]
assert save and all(b.disabled for b in save), "AC-04 save must be locked"
assert any("읽기 전용 모드" in w.value for w in at.warning), "AC-04 lock banner"
assert at.button(key="s04_goto_auth").label == "기관 인증하기 →"
print("⑤ mobile S-01 numbers (2,020 / 397·105,011.38 / 274·117,535.91 / 3개소 115,584.48) & S-04 lock: OK")


# ⑥ Chrome 헤드리스(DevTools 휴대폰 흉내): 실제 User-Agent 판별 + 화면별 가로 넘침 측정 + 스크린샷 --------
# 데스크톱 Chrome은 창 폭 390px를 줘도 약 500px로 배치하므로, 뷰포트 자체를 휴대폰(390×844, mobile)으로 바꾼다.
import json  # noqa: E402

from _cdp_phone import OVERFLOW_JS, run_phone  # noqa: E402

SHOT_DIR = ROOT / "tests" / "screenshots"
SHOT_DIR.mkdir(exist_ok=True)
BODY = "document.body.innerText"


def click_js(text: str, scope: str = "document") -> str:
    return (f"(() => {{ const b = [...{scope}.querySelectorAll('button')]"
            f".find(b => b.innerText.trim().includes({json.dumps(text)})); if (b) {{ b.click(); return true; }} return false; }})()")


POPOVER = "(document.querySelector('[data-testid=\"stPopoverBody\"]') || document)"
# (스크린샷 이름, ☰ 메뉴 항목 글자, 화면이 다 그려졌는지 판단할 글자)
SCREENS = [
    ("home", None, "주요 산불 현황"),
    ("status_map", "🗺️ 피해지 지도 · 복원 진행도", "검색된 피해지 및 면적 목록"),
    ("status_stats", "📈 연도·지역별 산불 발생 통계", "산불 발생지 및 복원 정보 입력 현황"),
    ("status_records", "📄 전문가 복원·복구 기록", "기록 내용 검색"),
    ("input_s04", "📋 1. 피해 조사·계획", "피해 조사 및 계획 저장"),
    ("input_s08", "🔥 0. 산불 발생 등록", "산불 발생 정보 등록은"),
    ("auth_s03", "👤 기관 인증", "전문가 자격 확인"),
]


async def phone_steps(page):
    results = {}
    assert await page.wait_for(f"{BODY}.includes('주요 산불 현황')", 120), "홈이 그려지지 않음 (서비스 실행 여부 확인)"
    # 맨 아래 전환 버튼은 홈 본문보다 늦게 그려질 수 있어 기다린다
    results["mobile_menu"] = await page.wait_for(
        f"{BODY}.includes('☰ 메뉴') && {BODY}.includes({json.dumps(TOGGLE_LABELS[MOBILE])})", 30)
    for name, menu_item, ready in SCREENS:
        if menu_item:
            assert await page.eval(click_js("메뉴")), "☰ 메뉴 버튼 없음"
            assert await page.wait_for(f"!!document.querySelector('[data-testid=\"stPopoverBody\"]')", 15), "☰ 목록이 열리지 않음"
            assert await page.eval(click_js(menu_item, POPOVER)), menu_item
        assert await page.wait_for(f"{BODY}.includes({json.dumps(ready)})", 60), (name, ready)
        await page.eval("new Promise(r => setTimeout(r, 2500))")  # 지도·차트 그리기 대기
        results[name] = {
            "overflow_px": await page.eval(OVERFLOW_JS),
            "topbar_h": await page.eval("Math.round(document.querySelector('.st-key-wf_topbar').getBoundingClientRect().height)"),
        }
        await page.screenshot(SHOT_DIR / f"t30_mobile_{name}.png")
    return results


phone = run_phone(BASE_URL, UA_IPHONE, phone_steps, width=390, height=1600)
assert phone["mobile_menu"], "iPhone UA → 모바일 버전(☰ 메뉴·PC 화면으로 보기)"
for name, *_ in SCREENS:
    r = phone[name]
    assert r["overflow_px"] <= 0, (name, r)       # 가로 스크롤 없음
    assert r["topbar_h"] < 90, (name, r)           # 상단 메뉴가 한 줄 (로고 + ☰)
print("⑥ iPhone UA → mobile; 390px screens without horizontal overflow, one-line top bar:",
      ", ".join(f"{n}({phone[n]['overflow_px']}px/{phone[n]['topbar_h']}px)" for n, *_ in SCREENS))


async def pc_steps(page):
    assert await page.wait_for(f"{BODY}.includes('주요 산불 현황')", 120)
    await page.eval("new Promise(r => setTimeout(r, 2000))")
    await page.screenshot(SHOT_DIR / "t30_pc_home.png")
    return await page.wait_for(f"!{BODY}.includes('☰ 메뉴') && {BODY}.includes({json.dumps(STATUS_MENU_LABEL)})"
                           f" && {BODY}.includes({json.dumps(TOGGLE_LABELS[PC])})", 30)


assert run_phone(BASE_URL, UA_WIN, pc_steps, width=1440, height=900, mobile=False), "Windows UA → PC 버전"
print("   Windows UA → PC top bar; screenshots in", SHOT_DIR)

print("ALL T-30 CHECKS PASSED")