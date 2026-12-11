import unittest

from db import execute, fetch_one
from tests.base import PASSWORD, AppTestCase, app


class TestLogin(AppTestCase):
    def login(self, username, password):
        form = {"username": username, "password": password}
        return self.visitor.post("/login", data=form)

    def test_login_page(self):
        self.assertEqual(self.visitor.get("/login").status_code, 200)

    def test_login_works_for_both_roles(self):
        for username in ("boss", "helper"):
            with self.subTest(username=username):
                self.assertEqual(self.login(username, PASSWORD).status_code, 302)
                self.assertEqual(self.visitor.get("/").status_code, 200)

    def test_username_ignores_case_and_spaces(self):
        self.assertEqual(self.login(" BOSS ", PASSWORD).status_code, 302)

    def test_failed_logins_look_the_same(self):
        wrong_password = self.login("boss", "wrong")
        unknown_user = self.login("nobody", PASSWORD)
        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(unknown_user.status_code, 401)
        self.assertEqual(wrong_password.text, unknown_user.text)
        self.assertEqual(self.visitor.get("/").status_code, 401)

    def test_empty_form(self):
        self.assertEqual(self.visitor.post("/login").status_code, 401)

    def test_sql_injection_fails(self):
        self.assertEqual(self.login("' OR 1=1 --", "x").status_code, 401)

    def test_logout(self):
        self.login("boss", PASSWORD)
        self.assertEqual(self.visitor.post("/logout").status_code, 302)
        self.assertEqual(self.visitor.get("/").status_code, 401)

    def test_password_is_stored_as_a_hash(self):
        row = fetch_one("SELECT * FROM users WHERE username = 'boss'")
        self.assertNotIn(PASSWORD, tuple(row))
        self.assertTrue(row["password_hash"].startswith("scrypt:"))


class TestAccess(AppTestCase):
    def test_page_shows_the_login_form(self):
        response = self.visitor.get("/")
        self.assertEqual(response.status_code, 401)
        self.assertIn("<form", response.text)

    def test_health_needs_no_login(self):
        self.assertEqual(self.visitor.get("/health").json, {"status": "ok"})

    def test_deleted_user_loses_access(self):
        execute("DELETE FROM users WHERE id = ?", (self.caretaker_id,))
        self.assertEqual(self.caretaker.get("/").status_code, 401)

    def test_deleted_id_is_not_reused(self):
        execute("DELETE FROM users WHERE id = ?", (self.caretaker_id,))
        self.assertNotEqual(self.add_user("new", "operator"), self.caretaker_id)

    def test_role_change_works_at_once(self):
        self.assertEqual(self.caretaker.get("/api/users").status_code, 403)
        execute(
            "UPDATE users SET role = 'operator' WHERE id = ?", (self.caretaker_id,)
        )
        self.assertEqual(self.caretaker.get("/api/users").status_code, 200)

    def test_cookie_settings(self):
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertTrue(app.config["SESSION_COOKIE_HTTPONLY"])


if __name__ == "__main__":
    unittest.main()
