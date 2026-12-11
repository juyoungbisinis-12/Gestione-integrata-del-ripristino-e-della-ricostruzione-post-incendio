"""산불 복원 3단계(피해 조사·복원 실행·사후 관리) SQLite 영속 저장소 및 집계 모듈."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Final, Iterator

import pandas as pd

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH: Final[Path] = PROJECT_ROOT / "app" / "data" / "restoration.db"
DB_PATH_ENV: Final[str] = "WF_RESTORATION_DB"

NATURAL_METHODS: Final[tuple[str, ...]] = (
    "맹아갱신 (Sprout)",
    "천연하종갱신 (Seeding)",
    "자연천이 유도 (Succession)",
)
ARTIFICIAL_METHODS: Final[tuple[str, ...]] = (
    "인공 조림 (내화수종 식재)",
    "사방 및 토양안정 공법",
    "종자 파종 (항공·인력)",
)

STAGE_LABELS: Final[dict[int, str]] = {
    0: "미착수",
    1: "1단계: 피해 조사",
    2: "2단계: 복원 실행",
    3: "3단계: 사후 관리",
}


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _resolve_db_path(db_path: str | Path | None = None) -> Path:
    # 테스트·검증 시 운영 DB를 건드리지 않도록 환경변수(WF_RESTORATION_DB)로 경로 재지정 가능
    if db_path is not None:
        path = Path(db_path)
    else:
        path = Path(os.environ.get(DB_PATH_ENV) or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def _connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(_resolve_db_path(db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None, seed_demo_data: bool = False) -> Path:
    """SQLite 3개 테이블을 초기화하고 선택적으로 시범 데이터를 적재한다."""
    resolved = _resolve_db_path(db_path)
    with _connect(resolved) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS restoration_surveys (
                event_id TEXT PRIMARY KEY,
                cause_supplement TEXT NOT NULL DEFAULT '',
                emergency_area_ha REAL NOT NULL DEFAULT 0.0,
                permanent_area_ha REAL NOT NULL DEFAULT 0.0,
                national_forest_ha REAL NOT NULL DEFAULT 0.0,
                public_forest_ha REAL NOT NULL DEFAULT 0.0,
                private_forest_ha REAL NOT NULL DEFAULT 0.0,
                burn_types TEXT NOT NULL DEFAULT '[]',
                forest_type TEXT NOT NULL DEFAULT '',
                severity_grade TEXT NOT NULL DEFAULT '',
                landslide_risk TEXT NOT NULL DEFAULT '',
                recommended_strategy TEXT NOT NULL DEFAULT '',
                strategy_note TEXT NOT NULL DEFAULT '',
                updated_by TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS restoration_executions (
                exec_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL,
                category TEXT NOT NULL CHECK (category IN ('자연복원', '인공복원')),
                method_name TEXT NOT NULL,
                start_date TEXT NOT NULL,
                event_target_area_ha REAL NOT NULL DEFAULT 0.0,
                allocated_area_ha REAL NOT NULL DEFAULT 0.0,
                completed_area_ha REAL NOT NULL DEFAULT 0.0,
                progress_pct REAL NOT NULL DEFAULT 0.0,
                species_or_facility_memo TEXT NOT NULL DEFAULT '',
                updated_by TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS post_monitorings (
                monitor_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL,
                completion_date TEXT NOT NULL DEFAULT '',
                inspection_date TEXT NOT NULL DEFAULT '',
                vegetation_grade TEXT NOT NULL DEFAULT '',
                survival_rate_pct REAL,
                soil_erosion_status TEXT NOT NULL DEFAULT '',
                inspector_name TEXT NOT NULL DEFAULT '',
                inspection_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            -- 2단계 사건 단위 실행 계획 (공법 미선택 상태의 부분 입력도 보존)
            CREATE TABLE IF NOT EXISTS restoration_exec_plans (
                event_id TEXT PRIMARY KEY,
                start_date TEXT NOT NULL DEFAULT '',
                target_area_ha REAL NOT NULL DEFAULT 0.0,
                progress_pct REAL NOT NULL DEFAULT 0.0,
                updated_by TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_exec_event ON restoration_executions (event_id);
            CREATE INDEX IF NOT EXISTS idx_mon_event ON post_monitorings (event_id);

            -- 인증 전문가가 등록한 신규 산불 발생 정보 (S-08, 공공 CSV는 수정하지 않음)
            CREATE TABLE IF NOT EXISTS user_wildfire_events (
                event_id TEXT PRIMARY KEY,
                occur_year INTEGER NOT NULL,
                occur_month INTEGER NOT NULL,
                occur_day INTEGER NOT NULL,
                occur_time TEXT NOT NULL DEFAULT '',
                occur_weekday TEXT NOT NULL DEFAULT '',
                extinguish_year INTEGER,
                extinguish_month INTEGER,
                extinguish_day INTEGER,
                extinguish_time TEXT NOT NULL DEFAULT '',
                place_office TEXT NOT NULL DEFAULT '',
                place_sido TEXT NOT NULL,
                place_sigungu TEXT NOT NULL DEFAULT '',
                place_eupmyeon TEXT NOT NULL DEFAULT '',
                place_dongri TEXT NOT NULL DEFAULT '',
                cause_category TEXT NOT NULL DEFAULT '',
                cause_detail TEXT NOT NULL DEFAULT '',
                cause_etc TEXT NOT NULL DEFAULT '',
                damage_area_ha REAL NOT NULL CHECK (damage_area_ha > 0),
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_by TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            -- 근거 기반 산불 발생 정보 정정 이력 (Append-only, FR-13)
            -- 공공데이터 사건: 최신 정정값이 화면에 우선 적용(원본 CSV 무변경), is_revert=1이면 원본 값 복귀
            -- 전문가 등록 사건: user_wildfire_events를 직접 수정하고 이 테이블에 이력만 남김
            CREATE TABLE IF NOT EXISTS event_corrections (
                correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL,
                event_source TEXT NOT NULL,
                field TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                is_revert INTEGER NOT NULL DEFAULT 0,
                evidence_source TEXT NOT NULL,
                evidence_note TEXT NOT NULL DEFAULT '',
                corrected_by TEXT NOT NULL,
                corrected_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_corr_event ON event_corrections (event_id);
            """
        )
        _migrate_post_monitorings(conn)

    if seed_demo_data:
        _seed_if_empty(resolved)
    return resolved


