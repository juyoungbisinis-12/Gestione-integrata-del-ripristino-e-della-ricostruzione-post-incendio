"""T-09 검증: S-05 2단계 복원 실행 — 잠금, 면적 초과 차단, 50% 저장, 대시보드 실시간 반영."""
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t09.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

from app.core.auth import login_expert
from app.core.database import get_executions, get_platform_summary

EID = "WF-2025-0322-0192"
K = f"s05_{EID}"

at = open_app(90)
at.session_state["selected_event_id"] = EID
click_nav(at, "nav_S-05")
assert not at.exception, at.exception

# 0) 미인증 잠금
assert any("읽기 전용 모드" in w.value for w in at.warning)
assert at.button(key=f"{K}_save").disabled and at.number_input(key=f"{K}_target").disabled
assert at.checkbox(key=f"{K}_nat0_on").disabled
print("0) 미인증 잠금 OK")

login_expert(agency_type="수행기관", expert_code="FE-2025-0771", email="woojin.jung@foresteng.kr",
             password="restore2025!", state=at.session_state)
at.run()
assert not at.button(key=f"{K}_save").disabled

# 진행률 ↔ 완료 면적 양방향
at.date_input(key=f"{K}_start").set_value(date(2025, 5, 10))
at.number_input(key=f"{K}_target").set_value(50000.0).run()
at.number_input(key=f"{K}_done").set_value(10000.0).run()
assert at.slider(key=f"{K}_pct").value == 20.0, at.slider(key=f"{K}_pct").value
at.slider(key=f"{K}_pct").set_value(50.0).run()
assert at.number_input(key=f"{K}_done").value == 25000.0
print("양방향 연동: 완료 10,000 → 20.0% / 50% → 완료 25,000 OK")

# ① 자연 1종 + 인공 1종 합계 > 목표 → 차단
at.checkbox(key=f"{K}_nat0_on").check().run()
at.number_input(key=f"{K}_nat0_area").set_value(30000.0)
at.text_input(key=f"{K}_nat0_memo").input("신갈나무·굴참나무 맹아")
at.checkbox(key=f"{K}_art0_on").check().run()
at.number_input(key=f"{K}_art0_area").set_value(30000.0)
at.text_input(key=f"{K}_art0_memo").input("굴참나무 · 상수리나무").run()
assert any("목표 복원 면적" in e.value and "초과" in e.value for e in at.error)
at.button(key=f"{K}_save").click().run()
assert any("저장할 수 없습니다" in e.value for e in at.error) and get_executions(EID) == []
print("① 배정 합계 60,000 > 목표 50,000 → 저장 차단 OK")

# 목표 > 총 피해면적도 차단
at.number_input(key=f"{K}_target").set_value(60000.0).run()
at.button(key=f"{K}_save").click().run()
assert any("총 피해 면적" in e.value for e in at.error) and get_executions(EID) == []
print("   목표 60,000 > 피해 52,707.30 → 저장 차단 OK")

# ② 정상: 자연 20,000 + 인공 30,000 = 50,000, 진행률 50%
at.number_input(key=f"{K}_target").set_value(50000.0).run()
at.slider(key=f"{K}_pct").set_value(50.0).run()
at.number_input(key=f"{K}_nat0_area").set_value(20000.0).run()
assert not at.error
at.button(key=f"{K}_save").click().run()
assert not at.exception and not at.error
rows = get_executions(EID)
assert [(r["category"], r["allocated_area_ha"], r["completed_area_ha"], r["progress_pct"]) for r in rows] == [
    ("자연복원", 20000.0, 10000.0, 50.0), ("인공복원", 30000.0, 15000.0, 50.0)
], rows
assert rows[0]["start_date"] == "2025-05-10" and "정우진" in rows[0]["updated_by"]
assert any("저장되었습니다" in s.value for s in at.success)
print("② 정상 저장 OK")

# ③ 하단 테이블 완료 면적 50%
tbl = at.dataframe[0].value
assert list(tbl["완료 면적 (ha)"]) == [10000.0, 15000.0] and list(tbl["계획 면적 (ha)"]) == [20000.0, 30000.0]
print("③ 테이블 완료 면적 10,000 / 15,000 (각 50%) OK")

# ④ S-01 대시보드 반영
s = get_platform_summary()
assert (s["execution_rate_pct"], s["natural_ratio_pct"], s["artificial_ratio_pct"]) == (50.0, 40.0, 60.0), s
click_nav(at, "nav_S-01")
at.session_state["home_tab"] = "📈 연도·지역별 산불 발생 통계"  # T-17: 차트·표는 통계 탭
at.run()
assert not at.exception
kpi =" ".join(m.value for m in at.markdown if "wf-kpi-value" in m.value)
assert "50.0%" in kpi and "완료 25,000.00 / 계획 50,000.00 ha" in kpi and "자연 40.0% · 인공 60.0%" in kpi, kpi
assert len(at.get("plotly_chart")) == 2  # 연도별 + 자연/인공 도넛
row = at.dataframe[0].value
r0 = row[row["사건ID"] == EID].iloc[0]
assert r0["복원 방식"] == "인공 + 자연 병행" and "2단계" in r0["현재 단계"] and r0["진행률"] == 50.0
print("④ S-01 KPI 50.0%, 자연 40.0% / 인공 60.0%, 도넛 차트, 표 단계 반영 OK")

# 화면 복귀 시 저장값 재로딩 (위젯 키 정리 후)
click_nav(at, "nav_S-05")
assert not at.exception, at.exception
assert at.number_input(key=f"{K}_target").value == 50000.0 and at.slider(key=f"{K}_pct").value == 50.0
assert at.checkbox(key=f"{K}_nat0_on").value and at.number_input(key=f"{K}_art0_area").value == 30000.0
print("화면 복귀 후 저장값 유지 OK")

# 지도 반영 (T-17: S-01 지도 탭 + 공통 필터): 2단계 진행률 50% → 연두(#7FB069) 마커 그룹
import json  # noqa: E402

click_nav(at, "nav_S-01")
at.session_state["home_tab"] = "🗺️ 피해지 지도 · 복원 진행도"
at.selectbox(key="map_stage").set_value("2").run()
assert "1개소 · 총 52,707.30 ha" in " ".join(m.value for m in at.markdown)
groups = {t["name"]: t["marker"]["color"] for t in json.loads(at.get("plotly_chart")[0].proto.spec)["data"]}
assert groups.get("2단계 실행 50% 이상") == "#7FB069", groups
print("지도 탭 단계 필터 '2단계' → 1개소 · 총 52,707.30 ha, 진행률 50% 연두 마커 OK")
print("ALL T-09 CHECKS PASSED")
