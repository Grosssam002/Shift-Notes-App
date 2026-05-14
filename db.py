"""SQLite helpers for saving and searching shift notes locally."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "shift_notes.db"

BOARD_COLUMN_DEFINITIONS = {
    "safety_topic": "TEXT NOT NULL DEFAULT ''",
    "crew_name": "TEXT NOT NULL DEFAULT ''",
    "silo_actual": "TEXT NOT NULL DEFAULT ''",
    "loads_chipped_actual": "TEXT NOT NULL DEFAULT ''",
    "loads_chipped_box": "TEXT NOT NULL DEFAULT ''",
    "pms_complete": "TEXT NOT NULL DEFAULT ''",
    "pms_type": "TEXT NOT NULL DEFAULT ''",
    "cleaning": "TEXT NOT NULL DEFAULT ''",
    "cleaning_frequency": "TEXT NOT NULL DEFAULT ''",
    "training": "TEXT NOT NULL DEFAULT ''",
    "manning_actual": "TEXT NOT NULL DEFAULT ''",
    "manning_type": "TEXT NOT NULL DEFAULT ''",
    "downtime_reason": "TEXT NOT NULL DEFAULT ''",
    "downtime_duration": "TEXT NOT NULL DEFAULT ''",
    "chip_load": "TEXT NOT NULL DEFAULT ''",
    "back_load": "TEXT NOT NULL DEFAULT ''",
    "log_trucks": "TEXT NOT NULL DEFAULT ''",
    "boiler_monitoring": "TEXT NOT NULL DEFAULT ''",
    "boiler_alarms": "TEXT NOT NULL DEFAULT ''",
    "boiler_ncr": "TEXT NOT NULL DEFAULT ''",
    "in_plant_operations_actual": "TEXT NOT NULL DEFAULT ''",
    "operations_support": "TEXT NOT NULL DEFAULT ''",
    "quarter_tracker": "TEXT NOT NULL DEFAULT ''",
}

SEARCHABLE_TEXT_COLUMNS = (
    "shift_name",
    "employee_name",
    "area",
    "completed_work",
    "follow_up",
    "issues",
    "handoff_notes",
    "tags",
    *BOARD_COLUMN_DEFINITIONS.keys(),
)


def _timestamp() -> str:
    """Return a consistent local timestamp for saved rows."""
    return datetime.now().isoformat(timespec="seconds")


def get_conn() -> sqlite3.Connection:
    """Open the local SQLite database with dictionary-like row access."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the app database and the tables it needs."""
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS shift_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_date TEXT NOT NULL,
                shift_name TEXT NOT NULL,
                employee_name TEXT NOT NULL DEFAULT '',
                area TEXT NOT NULL DEFAULT '',
                completed_work TEXT NOT NULL,
                follow_up TEXT NOT NULL DEFAULT '',
                issues TEXT NOT NULL DEFAULT '',
                handoff_notes TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        existing_columns = {
            str(row[1])
            for row in conn.execute("PRAGMA table_info(shift_entries)").fetchall()
        }
        for column_name, column_definition in BOARD_COLUMN_DEFINITIONS.items():
            if column_name in existing_columns:
                continue
            conn.execute(
                f"ALTER TABLE shift_entries ADD COLUMN {column_name} {column_definition}"
            )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_shift_entries_created_at
            ON shift_entries (created_at DESC)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_shift_entries_entry_date
            ON shift_entries (entry_date DESC)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_shift_entries_shift_name
            ON shift_entries (shift_name)
            """
        )
        conn.commit()


def create_shift_entry(
    *,
    entry_date: str,
    shift_name: str,
    employee_name: str,
    area: str,
    completed_work: str = "",
    follow_up: str = "",
    issues: str = "",
    handoff_notes: str = "",
    tags: str = "",
    safety_topic: str = "",
    crew_name: str = "",
    silo_actual: str = "",
    loads_chipped_actual: str = "",
    loads_chipped_box: str = "",
    pms_complete: str = "",
    pms_type: str = "",
    cleaning: str = "",
    cleaning_frequency: str = "",
    training: str = "",
    manning_actual: str = "",
    manning_type: str = "",
    downtime_reason: str = "",
    downtime_duration: str = "",
    chip_load: str = "",
    back_load: str = "",
    log_trucks: str = "",
    boiler_monitoring: str = "",
    boiler_alarms: str = "",
    boiler_ncr: str = "",
    in_plant_operations_actual: str = "",
    operations_support: str = "",
    quarter_tracker: str = "",
) -> int:
    """Insert a shift note and return its id."""
    stamp = _timestamp()
    entry_values = {
        "entry_date": entry_date.strip(),
        "shift_name": shift_name.strip(),
        "employee_name": employee_name.strip(),
        "area": area.strip(),
        "completed_work": completed_work.strip(),
        "follow_up": follow_up.strip(),
        "issues": issues.strip(),
        "handoff_notes": handoff_notes.strip(),
        "tags": tags.strip(),
        "safety_topic": safety_topic.strip(),
        "crew_name": crew_name.strip(),
        "silo_actual": silo_actual.strip(),
        "loads_chipped_actual": loads_chipped_actual.strip(),
        "loads_chipped_box": loads_chipped_box.strip(),
        "pms_complete": pms_complete.strip(),
        "pms_type": pms_type.strip(),
        "cleaning": cleaning.strip(),
        "cleaning_frequency": cleaning_frequency.strip(),
        "training": training.strip(),
        "manning_actual": manning_actual.strip(),
        "manning_type": manning_type.strip(),
        "downtime_reason": downtime_reason.strip(),
        "downtime_duration": downtime_duration.strip(),
        "chip_load": chip_load.strip(),
        "back_load": back_load.strip(),
        "log_trucks": log_trucks.strip(),
        "boiler_monitoring": boiler_monitoring.strip(),
        "boiler_alarms": boiler_alarms.strip(),
        "boiler_ncr": boiler_ncr.strip(),
        "in_plant_operations_actual": in_plant_operations_actual.strip(),
        "operations_support": operations_support.strip(),
        "quarter_tracker": quarter_tracker.strip(),
        "created_at": stamp,
        "updated_at": stamp,
    }
    with get_conn() as conn:
        column_sql = ",\n                ".join(entry_values.keys())
        placeholder_sql = ", ".join("?" for _ in entry_values)
        cursor = conn.execute(
            f"""
            INSERT INTO shift_entries (
                {column_sql}
            )
            VALUES ({placeholder_sql})
            """,
            tuple(entry_values.values()),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_shift_entry(entry_id: int) -> dict | None:
    """Return one saved note by id."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM shift_entries WHERE id = ?",
            (entry_id,),
        ).fetchone()
    return dict(row) if row else None


