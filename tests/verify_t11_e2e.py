"""T-11 통합 E2E: PRD AC-01 ~ AC-08 을 하나의 사용자 흐름으로 검증 (임시 DB)."""
import hashlib
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t11.db")

import pandas as pd
from streamlit.testing.v1 import AppTest
from _nav import UNAUTH_LABEL, auth_label, click_nav, open_app

from app.core.data_loader import DEFAULT_CSV_PATH, load_wildfire_events

CSV_SHA = "ae3e8426702168cb288761735dabe5b8a45f429ba7bc13e9f0318e838a92c153"
EID = "WF-2025-0322-0192"
results: list[tuple[str, str]] = []


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def md(at) -> str:
    return " ".join(m.value for m in at.markdown)


def kpi(at) -> str:
    return " ".join(m.value for m in at.markdown if "wf-kpi-value" in m.value)


def no_exc(at):
    assert not at.exception, at.exception


assert sha(DEFAULT_CSV_PATH) == CSV_SHA

# ---------------- AC-01 데이터 로드·정제 ----------------
df = load_wildfire_events()
chungnam = df[df["place_sido"] == "충남"]
err = df[df["data_error_flag"].notna()]
assert len(df) == 2020 and df["event_id"].is_unique
assert len(chungnam) == 224 and round(chungnam["damage_area_ha"].sum(), 2) == 2766.99
assert sorted(df["place_sido"].unique()) == sorted(s.strip() for s in df["place_sido"].unique())  # 공백 변형 없음
assert len(err) == 14 and err["suppression_minutes"].isna().all()
assert df["suppression_minutes"].isna().sum() == 14
text_cols = [c for c in df.columns if pd.api.types.is_string_dtype(df[c]) or df[c].dtype == object]
assert not any((df[c].astype(str) == "nan").any() for c in text_cols if c != "data_error_flag")
results.append(("AC-01", "2,020건 / 충남 224건·2,766.99 ha / 오류 14건 진화시간 NaN / 'nan' 문자열 없음"))

at = open_app(120)
no_exc(at)
STATS_TAB, MAP_TAB = "📈 연도·지역별 산불 발생 통계", "🗺️ 피해지 지도 · 복원 진행도"  # T-17 통합 화면 탭
at.session_state["home_tab"] = STATS_TAB
at.run()

# ---------------- AC-02 공통 필터 + 통계 탭 ----------------
def yearly_chart_totals(at):
    spec = json.loads(at.get("plotly_chart")[0].proto.spec)
    bar = next(t for t in spec["data"] if t["type"] == "bar")
    line = next(t for t in spec["data"] if t["type"] == "scatter")
    # plotly 7 은 수치를 typed array(bdata)로 직렬화할 수 있어 텍스트 라벨로 검증
    return bar["text"], line["text"]


assert "2,020" in kpi(at) and "134,928.49" in kpi(at) and len(at.dataframe[0].value) == 2020
at.selectbox(key="dash_year").set_value(2025).run(); no_exc(at)
assert "397" in kpi(at) and "105,011.38" in kpi(at) and len(at.dataframe[0].value) == 397
bar_txt, line_txt = yearly_chart_totals(at)
assert bar_txt == ["105,011.38"] and line_txt == ["397건"], (bar_txt, line_txt)
at.selectbox(key="dash_year").set_value("전체")
at.selectbox(key="dash_sido").set_value("경북").run(); no_exc(at)
t = at.dataframe[0].value
assert "274" in kpi(at) and "117,535.91" in kpi(at) and len(t) == 274
assert round(t["피해면적(ha)"].sum(), 2) == 117535.91
bar_txt, line_txt = yearly_chart_totals(at)
assert len(bar_txt) == 4
at.selectbox(key="dash_sido").set_value("전체").run()
results.append(("AC-02", "전체 2,020건·134,928.49 ha / 2025년 397건·105,011.38 ha(차트·표 동기화) / 경북 274건·117,535.91 ha"))

