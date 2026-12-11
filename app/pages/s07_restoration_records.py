"""[S-01 기록 탭] 전문가 복원·복구 기록 (구 S-07, FR-11, 비인증 열람 가능 · 읽기 전용).

공통 필터(지역·단계·방식 등)는 S-01이 그리고, 이 탭은 필터를 통과한 사건 중 복원·복구 기록이 있는 사건을
기록 내용 검색창·목록·1·2·3단계 상세 패널로 보여준다. 기록 사건의 위치는 지도 탭에서 본다.
"""

from __future__ import annotations

import hashlib
from typing import Any, Final

import pandas as pd
import streamlit as st

from app.core.database import get_event_status_map, get_restoration_records
from app.core.device import columns as device_columns
from app.core.device import is_mobile
from app.core.navigation import apply_pick, get_selected_event_id, navigate_to
from app.core.theme import stage_badge_html

ALL: Final[str] = "전체"
STAGE_PAGE: Final[dict[int, str]] = {1: "S-04", 2: "S-05", 3: "S-06"}
MISSING: Final[str] = "미입력"


# ---------------------------------------------------------------------------
# 데이터 구성 (UI 독립 순수 함수)
# ---------------------------------------------------------------------------
def _authors(rec: dict[str, Any]) -> list[str]:
    names = [
        (rec["survey"] or {}).get("updated_by", ""),
        (rec["plan"] or {}).get("updated_by", ""),
        *[e["updated_by"] for e in rec["executions"]],
        *[m["inspector_name"] for m in rec["monitorings"]],
    ]
    seen: list[str] = []
    for n in names:
        if n and n not in seen:
            seen.append(n)
    return seen


def _search_text(ev: pd.Series, rec: dict[str, Any]) -> str:
    s = rec["survey"] or {}
    parts: list[str] = [
        ev["place_full"], ev["event_id"], ev["cause_display"],
        s.get("cause_supplement", ""), s.get("forest_type", ""), s.get("severity_grade", ""),
        s.get("landslide_risk", ""), s.get("recommended_strategy", ""), " ".join(s.get("burn_types", [])),
        *_authors(rec),
        *[f"{e['category']} {e['method_name']} {e['species_or_facility_memo']}" for e in rec["executions"]],
        *[f"{m['vegetation_grade']} {m['soil_erosion_status']} {m['inspection_note']}" for m in rec["monitorings"]],
    ]
    return " ".join(p for p in parts if p)


