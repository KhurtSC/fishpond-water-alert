import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from db import execute, fetch_all, init_db, save_readings
from pipeline.run import main, run_pipeline


class TestRunWithDatabase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        # A throwaway database, so the real one is never touched.
        path = str(Path(self.folder) / "test.db")
        patcher = patch.dict(os.environ, {"DATABASE_PATH": path})
        patcher.start()
        self.addCleanup(patcher.stop)
        init_db()
        for number in range(1, 5):
            execute(
                "INSERT INTO ponds VALUES (?, ?, ?, ?)",
                (number, f"Pond {number}", "Test", "Tilapia"),
            )

    def run_sample(self):
        return run_pipeline("data/raw", self.folder, save=save_readings)

    def test_second_run_adds_nothing_twice(self):
        self.run_sample()
        self.run_sample()
        self.assertEqual(len(fetch_all("SELECT * FROM readings")), 22)

    def test_unknown_pond_gets_a_reason(self):
        execute("DELETE FROM ponds WHERE id = 4")
        log = self.run_sample()
        self.assertIn("pond 4 does not exist", log["rejected"])

    def test_edited_limits_are_used(self):
        reading = {
            "pond_id": "1",
            "recorded_at": "2026-12-10 06:00",
            "ph": "7.2",
            "dissolved_oxygen": "6",
            "temperature": "29",
            "salinity": "15",
        }
        limits = {"ph": (7.5, 8.5)}
        run_pipeline([reading], self.folder, limits=limits, save=save_readings)
        self.assertEqual(len(fetch_all("SELECT * FROM alerts")), 1)

    def test_terminal_run_is_saved(self):
        execute("UPDATE limits SET min_value = 7.5 WHERE measure = 'ph'")
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen):
            main(self.folder)
        runs = fetch_all("SELECT * FROM pipeline_runs")
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["rejected_count"], 3)
        self.assertIn("Pond 1 at 2026-12-01 06:00 is a duplicate", screen.getvalue())
        # It used the edited limit, because the normal minimum is 6.5.
        low_ph = "SELECT * FROM alerts WHERE message LIKE 'Low pH%(minimum 7.5)'"
        self.assertGreater(len(fetch_all(low_ph)), 0)


if __name__ == "__main__":
    unittest.main()
