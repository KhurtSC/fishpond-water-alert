"""The daily log report. The web page, the CSV download and the command-line
tool (scripts/report_cli.py) all use these functions, so they always agree."""

import csv
import io
from datetime import date, datetime

from db import fetch_all
from display import fix_ph
from models.exceptions import ValidationError

COLUMNS = [
    "pond",
    "recorded_at",
    "ph",
    "dissolved_oxygen",
    "temperature",
    "salinity",
    "alerts",
]


def parse_day(text):
    """Turn "2026-12-10" into a date. Empty text means today."""
    text = (text or "").strip()
    if text == "":
        return date.today()
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError("The date must look like 2026-12-10")


def get_daily_report(day):
    """Return every reading of one day, oldest first, with its alert messages."""
    rows = fetch_all(
        "SELECT ponds.name AS pond, readings.recorded_at, readings.ph,"
        " readings.dissolved_oxygen, readings.temperature, readings.salinity,"
        " (SELECT group_concat(message, '; ') FROM alerts"
        "  WHERE alerts.reading_id = readings.id) AS alerts"
        " FROM readings JOIN ponds ON ponds.id = readings.pond_id"
        " WHERE substr(readings.recorded_at, 1, 10) = ?"
        " ORDER BY readings.recorded_at, readings.id",
        (day.isoformat(),),
    )
    report = []
    for row in rows:
        entry = dict(row)
        entry["alerts"] = fix_ph(entry["alerts"] or "")  # no alerts: empty text, not None
        report.append(entry)
    return report


def report_to_csv(rows):
    """Return the report as CSV text."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()