def build_record_frame(
    events_df: pd.DataFrame,
    records: dict[str, dict[str, Any]],
    status_map: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    """복원·복구 기록이 있는 사건만 공공데이터 정보와 결합한 표 (최신 수정순)."""
    cols = [
        "event_id", "place_full", "place_sido", "damage_area_ha", "lat", "lon", "stage_num", "stage_label",
        "method_summary", "has_natural", "has_artificial", "progress_pct", "authors", "last_updated", "search_text",
    ]
    base = events_df.set_index("event_id", drop=False)
    rows: list[dict[str, Any]] = []
    for eid, rec in records.items():
        if eid not in base.index:  # 원천 CSV에 없는 사건(테스트 잔여 등)은 제외
            continue
        ev = base.loc[eid]
        st_info = status_map.get(eid, {})
        rows.append(
            {
                "event_id": eid,
                "place_full": ev["place_full"],
                "place_sido": ev["place_sido"],
                "damage_area_ha": float(ev["damage_area_ha"]),
                "lat": float(ev["lat"]),
                "lon": float(ev["lon"]),
                "stage_num": int(st_info.get("stage_num", 0)),
                "stage_label": st_info.get("stage_label", ""),
                "method_summary": st_info.get("method_summary", "미정"),
                "has_natural": bool(st_info.get("has_natural", False)),
                "has_artificial": bool(st_info.get("has_artificial", False)),
                "progress_pct": float(st_info.get("progress_pct", 0.0)),
                "authors": ", ".join(_authors(rec)),
                "last_updated": rec["last_updated"],
                "search_text": _search_text(ev, rec),
            }
        )
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(rows, columns=cols).sort_values(["last_updated", "event_id"], ascending=[False, True])


def filter_records(df: pd.DataFrame, keyword: str = "") -> pd.DataFrame:
    """기록 내용 검색어(지역·사건ID·작성자/점검자·공법·메모·소견·임상·강도)로 기록 사건을 거른다."""
    kw = (keyword or "").strip()
    if not kw:
        return df
    return df[df["search_text"].str.contains(kw, case=False, regex=False)]


# ---------------------------------------------------------------------------
# 상세 패널
# ---------------------------------------------------------------------------
def _v(value: Any, unit: str = "") -> str:
    if value is None or value == "" or value == []:
        return MISSING
    if isinstance(value, float):
        return f"{value:,.2f}{unit}"
    if isinstance(value, list):
        return ", ".join(value)
    return f"{value}{unit}"


def _area(value: Any) -> str:
    return MISSING if not value else f"{float(value):,.2f} ha"


def _render_stage1(rec: dict[str, Any]) -> None:
    s = rec["survey"]
    if not s:
        st.caption("1단계 피해 조사 기록이 없습니다 (미입력).")
        return
    st.markdown(
        f"- 발생원인 보완: **{_v(s['cause_supplement'])}**\n"
        f"- 응급 복구 / 항구 복구: **{_area(s['emergency_area_ha'])}** / **{_area(s['permanent_area_ha'])}**\n"
        f"- 국유림 / 공유림 / 사유림: {_area(s['national_forest_ha'])} / {_area(s['public_forest_ha'])} / {_area(s['private_forest_ha'])}\n"
        f"- 연소 유형: {_v(s['burn_types'])}\n"
        f"- 피해 임상: {_v(s['forest_type'])}\n"
        f"- 피해 강도: {_v(s['severity_grade'])}\n"
        f"- 산사태 위험도: {_v(s['landslide_risk'])}"
    )
    if s["recommended_strategy"]:
        st.success(f"권장 복원·복구 전략: **{s['recommended_strategy']}**  \n{s['strategy_note']}")
    st.caption(f"작성: {_v(s['updated_by'])} · 최종 수정 {s['updated_at']}")


def _render_stage2(rec: dict[str, Any]) -> None:
    plan, execs = rec["plan"], rec["executions"]
    if not plan and not execs:
        st.caption("2단계 복원 실행 기록이 없습니다 (미입력).")
        return
    first = execs[0] if execs else {}
    start = (plan or {}).get("start_date") or first.get("start_date", "")
    target = (plan or {}).get("target_area_ha", first.get("event_target_area_ha", 0.0))
    pct = (plan or {}).get("progress_pct", first.get("progress_pct", 0.0))
    st.markdown(
        f"- 복원 시작일: **{_v(start)}**\n"
        f"- 목표 복원 면적: **{_area(target)}**\n"
        f"- 전체 진행률: **{float(pct or 0):.1f}%**"
    )
    if execs:
        st.dataframe(
            pd.DataFrame(
                {
                    "대분류": [e["category"] for e in execs],
                    "세부 공법": [e["method_name"] for e in execs],
                    "배정 면적(ha)": [float(e["allocated_area_ha"]) for e in execs],
                    "완료 면적(ha)": [float(e["completed_area_ha"]) for e in execs],
                    "메모": [e["species_or_facility_memo"] or "—" for e in execs],
                }
            ),
            hide_index=True, width="stretch",
            column_config={
                "배정 면적(ha)": st.column_config.NumberColumn(format="%.2f"),
                "완료 면적(ha)": st.column_config.NumberColumn(format="%.2f"),
            },
        )
    else:
        st.caption("세부 공법: 미입력")
    who = (plan or {}).get("updated_by") or first.get("updated_by", "")
    when = (plan or {}).get("updated_at") or first.get("updated_at", "")
    st.caption(f"작성: {_v(who)} · 최종 수정 {when or '-'}")


def _render_stage3(rec: dict[str, Any]) -> None:
    mons = rec["monitorings"]
    if not mons:
        st.caption("3단계 사후 점검 기록이 없습니다 (미입력).")
        return
    dash = lambda v: v if v else "—"  # noqa: E731
    st.caption(f"누적 점검 {len(mons)}건 (최신순)")
    st.dataframe(
        pd.DataFrame(
            {
                "점검일": [dash(m["inspection_date"]) for m in mons],
                "복원 완료일": [dash(m["completion_date"]) for m in mons],
                "식생 생육": [dash(m["vegetation_grade"]) for m in mons],
                "활착률(%)": [None if m["survival_rate_pct"] is None else float(m["survival_rate_pct"]) for m in mons],
                "토양 유실": [dash(m["soil_erosion_status"]) for m in mons],
                "점검자": [dash(m["inspector_name"]) for m in mons],
                "점검 소견": [dash(m["inspection_note"]) for m in mons],
            }
        ),
        hide_index=True, width="stretch",
        column_config={"활착률(%)": st.column_config.NumberColumn(format="%.1f")},
    )


def _render_detail(row: pd.Series | None, records: dict[str, dict[str, Any]]) -> None:
    with st.container(border=True):
        if row is None:
            st.markdown("**복원·복구 기록 상세**")
            where = "위" if is_mobile() else "왼쪽"
            st.caption(f"{where} 목록에서 사건을 선택하면 1·2·3단계 입력 내용이 표시됩니다.")
            return
        rec = records[row["event_id"]]
        stage_num = int(row["stage_num"])
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;align-items:center;">'
            f"<strong>📄 {row['place_full']}</strong>{stage_badge_html(stage_num, row['stage_label'])}</div>"
            f'<div class="wf-kpi-sub wf-mono">{row["event_id"]} · 피해 {float(row["damage_area_ha"]):,.2f} ha · '
            f"{row['method_summary']} · 진행률 {float(row['progress_pct']):.1f}%</div>"
            f'<div class="wf-kpi-sub">작성 전문가: {row["authors"] or "-"} · 최종 수정 {row["last_updated"]}</div>',
            unsafe_allow_html=True,
        )
        t1, t2, t3 = st.tabs(["📋 1단계 피해 조사", "🛠️ 2단계 복원 실행", "✅ 3단계 사후 관리"])
        with t1:
            _render_stage1(rec)
        with t2:
            _render_stage2(rec)
        with t3:
            _render_stage3(rec)
        if st.button("해당 단계 화면에서 보기 →", key="rec_open_stage", width="stretch"):
            navigate_to(STAGE_PAGE.get(stage_num, "S-04"), event_id=str(row["event_id"]))
            st.rerun()


