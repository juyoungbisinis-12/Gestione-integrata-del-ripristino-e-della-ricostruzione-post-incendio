"""T-06 검증: S-01 공통 필터·KPI·통계 탭(차트·사건 표)·빈 상태·바로가기 (T-17 통합 화면 기준)."""
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest
from _nav import open_app

from app.core.data_loader import load_wildfire_events
from app.core.database import enrich_events_with_status
from app.pages.s01_dashboard import filter_events


def kpi(at):
    return " ".join(m.value for m in at.markdown if "wf-kpi-value" in m.value)


def infos(at):
    return " ".join(i.value for i in at.info)


# 0) 순수 필터 함수 수치 검증
df = enrich_events_with_status(load_wildfire_events())
for args, cnt, area in [
    (("전체", "전체", ""), 2020, 134928.49),
    ((2025, "전체", ""), 397, 105011.38),
    (("전체", "경북", ""), 274, 117535.91),
    (("전체", "전체", "존재하지않는지역XYZ"), 0, 0.0),
]:
    f = filter_events(df, *args)
    assert (len(f), round(f["damage_area_ha"].sum(), 2)) == (cnt, area), (args, len(f), f["damage_area_ha"].sum())
print("filter_events numbers: OK")
assert len(filter_events(df, "전체", "전체", "의성")) > 0

from app.core.navigation import HOME_TABS  # noqa: E402

at = open_app(90)
assert not at.exception, at.exception
assert at.session_state["current_page"] == "S-01"
at.session_state["home_tab"] = HOME_TABS["stats"]  # 📈 연도·지역별 산불 발생 통계 탭
at.run()

# ① 전체
k = kpi(at)
assert "2,020" in k and "134,928.49" in k, k
assert len(at.get("plotly_chart")) >= 1
assert len(at.dataframe) == 1 and len(at.dataframe[0].value) == 2020
print("① 전체:", "2,020건 / 134,928.49 ha OK")

# ② 2025년
at.selectbox(key="dash_year").set_value(2025).run()
k = kpi(at)
assert not at.exception and "397" in k and "105,011.38" in k, k
assert len(at.dataframe[0].value) == 397
print("② 2025년: 397건 / 105,011.38 ha OK")

# ③ 경북 전체 연도
at.selectbox(key="dash_year").set_value("전체")
at.selectbox(key="dash_sido").set_value("경북").run()
k = kpi(at)
assert not at.exception and "274" in k and "117,535.91" in k, k
print("③ 경북: 274건 / 117,535.91 ha OK")

# ④ 무효 검색어 → 빈 상태
at.selectbox(key="dash_sido").set_value("전체")
at.text_input(key="dash_keyword").input("존재하지않는지역XYZ").run()
assert not at.exception, at.exception
k = kpi(at)
assert '<div class="wf-kpi-value">0 ' in k, k
assert "0건" in infos(at), infos(at)
assert len(at.dataframe) == 0
print("④ 무효 검색어: 0건 빈 상태 OK")

# ⑤ 바로가기 (기본 선택 사건 WF-2025-0322-0192 기준)
at.text_input(key="dash_keyword").input("").run()
sel = at.session_state["selected_event_id"]
at.button(key="dash_go_S-05").click().run()
assert at.session_state["current_page"] == "S-05" and at.session_state["selected_event_id"] == sel
print("⑤ 2단계 바로가기 + 컨텍스트 유지 OK")
print("ALL T-06 CHECKS PASSED")
