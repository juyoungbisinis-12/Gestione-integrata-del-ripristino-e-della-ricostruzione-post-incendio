"""T-13 검증 (AC-10): S-01 `📄 전문가 복원·복구 기록` 탭(구 S-07) — 미인증 열람, 기록 검색, 공통 단계 필터, 선택 상세, 빈 상태.

T-17(화면 통합) 이후 복원·복구 기록 조회는 「산불 발생 · 복원·복구 현황」(S-01)의 세 번째 탭이며,
단계·방식·시도 필터는 탭 위 공통 필터를, 기록 위치는 지도 탭을 쓴다.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t13.db")

from streamlit.testing.v1 import AppTest
from _nav import open_app, click_nav

from app.core.database import add_monitoring, replace_executions, upsert_exec_plan, upsert_survey

E1 = "WF-2025-0322-0192"  # 경북 의성 안계 용기 → 3단계
E2 = "WF-2025-0322-0208"  # 경북 의성 안평 괴산 → 2단계
E3 = "WF-2022-0304-1776"  # 경북 울진 북 두천 → 1단계
RECORDS_TAB = "📄 전문가 복원·복구 기록"
MAP_TAB = "🗺️ 피해지 지도 · 복원 진행도"


def md(at) -> str:
    return " ".join(m.value for m in at.markdown)


def record_ids(at) -> set[str]:
    return set(at.dataframe[0].value["사건ID"])


def open_records() -> AppTest:
    at = open_app(120)
    at.session_state["home_tab"] = RECORDS_TAB
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["current_page"] == "S-01"
    return at


# 0) 기록 없음 → 0건 안내
at = open_records()
assert any("아직 등록된 복원·복구 기록이 없습니다 (0건)" in i.value for i in at.info)
assert "expert_auth" not in at.session_state  # 미인증 열람
print("0) 기록 없음: 0건 안내, 미인증 열람 OK")

# 기록 등록 (서로 다른 전문가·단계)
upsert_survey(event_id=E1, severity_grade="심(Severe) — 수목 고사율 70% 이상", updated_by="산림청 · 김민수 사무관 (KFS-2025-0418)")
upsert_exec_plan(event_id=E1, start_date="2025-05-10", target_area_ha=50000, progress_pct=50, updated_by="산림청 · 김민수 사무관 (KFS-2025-0418)")
replace_executions(event_id=E1, rows=[{"category": "자연복원", "method_name": "맹아갱신 (Sprout)", "start_date": "2025-05-10",
                                      "event_target_area_ha": 50000, "allocated_area_ha": 20000, "progress_pct": 50,
                                      "species_or_facility_memo": "신갈나무 맹아"}],
                   updated_by="산림청 · 김민수 사무관 (KFS-2025-0418)")
add_monitoring(event_id=E1, completion_date="2025-11-30", inspection_date="2025-12-01", vegetation_grade="양호",
               survival_rate_pct=87.4, soil_erosion_status="안정", inspector_name="연구기관 이지은 연구관",
               inspection_note="맹아 발아 양호")
upsert_exec_plan(event_id=E2, start_date="2026-03-02", updated_by="수행기관 · 정우진 기술사 (FE-2025-0771)")
replace_executions(event_id=E2, rows=[{"category": "인공복원", "method_name": "사방 및 토양안정 공법", "start_date": "2026-03-02",
                                      "allocated_area_ha": 0, "progress_pct": 0, "species_or_facility_memo": "사방댐 2개소"}],
                   updated_by="수행기관 · 정우진 기술사 (FE-2025-0771)")
upsert_survey(event_id=E3, forest_type="소나무 단순림 (수관화 취약 · 인공조림 권고)", updated_by="지자체 · 박서연 주무관 (LGG-2025-0322)")

# ① 전체 조회
at = open_records()
assert "복원·복구 기록이 있는 사건" in md(at) and "3개소" in md(at)
assert record_ids(at) == {E1, E2, E3}, record_ids(at)
assert "검색 결과 3건 / 조회 조건 내 기록 3건" in md(at)
assert len(at.get("plotly_chart")) == 0  # 별도 기록 지도 없음 (지도 탭 사용)
print("① 전체: 기록 사건 3개소, 목록 3건, 단계별 개소 요약 OK")

# ② 작성자·소견·메모 검색
for kw, expected in (("이지은", {E1}), ("사방댐", {E2}), ("박서연", {E3}), ("맹아", {E1})):
    at.text_input(key="rec_keyword").input(kw).run()
    assert not at.exception, at.exception
    got = record_ids(at)
    assert got == expected, (kw, got)
print("② 검색: 이지은→E1, 사방댐→E2, 박서연→E3, 맹아→E1 OK")
at.text_input(key="rec_keyword").input("").run()

# ③ 공통 필터 복원 단계 3단계 → 기록 탭 E1만, 지도 탭에서도 E1이 #2C694E
at.selectbox(key="map_stage").set_value("3").run()
assert record_ids(at) == {E1}
at.selectbox(key="map_stage").set_value("2").run()
assert record_ids(at) == {E2}
at.selectbox(key="map_method").set_value("natural").run()  # E2는 인공복원 → 0건
assert len(at.dataframe) == 0 and any("0건" in i.value for i in at.info)
at.selectbox(key="map_method").set_value("전체")
at.selectbox(key="map_stage").set_value("3").run()
at.session_state["home_tab"] = MAP_TAB
at.run()
spec = json.loads(at.get("plotly_chart")[0].proto.spec)
groups = {t["name"]: (t["marker"]["color"], [c[0] for c in t["customdata"]]) for t in spec["data"]}
assert groups["3단계 사후관리"] == ("#2C694E", [E1]), groups
assert {n for n in groups if n != "선택 대상지"} == {"3단계 사후관리"}, groups.keys()
at.selectbox(key="map_stage").set_value("전체")
at.session_state["home_tab"] = RECORDS_TAB
at.run()
print("③ 공통 단계 필터: 3단계→E1, 2단계→E2, 조합 0건 안내, 지도 탭 E1 #2C694E OK")

# ④ 사건 선택 → 상세 패널·상단 선택 대상지 (행 클릭은 AppTest 미지원 → 선택 값 주입)
at.session_state["selected_event_id"] = E2
at.run()
assert "📄 경북 의성 안평 괴산" in md(at) and "수행기관 · 정우진 기술사" in md(at)
assert "선택 대상지" in md(at) and "WF-2025-0322-0208" in md(at)
assert "복원 시작일: **2026-03-02**" in md(at)
tables = [d.value for d in at.dataframe]
assert any("세부 공법" in t.columns and "사방 및 토양안정 공법" in list(t["세부 공법"]) for t in tables)
assert any("3단계 사후 점검 기록이 없습니다" in c.value for c in at.caption)
at.session_state["selected_event_id"] = E1
at.run()
assert "📄 경북 의성 안계 용기" in md(at)
assert any("점검자" in d.value.columns and "연구기관 이지은 연구관" in list(d.value["점검자"]) for d in at.dataframe)
at.button(key="rec_open_stage").click().run()
assert at.session_state["current_page"] == "S-06" and at.session_state["selected_event_id"] == E1
print("④ 선택 → 상세(1·2·3단계·작성자)·상단 대상지 갱신, '단계 화면에서 보기' → S-06 OK")

# ⑤ 무효 검색어 (화면 복귀 시 기록 탭 유지)
click_nav(at, "nav_S-01")
assert at.session_state["home_tab"] == RECORDS_TAB
at.text_input(key="rec_keyword").input("존재하지않는지역XYZ").run()
assert not at.exception and any("조건에 맞는 복원·복구 기록이 없습니다 (0건)" in i.value for i in at.info)
print("⑤ 무효 검색: 0건 안내, 예외 없음, 복귀 시 기록 탭 유지 OK")

# ⑥ 지도 탭 인스펙터 → 복원·복구 기록 보기 → 기록 탭 상세
at2 = open_app(120)
at2.session_state["selected_event_id"] = E3
at2.run()
assert at2.tabs[0].label == MAP_TAB and "📍 경북 울진 북 두천" in md(at2)  # 기본 탭 = 지도
at2.button(key="map_open_records").click().run()
assert not at2.exception, at2.exception
assert at2.session_state["current_page"] == "S-01" and at2.session_state["home_tab"] == RECORDS_TAB
assert "📄 경북 울진 북 두천" in md(at2)
print("⑥ 지도 탭 '복원·복구 기록 보기' → 기록 탭 상세(울진) OK")
print("ALL T-13 CHECKS PASSED")
