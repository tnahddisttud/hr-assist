from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Dict, List, Optional, Union

from hrms.db import db_session, employee_exists, init_db, resolve_db_path
from hrms.schemas import TicketCreate, TicketStatusUpdate


class TicketManager:
    """SQLite-backed manager for employee IT/equipment tickets."""

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        self.db_path = resolve_db_path(db_path)
        init_db(self.db_path)

    def _get_next_ticket_id(self, conn: sqlite3.Connection) -> str:
        rows = conn.execute("SELECT ticket_id FROM tickets;").fetchall()
        numeric_ids = []
        for row in rows:
            tid = row["ticket_id"]
            if tid.startswith("T") and tid[1:].isdigit():
                numeric_ids.append(int(tid[1:]))
            elif tid.isdigit():
                numeric_ids.append(int(tid))
        next_num = max(numeric_ids, default=0) + 1
        return f"T{next_num:04d}"

    def create_ticket(self, req: TicketCreate) -> str:
        """Create a new ticket for an employee and return a confirmation message."""
        now = datetime.now(timezone.utc).isoformat()
        with db_session(self.db_path) as conn:
            if not employee_exists(conn, req.emp_id):
                raise ValueError(f"Employee ID '{req.emp_id}' not found.")
            ticket_id = self._get_next_ticket_id(conn)
            conn.execute(
                """
                INSERT INTO tickets (ticket_id, emp_id, item, reason, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'Open', ?, ?);
                """,
                (ticket_id, req.emp_id, req.item, req.reason, now, now),
            )
        return f"Ticket {ticket_id} created for {req.emp_id}."

    def update_ticket_status(self, req: TicketStatusUpdate, ticket_id: str) -> str:
        """Update the status of an existing ticket."""
        now = datetime.now(timezone.utc).isoformat()
        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                """
                UPDATE tickets
                SET status = ?, updated_at = ?
                WHERE ticket_id = ?;
                """,
                (req.status, now, ticket_id),
            )
        if cursor.rowcount == 0:
            raise ValueError(f"Ticket '{ticket_id}' not found.")
        return f"Ticket {ticket_id} status updated to {req.status}."

    def list_tickets(
        self,
        employee_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """List tickets filtered optionally by employee ID and/or status."""
        query = (
            "SELECT ticket_id, emp_id, item, reason, status, created_at, updated_at "
            "FROM tickets WHERE 1=1"
        )
        params: List[str] = []
        if employee_id:
            query += " AND emp_id = ?"
            params.append(employee_id)
        if status:
            query += " AND LOWER(status) = LOWER(?)"
            params.append(status)
        query += " ORDER BY ticket_id ASC;"

        with db_session(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
