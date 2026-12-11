"""T-15 검증: 근거 기반 산불 발생 정보 정정 (AC-12) — 공공데이터·전문가 등록 사건 모두, 인증·근거 필수, 이력, 원본 복귀."""
import hashlib
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t15.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, logout_via_auth, open_app

from app.core.auth import login_expert
from app.core.data_loader import load_wildfire_events
from app.core.database import get_correction_history, get_public_overrides, upsert_survey
from app.core.event_registry import EventInput, correct_event

CSV_FILES = sorted((ROOT / "data").glob("*.csv"))
CSV_HASH = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in CSV_FILES}
E1 = "WF-2025-0322-0192"   # 경북 의성 안계 용기 52,707.30 ha
EERR = "WF-2025-0214-0341"  # 원본 진화 종료 시각 오류 행
PUB = load_wildfire_events().set_index("event_id")


def md(at) -> str:
    return " ".join(m.value for m in at.markdown)


def fk(at) -> str:
    return at.session_state["reg_form_key"]


def open_edit(at, eid: str) -> None:
    """S-01 지도 탭(구 S-02) 인스펙터의 '발생 정보 수정' 버튼으로 S-08 정정 모드 진입."""
    at.session_state["selected_event_id"] = eid
    at.session_state["home_tab"] = "🗺️ 피해지 지도 · 복원 진행도"
    click_nav(at, "nav_S-01")
    at.button(key="map_edit_event").click().run()
    assert not at.exception, at.exception
    assert at.session_state["current_page"] == "S-08"


# ① 미인증: 수정 버튼 → 잠금, 직접 호출 거부
at = open_app(120)
open_edit(at, E1)
assert at.button(key="reg_goto_auth") and not [b for b in at.button if b.key == "reg_update"]
d = EventInput(date(2025, 3, 22), "경북", 52800.0)
try:
    correct_event(E1, d, d, {}, "근거", state={})
    raise AssertionError("미인증 정정 허용")
except PermissionError:
    pass
assert get_public_overrides() == {}
print("① 미인증: S-08 잠금, 직접 호출 PermissionError, 정정 0건 OK")

# 인증 후 같은 경로로 진입 → 공공데이터 정정 모드, 현재 값 채워짐
login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr",
             password="forest2025!", state=at.session_state)
open_edit(at, E1)
assert at.selectbox(key="reg_mode").value == E1
assert any("공공데이터 정정" in i.value for i in at.info)
k = fk(at)
assert at.number_input(key=f"reg_area_{k}").value == 52707.3
assert at.selectbox(key=f"reg_sido_{k}").value == "경북"
assert not [b for b in at.button if b.key == "reg_delete"]  # 공공데이터 삭제 불가
print("② 인증 → 공공데이터 정정 모드, 현재 값(52,707.30 ha·경북) 자동 채움, 삭제 버튼 없음 OK")

# ③ 근거 없이 저장 → 차단 / 변경 없이 저장 → 안내
at.number_input(key=f"reg_area_{k}").set_value(52800.0).run()
assert "피해면적(ha)" in " ".join(c.value for c in at.caption)  # 변경 예정 미리보기
at.button(key="reg_update").click().run()
assert any("수정 근거" in e.value for e in at.error), [e.value for e in at.error]
assert get_public_overrides() == {}
at.number_input(key=f"reg_area_{k}").set_value(52707.3)
at.text_input(key=f"reg_evid_src_{k}").input("경북도 산불 피해 최종 집계(2025-04-14)").run()
at.button(key="reg_update").click().run()
assert any("변경한 항목이 없습니다" in i.value for i in at.info)
assert get_public_overrides() == {}
print("③ 근거 없음 → 차단, 변경 없음 → 안내, DB 미기록 OK")

# ④ 근거와 함께 정정 → 이력·화면 반영
at.number_input(key=f"reg_area_{k}").set_value(52800.0)
at.text_input(key=f"reg_cause_detail_{k}").input("성묘객 실화(경찰 수사 결과)")
at.text_area(key=f"reg_evid_note_{k}").input("현장 재측량으로 92.70 ha 추가 확인")
at.run()
at.button(key="reg_update").click().run()
assert not at.exception, at.exception
assert any("정보가 수정되었습니다" in s.value for s in at.success), [s.value for s in at.success]
ov = get_public_overrides()[E1]
assert ov["damage_area_ha"] == 52800.0 and ov["cause_detail"] == "성묘객 실화(경찰 수사 결과)", ov
hist = get_correction_history(E1)
assert len(hist) == 2 and {h["field"] for h in hist} == {"damage_area_ha", "cause_detail"}
h_area = next(h for h in hist if h["field"] == "damage_area_ha")
assert h_area["old_value"] == 52707.3 and h_area["new_value"] == 52800.0
assert h_area["evidence_source"].startswith("경북도") and "KFS-2025-0418" in h_area["corrected_by"]
assert any("정보 수정 이력" in m for m in [x.value for x in at.markdown])
assert "52,800.00" in md(at) and "정보 정정됨" in md(at)  # 상단 컨텍스트 바
print("④ 정정 저장: 면적 52,707.30→52,800.00, 세부원인 정정, 이력 2건(근거·수정자), 상단 배지 OK")