def _migrate_post_monitorings(conn: sqlite3.Connection) -> None:
    """구버전 post_monitorings(활착률 NOT NULL 등)를 부분 입력 허용 스키마로 데이터 보존 이전한다."""
    cols = {row["name"]: row for row in conn.execute("PRAGMA table_info(post_monitorings)").fetchall()}
    surv = cols.get("survival_rate_pct")
    if surv is None or int(surv["notnull"]) == 0:
        return
    conn.executescript(
        """
        ALTER TABLE post_monitorings RENAME TO post_monitorings_old;
        CREATE TABLE post_monitorings (
            monitor_id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL,
            completion_date TEXT NOT NULL DEFAULT '',
            inspection_date TEXT NOT NULL DEFAULT '',
            vegetation_grade TEXT NOT NULL DEFAULT '',
            survival_rate_pct REAL,
            soil_erosion_status TEXT NOT NULL DEFAULT '',
            inspector_name TEXT NOT NULL DEFAULT '',
            inspection_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        INSERT INTO post_monitorings
            SELECT monitor_id, event_id, completion_date, inspection_date, vegetation_grade,
                   survival_rate_pct, soil_erosion_status, inspector_name, inspection_note, created_at
            FROM post_monitorings_old;
        DROP TABLE post_monitorings_old;
        CREATE INDEX IF NOT EXISTS idx_mon_event ON post_monitorings (event_id);
        """
    )


