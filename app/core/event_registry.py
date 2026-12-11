"""인증 전문가 전용 산불 발생 정보 등록 서비스 (S-08 · FR-12).

화면 잠금과 별개로, 등록·수정·삭제 함수 자체가 세션 인증 여부를 다시 확인해
미인증 호출은 DB에 쓰지 않고 PermissionError를 낸다.
"""

from __future__ import annotations

from collections.abc import MutableMapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final

import pandas as pd

from app.core.auth import get_expert_signature, is_authenticated
from app.core.database import (
    add_public_corrections,
    delete_user_event,
    get_correction_history,
    get_exec_plan,
    get_executions,
    get_public_overrides,
    get_survey,
    get_user_event,
    insert_user_event,
    update_user_event,
)

WEEKDAYS: Final[tuple[str, ...]] = ("월", "화", "수", "목", "금", "토", "일")
REQUIRED_LABELS: Final[dict[str, str]] = {
    "occur_date": "발생 일자",
    "place_sido": "발생장소 시·도",
    "damage_area_ha": "피해면적",
}


@dataclass
class EventInput:
    """S-08 입력 폼 값. 날짜·시각은 date/str, 미입력은 None 또는 빈 문자열."""

    occur_date: date | None
    place_sido: str
    damage_area_ha: float | None
    occur_time: str = ""
    extinguish_date: date | None = None
    extinguish_time: str = ""
    place_office: str = ""
    place_sigungu: str = ""
    place_eupmyeon: str = ""
    place_dongri: str = ""
    cause_category: str = ""
    cause_detail: str = ""
    cause_etc: str = ""


def _parse_time(value: str) -> str | None:
    value = (value or "").strip()
    if not value:
        return ""
    try:
        return datetime.strptime(value, "%H:%M").strftime("%H:%M")
    except ValueError:
        return None


def validate_event(data: EventInput, today: date | None = None) -> list[str]:
    """필수값·날짜·시각 정합성을 검사해 오류 메시지 목록을 반환한다 (빈 목록이면 통과)."""
    today = today or date.today()
    errors: list[str] = []

    missing = [
        label
        for key, label in REQUIRED_LABELS.items()
        if getattr(data, key) in (None, "") or (isinstance(getattr(data, key), str) and not getattr(data, key).strip())
    ]
    if missing:
        errors.append(f"필수 항목이 비어 있습니다: {', '.join(missing)}")
    if data.damage_area_ha is not None and float(data.damage_area_ha) <= 0:
        errors.append("피해면적은 0 ha보다 커야 합니다.")

    occur_time = _parse_time(data.occur_time)
    ext_time = _parse_time(data.extinguish_time)
    if occur_time is None:
        errors.append("발생 시각은 HH:MM 형식(예: 14:30)으로 입력해 주세요.")
    if ext_time is None:
        errors.append("진화 종료 시각은 HH:MM 형식(예: 18:05)으로 입력해 주세요.")

    if data.occur_date is not None and data.occur_date > today:
        errors.append(f"발생 일자({data.occur_date:%Y-%m-%d})가 오늘({today:%Y-%m-%d}) 이후입니다.")
    if data.extinguish_date is not None and data.occur_date is not None:
        if data.extinguish_date > today:
            errors.append(f"진화 종료 일자({data.extinguish_date:%Y-%m-%d})가 오늘 이후입니다.")
        if occur_time is not None and ext_time is not None:
            occ = datetime.combine(data.occur_date, datetime.strptime(occur_time or "00:00", "%H:%M").time())
            ext = datetime.combine(data.extinguish_date, datetime.strptime(ext_time or "23:59", "%H:%M").time())
            if ext < occ:
                errors.append(
                    f"진화 종료 일시({ext:%Y-%m-%d %H:%M})가 발생 일시({occ:%Y-%m-%d %H:%M})보다 빠릅니다."
                )
    if data.extinguish_date is None and (data.extinguish_time or "").strip():
        errors.append("진화 종료 시각을 입력하려면 진화 종료 일자도 입력해 주세요.")
    return errors


def to_db_fields(data: EventInput) -> dict[str, Any]:
    """검증 통과한 입력값을 user_wildfire_events 컬럼 값으로 변환한다."""
    assert data.occur_date is not None and data.damage_area_ha is not None
    occ = data.occur_date
    ext = data.extinguish_date
    return {
        "occur_year": occ.year,
        "occur_month": occ.month,
        "occur_day": occ.day,
        "occur_time": _parse_time(data.occur_time) or "",
        "occur_weekday": WEEKDAYS[occ.weekday()],
        "extinguish_year": ext.year if ext else None,
        "extinguish_month": ext.month if ext else None,
        "extinguish_day": ext.day if ext else None,
        # 진화 종료 일자만 입력되면 시각은 23:59로 간주하지 않고 비워 둔다 → 소요시간 '미입력'
        "extinguish_time": (_parse_time(data.extinguish_time) or "") if ext else "",
        "place_office": data.place_office.strip(),
        "place_sido": data.place_sido.strip(),
        "place_sigungu": data.place_sigungu.strip(),
        "place_eupmyeon": data.place_eupmyeon.strip(),
        "place_dongri": data.place_dongri.strip(),
        "cause_category": data.cause_category.strip(),
        "cause_detail": data.cause_detail.strip(),
        "cause_etc": data.cause_etc.strip(),
        "damage_area_ha": round(float(data.damage_area_ha), 2),
    }


