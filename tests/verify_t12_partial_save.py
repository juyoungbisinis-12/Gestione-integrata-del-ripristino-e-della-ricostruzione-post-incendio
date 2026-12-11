"""T-12 검증: 부분 저장 원칙(AC-09) — 한 항목만 입력해도 1·2·3단계 저장, 무입력 저장 차단, 구버전 DB 이전."""
import os
import sqlite3
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp())
os.environ["WF_RESTORATION_DB"] = str(TMP / "t12.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

from app.core.auth import login_expert
from app.core.database import (
    get_event_status_map,
    get_exec_plan,
    get_executions,
    get_monitorings,
    get_platform_summary,
    get_survey,
    init_db,
)

EID = "WF-2025-0322-0208"  # 경북 의성 안평 괴산 46,575.20 ha
SEV = "중(Moderate) — 수목 고사율 30~70%"

# ---------------------------------------------------------------- 0) 구버전 DB 자동 이전
legacy = TMP / "legacy.db"
with sqlite3.connect(legacy) as conn:
    conn.executescript(
        """
        CREATE TABLE post_monitorings (
            monitor_id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL,
            completion_date TEXT NOT NULL, inspection_date TEXT NOT NULL, vegetation_grade TEXT NOT NULL,
            survival_rate_pct REAL NOT NULL DEFAULT 0.0, soil_erosion_status TEXT NOT NULL,
            inspector_name TEXT NOT NULL, inspection_note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
        );
        INSERT INTO post_monitorings VALUES (7, 'WF-X', '2025-01-01', '2025-02-01', '양호', 90.0, '안정', '홍길동', '기존', '2025-02-01 10:00:00');
        """
    )
init_db(legacy)
with sqlite3.connect(legacy) as conn:
    notnull = {r[1]: r[3] for r in conn.execute("PRAGMA table_info(post_monitorings)")}
    kept = conn.execute("SELECT monitor_id, survival_rate_pct, inspection_note FROM post_monitorings").fetchall()
assert notnull["survival_rate_pct"] == 0 and kept == [(7, 90.0, "기존")], (notnull, kept)
init_db(legacy)  # 재실행해도 안전(멱등)
print("0) 구버전 DB 이전: 활착률 NULL 허용, 기존 기록 보존, 멱등 OK")

# ---------------------------------------------------------------- 앱 흐름
at = open_app(120)
at.session_state["selected_event_id"] = EID
login_expert(agency_type="연구기관", expert_code="NIFOS-2025-0109", email="jieun.lee@forest.go.kr",
             password="science2025!", state=at.session_state)
click_nav(at, "nav_S-04")
assert not at.exception, at.exception
K4, K5, K6 = f"s04_{EID}", f"s05_{EID}", f"s06_{EID}"

# 1) 무입력 저장 → 기록 안 됨
at.button(key=f"{K4}_save").click().run()
assert any("새로 입력하거나 변경한 항목이 없습니다" in i.value for i in at.info)
assert get_survey(EID) is None
print("1) S-04 무입력 저장 → 안내, DB 미기록 OK")

# 2) S-04 피해 강도만 입력
at.selectbox(key=f"{K4}_sev").set_value(SEV).run()
at.button(key=f"{K4}_save").click().run()
assert not at.exception and not at.error
s = get_survey(EID)
assert s and s["severity_grade"] == SEV and s["forest_type"] == "" and s["emergency_area_ha"] == 0.0
assert s["burn_types"] == [] and s["recommended_strategy"] == ""  # 임상·위험도 없으면 전략 미산출
assert any("저장 항목: 피해 강도" in x.value for x in at.success)
assert get_event_status_map()[EID]["stage_num"] == 1
# 같은 값으로 다시 저장 → 변경 없음 안내
at.button(key=f"{K4}_save").click().run()
assert any("새로 입력하거나 변경한 항목이 없습니다" in i.value for i in at.info)
print("2) S-04 '피해 강도'만 저장 OK (전략 미산출, 1단계 전이, 재저장 시 변경 없음 안내)")

# 정합성 검증은 유지: 응급만 입력해도 초과면 차단
at.number_input(key=f"{K4}_emg").set_value(50000.0).run()
at.button(key=f"{K4}_save").click().run()
assert any("저장할 수 없습니다" in e.value for e in at.error) and get_survey(EID)["emergency_area_ha"] == 0.0
at.number_input(key=f"{K4}_emg").set_value(0.0).run()
print("   응급 50,000 > 피해 46,575.20 → 부분 입력이어도 정합성 차단 유지 OK")

# 3) S-05 복원 시작일만 입력
at.button(key="stepper_s05").click().run()
assert not at.exception, at.exception
at.button(key=f"{K5}_save").click().run()
assert any("새로 입력하거나 변경한 항목이 없습니다" in i.value for i in at.info) and get_exec_plan(EID) is None
at.date_input(key=f"{K5}_start").set_value(date(2026, 3, 2)).run()
at.button(key=f"{K5}_save").click().run()
assert not at.exception and not at.error
plan = get_exec_plan(EID)
assert plan and plan["start_date"] == "2026-03-02" and get_executions(EID) == []
assert any("저장 항목: 복원 시작일" in x.value for x in at.success)
assert get_event_status_map()[EID]["stage_num"] == 2
assert not at.button(key=f"{K5}_next").disabled
print("3) S-05 '복원 시작일'만 저장 OK (공법 없이 계획 보존, 2단계 전이)")

# 공법 1개만(면적 없이) 체크 + 메모
at.checkbox(key=f"{K5}_art1_on").check().run()
at.text_input(key=f"{K5}_art1_memo").input("사방댐 2개소 예정").run()
at.button(key=f"{K5}_save").click().run()
rows = get_executions(EID)
assert [(r["method_name"], r["allocated_area_ha"], r["species_or_facility_memo"]) for r in rows] == [
    ("사방 및 토양안정 공법", 0.0, "사방댐 2개소 예정")
], rows
print("   공법 '사방 및 토양안정 공법' 메모만 저장 OK")

# 4) S-06 점검 소견만 입력
at.button(key="stepper_s06").click().run()
assert not at.exception, at.exception
next(b for b in at.button if "사후 점검 기록 등록" in b.label).click().run()
assert any("새로 입력한 항목이 없습니다" in i.value for i in at.info) and get_monitorings(EID) == []
at.text_area(key=f"{K6}_note").input("우기 전 사방댐 주변 배수로 정비 필요")  # 폼 위젯: 등록 클릭 시 함께 전송
next(b for b in at.button if "사후 점검 기록 등록" in b.label).click().run()
assert not at.exception and not at.error
logs = get_monitorings(EID)
assert len(logs) == 1 and logs[0]["inspection_note"].startswith("우기 전") and logs[0]["survival_rate_pct"] is None
assert logs[0]["completion_date"] == "" and logs[0]["inspection_date"] == ""
assert at.text_area(key=f"{K6}_note").value in ("", None)  # 등록 후 입력칸 비움
md = " ".join(m.value for m in at.markdown)
assert "총 1건 기록됨" in md and "— %" in md
assert get_event_status_map()[EID]["stage_num"] == 3
print("4) S-06 '점검 소견'만 등록 OK (활착률 NULL, 3단계 전이, 입력칸 비움)")

# 이어서 활착률만 추가 → 요약 카드에 반영
at.number_input(key=f"{K6}_surv").set_value(72.5)
next(b for b in at.button if "사후 점검 기록 등록" in b.label).click().run()
md = " ".join(m.value for m in at.markdown)
assert "72.5 %" in md and "총 2건 기록됨" in md
# 일자 역전은 부분 입력이어도 차단
at.date_input(key=f"{K6}_comp").set_value(date(2026, 5, 1))
at.date_input(key=f"{K6}_insp").set_value(date(2026, 4, 1))
next(b for b in at.button if "사후 점검 기록 등록" in b.label).click().run()
assert any("빠릅니다" in e.value for e in at.error) and len(get_monitorings(EID)) == 2
print("   활착률만 추가 등록 → 요약 72.5 %, 일자 역전 차단 유지 OK")

# 5) S-01 / S-02 반영 및 재진입 유지
click_nav(at, "nav_S-01"); assert not at.exception
at.session_state["home_tab"] = "📈 연도·지역별 산불 발생 통계"  # T-17: 사건 표는 통계 탭
at.run(); assert not at.exception
tbl = at.dataframe[0].value
assert tbl[tbl["사건ID"] == EID].iloc[0]["현재 단계"] == "🟢 3단계: 사후 관리"
assert get_platform_summary()["monitoring_event_count"] == 1
at2 = open_app(120)
at2.session_state["selected_event_id"] = EID
click_nav(at2, "nav_S-04")
assert at2.selectbox(key=f"{K4}_sev").value == SEV and at2.selectbox(key=f"{K4}_forest").value is None
at2.button(key="stepper_s05").click().run()
assert at2.date_input(key=f"{K5}_start").value == date(2026, 3, 2) and at2.checkbox(key=f"{K5}_art1_on").value
print("5) S-01 단계 반영, 새 세션 재진입 시 부분 입력값 유지 OK")
print("ALL T-12 CHECKS PASSED")