def _seed_if_empty(db_path: Path) -> None:
    """모든 테이블이 비어 있을 때만 주요 대형산불 시범 데이터를 1회 적재한다."""
    with _connect(db_path) as conn:
        counts = [
            conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            for tbl in ("restoration_surveys", "restoration_executions", "post_monitorings")
        ]
        if any(c > 0 for c in counts):
            return

    # 실제 CSV 행과 매칭되는 시범 데이터 (T-03 설정 플래그로 제어)
    upsert_survey(
        event_id="WF-2025-0322-0192",
        cause_supplement="농산부산물소각 추정",
        emergency_area_ha=14250.0,
        permanent_area_ha=38457.3,
        national_forest_ha=9200.0,
        public_forest_ha=12500.0,
        private_forest_ha=31007.3,
        burn_types=["수관화", "지표화"],
        forest_type="침활 혼효림 (자연·인공 병행 권고)",
        severity_grade="심(Severe) — 수목 고사율 70% 이상",
        landslide_risk="1등급 (즉시 응급 사방 필요)",
        updated_by="산림청 · 김민수 (시범 데이터)",
        db_path=db_path,
    )
    replace_executions(
        event_id="WF-2025-0322-0192",
        rows=[
            {
                "category": "인공복원",
                "method_name": "인공 조림 (내화수종 식재)",
                "start_date": "2025-05-10",
                "event_target_area_ha": 40000.0,
                "allocated_area_ha": 24000.0,
                "progress_pct": 45.0,
                "species_or_facility_memo": "굴참나무·상수리나무 내화수종",
            },
            {
                "category": "자연복원",
                "method_name": "맹아갱신 (Sprout)",
                "start_date": "2025-05-10",
                "event_target_area_ha": 40000.0,
                "allocated_area_ha": 16000.0,
                "progress_pct": 45.0,
                "species_or_facility_memo": "신갈나무·굴참나무 맹아 유도",
            },
        ],
        updated_by="산림청 · 김민수 (시범 데이터)",
        db_path=db_path,
    )

    upsert_survey(
        event_id="WF-2022-0304-1776",
        cause_supplement="도로변발화 추정",
        emergency_area_ha=3200.0,
        permanent_area_ha=13101.98,
        national_forest_ha=10500.0,
        public_forest_ha=2100.0,
        private_forest_ha=3701.98,
        burn_types=["수관화"],
        forest_type="침활 혼효림 (자연·인공 병행 권고)",
        severity_grade="중(Moderate) — 수목 고사율 30~70%",
        landslide_risk="2등급 (우기 전 보강 필요)",
        updated_by="국립산림과학원 · 이지은 (시범 데이터)",
        db_path=db_path,
    )
    replace_executions(
        event_id="WF-2022-0304-1776",
        rows=[
            {
                "category": "자연복원",
                "method_name": "천연하종갱신 (Seeding)",
                "start_date": "2022-06-01",
                "event_target_area_ha": 16301.98,
                "allocated_area_ha": 16301.98,
                "progress_pct": 100.0,
                "species_or_facility_memo": "잔존 소나무 모수 천연하종",
            }
        ],
        updated_by="국립산림과학원 · 이지은 (시범 데이터)",
        db_path=db_path,
    )
    add_monitoring(
        event_id="WF-2022-0304-1776",
        completion_date="2024-11-15",
        inspection_date="2025-10-20",
        vegetation_grade="양호",
        survival_rate_pct=88.5,
        soil_erosion_status="안정",
        inspector_name="국립산림과학원 · 이지은 (시범 데이터)",
        inspection_note="자연복원 구역 맹아 및 천연치수 활착 상태 양호, 토사 유출 징후 없음.",
        db_path=db_path,
    )


def recommend_restoration_strategy(
    forest_type: str,
    severity_grade: str,
    landslide_risk: str,
) -> tuple[str, str]:
    """피해 임상·피해 강도·산사태 위험도 조합으로 권장 복원·복구 전략과 권고안을 산출한다."""
    is_high_risk = "1등급" in landslide_risk or "심" in severity_grade
    is_pine = "소나무" in forest_type
    is_oak = "참나무" in forest_type or "활엽수" in forest_type

    if is_high_risk and is_pine:
        return (
            "인공복원 우선 (응급 사방·내화수종 조림)",
            "수관화 취약 소나무 단순림 및 고위험·심등급 구간입니다. 우기 전 응급 사방 공법과 내화성 활엽수 인공조림을 우선 배치하십시오.",
        )
    if is_oak and "3등급" in landslide_risk and "경" in severity_grade:
        return (
            "자연복원 권고 (맹아갱신·천이 유도)",
            "활엽수 맹아갱신 잠재력이 높고 토양 유출 위험이 낮습니다. 자연복원 중심의 무간섭·생태 천이 유도를 권고합니다.",
        )
    if is_high_risk:
        return (
            "인공·자연 혼합 복원 (사방 병행)",
            "급경사 및 고피해 구간은 우기 전 응급 사방·인공조림을 우선 배치하고, 잔존 활엽수 및 완경사 구간은 맹아갱신 자연복원으로 설계하십시오.",
        )
    return (
        "인공·자연 혼합 복원",
        "피해 임분의 생육 여건에 따라 사방·조림 공법과 천연하종·맹아갱신을 구역별로 병행 적용하십시오.",
    )