def find_duplicates(events_df: pd.DataFrame, data: EventInput, exclude_id: str = "") -> pd.DataFrame:
    """같은 발생 일자 + 시·도 + 시·군·구 사건(공공·등록 모두)을 찾는다."""
    if data.occur_date is None or not data.place_sido.strip() or events_df.empty:
        return events_df.iloc[0:0]
    d = data.occur_date
    mask = (
        (events_df["occur_year"] == d.year)
        & (events_df["occur_month"] == d.month)
        & (events_df["occur_day"] == d.day)
        & (events_df["place_sido"] == data.place_sido.strip())
        & (events_df["place_sigungu"] == data.place_sigungu.strip())
    )
    if exclude_id:
        mask &= events_df["event_id"] != exclude_id
    return events_df[mask]


def _require_auth(state: MutableMapping[str, Any] | None) -> str:
    if not is_authenticated(state):
        raise PermissionError("기관 인증이 필요합니다. 미인증 상태에서는 산불 발생 정보를 등록·수정·삭제할 수 없습니다.")
    return get_expert_signature(state)


def register_event(data: EventInput, state: MutableMapping[str, Any] | None = None) -> str:
    """인증 확인 → 검증 → 저장 후 새 사건 ID를 반환한다."""
    signature = _require_auth(state)
    errors = validate_event(data)
    if errors:
        raise ValueError("\n".join(errors))
    return insert_user_event(to_db_fields(data), created_by=signature)


FIELD_LABELS: Final[dict[str, str]] = {
    "occur_year": "발생 연도", "occur_month": "발생 월", "occur_day": "발생 일",
    "occur_time": "발생 시각", "occur_weekday": "발생 요일",
    "extinguish_year": "진화 종료 연도", "extinguish_month": "진화 종료 월", "extinguish_day": "진화 종료 일",
    "extinguish_time": "진화 종료 시각",
    "place_office": "관서", "place_sido": "시·도", "place_sigungu": "시·군·구",
    "place_eupmyeon": "읍·면", "place_dongri": "동·리",
    "cause_category": "발생원인 구분", "cause_detail": "세부원인", "cause_etc": "기타 원인",
    "damage_area_ha": "피해면적(ha)",
}


class NoChangeError(ValueError):
    """수정 폼에서 바뀐 항목이 없을 때."""


def input_from_event(ev: pd.Series | dict[str, Any]) -> EventInput:
    """현재 화면에 적용 중인(정정 반영) 사건 값을 수정 폼 기본값으로 변환한다.

    원본 진화 종료 일시가 오류(연도 이상·시각 역전)이거나 범위를 벗어나면 비워 두어,
    다른 항목 정정이 원본 오류 때문에 막히지 않게 한다.
    """
    get = ev.get
    flag = get("data_error_flag")
    ext = None
    ey = get("extinguish_year")
    has_flag = isinstance(flag, str) and bool(flag)
    if ey is not None and pd.notna(ey) and int(ey) > 0 and not has_flag:
        try:
            cand = date(int(ey), int(get("extinguish_month")), int(get("extinguish_day")))
            if date(2000, 1, 1) <= cand <= date(date.today().year + 1, 12, 31):
                ext = cand
        except (TypeError, ValueError):
            ext = None
    return EventInput(
        occur_date=date(int(get("occur_year")), int(get("occur_month")), int(get("occur_day"))),
        place_sido=str(get("place_sido") or ""),
        damage_area_ha=float(get("damage_area_ha")),
        occur_time=str(get("occur_time") or ""),
        extinguish_date=ext,
        extinguish_time=str(get("extinguish_time") or "") if ext else "",
        place_office=str(get("place_office") or ""),
        place_sigungu=str(get("place_sigungu") or ""),
        place_eupmyeon=str(get("place_eupmyeon") or ""),
        place_dongri=str(get("place_dongri") or ""),
        cause_category=str(get("cause_category") or ""),
        cause_detail=str(get("cause_detail") or ""),
        cause_etc=str(get("cause_etc") or ""),
    )


def current_fields(ev: pd.Series | dict[str, Any]) -> dict[str, Any]:
    """사건의 현재 원천 필드 값을 JSON 저장 가능한 기본 타입으로 반환한다 (이력의 '이전 값')."""
    out: dict[str, Any] = {}
    for k in FIELD_LABELS:
        v = ev.get(k)
        if v is None or (not isinstance(v, str) and pd.isna(v)):
            out[k] = None
        elif k == "damage_area_ha":
            out[k] = round(float(v), 2)
        elif isinstance(v, str):
            out[k] = v
        else:
            out[k] = int(v)
    return out


