# Fish Pond Water Alert

A Fish Pond Water Quality Log and Alert System: a web app that logs water readings, warns when a value is unsafe, and shows trends and a daily report.

**Live site:** https://fishpond-water-alert.onrender.com (the first visit can take about a minute, because the free server sleeps)

Case study CS-09, ELEC4-B, SY 2026-2027, 1st Semester.

**Contents:** [1 Title](#fish-pond-water-alert) · [2 Problem](#2-problem-objectives-and-users) · [3 Features](#3-features) · [4 Tech stack](#4-tech-stack-and-installed-modules) · [5 Architecture](#5-system-architecture) · [6 Pipeline](#6-pipeline) · [7 Course topics](#7-course-topics-map) · [8 REST API](#8-rest-api) · [9 External APIs](#9-external-apis) · [10 Installation](#10-installation-and-run) · [11 Environment variables](#11-environment-variables) · [12 Database](#12-database-sample-data-and-test-logins) · [13 Testing](#13-testing) · [14 Deployment](#14-deployment-and-free-tier-limits) · [15 AI slop comparison](#15-ai-slop-comparison) · [16 AI usage](#16-ai-usage-disclosure) · [17 Contributors](#17-contributors)

## 2. Problem, objectives and users

**Problem:** Fish pond operators check water quality irregularly, and a drop in dissolved oxygen can kill a whole harvest overnight.

**Objectives:**
- Log pH, dissolved oxygen, temperature and salinity, typed in or imported from CSV.
- Refuse impossible values and give the reason.
- Show an alert when a reading is outside its limits.
- Show trends and a daily report that can be downloaded.

**Users:**
- **Operator:** manages ponds, limits and users, resolves alerts, opens the report and runs the pipeline.
- **Caretaker:** records readings and views alerts.

## 3. Features

- Login with two roles
- Add, view, edit and delete ponds, readings and users
- CSV upload with a reason for every row that is not saved
- Alerts grouped by pond, with critical ones first
- Limits that an operator can edit
- Dashboard with today's weather and a trend chart for each measure
- Daily report on screen, as CSV, on paper and in the terminal (`python -m scripts.report_cli`)
- Pages that work on a phone

| Dashboard | Alerts |
|---|---|
| ![Dashboard with open alerts, ponds and weather](docs/screenshots/after/1-dashboard_desktop-1536x730.png) | ![Alerts grouped by pond](docs/screenshots/after/2-alerts_desktop-1536x730.png) |

| Readings | Daily report |
|---|---|
| ![Readings table with unsafe values marked](docs/screenshots/after/3-readings_desktop-1536x730.png) | ![Daily report for one date](docs/screenshots/after/7-report_desktop-1536x730.png) |

| Dashboard on a phone | Alerts on a phone |
|---|---|
| ![Dashboard on a phone](docs/screenshots/after/1-dashboard_mobile-390.png) | ![Alerts on a phone](docs/screenshots/after/2-alerts_mobile-390.png) |

All pictures are in [docs/screenshots](docs/screenshots).

## 4. Tech stack and installed modules

Python 3.11 or newer, Flask, SQLite, HTML and CSS templates, and a little plain JavaScript. There is no Node.js and no frontend framework.

| Installed module | Used for |
|---|---|
| Flask | Web server, pages and API |
| gunicorn | Runs Flask on Render |
| matplotlib | Chart images for browsers without JavaScript |
| python-dotenv | Reads the `.env` file |
| requests | Calls Open-Meteo |

The other modules in [requirements.txt](requirements.txt) are needed by these five. From Python itself we use `sqlite3`, `csv`, `json`, `datetime`, `pathlib` and `unittest`.

## 5. System architecture

```mermaid
flowchart TD
    U[Operator or caretaker in a browser] -->|HTTPS| R[Render: gunicorn]
    R --> F[Flask: pages.py, api.py, auth.py]
    F --> T[Templates, CSS and app.js]
    F --> M[Models: rules for each record]
    F --> P[Pipeline: six stages]
    M --> D[(SQLite through db.py)]
    P --> D
    F --> W[Weather service]
    W -->|HTTPS, 5-second timeout| O[Open-Meteo API]
```

The full picture has every layer, the deployment steps and two numbered flows: open `/architecture` on the site or [docs/architecture.html](docs/architecture.html) in a browser.

## 6. Pipeline

```mermaid
flowchart LR
    A[CSV files] --> B[Acquire]
    B --> C[Validate]
    C --> D[Clean]
    D --> E[Process: alerts]
    L[(Limits)] --> E
    E --> F[Store]
    F --> G[Serve: summary]
    F --> DB[(Database)]
    C -. rejected rows .-> H[Run log]
    D -. duplicates .-> H
    H --> P[Pipeline page]
    DB --> W[Dashboard]
    O[Open-Meteo API] --> S[Weather service: kept for 30 minutes]
    S --> W
```
Acquire → Validate → Clean → Process → Store → Serve.
Run it with `python -m pipeline.run`. See [docs/pipeline.md](docs/pipeline.md).

### Alert limits

| Value | Alert when |
|---|---|
| pH | below 6.5 or above 8.5 |
| Dissolved oxygen | below 4 mg/L |
| Temperature | below 22 or above 32 °C |
| Salinity | above 25 ppt |

A value exactly on a limit is normal. Operators can change the limits on the Limits page.

The pH, temperature and salinity limits are the warm-water fish ranges in the FAO document [1]. The table compares them with a source for each fish in our sample ponds:

| | Our limit | FAO, warm-water fish [1] | Tilapia | Milkfish | Catfish [5] |
|---|---|---|---|---|---|
| pH | 6.5 to 8.5 | 6.5 to 8.5 | best at 6 to 9 [2] | 7.5 to 8.3 [4] | 6 to 9 |
| Dissolved oxygen (mg/L) | at least 4 | at least 3 | above 3 for growth [3] | 4 to 8 [4], 5 recommended [3] | at least 3 |
| Temperature (°C) | 22 to 32 | 22 to 32 | 22 to 29 [3], grows best near 29 to 31 [2] | 26 to 32 [4] | best at 26 to 28 |
| Salinity (ppt) | up to 25 | 0 to 25 | grows well up to 15 [2] | 20 to 32 [4] | 10, tolerates 15 to 16 |

**Why the oxygen minimum is 4 mg/L:** milkfish needs the most oxygen of our three fish, and the SEAFDEC range for it starts at 4. FAO allows 3, so our alert comes earlier and leaves time to act. It is the point to act, not the ideal: the Philippine draft standard recommends 5 for milkfish.

**Known limitation:** all ponds share one set of limits. Milkfish live in saltier water than tilapia and catfish, so 25 ppt is too high for a farm with only tilapia or catfish. An operator of such a farm should lower it to about 15.

Sources:
1. FAO, Tilapia Lake Virus meeting document, Table 2, December 2018: https://www.fao.org/fi/static-media/MeetingDocuments/TiLV/dec2018/p5.pdf
2. Southern Regional Aquaculture Center, Tilapia: Life History and Biology, Publication 283: https://www.srac.msstate.edu/pdfs/Fact%20Sheets/283%20Tilapia-%20Life%20History%20and%20Biology.pdf
3. Philippine Bureau of Agriculture and Fisheries Standards, Good Aquaculture Practices for Milkfish and Tilapia, working draft, Tables b.1 and b.2: https://bafs.da.gov.ph/wp-content/uploads/2025/04/Working-draft_GAqP_Milkfish-and-Tilapia_for-Final-SC.pdf
4. SEAFDEC Aquaculture Department, Farming Milkfish, values for cage culture: https://www.seafdec.org.ph/milkfish/
5. FAO, African catfish, Table 3.II, guideline for hatcheries: https://www.fao.org/4/AC182E/AC182E03.htm

## 7. Course topics map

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
| Recursion | `pipeline/acquire.py` | `find_csv_files()` calls itself for each subfolder |
| File reading | `pipeline/acquire.py` | `read_csv()` |
| File writing | `pipeline/store.py`, `pipeline/serve.py` | `StoreStage.run()`, `ServeStage.run()` |
| `continue` | `pipeline/acquire.py` | `read_csv()` skips blank rows |
| `break` | `pipeline/run.py` | `run_pipeline()` stops after a failed stage |
| Sets | `pipeline/clean.py` | `seen` in `CleanStage.run()` |
| Tuples | `pipeline/process.py` | `DEFAULT_LIMITS` |
| Dictionaries | `pipeline/validate.py` | `POSSIBLE_RANGES`, `validate_reading()` |
| Custom exceptions | `pipeline/exceptions.py` | `InvalidReadingError`, `CsvFileError` |
| `try`, `except`, `else` | `pipeline/validate.py` | `ValidateStage.run()` |
| Inheritance | `pipeline/base.py` | Every stage extends `PipelineStage` |
| Polymorphism | `pipeline/run.py` | `run_pipeline()` calls `run()` on every stage, and each does its own work |
| External API and caching | `services/weather.py` | `get_weather()` |
| `input()` | `scripts/report_cli.py` | `main()` asks for a date |
| `while` loop, `break` and `continue` | `scripts/report_cli.py` | `main()` repeats until the user quits, and asks again after a wrong date |
| String formatting | `scripts/report_cli.py` | `print_report()` |
| Arithmetic operators | `pages.py` | `get_page()` works out the page numbers |
| Writing CSV text | `reports.py` | `report_to_csv()` |
| Reading an uploaded CSV | `pages.py` | `import_csv()` |
| Nested `try` and `except` | `pages.py` | `pond_form()`, `reading_form()` |
| Dictionaries and sorting with a function | `pages.py` | `alerts()` groups alerts by pond |
| Git and GitHub | This repository | Feature branches and pull requests from three accounts |

## 8. REST API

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
| GET | `/architecture` | Architecture page, no login needed |

## 9. External APIs

Open-Meteo (https://open-meteo.com) gives today's maximum temperature and rain.
No key is needed. `get_weather()` in `services/weather.py` runs on the server.
Calls time out after 5 seconds, and a good answer is kept for 30 minutes.
If the call fails, is refused for too many requests (429) or has missing data,
the Dashboard keeps working. It shows the last good answer if it is less than
6 hours old, or else "Weather is unavailable right now." After a failure the
app waits 5 minutes before asking again, so pages are not slowed down.

On the live site Open-Meteo sometimes answers 429, because Render's free plan
shares its internet address with other apps that use the same free limit.

## 10. Installation and run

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

## 11. Environment variables

Both are optional on your own computer. To set them, copy `.env.example` to `.env` and fill in the values. Git ignores `.env`, so never put real values in `.env.example`.

| Name | Purpose | If it is blank |
|---|---|---|
| `SECRET_KEY` | Signs the login cookie, so nobody can change it | A random key is used, and everyone is logged out when the server restarts |
| `DATABASE_PATH` | Location of the SQLite file | `fishpond.db` in the project folder |

To create a key: `python -c "import secrets; print(secrets.token_hex(32))"`

## 12. Database, sample data and test logins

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
| Manage users, open the daily report and run the pipeline | Yes | No |

Passwords are stored as salted scrypt hashes, never as plain text.

## 13. Testing

```powershell
python -m unittest discover -s tests -v
```

All 248 tests pass. They cover the pipeline stages, models, exceptions, database, API, pages, report and a mocked weather call. They use a temporary database, so the real one is never changed.

![The end of the test output: 248 tests, OK](docs/screenshots/test-results.png)

Full output: [docs/test-results.txt](docs/test-results.txt)

## 14. Deployment and free-tier limits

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

## 15. AI slop comparison

The first version an AI made is kept in the `ai-slop` branch and is never deployed. Its prompt was detailed and it reused our own models and database code, so its validation and security were already the same as in the final version. Most of our changes are in the screens.

| Before | After |
|---|---|
| ![First AI version of the Dashboard](docs/screenshots/before/1-dashboard_desktop-1536x730.png) | ![Final Dashboard](docs/screenshots/after/1-dashboard_desktop-1536x730.png) |
| ![First AI version of the Alerts page](docs/screenshots/before/2-alerts_desktop-1536x730.png) | ![Final Alerts page](docs/screenshots/after/2-alerts_desktop-1536x730.png) |

| Point | Before | After |
|---|---|---|
| Code structure | One pages.py. Screen parts are repeated in the templates | Shared screen parts in _ui.html, and number and alert formats in display.py |
| Readability | Shorter: 540 lines in pages.py and no JavaScript | Longer: about 850 lines in pages.py and 441 in app.js, in named sections |
| Validation | Forms and CSV rows are checked on the server | Same checks. The new date filters are checked too |
| Error handling | A wrong address shows plain text without a menu | A wrong address shows a normal page with the menu |
| Security | Roles, hashed passwords, form tokens and safe SQL | Same. The new sort links only accept a fixed list of columns |
| Accessibility | Labels, skip link and alt text, but alerts are plain text | Also an icon and a word for each alert level, and limits on keyboard focus |
| Responsiveness | On a phone the menu fills three rows and the alert text is cut off | On a phone the menu is one button and each alert fits the screen |
| Performance | Dashboard: 4 KB of HTML in 3 ms, then four chart images | Dashboard: 21 KB of HTML in 4 ms, then one small JSON file for the charts |
| Tests | 205 tests, all pass | 248 tests, all pass |
| Documentation | Short README. Its pipeline link was broken | Full README, pipeline document, architecture page and UI changelog |

Measured on December 12, 2026 on one laptop with the sample data. Times are the middle value of 15 requests. The phone pictures are in [docs/screenshots](docs/screenshots).

## 16. AI usage disclosure

Claude and Claude Code (Anthropic) helped with all parts of this project:

- **Pipeline and weather:** planning the tasks and writing the pipeline, weather service, tests and documentation.
- **Backend and data:** planning and writing the Flask app, database, login, API, domain classes, sample data, tests and deployment file.
- **Pages and documentation:** writing the pages, styles, charts, daily report, Architecture page, their tests and this README.

The team chose the features and role permissions, and is responsible for reviewing, testing and understanding the code.

## 17. Contributors

| Name | GitHub | Role |
|---|---|---|
| Khurt Calicdan | [KhurtSC](https://github.com/KhurtSC) | Member 1: Pipeline and Alerts |
| King Charles Arwin C. Volante | [codew-kicha](https://github.com/codew-kicha) | Member 2: Backend, Data and Deployment |
| Mark Allen Medrano | [Aizz27](https://github.com/Aizz27) | Member 3: Pages, Reports and Documentation |
