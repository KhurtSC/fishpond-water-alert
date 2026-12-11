import unittest

from models.alert import Alert
from models.exceptions import (
    AppError,
    AuthError,
    ConflictError,
    DuplicateError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from models.limit import Limit
from models.pond import Pond
from models.reading import Reading
from models.user import Caretaker, Operator, User, hash_password, make_user
from pipeline.process import DEFAULT_LIMITS


class TestExceptions(unittest.TestCase):
    def test_status_codes(self):
        expected = {
            AppError: 500,
            ValidationError: 400,
            AuthError: 401,
            ForbiddenError: 403,
            NotFoundError: 404,
            ConflictError: 409,
            DuplicateError: 409,
        }
        for exception, status in expected.items():
            with self.subTest(exception=exception.__name__):
                with self.assertRaises(AppError) as caught:
                    raise exception("details")
                self.assertEqual(caught.exception.status, status)
                self.assertEqual(str(caught.exception), "details")


class TestUser(unittest.TestCase):
    def test_role_decides_the_class(self):
        self.assertIsInstance(make_user("operator", "ana", "Ana", "x"), Operator)
        self.assertIsInstance(make_user("caretaker", "ben", "Ben", "x"), Caretaker)

    def test_unknown_role(self):
        for role in ("admin", "", None, ["operator"]):
            with self.subTest(role=role), self.assertRaises(ValidationError):
                make_user(role, "ana", "Ana", "x")

    def test_polymorphism(self):
        users = [Operator("ana", "Ana", "x"), Caretaker("ben", "Ben", "x")]
        self.assertEqual([user.can_manage_users() for user in users], [True, False])

    def test_operator_keeps_the_basic_permissions(self):
        basic = User("ana", "Ana", "x").permissions()
        self.assertLess(basic, Operator("ana", "Ana", "x").permissions())

    def test_username_is_cleaned(self):
        self.assertEqual(Operator(" Ana_1 ", "Ana", "x").username, "ana_1")

    def test_username_length_boundary(self):
        self.assertEqual(len(Operator("a" * 30, "Ana", "x").username), 30)
        with self.assertRaises(ValidationError):
            Operator("a" * 31, "Ana", "x")

    def test_wrong_usernames(self):
        for username in ("", "two words", "<b>", None, 5):
            with self.subTest(username=username), self.assertRaises(ValidationError):
                Operator(username, "Ana", "x")

    def test_password_is_hashed(self):
        password_hash = hash_password("Secret123!")
        self.assertNotIn("Secret123!", password_hash)
        user = Operator("ana", "Ana", password_hash)
        self.assertTrue(user.check_password("Secret123!"))
        self.assertFalse(user.check_password("secret123!"))

    def test_same_password_gets_different_hashes(self):
        self.assertNotEqual(hash_password("Secret123!"), hash_password("Secret123!"))

    def test_password_length_boundary(self):
        self.assertTrue(hash_password("12345678"))
        for password in ("1234567", "", None, 12345678):
            with self.subTest(password=password), self.assertRaises(ValidationError):
                hash_password(password)

    def test_hash_is_private(self):
        user = Operator("ana", "Ana", "the-hash")
        with self.assertRaises(AttributeError):
            getattr(user, "__password_hash")
        self.assertNotIn("the-hash", str(user.to_dict()))


class TestPond(unittest.TestCase):
    def test_to_dict(self):
        pond = Pond(" Pond 1 ", "North farm", "Tilapia", 7)
        self.assertEqual(
            pond.to_dict(),
            {
                "id": 7,
                "name": "Pond 1",
                "location": "North farm",
                "fish_species": "Tilapia",
            },
        )

    def test_missing_text(self):
        with self.assertRaises(ValidationError):
            Pond("Pond 1", " ", "Tilapia")

    def test_name_length_boundary(self):
        self.assertEqual(len(Pond("a" * 60, "North", "Tilapia").name), 60)
        with self.assertRaises(ValidationError):
            Pond("a" * 61, "North", "Tilapia")


class TestReading(unittest.TestCase):
    def setUp(self):
        self.values = {
            "pond_id": 1,
            "recorded_at": "2026-12-10T08:00",
            "ph": 7.5,
            "dissolved_oxygen": 6,
            "temperature": 29,
            "salinity": 15,
        }

    def test_to_dict(self):
        result = Reading(self.values, 3).to_dict()
        self.assertEqual(result["id"], 3)
        self.assertEqual(result["recorded_at"], "2026-12-10 08:00:00")

    def test_pipeline_error_is_converted(self):
        self.values["ph"] = 15
        with self.assertRaises(ValidationError) as caught:
            Reading(self.values)
        self.assertEqual(str(caught.exception), "ph must be from 0 to 14")

    def test_alert_boundary(self):
        self.values["dissolved_oxygen"] = 4
        self.assertEqual(Reading(self.values).to_record(DEFAULT_LIMITS)["alerts"], [])
        self.values["dissolved_oxygen"] = 3.9
        alerts = Reading(self.values).to_record(DEFAULT_LIMITS)["alerts"]
        self.assertEqual(len(alerts), 1)


class TestAlert(unittest.TestCase):
    def setUp(self):
        self.alert = Alert(1, 2, "Low ph", "open", 3, "2026-12-10 08:00:00")

    def test_resolve(self):
        self.alert.status = "resolved"
        self.assertEqual(self.alert.to_dict()["status"], "resolved")

    def test_wrong_status(self):
        with self.assertRaises(ValidationError):
            self.alert.status = "closed"
        self.assertEqual(self.alert.status, "open")


class TestLimit(unittest.TestCase):
    def test_one_side_may_be_empty(self):
        limit = Limit("dissolved_oxygen", 4, None)
        self.assertEqual(
            limit.to_dict(), {"measure": "dissolved_oxygen", "min": 4, "max": None}
        )

    def test_possible_range_boundary(self):
        self.assertEqual(Limit("ph", 0, 14).to_dict()["max"], 14)
        for low, high in ((-0.1, 14), (0, 14.1)):
            with self.subTest(low=low, high=high), self.assertRaises(ValidationError):
                Limit("ph", low, high)

    def test_wrong_limits(self):
        for low, high in ((None, None), (8, 8), (9, 8), ("7", 8), (True, 8)):
            with self.subTest(low=low, high=high), self.assertRaises(ValidationError):
                Limit("ph", low, high)


if __name__ == "__main__":
    unittest.main()
