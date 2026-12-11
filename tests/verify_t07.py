"""T-07 검증: S-01 지도 탭(구 S-02) — 공통 필터 면적 구간, 목록 요약, 인스펙터, 단계 이동, 빈 상태, 진행도 5색 마커.

T-17(화면 통합) 이후 지도는 「산불 발생 · 복원·복구 현황」(S-01)의 기본 탭이며 필터는 탭 위 공통 필터를 쓴다.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest
from _nav import open_app, click_nav

from app.core.data_loader import load_wildfire_events
from app.core.database import enrich_events_with_status
from app.pages.s02_map_explorer import PROGRESS_LEVELS, build_map_figure, filter_map_events, progress_level, summarize

UISONG = "WF-2025-0322-0192"

# 0) 순수 함수
df = enrich_events_with_status(load_wildfire_events())
big = filter_map_events(df, area_band="ge10000")
assert summarize(big) == "3개소 · 총 115,584.48 ha", summarize(big)
assert (big["damage_area_ha"] >= 10000).all() and big.iloc[0]["event_id"] == UISONG
assert summarize(filter_map_events(df, area_band="1000to10000")) == "4개소 · 총 10,042.28 ha"
assert summarize(filter_map_events(df, area_band="lt1000")) == "2,013개소 · 총 9,301.73 ha"
assert summarize(filter_map_events(df)) == "2,020개소 · 총 134,928.49 ha"
assert summarize(filter_map_events(df, keyword="존재하지않는지역XYZ")) == "0개소 · 0.00 ha"
print("filter/summarize: OK")

# 진행도 판정 (PRD 11.3절)
assert [progress_level(s, p) for s, p in [(0, 0), (1, 0), (2, 0), (2, 49.9), (2, 50), (2, 100), (3, 0), (3, 80)]] == [
    0, 1, 2, 2, 3, 3, 4, 4,
]
assert [c for _, c in PROGRESS_LEVELS] == ["#8A8F98", "#C85A17", "#D9A21B", "#7FB069", "#2C694E"]

# 마커 색상·크기 (가상 단계 부여): 의성(52,707) 3단계 / 의성(46,575) 2단계 60% / 울진(16,301) 미착수
fake = big.copy()
fake["stage_num"] = [3, 2, 0]
fake["progress_pct"] = [0.0, 60.0, 0.0]
fig = build_map_figure(fake, UISONG)
colors = {t.name: t.marker.color for t in fig.data}
assert colors == {
    "3단계 사후관리": "#2C694E", "2단계 실행 50% 이상": "#7FB069", "미착수": "#8A8F98", "선택 대상지": "#022448",
}, colors
order = [t.name for t in fig.data if t.name != "선택 대상지"]
assert order == ["미착수", "2단계 실행 50% 이상", "3단계 사후관리"], order  # 진행 순서
sizes = {t.name: list(t.marker.size) for t in fig.data if t.name != "선택 대상지"}
assert sizes["3단계 사후관리"][0] > sizes["미착수"][0]  # 52,707 ha > 16,301 ha
print("marker colors/order/size:", colors)

# 1) 앱: S-01 기본 탭 = 지도 → 10,000 ha 이상
at = open_app(90)
assert not at.exception and at.session_state["current_page"] == "S-01"
assert at.tabs[0].label == "🗺️ 피해지 지도 · 복원 진행도"
md = lambda: " ".join(m.value for m in at.markdown)
assert "2,020개소 · 총 134,928.49 ha" in md()
assert "복원 진행 정도" in md() and all(label in md() for label, _ in PROGRESS_LEVELS)  # 5단계 범례
assert len(at.get("plotly_chart")) == 1

at.selectbox(key="map_area_band").set_value("ge10000").run()
assert not at.exception
assert "3개소 · 총 115,584.48 ha" in md()
assert len(at.dataframe[0].value) == 3
print("① 10,000 ha 이상: 3개소 · 총 115,584.48 ha OK")

# 2) 경북 의성 선택 → 인스펙터 동기화 (선택은 session_state로 주입: 표/지도 클릭은 AppTest 미지원)
at.session_state["selected_event_id"] = "WF-2025-0322-0208"
at.run()
assert "경북 의성 안평 괴산" in md() and "46,575.20 ha" in md()
at.session_state["selected_event_id"] = UISONG
at.run()
assert "📍 경북 의성 안계 용기" in md() and "52,707.30 ha" in md(), md()
print("② 인스펙터 동기화 (의성 52,707.30 ha) OK")

# 3) 단계 이동 (미착수 → 1단계) + 컨텍스트 유지
at.button(key="map_open_stage").click().run()
assert at.session_state["current_page"] == "S-04"
assert at.session_state["selected_event_id"] == UISONG
print("③ 단계 이동 S-04 + 사건 유지 OK")

# 4) 복귀 시 공통 필터 유지 → 무효 검색 → 빈 상태
click_nav(at, "nav_S-01")
assert at.session_state["map_area_band"] == "ge10000" and "3개소 · 총 115,584.48 ha" in md()
at.text_input(key="dash_keyword").input("존재하지않는지역XYZ").run()
assert not at.exception, at.exception
assert "0개소 · 0.00 ha" in md(), md()
assert len(at.get("plotly_chart")) == 0 and len(at.dataframe) == 0
assert any("0개소 · 0.00 ha" in i.value for i in at.info)
print("④ 필터 유지 + 무효 검색: 0개소 · 0.00 ha, 예외 없음 OK")
print("ALL T-07 CHECKS PASSED")
