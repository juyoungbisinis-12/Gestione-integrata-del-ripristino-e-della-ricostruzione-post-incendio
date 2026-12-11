"""T-31 검증: 입력 화면 산불 검색창 (PRD 18장, AC-16 ①~⑤, PC·모바일)."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["WF_RESTORATION_DB"] = str(Path(tempfile.mkdtemp()) / "t31.db")

import pandas as pd  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from _nav import MAIN  # noqa: E402
from app.core.auth import login_expert  # noqa: E402
from app.core.data_loader import load_wildfire_events  # noqa: E402
from app.core.navigation import EVENT_SEARCH_KEY, EVENT_SEARCH_LABEL, build_event_search_labels  # noqa: E402

START = "WF-2025-0322-0192"  # 경북 의성 안계 용기
INPUT_PAGES = ["S-08", "S-04", "S-05", "S-06"]

# 순수 함수: 목록 순서·항목 글자 -------------------------------------------------
events = load_wildfire_events()
labels = build_event_search_labels(events)
assert len(labels) == len(events) == 2020
dates = events.set_index("event_id").loc[list(labels), "occur_datetime"]
assert dates.dropna().is_monotonic_decreasing, "발생일 최근 순"
assert labels[START] == f"경북 의성 안계 용기 · 2025.03.22 · 52,707.30 ha · {START}", labels[START]
uljin_2022 = events[(events["occur_year"] == 2022) & events["place_full"].str.contains("울진")]
UJ = str(uljin_2022.sort_values("damage_area_ha", ascending=False).iloc[0]["event_id"])
assert "울진" in labels[UJ] and "2022.03.04" in labels[UJ], labels[UJ]
typed = [eid for eid, text in labels.items() if "울진" in text]  # 입력 검색 = 항목 글자 포함 여부
assert UJ in typed and START not in typed
user_df = pd.DataFrame({"event_id": ["WF-2026-0315-U001"], "place_full": ["강원 삼척"], "source": ["전문가 등록"],
                        "occur_datetime": [pd.Timestamp("2026-03-15 14:30")], "damage_area_ha": [12.5]})
assert build_event_search_labels(user_df)["WF-2026-0315-U001"].startswith("🆕 강원 삼척 · 2026.03.15")
print(f"labels: 2,020 items, newest first, '울진' filter → {len(typed)} items incl. {UJ}: OK")


def open_at(page: str, mobile: bool = False) -> AppTest:
    at = AppTest.from_file(MAIN, default_timeout=120)
    if mobile:
        at.query_params["view"] = "mobile"
    at.session_state["current_page"] = page
    at.session_state["selected_event_id"] = START
    return at.run()


def search_box(at):
    found = [s for s in at.selectbox if s.key == EVENT_SEARCH_KEY]
    return found[0] if found else None


for mobile in (False, True):
    mode = "mobile" if mobile else "PC"
    # ① 입력 화면 4개: 검색칸 + 현재 선택 대상지
    for pid in INPUT_PAGES:
        at = open_at(pid, mobile)
        assert not at.exception, (mode, pid, at.exception)
        box = search_box(at)
        assert box is not None and box.label == EVENT_SEARCH_LABEL, (mode, pid)
        assert box.value == START, (mode, pid, box.value)
    # ② S-04에서 울진 선택 → 같은 화면, 대상지·발생 정보 카드 변경
    at = open_at("S-04", mobile)
    search_box(at).set_value(UJ).run()
    assert not at.exception, at.exception
    assert at.session_state["current_page"] == "S-04" and at.session_state["selected_event_id"] == UJ
    assert search_box(at).value == UJ
    place = [t for t in at.text_input if (t.key or "").startswith(f"s04_{UJ}_place")]
    assert place and "울진" in place[0].value, [t.key for t in at.text_input][:6]
    assert "울진" in "\n".join(m.value for m in at.markdown if "선택 대상지" in m.value)
    # ③ Stepper 02 → S-05도 울진
    at.button(key="stepper_s05").click().run()
    assert at.session_state["current_page"] == "S-05" and search_box(at).value == UJ
    # ④ S-08에서 START 선택 → 작업 선택이 그 산불 정정 모드, 폼에 값
    # S-08 등록 폼은 기관 인증 후에만 보이므로 인증한다 (기존 회귀와 같은 방식)
    login_expert(agency_type="지자체", expert_code="LGG-2025-0322", email="seoyeon.park@korea.kr",
                 password="korea2025!", state=at.session_state)
    at.button(key="stepper_s08").click().run()
    assert not at.exception and at.session_state["current_page"] == "S-08", at.exception
    assert at.selectbox(key="reg_mode").value == "__new__"   # 처음엔 새 산불 등록
    search_box(at).set_value(START).run()
    assert not at.exception, at.exception
    reg_mode = at.selectbox(key="reg_mode")
    assert reg_mode.value == START, (mode, reg_mode.value)
    assert "수정 (공공데이터 정정)" in [o for o in reg_mode.options if START in o][0], reg_mode.options[:3]
    assert search_box(at).value == START and at.session_state["selected_event_id"] == START
    area = [n for n in at.number_input if (n.key or "").startswith(f"reg_area_{START}")]
    assert area and abs(area[0].value - 52707.30) < 0.01, [n.key for n in at.number_input]
    # ⑤ S-01·S-03·홈: 검색칸 없음
    for pid in ("S-01", "S-03", "S-00"):
        at2 = open_at(pid, mobile)
        assert not at2.exception and search_box(at2) is None, (mode, pid)
    print(f"{mode}: ① box on 4 input pages ② S-04 pick 울진 stays on page ③ S-05 keeps it "
          f"④ S-08 pick → correction mode (52,707.30 ha) ⑤ no box on S-01/S-03/home: OK")

print("ALL T-31 CHECKS PASSED")
