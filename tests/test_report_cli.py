"""Tests for the report functions and the command-line tool."""

import contextlib
import io
from datetime import date
from unittest.mock import patch

from db import execute
from models.exceptions import ValidationError
from reports import COLUMNS, get_daily_report, parse_day, report_to_csv
from scripts import report_cli
from tests.base import AppTestCase


class TestReports(AppTestCase):
    def add_reading(self, when, oxygen=5.0):
        return execute(
            "INSERT INTO readings (pond_id, recorded_at, ph, dissolved_oxygen,"
            " temperature, salinity) VALUES (?, ?, 7.5, ?, 28, 15)",
            (self.pond_id, when, oxygen),
        )

    def test_parse_day(self):
        self.assertEqual(parse_day("2026-12-10"), date(2026, 12, 10))
        self.assertEqual(parse_day("  2026-12-10 "), date(2026, 12, 10))
        self.assertEqual(parse_day(""), date.today())
        self.assertEqual(parse_day(None), date.today())

    def test_parse_day_rejects_bad_text(self):
        for text in ("tomorrow", "2026-13-40", "10/12/2026", "2026-12-1x"):
            with self.assertRaises(ValidationError, msg=text):
                parse_day(text)

    def test_report_only_has_that_day(self):
        self.add_reading("2026-12-09 23:59:59")
        self.add_reading("2026-12-10 00:00:00")
        self.add_reading("2026-12-10 23:59:59")
        self.add_reading("2026-12-11 00:00:00")
        rows = get_daily_report(date(2026, 12, 10))
        self.assertEqual([r["recorded_at"][11:] for r in rows], ["00:00:00", "23:59:59"])

    def test_report_joins_alert_messages(self):
        reading_id = self.add_reading("2026-12-10 09:00:00", oxygen=2)
        execute("INSERT INTO alerts (reading_id, message) VALUES (?, 'Low oxygen')", (reading_id,))
        execute("INSERT INTO alerts (reading_id, message) VALUES (?, 'High salinity')", (reading_id,))
        row = get_daily_report(date(2026, 12, 10))[0]
        self.assertEqual(row["alerts"], "Low oxygen; High salinity")

    def test_empty_day(self):
        self.assertEqual(get_daily_report(date(2000, 1, 1)), [])
        self.assertEqual(report_to_csv([]).strip(), ",".join(COLUMNS))

    def test_alertless_reading_has_empty_alerts(self):
        self.add_reading("2026-12-10 09:00:00")
        self.assertEqual(get_daily_report(date(2026, 12, 10))[0]["alerts"], "")


class TestReportCli(AppTestCase):
    def run_cli(self, typed):
        """Run the tool with these typed answers. Return what it printed."""
        output = io.StringIO()
        with patch("builtins.input", side_effect=typed), contextlib.redirect_stdout(output):
            report_cli.main()
        return output.getvalue()

    def add_reading(self):
        reading_id = execute(
            "INSERT INTO readings (pond_id, recorded_at, ph, dissolved_oxygen,"
            " temperature, salinity) VALUES (?, '2026-12-10 09:00:00', 7.5, 2, 28, 15)",
            (self.pond_id,),
        )
        execute("INSERT INTO alerts (reading_id, message) VALUES (?, 'Low oxygen')", (reading_id,))

    def test_prints_report_then_quits(self):
        self.add_reading()
        text = self.run_cli(["2026-12-10", "n"])
        self.assertIn("Daily report for 2026-12-10", text)
        self.assertIn("ALERT: Low oxygen", text)
        self.assertIn("1 reading(s), 1 with alerts.", text)
        self.assertIn("Goodbye.", text)

    def test_bad_date_asks_again_without_crashing(self):
        text = self.run_cli(["tomorrow", "2026-12-10", "n"])
        self.assertIn("Error: The date must look like", text)
        self.assertIn("No readings on this date.", text)

    def test_q_quits_at_once(self):
        text = self.run_cli(["q"])
        self.assertNotIn("Daily report for", text)
        self.assertIn("Goodbye.", text)

    def test_yes_runs_another_report(self):
        text = self.run_cli(["2026-12-10", "y", "2026-12-11", "n"])
        self.assertEqual(text.count("Daily report for"), 2)

    def test_empty_date_means_today(self):
        text = self.run_cli(["", "n"])
        self.assertIn(f"Daily report for {date.today()}", text)
