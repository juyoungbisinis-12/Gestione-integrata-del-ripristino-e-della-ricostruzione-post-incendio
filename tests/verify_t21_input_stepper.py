"""T-21 검증: 상단 Quick Stepper — 정보 입력 화면 전용 4단계 (PRD 11.9절 확인 기준 ①~③)."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t21.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

EXPECTED = [
    ("stepper_s08", "00 산불정보입력", "S-08"),
    ("stepper_s04", "01 피해조사", "S-04"),
    ("stepper_s05", "02 복원실행", "S-05"),
    ("stepper_s06", "03 사후관리", "S-06"),
]


def steppers(at) -> list[tuple[str, str, str]]:
    return [(b.key, b.label, b.proto.type) for b in at.main.button if (b.key or "").startswith("stepper_")]


at = open_app(120)
assert not at.exception, at.exception

# ① S-01·S-03에는 Stepper 없음
assert at.session_state["current_page"] == "S-01" and steppers(at) == [], steppers(at)
click_nav(at, "nav_S-03")
assert at.session_state["current_page"] == "S-03" and steppers(at) == [], steppers(at)
print("① S-01·S-03: Stepper 없음 OK")

# ② 입력 화면 4곳: 4개 순서·문구, 현재 화면 버튼만 강조
for nav_key in ["nav_S-08", "nav_S-04", "nav_S-05", "nav_S-06"]:
    click_nav(at, nav_key)
    assert not at.exception, at.exception
    pid = nav_key.removeprefix("nav_")
    got = steppers(at)
    assert [(k, label) for k, label, _ in got] == [(k, label) for k, label, _ in EXPECTED], got
    assert [k for k, _, typ in got if typ == "primary"] == [f"stepper_s{pid[-2:]}"], (pid, got)
print("② S-08·S-04·S-05·S-06: 00 산불정보입력 / 01 피해조사 / 02 복원실행 / 03 사후관리, 현재 화면만 강조 OK")

# ③ 00 산불정보입력 → S-08, 선택 대상지 유지
at.session_state["selected_event_id"] = "WF-2025-0322-0208"
at.run()
at.button(key="stepper_s08").click().run()
assert not at.exception, at.exception
assert at.session_state["current_page"] == "S-08"
assert at.session_state["selected_event_id"] == "WF-2025-0322-0208"
assert at.button(key="top_S-08").proto.type == "primary"  # T-25: 상단 메뉴바 하위 메뉴 강조
print("③ 00 산불정보입력 → S-08 이동, 선택 대상지 유지, 상단 하위 메뉴 '🔥 0. 산불 발생 등록' 강조 OK")

print("ALL T-21 CHECKS PASSED")
