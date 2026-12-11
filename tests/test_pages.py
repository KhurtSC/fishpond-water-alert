"""Tests for the pages: layout, forms, dashboard and report."""

from io import BytesIO
from unittest.mock import patch

from db import execute, fetch_all, fetch_one, init_db
from tests.base import AppTestCase

TOKEN = "test-token"
GOOD = {
    "pond_id": "1",
    "recorded_at": "2026-12-10T09:00",
    "ph": "7.5",
    "dissolved_oxygen": "5",
    "temperature": "28",
    "salinity": "15",
}
HEADER = "pond_id,recorded_at,ph,dissolved_oxygen,temperature,salinity\n"


class PageTestCase(AppTestCase):
    """Adds a way to send a form with a valid form token."""

    def send(self, client, url, data=None, **options):
        with client.session_transaction() as session:
            session["csrf_token"] = TOKEN
        return client.post(url, data={**(data or {}), "csrf_token": TOKEN}, **options)

    def add_reading(self, when="2026-12-10 09:00:00", oxygen=5.0):
        reading_id = execute(
            "INSERT INTO readings (pond_id, recorded_at, ph, dissolved_oxygen,"
            " temperature, salinity) VALUES (?, ?, 7.5, ?, 28, 15)",
            (self.pond_id, when, oxygen),
        )
        return reading_id

    def upload(self, client, text, name="readings.csv"):
        return self.send(
            client,
            "/readings/upload",
            {"file": (BytesIO(text.encode()), name)},
            content_type="multipart/form-data",
        )


class TestLayout(PageTestCase):
    def test_login_page_uses_layout(self):
        page = self.visitor.get("/login")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Skip to content", page.data)
        self.assertNotIn(b"Log out", page.data)  # no menu before login

    def test_visitor_is_sent_to_login(self):
        self.assertEqual(self.visitor.get("/").status_code, 401)
        self.assertEqual(self.visitor.get("/ponds").status_code, 401)

    def test_operator_sees_every_link(self):
        page = self.operator.get("/").get_data(as_text=True)
        for link in ("/users", "/report", "/pipeline", "/limits"):
            self.assertIn(f'href="{link}"', page)

    def test_caretaker_does_not_see_operator_links(self):
        page = self.caretaker.get("/").get_data(as_text=True)
        self.assertIn('href="/readings"', page)
        for link in ("/users", "/report", "/pipeline"):
            self.assertNotIn(f'href="{link}"', page)

    def test_caretaker_cannot_open_operator_pages(self):
        for url in ("/users", "/report", "/pipeline", "/ponds/new", "/users/new"):
            self.assertEqual(self.caretaker.get(url).status_code, 403, url)

    def test_post_without_form_token_is_refused(self):
        answer = self.operator.post("/ponds/new", data={"name": "X"})
        self.assertEqual(answer.status_code, 403)
        answer = self.operator.post("/ponds/new", data={"csrf_token": "wrong"})
        self.assertEqual(answer.status_code, 403)

    def test_pipeline_placeholder(self):
        self.assertEqual(self.operator.get("/pipeline").status_code, 200)


class TestPonds(PageTestCase):
    def test_list(self):
        self.assertIn(b"Pond 1", self.caretaker.get("/ponds").data)

    def test_add_pond(self):
        data = {"name": "Pond 2", "location": "South", "fish_species": "Milkfish"}
        answer = self.send(self.operator, "/ponds/new", data)
        self.assertEqual(answer.status_code, 302)
        self.assertIsNotNone(fetch_one("SELECT id FROM ponds WHERE name = 'Pond 2'"))

    def test_blank_name_shows_error(self):
        data = {"name": " ", "location": "South", "fish_species": "Milkfish"}
        answer = self.send(self.operator, "/ponds/new", data)
        self.assertEqual(answer.status_code, 400)
        self.assertIn(b"name is required", answer.data)

    def test_duplicate_name_is_409(self):
        data = {"name": "Pond 1", "location": "South", "fish_species": "Milkfish"}
        self.assertEqual(self.send(self.operator, "/ponds/new", data).status_code, 409)

    def test_edit_pond(self):
        data = {"name": "Renamed", "location": "North farm", "fish_species": "Tilapia"}
        self.send(self.operator, f"/ponds/{self.pond_id}/edit", data)
        row = fetch_one("SELECT name FROM ponds WHERE id = ?", (self.pond_id,))
        self.assertEqual(row["name"], "Renamed")

    def test_edit_missing_pond_is_404(self):
        self.assertEqual(self.operator.get("/ponds/999/edit").status_code, 404)

    def test_delete_asks_first_then_deletes(self):
        url = f"/ponds/{self.pond_id}/delete"
        self.assertIn(b"cannot be undone", self.operator.get(url).data)
        self.assertEqual(len(fetch_all("SELECT id FROM ponds")), 1)  # still there
        self.send(self.operator, url)
        self.assertEqual(len(fetch_all("SELECT id FROM ponds")), 0)

    def test_pond_with_readings_is_kept(self):
        self.add_reading()
        answer = self.send(self.operator, f"/ponds/{self.pond_id}/delete", follow_redirects=True)
        self.assertIn(b"has readings", answer.data)
        self.assertEqual(len(fetch_all("SELECT id FROM ponds")), 1)