click_nav(at, "nav_S-01")
at.session_state["home_tab"] = "📈 연도·지역별 산불 발생 통계"  # T-17: 출처 열이 있는 사건 표는 통계 탭
at.run()
assert not at.exception, at.exception
assert "135,021.19" in md(at), "대시보드 총면적에 정정값 미반영"
tbl = at.dataframe[0].value
assert tbl.loc[tbl["사건ID"] == E1, "출처"].iloc[0] == "공공데이터 (정정)"
click_nav(at, "nav_S-04")
assert not at.exception, at.exception
assert "정보 정정됨" in md(at)
print("   S-01 총면적 135,021.19 ha·출처 '공공데이터 (정정)', S-04 정정 배지 OK")

# ⑤ 복원·복구 기록 면적보다 작게 정정 → 차단
upsert_survey(event_id=E1, emergency_area_ha=30000, permanent_area_ha=22000, updated_by="test")
open_edit(at, E1)
k = fk(at)
at.number_input(key=f"reg_area_{k}").set_value(50000.0)
at.text_input(key=f"reg_evid_src_{k}").input("오기 확인").run()
at.button(key="reg_update").click().run()
assert any("응급+항구" in e.value for e in at.error), [e.value for e in at.error]
assert get_public_overrides()[E1]["damage_area_ha"] == 52800.0
print("⑤ 정정 면적 50,000 < 1단계 응급+항구 52,000 → 차단 OK")

# ⑥ 원본 시각 오류 행: 진화 종료 칸 비워 둠 → 확인 값 입력 시 오류 해소
ev = PUB.loc[EERR]
assert isinstance(ev["data_error_flag"], str)
open_edit(at, EERR)
k = fk(at)
assert at.date_input(key=f"reg_ext_date_{k}").value is None
occ = ev["occur_datetime"].date()
at.date_input(key=f"reg_ext_date_{k}").set_value(occ + timedelta(days=1))
at.text_input(key=f"reg_ext_time_{k}").input("12:00")
at.text_input(key=f"reg_evid_src_{k}").input("관할 산림청 진화 종료 보고서").run()
at.button(key="reg_update").click().run()
assert not at.exception, at.exception
assert any("정보가 수정되었습니다" in s.value for s in at.success), [e.value for e in at.error]
click_nav(at, "nav_S-04")
assert "데이터 오류" not in md(at) and "산정 불가" not in md(at)
print(f"⑥ 원본 오류 행({EERR}) 진화 종료 일시 정정 → 오류 플래그 해소, 소요시간 산정 OK")

# ⑦ 원본 값으로 되돌리기: 근거 필수 → 복귀 후 이력 유지
open_edit(at, E1)
k = fk(at)
assert not at.button(key="reg_revert").disabled
at.button(key="reg_revert").click().run()
assert any("되돌리는 근거" in e.value for e in at.error)
at.text_input(key=f"reg_evid_src_{k}").input("상급기관 확정 통계 재확인").run()
at.button(key="reg_revert").click().run()
assert not at.exception, at.exception
assert E1 not in get_public_overrides()
hist = get_correction_history(E1)
assert len(hist) == 4 and sum(h["is_revert"] for h in hist) == 2
assert "52,707.30" in md(at)
assert at.button(key="reg_revert").disabled
print("⑦ 원본 복귀: 근거 없으면 차단 → 복귀 후 52,707.30 ha, 이력 4건(정정 2·복귀 2) 유지 OK")

# ⑧ 전문가 등록 사건 수정도 근거와 함께 이력
at.selectbox(key="reg_mode").set_value("__new__").run()
k = fk(at)
at.date_input(key=f"reg_occur_date_{k}").set_value(date(2026, 4, 2))
at.selectbox(key=f"reg_sido_{k}").set_value("강원")
at.number_input(key=f"reg_area_{k}").set_value(5.0).run()
at.button(key="reg_submit").click().run()
uid = "WF-2026-0402-U001"
at.selectbox(key="reg_mode").set_value(uid).run()
k = fk(at)
at.number_input(key=f"reg_area_{k}").set_value(6.5)
at.text_input(key=f"reg_evid_src_{k}").input("드론 촬영 판독").run()
at.button(key="reg_update").click().run()
uh = get_correction_history(uid)
assert len(uh) == 1 and uh[0]["event_source"] == "전문가 등록" and uh[0]["new_value"] == 6.5
print("⑧ 전문가 등록 사건 수정 → 근거와 함께 이력 1건 OK")

# 로그아웃 → 잠금, 원본 CSV 무변경
logout_via_auth(at)
assert at.button(key="reg_goto_auth")
assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in CSV_FILES} == CSV_HASH
print("로그아웃 → 잠금, data/ CSV SHA256 무변경 OK")
print("ALL T-15 CHECKS PASSED")
