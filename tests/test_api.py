import unittest
from unittest.mock import patch

from db import fetch_one, save_pipeline_run
from tests.base import PASSWORD, AppTestCase


class ApiTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.reading = {
            "pond_id": self.pond_id,
            "recorded_at": "2026-12-10 08:00",
            "ph": 7.5,
            "dissolved_oxygen": 6,
            "temperature": 29,
            "salinity": 15,
        }

    def add_reading(self, **changes):
        """Save a reading through the API and return the answer."""
        body = {**self.reading, **changes}
        response = self.caretaker.post("/api/readings", json=body)
        self.assertEqual(response.status_code, 201)
        return response.json

    def assert_error(self, response, status, code):
        """Check the status and the one error format used everywhere."""
        self.assertEqual(response.status_code, status)
        self.assertEqual(set(response.json), {"error"})
        self.assertEqual(set(response.json["error"]), {"code", "message"})
        self.assertEqual(response.json["error"]["code"], code)


class TestAccess(ApiTestCase):
    OPERATOR_ONLY = [
        ("GET", "/api/users"),
        ("GET", "/api/users/1"),
        ("POST", "/api/users"),
        ("PUT", "/api/users/1"),
        ("DELETE", "/api/users/1"),
        ("POST", "/api/ponds"),
        ("PUT", "/api/ponds/1"),
        ("DELETE", "/api/ponds/1"),
        ("PUT", "/api/alerts/1"),
        ("PUT", "/api/limits/ph"),
        ("GET", "/api/pipeline-runs"),
        ("GET", "/api/pipeline-runs/1"),
    ]
    BOTH_ROLES = [
        ("GET", "/api/ponds"),
        ("GET", "/api/ponds/1"),
        ("GET", "/api/readings"),
        ("GET", "/api/readings/1"),
        ("POST", "/api/readings"),
        ("PUT", "/api/readings/1"),
        ("DELETE", "/api/readings/1"),
        ("GET", "/api/alerts"),
        ("GET", "/api/alerts/1"),
        ("GET", "/api/limits"),
        ("GET", "/api/limits/ph"),
    ]

    def test_visitor_gets_401_everywhere(self):
        for method, url in self.OPERATOR_ONLY + self.BOTH_ROLES:
            with self.subTest(method=method, url=url):
                response = self.visitor.open(url, method=method)
                self.assert_error(response, 401, "not_logged_in")

    def test_caretaker_gets_403_for_operator_work(self):
        for method, url in self.OPERATOR_ONLY:
            with self.subTest(method=method, url=url):
                response = self.caretaker.open(url, method=method)
                self.assert_error(response, 403, "forbidden")

    def test_both_roles_can_open_the_lists(self):
        for client in (self.operator, self.caretaker):
            for name in ("ponds", "readings", "alerts", "limits"):
                with self.subTest(name=name):
                    self.assertEqual(client.get(f"/api/{name}").status_code, 200)

    def test_both_roles_can_manage_readings(self):
        for client in (self.operator, self.caretaker):
            response = client.post("/api/readings", json=self.reading)
            self.assertEqual(response.status_code, 201)
            url = f"/api/readings/{response.json['id']}"
            self.assertEqual(client.put(url, json=self.reading).status_code, 200)
            self.assertEqual(client.delete(url).status_code, 204)


class TestErrors(ApiTestCase):
    def test_missing_records(self):
        for method, url in [
            ("GET", "/api/users/999"),
            ("PUT", "/api/users/999"),
            ("DELETE", "/api/users/999"),
            ("GET", "/api/ponds/999"),
            ("PUT", "/api/ponds/999"),
            ("DELETE", "/api/ponds/999"),
            ("GET", "/api/readings/999"),
            ("PUT", "/api/readings/999"),
            ("DELETE", "/api/readings/999"),
            ("GET", "/api/alerts/999"),
            ("PUT", "/api/alerts/999"),
            ("GET", "/api/limits/oxygen"),
            ("PUT", "/api/limits/oxygen"),
            ("GET", "/api/pipeline-runs/999"),
            ("GET", "/api/unknown"),
        ]:
            with self.subTest(method=method, url=url):
                response = self.operator.open(url, method=method, json={})
                self.assert_error(response, 404, "not_found")

    def test_wrong_method(self):
        response = self.operator.post("/api/limits")
        self.assert_error(response, 405, "method_not_allowed")

    def test_body_must_be_a_json_object(self):
        for body in (b"", b"{broken", b"[1]", b"null"):
            with self.subTest(body=body):
                response = self.operator.post(
                    "/api/ponds", data=body, content_type="application/json"
                )
                self.assert_error(response, 400, "validation_error")

    def test_huge_number(self):
        response = self.operator.get("/api/ponds/99999999999999999999")
        self.assert_error(response, 400, "validation_error")

    def test_unexpected_error_hides_the_details(self):
        # assertLogs also checks that the real error reaches the server log.
        with patch("api.fetch_all", side_effect=RuntimeError("private details")):
            with self.assertLogs("app", level="ERROR"):
                response = self.operator.get("/api/ponds")
        self.assert_error(response, 500, "server_error")
        self.assertNotIn("private details", response.text)


