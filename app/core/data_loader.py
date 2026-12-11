"""산림청 산불발생통계 공공데이터(읽기 전용) 정제 로더 및 좌표 매핑 모듈."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
DEFAULT_CSV_PATH: Final[Path] = PROJECT_ROOT / "data" / "산불발생통계(20251110).csv"

# 17개 시·도 대표 중심 좌표 (위도, 경도)
SIDO_COORDS: Final[dict[str, tuple[float, float]]] = {
    "서울": (37.5665, 126.9780),
    "부산": (35.1796, 129.0756),
    "대구": (35.8714, 128.6014),
    "인천": (37.4563, 126.7052),
    "광주": (35.1595, 126.8526),
    "대전": (36.3504, 127.3845),
    "울산": (35.5384, 129.3114),
    "세종": (36.4800, 127.2890),
    "경기": (37.4138, 127.5183),
    "강원": (37.8228, 128.1555),
    "충북": (36.8000, 127.7000),
    "충남": (36.5184, 126.8000),
    "전북": (35.7175, 127.1530),
    "전남": (34.8679, 126.9910),
    "경북": (36.4919, 128.8889),
    "경남": (35.4606, 128.2132),
    "제주": (33.4996, 126.5312),
}

# 대형 산불 및 다발 발생 주요 시·군·구 대표 좌표 (위도, 경도)
SIGUNGU_COORDS: Final[dict[tuple[str, str], tuple[float, float]]] = {
    # 경북 (대형산불 및 주요 발생지)
    ("경북", "의성"): (36.3527, 128.6970),
    ("경북", "울진"): (36.9930, 129.4004),
    ("경북", "영덕"): (36.4151, 129.3652),
    ("경북", "영주"): (36.8057, 128.6240),
    ("경북", "군위"): (36.2428, 128.5727),
    ("경북", "봉화"): (36.8931, 128.7324),
    ("경북", "안동"): (36.5684, 128.7294),
    ("경북", "상주"): (36.4109, 128.1591),
    ("경북", "성주"): (35.9191, 128.2829),
    ("경북", "영천"): (35.9733, 128.9386),
    ("경북", "청도"): (35.6473, 128.7338),
    ("경북", "포항"): (36.0190, 129.3435),
    ("경북", "경주"): (35.8562, 129.2247),
    ("경북", "예천"): (36.6577, 128.4528),
    ("경북", "영양"): (36.6667, 129.1124),
    ("경북", "청송"): (36.4363, 129.0570),
    # 강원
    ("강원", "강릉"): (37.7519, 128.8761),
    ("강원", "양구"): (38.1099, 127.9899),
    ("강원", "영월"): (37.1836, 128.4617),
    ("강원", "삼척"): (37.4499, 129.1653),
    ("강원", "인제"): (38.0697, 128.1704),
    ("강원", "화천"): (38.1062, 127.7082),
    ("강원", "양양"): (38.0754, 128.6189),
    ("강원", "고성"): (38.3806, 128.4678),
    ("강원", "동해"): (37.5247, 129.1143),
    ("강원", "춘천"): (37.8813, 127.7298),
    ("강원", "원주"): (37.3422, 127.9202),
    ("강원", "홍천"): (37.6970, 127.8887),
    ("강원", "평창"): (37.3705, 128.3900),
    ("강원", "횡성"): (37.4917, 127.9849),
    # 경남 · 울산 · 대구 · 부산
    ("경남", "산청"): (35.4156, 127.8735),
    ("경남", "합천"): (35.5666, 128.1658),
    ("경남", "밀양"): (35.5038, 128.7465),
    ("경남", "하동"): (35.0673, 127.7513),
    ("경남", "김해"): (35.2285, 128.8894),
    ("경남", "진주"): (35.1800, 128.1076),
    ("경남", "거창"): (35.6867, 127.9095),
    ("경남", "거제"): (34.8806, 128.6211),
    ("울산", "울주"): (35.5635, 129.1264),
    ("울산", "북"): (35.5825, 129.3611),
    ("대구", "북"): (35.8857, 128.5829),
    ("대구", "달성"): (35.7747, 128.4314),
    ("대구", "군위"): (36.2428, 128.5727),
    ("부산", "기장"): (35.2446, 129.2224),
    # 충청권
    ("충남", "홍성"): (36.6013, 126.6608),
    ("충남", "금산"): (36.1089, 127.4882),
    ("충남", "서산"): (36.7845, 126.4503),
    ("충남", "당진"): (36.8897, 126.6458),
    ("충남", "보령"): (36.3335, 126.6129),
    ("충남", "부여"): (36.2757, 126.9098),
    ("충남", "태안"): (36.7456, 126.2980),
    ("충남", "공주"): (36.4465, 127.1190),
    ("충남", "논산"): (36.1872, 127.0987),
    ("충남", "서천"): (36.0803, 126.6913),
    ("충남", "예산"): (36.6824, 126.8482),
    ("충북", "옥천"): (36.3063, 127.5714),
    ("충북", "제천"): (37.1326, 128.1910),
    ("충북", "영동"): (36.1750, 127.7834),
    ("충북", "음성"): (36.9403, 127.6905),
    ("충북", "청주"): (36.6424, 127.4890),
    # 전라권
    ("전남", "함평"): (35.0659, 126.5166),
    ("전남", "순천"): (34.9506, 127.4872),
    ("전남", "나주"): (35.0158, 126.7108),
    ("전남", "여수"): (34.7604, 127.6622),
    ("전남", "장흥"): (34.6817, 126.9070),
    ("전남", "보성"): (34.7714, 127.0800),
    ("전북", "장수"): (35.6473, 127.5215),
    ("전북", "무주"): (36.0068, 127.6608),
    ("전북", "고창"): (35.4358, 126.7020),
    ("전북", "진안"): (35.7917, 127.4248),
    # 수도권
    ("경기", "남양주"): (37.6360, 127.2165),
    ("경기", "포천"): (37.8949, 127.2003),
    ("경기", "양평"): (37.4912, 127.4875),
    ("경기", "안산"): (37.3219, 126.8309),
    ("경기", "고양"): (37.6584, 126.8320),
    ("경기", "화성"): (37.1995, 126.8313),
    ("경기", "파주"): (37.7599, 126.7802),
    ("경기", "가평"): (37.8315, 127.5096),
}

_RAW_STRING_COLS: Final[tuple[str, ...]] = (
    "발생일시_시간",
    "발생일시_요일",
    "진화종료시간_시간",
    "발생장소_관서",
    "발생장소_시도",
    "발생장소_시군구",
    "발생장소_읍면",
    "발생장소_동리",
    "발생원인_구분",
    "발생원인_세부원인",
    "발생원인_기타",
)


def _read_raw_csv(csv_path: Path) -> pd.DataFrame:
    """CP949/UTF-8-SIG 인코딩으로 산불통계 원본 CSV를 읽기 전용으로 로드한다."""
    for encoding in ("cp949", "utf-8-sig", "utf-8"):
        try:
            return pd.read_csv(csv_path, encoding=encoding, dtype=str, keep_default_na=True)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"지원하지 않는 CSV 인코딩입니다: {csv_path}")


def _clean_text(series: pd.Series) -> pd.Series:
    """결측값을 빈 문자열로 치환하고 앞뒤 공백을 제거한다."""
    return series.fillna("").astype(str).str.strip()


def _resolve_coords(sido: str, sigungu: str, event_id: str) -> tuple[float, float]:
    """시·군·구 중심 좌표(미등록 시 시·도 폴백)에 소량 결정적 오프셋을 더해 반환한다."""
    base_lat, base_lon = SIGUNGU_COORDS.get(
        (sido, sigungu),
        SIDO_COORDS.get(sido, (36.5, 127.8)),
    )
    digest = hashlib.md5(event_id.encode("utf-8")).digest()
    lat_offset = ((digest[0] / 255.0) - 0.5) * 0.024
    lon_offset = ((digest[1] / 255.0) - 0.5) * 0.024
    return round(base_lat + lat_offset, 5), round(base_lon + lon_offset, 5)


def _build_place_full(row: pd.Series) -> str:
    parts = [
        row["place_sido"],
        row["place_sigungu"],
        row["place_eupmyeon"],
        row["place_dongri"],
    ]
    return " ".join(part for part in parts if part)


def _build_cause_display(row: pd.Series) -> str:
    detail = row["cause_detail"]
    etc = row["cause_etc"]
    if detail == "기타(직접입력)" and etc:
        return etc
    if etc and etc != detail:
        return f"{detail} ({etc})"
    return detail or "원인미상"


def format_duration(minutes: float | int | None, missing_text: str = "산정 불가(원본 시각 오류)") -> str:
    """진화 소요 시간(분)을 사람이 읽기 쉬운 문자열로 변환한다."""
    if minutes is None or pd.isna(minutes):
        return missing_text
    total_min = int(round(float(minutes)))
    hours, mins = divmod(total_min, 60)
    if hours > 0:
        return f"{hours}시간 {mins}분"
    return f"{mins}분"


def load_wildfire_events(csv_path: str | Path | None = None) -> pd.DataFrame:
    """산불발생통계 CSV를 정제·파생 처리하여 표준 DataFrame으로 반환한다."""
    path = Path(csv_path) if csv_path is not None else DEFAULT_CSV_PATH
    raw = _read_raw_csv(path)

    for col in _RAW_STRING_COLS:
        if col in raw.columns:
            raw[col] = _clean_text(raw[col])

    df = pd.DataFrame()
    df["raw_index"] = raw.index.astype(int)
    df["occur_year"] = raw["발생일시_년"].astype(int)
    df["occur_month"] = raw["발생일시_월"].astype(int)
    df["occur_day"] = raw["발생일시_일"].astype(int)
    df["occur_time"] = raw["발생일시_시간"]
    df["occur_weekday"] = raw["발생일시_요일"]

    df["extinguish_year"] = raw["진화종료시간_년"].astype(int)
    df["extinguish_month"] = raw["진화종료시간_월"].astype(int)
    df["extinguish_day"] = raw["진화종료시간_일"].astype(int)
    df["extinguish_time"] = raw["진화종료시간_시간"]

    df["place_office"] = raw["발생장소_관서"]
    df["place_sido"] = raw["발생장소_시도"]
    df["place_sigungu"] = raw["발생장소_시군구"]
    df["place_eupmyeon"] = raw["발생장소_읍면"]
    df["place_dongri"] = raw["발생장소_동리"]

    df["cause_category"] = raw["발생원인_구분"]
    df["cause_detail"] = raw["발생원인_세부원인"]
    df["cause_etc"] = raw["발생원인_기타"]
    df["damage_area_ha"] = pd.to_numeric(raw["피해면적_합계"], errors="coerce").fillna(0.0)

    # 원본 행 인덱스 기반 결정적 고유 사건 ID 생성
    df["event_id"] = [
        f"WF-{y:04d}-{m:02d}{d:02d}-{idx:04d}"
        for idx, y, m, d in zip(
            df["raw_index"], df["occur_year"], df["occur_month"], df["occur_day"]
        )
    ]
    df["source"] = SOURCE_PUBLIC
    df["registered_by"] = ""
    return _derive_columns(df, ext_missing=pd.Series(False, index=df.index))


SOURCE_PUBLIC: Final[str] = "공공데이터"
SOURCE_USER: Final[str] = "전문가 등록"


def build_user_events_frame(rows: list[dict]) -> pd.DataFrame:
    """SQLite `user_wildfire_events` 행을 공공 CSV 사건과 같은 컬럼 형식으로 변환한다 (PRD 4.4절)."""
    if not rows:
        return pd.DataFrame()
    src = pd.DataFrame(rows)
    text = lambda col: src[col].fillna("").astype(str).str.strip()  # noqa: E731

    df = pd.DataFrame(index=src.index)
    df["raw_index"] = -1
    df["occur_year"] = src["occur_year"].astype(int)
    df["occur_month"] = src["occur_month"].astype(int)
    df["occur_day"] = src["occur_day"].astype(int)
    df["occur_time"] = text("occur_time").replace("", "00:00")
    df["occur_weekday"] = text("occur_weekday")

    ext_missing = src["extinguish_year"].isna() | (text("extinguish_time") == "")
    df["extinguish_year"] = src["extinguish_year"].fillna(0).astype(int)
    df["extinguish_month"] = src["extinguish_month"].fillna(0).astype(int)
    df["extinguish_day"] = src["extinguish_day"].fillna(0).astype(int)
    df["extinguish_time"] = text("extinguish_time")

    for col in ("place_office", "place_sido", "place_sigungu", "place_eupmyeon", "place_dongri",
                "cause_category", "cause_detail", "cause_etc"):
        df[col] = text(col)
    df["damage_area_ha"] = pd.to_numeric(src["damage_area_ha"], errors="coerce").fillna(0.0)
    df["event_id"] = text("event_id")
    df["source"] = SOURCE_USER
    df["registered_by"] = text("created_by")
    return _derive_columns(df, ext_missing=ext_missing)


def combine_events(public_df: pd.DataFrame, user_df: pd.DataFrame) -> pd.DataFrame:
    """공공 CSV 사건과 전문가 등록 사건을 하나의 사건 DataFrame으로 합친다."""
    if user_df is None or user_df.empty:
        out = public_df
    else:
        out = pd.concat([public_df, user_df], ignore_index=True)
    if "corrected_fields" not in out:
        out = out.assign(corrected_fields="")
    else:
        out["corrected_fields"] = out["corrected_fields"].fillna("")
    return out


# 정정 가능한 원천 필드 (전문가 등록 컬럼과 동일)
CORRECTABLE_FIELDS: Final[tuple[str, ...]] = (
    "occur_year", "occur_month", "occur_day", "occur_time", "occur_weekday",
    "extinguish_year", "extinguish_month", "extinguish_day", "extinguish_time",
    "place_office", "place_sido", "place_sigungu", "place_eupmyeon", "place_dongri",
    "cause_category", "cause_detail", "cause_etc", "damage_area_ha",
)
_BASE_COLS: Final[tuple[str, ...]] = ("raw_index", *CORRECTABLE_FIELDS, "event_id", "source", "registered_by")
_EXT_INT_FIELDS: Final[frozenset[str]] = frozenset({"extinguish_year", "extinguish_month", "extinguish_day"})


def apply_corrections(public_df: pd.DataFrame, overrides: dict[str, dict]) -> pd.DataFrame:
    """공공데이터 사건에 근거 기반 정정값을 적용한 사본을 반환한다 (원본 CSV·캐시 DataFrame 무변경, FR-13).

    정정된 행만 원천 필드를 바꿔 파생 컬럼을 다시 계산하고, `corrected_fields`에 정정 필드명을 남긴다.
    """
    df = public_df.copy()
    df["corrected_fields"] = ""
    if not overrides:
        return df
    mask = df["event_id"].isin(overrides)
    if not mask.any():
        return df

    sub = df.loc[mask, list(_BASE_COLS)].copy()
    for idx, eid in zip(sub.index, sub["event_id"]):
        for field, value in overrides[eid].items():
            if field not in CORRECTABLE_FIELDS:
                continue
            if field in _EXT_INT_FIELDS:
                value = int(value) if value is not None else 0
            elif field == "damage_area_ha":
                value = float(value)
            elif field in ("occur_year", "occur_month", "occur_day"):
                value = int(value)
            else:
                value = "" if value is None else str(value)
            sub.at[idx, field] = value

    # 정정으로 진화 종료 일자를 비운 경우(0) → 오류가 아니라 '미입력'
    ext_missing = (sub["extinguish_year"].astype(int) == 0) | (sub["extinguish_time"] == "")
    derived = _derive_columns(sub, ext_missing=ext_missing)
    for col in derived.columns:
        if col in df.columns:
            df.loc[derived.index, col] = derived[col]
    df.loc[derived.index, "corrected_fields"] = [
        ",".join(f for f in overrides[eid] if f in CORRECTABLE_FIELDS) for eid in derived["event_id"]
    ]
    return df


def _derive_columns(df: pd.DataFrame, ext_missing: pd.Series) -> pd.DataFrame:
    """일시 결합·진화 소요시간·오류 플래그·대형산불·표시 문자열·좌표를 파생한다.

    ext_missing=True 행(전문가 등록 시 진화 종료 일시 미입력)은 오류가 아니라 '미입력'으로 보고
    플래그 없이 소요시간만 결측 처리한다.
    """
    ext_missing = ext_missing.astype(bool).to_numpy()

    # 일시 결합 및 업무규칙 오류 플래그 산출 (데이터사전 규칙 준수)
    occur_str = (
        df["occur_year"].astype(str).str.zfill(4)
        + "-"
        + df["occur_month"].astype(str).str.zfill(2)
        + "-"
        + df["occur_day"].astype(str).str.zfill(2)
        + " "
        + df["occur_time"]
    )
    ext_str = (
        df["extinguish_year"].astype(str).str.zfill(4)
        + "-"
        + df["extinguish_month"].astype(str).str.zfill(2)
        + "-"
        + df["extinguish_day"].astype(str).str.zfill(2)
        + " "
        + df["extinguish_time"]
    )

    df["occur_datetime"] = pd.to_datetime(occur_str, format="%Y-%m-%d %H:%M", errors="coerce")
    parsed_ext = pd.to_datetime(ext_str, format="%Y-%m-%d %H:%M", errors="coerce")

    bad_year_mask = (
        (df["extinguish_year"] < 2000)
        | (df["extinguish_year"] > 2030)
        | parsed_ext.isna()
    ) & ~ext_missing
    reversed_mask = (~bad_year_mask) & ~ext_missing & (parsed_ext < df["occur_datetime"])

    df["data_error_flag"] = pd.Series(pd.NA, index=df.index, dtype="object")
    df.loc[bad_year_mask, "data_error_flag"] = "진화종료연도_이상"
    df.loc[reversed_mask, "data_error_flag"] = "진화종료시각_역전"

    error_mask = bad_year_mask | reversed_mask | ext_missing
    df["extinguish_datetime"] = parsed_ext.where(~error_mask, pd.NaT)
    df["suppression_minutes"] = np.where(
        error_mask,
        np.nan,
        (parsed_ext - df["occur_datetime"]).dt.total_seconds() / 60.0,
    )

    df["is_large_fire"] = df["damage_area_ha"] >= 100.0
    df["place_full"] = df.apply(_build_place_full, axis=1)
    df["cause_display"] = df.apply(_build_cause_display, axis=1)

    coords = [
        _resolve_coords(sido, sigungu, eid)
        for sido, sigungu, eid in zip(df["place_sido"], df["place_sigungu"], df["event_id"])
    ]
    df["lat"] = [c[0] for c in coords]
    df["lon"] = [c[1] for c in coords]

    return df