# ---------------------------------------------------------------------------
# 진입점
# ---------------------------------------------------------------------------
def render_records_tab(filtered_events: pd.DataFrame, filter_sig: str) -> None:
    """`📄 전문가 복원·복구 기록` 탭: 공통 필터를 통과한 사건 중 복원·복구 기록이 있는 사건만 보여준다 (인증 불필요)."""
    records = get_restoration_records()
    frame = build_record_frame(filtered_events, records, get_event_status_map())

    st.caption("🔓 인증 없이 누구나 열람할 수 있는 읽기 전용 기록입니다. 입력·수정은 기관 인증 후 `📝 산불 및 복원·복구 정보 입력` 메뉴에서 합니다.")
    counts = frame["stage_num"].value_counts() if not frame.empty else pd.Series(dtype=int)
    k = device_columns(4, mobile=2)  # 모바일: 2×2 (PRD 17.4절)
    for col, (label, value) in zip(
        k,
        (
            ("복원·복구 기록이 있는 사건", f"{len(frame):,}개소"),
            ("1단계 피해조사", f"{int(counts.get(1, 0)):,}개소"),
            ("2단계 복원실행", f"{int(counts.get(2, 0)):,}개소"),
            ("3단계 사후관리", f"{int(counts.get(3, 0)):,}개소"),
        ),
    ):
        col.markdown(
            f'<div class="wf-card"><div class="wf-kpi-title">{label}</div>'
            f'<div class="wf-kpi-value" style="font-size:1.35rem;">{value}</div></div>',
            unsafe_allow_html=True,
        )

    keyword = st.text_input(
        "기록 내용 검색",
        placeholder="🔍 작성자·점검자·공법·메모·점검 소견·임상·피해 강도 검색 (예: 이지은, 사방댐, 맹아)",
        key="rec_keyword",
    )

    if not records:
        st.info("아직 등록된 복원·복구 기록이 없습니다 (0건). 전문가가 `📝 산불 및 복원·복구 정보 입력` 메뉴에서 기록을 입력하면 이곳에서 검색·조회할 수 있습니다.")
        return

    filtered = filter_records(frame, keyword)
    sig = hashlib.md5(f"{filter_sig}|{keyword.strip()}".encode("utf-8")).hexdigest()[:8]
    selected_id = get_selected_event_id()

    st.markdown(
        f'<span class="wf-badge wf-badge-neutral">검색 결과 {len(filtered):,}건 / 조회 조건 내 기록 {len(frame):,}건</span>',
        unsafe_allow_html=True,
    )
    if filtered.empty:
        st.info("🔍 조건에 맞는 복원·복구 기록이 없습니다 (0건). 위 조회 조건 또는 검색어를 변경해 주세요.")
        return

    mobile = is_mobile()
    left, right = device_columns([1.25, 1])  # 모바일: 목록 → 상세 세로
    with left:
        with st.container(border=True):
            st.markdown("**복원·복구 기록 목록** (최신 수정순)")
            table = pd.DataFrame(
                {
                    "사건ID": filtered["event_id"].to_numpy(),
                    "피해지": filtered["place_full"].to_numpy(),
                    "단계": filtered["stage_label"].to_numpy(),
                    "복원 방식": filtered["method_summary"].to_numpy(),
                    "작성 전문가": filtered["authors"].to_numpy(),
                    "최종 수정": filtered["last_updated"].to_numpy(),
                }
            )
            event = st.dataframe(
                table, hide_index=True, width="stretch", height=min(400, 40 + 35 * len(table)),
                on_select="rerun", selection_mode="single-row", key=f"rec_list_{sig}",
                # 모바일: 피해지·단계·최종 수정 (PRD 17.4절)
                column_config={"사건ID": None, "복원 방식": None, "작성 전문가": None} if mobile else None,
            )
            rows = event.selection.rows if event is not None else []
            picked = str(table.iloc[rows[0]]["사건ID"]) if rows and rows[0] < len(table) else None
            apply_pick(f"_rec_list_pick_{sig}", picked)

    with right:
        match = filtered[filtered["event_id"] == selected_id]
        _render_detail(match.iloc[0] if not match.empty else None, records)