class TestUsers(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user = {
            "username": "new_user",
            "full_name": "New User",
            "role": "caretaker",
            "password": "12345678",
        }

    def can_log_in(self, username, password):
        form = {"username": username, "password": password}
        return self.visitor.post("/login", data=form).status_code == 302

    def test_list_and_get(self):
        self.assertEqual(len(self.operator.get("/api/users").json), 2)
        user = self.operator.get(f"/api/users/{self.caretaker_id}").json
        self.assertEqual(user["username"], "helper")

    def test_created_user_can_log_in(self):
        response = self.operator.post("/api/users", json=self.user)
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", str(response.json))
        self.assertTrue(self.can_log_in("new_user", "12345678"))

    def test_wrong_values(self):
        for changes in (
            {"password": "1234567"},
            {"password": None},
            {"role": "admin"},
            {"username": "two words"},
            {"full_name": ""},
        ):
            with self.subTest(changes=changes):
                body = {**self.user, **changes}
                response = self.operator.post("/api/users", json=body)
                self.assert_error(response, 400, "validation_error")

    def test_duplicate_username(self):
        self.user["username"] = "HELPER"
        response = self.operator.post("/api/users", json=self.user)
        self.assert_error(response, 409, "duplicate")
        url = f"/api/users/{self.operator_id}"
        response = self.operator.put(url, json={**self.user, "role": "operator"})
        self.assert_error(response, 409, "duplicate")

    def test_update_without_password_keeps_the_old_one(self):
        del self.user["password"]
        url = f"/api/users/{self.caretaker_id}"
        response = self.operator.put(url, json=self.user)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["full_name"], "New User")
        self.assertTrue(self.can_log_in("new_user", PASSWORD))

    def test_update_password(self):
        url = f"/api/users/{self.caretaker_id}"
        self.assertEqual(self.operator.put(url, json=self.user).status_code, 200)
        self.assertFalse(self.can_log_in("new_user", PASSWORD))
        self.assertTrue(self.can_log_in("new_user", "12345678"))

    def test_delete(self):
        url = f"/api/users/{self.caretaker_id}"
        self.assertEqual(self.operator.delete(url).status_code, 204)
        self.assertEqual(self.operator.get(url).status_code, 404)

    def test_operator_cannot_lock_themselves_out(self):
        url = f"/api/users/{self.operator_id}"
        self.assert_error(self.operator.delete(url), 409, "conflict")
        response = self.operator.put(url, json=self.user)  # role is caretaker
        self.assert_error(response, 409, "conflict")


class TestPonds(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.pond = {
            "name": "Pond 2",
            "location": "South farm",
            "fish_species": "Milkfish",
        }
        self.url = f"/api/ponds/{self.pond_id}"

    def test_create_and_get(self):
        response = self.operator.post("/api/ponds", json=self.pond)
        self.assertEqual(response.status_code, 201)
        saved = self.caretaker.get(f"/api/ponds/{response.json['id']}").json
        self.assertEqual(saved["name"], "Pond 2")

    def test_missing_name(self):
        del self.pond["name"]
        for response in (
            self.operator.post("/api/ponds", json=self.pond),
            self.operator.put(self.url, json=self.pond),
        ):
            self.assert_error(response, 400, "validation_error")

    def test_duplicate_name(self):
        self.operator.post("/api/ponds", json=self.pond)
        for response in (
            self.operator.post("/api/ponds", json=self.pond),
            self.operator.put(self.url, json=self.pond),
        ):
            self.assert_error(response, 409, "duplicate")

    def test_update(self):
        response = self.operator.put(self.url, json=self.pond)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["location"], "South farm")

    def test_delete(self):
        self.assertEqual(self.operator.delete(self.url).status_code, 204)
        self.assertEqual(self.operator.get(self.url).status_code, 404)

    def test_pond_with_readings_is_kept(self):
        self.add_reading()
        self.assert_error(self.operator.delete(self.url), 409, "conflict")
        self.assertEqual(self.operator.get(self.url).status_code, 200)


