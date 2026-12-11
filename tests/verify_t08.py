"""T-08 검증: S-04 1단계 피해 조사 — 미인증 차단, 면적 초과 차단, 저장·추천, 새로고침 복원, 오류행 표기."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
TMP_DB = Path(tempfile.mkdtemp()) / "t08.db"
os.environ["WF_RESTORATION_DB"] = str(TMP_DB)  # 운영 DB 보호

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

from app.core.auth import login_expert
from app.core.data_loader import load_wildfire_events
from app.core.database import get_survey
from app.pages.s04_stage1_survey import validate_survey

EID = "WF-2025-0322-0192"
K = f"s04_{EID}"
TOTAL = 52707.30

# 0) 검증 함수
ok = ["수관화"], "침활 혼효림 (자연·인공 병행 권고)", "심(Severe) — 수목 고사율 70% 이상", "1등급 (즉시 응급 사방 필요)"
assert validate_survey(TOTAL, 14250, 38457.3, 0, 0, 0) == []
assert any("초과" in e for e in validate_survey(TOTAL, 30000, 30000, 0, 0, 0))
assert validate_survey(TOTAL, 0, 0, 0, 0, 0) == []  # 부분 저장: 필수 항목 검사 없음
print("validate_survey: OK")


def new_app():
    at = open_app(90)
    at.session_state["selected_event_id"] = EID
    click_nav(at, "nav_S-04")
    assert not at.exception, at.exception
    return at


# ① 미인증: 입력 잠금 + 저장 버튼 비활성 + 인증 유도
at = new_app()
assert any("읽기 전용 모드" in w.value for w in at.warning)
assert at.button(key=f"{K}_save").disabled
assert at.number_input(key=f"{K}_emg").disabled and at.selectbox(key=f"{K}_forest").disabled
try:  # 비활성 버튼은 사용자도 테스트 도구도 클릭할 수 없어야 함
    at.button(key=f"{K}_save").click()
    raise AssertionError("disabled save button was clickable")
except Exception as exc:
    assert "disabled" in str(exc), exc
assert get_survey(EID) is None
md = " ".join(m.value for m in at.markdown)
assert "219시간 20분" in md and "대형 산불" in md
print("① 미인증 저장 차단 OK (DB 미기록)")

# ② 인증 후 면적 초과
login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr",
             password="forest2025!", state=at.session_state)
at.run()
assert not at.button(key=f"{K}_save").disabled
at.number_input(key=f"{K}_emg").set_value(30000.0)
at.number_input(key=f"{K}_perm").set_value(30000.0)
at.checkbox(key=f"{K}_burn_수관화").check()
at.selectbox(key=f"{K}_forest").set_value(ok[1])
at.selectbox(key=f"{K}_sev").set_value(ok[2])
at.selectbox(key=f"{K}_risk").set_value(ok[3]).run()
assert any("초과합니다" in e.value for e in at.error), [e.value for e in at.error]  # 실시간 경고
at.button(key=f"{K}_save").click().run()
assert any("저장할 수 없습니다" in e.value for e in at.error)
assert get_survey(EID) is None
print("② 응급+항구 60,000 > 52,707.30 → 경고 및 저장 차단 OK")

# ③ 정상 저장 + 권장 전략
at.number_input(key=f"{K}_emg").set_value(14250.0)
at.number_input(key=f"{K}_perm").set_value(38457.3)
at.number_input(key=f"{K}_nat").set_value(9200.0)
at.checkbox(key=f"{K}_burn_지표화").check().run()
assert not at.error
assert any("인공·자연 혼합 복원 (사방 병행)" in s.value for s in at.success)
at.button(key=f"{K}_save").click().run()
assert not at.exception and not at.error
saved = get_survey(EID)
assert saved and saved["emergency_area_ha"] == 14250.0 and saved["permanent_area_ha"] == 38457.3
assert saved["burn_types"] == ["수관화", "지표화"] and saved["recommended_strategy"] == "인공·자연 혼합 복원 (사방 병행)"
assert "김민수" in saved["updated_by"]
assert any("저장되었습니다" in s.value for s in at.success)
print("③ 정상 저장 OK:", saved["recommended_strategy"], "|", saved["updated_by"])

# 2단계 이동 버튼
at.button(key=f"{K}_next").click().run()
assert at.session_state["current_page"] == "S-05" and at.session_state["selected_event_id"] == EID

# ④ 새로고침(새 세션) 후 복원 — 미인증 상태에서도 조회 가능
at2 = new_app()
assert at2.number_input(key=f"{K}_emg").value == 14250.0
assert at2.number_input(key=f"{K}_perm").value == 38457.3
assert at2.number_input(key=f"{K}_nat").value == 9200.0
assert at2.checkbox(key=f"{K}_burn_수관화").value and at2.checkbox(key=f"{K}_burn_지표화").value
assert not at2.checkbox(key=f"{K}_burn_지중화").value
assert at2.selectbox(key=f"{K}_forest").value == ok[1] and at2.selectbox(key=f"{K}_risk").value == ok[3]
print("④ 새 세션에서 저장 데이터 복원 OK")

# ⑤ 진화시간 오류 행 표기
df = load_wildfire_events()
err_id = df.loc[df["data_error_flag"].notna(), "event_id"].iloc[0]
at3 = open_app(90)
at3.session_state["selected_event_id"] = err_id
click_nav(at3, "nav_S-04")
md3 = " ".join(m.value for m in at3.markdown)
assert "산정 불가(원본 시각 오류)" in md3 and "데이터 오류" in md3, err_id
assert any(t.value == "원본 시각 오류 (산정 제외)" for t in at3.text_input)  # 표시 칸 키에 값 해시 포함(T-15)
print("⑤ 오류 행", err_id, "→ '산정 불가(원본 시각 오류)' 표기 OK")
print("ALL T-08 CHECKS PASSED")
