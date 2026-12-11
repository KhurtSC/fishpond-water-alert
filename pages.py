"""Pages: the screens people use in the browser.

The rules (what is a valid pond, reading, limit or user) stay in models/ and
db.py, the same code the REST API uses. These routes only read a form, call
that code and show the answer or the error on the page.
"""

import csv
import hmac
import io
import json
import secrets
import sqlite3
from datetime import date, timedelta
from itertools import groupby
from pathlib import Path

from flask import (
    Blueprint,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)

from api import find_row
from auth import current_user, login_required, role_required
from charts import MEASURES, THEMES, make_chart
from db import (
    execute,
    fetch_all,
    fetch_one,
    get_limits,
    save_pipeline_run,
    save_readings,
    update_reading,
)
from display import MEASURE_INFO, alerts_by_measure, parse_alert
from models.alert import STATUSES
from models.exceptions import (
    AppError,
    DuplicateError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from models.limit import Limit
from models.pond import Pond
from models.reading import Reading
from models.user import hash_password, make_user
from pipeline.acquire import REQUIRED_COLUMNS
from pipeline.run import run_pipeline
from pipeline.validate import POSSIBLE_RANGES
from reports import get_daily_report, parse_day, report_to_csv
from services.weather import get_weather

pages = Blueprint("pages", __name__)

PAGE_SIZE = 20  # rows per page
MAX_UPLOAD_BYTES = 1_000_000  # 1 MB
MAX_UPLOAD_ROWS = 2000
CHART_POINTS = 30  # newest readings drawn in a chart
RUNS_SHOWN = 10  # newest pipeline runs in the history table

# Full paths, so the server may be started from any folder.
PIPELINE_SOURCE = Path(__file__).with_name("data") / "raw"
PIPELINE_OUTPUT = Path(__file__).with_name("data") / "processed"
DOCS = Path(__file__).with_name("docs")


# ---------- Shared helpers ----------


def csrf_token():
    """Return this session's form token, making one the first time."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


@pages.app_context_processor
def add_to_every_template():
    """Make `user` and `csrf_token` available in every template."""
    return {"user": current_user(), "csrf_token": csrf_token}


@pages.before_request
def check_form_token():
    """Refuse a POST that does not carry this session's token (CSRF)."""
    if request.method == "POST":
        sent = request.form.get("csrf_token", "").encode()
        expected = session.get("csrf_token", "").encode()
        if not expected or not hmac.compare_digest(sent, expected):
            raise ForbiddenError("The form has expired. Reload the page and try again.")


def show(template, status=200, **values):
    """Render a page with a status code."""
    return render_template(template, **values), status


def confirm_page(message, cancel_url):
    """Ask 'are you sure?' before something is deleted."""
    return render_template("confirm.html", message=message, cancel_url=cancel_url)


def get_page(total):
    """Return the numbers for the page in the address, kept within range."""
    count = max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)
    number = min(max(request.args.get("page", 1, type=int), 1), count)
    start = (number - 1) * PAGE_SIZE
    return {
        "number": number,
        "count": count,
        "total": total,
        "start": start,
        "end": min(start + PAGE_SIZE, total),
    }


# ---------- Dashboard ----------


@login_required
def dashboard():
    """Home page. app.py registers it at / under the name `home`."""
    alerts = load_alerts("open")
    ponds = load_ponds(alerts)
    pond_ids = [pond["id"] for pond in ponds]
    pond_id = request.args.get("pond", type=int)
    if pond_id not in pond_ids:
        pond_id = pond_ids[0] if pond_ids else None  # first pond by default
    times = [pond["recorded_at"] for pond in ponds if pond["recorded_at"]]
    in_alarm = sum(1 for pond in ponds if pond["open_alerts"])
    return render_template(
        "home.html",
        ponds=ponds,
        pond_id=pond_id,
        measures=MEASURES,
        alerts=alerts[:5],
        open_count=len(alerts),
        critical_count=sum(1 for alert in alerts if alert["critical"]),
        in_alarm=in_alarm,
        # A pond without readings is neither OK nor in alarm.
        ponds_ok=len(times) - in_alarm,
        ponds_unread=len(ponds) - len(times),
        last_reading=max(times, default=None),
        weather=get_weather(),
    )


