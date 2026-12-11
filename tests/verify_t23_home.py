"""T-23·T-26 검증 (AC-14): 홈 화면 S-00 — 첫 화면, 카드·버튼·줄·지도 이동, 현황 요약 데이터 (PRD 13·16장)."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t23.db")

import pandas as pd
from PIL import Image
from streamlit.testing.v1 import AppTest
from _nav import open_app, click_nav

from app.core.auth import login_expert
from app.core.data_loader import load_wildfire_events
from app.core.database import add_monitoring, upsert_exec_plan, upsert_survey
from app.core.navigation import HOME_TABS
from app.pages import s00_home

MAIN = str(ROOT / "app" / "main.py")


def fresh() -> AppTest:
    """세션 없이 처음 접속 (첫 화면 확인용)."""
    return AppTest.from_file(MAIN, default_timeout=120).run()


def md(at) -> str:
    return " ".join(m.value for m in at.markdown)


# 0) 순수 함수
T = pd.Timestamp
assert s00_home.format_period(T("2025-03-22 11:25"), T("2025-03-31 17:00")) == "2025.03.22 ~ 03.31"
assert s00_home.format_period(T("2024-12-31 20:00"), T("2025-01-02 09:00")) == "2024.12.31 ~ 2025.01.02"
assert s00_home.format_period(T("2025-03-22 11:25"), pd.NaT) == "2025.03.22"
ev = load_wildfire_events().sort_values("damage_area_ha", ascending=False)
top3_ids = ev["event_id"].iloc[:3].tolist()
print("0) 기간 표기(같은 해/다른 해/진화일 없음) OK")

# ① 첫 접속 = 홈, 사이드바·컨텍스트 바·Stepper 없음 (상단 메뉴바는 모든 화면 공통 — verify_t25)
at = fresh()
assert not at.exception, at.exception
assert at.session_state["current_page"] == "S-00"
assert len(at.sidebar.button) == 0 and len(at.sidebar.markdown) == 0
keys = [b.key for b in at.button]
assert not any(k.startswith(("stepper_", "ctx_", "nav_", "home_nav_")) for k in keys), keys
assert "home_login" not in keys and "top_home" in keys and "top_login" in keys  # T-25: 홈 전용 메뉴 → 공통 메뉴바
assert "선택 대상지" not in md(at)
text = md(at)
for s in ("산불 이후, 숲의 회복을 함께 관리하는", "산불 피해지 복원·복구 <span>관리 시스템</span>", "🌱 복원 진행 현황",
          "🔥 주요 산불 현황", "🗺️ 피해지역 지도"):
    assert s in text, s
# T-26: 카드 새 설명 + 이동 화면 표시 (PRD 16.1절, 미인증)
for desc, dest in (
    ("연도·지역별 발생 건수와 피해 면적 통계", "→ 산불 발생 통계"),
    ("피해지 지도에서 복원 단계·진행률 확인", "→ 피해지 지도 · 복원 진행도"),
    ("3단계 사후 관리: 식생 활착률·토양 유실 점검 기록", "→ 사후 관리 기록"),
    ("산불 발생 등록·1~3단계 복원·복구 정보 입력 (기관 인증)", "→ 기관 인증 후 입력"),
):
    assert desc in text and dest in text, (desc, dest)
assert '<span class="wf-home-card-lock">' in text
print("① 첫 접속 S-00, 사이드바·컨텍스트 바·Stepper 없음, 홈 전용 메뉴 없음·공통 메뉴바, 소개·카드(새 설명·이동 표시)·현황 패널 OK")

# ② 이동 대상 (PRD 13.4·16.2절, 기록 0건 상태)
EXPECT = {
    "home_go_info": ("S-01", HOME_TABS["stats"]), "home_more_fires": ("S-01", HOME_TABS["stats"]),
    "home_go_progress": ("S-01", HOME_TABS["map"]), "home_hero_map": ("S-01", HOME_TABS["map"]),
    "home_map_open": ("S-01", HOME_TABS["map"]), "home_go_map": ("S-01", HOME_TABS["map"]),
    "home_go_stage_0_empty": ("S-01", HOME_TABS["map"]),
    "home_go_fire_0": ("S-01", HOME_TABS["map"]),
    "home_hero_records": ("S-01", HOME_TABS["records"]),
    "home_go_monitoring": ("S-01", HOME_TABS["records"]),  # T-26 추가 요청: 입력 화면 대신 복원·복구 기록 탭
    "home_go_manage": ("S-03", None),
}
for key, (page, tab) in EXPECT.items():
    at = fresh()
    at.button(key=key).click().run()
    assert not at.exception, (key, at.exception)
    assert at.session_state["current_page"] == page, (key, at.session_state["current_page"])
    if tab:
        assert at.session_state["home_tab"] == tab, (key, at.session_state["home_tab"])
        assert [t.label for t in at.tabs][:3] == list(HOME_TABS.values())
    assert len(at.sidebar.button) == 0, key  # T-25: 어느 화면에도 사이드바 없음
print(f"② 홈 버튼·카드·줄·지도 {len(EXPECT)}개 → 통계/지도/기록 탭·S-03 이동 OK")

# ③ 기관 인증 상태: 자료 등록·관리 → S-08, 로그인 자리에 인증 표시, 카드 이동 표시·잠금 변경
at = AppTest.from_file(MAIN, default_timeout=120)
login_expert(agency_type="산림청", expert_code="KFS-2025-0418", email="minsu.kim@forest.go.kr",
             password="forest2025!", state=at.session_state)
at.run()
assert at.button(key="top_login").label == "✓ 산림청 · 김민수 사무관"
assert "→ 산불 발생 등록" in md(at) and '<span class="wf-home-card-lock">' not in md(at)
at.button(key="home_go_manage").click().run()
assert at.session_state["current_page"] == "S-08" and at.button(key="top_S-08").proto.type == "primary"
print("③ 인증 상태: 자료 등록·관리(→ 산불 발생 등록) → S-08(상단 하위 메뉴 강조), '✓ 산림청 · 김민수 사무관' OK")

# ④ 다른 화면에서 상단 메뉴바 홈 → S-00
at = open_app(120)
assert at.button(key="top_home").label == "홈"
click_nav(at, "nav_S-00")
assert at.session_state["current_page"] == "S-00" and len(at.sidebar.button) == 0
print("④ 상단 메뉴바 '홈' → S-00 OK")

# ⑤ 현황 요약 = 실제 데이터 (임시 DB에 1·2·3단계 기록)
at = fresh()
assert any("아직 복원·복구 기록이 없습니다" in i.value for i in at.info)  # 기록 0건 안내
assert at.button(key="home_go_stage_0_empty").label == "미착수 산불 2,020건 보기 ›"
E3, E2, E1 = ev["event_id"].iloc[3:6].tolist()
upsert_survey(event_id=E1, severity_grade="중(Moderate)", updated_by="t23")
upsert_exec_plan(event_id=E2, start_date="2026-03-02", progress_pct=40, updated_by="t23")
add_monitoring(event_id=E3, inspection_date="2026-04-01", inspection_note="t23", inspector_name="t23")
upsert_survey(event_id=top3_ids[0], severity_grade="심(Severe)", updated_by="t23")
at = fresh()
assert not at.exception, at.exception
charts = {c.proto.id: json.loads(c.proto.spec) for c in at.get("plotly_chart")}
donut = next(s for s in charts.values() if s["data"][0]["type"] == "pie")
assert donut["data"][0]["values"] == [1, 1, 2], donut["data"][0]["values"]  # 3단계 1 / 2단계 1 / 1단계 2
assert "전체<br><b>4개소</b>" in donut["layout"]["annotations"][0]["text"]
text = md(at)
assert "1개소 (25.0%)" in text and "2개소 (50.0%)" in text
assert "미착수 (복원·복구 기록 없음)" in text and "2,016건" in text  # T-26: 미착수 범례 줄
places = load_wildfire_events().set_index("event_id").loc[top3_ids, "place_full"].tolist()
for p in places:
    assert f"{p} 산불" in text, p
assert "1단계 피해조사" in text  # 상위 1위 사건에 1단계 기록
geo = next(s for s in charts.values() if s["data"][0]["type"] == "scattergeo")
assert sum(len(t["marker"]["size"]) for t in geo["data"]) == 10  # lat은 압축 배열로 직렬화되어 크기 목록으로 셈
print("⑤ 도넛 3·2·1단계 1/1/2개소·전체 4개소, 미착수 2,016건, 주요 산불 상위 3곳·단계 배지, 미니 지도 10곳 OK")

# ⑦ T-26: 홈의 누르는 요소 전부 연결 (PRD 16.3절)
keys = [b.key for b in at.button]
CLICKABLE = ["home_hero_map", "home_hero_records", "home_go_info", "home_go_progress", "home_go_monitoring",
             "home_go_manage", "home_go_stage_3", "home_go_stage_2", "home_go_stage_1", "home_go_stage_0",
             "home_more_fires", "home_go_fire_0", "home_go_fire_1", "home_go_fire_2", "home_map_open", "home_go_map"]
assert [k for k in keys if k.startswith("home_")] == CLICKABLE, keys
print(f"⑦-① 홈의 카드 4·범례 줄 4·산불 줄 3·미니 지도·버튼 4 = {len(CLICKABLE)}개 모두 누르는 버튼 OK")

for s in ("3", "2", "1", "0"):
    at = fresh()
    at.session_state["dash_sido"] = "강원특별자치도"  # 이전 조회 조건이 남아 있어도 초기화되는지
    at.session_state["dash_keyword"] = "없는검색어"
    at.run()
    at.button(key=f"home_go_stage_{s}").click().run()
    assert not at.exception, (s, at.exception)
    assert at.session_state["current_page"] == "S-01" and at.session_state["home_tab"] == HOME_TABS["map"]
    assert at.session_state["map_stage"] == s and at.selectbox(key="map_stage").value == s
    assert at.selectbox(key="dash_sido").value == "전체" and at.text_input(key="dash_keyword").value == ""
print("⑦-② 범례 줄 3·2·1단계·미착수 → 지도 탭 + 복원 단계 필터 지정, 다른 조회 조건 초기화 OK")

for i, eid in enumerate(top3_ids):
    at = fresh()
    at.button(key=f"home_go_fire_{i}").click().run()
    assert not at.exception, at.exception
    assert at.session_state["current_page"] == "S-01" and at.session_state["home_tab"] == HOME_TABS["map"]
    assert at.session_state["selected_event_id"] == eid, (i, at.session_state["selected_event_id"])
    assert eid in md(at), eid  # 컨텍스트 바·상세 현황에 그 산불
print("⑦-③ 주요 산불 줄 3개 → 그 산불을 선택 대상지로 지도 탭 OK")

# ⑦-⑤ 산림 회복 모니터링 카드 → 3단계 복원·복구 기록 모아보기 (입력 화면 S-06 아님)
at = fresh()
at.session_state["dash_year"] = 2024  # 이전 조회 조건이 남아 있어도 초기화
at.run()
at.button(key="home_go_monitoring").click().run()
assert not at.exception, at.exception
assert at.session_state["current_page"] == "S-01" and at.session_state["current_page"] != "S-06"
assert at.session_state["home_tab"] == HOME_TABS["records"]
assert at.selectbox(key="map_stage").value == "3" and at.selectbox(key="dash_year").value == "전체"
assert E3 in md(at) or any(E3 in str(d.value) for d in at.dataframe), "3단계 기록 사건이 기록 탭에 보여야 함"
print("⑦-⑤ 산림 회복 모니터링 카드 → 전문가 복원·복구 기록 탭(복원 단계 3단계), 입력 화면 아님 OK")

# ⑥ 배경: 사진 없으면 그라데이션, 사진 파일을 넣으면 사진 배경 (PRD 13.1절)
assert not any((s00_home.ASSETS_DIR / n).exists() for n in s00_home.HERO_CANDIDATES)
assert "linear-gradient(115deg" in s00_home._hero_background_css()
probe = s00_home.ASSETS_DIR / "home_hero.png"
Image.new("RGB", (4, 4), (40, 120, 60)).save(probe)
try:
    css = s00_home._hero_background_css()
    assert "data:image/png;base64," in css and "rgba(16,52,32,0.92)" in css
finally:
    probe.unlink()
assert not probe.exists()
print("⑥ 배경: 사진 없으면 그라데이션 / home_hero.png 넣으면 사진+그라데이션 (검증 후 삭제) OK")

print("ALL T-23 CHECKS PASSED")
