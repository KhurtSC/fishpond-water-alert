import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch

from db import (
    execute,
    fetch_all,
    fetch_one,
    get_limits,
    init_db,
    save_pipeline_run,
    save_readings,
)
from pipeline.process import DEFAULT_LIMITS
from scripts.seed import PASSWORDS, count_rows, seed, seed_if_empty
from tests.base import AppTestCase


class TestDatabase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.record = {
            "pond_id": self.pond_id,
            "recorded_at": datetime(2026, 12, 10, 8, 0),
            "ph": 7.5,
            "dissolved_oxygen": 2.0,
            "temperature": 29.0,
            "salinity": 15.0,
            "alerts": ["Low dissolved oxygen"],
        }

    def test_save_reading_with_alert(self):
        result = save_readings([self.record])
        self.assertEqual(len(result["saved"]), 1)
        alert = fetch_one("SELECT * FROM alerts")
        self.assertEqual(alert["reading_id"], result["saved"][0])
        self.assertEqual(alert["status"], "open")

    def test_save_nothing(self):
        self.assertEqual(save_readings([]), {"saved": [], "skipped": []})

    def test_bad_records_are_skipped(self):
        unknown_pond = {**self.record, "pond_id": 999}
        result = save_readings([self.record, self.record, unknown_pond])
        self.assertEqual(len(result["saved"]), 1)
        reasons = [reason for _, reason in result["skipped"]]
        self.assertIn("already has a reading", reasons[0])
        self.assertIn("999 does not exist", reasons[1])

    def test_failure_saves_nothing(self):
        broken = {**self.record, "recorded_at": datetime(2026, 12, 11, 8, 0)}
        del broken["alerts"]
        with self.assertRaises(KeyError):
            save_readings([self.record, broken])
        self.assertEqual(count_rows("readings"), 0)

    def test_limits_start_with_the_defaults(self):
        self.assertEqual(get_limits(), DEFAULT_LIMITS)

    def test_restart_keeps_edited_limits(self):
        execute("UPDATE limits SET max_value = 9 WHERE measure = 'ph'")
        init_db()
        self.assertEqual(get_limits()["ph"], (6.5, 9))

    def test_save_pipeline_run(self):
        log = {"run_at": "2026-12-10T08:00:00", "stages": [], "rejected": ["a", "b"]}
        run_id = save_pipeline_run(log)
        row = fetch_one("SELECT * FROM pipeline_runs WHERE id = ?", (run_id,))
        self.assertEqual(row["rejected_count"], 2)

    def test_unknown_role_is_refused(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_user("someone", "admin")


class TestSeed(AppTestCase):
    TABLES = ("users", "ponds", "readings", "alerts", "pipeline_runs", "limits")

    def setUp(self):
        super().setUp()
        # Seeding is meant for an empty database.
        execute("DELETE FROM users")
        execute("DELETE FROM ponds")

    def count_all(self):
        return {table: count_rows(table) for table in self.TABLES}

    def test_enough_records(self):
        seed()
        for table in ("ponds", "readings", "alerts", "pipeline_runs"):
            with self.subTest(table=table):
                self.assertGreaterEqual(count_rows(table), 20)
        rows = fetch_all("SELECT role, COUNT(*) AS total FROM users GROUP BY role")
        totals = {row["role"]: row["total"] for row in rows}
        self.assertEqual(totals, {"operator": 20, "caretaker": 20})

    def test_running_twice_adds_nothing(self):
        seed()
        before = self.count_all()
        seed()
        self.assertEqual(self.count_all(), before)

    def test_documented_logins_work(self):
        seed()
        for role, password in PASSWORDS.items():
            with self.subTest(role=role):
                form = {"username": f"{role}1", "password": password}
                response = self.visitor.post("/login", data=form)
                self.assertEqual(response.status_code, 302)

    def test_interrupted_seed_is_finished_later(self):
        with patch("scripts.seed.add_users", side_effect=OSError):
            with self.assertRaises(OSError):
                seed()
        seed_if_empty()
        self.assertEqual(count_rows("users"), 40)
        self.assertEqual(count_rows("readings"), 60)

    def test_start_does_not_seed_when_there_are_users(self):
        self.add_user("boss", "operator")
        seed_if_empty()
        self.assertEqual(count_rows("users"), 1)


if __name__ == "__main__":
    unittest.main()