def chart_rows(pond_id):
    """Return the newest readings of a pond, oldest first."""
    rows = fetch_all(
        "SELECT recorded_at, ph, dissolved_oxygen, temperature, salinity"
        " FROM readings WHERE pond_id = ? ORDER BY recorded_at DESC LIMIT ?",
        (pond_id, CHART_POINTS),
    )
    return rows[::-1]


@pages.get("/charts/<int:pond_id>/<measure>.png")
@login_required
def chart(pond_id, measure):
    """Send one trend chart as a PNG image, for browsers without JavaScript."""
    if measure not in MEASURES:
        raise NotFoundError(f"There is no chart for {measure}")
    find_row("SELECT id FROM ponds WHERE id = ?", pond_id, "Pond")
    low, high = get_limits()[measure]
    theme = request.args.get("theme")
    if theme not in THEMES:
        theme = "dark"
    return Response(make_chart(measure, chart_rows(pond_id), low, high, theme), mimetype="image/png")


@pages.get("/charts/<int:pond_id>.json")
@login_required
def chart_data(pond_id):
    """Send the numbers app.js needs to draw the trend charts of one pond."""
    find_row("SELECT id FROM ponds WHERE id = ?", pond_id, "Pond")
    rows = chart_rows(pond_id)
    limits = get_limits()
    return jsonify(
        {
            measure: {
                "low": limits[measure][0],
                "high": limits[measure][1],
                "points": [[row["recorded_at"], row[measure]] for row in rows],
            }
            for measure in MEASURES
        }
    )


# ---------- Ponds ----------


def load_ponds(open_alerts):
    """Return every pond with its latest reading and its open alerts."""
    rows = fetch_all(
        "SELECT ponds.*, latest.recorded_at, latest.ph, latest.dissolved_oxygen,"
        " latest.temperature, latest.salinity,"
        " (SELECT COUNT(*) FROM readings WHERE pond_id = ponds.id) AS reading_count"
        " FROM ponds LEFT JOIN readings AS latest ON latest.id ="
        " (SELECT id FROM readings WHERE pond_id = ponds.id"
        "  ORDER BY recorded_at DESC, id DESC LIMIT 1)"
        " ORDER BY ponds.id"
    )
    by_pond = {}
    for alert in open_alerts:
        by_pond.setdefault(alert["pond_id"], []).append(alert)
    ponds = []
    for row in rows:
        own = by_pond.get(row["id"], [])
        critical = [alert for alert in own if alert["critical"]]
        ponds.append(
            {
                **row,
                "open_alerts": len(own),
                "critical": bool(critical),
                # The one to show when there is only room for one.
                "worst": (critical or own or [None])[0],
            }
        )
    return ponds


@pages.get("/ponds")
@login_required
def ponds():
    view = "grid" if request.args.get("view") == "grid" else "list"
    return render_template("ponds.html", ponds=load_ponds(load_alerts("open")), view=view)


@pages.route("/ponds/new", methods=["GET", "POST"])
@pages.route("/ponds/<int:pond_id>/edit", methods=["GET", "POST"])
@role_required("operator")
def pond_form(pond_id=None):
    """One form for adding and for editing a pond."""
    editing = pond_id is not None
    values = dict(find_row("SELECT * FROM ponds WHERE id = ?", pond_id, "Pond")) if editing else {}

    if request.method == "POST":
        values = request.form.to_dict()
        try:
            pond = Pond(values.get("name"), values.get("location"), values.get("fish_species"))
            try:
                if editing:
                    execute(
                        "UPDATE ponds SET name = ?, location = ?, fish_species = ? WHERE id = ?",
                        (pond.name, pond.location, pond.fish_species, pond_id),
                    )
                else:
                    execute(
                        "INSERT INTO ponds (name, location, fish_species) VALUES (?, ?, ?)",
                        (pond.name, pond.location, pond.fish_species),
                    )
            except sqlite3.IntegrityError:
                raise DuplicateError(f"A pond named {pond.name} already exists")
        except AppError as error:
            return show("pond_form.html", error.status, values=values, editing=editing, error=str(error))
        flash("Pond saved.", "ok")
        return redirect(url_for("pages.ponds"))

    return render_template("pond_form.html", values=values, editing=editing)


