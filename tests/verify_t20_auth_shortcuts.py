"""T-20 검증: 전문가 인증 완료 화면의 「산불 및 복원·복구 정보 입력」 바로가기 4개 (PRD 11.8절 확인 기준 ①~③)."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t20.db")

from streamlit.testing.v1 import AppTest
from _nav import open_app, click_nav

from app.core.auth import login_expert

EXPECTED = [
    ("auth_go_S-08", "🔥 0. 산불 발생 등록", "S-08"),
    ("auth_go_S-04", "📋 1. 피해 조사·계획", "S-04"),
    ("auth_go_S-05", "🛠️ 2. 복원 실행", "S-05"),
    ("auth_go_S-06", "✅ 3. 사후 관리", "S-06"),
]


def open_auth_page(selected: str) -> AppTest:
    at = open_app(120)
    at.session_state["selected_event_id"] = selected
    login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr",
                 password="forest2025!", state=at.session_state)
    click_nav(at, "nav_S-03")
    assert not at.exception, at.exception
    assert at.session_state["current_page"] == "S-03"
    return at


SELECTED = "WF-2025-0322-0208"

# ① 인증 완료 패널: 소제목 + 버튼 4개(순서·이름), 옛 1단계 버튼 없음
at = open_auth_page(SELECTED)
main_md = " ".join(m.value for m in at.main.markdown)
assert "**📝 산불 및 복원·복구 정보 입력**" in main_md
shortcuts = [(b.key, b.label) for b in at.main.button if (b.key or "").startswith("auth_go_")]
assert shortcuts == [(k, label) for k, label, _ in EXPECTED], shortcuts
assert "auth_go_stage1" not in [b.key for b in at.main.button]
assert not any("계획으로 이동" in b.label for b in at.main.button)
assert any("입력할 화면을 고르세요" in c.value for c in at.caption)
print("① 소제목 '📝 산불 및 복원·복구 정보 입력' + 바로가기 4개(등록·1·2·3단계), 옛 1단계 버튼 없음 OK")

# ② ③ 각 버튼 → 해당 화면, 선택 대상지 유지, 좌측 묶음 펼침·해당 메뉴 강조
for key, _label, pid in EXPECTED:
    at = open_auth_page(SELECTED)
    at.button(key=key).click().run()
    assert not at.exception, at.exception
    assert at.session_state["current_page"] == pid, (key, at.session_state["current_page"])
    assert at.session_state["selected_event_id"] == SELECTED
    # T-25: 좌측 묶음 대신 상단 메뉴바 「산불 및 복원·복구 정보 입력 ▾」 하위 메뉴에서 해당 항목 강조 (PRD 15.1절)
    assert at.button(key=f"top_{pid}").proto.type == "primary", key
    assert not at.sidebar.button
print("② 각 버튼 → S-08·S-04·S-05·S-06 이동, 선택 대상지 유지 OK")
print("③ 이동 후 상단 메뉴바 하위 메뉴의 해당 항목 강조 OK")

print("ALL T-20 CHECKS PASSED")
