# README parts: backend, data and deployment

Each heading gives the README section it belongs to.

## Course topics map (README section 7)

| Topic | File | Where |
|---|---|---|
| Variables, strings and numbers | `models/user.py` | `SHORTEST_PASSWORD`, `hash_password()` |
| Arithmetic operators | `scripts/seed.py` | `sample_values()`, `sample_run()` |
| Comments and docstrings | `db.py` | `init_db()`, `save_readings()` |
| Selection (`if`, `else`) | `auth.py` | `role_required()` |
| `for` loops | `db.py` | `save_readings()`, `insert_alerts()` |
| Lists | `db.py` | `saved` and `skipped` in `save_readings()` |
| Tuples | `db.py`, `models/alert.py` | `get_limits()`, `STATUSES` |
| Dictionaries | `models/user.py` | `ROLES`, `to_dict()` |
| Sets | `models/user.py` | `permissions()` joins two sets with `\|` |
| Functions and modules | `api.py` | Imports from `auth`, `db` and `models` |
| Decorators | `auth.py` | `login_required()`, `role_required()` |
| Custom exceptions | `models/exceptions.py` | `AppError` and its child classes |
| Raising exceptions | `models/checks.py` | `check_text()` |
| `try`, `except`, `else`, `finally` | `db.py` | `save_readings()` |
| Classes and constructors | `models/pond.py` | `Pond.__init__()` |
| Private and protected fields | `models/user.py` | `__password_hash`, `_username` |
| Properties | `models/alert.py` | `Alert.status` checks every new value |
| Inheritance | `models/user.py` | `Operator` and `Caretaker` extend `User` |
| Polymorphism | `models/user.py` | `Operator.permissions()` replaces `User.permissions()` |

These topics are shown in other parts of the project, not in the files above: file input and output, `continue` and recursion (`pipeline/acquire.py`), and `input()`, `while` and `break` (command-line report tool).

## REST API (README section 8)

- All addresses start with `/api`. Requests and answers use JSON.
- Log in first by sending the form fields `username` and `password` to `POST /login`. The browser or Postman keeps the session cookie.
- "Both" means operator and caretaker.

### Users

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| GET | `/api/users` | List all users | - | 200, list of users | Operator |
| GET | `/api/users/<id>` | Show one user | - | 200, user | Operator |
| POST | `/api/users` | Add a user | `{"username": "ana", "full_name": "Ana Cruz", "role": "caretaker", "password": "Example123"}` | 201, user | Operator |
| PUT | `/api/users/<id>` | Change a user. `password` is optional | `{"username": "ana", "full_name": "Ana Lopez", "role": "caretaker"}` | 200, user | Operator |
| DELETE | `/api/users/<id>` | Delete a user | - | 204, empty | Operator |

```json
{"id": 41, "username": "ana", "full_name": "Ana Cruz", "role": "caretaker",
 "permissions": ["manage_readings", "view_alerts", "view_limits", "view_ponds"]}
```

Operators cannot delete their own account or change their own role (409), so one operator always remains.

### Ponds

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| GET | `/api/ponds` | List all ponds | - | 200, list of ponds | Both |
| GET | `/api/ponds/<id>` | Show one pond | - | 200, pond | Both |
| POST | `/api/ponds` | Add a pond | `{"name": "Pond 21", "location": "North farm", "fish_species": "Tilapia"}` | 201, pond | Operator |
| PUT | `/api/ponds/<id>` | Change a pond | Same as POST | 200, pond | Operator |
| DELETE | `/api/ponds/<id>` | Delete a pond without readings | - | 204, empty | Operator |

```json
{"id": 21, "name": "Pond 21", "location": "North farm", "fish_species": "Tilapia"}
```

A pond that still has readings is kept (409), so its history is not lost by accident.

### Readings

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| GET | `/api/readings` | List all readings, newest first | - | 200, list of readings without `alerts` | Both |
| GET | `/api/readings/<id>` | Show one reading and its alerts | - | 200, reading | Both |
| POST | `/api/readings` | Add a reading and find its alerts | `{"pond_id": 1, "recorded_at": "2026-12-10 09:00", "ph": 7.5, "dissolved_oxygen": 2, "temperature": 29, "salinity": 15}` | 201, reading | Both |
| PUT | `/api/readings/<id>` | Change a reading and replace its alerts | Same as POST | 200, reading | Both |
| DELETE | `/api/readings/<id>` | Delete a reading and its alerts | - | 204, empty | Both |

```json
{"id": 61, "pond_id": 1, "recorded_at": "2026-12-10 09:00:00", "ph": 7.5,
 "dissolved_oxygen": 2.0, "temperature": 29.0, "salinity": 15.0,
 "alerts": ["Low dissolved oxygen: 2.0 (minimum 4.0)"]}
```

### Alerts

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| GET | `/api/alerts` | List all alerts, newest first | - | 200, list of alerts | Both |
| GET | `/api/alerts/<id>` | Show one alert | - | 200, alert | Both |
| PUT | `/api/alerts/<id>` | Set the status to `open` or `resolved` | `{"status": "resolved"}` | 200, alert | Operator |

```json
{"id": 25, "reading_id": 61, "pond_id": 1, "recorded_at": "2026-12-10 09:00:00",
 "message": "Low dissolved oxygen: 2.0 (minimum 4.0)", "status": "resolved"}
```

### Limits

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| GET | `/api/limits` | List all limits | - | 200, list of limits | Both |
| GET | `/api/limits/<measure>` | Show one limit | - | 200, limit | Both |
| PUT | `/api/limits/<measure>` | Change a limit | `{"min": 6.5, "max": 9}` | 200, limit | Operator |