@pages.route("/ponds/<int:pond_id>/delete", methods=["GET", "POST"])
@role_required("operator")
def pond_delete(pond_id):
    row = find_row("SELECT * FROM ponds WHERE id = ?", pond_id, "Pond")
    if request.method == "GET":
        return confirm_page(f"Delete {row['name']}?", url_for("pages.ponds"))
    try:
        execute("DELETE FROM ponds WHERE id = ?", (pond_id,))
    except sqlite3.IntegrityError:
        # The database refuses because readings still point to this pond.
        flash("This pond has readings. Delete its readings first.", "error")
    else:
        flash("Pond deleted.", "ok")
    return redirect(url_for("pages.ponds"))


# ---------- Readings ----------


def record_from_form(values):
    """Check a submitted reading and return it with its alerts."""
    reading = Reading(values)
    if fetch_one("SELECT id FROM ponds WHERE id = ?", (reading.pond_id,)) is None:
        raise ValidationError(f"pond {reading.pond_id} does not exist")
    return reading.to_record(get_limits())


def form_time(text):
    """Turn a stored time into the format a datetime-local input expects."""
    return text.replace(" ", "T")[:16]


# Columns the readings can be sorted by. The text in the address is only looked
# up here and never becomes part of the SQL itself.
READING_SORTS = {
    "pond": "readings.pond_id",
    "time": "readings.recorded_at",
    "ph": "readings.ph",
    "dissolved_oxygen": "readings.dissolved_oxygen",
    "temperature": "readings.temperature",
    "salinity": "readings.salinity",
}


def optional_day(name):
    """Return a date from the address, or None when it was left empty."""
    text = request.args.get(name, "").strip()
    return parse_day(text) if text else None


@pages.get("/readings")
@login_required
def readings():
    pond_id = request.args.get("pond", type=int)
    sort = request.args.get("sort")
    if sort not in READING_SORTS:
        sort = "time"
    # Newest first by default; the other columns start with the lowest value.
    direction = request.args.get("dir")
    if direction not in ("asc", "desc"):
        direction = "desc" if sort == "time" else "asc"

    error = None
    start = end = None
    try:
        start, end = optional_day("start"), optional_day("end")
        if start and end and start > end:
            raise ValidationError("The From date must not be after the To date")
    except ValidationError as problem:
        error = str(problem)
        start = end = None

    conditions = []
    values = []
    if pond_id:
        conditions.append("readings.pond_id = ?")
        values.append(pond_id)
    if start:
        conditions.append("substr(readings.recorded_at, 1, 10) >= ?")
        values.append(start.isoformat())
    if end:
        conditions.append("substr(readings.recorded_at, 1, 10) <= ?")
        values.append(end.isoformat())
    where = " WHERE " + " AND ".join(conditions) if conditions else ""

    page = get_page(fetch_one(f"SELECT COUNT(*) AS n FROM readings{where}", values)["n"])
    rows = fetch_all(
        "SELECT readings.*, ponds.name AS pond_name"
        " FROM readings JOIN ponds ON ponds.id = readings.pond_id"
        f"{where} ORDER BY {READING_SORTS[sort]} {direction},"
        " readings.recorded_at DESC, readings.id DESC LIMIT ? OFFSET ?",
        [*values, PAGE_SIZE, page["start"]],
    )

    # The saved alerts decide which cells are marked, so the marks always agree
    # with the alert count, also after somebody changes a limit.
    marks = ", ".join("?" * len(rows))
    messages = {}
    for alert in fetch_all(
        f"SELECT reading_id, message FROM alerts WHERE reading_id IN ({marks})",
        [row["id"] for row in rows],
    ):
        messages.setdefault(alert["reading_id"], []).append(alert["message"])
    table = [
        {
            **row,
            "alert_count": len(messages.get(row["id"], [])),
            "outside": alerts_by_measure(messages.get(row["id"], [])),
        }
        for row in rows
    ]
    return show(
        "readings.html",
        400 if error else 200,
        readings=table,
        page=page,
        error=error,
        # What the sort and page links must keep in the address.
        filters={"pond": pond_id, "start": start, "end": end},
        sort=sort,
        direction=direction,
        ponds=fetch_all("SELECT id, name FROM ponds ORDER BY id"),
    )