class TestReadings(ApiTestCase):
    def test_normal_reading(self):
        saved = self.add_reading()
        self.assertEqual(saved["alerts"], [])
        self.assertEqual(saved["recorded_at"], "2026-12-10 08:00:00")
        self.assertEqual(len(self.caretaker.get("/api/readings").json), 1)
        url = f"/api/readings/{saved['id']}"
        self.assertEqual(self.caretaker.get(url).json, saved)

    def test_unsafe_reading_raises_alerts(self):
        saved = self.add_reading(dissolved_oxygen=2, ph=9)
        self.assertEqual(len(saved["alerts"]), 2)

    def test_value_on_the_limit_is_normal(self):
        saved = self.add_reading(dissolved_oxygen=4, ph=8.5)
        self.assertEqual(saved["alerts"], [])

    def test_wrong_values(self):
        for changes in (
            {"ph": 14.1},
            {"ph": "abc"},
            {"ph": None},
            {"recorded_at": "yesterday"},
            {"pond_id": 0},
            {"pond_id": 999},
        ):
            with self.subTest(changes=changes):
                body = {**self.reading, **changes}
                response = self.caretaker.post("/api/readings", json=body)
                self.assert_error(response, 400, "validation_error")

    def test_possible_range_boundary(self):
        self.assertEqual(self.add_reading(ph=14)["ph"], 14)

    def test_duplicate(self):
        self.add_reading()
        second = self.add_reading(recorded_at="2026-12-10 09:00")
        response = self.caretaker.post("/api/readings", json=self.reading)
        self.assert_error(response, 409, "duplicate")
        url = f"/api/readings/{second['id']}"
        response = self.caretaker.put(url, json=self.reading)
        self.assert_error(response, 409, "duplicate")

    def test_update_replaces_the_alerts(self):
        saved = self.add_reading(dissolved_oxygen=2)
        url = f"/api/readings/{saved['id']}"
        body = {**self.reading, "temperature": 33}
        response = self.caretaker.put(url, json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json["alerts"], ["High temperature: 33.0 (maximum 32.0)"]
        )

    def test_update_with_wrong_value(self):
        saved = self.add_reading()
        url = f"/api/readings/{saved['id']}"
        response = self.caretaker.put(url, json={**self.reading, "ph": -1})
        self.assert_error(response, 400, "validation_error")
        self.assertEqual(self.caretaker.get(url).json, saved)

    def test_delete_removes_the_alerts_too(self):
        saved = self.add_reading(dissolved_oxygen=2)
        url = f"/api/readings/{saved['id']}"
        self.assertEqual(self.caretaker.delete(url).status_code, 204)
        self.assertEqual(self.caretaker.get(url).status_code, 404)
        self.assertIsNone(fetch_one("SELECT * FROM alerts"))


class TestAlerts(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.add_reading(dissolved_oxygen=2)
        self.alert = self.caretaker.get("/api/alerts").json[0]
        self.url = f"/api/alerts/{self.alert['id']}"

    def test_alert_shows_its_pond(self):
        self.assertEqual(self.alert["pond_id"], self.pond_id)
        self.assertEqual(self.alert["status"], "open")
        self.assertEqual(self.caretaker.get(self.url).json, self.alert)

    def test_resolve(self):
        response = self.operator.put(self.url, json={"status": "resolved"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.operator.get(self.url).json["status"], "resolved")

    def test_wrong_status(self):
        for body in ({"status": "closed"}, {}):
            with self.subTest(body=body):
                response = self.operator.put(self.url, json=body)
                self.assert_error(response, 400, "validation_error")


class TestLimits(ApiTestCase):
    def test_list_and_get(self):
        self.assertEqual(len(self.caretaker.get("/api/limits").json), 4)
        self.assertEqual(
            self.caretaker.get("/api/limits/dissolved_oxygen").json,
            {"measure": "dissolved_oxygen", "min": 4.0, "max": None},
        )

    def test_new_limit_is_used_for_new_readings_only(self):
        old = self.add_reading()
        response = self.operator.put("/api/limits/ph", json={"min": 7.6, "max": 9})
        self.assertEqual(response.status_code, 200)
        new = self.add_reading(recorded_at="2026-12-10 09:00")
        self.assertEqual(new["alerts"], ["Low ph: 7.5 (minimum 7.6)"])
        url = f"/api/readings/{old['id']}"
        self.assertEqual(self.caretaker.get(url).json["alerts"], [])

    def test_wrong_limits(self):
        for body in (
            {},
            {"min": 7},
            {"min": None, "max": None},
            {"min": 8, "max": 8},
            {"min": "7", "max": 8},
            {"min": 7, "max": 14.1},
        ):
            with self.subTest(body=body):
                response = self.operator.put("/api/limits/ph", json=body)
                self.assert_error(response, 400, "validation_error")


class TestPipelineRuns(ApiTestCase):
    def test_list_and_get(self):
        stage = {"name": "acquire", "status": "failed", "message": "No file"}
        log = {"run_at": "2026-12-10T08:00:00", "stages": [stage], "rejected": ["x"]}
        run_id = save_pipeline_run(log)
        run = self.operator.get(f"/api/pipeline-runs/{run_id}").json
        self.assertEqual(run, {"id": run_id, **log, "rejected_count": 1})
        self.assertEqual(self.operator.get("/api/pipeline-runs").json, [run])


if __name__ == "__main__":
    unittest.main()
