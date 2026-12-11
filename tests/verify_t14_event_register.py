"""T-14 검증: S-08 인증 전문가 산불 발생 정보 등록 (AC-11) — 미인증 차단, 필수값, 등록·반영, 중복 경고, 삭제 제한."""
import hashlib
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t14.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, logout_via_auth, open_app

from app.core.auth import login_expert
from app.core.database import get_event_status_map, list_user_events
from app.core.event_registry import EventInput, register_event

CSV_FILES = sorted((ROOT / "data").glob("*.csv"))
CSV_HASH = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in CSV_FILES}
NEW_ID = "WF-2026-0315-U001"
SEV = "중(Moderate) — 수목 고사율 30~70%"


def md(at) -> str:
    return " ".join(m.value for m in at.markdown)


def fk(at) -> str:
    return at.session_state["reg_form_key"]


# ① 미인증 → 폼 없음·잠금 안내, 등록 함수 직접 호출도 거부
at = open_app(120)
click_nav(at, "nav_S-08")
assert not at.exception, at.exception
assert at.session_state["current_page"] == "S-08"
assert len(at.button(key="reg_goto_auth").label) > 0
assert not [b for b in at.button if b.key in ("reg_submit", "reg_update")]
assert not at.date_input and not at.number_input
assert any("기관 인증을 받은 사용자만" in i.value for i in at.info)
try:
    register_event(EventInput(date(2026, 3, 15), "강원", 12.5), state={})
    raise AssertionError("미인증 등록이 허용됨")
except PermissionError:
    pass
assert list_user_events() == []
print("① 미인증: 등록 폼 없음·잠금 안내·인증 이동 버튼, 직접 호출도 PermissionError, DB 0건 OK")

# 인증
login_expert(agency_type="지자체", expert_code="LGG-2025-0322", email="seoyeon.park@korea.kr",
             password="korea2025!", state=at.session_state)
at.run()
assert at.button(key="reg_submit")

# ② 피해면적 비운 채 등록 → 차단
k = fk(at)
at.date_input(key=f"reg_occur_date_{k}").set_value(date(2026, 3, 15))
at.selectbox(key=f"reg_sido_{k}").set_value("강원")
at.text_input(key=f"reg_sigungu_{k}").input("삼척")
at.run()
at.button(key="reg_submit").click().run()
assert any("피해면적" in e.value for e in at.error), [e.value for e in at.error]
assert list_user_events() == []
# 미래 일자·일시 역전 차단
at.number_input(key=f"reg_area_{k}").set_value(12.5)
at.date_input(key=f"reg_occur_date_{k}").set_value(date(date.today().year + 1, 1, 1))
at.run(); at.button(key="reg_submit").click().run()
assert any("오늘" in e.value for e in at.error)
at.date_input(key=f"reg_occur_date_{k}").set_value(date(2026, 3, 15))
at.text_input(key=f"reg_occur_time_{k}").input("14:00")
at.date_input(key=f"reg_ext_date_{k}").set_value(date(2026, 3, 15))
at.text_input(key=f"reg_ext_time_{k}").input("09:00")
at.run(); at.button(key="reg_submit").click().run()
assert any("보다 빠릅니다" in e.value for e in at.error)
assert list_user_events() == []
print("② 필수값(피해면적) 누락·미래 일자·진화 일시 역전 → 저장 차단 OK")

# ③ 정상 등록 → ID 발급, 대시보드·지도 반영
at.text_input(key=f"reg_ext_time_{k}").input("18:30")
at.run(); at.button(key="reg_submit").click().run()
assert not at.exception, at.exception
assert [r["event_id"] for r in list_user_events()] == [NEW_ID]
assert any(NEW_ID in s.value for s in at.success)
assert at.session_state["selected_event_id"] == NEW_ID
assert "전문가 등록" in md(at)  # 상단 선택 대상지 배지

click_nav(at, "nav_S-01")
assert not at.exception, at.exception
assert "2,021" in md(at) and "134,940.99" in md(at), "전체 KPI에 등록 건 반영 안 됨"
at.selectbox(key="dash_source").set_value("공공데이터").run()
assert "2,020" in md(at) and "134,928.49" in md(at)
at.selectbox(key="dash_source").set_value("전문가 등록").run()
assert list(at.dataframe[0].value["사건ID"]) == [NEW_ID]
at.selectbox(key="dash_source").set_value("전체").run()