@pages.route("/readings/new", methods=["GET", "POST"])
@pages.route("/readings/<int:reading_id>/edit", methods=["GET", "POST"])
@login_required
def reading_form(reading_id=None):
    """One form for adding and for editing a reading."""
    editing = reading_id is not None
    ponds = fetch_all("SELECT id, name FROM ponds ORDER BY id")
    values = {}
    if editing:
        values = dict(find_row("SELECT * FROM readings WHERE id = ?", reading_id, "Reading"))
        values["recorded_at"] = form_time(values["recorded_at"])

    if request.method == "POST":
        values = request.form.to_dict()
        try:
            record = record_from_form(values)
            if editing:
                try:
                    update_reading(reading_id, record)
                except sqlite3.IntegrityError:
                    raise DuplicateError("this pond already has a reading at that time")
            else:
                result = save_readings([record])
                if result["skipped"]:
                    raise DuplicateError(result["skipped"][0][1])
        except AppError as error:
            return show(
                "reading_form.html", error.status,
                values=values, editing=editing, ponds=ponds, error=str(error),
            )
        flash("Reading saved.", "ok")
        for message in record["alerts"]:
            flash(f"Alert: {message}", "error")
        return redirect(url_for("pages.readings"))

    return render_template("reading_form.html", values=values, editing=editing, ponds=ponds)


@pages.route("/readings/<int:reading_id>/delete", methods=["GET", "POST"])
@login_required
def reading_delete(reading_id):
    row = find_row("SELECT * FROM readings WHERE id = ?", reading_id, "Reading")
    if request.method == "GET":
        return confirm_page(
            f"Delete the reading from {row['recorded_at']}? Its alerts are deleted too.",
            url_for("pages.readings"),
        )
    execute("DELETE FROM readings WHERE id = ?", (reading_id,))
    flash("Reading deleted.", "ok")
    return redirect(url_for("pages.readings"))


def import_csv(text):
    """Save the good rows of a CSV text. Return (saved_count, problems).

    problems is a list of (where, reason), one for every row that was not saved.
    """
    try:
        reader = csv.DictReader(io.StringIO(text))
        headers = [name.strip().lower() for name in reader.fieldnames or []]
        missing = REQUIRED_COLUMNS - set(headers)
        if missing:
            raise ValidationError(f"Missing columns: {', '.join(sorted(missing))}")
        reader.fieldnames = headers

        limits = get_limits()
        good = []
        problems = []
        for number, row in enumerate(reader, start=2):  # row 1 is the header
            if not any(row.values()):
                continue  # skip blank rows
            if number > MAX_UPLOAD_ROWS + 1:
                raise ValidationError(f"The file has more than {MAX_UPLOAD_ROWS} rows")
            try:
                good.append(Reading(row).to_record(limits))
            except ValidationError as error:
                problems.append((f"Row {number}", str(error)))
    except csv.Error:
        raise ValidationError("The file is not a valid CSV file")

    result = save_readings(good)
    for record, reason in result["skipped"]:
        when = record["recorded_at"].isoformat(sep=" ", timespec="minutes")
        problems.append((f"Pond {record['pond_id']} at {when}", reason))
    return len(result["saved"]), problems


@pages.route("/readings/upload", methods=["GET", "POST"])
@login_required
def reading_upload():
    if request.method == "GET":
        return render_template("upload.html")

    try:
        file = request.files.get("file")
        if file is None or file.filename == "":
            raise ValidationError("Choose a CSV file first")
        data = file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValidationError("The file is larger than 1 MB")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationError("The file is not text. Save it as CSV (UTF-8)")
        if text.strip() == "":
            raise ValidationError("The file is empty")
        saved, problems = import_csv(text)
    except ValidationError as error:
        return show("upload.html", 400, error=str(error))
    return render_template("upload.html", saved=saved, problems=problems)


# ---------- Alerts ----------


def load_alerts(status, pond_id=None, measure=None):
    """Return alerts with their pond and the parts of their message, newest first."""
    sql = (
        "SELECT alerts.id, alerts.message, alerts.status, readings.recorded_at,"
        " ponds.id AS pond_id, ponds.name AS pond FROM alerts"
        " JOIN readings ON readings.id = alerts.reading_id"
        " JOIN ponds ON ponds.id = readings.pond_id"
        " WHERE alerts.status = ?"
    )
    values = [status]
    if pond_id:
        sql += " AND ponds.id = ?"
        values.append(pond_id)
    sql += " ORDER BY readings.recorded_at DESC, alerts.id DESC"
    alerts = [{**row, **parse_alert(row["message"])} for row in fetch_all(sql, values)]
    # The measure is only written inside the message, so it is filtered here.
    return [alert for alert in alerts if not measure or alert["measure"] == measure]


