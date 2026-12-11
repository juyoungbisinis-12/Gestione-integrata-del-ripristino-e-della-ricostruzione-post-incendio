"""T-24 검증: 「전문가 인증」 → 「기관 인증」 화면 문구 (PRD 14장 확인 기준)."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t24.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

from app.core.auth import login_expert

OLD = ("전문가 인증", "인증 전문가", "인증된 전문가")
PAGES = ["nav_S-01", "nav_S-08", "nav_S-04", "nav_S-05", "nav_S-06", "nav_S-03"]


def screen_text(at: AppTest) -> str:
    parts = []
    for kind in ("markdown", "caption", "info", "success", "error", "warning"):
        parts += [str(e.value) for e in getattr(at, kind)]
    parts += [b.label for b in at.button]
    parts += [str(t.label) for t in at.tabs]
    return "\n".join(parts)


def check(at: AppTest, where: str) -> str:
    text = screen_text(at)
    found = [o for o in OLD if o in text]
    assert not found, (where, found)
    return text


seen = ""
# 미인증: 홈 + 6개 화면
home = AppTest.from_file(str(ROOT / "app" / "main.py"), default_timeout=120).run()
seen += check(home, "S-00")
at = open_app(120)
for key in PAGES:
    click_nav(at, key)
    assert not at.exception, (key, at.exception)
    seen += check(at, f"미인증 {key}")
# T-25: 좌측 메뉴 `🔐 기관 인증`은 사이드바 제거로 상단 메뉴바 `👤 로그인`으로 바뀌어 확인 대상에서 뺀다 (PRD 15.3절)
# T-28: 컨텍스트 바 `🔒 미인증 · 기관 인증` 배지 제거, 상단 버튼은 `👤 기관 인증` (PRD 15.1·15.2절)
assert "🔐 기관 인증" not in seen and "👤 로그인" not in seen and "🔒 미인증 · 기관 인증" not in seen
assert "👤 기관 인증" in seen
for new in ("산림 복원·복구 기관 인증", "🔓 기관 인증 및 입력 권한 활성화",
            "기관 인증하기 →", "기관 인증을 받은 사용자만", "기관 인증 사용자가 직접 등록"):
    assert new in seen, new
print("① 미인증: 홈·6개 화면에 옛 문구 없음, 메뉴·제목·배지·잠금·등록 안내에 '기관 인증' 표시 OK")

# 인증 완료 화면
at = open_app(120)
click_nav(at, "nav_S-03")
at.selectbox(key="auth_agency").set_value("산림청")  # verify_t05와 같은 방식
at.text_input(key="auth_code").input("KFS-2025-0418")
at.text_input(key="auth_email").input("minsu.kim@forest.go.kr")
at.text_input(key="auth_password").input("forest2025!")
next(b for b in at.button if "입력 권한 활성화" in b.label).click().run()
assert at.session_state["expert_auth"]["authenticated"] is True
text = check(at, "인증 완료")
assert "기관 인증이 완료되었습니다" in text, text[:300]
# 완료 안내(flash)는 패널 버튼을 누를 때까지 남는 기존 동작이므로, 지운 상태로 재방문 문구를 확인
del at.session_state["auth_flash"]
click_nav(at, "nav_S-01")
click_nav(at, "nav_S-03")
assert "현재 기관 인증 상태입니다" in check(at, "인증 상태 재방문")
print("② 인증 완료 패널: '기관 인증이 완료되었습니다' / 재방문 '현재 기관 인증 상태입니다' OK")

print("ALL T-24 CHECKS PASSED")
