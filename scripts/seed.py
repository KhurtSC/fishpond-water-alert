"""Add sample data. Run with: python -m scripts.seed"""

from werkzeug.security import generate_password_hash

from db import get_connection, init_db

# TEMP: Member 2 replaces this short version with the full sample data in
# Phase C. All names and passwords are made up.
USERS = [
    ("operator1", "Test Operator", "operator", "Operator123!"),
    ("caretaker1", "Test Caretaker", "caretaker", "Caretaker123!"),
]
# data/raw/readings.csv uses ponds 1 to 4.
PONDS = ["Pond 1", "Pond 2", "Pond 3", "Pond 4"]


def seed():
    """Add the test logins and ponds. Running it twice adds nothing new."""
    init_db()
    connection = get_connection()
    try:
        for username, full_name, role, password in USERS:
            connection.execute(
                "INSERT OR IGNORE INTO users (username, full_name, role, password_hash)"
                " VALUES (?, ?, ?, ?)",
                (username, full_name, role, generate_password_hash(password)),
            )
        for name in PONDS:
            connection.execute(
                "INSERT OR IGNORE INTO ponds (name, location, fish_species)"
                " VALUES (?, ?, ?)",
                (name, "Sample farm", "Tilapia"),
            )
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    seed()
    print("Sample data is ready.")
