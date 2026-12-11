"""Add sample data. Run with: python -m scripts.seed

Everything here is made up. Test logins (numbers 1 to 20 all work):
    operator1  / Operator123!
    caretaker1 / Caretaker123!
"""

from datetime import datetime, timedelta

from db import (
    fetch_all,
    fetch_one,
    get_connection,
    get_limits,
    init_db,
    save_pipeline_run,
    save_readings,
)
from models.pond import Pond
from models.reading import Reading
from models.user import hash_password, make_user

# How many users per role, ponds and pipeline runs to add. It is also the
# smallest number of readings we want.
AMOUNT = 20
PASSWORDS = {"operator": "Operator123!", "caretaker": "Caretaker123!"}

FIRST_NAMES = [
    "Ana", "Ben", "Carla", "Dino", "Ella", "Felix", "Gina", "Hugo", "Iris", "Jun"
]
LAST_NAMES = ["Ramos", "Santos", "Lopez", "Cruz"]
LOCATIONS = ["North farm", "South farm", "River side", "Coast side"]
SPECIES = ["Tilapia", "Milkfish", "Catfish"]

# Each unsafe reading gets one of these in place of its normal values.
UNSAFE_VALUES = [
    {"dissolved_oxygen": 2.8},
    {"ph": 9.1},
    {"temperature": 33.5},
    {"salinity": 27},
    {"ph": 6.1, "dissolved_oxygen": 3.2},
]


def count_rows(table):
    """Count the rows of a table. Only called with the fixed names below."""
    return fetch_one(f"SELECT COUNT(*) AS total FROM {table}")["total"]


def insert_all(sql, rows):
    """Add many rows in one go: either all are saved or none."""
    connection = get_connection()
    try:
        connection.executemany(sql, rows)
        connection.commit()
    finally:
        connection.close()


def add_ponds():
    """Add Pond 1 to Pond 20. The sample CSV uses ponds 1 to 4."""
    rows = []
    for number in range(AMOUNT):
        pond = Pond(
            f"Pond {number + 1}",
            LOCATIONS[number % len(LOCATIONS)],
            SPECIES[number % len(SPECIES)],
        )
        rows.append((pond.name, pond.location, pond.fish_species))
    # OR IGNORE skips a pond whose name is already there.
    insert_all(
        "INSERT OR IGNORE INTO ponds (name, location, fish_species) VALUES (?, ?, ?)",
        rows,
    )


def sample_values(number):
    """Return normal water values, or unsafe ones for every third reading."""
    values = {
        "ph": 7.0 + number % 5 * 0.25,
        "dissolved_oxygen": 5.0 + number % 4 * 0.5,
        "temperature": 26 + number % 5,
        "salinity": 10 + number % 8,
    }
    if number % 3 == 0:
        values.update(UNSAFE_VALUES[number // 3 % len(UNSAFE_VALUES)])
    return values


def add_readings():
    """Add one reading per pond for each of the last three days."""
    if count_rows("readings") >= AMOUNT:
        return
    limits = get_limits()
    ponds = fetch_all("SELECT id FROM ponds ORDER BY id")
    today = datetime.now().replace(hour=8, minute=0, second=0, microsecond=0)
    records = []
    for days_ago in (3, 2, 1):
        for pond in ponds:
            values = sample_values(len(records))
            values["pond_id"] = pond["id"]
            values["recorded_at"] = today - timedelta(days=days_ago)
            # Reading uses validate_reading and find_alerts, so the sample
            # alerts follow the same rules as real ones.
            records.append(Reading(values).to_record(limits))
    save_readings(records)


def sample_run(number):
    """Return a made-up log in the same shape as run_pipeline()."""
    run_at = datetime.now() - timedelta(days=AMOUNT - number)
    log = {"run_at": run_at.isoformat(timespec="seconds"), "rejected": []}
    if number == AMOUNT // 2:
        # One failed run, so the failed status can be shown too.
        message = "The file could not be read"
        log["stages"] = [{"name": "acquire", "status": "failed", "message": message}]
        return log

    day = run_at.date()
    wrong = number % 3
    duplicates = number % 2  # every second run had one duplicate
    log["rejected"] = [
        f"Pond {pond} at {day} 06:00: ph must be from 0 to 14"
        for pond in range(1, wrong + 1)
    ]
    if duplicates:
        log["rejected"].append(f"Pond 4 at {day} 06:00 is a duplicate")
    total = 20 + number
    valid = total - wrong
    unique = valid - duplicates
    log["stages"] = [
        {
            "name": name,
            "status": "ok",
            "records_in": records_in,
            "records_out": records_out,
            "errors": records_in - records_out,
        }
        for name, records_in, records_out in [
            ("acquire", total, total),
            ("validate", total, valid),
            ("clean", valid, unique),
            ("process", unique, unique),
            ("store", unique, unique),
            ("serve", unique, unique),
        ]
    ]
    return log


def add_pipeline_runs():
    """Add runs until there are 20. Adds nothing if they are already there."""
    for number in range(count_rows("pipeline_runs"), AMOUNT):
        save_pipeline_run(sample_run(number))


def add_users():
    """Add operator1 to operator20 and caretaker1 to caretaker20."""
    rows = []
    for role, password in PASSWORDS.items():
        # Hashing is slow on purpose, and 40 hashes could make a free server
        # give up while starting. The sample users of one role share a
        # password, so it is hashed once. Users added in the app get their own.
        password_hash = hash_password(password)
        for number in range(AMOUNT):
            first = FIRST_NAMES[number % len(FIRST_NAMES)]
            # The last name changes after every ten users, so names differ.
            last = LAST_NAMES[len(rows) // len(FIRST_NAMES)]
            user = make_user(
                role, f"{role}{number + 1}", f"{first} {last}", password_hash
            )
            rows.append((user.username, user.full_name, user.role, password_hash))
    # OR IGNORE skips a user whose username is already there.
    insert_all(
        "INSERT OR IGNORE INTO users (username, full_name, role, password_hash)"
        " VALUES (?, ?, ?, ?)",
        rows,
    )


def seed():
    """Add all sample data. Running it again adds only what is missing."""
    init_db()
    add_ponds()
    add_readings()
    add_pipeline_runs()
    # Last, because seed_if_empty looks at the users. If the server stops
    # halfway, the next start sees no users and finishes the work.
    add_users()


def seed_if_empty():
    """Called when the app starts. Free hosts can reset the database file."""
    if count_rows("users") == 0:
        seed()


if __name__ == "__main__":
    seed()
    for table in ("users", "ponds", "readings", "alerts", "pipeline_runs", "limits"):
        print(f"{table}: {count_rows(table)}")
