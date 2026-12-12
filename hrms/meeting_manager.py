import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from hrms.db import db_session, employee_exists, init_db, resolve_db_path
from hrms.schemas import MeetingCancelRequest, MeetingCreate


class MeetingManager:
    """SQLite-backed manager for scheduling, listing, and canceling meetings."""

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        self.db_path = resolve_db_path(db_path)
        init_db(self.db_path)

    def schedule_meeting(self, req: MeetingCreate) -> str:
        """Schedule a meeting for an employee if no conflict exists at that time."""
        dt_str = req.meeting_dt.isoformat()
        emp_id = req.emp_id
        with db_session(self.db_path) as conn:
            if not employee_exists(conn, emp_id):
                raise ValueError(f"Employee ID '{emp_id}' not found.")
            conflict = conn.execute(
                """
                SELECT 1
                FROM meetings
                WHERE emp_id = ? AND meeting_dt = ?;
                """,
                (emp_id, dt_str),
            ).fetchone()
            if conflict is not None:
                raise ValueError(f"Conflict: {emp_id} already has a meeting at {dt_str}.")
            conn.execute(
                """
                INSERT INTO meetings (emp_id, meeting_dt, topic)
                VALUES (?, ?, ?);
                """,
                (emp_id, dt_str, req.topic),
            )
        return f"Meeting scheduled for {emp_id} on {dt_str} about '{req.topic}'."

    def get_meetings(self, employee_id: str) -> List[Dict[str, Any]]:
        """Return all scheduled meetings for an employee sorted chronologically."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT meeting_id, emp_id, meeting_dt, topic, location, attendees
                FROM meetings
                WHERE emp_id = ?
                ORDER BY meeting_dt ASC, meeting_id ASC;
                """,
                (employee_id,),
            ).fetchall()
        return [
            {
                "meeting_id": row["meeting_id"],
                "emp_id": row["emp_id"],
                "date": row["meeting_dt"],
                "topic": row["topic"],
                "location": row["location"],
                "attendees": json.loads(row["attendees"]) if row["attendees"] else [],
            }
            for row in rows
        ]

    def cancel_meeting(self, req: MeetingCancelRequest) -> str:
        """Cancel a scheduled meeting matching employee, datetime, and optional topic."""
        emp_id = req.emp_id
        dt_str = req.meeting_dt.isoformat()
        with db_session(self.db_path) as conn:
            if req.topic is not None:
                cursor = conn.execute(
                    """
                    DELETE FROM meetings
                    WHERE emp_id = ? AND meeting_dt = ? AND topic = ?;
                    """,
                    (emp_id, dt_str, req.topic),
                )
            else:
                cursor = conn.execute(
                    """
                    DELETE FROM meetings
                    WHERE emp_id = ? AND meeting_dt = ?;
                    """,
                    (emp_id, dt_str),
                )
        if cursor.rowcount == 0:
            raise ValueError("No matching meeting to cancel.")
        topic_suffix = f" about {req.topic}" if req.topic else ""
        return f"Canceled meeting for {emp_id} on {dt_str}{topic_suffix}."
