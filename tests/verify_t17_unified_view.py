"""T-17 검증: 조회 화면 통합 (PRD 11장) — 메뉴 묶음, 「산불 발생 · 복원·복구 현황」 탭 3개, 공통 필터 연동,
복원 진행도 5단계 지도 색(AC-03), 구 화면 ID 연결, 화면 이동 후 필터·탭 유지.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t17.db")

from streamlit.testing.v1 import AppTest
from _nav import click_nav, open_app

from app.core.data_loader import load_wildfire_events
from app.core.database import add_monitoring, get_event_status_map, upsert_exec_plan, upsert_survey
from app.core.navigation import HOME_TABS, PAGE_META, navigate_to

MAP_TAB, STATS_TAB, RECORDS_TAB = HOME_TABS["map"], HOME_TABS["stats"], HOME_TABS["records"]


def md(at) -> str:
    return " ".join(m.value for m in at.markdown)


def kpi(at) -> str:
    return " ".join(m.value for m in at.markdown if "wf-kpi-value" in m.value)


def map_groups(at) -> dict[str, tuple[str, set[str]]]:
    spec = json.loads(at.get("plotly_chart")[0].proto.spec)
    return {t["name"]: (t["marker"]["color"], {c[0] for c in t["customdata"]}) for t in spec["data"]}


# 0) 화면 메타·구 화면 ID 연결 (순수 함수)
assert set(PAGE_META) == {"S-00", "S-01", "S-03", "S-04", "S-05", "S-06", "S-08"}, set(PAGE_META)  # S-00 홈: T-23
assert PAGE_META["S-01"]["nav_label"] == "📊 산불 발생 · 복원·복구 현황" and PAGE_META["S-01"]["title"] == "산불 발생 · 복원·복구 현황"
s: dict = {}
navigate_to("S-07", event_id="X", state=s)
assert s["current_page"] == "S-01" and s["_home_tab_pending"] == RECORDS_TAB and s["selected_event_id"] == "X"
navigate_to("S-02", state=s)
assert s["current_page"] == "S-01" and s["_home_tab_pending"] == MAP_TAB
print("0) 화면 6개, S-02→지도 탭 / S-07→기록 탭 연결 OK")

# 1) 메뉴 묶음 + 탭 3개
at = open_app(120)
assert not at.exception, at.exception
# T-25: 좌측 메뉴 대신 상단 메뉴바 — 현황 하위 메뉴 3개 = S-01 탭 3개, 정보 입력 하위 메뉴 4개 (PRD 15.1절)
assert not at.sidebar.button
nav = [(b.key, b.label) for b in at.button if (b.key or "").startswith("top_")]
assert nav == [
    ("top_logo", "홈으로 가기"),  # T-27: 로고 = 홈 링크
    ("top_home", "홈"),
    ("top_status_map", MAP_TAB),
    ("top_status_stats", STATS_TAB),
    ("top_status_records", RECORDS_TAB),
    ("top_S-08", "🔥 0. 산불 발생 등록"),
    ("top_S-04", "📋 1. 피해 조사·계획"),
    ("top_S-05", "🛠️ 2. 복원 실행"),
    ("top_S-06", "✅ 3. 사후 관리"),
    ("top_login", "👤 기관 인증"),
], nav
assert [t.label for t in at.tabs] == [MAP_TAB, STATS_TAB, RECORDS_TAB]
assert "산불 발생 · 복원·복구 현황" in md(at) and "조회 조건" in md(at)
print("1) 상단 메뉴(현황 하위 3개 = 탭 3개, 정보 입력 하위 등록·1·2·3단계), 탭 3개 이름 OK")

# 2) AC-02 공통 필터 → KPI + 통계 탭
assert "2,020" in kpi(at) and "134,928.49" in kpi(at)
at.session_state["home_tab"] = STATS_TAB
at.run()
assert len(at.get("plotly_chart")) >= 1 and len(at.dataframe[0].value) == 2020
at.selectbox(key="dash_year").set_value(2025).run()
assert "397" in kpi(at) and "105,011.38" in kpi(at) and len(at.dataframe[0].value) == 397
at.selectbox(key="dash_year").set_value("전체")
at.selectbox(key="dash_sido").set_value("경북").run()
assert "274" in kpi(at) and "117,535.91" in kpi(at) and len(at.dataframe[0].value) == 274
at.selectbox(key="dash_sido").set_value("전체").run()
print("2) AC-02 전체 2,020건 / 2025년 397건·105,011.38 ha / 경북 274건·117,535.91 ha (KPI·표) OK")

# 3) 지도 필터도 KPI·통계 탭에 적용 (공통 필터)
at.selectbox(key="map_area_band").set_value("ge10000").run()
assert "3" in kpi(at) and "115,584.48" in kpi(at), kpi(at)
assert len(at.dataframe[0].value) == 3
print("3) 피해 면적 10,000 ha 이상 → KPI 3건·115,584.48 ha, 통계 표 3건 OK")

# 4) 화면 이동 후 필터·탭 유지
click_nav(at, "nav_S-04")
click_nav(at, "nav_S-01")
assert not at.exception, at.exception
assert at.session_state["map_area_band"] == "ge10000" and at.session_state["home_tab"] == STATS_TAB
assert len(at.dataframe[0].value) == 3
at.selectbox(key="map_area_band").set_value("전체").run()
print("4) 1단계 화면 다녀온 뒤 공통 필터(10,000 ha 이상)·통계 탭 유지 OK")

# 5) AC-03 진행도 5단계 색
ev = load_wildfire_events().sort_values("damage_area_ha", ascending=False)
E3S, E2H, E2L, E1S, E0 = ev["event_id"].iloc[:5].tolist()  # 3단계 / 2단계 60% / 2단계 30% / 1단계 / 미착수
upsert_survey(event_id=E1S, severity_grade="중(Moderate)", updated_by="t17")
upsert_exec_plan(event_id=E2L, start_date="2026-03-02", progress_pct=30, updated_by="t17")
upsert_exec_plan(event_id=E2H, start_date="2026-03-02", progress_pct=60, updated_by="t17")
add_monitoring(event_id=E3S, inspection_date="2026-04-01", inspection_note="t17", inspector_name="t17")
sm = get_event_status_map()
assert (sm[E2L]["stage_num"], sm[E2L]["progress_pct"]) == (2, 30.0) and (sm[E2H]["stage_num"], sm[E2H]["progress_pct"]) == (2, 60.0), sm

at.session_state["home_tab"] = MAP_TAB
at.run()
assert not at.exception, at.exception
g = map_groups(at)
expected = {
    "미착수": ("#8A8F98", E0),
    "1단계 피해조사": ("#C85A17", E1S),
    "2단계 실행 50% 미만": ("#D9A21B", E2L),
    "2단계 실행 50% 이상": ("#7FB069", E2H),
    "3단계 사후관리": ("#2C694E", E3S),
}
for name, (color, eid) in expected.items():
    assert g[name][0] == color and eid in g[name][1], (name, g.get(name, ("-", set()))[0])
assert [n for n in g if n != "선택 대상지"] == list(expected), list(g)  # 진행 순서
legend = md(at)
assert "복원 진행 정도" in legend and all(n in legend for n in expected)
print("5) AC-03 진행도 5색: 미착수 #8A8F98 · 1단계 #C85A17 · 2단계<50% #D9A21B · 2단계≥50% #7FB069 · 3단계 #2C694E, 범례 순서 OK")

# 6) 기록 탭: 공통 필터 결과 중 기록 사건만
at.session_state["home_tab"] = RECORDS_TAB
at.run()
assert set(at.dataframe[0].value["사건ID"]) == {E3S, E2H, E2L, E1S}
at.selectbox(key="map_stage").set_value("2").run()
assert set(at.dataframe[0].value["사건ID"]) == {E2H, E2L}
at.selectbox(key="map_stage").set_value("전체").run()
print("6) 기록 탭 = 기록 사건 4건, 공통 단계 필터 2단계 → 2건 OK")

# 7) 산불 등록 버튼 → S-08
at.button(key="map_register").click().run()
assert at.session_state["current_page"] == "S-08"
print("7) 공통 필터 줄 '산불 등록' → S-08 OK")
print("ALL T-17 CHECKS PASSED")