# ---------------- AC-03 지도 탭 10,000 ha 이상 ----------------
at.session_state["home_tab"] = MAP_TAB
at.run(); no_exc(at)
at.selectbox(key="map_area_band").set_value("ge10000").run(); no_exc(at)
lst = at.dataframe[0].value
assert "3개소 · 총 115,584.48 ha" in md(at) and len(lst) == 3 and (lst["피해면적(ha)"] >= 10000).all()
spec = json.loads(at.get("plotly_chart")[0].proto.spec)
marker_ids = {c[0] for tr in spec["data"] if tr["name"] != "선택 대상지" for c in tr["customdata"]}
assert marker_ids == set(lst["사건ID"])
places = list(lst["피해지"])
assert sum("의성" in p for p in places) == 2 and sum("울진" in p for p in places) == 1
at.session_state["selected_event_id"] = "WF-2022-0304-1776"; at.run()
assert "📍 경북 울진 북 두천" in md(at) and "16,301.98 ha" in md(at)
at.session_state["selected_event_id"] = EID; at.run()
assert "📍 경북 의성 안계 용기" in md(at) and "52,707.30 ha" in md(at)
results.append(("AC-03", "3개소·115,584.48 ha (의성 2·울진 1), 마커=목록, 인스펙터 52,707.30 ha 갱신"))

# ---------------- AC-04 미인증 차단 → 인증 → 1~3단계 저장 활성 ----------------
at.button(key="map_open_stage").click().run(); no_exc(at)
assert at.session_state["current_page"] == "S-04"
assert any("읽기 전용 모드" in w.value for w in at.warning)
assert at.button(key=f"s04_{EID}_save").disabled and auth_label(at) == UNAUTH_LABEL
at.button(key="s04_goto_auth").click().run()
assert at.session_state["current_page"] == "S-03"
at.selectbox(key="auth_agency").set_value("산림청")
at.text_input(key="auth_code").input("KFS-2025-0418")
at.text_input(key="auth_email").input("minsu.kim@forest.go.kr")
at.text_input(key="auth_password").input("wrong-pass")
next(b for b in at.button if "입력 권한 활성화" in b.label).click().run()
assert "expert_auth" not in at.session_state and at.error
at.text_input(key="auth_password").input("forest2025!")
next(b for b in at.button if "입력 권한 활성화" in b.label).click().run(); no_exc(at)
assert auth_label(at) == "✓ 산림청 · 김민수 사무관"  # T-28: 인증 상태는 상단 메뉴바 버튼
at.button(key="auth_go_S-04").click().run()
assert not at.button(key=f"s04_{EID}_save").disabled
at.button(key="stepper_s05").click().run()
assert not at.button(key=f"s05_{EID}_save").disabled
at.button(key="stepper_s06").click().run()
assert not next(b for b in at.button if "사후 점검 기록 등록" in b.label).disabled
at.button(key="stepper_s04").click().run()
results.append(("AC-04", "미인증 저장 비활성·인증 유도 / 오인증 거부 / 인증 후 헤더 전환, S-04·S-05·S-06 저장 버튼 활성"))

# ---------------- AC-05 1단계 ----------------
K4 = f"s04_{EID}"
at.number_input(key=f"{K4}_emg").set_value(30000.0)
at.number_input(key=f"{K4}_perm").set_value(30000.0)
at.checkbox(key=f"{K4}_burn_수관화").check()
at.selectbox(key=f"{K4}_forest").set_value("침활 혼효림 (자연·인공 병행 권고)")
at.selectbox(key=f"{K4}_sev").set_value("심(Severe) — 수목 고사율 70% 이상")
at.selectbox(key=f"{K4}_risk").set_value("1등급 (즉시 응급 사방 필요)").run()
at.button(key=f"{K4}_save").click().run()
assert any("저장할 수 없습니다" in e.value for e in at.error)
at.number_input(key=f"{K4}_emg").set_value(14250.0)
at.number_input(key=f"{K4}_perm").set_value(38457.3).run()
at.button(key=f"{K4}_save").click().run(); no_exc(at)
assert not at.error and any("인공·자연 혼합 복원 (사방 병행)" in s.value for s in at.success)
fresh = open_app(120)
fresh.session_state["selected_event_id"] = EID
click_nav(fresh, "nav_S-04")
assert fresh.number_input(key=f"{K4}_emg").value == 14250.0 and fresh.number_input(key=f"{K4}_perm").value == 38457.3
results.append(("AC-05", "응급+항구 60,000 > 52,707.30 거부 / 정상 저장·권장 전략 표시 / 새 세션 값 유지"))