```json
{"measure": "ph", "min": 6.5, "max": 9}
```

The measures are `ph`, `dissolved_oxygen`, `temperature` and `salinity`. Use `null` for no limit on one side. A new limit applies to readings added or changed afterwards.

### Pipeline runs

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| GET | `/api/pipeline-runs` | List all runs, newest first | - | 200, list of runs | Operator |
| GET | `/api/pipeline-runs/<id>` | Show one run | - | 200, run | Operator |

```json
{"id": 11, "run_at": "2026-12-01T08:00:00",
 "stages": [{"name": "acquire", "status": "failed", "message": "The file could not be read"}],
 "rejected": [], "rejected_count": 0}
```

A stage that worked has `records_in`, `records_out` and `errors` in place of `message`.

### Errors

Every error has the same format:

```json
{"error": {"code": "validation_error", "message": "ph must be from 0 to 14"}}
```

| Status | Code | When |
|---|---|---|
| 400 | `validation_error` | A value is missing, wrong or not JSON |
| 401 | `not_logged_in` | Nobody is logged in |
| 403 | `forbidden` | The user's role may not do this |
| 404 | `not_found` | The record or address does not exist |
| 405 | `method_not_allowed` | The address does not support this method |
| 409 | `duplicate` | A username, pond name or reading already exists |
| 409 | `conflict` | The change is not possible now, such as deleting a pond with readings |
| 500 | `server_error` | Unexpected error. Details appear only in the server log |

### Other addresses

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Answers `{"status": "ok"}`. Used by the host |
| GET, POST | `/login` | Login form |
| POST | `/logout` | Ends the session |

## Installation and run (README section 10)

You need Python 3.11 or newer and Git. These commands are for Windows PowerShell:

```powershell
git clone https://github.com/KhurtSC/fishpond-water-alert.git
cd fishpond-water-alert
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip list
python -m unittest discover -s tests -v
python -m flask run
```

On macOS or Linux, activate with `source .venv/bin/activate`.

Open http://127.0.0.1:5000/login. The first start creates the database and fills it with sample data.

| Problem | Solution |
|---|---|
| `No module named flask` | Activate the virtual environment. The prompt must start with `(.venv)` |
| `An attempt was made to access a socket...` | Port 5000 is in use. Run `python -m flask run --port 5001` |
| You want to start again with new sample data | Stop the server, delete `fishpond.db` and start the server again |

## Environment variables (README section 11)

Both are optional on your own computer. To set them, copy `.env.example` to `.env` and fill in the values. Git ignores `.env`, so never put real values in `.env.example`.

| Name | Purpose | If it is blank |
|---|---|---|
| `SECRET_KEY` | Signs the login cookie, so nobody can change it | A random key is used, and everyone is logged out when the server restarts |
| `DATABASE_PATH` | Location of the SQLite file | `fishpond.db` in the project folder |

To create a key: `python -c "import secrets; print(secrets.token_hex(32))"`

## Database, sample data and test logins (README section 12)

The app uses SQLite through Python's built-in `sqlite3` module. `init_db()` in `db.py` creates the tables.

```mermaid
erDiagram
    ponds ||--o{ readings : has
    readings ||--o{ alerts : raises
```

| Table | Columns |
|---|---|
| `users` | `id`, `username` (unique), `full_name`, `role`, `password_hash` |
| `ponds` | `id`, `name` (unique), `location`, `fish_species` |
| `readings` | `id`, `pond_id`, `recorded_at`, `ph`, `dissolved_oxygen`, `temperature`, `salinity`. One reading per pond and time |
| `alerts` | `id`, `reading_id`, `message`, `status` |
| `pipeline_runs` | `id`, `run_at`, `stages` (JSON), `rejected` (JSON), `rejected_count` |
| `limits` | `measure`, `min_value`, `max_value`. Empty means no limit on that side |

**Sample data:** `python -m scripts.seed` adds 20 operators, 20 caretakers, 20 ponds, 60 readings, 24 alerts and 20 pipeline runs. It is safe to run twice. The app also runs it at startup when there are no users. All data is made up.

**Test logins:**

| Role | Username | Password |
|---|---|---|
| Operator | `operator1` to `operator20` | `Operator123!` |
| Caretaker | `caretaker1` to `caretaker20` | `Caretaker123!` |

| Action | Operator | Caretaker |
|---|---|---|
| View ponds, readings, alerts and limits | Yes | Yes |
| Add, change and delete readings | Yes | Yes |
| Resolve alerts | Yes | No |
| Change ponds and limits | Yes | No |
| Manage users and view pipeline runs through the API | Yes | No |

Passwords are stored as salted scrypt hashes, never as plain text.

## Deployment and free-tier limits (README section 14)

The app is set up for a free Render web service through `render.yaml`.

| Setting | Value |
|---|---|
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn app:app --workers 1` |
| Health check | `/health` |
| `PYTHON_VERSION` | `3.13.7` |
| `SECRET_KEY` | Created by Render |

Limits of the free plan (https://render.com/docs/free):

- **The data resets.** The SQLite file is lost every time the service restarts, redeploys or goes to sleep. The app then fills a new database with the sample data.
- **The site sleeps** after 15 minutes without visitors. The next visit takes about one minute.
- **The plan includes 750 hours per month**, and it has no permanent disk.

## AI usage disclosure (README section 16)

Claude Code (Anthropic) helped plan and write the Flask app, database, login, API, domain classes, sample data, tests, deployment file and this document. The team chose the features and role permissions, and is responsible for reviewing, testing and understanding the code.
