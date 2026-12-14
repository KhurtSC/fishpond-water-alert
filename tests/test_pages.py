"""Tests for the pages: layout, forms, dashboard and report."""

import tempfile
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

    def test_menu_marks_the_current_page(self):
        page = self.operator.get(f"/ponds/{self.pond_id}/edit").get_data(as_text=True)
        self.assertIn('href="/ponds" aria-current="page"', page)
        self.assertEqual(page.count("aria-current"), 1)  # and not the dashboard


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
        self.assertIn(b"pH must be from 0 to 14", answer.data)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 0)

    def test_negative_values_are_refused(self):
        bad = {"ph": "-158", "dissolved_oxygen": "-98", "temperature": "-23", "salinity": "-44"}
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, **bad})
        self.assertEqual(answer.status_code, 400)
        page = answer.get_data(as_text=True)
        for message in ("pH must be from 0 to 14.", "Dissolved oxygen must be from 0 to 20 mg/L.",
                        "Temperature must be from -2 to 40 °C.", "Salinity must be from 0 to 45 ppt."):
            self.assertIn(message, page)
        for field in bad:
            self.assertIn(f'aria-describedby="{field}-hint {field}-error"', page)
        self.assertEqual(page.count('aria-invalid="true"'), 4)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 0)

    def test_one_bad_value_marks_only_its_field(self):
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, "salinity": "-44"})
        page = answer.get_data(as_text=True)
        self.assertEqual(page.count('aria-invalid="true"'), 1)
        self.assertIn('value="7.5"', page)

    def test_normal_values_are_saved(self):
        normal = {"ph": "7.2", "dissolved_oxygen": "8.5", "temperature": "18", "salinity": "35"}
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, **normal}, follow_redirects=True)
        self.assertEqual(answer.status_code, 200)
        self.assertNotIn(b"unusually", answer.data)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 1)

    def test_unusual_value_is_saved_with_a_warning(self):
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, "ph": "3.5"}, follow_redirects=True)
        page = answer.get_data(as_text=True)
        self.assertIn('class="flash warning"', page)
        self.assertIn("pH 3.50 is unusually low (below 4)", page)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 1)

    def test_empty_value_is_required_not_zero(self):
        answer = self.send(self.caretaker, "/readings/new", {**GOOD, "dissolved_oxygen": " "})
        self.assertEqual(answer.status_code, 400)
        self.assertIn(b"Dissolved oxygen is required.", answer.data)
        self.assertEqual(len(fetch_all("SELECT id FROM readings")), 0)

    def test_form_has_the_limits(self):
        page = self.caretaker.get("/readings/new").get_data(as_text=True)
        self.assertIn('min="0" max="14" step="0.01"', page)
        self.assertIn('min="0" max="20" step="0.1"', page)
        self.assertIn('min="-2" max="40" step="0.1"', page)
        self.assertIn('min="0" max="45" step="0.1"', page)
        self.assertIn('data-warn-below="4"', page)
        self.assertIn('data-warn-above="10"', page)
        self.assertNotIn('aria-invalid', page)

    def test_limits_follow_the_rules(self):
        with patch.dict("pipeline.validate.MEASURE_RULES",
                        salinity={"min": 0, "max": 350, "step": 0.1, "warn_below": None, "warn_above": None}):
            page = self.caretaker.get("/readings/new").get_data(as_text=True)
        self.assertIn('min="0" max="350" step="0.1"', page)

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


    def test_marked_values_show_their_limit(self):
        self.send(self.caretaker, "/readings/new", {**GOOD, "dissolved_oxygen": "2", "ph": "7.75"})
        page = self.caretaker.get("/readings").get_data(as_text=True)
        self.assertIn('data-tip="Low dissolved oxygen: min 4.0 mg/L"', page)
        self.assertEqual(page.count("data-tip"), 1)
        self.assertIn("7.75", page)
        self.assertIn("28.0", page)

    def test_date_filter(self):
        for day in ("08", "09", "10"):
            self.add_reading(f"2026-12-{day} 09:00:00")
        page = self.caretaker.get("/readings?start=2026-12-09&end=2026-12-09").get_data(as_text=True)
        self.assertIn("2026-12-09 09:00:00", page)
        self.assertNotIn("2026-12-08 09:00:00", page)
        self.assertNotIn("2026-12-10 09:00:00", page)

    def test_bad_date_filter_shows_error(self):
        for query in ("start=tomorrow", "start=2026-12-10&end=2026-12-01"):
            self.assertEqual(self.caretaker.get(f"/readings?{query}").status_code, 400, query)

    def test_sort_and_pages(self):
        for number in range(25):
            self.add_reading(f"2026-11-{number + 1:02} 09:00:00", oxygen=5 + number / 10)
        first = self.caretaker.get("/readings?sort=dissolved_oxygen&dir=asc").get_data(as_text=True)
        self.assertIn("1–20 of 25", first)
        self.assertIn("2026-11-01 09:00:00", first)
        last = self.caretaker.get("/readings?sort=dissolved_oxygen&dir=asc&page=99").get_data(as_text=True)
        self.assertIn("21–25 of 25", last)
        self.assertIn("2026-11-25 09:00:00", last)

    def test_unknown_sort_is_ignored(self):
        answer = self.caretaker.get("/readings?sort=id;DROP TABLE readings&dir=x")
        self.assertEqual(answer.status_code, 200)


