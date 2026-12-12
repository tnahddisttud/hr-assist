import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import random
from typing import Any, Dict, Optional, Union

from hrms.db import db_session, init_db, reset_db, resolve_db_path


def seed_database(
    db_path: Optional[Union[str, Path]] = None,
    reset: bool = False,
) -> Dict[str, Any]:
    """
    Initialize the SQLite schema and populate dummy HRMS data.

    Skips seeding if the database already contains employees unless reset=True.
    """
    target_path = resolve_db_path(db_path)
    init_db(target_path)

    with db_session(target_path) as conn:
        existing_employees = conn.execute(
            "SELECT COUNT(*) AS cnt FROM employees;"
        ).fetchone()["cnt"]
        if existing_employees > 0 and not reset:
            leave_records = conn.execute(
                "SELECT COUNT(*) AS cnt FROM leave_history;"
            ).fetchone()["cnt"]
            meetings = conn.execute(
                "SELECT COUNT(*) AS cnt FROM meetings;"
            ).fetchone()["cnt"]
            tickets = conn.execute(
                "SELECT COUNT(*) AS cnt FROM tickets;"
            ).fetchone()["cnt"]
            return {
                "seeded": False,
                "employees": existing_employees,
                "leave_records": leave_records,
                "meetings": meetings,
                "tickets": tickets,
            }

    if reset:
        reset_db(target_path)

    employees_data = [
        # Leadership
        {"emp_id": "E001", "name": "Sarah Johnson", "manager_id": None, "email": "sarah.johnson@atliq.com"},
        {"emp_id": "E002", "name": "Michael Chen", "manager_id": None, "email": "michael.chen@atliq.com"},
        # Engineering team under Sarah
        {"emp_id": "E003", "name": "David Wilson", "manager_id": "E001", "email": "david.wilson@atliq.com"},
        {"emp_id": "E004", "name": "Tony Sharma", "manager_id": "E003", "email": "tony.sharma@atliq.com"},
        {"emp_id": "E005", "name": "James Rodriguez", "manager_id": "E003", "email": "james.rodriguez@atliq.com"},
        # Product team under Michael
        {"emp_id": "E006", "name": "Emily Kim", "manager_id": "E002", "email": "emily.kim@atliq.com"},
        {"emp_id": "E007", "name": "Carlos Mendez", "manager_id": "E006", "email": "carlos.mendez@atliq.com"},
        {"emp_id": "E008", "name": "Lisa Wong", "manager_id": "E006", "email": "lisa.wong@atliq.com"},
    ]

    current_date = date.today()
    request_id_counter = 1
    leave_balances_rows = []
    leave_history_rows = []

    for employee in employees_data:
        emp_id = employee["emp_id"]
        leave_balances_rows.append((emp_id, random.randint(5, 20)))

        num_leaves = random.randint(1, 5)
        for _ in range(num_leaves):
            days_ago = random.randint(1, 90)
            leave_date = current_date - timedelta(days=days_ago)
            leave_history_rows.append((emp_id, leave_date.isoformat(), request_id_counter))

            if random.random() > 0.7:
                for offset in range(1, random.randint(2, 5)):
                    consecutive_date = leave_date + timedelta(days=offset)
                    leave_history_rows.append(
                        (emp_id, consecutive_date.isoformat(), request_id_counter)
                    )

            request_id_counter += 1

    meeting_types = ["Team Sync", "Project Review", "Client Meeting", "1:1", "Planning"]
    meeting_locations = ["Conference Room A", "Conference Room B", "Zoom", "MS Teams", "Cafeteria"]
    meeting_rows = []

    for employee in employees_data:
        emp_id = employee["emp_id"]
        num_meetings = random.randint(2, 6)
        seen_slots = set()
        potential_attendees = [e["emp_id"] for e in employees_data if e["emp_id"] != emp_id]

        while len(seen_slots) < num_meetings:
            meeting_date = current_date + timedelta(days=random.randint(0, 10))
            meeting_hour = random.randint(9, 16)
            meeting_dt = datetime.combine(meeting_date, time(meeting_hour, 0)).isoformat()
            if meeting_dt in seen_slots:
                continue
            seen_slots.add(meeting_dt)

            num_attendees = min(random.randint(1, 3), len(potential_attendees))
            attendees = random.sample(potential_attendees, num_attendees)
            meeting_rows.append(
                (
                    emp_id,
                    meeting_dt,
                    random.choice(meeting_types),
                    random.choice(meeting_locations),
                    json.dumps(attendees),
                )
            )

    ticket_items = ["Laptop", "Monitor", "Keyboard", "Mouse", "Headset", "Office Chair", "Software License"]
    ticket_reasons = [
        "New hire setup",
        "Replacement for broken item",
        "Upgrade request",
        "Project requirement",
        "Ergonomic needs",
    ]
    num_tickets = random.randint(8, 15)
    now = datetime.now(timezone.utc).isoformat()
    ticket_rows = []

    for idx in range(1, num_tickets + 1):
        employee = random.choice(employees_data)
        ticket_rows.append(
            (
                f"T{idx:04d}",
                employee["emp_id"],
                random.choice(ticket_items),
                random.choice(ticket_reasons),
                random.choice(["Open", "In Progress", "Closed"]),
                now,
                now,
            )
        )

    with db_session(target_path) as conn:
        conn.executemany(
            """
            INSERT INTO employees (emp_id, name, manager_id, email)
            VALUES (:emp_id, :name, :manager_id, :email);
            """,
            employees_data,
        )
        conn.executemany(
            "INSERT INTO leave_balances (emp_id, balance) VALUES (?, ?);",
            leave_balances_rows,
        )
        conn.executemany(
            "INSERT INTO leave_history (emp_id, leave_date, request_id) VALUES (?, ?, ?);",
            leave_history_rows,
        )
        conn.executemany(
            """
            INSERT INTO meetings (emp_id, meeting_dt, topic, location, attendees)
            VALUES (?, ?, ?, ?, ?);
            """,
            meeting_rows,
        )
        conn.executemany(
            """
            INSERT INTO tickets (ticket_id, emp_id, item, reason, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            ticket_rows,
        )

    return {
        "seeded": True,
        "employees": len(employees_data),
        "leave_records": len(leave_history_rows),
        "meetings": len(meeting_rows),
        "tickets": len(ticket_rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Initialize and seed the HR-Assist SQLite database."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Wipe existing database records and re-seed with fresh dummy data.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Optional SQLite database path (defaults to data/hr_assist.db).",
    )
    args = parser.parse_args()

    result = seed_database(db_path=args.db_path, reset=args.reset)
    if not result["seeded"]:
        print(
            f"Database already seeded ({result['employees']} employees, "
            f"{result['leave_records']} leave records, {result['meetings']} meetings, "
            f"{result['tickets']} tickets). Pass --reset to re-seed."
        )
        return

    print(f"Seeded {result['employees']} employees")
    print(f"Seeded {result['leave_records']} leave records")
    print(f"Seeded {result['meetings']} meetings")
    print(f"Seeded {result['tickets']} tickets")


if __name__ == "__main__":
    main()