class TestReadings(PageTestCase):
    def test_add_reading_without_alert(self):
        answer = self.send(self.caretaker, "/readings/new", GOOD)
        self.assertEqual(answer.status_code, 302)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 1)
        self.assertEqual(len(fetch_all("SELECT id FROM alerts")), 0)

    def test_low_oxygen_raises_alert(self):
        self.send(self.caretaker, "/readings/new", {**GOOD, "dissolved_oxygen": "2"})
        self.assertEqual(len(fetch_all("SELECT id FROM alerts")), 1)

    def test_value_exactly_on_limit_is_normal(self):
        self.send(self.caretaker, "/readings/new", {**GOOD, "dissolved_oxygen": "4"})
        self.assertEqual(len(fetch_all("SELECT id FROM alerts")), 0)

    def test_impossible_ph_shows_error(self):
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, "ph": "20"})
        self.assertEqual(answer.status_code, 400)
        self.assertIn(b"ph must be from 0 to 14", answer.data)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 0)

    def test_text_instead_of_number(self):
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, "ph": "abc"})
        self.assertEqual(answer.status_code, 400)

    def test_unknown_pond(self):
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, "pond_id": "99"})
        self.assertEqual(answer.status_code, 400)
        self.assertIn(b"does not exist", answer.data)

    def test_duplicate_reading_is_409(self):
        self.send(self.caretaker, "/readings/new", GOOD)
        self.assertEqual(self.send(self.caretaker, "/readings/new", GOOD).status_code, 409)

    def test_list_and_filter(self):
        self.add_reading()
        page = self.caretaker.get(f"/readings?pond={self.pond_id}").get_data(as_text=True)
        self.assertIn("2026-12-10 09:00:00", page)
        self.assertEqual(self.caretaker.get("/readings?page=-4").status_code, 200)

    def test_edit_reading_replaces_alerts(self):
        reading_id = self.add_reading()
        data = {**GOOD, "dissolved_oxygen": "1"}
        self.send(self.caretaker, f"/readings/{reading_id}/edit", data)
        self.assertEqual(len(fetch_all("SELECT id FROM alerts")), 1)
        self.send(self.caretaker, f"/readings/{reading_id}/edit", GOOD)
        self.assertEqual(len(fetch_all("SELECT id FROM alerts")), 0)

    def test_edit_form_shows_saved_time(self):
        reading_id = self.add_reading()
        page = self.caretaker.get(f"/readings/{reading_id}/edit").get_data(as_text=True)
        self.assertIn('value="2026-12-10T09:00"', page)

    def test_delete_reading(self):
        reading_id = self.add_reading()
        self.assertEqual(self.caretaker.get(f"/readings/{reading_id}/delete").status_code, 200)
        self.send(self.caretaker, f"/readings/{reading_id}/delete")
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 0)