def upsert_survey(
    *,
    event_id: str,
    cause_supplement: str = "",
    emergency_area_ha: float = 0.0,
    permanent_area_ha: float = 0.0,
    national_forest_ha: float = 0.0,
    public_forest_ha: float = 0.0,
    private_forest_ha: float = 0.0,
    burn_types: list[str] | None = None,
    forest_type: str = "",
    severity_grade: str = "",
    landslide_risk: str = "",
    updated_by: str = "",
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """1단계 피해 조사 및 계획 레코드를 저장(신규/갱신)한다."""
    init_db(db_path)
    # 부분 저장 허용: 임상·강도·위험도가 모두 입력된 경우에만 권장 전략을 산출
    if forest_type.strip() and severity_grade.strip() and landslide_risk.strip():
        strategy, note = recommend_restoration_strategy(forest_type, severity_grade, landslide_risk)
    else:
        strategy, note = "", ""
    burn_json = json.dumps(burn_types or [], ensure_ascii=False)
    now = _now_iso()

    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO restoration_surveys (
                event_id, cause_supplement, emergency_area_ha, permanent_area_ha,
                national_forest_ha, public_forest_ha, private_forest_ha,
                burn_types, forest_type, severity_grade, landslide_risk,
                recommended_strategy, strategy_note, updated_by, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(event_id) DO UPDATE SET
                cause_supplement = excluded.cause_supplement,
                emergency_area_ha = excluded.emergency_area_ha,
                permanent_area_ha = excluded.permanent_area_ha,
                national_forest_ha = excluded.national_forest_ha,
                public_forest_ha = excluded.public_forest_ha,
                private_forest_ha = excluded.private_forest_ha,
                burn_types = excluded.burn_types,
                forest_type = excluded.forest_type,
                severity_grade = excluded.severity_grade,
                landslide_risk = excluded.landslide_risk,
                recommended_strategy = excluded.recommended_strategy,
                strategy_note = excluded.strategy_note,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (
                event_id,
                cause_supplement.strip(),
                float(emergency_area_ha),
                float(permanent_area_ha),
                float(national_forest_ha),
                float(public_forest_ha),
                float(private_forest_ha),
                burn_json,
                forest_type.strip(),
                severity_grade.strip(),
                landslide_risk.strip(),
                strategy,
                note,
                updated_by.strip(),
                now,
            ),
        )
    return get_survey(event_id, db_path=db_path) or {}


def get_survey(event_id: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """특정 산불 사건의 1단계 피해 조사 레코드를 조회한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM restoration_surveys WHERE event_id = ?",
            (event_id,),
        ).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["burn_types"] = json.loads(data["burn_types"] or "[]")
    return data


def replace_executions(
    *,
    event_id: str,
    rows: list[dict[str, Any]],
    updated_by: str = "",
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """2단계 복원 실행 공정 목록을 사건 단위로 갱신 저장한다."""
    init_db(db_path)
    now = _now_iso()
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM restoration_executions WHERE event_id = ?", (event_id,))
        for item in rows:
            allocated = float(item.get("allocated_area_ha", 0.0))
            pct = float(item.get("progress_pct", 0.0))
            completed = item.get("completed_area_ha")
            if completed is None:
                completed = round(allocated * (pct / 100.0), 4)
            conn.execute(
                """
                INSERT INTO restoration_executions (
                    event_id, category, method_name, start_date,
                    event_target_area_ha, allocated_area_ha, completed_area_ha,
                    progress_pct, species_or_facility_memo, updated_by, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    str(item["category"]).strip(),
                    str(item["method_name"]).strip(),
                    str(item["start_date"]).strip(),
                    float(item.get("event_target_area_ha", 0.0)),
                    allocated,
                    float(completed),
                    pct,
                    str(item.get("species_or_facility_memo", "")).strip(),
                    updated_by.strip(),
                    now,
                ),
            )
    return get_executions(event_id, db_path=db_path)


def get_executions(event_id: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """특정 산불 사건의 2단계 복원 실행 공정 목록을 조회한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM restoration_executions WHERE event_id = ? ORDER BY exec_id ASC",
            (event_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_exec_plan(
    *,
    event_id: str,
    start_date: str = "",
    target_area_ha: float = 0.0,
    progress_pct: float = 0.0,
    updated_by: str = "",
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """2단계 사건 단위 실행 계획(시작일·목표 면적·진행률)을 저장(신규/갱신)한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO restoration_exec_plans (event_id, start_date, target_area_ha, progress_pct, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(event_id) DO UPDATE SET
                start_date = excluded.start_date,
                target_area_ha = excluded.target_area_ha,
                progress_pct = excluded.progress_pct,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (event_id, start_date.strip(), float(target_area_ha), float(progress_pct), updated_by.strip(), _now_iso()),
        )
    return get_exec_plan(event_id, db_path=db_path) or {}


def get_exec_plan(event_id: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """2단계 사건 단위 실행 계획을 조회한다 (없으면 None)."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM restoration_exec_plans WHERE event_id = ?", (event_id,)).fetchone()
    return dict(row) if row is not None else None


def add_monitoring(
    *,
    event_id: str,
    completion_date: str = "",
    inspection_date: str = "",
    vegetation_grade: str = "",
    survival_rate_pct: float | None = None,
    soil_erosion_status: str = "",
    inspector_name: str = "",
    inspection_note: str = "",
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """3단계 사후 관리 점검 기록을 누적 추가(Append-only)한다. 미입력 항목은 빈 값(활착률은 NULL)."""
    init_db(db_path)
    now = _now_iso()
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO post_monitorings (
                event_id, completion_date, inspection_date, vegetation_grade,
                survival_rate_pct, soil_erosion_status, inspector_name,
                inspection_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                completion_date.strip(),
                inspection_date.strip(),
                vegetation_grade.strip(),
                None if survival_rate_pct is None else float(survival_rate_pct),
                soil_erosion_status.strip(),
                inspector_name.strip(),
                inspection_note.strip(),
                now,
            ),
        )
        new_id = cursor.lastrowid
        row = conn.execute(
            "SELECT * FROM post_monitorings WHERE monitor_id = ?",
            (new_id,),
        ).fetchone()
    return dict(row) if row is not None else {}


def get_monitorings(event_id: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """특정 산불 사건의 3단계 사후 점검 이력을 최신순으로 조회한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM post_monitorings
            WHERE event_id = ?
            ORDER BY COALESCE(NULLIF(inspection_date, ''), substr(created_at, 1, 10)) DESC, monitor_id DESC
            """,
            (event_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_event_status_map(db_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """저장된 모든 사건별 현재 단계, 복원 방식, 면적, 진행률 및 최신 점검 상태를 계산한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        surveys = {
            r["event_id"]: dict(r)
            for r in conn.execute("SELECT * FROM restoration_surveys").fetchall()
        }
        exec_rows = [dict(r) for r in conn.execute("SELECT * FROM restoration_executions").fetchall()]
        mon_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM post_monitorings "
                "ORDER BY COALESCE(NULLIF(inspection_date, ''), substr(created_at, 1, 10)) DESC, monitor_id DESC"
            ).fetchall()
        ]
        plans = {
            r["event_id"]: dict(r)
            for r in conn.execute("SELECT * FROM restoration_exec_plans").fetchall()
        }

    exec_by_event: dict[str, list[dict[str, Any]]] = {}
    for row in exec_rows:
        exec_by_event.setdefault(row["event_id"], []).append(row)

    latest_mon_by_event: dict[str, dict[str, Any]] = {}
    mon_count_by_event: dict[str, int] = {}
    for row in mon_rows:
        eid = row["event_id"]
        mon_count_by_event[eid] = mon_count_by_event.get(eid, 0) + 1
        if eid not in latest_mon_by_event:
            latest_mon_by_event[eid] = row

    all_event_ids = set(surveys) | set(exec_by_event) | set(latest_mon_by_event) | set(plans)
    status_map: dict[str, dict[str, Any]] = {}

    for eid in all_event_ids:
        survey = surveys.get(eid)
        execs = exec_by_event.get(eid, [])
        latest_mon = latest_mon_by_event.get(eid)
        plan = plans.get(eid)

        if latest_mon is not None:
            stage_num = 3
        elif execs or plan is not None:
            stage_num = 2
        elif survey is not None:
            stage_num = 1
        else:
            stage_num = 0

        categories = {e["category"] for e in execs}
        if categories == {"자연복원", "인공복원"}:
            method_summary = "인공 + 자연 병행"
        elif categories == {"자연복원"}:
            method_summary = "자연복원"
        elif categories == {"인공복원"}:
            method_summary = "인공복원"
        else:
            method_summary = "미정"

        planned_ha = sum(float(e["allocated_area_ha"]) for e in execs)
        completed_ha = sum(float(e["completed_area_ha"]) for e in execs)
        if planned_ha > 0:
            progress_pct = round(min(100.0, (completed_ha / planned_ha) * 100.0), 1)
        elif execs:
            progress_pct = round(
                sum(float(e["progress_pct"]) for e in execs) / len(execs),
                1,
            )
        elif plan is not None:
            progress_pct = round(float(plan["progress_pct"]), 1)
        else:
            progress_pct = 0.0

        status_map[eid] = {
            "stage_num": stage_num,
            "stage_label": STAGE_LABELS[stage_num],
            "method_summary": method_summary,
            "has_natural": "자연복원" in categories,
            "has_artificial": "인공복원" in categories,
            "planned_area_ha": round(planned_ha, 2),
            "completed_area_ha": round(completed_ha, 2),
            "progress_pct": progress_pct,
            "emergency_area_ha": float(survey["emergency_area_ha"]) if survey else 0.0,
            "permanent_area_ha": float(survey["permanent_area_ha"]) if survey else 0.0,
            "monitoring_count": mon_count_by_event.get(eid, 0),
            "latest_monitoring": latest_mon,
        }

    return status_map


def get_platform_summary(
    db_path: str | Path | None = None,
    event_ids: set[str] | None = None,
) -> dict[str, Any]:
    """전체(또는 필터링된 사건 집합)의 복원 실행률, 자연/인공 비율, 사후 관리 지구 수를 집계한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        surveys = [dict(r) for r in conn.execute("SELECT * FROM restoration_surveys").fetchall()]
        execs = [dict(r) for r in conn.execute("SELECT * FROM restoration_executions").fetchall()]
        mons = [dict(r) for r in conn.execute("SELECT * FROM post_monitorings").fetchall()]
        plans = [dict(r) for r in conn.execute("SELECT * FROM restoration_exec_plans").fetchall()]

    if event_ids is not None:
        surveys = [r for r in surveys if r["event_id"] in event_ids]
        execs = [r for r in execs if r["event_id"] in event_ids]
        mons = [r for r in mons if r["event_id"] in event_ids]
        plans = [r for r in plans if r["event_id"] in event_ids]

    natural_planned = sum(
        float(r["allocated_area_ha"]) for r in execs if r["category"] == "자연복원"
    )
    artificial_planned = sum(
        float(r["allocated_area_ha"]) for r in execs if r["category"] == "인공복원"
    )
    total_planned = natural_planned + artificial_planned

    natural_completed = sum(
        float(r["completed_area_ha"]) for r in execs if r["category"] == "자연복원"
    )
    artificial_completed = sum(
        float(r["completed_area_ha"]) for r in execs if r["category"] == "인공복원"
    )
    total_completed = natural_completed + artificial_completed

    execution_rate_pct = (
        round((total_completed / total_planned) * 100.0, 1) if total_planned > 0 else 0.0
    )
    natural_ratio_pct = (
        round((natural_planned / total_planned) * 100.0, 1) if total_planned > 0 else 0.0
    )
    artificial_ratio_pct = (
        round((artificial_planned / total_planned) * 100.0, 1) if total_planned > 0 else 0.0
    )

    emergency_sites = sum(1 for s in surveys if float(s["emergency_area_ha"]) > 0)
    permanent_sites = sum(1 for s in surveys if float(s["permanent_area_ha"]) > 0)
    managed_sites = len(
        {s["event_id"] for s in surveys}
        | {e["event_id"] for e in execs}
        | {m["event_id"] for m in mons}
        | {p["event_id"] for p in plans}
    )

    return {
        "survey_count": len(surveys),
        "execution_event_count": len({e["event_id"] for e in execs} | {p["event_id"] for p in plans}),
        "monitoring_event_count": len({m["event_id"] for m in mons}),
        "managed_site_count": managed_sites,
        "emergency_site_count": emergency_sites,
        "permanent_site_count": permanent_sites,
        "natural_planned_ha": round(natural_planned, 2),
        "artificial_planned_ha": round(artificial_planned, 2),
        "total_planned_ha": round(total_planned, 2),
        "natural_completed_ha": round(natural_completed, 2),
        "artificial_completed_ha": round(artificial_completed, 2),
        "total_completed_ha": round(total_completed, 2),
        "execution_rate_pct": execution_rate_pct,
        "natural_ratio_pct": natural_ratio_pct,
        "artificial_ratio_pct": artificial_ratio_pct,
    }


def enrich_events_with_status(
    events_df: pd.DataFrame,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """공공 산불통계 DataFrame에 SQLite 기반 복원 단계·방식·진행률 컬럼을 결합한다."""
    status_map = get_event_status_map(db_path)
    df = events_df.copy()
    df["stage_num"] = df["event_id"].map(
        lambda eid: status_map[eid]["stage_num"] if eid in status_map else 0
    )
    df["stage_label"] = df["event_id"].map(
        lambda eid: status_map[eid]["stage_label"] if eid in status_map else STAGE_LABELS[0]
    )
    df["method_summary"] = df["event_id"].map(
        lambda eid: status_map[eid]["method_summary"] if eid in status_map else "미정"
    )
    df["has_natural"] = df["event_id"].map(
        lambda eid: status_map[eid]["has_natural"] if eid in status_map else False
    )
    df["has_artificial"] = df["event_id"].map(
        lambda eid: status_map[eid]["has_artificial"] if eid in status_map else False
    )
    df["planned_area_ha"] = df["event_id"].map(
        lambda eid: status_map[eid]["planned_area_ha"] if eid in status_map else 0.0
    )
    df["completed_area_ha"] = df["event_id"].map(
        lambda eid: status_map[eid]["completed_area_ha"] if eid in status_map else 0.0
    )
    df["progress_pct"] = df["event_id"].map(
        lambda eid: status_map[eid]["progress_pct"] if eid in status_map else 0.0
    )
    return df


def get_restoration_records(db_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """복원·복구 기록(1단계 조사·2단계 계획/공법·3단계 점검)이 있는 모든 사건의 입력 내용을 사건별로 모아 반환한다.

    반환 값: {event_id: {"survey", "plan", "executions"(list), "monitorings"(list, 최신순), "last_updated"}}
    """
    init_db(db_path)
    with _connect(db_path) as conn:
        surveys = [dict(r) for r in conn.execute("SELECT * FROM restoration_surveys").fetchall()]
        plans = [dict(r) for r in conn.execute("SELECT * FROM restoration_exec_plans").fetchall()]
        execs = [
            dict(r)
            for r in conn.execute("SELECT * FROM restoration_executions ORDER BY exec_id ASC").fetchall()
        ]
        mons = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM post_monitorings "
                "ORDER BY COALESCE(NULLIF(inspection_date, ''), substr(created_at, 1, 10)) DESC, monitor_id DESC"
            ).fetchall()
        ]

    records: dict[str, dict[str, Any]] = {}

    def slot(eid: str) -> dict[str, Any]:
        return records.setdefault(
            eid, {"survey": None, "plan": None, "executions": [], "monitorings": [], "last_updated": ""}
        )

    for s in surveys:
        s["burn_types"] = json.loads(s["burn_types"] or "[]")
        slot(s["event_id"])["survey"] = s
    for p in plans:
        slot(p["event_id"])["plan"] = p
    for e in execs:
        slot(e["event_id"])["executions"].append(e)
    for m in mons:
        slot(m["event_id"])["monitorings"].append(m)

    for rec in records.values():
        stamps = [
            (rec["survey"] or {}).get("updated_at", ""),
            (rec["plan"] or {}).get("updated_at", ""),
            *[e["updated_at"] for e in rec["executions"]],
            *[m["created_at"] for m in rec["monitorings"]],
        ]
        rec["last_updated"] = max((s for s in stamps if s), default="")
    return records

# ---------------------------------------------------------------------------
# 전문가 등록 산불 발생 정보 (S-08 · FR-12)
# 권한 확인·입력 검증은 app/core/event_registry.py에서 수행하고, 이 모듈은 저장만 담당한다.
# ---------------------------------------------------------------------------
USER_EVENT_FIELDS: Final[tuple[str, ...]] = (
    "occur_year", "occur_month", "occur_day", "occur_time", "occur_weekday",
    "extinguish_year", "extinguish_month", "extinguish_day", "extinguish_time",
    "place_office", "place_sido", "place_sigungu", "place_eupmyeon", "place_dongri",
    "cause_category", "cause_detail", "cause_etc", "damage_area_ha",
)


def _next_user_event_id(conn: sqlite3.Connection, year: int, month: int, day: int) -> str:
    prefix = f"WF-{year:04d}-{month:02d}{day:02d}-U"
    rows = conn.execute(
        "SELECT event_id FROM user_wildfire_events WHERE event_id LIKE ?", (prefix + "%",)
    ).fetchall()
    seqs = [int(r["event_id"][len(prefix):]) for r in rows if r["event_id"][len(prefix):].isdigit()]
    return f"{prefix}{max(seqs, default=0) + 1:03d}"


def insert_user_event(fields: dict[str, Any], created_by: str, db_path: str | Path | None = None) -> str:
    """검증된 산불 발생 정보를 저장하고 새 사건 ID(WF-YYYY-MMDD-Unnn)를 반환한다."""
    init_db(db_path)
    values = {k: fields.get(k) for k in USER_EVENT_FIELDS}
    now = _now_iso()
    with _connect(db_path) as conn:
        event_id = _next_user_event_id(
            conn, int(values["occur_year"]), int(values["occur_month"]), int(values["occur_day"])
        )
        cols = ["event_id", *USER_EVENT_FIELDS, "created_by", "created_at", "updated_by", "updated_at"]
        conn.execute(
            f"INSERT INTO user_wildfire_events ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            (event_id, *values.values(), created_by, now, created_by, now),
        )
    return event_id


def update_user_event(
    event_id: str,
    fields: dict[str, Any],
    updated_by: str,
    db_path: str | Path | None = None,
    *,
    changes: dict[str, tuple[Any, Any]] | None = None,
    evidence_source: str = "",
    evidence_note: str = "",
) -> dict[str, Any]:
    """전문가 등록 사건을 수정한다. 사건 ID는 바뀌지 않는다(1~3단계 기록 연결 유지).

    changes가 주어지면 같은 트랜잭션에서 정정 이력(event_corrections)도 남긴다.
    """
    init_db(db_path)
    values = {k: fields.get(k) for k in USER_EVENT_FIELDS}
    with _connect(db_path) as conn:
        cur = conn.execute(
            f"UPDATE user_wildfire_events SET {', '.join(f'{k} = ?' for k in USER_EVENT_FIELDS)}, "
            "updated_by = ?, updated_at = ? WHERE event_id = ?",
            (*values.values(), updated_by, _now_iso(), event_id),
        )
        if cur.rowcount == 0:
            raise KeyError(f"전문가 등록 사건이 아닙니다: {event_id}")
        if changes:
            _insert_corrections(
                conn, event_id, "전문가 등록", changes, evidence_source, evidence_note, updated_by
            )
    return get_user_event(event_id, db_path=db_path) or {}


# ---------------------------------------------------------------------------
# 근거 기반 산불 발생 정보 정정 (FR-13)
# ---------------------------------------------------------------------------
def _insert_corrections(
    conn: sqlite3.Connection,
    event_id: str,
    event_source: str,
    changes: dict[str, tuple[Any, Any]],
    evidence_source: str,
    evidence_note: str,
    corrected_by: str,
    is_revert: bool = False,
) -> None:
    now = _now_iso()
    conn.executemany(
        """
        INSERT INTO event_corrections (
            event_id, event_source, field, old_value, new_value, is_revert,
            evidence_source, evidence_note, corrected_by, corrected_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                event_id, event_source, field, json.dumps(old, ensure_ascii=False),
                json.dumps(new, ensure_ascii=False), int(is_revert),
                evidence_source.strip(), evidence_note.strip(), corrected_by, now,
            )
            for field, (old, new) in changes.items()
        ],
    )


