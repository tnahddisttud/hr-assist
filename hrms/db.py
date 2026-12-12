from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator, Optional, Union

DEFAULT_DB_PATH = Path("data") / "hr_assist.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS employees (
    emp_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    manager_id TEXT REFERENCES employees(emp_id),
    email TEXT
);

CREATE TABLE IF NOT EXISTS leave_balances (
    emp_id TEXT PRIMARY KEY REFERENCES employees(emp_id) ON DELETE CASCADE,
    balance INTEGER NOT NULL DEFAULT 20 CHECK (balance >= 0)
);

CREATE TABLE IF NOT EXISTS leave_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id TEXT NOT NULL REFERENCES employees(emp_id) ON DELETE CASCADE,
    leave_date TEXT NOT NULL,
    request_id INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS meetings (
    meeting_id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id TEXT NOT NULL REFERENCES employees(emp_id) ON DELETE CASCADE,
    meeting_dt TEXT NOT NULL,
    topic TEXT NOT NULL,
    location TEXT,
    attendees TEXT
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    emp_id TEXT NOT NULL REFERENCES employees(emp_id) ON DELETE CASCADE,
    item TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_leave_history_emp_id ON leave_history(emp_id);
CREATE INDEX IF NOT EXISTS idx_meetings_emp_dt ON meetings(emp_id, meeting_dt);
CREATE INDEX IF NOT EXISTS idx_tickets_emp_status ON tickets(emp_id, status);
"""


def resolve_db_path(db_path: Optional[Union[str, Path]] = None) -> Union[str, Path]:
    """Return the configured database path or the default relative SQLite path."""
    return DEFAULT_DB_PATH if db_path is None else db_path


def get_connection(db_path: Optional[Union[str, Path]] = None) -> sqlite3.Connection:
    """Open a SQLite connection with row factory and foreign keys enabled."""
    target = resolve_db_path(db_path)
    if str(target) != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Optional[Union[str, Path]] = None) -> Iterator[sqlite3.Connection]:
    """Provide a transactional SQLite connection context manager."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Union[str, Path]] = None) -> None:
    """Create the HRMS SQLite tables and indexes if they do not exist."""
    with db_session(db_path) as conn:
        conn.executescript(_SCHEMA_SQL)


def reset_db(db_path: Optional[Union[str, Path]] = None) -> None:
    """Ensure tables exist and clear all records in foreign-key-safe order."""
    init_db(db_path)
    with db_session(db_path) as conn:
        for table in ("leave_history", "leave_balances", "meetings", "tickets", "employees"):
            conn.execute(f"DELETE FROM {table};")
        seq_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sqlite_sequence';"
        ).fetchone()
        if seq_exists:
            conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('leave_history', 'meetings');"
            )


def employee_exists(conn: sqlite3.Connection, emp_id: str) -> bool:
    """Return True if an employee with the given ID exists."""
    row = conn.execute("SELECT 1 FROM employees WHERE emp_id = ?;", (emp_id,)).fetchone()
    return row is not None