click_nav(at, "nav_S-01")  # T-17: 지도 = S-01 기본 탭
assert not at.exception, at.exception
assert "전문가 등록" in md(at) and "강원 삼척" in md(at)
lst = at.dataframe[0].value
assert "🆕 강원 삼척" in list(lst["피해지"])
print(f"③ 등록 → {NEW_ID} 발급, S-01 2,021건(+12.50 ha) / 공공데이터 필터 2,020건·134,928.49 ha, S-02 마커·배지 OK")

# ④ 같은 일자·지역 재등록 → 중복 경고, 체크 전 차단
at.button(key="map_register").click().run()
assert at.session_state["current_page"] == "S-08"
k = fk(at)
at.date_input(key=f"reg_occur_date_{k}").set_value(date(2026, 3, 15))
at.selectbox(key=f"reg_sido_{k}").set_value("강원")
at.text_input(key=f"reg_sigungu_{k}").input("삼척")
at.number_input(key=f"reg_area_{k}").set_value(3.0)
at.run()
assert any("중복 가능성" in w.value for w in at.warning)
at.button(key="reg_submit").click().run()
assert any("중복" in e.value for e in at.error) and len(list_user_events()) == 1
at.checkbox(key=f"reg_dup_ok_{k}").check().run()
at.button(key="reg_submit").click().run()
ids = sorted(r["event_id"] for r in list_user_events())
assert ids == [NEW_ID, "WF-2026-0315-U002"], ids
print("④ 중복 경고 표시, 확인 체크 전 차단 → 체크 후 U002 등록 OK")

# 수정: ID 유지
at.selectbox(key="reg_mode").set_value("WF-2026-0315-U002").run()
k = fk(at)
assert at.number_input(key=f"reg_area_{k}").value == 3.0
at.number_input(key=f"reg_area_{k}").set_value(4.25).run()
at.text_input(key=f"reg_evid_src_{k}").input("현장 재측량 결과").run()  # T-15: 수정 근거 필수
at.button(key="reg_update").click().run()
assert any("정보가 수정되었습니다" in s.value for s in at.success), [s.value for s in at.success]
assert {r["event_id"]: r["damage_area_ha"] for r in list_user_events()}["WF-2026-0315-U002"] == 4.25
# 기록 없는 사건 삭제 가능
at.selectbox(key="reg_mode").set_value("WF-2026-0315-U002").run()
at.button(key="reg_delete").click().run()
assert not at.exception, at.exception
assert [r["event_id"] for r in list_user_events()] == [NEW_ID]
assert at.selectbox(key="reg_mode").value == "__new__"
print("수정(ID 유지, 면적 3.00→4.25), 기록 없는 사건 삭제 OK")

# ⑤ 등록 사건으로 1단계 저장 → 단계 전이, 삭제 비활성
at.session_state["selected_event_id"] = NEW_ID
click_nav(at, "nav_S-04")
K4 = f"s04_{NEW_ID}"
assert "전문가 등록" in md(at)
at.selectbox(key=f"{K4}_sev").set_value(SEV).run()
at.button(key=f"{K4}_save").click().run()
assert not at.exception, at.exception
assert get_event_status_map()[NEW_ID]["stage_num"] == 1
click_nav(at, "nav_S-08")
at.selectbox(key="reg_mode").set_value(NEW_ID).run()
assert at.button(key="reg_delete").disabled
assert any("삭제할 수 없습니다" in c.value for c in at.caption)
print("⑤ 등록 사건 1단계 저장 → 1단계 전이, 복원·복구 기록 있어 삭제 버튼 비활성 OK")

# 로그아웃 후 다시 잠금, 열람은 가능
logout_via_auth(at)
assert at.button(key="reg_goto_auth") and not [b for b in at.button if b.key == "reg_submit"]
click_nav(at, "nav_S-01")  # T-17: 지도 = S-01 기본 탭
assert "강원 삼척" in " ".join(at.dataframe[0].value["피해지"])
print("로그아웃 → S-08 잠금, 등록 사건은 미인증 열람 가능 OK")

assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in CSV_FILES} == CSV_HASH
print("data/ CSV SHA256 무변경 OK")
print("ALL T-14 CHECKS PASSED")
