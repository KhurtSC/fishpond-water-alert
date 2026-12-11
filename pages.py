"""Pages: the screens people use in the browser.

The rules (what is a valid pond, reading, limit or user) stay in models/ and
db.py, the same code the REST API uses. These routes only read a form, call
that code and show the answer or the error on the page.
"""

import csv
import hmac
import io
import secrets
import sqlite3

from flask import (
    Blueprint,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from api import find_row
from auth import current_user, login_required, role_required
from charts import MEASURES, make_chart
from db import execute, fetch_all, fetch_one, get_limits, save_readings, update_reading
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
from reports import get_daily_report, parse_day, report_to_csv
from services.weather import get_weather

pages = Blueprint("pages", __name__)

PAGE_SIZE = 25  # readings per page
MAX_UPLOAD_BYTES = 1_000_000  # 1 MB
MAX_UPLOAD_ROWS = 2000
CHART_POINTS = 30  # newest readings drawn in a chart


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


# ---------- Dashboard ----------


@login_required
def dashboard():
    """Home page. app.py registers it at / under the name `home`."""
    ponds = fetch_all("SELECT * FROM ponds ORDER BY id")
    pond_ids = [pond["id"] for pond in ponds]
    pond_id = request.args.get("pond", type=int)
    if pond_id not in pond_ids:
        pond_id = pond_ids[0] if pond_ids else None  # first pond by default

    alerts = fetch_all(
        "SELECT alerts.message, readings.recorded_at, ponds.name AS pond"
        " FROM alerts JOIN readings ON readings.id = alerts.reading_id"
        " JOIN ponds ON ponds.id = readings.pond_id"
        " WHERE alerts.status = 'open'"
        " ORDER BY readings.recorded_at DESC, alerts.id DESC LIMIT 5"
    )
    open_count = fetch_one("SELECT COUNT(*) AS n FROM alerts WHERE status = 'open'")["n"]
    return render_template(
        "home.html",
        ponds=ponds,
        pond_id=pond_id,
        measures=MEASURES,
        alerts=alerts,
        open_count=open_count,
        weather=get_weather(),
    )


@pages.get("/charts/<int:pond_id>/<measure>.png")
@login_required
def chart(pond_id, measure):
    """Send one trend chart as a PNG image."""
    if measure not in MEASURES:
        raise NotFoundError(f"There is no chart for {measure}")
    find_row("SELECT id FROM ponds WHERE id = ?", pond_id, "Pond")
    # Newest first from the database, then turned around: oldest on the left.
    rows = fetch_all(
        "SELECT recorded_at, ph, dissolved_oxygen, temperature, salinity"
        " FROM readings WHERE pond_id = ? ORDER BY recorded_at DESC LIMIT ?",
        (pond_id, CHART_POINTS),
    )
    low, high = get_limits()[measure]
    return Response(make_chart(measure, rows[::-1], low, high), mimetype="image/png")


# ---------- Ponds ----------


@pages.get("/ponds")
@login_required
def ponds():
    rows = fetch_all(
        "SELECT ponds.*,"
        " (SELECT COUNT(*) FROM readings WHERE pond_id = ponds.id) AS reading_count"
        " FROM ponds ORDER BY id"
    )
    return render_template("ponds.html", ponds=rows)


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


@pages.get("/readings")
@login_required
def readings():
    pond_id = request.args.get("pond", type=int)
    page = max(request.args.get("page", 1, type=int), 1)
    sql = (
        "SELECT readings.*, ponds.name AS pond_name,"
        " (SELECT COUNT(*) FROM alerts WHERE reading_id = readings.id) AS alert_count"
        " FROM readings JOIN ponds ON ponds.id = readings.pond_id"
    )
    values = []
    if pond_id:
        sql += " WHERE readings.pond_id = ?"
        values.append(pond_id)
    sql += " ORDER BY readings.recorded_at DESC, readings.id DESC LIMIT ? OFFSET ?"
    # One extra row tells us whether a next page exists.
    values += [PAGE_SIZE + 1, (page - 1) * PAGE_SIZE]
    rows = fetch_all(sql, values)
    return render_template(
        "readings.html",
        readings=rows[:PAGE_SIZE],
        has_next=len(rows) > PAGE_SIZE,
        page=page,
        pond_id=pond_id,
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


@pages.get("/alerts")
@login_required
def alerts():
    status = request.args.get("status", "open")
    if status not in STATUSES:
        status = "open"
    rows = fetch_all(
        "SELECT alerts.id, alerts.message, alerts.status, readings.recorded_at,"
        " ponds.name AS pond FROM alerts"
        " JOIN readings ON readings.id = alerts.reading_id"
        " JOIN ponds ON ponds.id = readings.pond_id"
        " WHERE alerts.status = ?"
        " ORDER BY readings.recorded_at DESC, alerts.id DESC LIMIT 100",
        (status,),
    )
    return render_template("alerts.html", alerts=rows, status=status, statuses=STATUSES)


@pages.post("/alerts/<int:alert_id>/status")
@role_required("operator")
def alert_status(alert_id):
    find_row("SELECT id FROM alerts WHERE id = ?", alert_id, "Alert")
    status = request.form.get("status")
    if status not in STATUSES:
        raise ValidationError(f"status must be one of: {', '.join(STATUSES)}")
    execute("UPDATE alerts SET status = ? WHERE id = ?", (status, alert_id))
    flash(f"Alert marked {status}.", "ok")
    return redirect(url_for("pages.alerts", status=request.form.get("back", "open")))


# ---------- Limits ----------


@pages.get("/limits")
@login_required
def limits():
    species = fetch_all("SELECT DISTINCT fish_species FROM ponds ORDER BY fish_species")
    return render_template(
        "limits.html",
        limits=get_limits(),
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
    try:
        day = parse_day(request.args.get("date"))
    except ValidationError as error:
        return show("report.html", 400, day=None, rows=[], error=str(error))
    rows = get_daily_report(day)
    with_alerts = sum(1 for row in rows if row["alerts"])
    return render_template("report.html", day=day, rows=rows, with_alerts=with_alerts)


@pages.get("/report.csv")
@role_required("operator")
def report_csv():
    day = parse_day(request.args.get("date"))
    headers = {"Content-Disposition": f"attachment; filename=daily-report-{day}.csv"}
    return Response(report_to_csv(get_daily_report(day)), mimetype="text/csv", headers=headers)


# ---------- Pipeline (placeholder) ----------


@pages.get("/pipeline")
@role_required("operator")
def pipeline_page():
    """Placeholder. Member 1 replaces this page with the real Pipeline page."""
    return render_template("pipeline.html")
