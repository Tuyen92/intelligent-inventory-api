# Intelligent Inventory API

Backend for the **Intelligent Inventory Dashboard** (Keyloop Technical Assessment, Scenario B).
Dealership managers can browse their stock, see which cars have been unsold for more than 90 days, and record what they plan to do about each one.

Built with Python, FastAPI, SQLAlchemy and PostgreSQL. This is the backend option of the assessment: the client layer is represented by the interactive OpenAPI page and the cURL examples below.

| Requirement | Where to find it |
|---|---|
| Inventory visualization: list, filter, search, sort, paginate | `GET /vehicles`, `GET /vehicles/{id}` |
| Aging stock identification (more than 90 days) | `is_aging` and `days_in_stock` on every vehicle, `GET /vehicles?aging=true`, `GET /dashboard/summary` |
| Actionable insights: record and keep a status or proposed action | `POST /vehicles/{id}/actions`, `GET /actions` |

## Quick start

You need **Python 3.12+**, **Docker** with Compose, and free ports **5432** and **8000**.

**1. Get the code and install the dependencies**

```bash
git clone https://github.com/Tuyen92/intelligent-inventory-api.git
cd intelligent-inventory-api
python -m venv .venv
```

| Windows (PowerShell) | macOS / Linux |
|---|---|
| `.venv\Scripts\Activate.ps1` | `source .venv/bin/activate` |

```bash
pip install -r requirements.txt
```

**2. Start PostgreSQL, create the tables, load the demo data**

```bash
docker compose up -d
alembic upgrade head
python -m scripts.seed
```

The first start of PostgreSQL takes a few seconds. If `alembic` cannot connect, wait a moment and run it again.

The seed creates 2 dealerships, 3 managers and 60 cars. It **deletes existing dealerships, managers, cars and actions first**. Car ages are relative to the day you run it, and each dealership always gets cars at exactly 89, 90, 91 and 92 days, so the 90-day rule is easy to check.

**3. Run the API**

```bash
uvicorn app.main:app
```

Open **http://localhost:8000/docs** to try every endpoint in the browser. Press `Ctrl+C` to stop.

The repository includes a `.env` file that matches `docker-compose.yml`, so there is nothing to configure for a local run.

## Configuration

Settings are read from environment variables or from `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | SQLAlchemy URL of the PostgreSQL database |
| `LOG_LEVEL` | `INFO` | Log level |
| `AGING_THRESHOLD_DAYS` | `90` | A car is aging when it has been in stock for **more than** this many days |
| `REQUEST_LOG_ENABLED` | `true` | Save each API call to the `request_logs` table |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `10` | Database connection pool |
| `DB_STATEMENT_TIMEOUT_MS` | `5000` | Queries that run longer than this are cancelled |

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/vehicles` | List, filter, search, sort and paginate |
| GET, PATCH | `/vehicles/{vehicle_id}` | Car detail with its active actions; edit the car |
| GET, PATCH | `/vehicles/by-vin/{vin}` | The same, looked up by VIN |
| GET | `/vehicles/{vehicle_id}/changes` | Edit history: field, old value, new value, who, when |
| GET, POST | `/vehicles/{vehicle_id}/actions` | Action history; record a new action (aging cars only) |
| DELETE | `/vehicles/{vehicle_id}/actions/{action_id}` | Withdraw an action. The row is kept for the history |
| GET | `/actions` | Actions of all cars, with filters |
| GET | `/dashboard/summary` | Stock and aging figures, for all dealerships or one |
| GET | `/dealerships`, `/dealerships/{id}`, `/dealerships/{id}/managers` | Reference data |
| GET | `/request-logs` | History of API calls |
| GET | `/health/live`, `/health/ready` | Is the process up; can it reach the database |

Filters for `GET /vehicles`: `q` (VIN, make or model), `dealership_id`, `make`, `model`, `status`, `aging`, `action_type`, `has_action`, `year_min`/`year_max`, `price_min`/`price_max`, `days_min`/`days_max`, plus `sort_by`, `order`, `page` and `page_size` (max 100).

Action types: `PRICE_REDUCTION_PLANNED`, `TRANSFER_PLANNED`, `AUCTION_PLANNED`, `PROMOTION_PLANNED`, `UNDER_REVIEW`.

### Examples

The IDs below are valid after the first seed of an empty database. Running the seed again creates new IDs; look them up with `GET /dealerships` and `GET /vehicles`. The ages of cars 4 and 5 are correct on the day you run the seed. On Windows, run these in Git Bash, or use the `/docs` page.

```bash
# Aging cars of dealership 1, oldest first
curl "http://localhost:8000/vehicles?dealership_id=1&aging=true&sort_by=days_in_stock&order=desc"

# Aging cars that nobody has planned anything for yet
curl "http://localhost:8000/vehicles?aging=true&has_action=false"

# Dashboard figures
curl "http://localhost:8000/dashboard/summary?dealership_id=1"

# Record an action. Car 5 is 91 days old, so it is aging and this returns 201
curl -X POST "http://localhost:8000/vehicles/5/actions" \
  -H "Content-Type: application/json" \
  -d '{"action_type": "PRICE_REDUCTION_PLANNED", "manager_id": 1, "note": "Reduce 5% this week"}'

# Car 4 is exactly 90 days old. It is not aging yet, so this returns 422
curl -X POST "http://localhost:8000/vehicles/4/actions" \
  -H "Content-Type: application/json" \
  -d '{"action_type": "UNDER_REVIEW", "manager_id": 1}'

# Change the price, then read the edit history
curl -X PATCH "http://localhost:8000/vehicles/5?manager_id=1" \
  -H "Content-Type: application/json" \
  -d '{"price": 750000000}'
curl "http://localhost:8000/vehicles/5/changes"
```

