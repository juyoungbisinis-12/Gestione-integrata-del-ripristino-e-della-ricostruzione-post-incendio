"""T-16 검증 (AC-13): 화면 문구 원문 보존 — 문서 언어 한국어 선언 및 브라우저 자동 번역 차단.

1) AppTest: 모든 화면에서 언어·번역 금지 스크립트가 렌더링되는지, 입력 화면 Stepper 원문 문구 확인.
2) Chrome 헤드리스: 실행 중인 서비스(WF_BASE_URL, 기본 http://localhost:8501)에 접속해
   스크립트 실행 후 렌더링된 DOM의 <html> 속성과 번역 금지 메타 태그를 확인.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

BASE_URL = os.environ.get("WF_BASE_URL", "http://localhost:8501")

# 1) AppTest — 모든 화면에서 스크립트 주입 + Stepper 원문 문구
at = open_app(60)
assert not at.exception, at.exception


def lang_scripts(at) -> list[str]:
    bodies = [str(e.proto) for e in at.get("iframe")]
    # proto 문자열에서는 따옴표가 이스케이프되므로 원문으로 되돌려 비교
    return [b.replace('\\"', '"').replace("\\'", "'") for b in bodies if "notranslate" in b]


def check_script(at, where: str) -> None:
    scripts = lang_scripts(at)
    assert len(scripts) == 1, (where, len(scripts))
    s = scripts[0]
    assert 'setAttribute("translate", "no")' in s, where
    assert 'classList.add("notranslate")' in s, where
    assert 'meta[name="google"][content="notranslate"]' in s, where  # 중복 추가 방지 조건


check_script(at, "S-01 initial")
# T-21: Stepper는 정보 입력 화면에서만 4단계로 보인다 (PRD 11.9절)
assert not any((b.key or "").startswith("stepper_") for b in at.button)

nav_keys = ["nav_S-01", "nav_S-08", "nav_S-04", "nav_S-05", "nav_S-06", "nav_S-03", "nav_S-00"]
for key in nav_keys:
    click_nav(at, key)
    assert not at.exception, at.exception
    check_script(at, key)
    if key == "nav_S-04":
        stepper = {b.key: b.label for b in at.button if b.key and b.key.startswith("stepper_")}
        assert stepper == {"stepper_s08": "00 산불정보입력", "stepper_s04": "01 피해조사",
                           "stepper_s05": "02 복원실행", "stepper_s06": "03 사후관리"}, stepper
        print("stepper labels (S-04):", list(stepper.values()))
print(f"AppTest: language/no-translate script on all {len(nav_keys)} pages: OK")

# 2) Chrome 헤드리스 — 렌더링된 실제 DOM
CHROME_CANDIDATES = [
    shutil.which("chrome"),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]
browser = next((p for p in CHROME_CANDIDATES if p and Path(p).exists()), None)
assert browser, "Chrome/Edge 실행 파일을 찾을 수 없습니다."

def dump_dom() -> str:
    with tempfile.TemporaryDirectory() as profile:
        proc = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                f"--user-data-dir={profile}",
                "--lang=en-US",
                "--virtual-time-budget=40000",
                "--dump-dom",
                BASE_URL,
            ],
            capture_output=True,
            timeout=180,
        )
    out = proc.stdout.decode("utf-8", errors="replace")
    assert out.strip(), f"빈 DOM (서비스 {BASE_URL} 실행 여부 확인): {proc.stderr[-500:]!r}"
    return out


# 서비스 재시작 직후 첫 접속은 데이터 캐시 적재로 렌더링이 늦을 수 있어, 화면이 다 그려지지 않았으면 1회 재시도
dom = dump_dom()
if "주요 산불 현황" not in dom or 'lang="ko"' not in re.search(r"<html[^>]*>", dom).group(0):
    print("first load not finished, retrying once")
    dom = dump_dom()

html_tag = re.search(r"<html[^>]*>", dom).group(0)
print("rendered:", html_tag)
assert 'lang="ko"' in html_tag, html_tag
assert 'translate="no"' in html_tag, html_tag
assert "notranslate" in re.search(r'class="([^"]*)"', html_tag).group(1), html_tag
metas = re.findall(r'<meta[^>]*name="google"[^>]*content="notranslate"[^>]*>', dom)
assert len(metas) == 1, metas
# 첫 화면은 홈(S-00, T-23)이므로 홈 문구 원문으로 확인
for label in ("산불 이후, 숲의 회복을 함께 관리하는", "산림 회복 모니터링", "주요 산불 현황"):
    assert label in dom, label
assert "손해" not in dom
print("Chrome headless DOM: lang=ko, translate=no, notranslate meta x1, Korean labels: OK")

print("ALL T-16 CHECKS PASSED")
