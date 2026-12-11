"""Shared setup for tests that need the app or the database.

Import app from here (from tests.base import app), never straight from app.py.
"""

import atexit
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# app.py opens its database as soon as it is imported. This must come before
# the imports below, so the tests never touch the real database.
start_folder = tempfile.TemporaryDirectory()
atexit.register(start_folder.cleanup)
os.environ["DATABASE_PATH"] = str(Path(start_folder.name) / "start.db")

from app import app
from db import execute, init_db
from models.user import hash_password

PASSWORD = "Secret123!"
PASSWORD_HASH = hash_password(PASSWORD)  # made once, because hashing is slow


class AppTestCase(unittest.TestCase):
    """Gives every test a new database with two users and one pond."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = str(Path(folder.name) / "test.db")
        change = patch.dict(os.environ, {"DATABASE_PATH": path})
        change.start()
        self.addCleanup(change.stop)

        init_db()
        self.operator_id = self.add_user("boss", "operator")
        self.caretaker_id = self.add_user("helper", "caretaker")
        self.pond_id = execute(
            "INSERT INTO ponds (name, location, fish_species)"
            " VALUES ('Pond 1', 'North farm', 'Tilapia')"
        )
        self.visitor = app.test_client()  # not logged in
        self.operator = self.client_for(self.operator_id)
        self.caretaker = self.client_for(self.caretaker_id)

    def add_user(self, username, role):
        return execute(
            "INSERT INTO users (username, full_name, role, password_hash)"
            " VALUES (?, 'Test User', ?, ?)",
            (username, role, PASSWORD_HASH),
        )

    def client_for(self, user_id):
        """Return a browser that is already logged in as this user."""
        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = user_id
        return client