@pages.get("/alerts")
@login_required
def alerts():
    status = request.args.get("status", "open")
    if status not in STATUSES:
        status = "open"
    pond_id = request.args.get("pond", type=int)
    measure = request.args.get("measure")
    if measure not in MEASURE_INFO:
        measure = None

    by_pond = {}
    for alert in load_alerts(status, pond_id, measure):
        by_pond.setdefault(alert["pond_id"], []).append(alert)
    # Ponds with a critical alert first. sorted() keeps the newest-first order
    # within the two halves.
    ordered = sorted(
        by_pond.values(), key=lambda group: not any(alert["critical"] for alert in group)
    )
    rows = [alert for group in ordered for alert in group]
    page = get_page(len(rows))
    groups = [
        {"pond_id": key, "total": len(by_pond[key]), "alerts": list(group),
         "last_id": max(alert["id"] for alert in by_pond[key])}
        for key, group in groupby(
            rows[page["start"]:page["end"]], key=lambda alert: alert["pond_id"]
        )
    ]
    counts = {name: 0 for name in STATUSES}
    for row in fetch_all("SELECT status, COUNT(*) AS n FROM alerts GROUP BY status"):
        counts[row["status"]] = row["n"]
    return render_template(
        "alerts.html",
        groups=groups,
        page=page,
        status=status,
        counts=counts,
        filters={"pond": pond_id, "measure": measure},
        ponds=fetch_all("SELECT id, name FROM ponds ORDER BY id"),
    )


def back_to_alerts():
    """Return to the alerts with the same tab, filters and page as before."""
    return redirect(
        url_for(
            "pages.alerts",
            status=request.form.get("back", "open"),
            pond=request.form.get("pond") or None,
            measure=request.form.get("measure") or None,
            page=request.form.get("page") or None,
        )
    )


@pages.post("/alerts/<int:alert_id>/status")
@role_required("operator")
def alert_status(alert_id):
    find_row("SELECT id FROM alerts WHERE id = ?", alert_id, "Alert")
    status = request.form.get("status")
    if status not in STATUSES:
        raise ValidationError(f"status must be one of: {', '.join(STATUSES)}")
    execute("UPDATE alerts SET status = ? WHERE id = ?", (status, alert_id))
    flash(f"Alert marked {status}.", "ok")
    return back_to_alerts()


@pages.post("/ponds/<int:pond_id>/resolve-alerts")
@role_required("operator")
def pond_resolve_alerts(pond_id):
    """Resolve every open alert of one pond that the page was showing."""
    pond = find_row("SELECT name FROM ponds WHERE id = ?", pond_id, "Pond")
    last_id = request.form.get("last_id", type=int)
    if last_id is None:
        raise ValidationError("last_id is required")
    # An alert that arrived after the page was opened has a higher id. Nobody
    # has seen it yet, so it stays open.
    ids = [
        alert["id"]
        for alert in load_alerts("open", pond_id, request.form.get("measure"))
        if alert["id"] <= last_id
    ]
    marks = ", ".join("?" * len(ids))
    execute(f"UPDATE alerts SET status = 'resolved' WHERE id IN ({marks})", ids)
    flash(f"{len(ids)} alert(s) of {pond['name']} marked resolved.", "ok")
    return back_to_alerts()


# ---------- Limits ----------


@pages.get("/limits")
@login_required
def limits():
    species = fetch_all("SELECT DISTINCT fish_species FROM ponds ORDER BY fish_species")
    return render_template(
        "limits.html",
        limits=get_limits(),
        ranges=POSSIBLE_RANGES,
        species=[row["fish_species"] for row in species],
    )


def number_or_none(text, side):
    """Turn form text into a number. Empty text means no limit on that side."""
    text = (text or "").strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        raise ValidationError(f"{side} must be a number or empty")