class TestUpload(PageTestCase):
    def test_good_file(self):
        answer = self.upload(self.caretaker, HEADER + "1,2026-12-10 09:00,7.5,5,28,15\n")
        self.assertIn(b"<strong>1</strong> reading(s) saved", answer.data)

    def test_bad_rows_are_listed_with_reason(self):
        text = HEADER + "1,2026-12-10 09:00,7.5,5,28,15\n1,2026-12-10 10:00,99,5,28,15\n"
        answer = self.upload(self.caretaker, text).get_data(as_text=True)
        self.assertIn("Row 3", answer)
        self.assertIn("ph must be from 0 to 14", answer)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 1)

    def test_unknown_pond_and_duplicate_are_reported(self):
        text = HEADER + "99,2026-12-10 09:00,7.5,5,28,15\n"
        self.assertIn(b"does not exist", self.upload(self.caretaker, text).data)
        self.upload(self.caretaker, HEADER + "1,2026-12-10 09:00,7.5,5,28,15\n")
        again = self.upload(self.caretaker, HEADER + "1,2026-12-10 09:00,7.5,5,28,15\n")
        self.assertIn(b"already has a reading", again.data)

    def test_empty_file(self):
        self.assertEqual(self.upload(self.caretaker, "").status_code, 400)

    def test_header_only_saves_nothing(self):
        answer = self.upload(self.caretaker, HEADER)
        self.assertIn(b"<strong>0</strong> reading(s) saved", answer.data)

    def test_missing_columns(self):
        answer = self.upload(self.caretaker, "pond_id,ph\n1,7\n")
        self.assertEqual(answer.status_code, 400)
        self.assertIn(b"Missing columns", answer.data)

    def test_no_file_chosen(self):
        answer = self.send(self.caretaker, "/readings/upload", content_type="multipart/form-data")
        self.assertEqual(answer.status_code, 400)

    def test_file_that_is_not_text(self):
        answer = self.send(
            self.caretaker, "/readings/upload",
            {"file": (BytesIO(b"\xff\xfe\x00\x80"), "x.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(answer.status_code, 400)

    def test_file_over_one_megabyte(self):
        answer = self.upload(self.caretaker, "a" * 1_000_001)
        self.assertEqual(answer.status_code, 400)
        self.assertIn(b"larger than 1 MB", answer.data)

    def test_too_many_rows(self):
        row = "1,2026-12-10 09:00,7.5,5,28,15\n"
        with patch("pages.MAX_UPLOAD_ROWS", 2):
            answer = self.upload(self.caretaker, HEADER + row * 3)
        self.assertEqual(answer.status_code, 400)

    def test_blank_rows_are_skipped(self):
        answer = self.upload(self.caretaker, HEADER + ",,,,,\n1,2026-12-10 09:00,7.5,5,28,15\n")
        self.assertIn(b"<strong>0</strong> row(s) not saved", answer.data)


class TestLimits(PageTestCase):
    def test_list_shows_note(self):
        page = self.caretaker.get("/limits").get_data(as_text=True)
        self.assertIn("fisheries source", page)
        self.assertIn("Tilapia", page)

    def test_operator_changes_limit(self):
        self.send(self.operator, "/limits/dissolved_oxygen/edit", {"min": "5", "max": ""})
        row = fetch_one("SELECT * FROM limits WHERE measure = 'dissolved_oxygen'")
        self.assertEqual((row["min_value"], row["max_value"]), (5, None))

    def test_changed_limit_applies_to_new_readings(self):
        self.send(self.operator, "/limits/dissolved_oxygen/edit", {"min": "6", "max": ""})
        self.send(self.caretaker, "/readings/new", GOOD)  # oxygen 5 is now low
        self.assertEqual(len(fetch_all("SELECT id FROM alerts")), 1)

    def test_min_not_below_max(self):
        answer = self.send(self.operator, "/limits/ph/edit", {"min": "9", "max": "7"})
        self.assertEqual(answer.status_code, 400)

    def test_both_empty_is_refused(self):
        answer = self.send(self.operator, "/limits/ph/edit", {"min": "", "max": ""})
        self.assertEqual(answer.status_code, 400)

    def test_text_is_refused(self):
        answer = self.send(self.operator, "/limits/ph/edit", {"min": "low", "max": ""})
        self.assertIn(b"must be a number", answer.data)

    def test_unknown_measure(self):
        self.assertEqual(self.operator.get("/limits/color/edit").status_code, 404)

    def test_caretaker_cannot_edit(self):
        answer = self.send(self.caretaker, "/limits/ph/edit", {"min": "1", "max": "2"})
        self.assertEqual(answer.status_code, 403)


class TestUsers(PageTestCase):
    NEW = {"username": "Ana", "full_name": "Ana Cruz", "role": "caretaker", "password": "Example123"}

    def test_add_user_with_hashed_password(self):
        self.send(self.operator, "/users/new", self.NEW)
        row = fetch_one("SELECT * FROM users WHERE username = 'ana'")
        self.assertIsNotNone(row)
        self.assertNotEqual(row["password_hash"], "Example123")

    def test_short_password(self):
        answer = self.send(self.operator, "/users/new", {**self.NEW, "password": "abc"})
        self.assertEqual(answer.status_code, 400)

    def test_bad_role(self):
        answer = self.send(self.operator, "/users/new", {**self.NEW, "role": "admin"})
        self.assertEqual(answer.status_code, 400)

    def test_duplicate_username(self):
        self.send(self.operator, "/users/new", self.NEW)
        self.assertEqual(self.send(self.operator, "/users/new", self.NEW).status_code, 409)

    def test_edit_without_password_keeps_old_one(self):
        old = fetch_one("SELECT password_hash FROM users WHERE id = ?", (self.caretaker_id,))
        data = {"username": "helper", "full_name": "New Name", "role": "caretaker", "password": ""}
        self.send(self.operator, f"/users/{self.caretaker_id}/edit", data)
        row = fetch_one("SELECT * FROM users WHERE id = ?", (self.caretaker_id,))
        self.assertEqual(row["full_name"], "New Name")
        self.assertEqual(row["password_hash"], old["password_hash"])

    def test_operator_cannot_change_own_role(self):
        data = {"username": "boss", "full_name": "Boss", "role": "caretaker", "password": ""}
        answer = self.send(self.operator, f"/users/{self.operator_id}/edit", data)
        self.assertEqual(answer.status_code, 400)

    def test_operator_cannot_delete_self(self):
        answer = self.send(self.operator, f"/users/{self.operator_id}/delete", follow_redirects=True)
        self.assertIn(b"cannot delete your own account", answer.data)
        self.assertIsNotNone(fetch_one("SELECT id FROM users WHERE id = ?", (self.operator_id,)))

    def test_delete_other_user(self):
        self.send(self.operator, f"/users/{self.caretaker_id}/delete")
        self.assertIsNone(fetch_one("SELECT id FROM users WHERE id = ?", (self.caretaker_id,)))

    def test_password_is_not_sent_back(self):
        answer = self.send(self.operator, "/users/new", {**self.NEW, "role": "bad"})
        self.assertNotIn(b"Example123", answer.data)


class TestAlerts(PageTestCase):
    def setUp(self):
        super().setUp()
        reading_id = self.add_reading(oxygen=2)
        self.alert_id = execute(
            "INSERT INTO alerts (reading_id, message) VALUES (?, 'Low dissolved oxygen: 2.0 (minimum 4.0)')",
            (reading_id,),
        )

    def test_open_alerts_are_listed(self):
        self.assertIn(b"Low dissolved oxygen", self.caretaker.get("/alerts").data)

    def test_unknown_status_falls_back_to_open(self):
        self.assertEqual(self.caretaker.get("/alerts?status=zzz").status_code, 200)

    def test_operator_resolves_alert(self):
        self.send(self.operator, f"/alerts/{self.alert_id}/status", {"status": "resolved"})
        self.assertNotIn(b"Low dissolved oxygen", self.operator.get("/alerts").data)
        self.assertIn(b"Low dissolved oxygen", self.operator.get("/alerts?status=resolved").data)

    def test_bad_status(self):
        answer = self.send(self.operator, f"/alerts/{self.alert_id}/status", {"status": "x"})
        self.assertEqual(answer.status_code, 400)

    def test_caretaker_cannot_resolve(self):
        answer = self.send(self.caretaker, f"/alerts/{self.alert_id}/status", {"status": "resolved"})
        self.assertEqual(answer.status_code, 403)


class TestDashboard(PageTestCase):
    GOOD_WEATHER = {"ok": True, "max_temperature": 31.5, "rain_mm": 2.0}
    BAD_WEATHER = {"ok": False, "message": "Weather is unavailable right now."}

    def test_shows_weather(self):
        with patch("pages.get_weather", return_value=self.GOOD_WEATHER):
            page = self.caretaker.get("/").get_data(as_text=True)
        self.assertIn("31.5", page)

    def test_weather_failure_is_friendly(self):
        with patch("pages.get_weather", return_value=self.BAD_WEATHER):
            answer = self.caretaker.get("/")
        self.assertEqual(answer.status_code, 200)
        self.assertIn(b"Weather is unavailable", answer.data)

    def test_failing_weather_service_does_not_break_page(self):
        # Real get_weather with the network call failing.
        import requests

        with patch("services.weather.requests.get", side_effect=requests.Timeout):
            with patch.dict("services.weather._cache", clear=True):
                answer = self.caretaker.get("/")
        self.assertIn(b"Weather is unavailable", answer.data)

    def test_shows_open_alert_count(self):
        reading_id = self.add_reading(oxygen=2)
        execute("INSERT INTO alerts (reading_id, message) VALUES (?, 'Low oxygen')", (reading_id,))
        with patch("pages.get_weather", return_value=self.BAD_WEATHER):
            page = self.caretaker.get("/").get_data(as_text=True)
        self.assertIn("Open alerts: 1", page)

    def test_charts_have_alt_text(self):
        with patch("pages.get_weather", return_value=self.BAD_WEATHER):
            page = self.caretaker.get("/").get_data(as_text=True)
        self.assertEqual(page.count("<img"), 4)
        self.assertIn('alt="Line chart of Dissolved oxygen', page)

    def test_no_ponds(self):
        execute("DELETE FROM ponds")
        with patch("pages.get_weather", return_value=self.BAD_WEATHER):
            self.assertIn(b"no ponds yet", self.caretaker.get("/").data)

    def test_chart_is_a_png(self):
        self.add_reading()
        for measure in ("ph", "dissolved_oxygen", "temperature", "salinity"):
            answer = self.caretaker.get(f"/charts/{self.pond_id}/{measure}.png")
            self.assertEqual(answer.mimetype, "image/png")
            self.assertTrue(answer.data.startswith(b"\x89PNG"))

    def test_chart_without_readings(self):
        answer = self.caretaker.get(f"/charts/{self.pond_id}/ph.png")
        self.assertEqual(answer.mimetype, "image/png")

    def test_chart_with_one_sided_limit(self):
        execute("UPDATE limits SET min_value = NULL WHERE measure = 'ph'")
        self.add_reading()
        self.assertEqual(self.caretaker.get(f"/charts/{self.pond_id}/ph.png").status_code, 200)

    def test_chart_unknown_measure_or_pond(self):
        self.assertEqual(self.caretaker.get(f"/charts/{self.pond_id}/color.png").status_code, 404)
        self.assertEqual(self.caretaker.get("/charts/999/ph.png").status_code, 404)

    def test_chart_needs_login(self):
        self.assertEqual(self.visitor.get(f"/charts/{self.pond_id}/ph.png").status_code, 401)


class TestReportPage(PageTestCase):
    def test_shows_readings_of_the_day(self):
        self.add_reading("2026-12-10 09:00:00")
        self.add_reading("2026-12-11 09:00:00")
        page = self.operator.get("/report?date=2026-12-10").get_data(as_text=True)
        self.assertIn("2026-12-10 09:00:00", page)
        self.assertNotIn("2026-12-11 09:00:00", page)
        self.assertIn("1 reading(s)", page)

    def test_day_without_data(self):
        self.assertIn(b"No readings on this date", self.operator.get("/report?date=2020-01-01").data)

    def test_bad_date(self):
        answer = self.operator.get("/report?date=tomorrow")
        self.assertEqual(answer.status_code, 400)
        self.assertIn(b"must look like", answer.data)

    def test_no_date_means_today(self):
        self.assertEqual(self.operator.get("/report").status_code, 200)

    def test_csv_download(self):
        reading_id = self.add_reading(oxygen=2)
        execute("INSERT INTO alerts (reading_id, message) VALUES (?, 'Low dissolved oxygen')", (reading_id,))
        answer = self.operator.get("/report.csv?date=2026-12-10")
        self.assertEqual(answer.mimetype, "text/csv")
        self.assertIn("daily-report-2026-12-10.csv", answer.headers["Content-Disposition"])
        lines = answer.get_data(as_text=True).splitlines()
        self.assertEqual(lines[0], "pond,recorded_at,ph,dissolved_oxygen,temperature,salinity,alerts")
        self.assertIn("Pond 1,2026-12-10 09:00:00,7.5,2.0,28.0,15.0,Low dissolved oxygen", lines[1])

    def test_csv_with_bad_date(self):
        self.assertEqual(self.operator.get("/report.csv?date=nope").status_code, 400)

    def test_caretaker_cannot_export(self):
        self.assertEqual(self.caretaker.get("/report.csv").status_code, 403)
