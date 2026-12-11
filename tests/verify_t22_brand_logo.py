"""T-22 검증: 브랜드 로고 적용 (PRD 12.3절 확인 기준 ①~③).

T-25 이후 로고 위치는 좌측 사이드바 맨 위 → 모든 화면 공통 상단 메뉴바 왼쪽(PRD 15.3절).
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t22.db")

from PIL import Image
from _nav import click_nav, open_app

ORIGINAL = ROOT / "ui설계" / "brand" / "logo_original.png"
APP_LOGO = ROOT / "app" / "assets" / "logo.png"
TEXT_LOGO = "🌲 산불 피해지 복원·복구 관리 시스템"


def topbar(at):
    """화면 맨 위 첫 컨테이너 = 공통 상단 메뉴바 (`wf_topbar`)."""
    first = next(c for c in at.main.children.values() if getattr(c, "type", "") == "flex_container")
    assert "top_home" in [b.key for b in first.button], "맨 위 컨테이너가 상단 메뉴바가 아님"
    return first


def bar_text(at) -> str:
    return " ".join(m.value for m in topbar(at).markdown)


def bar_images(at) -> int:
    return len(topbar(at).get("image"))


# ② 파일 위치: 원본은 디자인 폴더, 앱 사용본은 app/assets, data/에는 이미지 없음
assert ORIGINAL.is_file() and Image.open(ORIGINAL).size == (2179, 722), ORIGINAL
assert APP_LOGO.is_file() and Image.open(APP_LOGO).size == (900, 209), Image.open(APP_LOGO).size
assert not [p for p in (ROOT / "data").rglob("*") if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg"}]
print("② 원본 ui설계/brand/logo_original.png(2179×722, 2026-12-11 교체) · 앱용 app/assets/logo.png(900×209), data/에 이미지 없음 OK")

# ① 모든 화면(홈 포함) 상단 메뉴바 왼쪽에 로고 1개, 글자 로고 없음, 사이드바 없음
at = open_app(120)
assert not at.exception, at.exception
keys = ["nav_S-01", "nav_S-08", "nav_S-04", "nav_S-05", "nav_S-06", "nav_S-03", "nav_S-00"]
for key in keys:
    click_nav(at, key)
    assert not at.exception, (key, at.exception)
    assert bar_images(at) == 1, (key, bar_images(at))
    assert TEXT_LOGO not in bar_text(at), key
    assert not at.sidebar.children or not any(True for _ in at.sidebar.button), key
print(f"① {len(keys)}개 화면 모두 상단 메뉴바 로고 1개, 글자 로고·사이드바 없음 OK")

# ③ 로고 파일이 없으면 글자 로고로 대체, 오류 없음 (검증 후 반드시 복구)
hidden = APP_LOGO.with_name("logo.png.t22bak")
APP_LOGO.rename(hidden)
try:
    at2 = open_app(120)
    assert not at2.exception, at2.exception
    assert bar_images(at2) == 0 and TEXT_LOGO in bar_text(at2)
finally:
    hidden.rename(APP_LOGO)
assert APP_LOGO.is_file()
print("③ 로고 파일 없을 때 글자 로고로 대체, 오류 없음 (파일 복구 확인) OK")

print("ALL T-22 CHECKS PASSED")
