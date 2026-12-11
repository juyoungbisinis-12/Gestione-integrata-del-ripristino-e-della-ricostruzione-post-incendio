"""T-10 검증: S-06 3단계 사후 관리 — 잠금, 일자 역전·활착률 범위 차단, 등록·누적 로그, S-01/S-02 반영."""
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t10.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

from app.core.auth import login_expert
from app.core.database import get_monitorings, replace_executions

EID = "WF-2025-0322-0192"
K = f"s06_{EID}"

# 선행: 2단계 실행 등록(T-09 흐름 재현)
replace_executions(event_id=EID, rows=[
    {"category": "자연복원", "method_name": "맹아갱신 (Sprout)", "start_date": "2025-05-10",
     "event_target_area_ha": 50000, "allocated_area_ha": 20000, "progress_pct": 100},
    {"category": "인공복원", "method_name": "인공 조림 (내화수종 식재)", "start_date": "2025-05-10",
     "event_target_area_ha": 50000, "allocated_area_ha": 30000, "progress_pct": 100},
], updated_by="test")

at = open_app(90)
at.session_state["selected_event_id"] = EID

# 사전: 지도 탭(T-17: S-01 기본 탭)에서 2단계 진행도 마커
click_nav(at, "nav_S-01")


def marker_groups(at):
    spec = json.loads(at.get("plotly_chart")[0].proto.spec)
    return {t["name"]: (t["marker"]["color"], [c[0] for c in t["customdata"]]) for t in spec["data"]}


def group_of(g, eid):
    return next(name for name, (_, ids) in g.items() if name != "선택 대상지" and eid in ids)


g = marker_groups(at)
pre = group_of(g, EID)
assert pre.startswith("2단계 실행") and g[pre][0] in ("#D9A21B", "#7FB069"), (pre, g[pre][0])
print(f"사전: 지도 마커 '{pre}' ({g[pre][0]}) OK")

click_nav(at, "nav_S-06")
assert not at.exception, at.exception
md = lambda: " ".join(m.value for m in at.markdown)
assert "미입력" in md() and "총 0건 기록됨" in md()
assert any("읽기 전용 모드" in w.value for w in at.warning)
assert at.date_input(key=f"{K}_insp").disabled
print("0) 미인증 잠금 + 빈 상태 OK")

login_expert(agency_type="연구기관", expert_code="NIFOS-2025-0109", email="jieun.lee@forest.go.kr",
             password="science2025!", state=at.session_state)
at.run()
assert at.text_input(key=f"{K}_inspector_NIFOS-2025-0109").value == "연구기관 이지은 연구관"


def fill(comp, insp, surv, note="맹아 발아 양호, 사방시설 균열 없음"):
    at.date_input(key=f"{K}_comp").set_value(comp)
    at.date_input(key=f"{K}_insp").set_value(insp)
    at.selectbox(key=f"{K}_veg").set_value("양호")
    at.number_input(key=f"{K}_surv").set_value(surv)
    at.selectbox(key=f"{K}_soil").set_value("안정")
    at.text_area(key=f"{K}_note").input(note)
    next(b for b in at.button if "사후 점검 기록 등록" in b.label).click().run()
    assert not at.exception, at.exception


# ① 점검일 < 완료일
fill(date(2025, 11, 30), date(2025, 11, 1), 87.4)
assert any("복원 완료일" in e.value and "빠릅니다" in e.value for e in at.error), [e.value for e in at.error]
assert get_monitorings(EID) == []
print("① 점검일 2025-11-01 < 완료일 2025-11-30 → 등록 차단 OK")

# 활착률 범위 초과
fill(date(2025, 11, 30), date(2025, 12, 1), 120.0)
assert any("0~100%" in e.value for e in at.error) and get_monitorings(EID) == []
print("   활착률 120% → 등록 차단 OK")

# ② 정상 등록 87.4%
fill(date(2025, 11, 30), date(2025, 12, 1), 87.4)
assert not at.error
logs = get_monitorings(EID)
assert len(logs) == 1 and logs[0]["survival_rate_pct"] == 87.4 and logs[0]["inspector_name"] == "연구기관 이지은 연구관"
assert any("등록되었습니다" in s.value for s in at.success)
print("② 활착률 87.4% 정상 등록 OK")

# ③ 상단 요약 카드 및 누적 로그
assert "2025-11-30" in md() and "87.4 %" in md() and "총 1건 기록됨" in md(), md()
assert len(at.dataframe) == 1 and len(at.dataframe[0].value) == 1
fill(date(2025, 11, 30), date(2026, 3, 15), 91.2, "해빙기 점검: 토사 유출 없음")
logs_df = at.dataframe[0].value
assert list(logs_df["점검일"]) == ["2026-03-15", "2025-12-01"], list(logs_df["점검일"])  # 최신순 상단
assert "91.2 %" in md() and "총 2건 기록됨" in md()
print("③ 요약 카드 갱신, 누적 로그 최신순(2026-03-15 상단) OK")

# ④ 지도 마커 초록 + S-01 사후 관리 지구
click_nav(at, "nav_S-01")
g = marker_groups(at)
assert group_of(g, EID) == "3단계 사후관리" and g["3단계 사후관리"][0] == "#2C694E", g.keys()
print("④ 지도 마커 → 3단계 사후관리 #2C694E 전환 OK")

at.session_state["home_tab"] = "📈 연도·지역별 산불 발생 통계"  # 사건 표는 통계 탭
at.run()
kpi =" ".join(m.value for m in at.markdown if "wf-kpi-value" in m.value)
assert "사후 관리 지구" in kpi and '<div class="wf-kpi-value">1 ' in kpi.split("사후 관리 지구")[1], kpi
tbl = at.dataframe[0].value
assert tbl[tbl["사건ID"] == EID].iloc[0]["현재 단계"] == "🟢 3단계: 사후 관리"
print("   S-01 사후 관리 지구 1개소, 표 단계 '🟢 3단계: 사후 관리' OK")
print("ALL T-10 CHECKS PASSED")
