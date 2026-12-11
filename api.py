"""REST API. Routes raise our exceptions; errors.py turns them into answers."""

import json
import sqlite3

from flask import Blueprint, jsonify, request

from auth import current_user, login_required, role_required, user_from_row
from db import execute, fetch_all, fetch_one, get_limits, save_readings, update_reading
from models.alert import Alert
from models.exceptions import (
    ConflictError,
    DuplicateError,
    NotFoundError,
    ValidationError,
)
from models.limit import Limit
from models.pond import Pond
from models.reading import Reading
from models.user import hash_password, make_user

api = Blueprint("api", __name__, url_prefix="/api")


def read_json():
    """Return the JSON object that was sent, or raise ValidationError."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Send a JSON object with Content-Type application/json")
    return data


def find_row(sql, record_id, label):
    """Return the row with this id, or raise NotFoundError."""
    row = fetch_one(sql, (record_id,))
    if row is None:
        raise NotFoundError(f"{label} {record_id} does not exist")
    return row


# ---------- Users ----------


def find_user(user_id):
    return user_from_row(
        find_row("SELECT * FROM users WHERE id = ?", user_id, "User")
    )


@api.get("/users")
@role_required("operator")
def list_users():
    rows = fetch_all("SELECT * FROM users ORDER BY id")
    return jsonify([user_from_row(row).to_dict() for row in rows])


@api.get("/users/<int:user_id>")
@role_required("operator")
def get_user(user_id):
    return jsonify(find_user(user_id).to_dict())


@api.post("/users")
@role_required("operator")
def create_user():
    data = read_json()
    password_hash = hash_password(data.get("password"))
    user = make_user(
        data.get("role"), data.get("username"), data.get("full_name"), password_hash
    )
    try:
        user_id = execute(
            "INSERT INTO users (username, full_name, role, password_hash)"
            " VALUES (?, ?, ?, ?)",
            (user.username, user.full_name, user.role, password_hash),
        )
    except sqlite3.IntegrityError:
        raise DuplicateError(f"The username {user.username} is already taken")
    return jsonify(find_user(user_id).to_dict()), 201


@api.put("/users/<int:user_id>")
@role_required("operator")
def update_user(user_id):
    """Change a user. The password stays the same if none is sent."""
    row = find_row("SELECT * FROM users WHERE id = ?", user_id, "User")
    data = read_json()
    password_hash = row["password_hash"]
    if data.get("password") is not None:
        password_hash = hash_password(data["password"])
    user = make_user(
        data.get("role"), data.get("username"), data.get("full_name"), password_hash
    )
    # Together with the check in delete_user, this keeps at least one operator.
    if user_id == current_user().id and user.role != row["role"]:
        raise ConflictError("You cannot change your own role")
    try:
        execute(
            "UPDATE users SET username = ?, full_name = ?, role = ?,"
            " password_hash = ? WHERE id = ?",
            (user.username, user.full_name, user.role, password_hash, user_id),
        )
    except sqlite3.IntegrityError:
        raise DuplicateError(f"The username {user.username} is already taken")
    return jsonify(find_user(user_id).to_dict())


@api.delete("/users/<int:user_id>")
@role_required("operator")
def delete_user(user_id):
    find_user(user_id)
    if user_id == current_user().id:
        raise ConflictError("You cannot delete your own account")
    execute("DELETE FROM users WHERE id = ?", (user_id,))
    return "", 204


# ---------- Ponds ----------


def pond_from_row(row):
    return Pond(row["name"], row["location"], row["fish_species"], row["id"])


def find_pond(pond_id):
    return pond_from_row(
        find_row("SELECT * FROM ponds WHERE id = ?", pond_id, "Pond")
    )


def pond_from_json():
    data = read_json()
    return Pond(data.get("name"), data.get("location"), data.get("fish_species"))


@api.get("/ponds")
@login_required
def list_ponds():
    rows = fetch_all("SELECT * FROM ponds ORDER BY id")
    return jsonify([pond_from_row(row).to_dict() for row in rows])


@api.get("/ponds/<int:pond_id>")
@login_required
def get_pond(pond_id):
    return jsonify(find_pond(pond_id).to_dict())


@api.post("/ponds")
@role_required("operator")
def create_pond():
    pond = pond_from_json()
    try:
        pond_id = execute(
            "INSERT INTO ponds (name, location, fish_species) VALUES (?, ?, ?)",
            (pond.name, pond.location, pond.fish_species),
        )
    except sqlite3.IntegrityError:
        raise DuplicateError(f"A pond named {pond.name} already exists")
    return jsonify(find_pond(pond_id).to_dict()), 201


@api.put("/ponds/<int:pond_id>")
@role_required("operator")
def update_pond(pond_id):
    find_pond(pond_id)
    pond = pond_from_json()
    try:
        execute(
            "UPDATE ponds SET name = ?, location = ?, fish_species = ? WHERE id = ?",
            (pond.name, pond.location, pond.fish_species, pond_id),
        )
    except sqlite3.IntegrityError:
        raise DuplicateError(f"A pond named {pond.name} already exists")
    return jsonify(find_pond(pond_id).to_dict())


@api.delete("/ponds/<int:pond_id>")
@role_required("operator")
def delete_pond(pond_id):
    find_pond(pond_id)
    try:
        execute("DELETE FROM ponds WHERE id = ?", (pond_id,))
    except sqlite3.IntegrityError:
        # The database refuses, because readings still point to this pond.
        raise ConflictError("This pond has readings. Delete its readings first")
    return "", 204


# ---------- Readings ----------


def reading_to_dict(reading_id):
    """Return one reading together with its alert messages."""
    row = find_row("SELECT * FROM readings WHERE id = ?", reading_id, "Reading")
    alerts = fetch_all(
        "SELECT message FROM alerts WHERE reading_id = ? ORDER BY id", (reading_id,)
    )
    reading = Reading(dict(row), reading_id)
    return {**reading.to_dict(), "alerts": [alert["message"] for alert in alerts]}


def reading_from_json():
    """Check the sent reading and return it with its alerts."""
    reading = Reading(read_json())
    if fetch_one("SELECT id FROM ponds WHERE id = ?", (reading.pond_id,)) is None:
        raise ValidationError(f"pond {reading.pond_id} does not exist")
    return reading.to_record(get_limits())


@api.get("/readings")
@login_required
def list_readings():
    rows = fetch_all("SELECT * FROM readings ORDER BY recorded_at DESC, id DESC")
    return jsonify([Reading(dict(row), row["id"]).to_dict() for row in rows])


@api.get("/readings/<int:reading_id>")
@login_required
def get_reading(reading_id):
    return jsonify(reading_to_dict(reading_id))


@api.post("/readings")
@login_required
def create_reading():
    result = save_readings([reading_from_json()])
    if result["skipped"]:
        _, reason = result["skipped"][0]
        raise DuplicateError(reason)
    return jsonify(reading_to_dict(result["saved"][0])), 201


@api.put("/readings/<int:reading_id>")
@login_required
def change_reading(reading_id):
    find_row("SELECT id FROM readings WHERE id = ?", reading_id, "Reading")
    record = reading_from_json()
    try:
        update_reading(reading_id, record)
    except sqlite3.IntegrityError:
        raise DuplicateError("this pond already has a reading at that time")
    return jsonify(reading_to_dict(reading_id))


@api.delete("/readings/<int:reading_id>")
@login_required
def delete_reading(reading_id):
    """Delete a reading. The database removes its alerts too."""
    find_row("SELECT id FROM readings WHERE id = ?", reading_id, "Reading")
    execute("DELETE FROM readings WHERE id = ?", (reading_id,))
    return "", 204


# ---------- Alerts ----------

# The pond and time are in the readings table, so the two tables are joined.
ALERTS_SQL = (
    "SELECT alerts.*, readings.pond_id, readings.recorded_at"
    " FROM alerts JOIN readings ON readings.id = alerts.reading_id"
)


def alert_from_row(row):
    return Alert(
        row["id"],
        row["reading_id"],
        row["message"],
        row["status"],
        row["pond_id"],
        row["recorded_at"],
    )


def find_alert(alert_id):
    return alert_from_row(
        find_row(f"{ALERTS_SQL} WHERE alerts.id = ?", alert_id, "Alert")
    )


@api.get("/alerts")
@login_required
def list_alerts():
    rows = fetch_all(f"{ALERTS_SQL} ORDER BY readings.recorded_at DESC, alerts.id DESC")
    return jsonify([alert_from_row(row).to_dict() for row in rows])


@api.get("/alerts/<int:alert_id>")
@login_required
def get_alert(alert_id):
    return jsonify(find_alert(alert_id).to_dict())


@api.put("/alerts/<int:alert_id>")
@role_required("operator")
def update_alert(alert_id):
    """Mark an alert as resolved, or open it again."""
    alert = find_alert(alert_id)
    alert.status = read_json().get("status")
    execute("UPDATE alerts SET status = ? WHERE id = ?", (alert.status, alert_id))
    return jsonify(alert.to_dict())


# ---------- Limits ----------


def find_limit(measure):
    limits = get_limits()
    if measure not in limits:
        raise NotFoundError(f"There is no limit for {measure}")
    low, high = limits[measure]
    return Limit(measure, low, high)


@api.get("/limits")
@login_required
def list_limits():
    return jsonify(
        [
            Limit(measure, low, high).to_dict()
            for measure, (low, high) in get_limits().items()
        ]
    )


@api.get("/limits/<measure>")
@login_required
def get_limit(measure):
    return jsonify(find_limit(measure).to_dict())


@api.put("/limits/<measure>")
@role_required("operator")
def update_limit(measure):
    """Change a limit. It applies to new readings; old alerts stay."""
    find_limit(measure)
    data = read_json()
    # Both are required, so a forgotten side cannot switch off its alerts.
    if "min" not in data or "max" not in data:
        raise ValidationError("Send both min and max. Use null for no limit")
    limit = Limit(measure, data["min"], data["max"])
    execute(
        "UPDATE limits SET min_value = ?, max_value = ? WHERE measure = ?",
        (data["min"], data["max"], measure),
    )
    return jsonify(limit.to_dict())


# ---------- Pipeline runs ----------


def run_to_dict(row):
    """Return a saved run in the same shape as the pipeline log."""
    return {
        "id": row["id"],
        "run_at": row["run_at"],
        "stages": json.loads(row["stages"]),
        "rejected": json.loads(row["rejected"]),
        "rejected_count": row["rejected_count"],
    }


@api.get("/pipeline-runs")
@role_required("operator")
def list_pipeline_runs():
    rows = fetch_all("SELECT * FROM pipeline_runs ORDER BY id DESC")
    return jsonify([run_to_dict(row) for row in rows])


@api.get("/pipeline-runs/<int:run_id>")
@role_required("operator")
def get_pipeline_run(run_id):
    sql = "SELECT * FROM pipeline_runs WHERE id = ?"
    return jsonify(run_to_dict(find_row(sql, run_id, "Pipeline run")))