@pages.route("/limits/<measure>/edit", methods=["GET", "POST"])
@role_required("operator")
def limit_form(measure):
    saved = get_limits()
    if measure not in saved:
        raise NotFoundError(f"There is no limit for {measure}")
    values = {"min": saved[measure][0], "max": saved[measure][1]}

    if request.method == "POST":
        values = request.form.to_dict()
        try:
            low = number_or_none(values.get("min"), "min")
            high = number_or_none(values.get("max"), "max")
            Limit(measure, low, high)  # checks the numbers
        except ValidationError as error:
            return show("limit_form.html", 400, measure=measure, values=values, error=str(error))
        execute(
            "UPDATE limits SET min_value = ?, max_value = ? WHERE measure = ?",
            (low, high, measure),
        )
        flash("Limit saved. It applies to readings added from now on.", "ok")
        return redirect(url_for("pages.limits"))

    return render_template("limit_form.html", measure=measure, values=values)


# ---------- Users ----------


@pages.get("/users")
@role_required("operator")
def users():
    rows = fetch_all("SELECT id, username, full_name, role FROM users ORDER BY id")
    return render_template("users.html", users=rows)


@pages.route("/users/new", methods=["GET", "POST"])
@pages.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@role_required("operator")
def user_form(user_id=None):
    """One form for adding and for editing a user."""
    editing = user_id is not None
    row = find_row("SELECT * FROM users WHERE id = ?", user_id, "User") if editing else None
    values = dict(row) if row else {}

    if request.method == "POST":
        values = request.form.to_dict()
        try:
            password = values.get("password", "")
            if editing and password == "":
                password_hash = row["password_hash"]  # blank keeps the old password
            else:
                password_hash = hash_password(password)
            user = make_user(
                values.get("role"), values.get("username"), values.get("full_name"), password_hash
            )
            if editing and user_id == current_user().id and user.role != row["role"]:
                raise ValidationError("You cannot change your own role")
            try:
                if editing:
                    execute(
                        "UPDATE users SET username = ?, full_name = ?, role = ?,"
                        " password_hash = ? WHERE id = ?",
                        (user.username, user.full_name, user.role, password_hash, user_id),
                    )
                else:
                    execute(
                        "INSERT INTO users (username, full_name, role, password_hash)"
                        " VALUES (?, ?, ?, ?)",
                        (user.username, user.full_name, user.role, password_hash),
                    )
            except sqlite3.IntegrityError:
                raise DuplicateError(f"The username {user.username} is already taken")
        except AppError as error:
            values.pop("password", None)  # never send a password back to the page
            return show("user_form.html", error.status, values=values, editing=editing, error=str(error))
        flash("User saved.", "ok")
        return redirect(url_for("pages.users"))

    return render_template("user_form.html", values=values, editing=editing)


@pages.route("/users/<int:user_id>/delete", methods=["GET", "POST"])
@role_required("operator")
def user_delete(user_id):
    row = find_row("SELECT * FROM users WHERE id = ?", user_id, "User")
    if request.method == "GET":
        return confirm_page(f"Delete the user {row['username']}?", url_for("pages.users"))
    if user_id == current_user().id:
        flash("You cannot delete your own account.", "error")
    else:
        execute("DELETE FROM users WHERE id = ?", (user_id,))
        flash("User deleted.", "ok")
    return redirect(url_for("pages.users"))


# ---------- Daily report ----------


@pages.get("/report")
@role_required("operator")
def report():
    today = date.today()
    quick_days = {"Today": today, "Yesterday": today - timedelta(days=1)}
    try:
        day = parse_day(request.args.get("date"))
    except ValidationError as error:
        return show(
            "report.html", 400, day=None, rows=[], quick_days=quick_days, error=str(error)
        )
    rows = [
        {**row, "messages": row["alerts"].split("; ") if row["alerts"] else []}
        for row in get_daily_report(day)
    ]
    for row in rows:
        row["outside"] = alerts_by_measure(row["messages"])
    with_alerts = sum(1 for row in rows if row["alerts"])
    return render_template(
        "report.html", day=day, rows=rows, with_alerts=with_alerts, quick_days=quick_days
    )


@pages.get("/report.csv")
@role_required("operator")
def report_csv():
    day = parse_day(request.args.get("date"))
    headers = {"Content-Disposition": f"attachment; filename=daily-report-{day}.csv"}
    return Response(report_to_csv(get_daily_report(day)), mimetype="text/csv", headers=headers)


# ---------- Pipeline ----------