def diff_changes(
    defaults: EventInput, data: EventInput, current: dict[str, Any]
) -> dict[str, tuple[Any, Any]]:
    """수정 폼 기본값 대비 사용자가 실제로 바꾼 필드만 {field: (이전 값, 새 값)}으로 반환한다."""
    before = to_db_fields(defaults)
    after = to_db_fields(data)
    return {k: (current.get(k), after[k]) for k in FIELD_LABELS if before[k] != after[k]}


def check_area_against_records(event_id: str, new_area: float) -> list[str]:
    """정정 피해면적이 이미 입력된 1·2단계 복원 면적보다 작으면 오류를 반환한다."""
    errors: list[str] = []
    survey = get_survey(event_id) or {}
    em_perm = float(survey.get("emergency_area_ha") or 0) + float(survey.get("permanent_area_ha") or 0)
    if em_perm > new_area + 1e-9:
        errors.append(f"피해면적 {new_area:,.2f} ha가 1단계 응급+항구 복구 면적 {em_perm:,.2f} ha보다 작습니다.")
    plan = get_exec_plan(event_id) or {}
    target = float(plan.get("target_area_ha") or 0)
    allocated = sum(float(e.get("allocated_area_ha") or 0) for e in get_executions(event_id))
    biggest = max(target, allocated)
    if biggest > new_area + 1e-9:
        errors.append(f"피해면적 {new_area:,.2f} ha가 2단계 목표·배정 복원 면적 {biggest:,.2f} ha보다 작습니다.")
    return errors


def correct_event(
    event_id: str,
    data: EventInput,
    defaults: EventInput,
    current: dict[str, Any],
    evidence_source: str,
    evidence_note: str = "",
    state: MutableMapping[str, Any] | None = None,
) -> dict[str, tuple[Any, Any]]:
    """근거 기반 정정: 인증 → 근거 필수 → 검증 → 변경 감지 → 면적 정합성 → 저장. 변경 내역을 반환한다.

    - 전문가 등록 사건: user_wildfire_events 수정 + 이력
    - 공공데이터 사건: 정정 이력만 추가(화면에는 최신 정정값 적용, 원본 CSV 무변경)
    """
    signature = _require_auth(state)
    if not (evidence_source or "").strip():
        raise ValueError("수정 근거(확인한 자료·기관·문서명)를 입력해 주세요. 근거 없는 수정은 저장되지 않습니다.")
    errors = validate_event(data)
    if errors:
        raise ValueError("\n".join(errors))
    changes = diff_changes(defaults, data, current)
    if not changes:
        raise NoChangeError("새로 입력하거나 변경한 항목이 없습니다.")
    if "damage_area_ha" in changes:
        area_errors = check_area_against_records(event_id, float(changes["damage_area_ha"][1]))
        if area_errors:
            raise ValueError("\n".join(area_errors))

    if get_user_event(event_id) is not None:
        update_user_event(
            event_id, to_db_fields(data), updated_by=signature,
            changes=changes, evidence_source=evidence_source, evidence_note=evidence_note,
        )
    else:
        add_public_corrections(event_id, changes, evidence_source, evidence_note, corrected_by=signature)
    return changes


def revert_public_event(
    event_id: str,
    current: dict[str, Any],
    evidence_source: str,
    evidence_note: str = "",
    state: MutableMapping[str, Any] | None = None,
) -> list[str]:
    """공공데이터 사건의 모든 정정값을 걷어내 원본 CSV 값으로 되돌린다 (이력은 남김)."""
    signature = _require_auth(state)
    if not (evidence_source or "").strip():
        raise ValueError("되돌리는 근거(사유)를 입력해 주세요.")
    fields = list(get_public_overrides().get(event_id, {}))
    if not fields:
        raise NoChangeError("되돌릴 정정 내역이 없습니다.")
    if "damage_area_ha" in fields:
        # 원본 면적 복귀 시에도 복원·복구 기록 면적 정합성 확인
        original = _original_value(event_id, "damage_area_ha")
        if original is not None:
            area_errors = check_area_against_records(event_id, float(original))
            if area_errors:
                raise ValueError("\n".join(area_errors))
    changes = {f: (current.get(f), _original_value(event_id, f)) for f in fields}
    add_public_corrections(event_id, changes, evidence_source, evidence_note, corrected_by=signature, is_revert=True)
    return fields


def _original_value(event_id: str, field: str) -> Any:
    """정정 이력에서 해당 필드의 최초 '이전 값'(= 원본 CSV 값)을 찾는다."""
    for row in reversed(get_correction_history(event_id)):  # 오래된 순
        if row["field"] == field:
            return row["old_value"]
    return None


def remove_event(event_id: str, state: MutableMapping[str, Any] | None = None) -> None:
    _require_auth(state)
    delete_user_event(event_id)