Not-found, conflict, business-rule and unexpected errors use the RFC 9457 problem format:

```json
{
  "type": "about:blank",
  "title": "Business rule violated",
  "status": 422,
  "detail": "Actions can only be recorded for aging vehicles; vehicle 4 is not aging: it has been in stock 90 days (aging is > 90)",
  "instance": "/vehicles/4/actions"
}
```

Malformed input is rejected by FastAPI with its standard 422 body, which lists each invalid field.

## Tests

With the database running and migrated:

```bash
pytest
```

There are 123 tests. Unit tests (`tests/unit`) cover the aging rule without a database. Integration tests (`tests/integration`) call the API against the real PostgreSQL database; each one runs inside a transaction that is rolled back, so your data does not change.

## Design in short

```mermaid
flowchart LR
    Client["Client<br/>(Swagger UI, cURL)"] -->|HTTP / JSON| MW
    subgraph API["FastAPI application"]
        MW["Middleware<br/>request ID, logging"] --> R["Routes<br/>HTTP and validation"]
        R --> S["Services<br/>business rules"]
        S --> P["Repositories<br/>SQL queries"]
    end
    P --> DB[("PostgreSQL")]
    MW -->|after the response| DB
    MW -->|JSON logs| Out["stdout"]
```

```
app/
  main.py            application, middleware
  config.py, db.py, errors.py, logging_config.py
  api/routes/        HTTP endpoints
  services/          business rules and use cases
  repositories/      database queries
  models/            database tables
  schemas/           request and response formats, input validation
migrations/          Alembic database migrations
scripts/seed.py      demo data
tests/unit, tests/integration
```

- **Aging** means unsold and in stock for more than 90 days: day 90 is not aging, day 91 is. Days are counted in the dealership's own timezone and calculated when you ask, so the result is never out of date.
- **Nothing is lost.** Withdrawn actions are kept with who withdrew them and when. Every edit of a car is saved in the same transaction as its history entry.
- **Concurrent changes are safe.** The car (or the action being withdrawn) is locked while its rules are checked and the change is saved.
- **Every request can be traced.** Each response has an `X-Request-ID` header. The same ID is in the JSON logs and in `GET /request-logs`.

### Assumptions and known limits

- The assessment does not ask for login, so there is none. `manager_id` is sent by the client; the API only checks that the manager exists and belongs to the car's dealership. Anyone who can reach the API can also read `/request-logs`.
- Cars, dealerships and managers are assumed to come from another system (here, the seed script), so there are no endpoints to create them.
- All prices are in one currency.
- Metrics and distributed tracing are not implemented. `request_logs` has no automatic clean-up.

## AI Collaboration Narrative

I used Claude Code, an AI coding agent, to build this API. I set the requirements and made the decisions; the AI wrote most of the code and tests.

### How I guided the AI

- **I gave it the problem, then one function at a time.** The AI had the assessment brief and my own breakdown of Scenario B into functions and sub-functions. We built the inventory list first, then aging identification, then actions. Dealership endpoints, edit history and the request log came later.
- **It had a structure to follow.** The project skeleton, configuration, first database schema and seed script were already in place, so new code had to fit existing layers and naming.
- **I asked "why" before accepting a design.** Some examples:
  - *One endpoint for both ID and VIN?* I asked whether merging them was best practice. We kept two, because each URL then has one clear meaning and one validation rule.
  - *Is the health endpoint needed?* I removed it at first because it did not serve a business function. After going through what it does for reliability, I put it back.
  - *What kind of history?* "History" turned out to mean two things: which API calls were made, and who changed which car. They became two separate features with different guarantees.

### How I checked its work

- **Automated tests** were written together with each feature. One of them caught a real bug: a newly recorded action was missing from the car's detail, because the ORM returned data it had already loaded.
- **A separate round of test cases.** I asked for a full list of manual test cases for every endpoint. Running them showed four bugs that the automated tests had missed:

  | Bug | Before | After |
  |---|---|---|
  | Numbers too large for the database column | 500 | 422 |
  | Text containing a NUL character | 500 | 422 |
  | Mixing dates with and without a timezone in a filter | 500 | Treated as UTC |
  | Blank make or model | Accepted | 422 |

  Each fix was made once in the shared input types, so it covers every endpoint, and has regression tests.
- **A check for completeness.** I asked what was still missing compared with the scenario, not only whether the code worked.

### How I ensured the final quality

- The full test suite passes (123 tests), and includes the 90/91-day boundary.
- The setup steps were run on a fresh copy of the repository with an empty database, to confirm that a reviewer can start from the committed files.
- The API was run with the database unreachable: it stayed up, `/health/ready` returned 503, and other requests failed with a clean error instead of hanging.

**What I take from it:** the AI was fast at writing code, but its first version passed its own tests and still had bugs. Asking for a second, independent way of checking the work was what found them.