# stage name -> (title, what it does), in the order run_pipeline() uses.
STAGES = {
    "acquire": ("Ingest", "Read the CSV files"),
    "validate": ("Validate", "Refuse missing or impossible values"),
    "clean": ("Remove duplicates", "Keep one reading per pond and time"),
    "process": ("Check limits, create alerts", "Compare each value with its limits"),
    "store": ("Store", "Save the readings and alerts"),
    "serve": ("Report", "Write the summary"),
}


def describe_stages(log):
    """Return one entry for each stage, also for those the run never reached."""
    saved = {stage["name"]: stage for stage in log}
    return [
        {"status": "not run", **saved.get(name, {}), "title": title, "about": about}
        for name, (title, about) in STAGES.items()
    ]


def describe_run(row):
    """Return a saved run in the form the Pipeline page needs."""
    stages = describe_stages(json.loads(row["stages"]))
    times = [stage["seconds"] for stage in stages if "seconds" in stage]
    return {
        "id": row["id"],
        "run_at": row["run_at"],
        "stages": stages,
        "rejected": json.loads(row["rejected"]),
        "failed": any(stage["status"] == "failed" for stage in stages),
        "records_in": stages[0].get("records_in"),
        "records_out": stages[-1].get("records_out"),
        "seconds": sum(times) if times else None,  # older runs were not timed
    }


@pages.get("/pipeline")
@role_required("operator")
def pipeline_page():
    rows = fetch_all("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT ?", (RUNS_SHOWN,))
    return render_template(
        "pipeline.html",
        runs=[describe_run(row) for row in rows],
        # Drawn before the first run.
        empty_stages=describe_stages([]),
    )


@pages.post("/pipeline/run")
@role_required("operator")
def pipeline_run():
    """Run the pipeline now and save its log."""
    try:
        log = run_pipeline(
            PIPELINE_SOURCE, PIPELINE_OUTPUT, limits=get_limits(), save=save_readings
        )
    except OSError:
        # run_pipeline() could not write its own log file.
        flash("The pipeline could not write its output files.", "error")
        return redirect(url_for("pages.pipeline_page"))
    save_pipeline_run(log)
    if log["stages"][-1]["status"] == "failed":
        flash("The pipeline run failed. See the failed stage below.", "error")
    else:
        flash("Pipeline run finished.", "ok")
    return redirect(url_for("pages.pipeline_page"))


# ---------- About the project ----------

# (point, before, after). "Before" is the ai-slop branch. The numbers come from
# running both versions with the same sample data.
COMPARISON = [
    (
        "Code structure",
        "One pages.py. Screen parts are repeated in the templates",
        "Shared screen parts in _ui.html, and number and alert formats in display.py",
    ),
    (
        "Readability",
        "Shorter: 540 lines in pages.py and no JavaScript",
        "Longer: about 900 lines in pages.py and 441 in app.js, in named sections",
    ),
    (
        "Validation",
        "Forms and CSV rows are checked on the server",
        "Same checks. The new date filters are checked too",
    ),
    (
        "Error handling",
        "A wrong address shows plain text without a menu",
        "A wrong address shows a normal page with the menu",
    ),
    (
        "Security",
        "Roles, hashed passwords, form tokens and safe SQL",
        "Same. The new sort links only accept a fixed list of columns",
    ),
    (
        "Accessibility",
        "Labels, skip link and alt text, but alerts are plain text",
        "Also an icon and a word for each alert level, and limits on keyboard focus",
    ),
    (
        "Responsiveness",
        "On a phone the menu fills three rows and the alert text is cut off",
        "On a phone the menu is one button and each alert fits the screen",
    ),
    (
        "Performance",
        "Dashboard: 4 KB of HTML in 3 ms, then four chart images",
        "Dashboard: 21 KB of HTML in 4 ms, then one small JSON file for the charts",
    ),
    ("Tests", "205 tests, all pass", "252 tests, all pass"),
    (
        "Documentation",
        "Short README. Its pipeline link was broken",
        "Full README, pipeline document, architecture page and UI changelog",
    ),
]


@pages.get("/architecture")
def architecture():
    """Send docs/architecture.html. It has no private data, so no login."""
    return send_file(DOCS / "architecture.html")


@pages.get("/compare")
@login_required
def compare():
    return render_template("compare.html", rows=COMPARISON)


@pages.get("/screenshots/<path:name>")
@login_required
def screenshot(name):
    """Send one picture. Flask refuses a name that leaves the folder."""
    return send_from_directory(DOCS / "screenshots", name)