def list_shift_entries(filters: dict[str, str], limit: int = 60) -> list[dict]:
    """Return saved notes filtered by the current search values."""
    where_parts: list[str] = []
    params: list[str | int] = []

    query_text = filters.get("q", "").strip()
    if query_text:
        like_value = f"%{query_text}%"
        search_clause = " OR ".join(f"{column_name} LIKE ?" for column_name in SEARCHABLE_TEXT_COLUMNS)
        where_parts.append(f"({search_clause})")
        params.extend([like_value] * len(SEARCHABLE_TEXT_COLUMNS))

    shift_name = filters.get("shift", "").strip()
    if shift_name:
        where_parts.append("shift_name = ?")
        params.append(shift_name)

    employee_name = filters.get("employee", "").strip()
    if employee_name:
        where_parts.append("employee_name LIKE ?")
        params.append(f"%{employee_name}%")

    start_date = filters.get("start_date", "").strip()
    if start_date:
        where_parts.append("entry_date >= ?")
        params.append(start_date)

    end_date = filters.get("end_date", "").strip()
    if end_date:
        where_parts.append("entry_date <= ?")
        params.append(end_date)

    sql = "SELECT * FROM shift_entries"
    if where_parts:
        sql += " WHERE " + " AND ".join(where_parts)
    sql += " ORDER BY entry_date DESC, created_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 250)))

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def list_shift_names(limit: int = 10) -> list[str]:
    """Return recent distinct shift names for search and data-entry suggestions."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT shift_name
            FROM shift_entries
            WHERE TRIM(shift_name) <> ''
            GROUP BY shift_name
            ORDER BY MAX(created_at) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [str(row["shift_name"]) for row in rows]


def list_areas(limit: int = 10) -> list[str]:
    """Return recent distinct work areas for entry suggestions."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT area
            FROM shift_entries
            WHERE TRIM(area) <> ''
            GROUP BY area
            ORDER BY MAX(created_at) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [str(row["area"]) for row in rows]


def get_dashboard_stats() -> dict[str, int | str]:
    """Return a small dashboard summary for the home screen."""
    with get_conn() as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_entries,
                COUNT(DISTINCT shift_name) AS distinct_shifts,
                COUNT(DISTINCT NULLIF(TRIM(employee_name), '')) AS distinct_people,
                MAX(created_at) AS latest_saved_at
            FROM shift_entries
            """
        ).fetchone()

    return {
        "total_entries": int(totals["total_entries"] or 0),
        "distinct_shifts": int(totals["distinct_shifts"] or 0),
        "distinct_people": int(totals["distinct_people"] or 0),
        "latest_saved_at": str(totals["latest_saved_at"] or ""),
    }
