"""T-32 검증: 사이트 이름 변경·「복원」/「복구」 용어 구분 (PRD 19장, 19.4절 ①~⑤).

①~④는 AppTest·소스 검사, ⑤는 실행 중인 서비스(http://localhost:8501)를 Chrome으로 열어 확인한다.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t32.db")

from streamlit.testing.v1 import AppTest  # noqa: E402

from _nav import MAIN  # noqa: E402
from app.core.navigation import HOME_TABS, INPUT_MENU_LABEL, PAGE_META, STATUS_MENU_LABEL  # noqa: E402

SITE = "산불 피해지 복원·복구 관리 시스템"
STATUS = "산불 발생 · 복원·복구 현황"
INPUT = "산불 및 복원·복구 정보 입력"
RECORDS_TAB = "📄 전문가 복원·복구 기록"
OLD = ["산림복원 통합관리", "산림복원 기관", "산불 발생 · 복원 현황", "산불 및 복원 정보 입력", "전문가 복원 기록",
       "복원 기록", "산불복원 담당자", "권장 복원 전략", "복원 관리 대상"]
KEEP = ["2. 복원 실행", "02 복원실행", "자연복원", "인공복원", "응급 복구", "항구 복구", "산림복구 수행기관",
        "복원 진행도", "복원 진행 현황", "목표 복원 면적", "복원 시작일", "복원 완료일", "복원 실행률", "복원 방식", "복원 단계"]

# ③④ 소스 검사 (app/ 전체)
src = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app").rglob("*.py"))
left = [o for o in OLD if o in src]
assert not left, f"옛 문구가 남음: {left}"
missing = [k for k in KEEP if k not in src]
assert not missing, f"유지 용어가 사라짐: {missing}"
assert re.search(r'page_title="산불 피해지 복원·복구 관리 시스템"', src), "브라우저 탭 제목"
print("③ no old names in app/ ④ 복원/복구 keep-terms intact, page_title updated: OK")

# ② 메뉴·탭 이름 상수
assert STATUS_MENU_LABEL == STATUS and INPUT_MENU_LABEL == INPUT
assert PAGE_META["S-01"]["title"] == STATUS and HOME_TABS["records"] == RECORDS_TAB
assert PAGE_META["S-03"]["title"] == "산림 복원·복구 기관 인증"


def run(page: str, mobile: bool = False) -> AppTest:
    at = AppTest.from_file(MAIN, default_timeout=120)
    if mobile:
        at.query_params["view"] = "mobile"
    at.session_state["current_page"] = page
    at.run()
    assert not at.exception, (page, mobile, at.exception)
    return at


def text(at: AppTest) -> str:
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption] + [b.label for b in at.button]
    parts += [t.label for t in at.tabs] if hasattr(at, "tabs") else []
    return "\n".join(parts)


for mobile in (False, True):
    mode = "mobile" if mobile else "PC"
    home = text(run("S-00", mobile))
    assert "산불 피해지 복원·복구 <span>관리 시스템</span>" in home, mode           # ① 홈 큰 제목
    assert "복원·복구 현황과 진행 상황" in home and "복원·복구 현황 확인" in home, mode
    if mobile:  # ② ☰ 목록 소제목 (PC 묶음 버튼 글자는 ⑤에서 실제 브라우저로 확인)
        assert STATUS in home and INPUT in home, mode
    s01 = run("S-01", mobile)
    body = text(s01)
    assert STATUS in body and "복구 대상" in body, mode                           # KPI 보조 문구
    s01.button(key="top_status_records").click().run()
    assert not s01.exception
    assert any(RECORDS_TAB in m.value or "복원·복구 기록" in m.value for m in s01.markdown) or \
        "복원·복구 기록" in text(s01), mode
    s03 = text(run("S-03", mobile))
    assert "산림 복원·복구 기관 인증" in s03, mode
    s04 = text(run("S-04", mobile))
    assert "조사 요약 및 복원·복구 방향" in s04 and "02 복원실행" in s04, mode     # 복원 실행 단계는 그대로
    for o in ("산림복원 통합관리", "산불 발생 · 복원 현황", "산불 및 복원 정보 입력", "전문가 복원 기록"):
        assert o not in home + body + s03 + s04, (mode, o)
    print(f"{mode}: ① home title ② menus {STATUS!r}/{INPUT!r}, records tab, S-03/S-04 wording: OK")

# ①⑤ 실제 브라우저: 탭 제목, PC 상단 메뉴 한 줄, 모바일 가로 넘침 0px
from _cdp_phone import OVERFLOW_JS, run_phone  # noqa: E402

BASE_URL = "http://localhost:8501/"
UA_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
UA_IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")
BODY = "document.body.innerText"
SHOT_DIR = ROOT / "tests" / "screenshots"
SHOT_DIR.mkdir(exist_ok=True)
TOPBAR_H = "Math.round(document.querySelector('.st-key-wf_topbar').getBoundingClientRect().height)"


def steps_for(name: str):
    async def steps(page):
        assert await page.wait_for(f"{BODY}.includes('주요 산불 현황')", 120), "홈이 그려지지 않음 (서비스 실행 여부 확인)"
        await page.eval("new Promise(r => setTimeout(r, 2500))")
        await page.screenshot(SHOT_DIR / f"t32_{name}_home.png")
        return {"title": await page.eval("document.title"), "topbar_h": await page.eval(TOPBAR_H),
                "overflow": await page.eval(OVERFLOW_JS),
                "has_status": await page.eval(f"{BODY}.includes({json.dumps(STATUS)}) && {BODY}.includes({json.dumps(INPUT)})")}
    return steps


for name, ua, w, mob in (("pc1280", UA_WIN, 1280, False), ("pc1440", UA_WIN, 1440, False), ("mobile", UA_IPHONE, 390, True)):
    r = run_phone(BASE_URL, ua, steps_for(name), width=w, height=900, mobile=mob)
    assert r["title"] == SITE, (name, r)
    assert r["overflow"] <= 0 and r["topbar_h"] < 90, (name, r)
    if not mob:
        assert r["has_status"], (name, r)
    print(f"⑤ {name}: title={r['title']!r}, top bar {r['topbar_h']}px, overflow {r['overflow']}px: OK")

print("ALL T-32 CHECKS PASSED")
