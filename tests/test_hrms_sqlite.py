import ast
from datetime import date, datetime, timedelta
from pathlib import Path
import tempfile
import unittest

from hrms import (
    EmployeeCreate,
    EmployeeManager,
    LeaveApplyRequest,
    LeaveManager,
    MeetingCancelRequest,
    MeetingCreate,
    MeetingManager,
    TicketCreate,
    TicketManager,
    TicketStatusUpdate,
)
from utils import seed_database


class TestHrmsSqlite(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "test_hr_assist.db"

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_seed_idempotency_and_reset(self) -> None:
        first = seed_database(db_path=self.db_path)
        self.assertTrue(first["seeded"])
        self.assertEqual(first["employees"], 8)
        self.assertGreaterEqual(first["leave_records"], 8)
        self.assertGreaterEqual(first["meetings"], 16)
        self.assertGreaterEqual(first["tickets"], 8)

        em = EmployeeManager(db_path=self.db_path)
        new_id = em.get_next_emp_id()
        self.assertEqual(new_id, "E009")
        em.add_employee(EmployeeCreate(emp_id=new_id, name="Alice Test", manager_id="E001", email="alice@atliq.com"))

        second = seed_database(db_path=self.db_path, reset=False)
        self.assertFalse(second["seeded"])
        self.assertEqual(second["employees"], 9)

        reset_res = seed_database(db_path=self.db_path, reset=True)
        self.assertTrue(reset_res["seeded"])
        self.assertEqual(reset_res["employees"], 8)

    def test_employee_manager_persistence(self) -> None:
        seed_database(db_path=self.db_path)
        em = EmployeeManager(db_path=self.db_path)

        self.assertEqual(em.get_manager("E001"), "No manager assigned.")
        self.assertEqual(em.get_manager("E003"), "E001: Sarah Johnson")
        self.assertEqual(em.get_direct_reports("E003"), ["E004", "E005"])

        matches = em.search_employee_by_name("Tony Sharma")
        self.assertEqual(matches[0], "E004")

        next_id = em.get_next_emp_id()
        em.add_employee(EmployeeCreate(emp_id=next_id, name="Nina Patel", manager_id="E003", email="nina@atliq.com"))

        em_reloaded = EmployeeManager(db_path=self.db_path)
        details = em_reloaded.get_employee_details(next_id)
        self.assertEqual(details["name"], "Nina Patel")
        self.assertEqual(details["manager_id"], "E003")

        with self.assertRaises(ValueError):
            em_reloaded.add_employee(EmployeeCreate(emp_id=next_id, name="Dup", manager_id=None, email=None))
        with self.assertRaises(ValueError):
            em_reloaded.add_employee(EmployeeCreate(emp_id="E999", name="Bad Mgr", manager_id="E888", email=None))

    def test_leave_manager_persistence(self) -> None:
        seed_database(db_path=self.db_path)
        em = EmployeeManager(db_path=self.db_path)
        em.add_employee(EmployeeCreate(emp_id="E009", name="New Hire", manager_id="E001", email="new@atliq.com"))

        lm = LeaveManager(db_path=self.db_path)
        self.assertEqual(lm.get_leave_balance("E009"), "E009 has 20 leave days remaining.")
        self.assertEqual(lm.get_leave_balance("E999"), "Employee ID not found.")
        self.assertEqual(lm.get_leave_history("E009"), "No leave history found for E009.")

        d1 = date.today() + timedelta(days=5)
        d2 = date.today() + timedelta(days=6)
        msg = lm.apply_leave(LeaveApplyRequest(emp_id="E009", leave_dates=[d1, d2]))
        self.assertIn("Leave applied for 2 day(s). Remaining balance: 18", msg)

        lm_reloaded = LeaveManager(db_path=self.db_path)
        self.assertEqual(lm_reloaded.get_leave_balance("E009"), "E009 has 18 leave days remaining.")
        history = lm_reloaded.get_leave_history("E009")
        self.assertIn(d1.strftime("%B %d, %Y"), history)
        self.assertIn(d2.strftime("%B %d, %Y"), history)

        too_many = [date.today() + timedelta(days=i) for i in range(1, 25)]
        insufficient = lm_reloaded.apply_leave(LeaveApplyRequest(emp_id="E009", leave_dates=too_many))
        self.assertIn("Insufficient leave balance", insufficient)

    def test_meeting_manager_persistence(self) -> None:
        seed_database(db_path=self.db_path)
        mm = MeetingManager(db_path=self.db_path)
        dt = datetime(2027, 1, 15, 14, 30)

        msg = mm.schedule_meeting(MeetingCreate(emp_id="E004", meeting_dt=dt, topic="SQLite Migration"))
        self.assertIn("Meeting scheduled for E004", msg)

        with self.assertRaises(ValueError):
            mm.schedule_meeting(MeetingCreate(emp_id="E004", meeting_dt=dt, topic="Conflict"))

        mm_reloaded = MeetingManager(db_path=self.db_path)
        meetings = mm_reloaded.get_meetings("E004")
        self.assertTrue(any(m["topic"] == "SQLite Migration" and m["date"] == dt.isoformat() for m in meetings))

        cancel_msg = mm_reloaded.cancel_meeting(
            MeetingCancelRequest(emp_id="E004", meeting_dt=dt, topic="SQLite Migration")
        )
        self.assertIn("Canceled meeting for E004", cancel_msg)

        with self.assertRaises(ValueError):
            mm_reloaded.cancel_meeting(MeetingCancelRequest(emp_id="E004", meeting_dt=dt, topic="SQLite Migration"))

    def test_ticket_manager_persistence(self) -> None:
        seed_res = seed_database(db_path=self.db_path)
        expected_next = f"T{seed_res['tickets'] + 1:04d}"

        tm = TicketManager(db_path=self.db_path)
        created = tm.create_ticket(TicketCreate(emp_id="E004", item="Monitor", reason="Dual setup"))
        self.assertEqual(created, f"Ticket {expected_next} created for E004.")

        tm_reloaded = TicketManager(db_path=self.db_path)
        updated = tm_reloaded.update_ticket_status(TicketStatusUpdate(status="In Progress"), expected_next)
        self.assertEqual(updated, f"Ticket {expected_next} status updated to In Progress.")

        tickets = tm_reloaded.list_tickets(employee_id="E004", status="in progress")
        self.assertTrue(any(t["ticket_id"] == expected_next and t["item"] == "Monitor" for t in tickets))

        with self.assertRaises(ValueError):
            tm_reloaded.update_ticket_status(TicketStatusUpdate(status="Closed"), "T9999")

    def test_server_has_no_seeding(self) -> None:
        server_source = Path("server.py").read_text(encoding="utf-8")
        ast.parse(server_source)
        self.assertNotIn("seed_services", server_source)
        self.assertNotIn("seed_database", server_source)
        self.assertNotIn("utils", server_source)


if __name__ == "__main__":
    unittest.main()