# ---------------- AC-06 2단계 ----------------
at.button(key=f"{K4}_next").click().run(); no_exc(at)
K5 = f"s05_{EID}"
assert at.number_input(key=f"{K5}_target").value == 52707.3  # 1단계 응급+항구 기본값
at.date_input(key=f"{K5}_start").set_value(date(2025, 5, 10))
at.number_input(key=f"{K5}_target").set_value(50000.0).run()
at.slider(key=f"{K5}_pct").set_value(50.0).run()
at.checkbox(key=f"{K5}_nat0_on").check().run()
at.number_input(key=f"{K5}_nat0_area").set_value(20000.0)
at.checkbox(key=f"{K5}_art0_on").check().run()
at.number_input(key=f"{K5}_art0_area").set_value(30000.0).run()
at.button(key=f"{K5}_save").click().run(); no_exc(at)
assert not at.error
tbl = at.dataframe[0].value
assert list(tbl["완료 면적 (ha)"]) == [10000.0, 15000.0]
click_nav(at, "nav_S-01"); no_exc(at)
assert "50.0%" in kpi(at) and "자연 40.0% · 인공 60.0%" in kpi(at)
results.append(("AC-06", "자연 20,000 + 인공 30,000, 50% → 완료 10,000/15,000 / S-01 실행률 50.0%, 자연 40.0%·인공 60.0%"))

# ---------------- AC-07 3단계 ----------------
click_nav(at, "nav_S-06"); no_exc(at)  # T-21: S-01에는 Stepper가 없어 좌측 메뉴로 이동
K6 = f"s06_{EID}"


def submit_monitoring(insp):
    at.date_input(key=f"{K6}_comp").set_value(date(2025, 11, 30))
    at.date_input(key=f"{K6}_insp").set_value(insp)
    at.selectbox(key=f"{K6}_veg").set_value("양호")
    at.number_input(key=f"{K6}_surv").set_value(87.4)
    at.selectbox(key=f"{K6}_soil").set_value("안정")
    at.text_area(key=f"{K6}_note").input("맹아 발아 양호, 사방시설 이상 없음")
    next(b for b in at.button if "사후 점검 기록 등록" in b.label).click().run()
    no_exc(at)


submit_monitoring(date(2025, 11, 1))
assert any("빠릅니다" in e.value for e in at.error) and "총 0건 기록됨" in md(at)
submit_monitoring(date(2025, 12, 1))
assert not at.error and "총 1건 기록됨" in md(at) and "2025-11-30" in md(at) and "87.4 %" in md(at)
assert len(at.dataframe[0].value) == 1
click_nav(at, "nav_S-01")
assert at.session_state["home_tab"] == MAP_TAB  # 화면 이동 후에도 열린 탭 유지
spec = json.loads(at.get("plotly_chart")[0].proto.spec)
green = next(t for t in spec["data"] if t["name"] == "3단계 사후관리")
assert green["marker"]["color"] == "#2C694E" and EID in [c[0] for c in green["customdata"]]
results.append(("AC-07", "역전 일자 차단 / 87.4% 등록 → 로그 1건·요약 카드 반영 / 지도 마커 #2C694E"))

# ---------------- AC-08 빈 검색 (공통 검색어 → 지도 탭·통계 탭) ----------------
at.text_input(key="dash_keyword").input("존재하지않는지역XYZ").run(); no_exc(at)
assert "0개소 · 0.00 ha" in md(at) and any("0개소 · 0.00 ha" in i.value for i in at.info)
at.session_state["home_tab"] = STATS_TAB
at.run(); no_exc(at)
assert "검색 결과 0건 · 0.00 ha" in md(at) and any("0건" in i.value for i in at.info)
results.append(("AC-08", "지도 탭 '0개소 · 0.00 ha' / 통계 탭 '검색 결과 0건 · 0.00 ha' 빈 상태, 예외 없음"))

# 진화시간 오류 행 S-04 안내 배지
err_id = err["event_id"].iloc[0]
at.session_state["selected_event_id"] = err_id
click_nav(at, "nav_S-04"); no_exc(at)
assert "산정 불가(원본 시각 오류)" in md(at) and "데이터 오류" in md(at)
results.append(("예외", f"진화시간 오류 행 {err_id} → S-04 '산정 불가(원본 시각 오류)' 배지"))

assert sha(DEFAULT_CSV_PATH) == CSV_SHA
results.append(("원본", "data/ CSV SHA256 무변경"))
for k, v in results:
    print(f"PASS {k}: {v}")
print("ALL T-11 E2E CHECKS PASSED")