class TestUpload(PageTestCase):
    def test_good_file(self):
        answer = self.upload(self.caretaker, HEADER + "1,2026-12-10 09:00,7.5,5,28,15\n")
        self.assertIn(b"<strong>1</strong> reading(s) saved", answer.data)

    def test_bad_rows_are_listed_with_reason(self):
        text = HEADER + "1,2026-12-10 09:00,7.5,5,28,15\n1,2026-12-10 10:00,99,5,28,15\n"
        answer = self.upload(self.caretaker, text).get_data(as_text=True)
        self.assertIn("Row 3", answer)
        self.assertIn("pH must be from 0 to 14", answer)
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


    def add_alert(self, message, pond_id=None):
        reading_id = self.add_reading(when=f"2026-12-01 00:00:{len(fetch_all('SELECT id FROM readings')):02}")
        if pond_id:
            execute("UPDATE readings SET pond_id = ? WHERE id = ?", (pond_id, reading_id))
        return execute("INSERT INTO alerts (reading_id, message) VALUES (?, ?)", (reading_id, message))

    def open_ids(self):
        return {row["id"] for row in fetch_all("SELECT id FROM alerts WHERE status = 'open'")}

    def test_old_messages_are_shown_as_ph(self):
        self.add_alert("Low ph: 6.1 (minimum 6.5)")
        page = self.caretaker.get("/alerts").get_data(as_text=True)
        self.assertIn("Low pH", page)
        self.assertIn("6.10", page)
        self.assertNotIn("Low ph", page)

    def test_message_in_another_format_is_still_shown(self):
        self.add_alert("Something <odd>")
        self.assertIn(b"Something &lt;odd&gt;", self.caretaker.get("/alerts").data)

    def test_filter_by_measure_and_pond(self):
        self.add_alert("Low ph: 6.1 (minimum 6.5)")
        page = self.caretaker.get("/alerts?measure=ph").get_data(as_text=True)
        self.assertIn("Low pH", page)
        self.assertNotIn("Low dissolved oxygen", page)
        self.assertIn("No open alerts match", self.caretaker.get("/alerts?pond=99").get_data(as_text=True))

    def test_resolve_all_for_one_pond(self):
        other_pond = execute("INSERT INTO ponds (name, location, fish_species) VALUES ('P2', 'x', 'y')")
        other = self.add_alert("Low ph: 6.1 (minimum 6.5)", other_pond)
        last = self.add_alert("High temperature: 33.5 (maximum 32.0)")
        unseen = self.add_alert("Low dissolved oxygen: 1.0 (minimum 4.0)")
        url = f"/ponds/{self.pond_id}/resolve-alerts"
        self.send(self.operator, url, {"last_id": last})
        self.assertEqual(self.open_ids(), {other, unseen})

    def test_resolve_all_respects_the_measure_filter(self):
        warm = self.add_alert("High temperature: 33.5 (maximum 32.0)")
        url = f"/ponds/{self.pond_id}/resolve-alerts"
        answer = self.send(self.operator, url, {"last_id": warm, "measure": "temperature"})
        self.assertIn("measure=temperature", answer.headers["Location"])
        self.assertEqual(self.open_ids(), {self.alert_id})

    def test_resolve_all_is_refused(self):
        url = f"/ponds/{self.pond_id}/resolve-alerts"
        self.assertEqual(self.send(self.caretaker, url, {"last_id": 99}).status_code, 403)
        self.assertEqual(self.send(self.operator, url).status_code, 400)
        self.assertEqual(self.send(self.operator, "/ponds/99/resolve-alerts", {"last_id": 1}).status_code, 404)
        self.assertEqual(self.open_ids(), {self.alert_id})

    def test_pond_status(self):
        self.assertIn(b"1 open alert", self.caretaker.get("/ponds").data)
        execute("DELETE FROM alerts")
        self.assertNotIn(b"open alert", self.caretaker.get("/ponds?view=grid").data)