def add_public_corrections(
    event_id: str,
    changes: dict[str, tuple[Any, Any]],
    evidence_source: str,
    evidence_note: str,
    corrected_by: str,
    *,
    is_revert: bool = False,
    db_path: str | Path | None = None,
) -> None:
    """공공데이터 사건의 정정값(또는 원본 복귀)을 이력으로 추가한다. 원본 CSV는 건드리지 않는다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        _insert_corrections(
            conn, event_id, "공공데이터", changes, evidence_source, evidence_note, corrected_by, is_revert
        )


def get_public_overrides(db_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """공공데이터 사건별 현재 적용 중인 정정값 {event_id: {field: value}}를 반환한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT event_id, field, new_value, is_revert FROM event_corrections "
            "WHERE event_source = '공공데이터' ORDER BY correction_id ASC"
        ).fetchall()
    overrides: dict[str, dict[str, Any]] = {}
    for r in rows:
        fields = overrides.setdefault(r["event_id"], {})
        if r["is_revert"]:
            fields.pop(r["field"], None)
        else:
            fields[r["field"]] = json.loads(r["new_value"]) if r["new_value"] is not None else None
    return {eid: f for eid, f in overrides.items() if f}


def get_correction_history(event_id: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """사건의 정정 이력을 최신순으로 반환한다 (값은 JSON 복원)."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM event_corrections WHERE event_id = ? ORDER BY correction_id DESC",
            (event_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["old_value"] = json.loads(d["old_value"]) if d["old_value"] is not None else None
        d["new_value"] = json.loads(d["new_value"]) if d["new_value"] is not None else None
        out.append(d)
    return out


def has_restoration_records(event_id: str, db_path: str | Path | None = None) -> bool:
    """해당 사건에 1~3단계 복원·복구 기록이 하나라도 있는지 반환한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        for table in ("restoration_surveys", "restoration_exec_plans", "restoration_executions", "post_monitorings"):
            if conn.execute(f"SELECT 1 FROM {table} WHERE event_id = ? LIMIT 1", (event_id,)).fetchone():
                return True
    return False


def delete_user_event(event_id: str, db_path: str | Path | None = None) -> None:
    """복원·복구 기록이 없는 전문가 등록 사건만 삭제한다."""
    if has_restoration_records(event_id, db_path=db_path):
        raise ValueError("1~3단계 복원·복구 기록이 있는 사건은 삭제할 수 없습니다.")
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM user_wildfire_events WHERE event_id = ?", (event_id,))
        if cur.rowcount == 0:
            raise KeyError(f"전문가 등록 사건이 아닙니다: {event_id}")
        # 삭제 후 같은 ID가 다시 발급될 수 있으므로 이전 사건의 정정 이력도 함께 제거
        conn.execute("DELETE FROM event_corrections WHERE event_id = ?", (event_id,))


def get_user_event(event_id: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM user_wildfire_events WHERE event_id = ?", (event_id,)).fetchone()
    return dict(row) if row else None


def list_user_events(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """전문가 등록 사건 전체를 최신 등록순으로 반환한다."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM user_wildfire_events ORDER BY created_at DESC, event_id DESC"
        ).fetchall()
    return [dict(r) for r in rows]
