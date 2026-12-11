import json
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

from pipeline.process import DEFAULT_LIMITS

# Loaded here, not only in app.py, because the pipeline and the seed script
# use the database without starting Flask.
load_dotenv()

DEFAULT_PATH = Path(__file__).with_name("fishpond.db")

# An empty min_value or max_value means there is no limit on that side.
# stages and rejected hold JSON text, because a failed pipeline stage is
# logged with different keys from a successful one.
# AUTOINCREMENT never reuses an id. Without it, a browser still logged in as a
# deleted user could become the next new user.
TABLES = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('operator', 'caretaker')),
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ponds (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    location TEXT NOT NULL,
    fish_species TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY,
    pond_id INTEGER NOT NULL REFERENCES ponds (id),
    recorded_at TEXT NOT NULL,
    ph REAL NOT NULL,
    dissolved_oxygen REAL NOT NULL,
    temperature REAL NOT NULL,
    salinity REAL NOT NULL,
    UNIQUE (pond_id, recorded_at)
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    reading_id INTEGER NOT NULL REFERENCES readings (id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved'))
);
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY,
    run_at TEXT NOT NULL,
    stages TEXT NOT NULL,
    rejected TEXT NOT NULL,
    rejected_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS limits (
    measure TEXT PRIMARY KEY,
    min_value REAL,
    max_value REAL
);
"""


def get_connection():
    """Open the database. Whoever calls this must also close it."""
    # "or" also covers DATABASE_PATH being present but blank in .env.
    connection = sqlite3.connect(os.environ.get("DATABASE_PATH") or DEFAULT_PATH)
    connection.row_factory = sqlite3.Row  # allows row["ph"] instead of row[3]
    # SQLite ignores foreign keys unless every connection turns them on.
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    """Create missing tables and limits. Safe to run on every start."""
    connection = get_connection()
    try:
        connection.executescript(TABLES)
        for measure, (low, high) in DEFAULT_LIMITS.items():
            # OR IGNORE keeps a limit that an operator has already edited.
            connection.execute(
                "INSERT OR IGNORE INTO limits VALUES (?, ?, ?)", (measure, low, high)
            )
        connection.commit()
    finally:
        connection.close()


def fetch_one(sql, values=()):
    """Return the first matching row, or None."""
    connection = get_connection()
    try:
        return connection.execute(sql, values).fetchone()
    finally:
        connection.close()


def fetch_all(sql, values=()):
    """Return every matching row as a list."""
    connection = get_connection()
    try:
        return connection.execute(sql, values).fetchall()
    finally:
        connection.close()


def execute(sql, values=()):
    """Run one INSERT, UPDATE or DELETE. Returns the id of an inserted row."""
    connection = get_connection()
    try:
        cursor = connection.execute(sql, values)
        connection.commit()
        return cursor.lastrowid
    finally:
        connection.close()


def reading_values(record):
    """Return the values of a reading in the order of the table columns."""
    return (
        record["pond_id"],
        # One fixed text format, so the same time is always seen as equal.
        record["recorded_at"].isoformat(sep=" ", timespec="seconds"),
        record["ph"],
        record["dissolved_oxygen"],
        record["temperature"],
        record["salinity"],
    )


def insert_reading(connection, record):
    """Add one reading and return its new id."""
    cursor = connection.execute(
        "INSERT INTO readings"
        " (pond_id, recorded_at, ph, dissolved_oxygen, temperature, salinity)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        reading_values(record),
    )
    return cursor.lastrowid


def insert_alerts(connection, reading_id, messages):
    """Add one alert row for each message."""
    for message in messages:
        connection.execute(
            "INSERT INTO alerts (reading_id, message) VALUES (?, ?)",
            (reading_id, message),
        )


def save_readings(records):
    """Save processed readings (see ProcessStage) together with their alerts.

    Returns {"saved": [new ids], "skipped": [(record, reason)]}. One bad
    record is skipped, so it does not stop the others from being saved.
    """
    saved = []
    skipped = []
    connection = get_connection()
    try:
        for record in records:
            try:
                reading_id = insert_reading(connection, record)
            except sqlite3.IntegrityError as error:
                if "FOREIGN KEY" in str(error):
                    reason = f"pond {record['pond_id']} does not exist"
                else:
                    reason = "this pond already has a reading at that time"
                skipped.append((record, reason))
            else:
                insert_alerts(connection, reading_id, record["alerts"])
                saved.append(reading_id)
        connection.commit()
    finally:
        connection.close()
    return {"saved": saved, "skipped": skipped}


def update_reading(reading_id, record):
    """Change a reading and replace its alerts with the new ones."""
    connection = get_connection()
    try:
        connection.execute(
            "UPDATE readings SET pond_id = ?, recorded_at = ?, ph = ?,"
            " dissolved_oxygen = ?, temperature = ?, salinity = ? WHERE id = ?",
            (*reading_values(record), reading_id),
        )
        connection.execute("DELETE FROM alerts WHERE reading_id = ?", (reading_id,))
        insert_alerts(connection, reading_id, record["alerts"])
        # One commit for all three steps: either all are saved or none.
        connection.commit()
    finally:
        connection.close()


def get_limits():
    """Return the saved limits in the same shape as DEFAULT_LIMITS."""
    rows = fetch_all("SELECT * FROM limits ORDER BY rowid")
    return {row["measure"]: (row["min_value"], row["max_value"]) for row in rows}


def save_pipeline_run(log):
    """Save the log returned by run_pipeline() and return its new id."""
    return execute(
        "INSERT INTO pipeline_runs (run_at, stages, rejected, rejected_count)"
        " VALUES (?, ?, ?, ?)",
        (
            log["run_at"],
            json.dumps(log["stages"]),
            json.dumps(log["rejected"]),
            len(log["rejected"]),
        ),
    )