class TestPipelinePage(PageTestCase):
    def run_now(self, source="data/raw"):
        with tempfile.TemporaryDirectory() as folder:
            with patch("pages.PIPELINE_SOURCE", source), patch("pages.PIPELINE_OUTPUT", folder):
                return self.send(self.operator, "/pipeline/run", follow_redirects=True).get_data(as_text=True)

    def test_empty_state(self):
        self.assertIn(b"has not run yet", self.operator.get("/pipeline").data)

    def test_run_now(self):
        page = self.run_now()
        self.assertIn("Pipeline run finished", page)
        self.assertNotIn("not timed", page)
        self.assertEqual(len(fetch_all("SELECT id FROM pipeline_runs")), 1)

    def test_failed_run(self):
        page = self.run_now("nothing.csv")
        self.assertIn("The file could not be read", page)
        self.assertIn("Not run", page)  # the stages after the failed one

    def test_run_from_before_timing(self):
        execute(
            "INSERT INTO pipeline_runs (run_at, stages, rejected, rejected_count)"
            " VALUES ('2026-12-10T09:00:00', ?, '[\"ph must be from 0 to 14\"]', 1)",
            ('[{"name": "acquire", "status": "ok", "records_in": 3, "records_out": 3, "errors": 0}]',),
        )
        page = self.operator.get("/pipeline").get_data(as_text=True)
        self.assertIn("not timed", page)
        self.assertIn("pH must be from 0 to 14", page)

    def test_caretaker_cannot_run(self):
        self.assertEqual(self.send(self.caretaker, "/pipeline/run").status_code, 403)
        self.assertEqual(self.operator.post("/pipeline/run").status_code, 403)  # no token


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
        self.assertEqual(page.count("<img"), 5)  # the logo and four charts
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

    def test_chart_data(self):
        self.add_reading("2026-12-10 09:00:00", oxygen=2)
        self.add_reading("2026-12-09 09:00:00", oxygen=5)
        data = self.caretaker.get(f"/charts/{self.pond_id}.json").json
        self.assertEqual(
            data["dissolved_oxygen"],
            {"low": 4, "high": None, "points": [["2026-12-09 09:00:00", 5], ["2026-12-10 09:00:00", 2]]},
        )
        self.assertEqual(self.caretaker.get("/charts/999.json").status_code, 404)
        self.assertEqual(self.visitor.get(f"/charts/{self.pond_id}.json").status_code, 401)

    def test_pond_tiles_show_the_worst_alert(self):
        reading_id = self.add_reading(oxygen=2)
        for message in ("Low ph: 6.1 (minimum 6.5)", "Low dissolved oxygen: 2.0 (minimum 4.0)"):
            execute("INSERT INTO alerts (reading_id, message) VALUES (?, ?)", (reading_id, message))
        with patch("pages.get_weather", return_value=self.BAD_WEATHER):
            page = self.caretaker.get("/").get_data(as_text=True)
        self.assertIn("Oxygen 2.0", page)
        self.assertIn("1 of 1 ponds need attention", page)

    def test_error_page(self):
        answer = self.caretaker.get("/nothing-here")
        self.assertEqual(answer.status_code, 404)
        self.assertIn(b"Page not found", answer.data)
        self.assertEqual(self.visitor.get("/nothing-here").status_code, 404)

    def test_chart_themes(self):
        self.add_reading(oxygen=2)
        url = f"/charts/{self.pond_id}/dissolved_oxygen.png"
        dark = self.caretaker.get(url).data
        self.assertNotEqual(dark, self.caretaker.get(f"{url}?theme=light").data)
        self.assertEqual(self.caretaker.get(f"{url}?theme=zzz").status_code, 200)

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
        self.assertIn(b"No readings on 2020-01-01", self.operator.get("/report?date=2020-01-01").data)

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


class TestProjectPages(PageTestCase):
    def test_architecture_needs_no_login(self):
        page = self.visitor.get("/architecture")
        self.addCleanup(page.close)
        self.assertEqual(page.status_code, 200)
        text = page.get_data(as_text=True)
        for word in ("Live", "Inactive", "Simulated", "Planned", "Open-Meteo", "Not built"):
            self.assertIn(word, text)
