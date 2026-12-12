from difflib import get_close_matches
from pathlib import Path
from typing import Dict, List, Optional, Union

from hrms.db import db_session, employee_exists, init_db, resolve_db_path
from hrms.schemas import EmployeeCreate


class EmployeeManager:
    """SQLite-backed manager for employee records and reporting hierarchy."""

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        self.db_path = resolve_db_path(db_path)
        init_db(self.db_path)

    def get_next_emp_id(self) -> str:
        """Generate the next employee ID based on existing IDs."""
        with db_session(self.db_path) as conn:
            rows = conn.execute("SELECT emp_id FROM employees;").fetchall()
        numeric_ids = [
            int(row["emp_id"][1:])
            for row in rows
            if row["emp_id"].startswith("E") and row["emp_id"][1:].isdigit()
        ]
        next_num = max(numeric_ids, default=0) + 1
        return f"E{next_num:03d}"

    def add_employee(self, emp: EmployeeCreate) -> None:
        """Add a new employee and initialize their default leave balance."""
        with db_session(self.db_path) as conn:
            if employee_exists(conn, emp.emp_id):
                raise ValueError(f"Employee ID '{emp.emp_id}' already exists.")
            if emp.manager_id and not employee_exists(conn, emp.manager_id):
                raise ValueError(f"Manager ID '{emp.manager_id}' does not exist.")
            conn.execute(
                """
                INSERT INTO employees (emp_id, name, manager_id, email)
                VALUES (?, ?, ?, ?);
                """,
                (emp.emp_id, emp.name, emp.manager_id, emp.email),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO leave_balances (emp_id, balance)
                VALUES (?, 20);
                """,
                (emp.emp_id,),
            )

    def get_manager(self, emp_id: str) -> str:
        """Return manager's ID and name, or a message if none."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT e.emp_id, e.manager_id, m.name AS manager_name
                FROM employees e
                LEFT JOIN employees m ON e.manager_id = m.emp_id
                WHERE e.emp_id = ?;
                """,
                (emp_id,),
            ).fetchone()
        if row is None:
            raise ValueError(f"Employee ID '{emp_id}' not found.")
        if not row["manager_id"]:
            return "No manager assigned."
        return f"{row['manager_id']}: {row['manager_name']}"

    def search_employee_by_name(
        self, name_query: str, n: int = 5, cutoff: float = 0.6
    ) -> List[str]:
        """Search employees by fuzzy name match and return matching IDs."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT emp_id, name FROM employees ORDER BY emp_id ASC;"
            ).fetchall()
        name_to_ids: Dict[str, List[str]] = {}
        for row in rows:
            name_to_ids.setdefault(row["name"], []).append(row["emp_id"])
        matches = get_close_matches(name_query, list(name_to_ids.keys()), n=n, cutoff=cutoff)
        results: List[str] = []
        for match in matches:
            results.extend(name_to_ids[match])
        return results

    def get_employee_details(self, emp_id: str) -> Dict[str, Optional[str]]:
        """Return employee record fields for the given employee ID."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT emp_id, name, manager_id, email
                FROM employees
                WHERE emp_id = ?;
                """,
                (emp_id,),
            ).fetchone()
        if row is None:
            raise ValueError(f"Employee ID '{emp_id}' not found.")
        return dict(row)

    def get_direct_reports(self, manager_id: str) -> List[str]:
        """Return employee IDs that report directly to the given manager."""
        with db_session(self.db_path) as conn:
            if not employee_exists(conn, manager_id):
                raise ValueError(f"Manager ID '{manager_id}' not found.")
            rows = conn.execute(
                """
                SELECT emp_id
                FROM employees
                WHERE manager_id = ?
                ORDER BY emp_id ASC;
                """,
                (manager_id,),
            ).fetchall()
        return [row["emp_id"] for row in rows]
