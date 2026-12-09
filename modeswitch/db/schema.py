"""
Database schema creation and initial seed data.
Call init_db() once at application startup.
"""
import os
import sqlite3
from pathlib import Path


# MODESWITCH_DB lets tests and experiments run against a throwaway file.
DB_PATH = Path(os.environ.get("MODESWITCH_DB") or
               Path.home() / "AppData" / "Local" / "ModeSwitch" / "modeswitch.db")

SCHEMA_VERSION = 2


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _set_aside_v1_db() -> None:
    """A v1 database has a different shape; keep it as a backup and start fresh."""
    if not DB_PATH.exists():
        return
    conn = sqlite3.connect(str(DB_PATH))
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        has_tables = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='time_blocks'"
        ).fetchone()
    finally:
        conn.close()
    if has_tables and version < SCHEMA_VERSION:
        DB_PATH.replace(DB_PATH.with_suffix(".v1.bak"))


def init_db() -> None:
    _set_aside_v1_db()
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS projects (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                code       TEXT NOT NULL UNIQUE,
                name       TEXT NOT NULL,
                color      TEXT NOT NULL DEFAULT '#888888',
                last_used  TEXT,
                sort_order INTEGER NOT NULL DEFAULT 0,
                is_builtin INTEGER NOT NULL DEFAULT 0,
                counts_as_work INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS days (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                date        TEXT NOT NULL UNIQUE,
                in_time     TEXT,
                out_time    TEXT,
                in_source   TEXT NOT NULL DEFAULT 'manual',
                out_source  TEXT NOT NULL DEFAULT 'computed',
                wfh         INTEGER NOT NULL DEFAULT 1,
                last_seen   TEXT,
                is_holiday  INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS time_blocks (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                day_id       INTEGER NOT NULL REFERENCES days(id) ON DELETE CASCADE,
                project_id   INTEGER REFERENCES projects(id) ON DELETE SET NULL,
                kind         TEXT NOT NULL DEFAULT 'work',
                start_time   TEXT NOT NULL,
                end_time     TEXT NOT NULL,
                category     TEXT NOT NULL DEFAULT 'A',
                title        TEXT,
                title_manual INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS meetings (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                date        TEXT NOT NULL,
                outlook_id  TEXT,
                title       TEXT NOT NULL,
                start_time  TEXT NOT NULL,
                end_time    TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_meetings_date ON meetings(date);

            CREATE TABLE IF NOT EXISTS title_rules (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                pattern     TEXT NOT NULL UNIQUE,
                project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                category    TEXT NOT NULL DEFAULT 'A'
            );

            CREATE TABLE IF NOT EXISTS subtasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                name        TEXT NOT NULL,
                UNIQUE (project_id, name)
            );

            -- One booking per "Add holiday": the days chosen together, when they were
            -- booked, and whether booking ahead earned a bonus day
            CREATE TABLE IF NOT EXISTS leave_bookings (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                booked_on  TEXT NOT NULL,
                bonus      INTEGER NOT NULL DEFAULT 0
            );

            -- A day off: a holiday (from a booking) or a bank holiday. minutes is
            -- NULL for a full day, or the hours off on a part day
            CREATE TABLE IF NOT EXISTS leave_days (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                date        TEXT NOT NULL UNIQUE,
                kind        TEXT NOT NULL DEFAULT 'holiday',
                minutes     INTEGER,
                booking_id  INTEGER REFERENCES leave_bookings(id) ON DELETE CASCADE
            );
        """)
        _add_subtask_columns(conn)
        _add_paid_column(conn)
        _add_full_day_column(conn)
        _move_holidays_to_leave(conn)
        _seed_settings(conn)
        _seed_builtin_projects(conn)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _add_subtask_columns(conn: sqlite3.Connection) -> None:
    """Sections and title rules used to carry a letter A-D (`category`, now unused);
    they now carry a subtask. The first time this runs, letters B-D become subtasks of
    that name on their project, and A becomes no subtask."""
    for table in ("time_blocks", "title_rules"):
        columns = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if "subtask_id" in columns:
            continue
        conn.execute(f"ALTER TABLE {table} ADD COLUMN subtask_id INTEGER"
                     " REFERENCES subtasks(id) ON DELETE SET NULL")
        pairs = conn.execute(
            f"SELECT DISTINCT project_id, category FROM {table}"
            " WHERE project_id IS NOT NULL AND category != 'A'").fetchall()
        for project_id, letter in pairs:
            conn.execute("INSERT OR IGNORE INTO subtasks (project_id, name) VALUES (?, ?)",
                         (project_id, letter))
            subtask_id = conn.execute(
                "SELECT id FROM subtasks WHERE project_id = ? AND name = ?",
                (project_id, letter)).fetchone()[0]
            conn.execute(f"UPDATE {table} SET subtask_id = ? WHERE project_id = ? AND category = ?",
                         (subtask_id, project_id, letter))


def _add_paid_column(conn: sqlite3.Connection) -> None:
    """Whether a project's time counts in the project totals as paid work. Projects
    that already existed start paid if they count as work, so Break is unpaid."""
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(projects)")}
    if "is_paid" not in columns:
        conn.execute("ALTER TABLE projects ADD COLUMN is_paid INTEGER NOT NULL DEFAULT 1")
        conn.execute("UPDATE projects SET is_paid = counts_as_work")


def _add_full_day_column(conn: sqlite3.Connection) -> None:
    """A day marked with the briefcase (work travel, a works do) counts as at least a
    full day, so long travel never leaves Patrick owing time."""
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(days)")}
    if "full_day" not in columns:
        conn.execute("ALTER TABLE days ADD COLUMN full_day INTEGER NOT NULL DEFAULT 0")


def _move_holidays_to_leave(conn: sqlite3.Connection) -> None:
    """Days marked with the sun before the leave page existed become full-day
    holidays, one booking each, booked on the day with no bonus. Runs once; the
    days table's is_holiday column is no longer read."""
    if conn.execute("SELECT 1 FROM settings WHERE key = 'leave_moved'").fetchone():
        return
    for (date_str,) in conn.execute(
            "SELECT date FROM days WHERE is_holiday = 1 ORDER BY date").fetchall():
        if conn.execute("SELECT 1 FROM leave_days WHERE date = ?", (date_str,)).fetchone():
            continue
        cur = conn.execute("INSERT INTO leave_bookings (booked_on, bonus) VALUES (?, 0)",
                           (date_str,))
        conn.execute("INSERT INTO leave_days (date, kind, booking_id) VALUES (?, 'holiday', ?)",
                     (date_str, cur.lastrowid))
    conn.execute("INSERT INTO settings (key, value) VALUES ('leave_moved', '1')")


def _seed_settings(conn: sqlite3.Connection) -> None:
    defaults = {
        "working_days": "1,2,3,4",   # Mon=1 … Thu=4
        "wfh_days": "1,2,4",         # Mon, Tue, Thu at home; Wed commute
        "target_minutes": "480",
        "lunch_minutes": "60",
        "commute_minutes": "60",
        "day_floor": "05:00",        # power-on events before this are ignored
        "leave_renewal": "01-01",    # MM-DD the leave year starts
        "leave_entitlement": "25",   # days a year, before bonus days
        "leave_bonus_limit": "4",    # most bonus days a year for booking ahead
    }
    for key, value in defaults.items():
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )


def _seed_builtin_projects(conn: sqlite3.Connection) -> None:
    builtins = [
        # code, name, color, counts_as_work, sort_order
        ("OW",   "Other Way","#4A90D9", 1, 1002),
    ]
    for code, name, color, caw, order in builtins:
        conn.execute(
            """INSERT OR IGNORE INTO projects
               (code, name, color, sort_order, is_builtin, counts_as_work)
               VALUES (?, ?, ?, ?, 1, ?)""",
            (code, name, color, order, caw),
        )
