from datetime import date
from pathlib import Path
from typing import Optional, Union

from hrms.db import db_session, employee_exists, init_db, resolve_db_path
from hrms.schemas import LeaveApplyRequest


class LeaveManager:
    """SQLite-backed manager for employee leave balances and history."""

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        self.db_path = resolve_db_path(db_path)
        init_db(self.db_path)

    def get_leave_balance(self, employee_id: str) -> str:
        """Return remaining leave days for an employee."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT balance FROM leave_balances WHERE emp_id = ?;",
                (employee_id,),
            ).fetchone()
        if row is None:
            return "Employee ID not found."
        return f"{employee_id} has {row['balance']} leave days remaining."

    def apply_leave(self, req: LeaveApplyRequest) -> str:
        """Deduct leave balance and record leave dates for an employee."""
        employee_id = req.emp_id
        requested = len(req.leave_dates)
        if requested == 0:
            return "No leave dates provided."

        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT balance FROM leave_balances WHERE emp_id = ?;",
                (employee_id,),
            ).fetchone()
            if row is None:
                return "Employee ID not found."

            available = row["balance"]
            if available < requested:
                return (
                    f"Insufficient leave balance: requested {requested}, "
                    f"available {available}."
                )

            new_balance = available - requested
            conn.execute(
                "UPDATE leave_balances SET balance = ? WHERE emp_id = ?;",
                (new_balance, employee_id),
            )
            next_req_row = conn.execute(
                "SELECT COALESCE(MAX(request_id), 0) + 1 AS next_req_id FROM leave_history;"
            ).fetchone()
            request_id = next_req_row["next_req_id"]

            conn.executemany(
                """
                INSERT INTO leave_history (emp_id, leave_date, request_id)
                VALUES (?, ?, ?);
                """,
                [(employee_id, d.isoformat(), request_id) for d in req.leave_dates],
            )

        return (
            f"Leave applied for {requested} day(s). Remaining balance: {new_balance}"
        )

    def get_leave_history(self, employee_id: str) -> str:
        """Return formatted leave history dates for an employee."""
        with db_session(self.db_path) as conn:
            if not employee_exists(conn, employee_id):
                return "Employee ID not found."
            rows = conn.execute(
                """
                SELECT leave_date
                FROM leave_history
                WHERE emp_id = ?
                ORDER BY leave_date ASC, history_id ASC;
                """,
                (employee_id,),
            ).fetchall()

        if not rows:
            return f"No leave history found for {employee_id}."
        dates = [date.fromisoformat(row["leave_date"]).strftime("%B %d, %Y") for row in rows]
        return f"Leave history for {employee_id}: {', '.join(dates)}."
