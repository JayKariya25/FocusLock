# FocusLock backend

FastAPI + PostgreSQL service that is the single source of truth for study days, verified
study minutes, and whether the phone should be locked.

## Run it locally

Requires [uv](https://docs.astral.sh/uv/) and Docker (or any PostgreSQL 16+).

```bash
cd backend
cp .env.example .env                       # then paste two generated secrets into it:
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # JWT_SECRET
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # OTP_PEPPER

docker compose up -d db db-test            # dev DB on :5432, throwaway test DB on :5433
uv sync                                    # installs Python 3.13 + deps into .venv
uv run alembic upgrade head
uv run python -m app.cli create-user --username jay
uv run uvicorn app.main:app --reload       # http://localhost:8000/docs
```

Run the tests (needs the `db-test` container, or set `TEST_DATABASE_URL`):

```bash
uv run pytest
uv run ruff check .
```

Python is pinned to **3.13** in `pyproject.toml`, `.python-version`, and the `Dockerfile`.

## How a study day works

```
05:00  day opens ─┬─ no debt  → PENDING, phone unlocked
                  └─ has debt → PENDING, phone locked ("carried debt"), counter not running
Start Day / scheduled time   → ACTIVE: phone locked, verified minutes count
verified ≥ required          → MET: phone unlocked
05:00 next day               → day stops counting; late minutes accepted until 05:15
05:15                        → day closes: MET, or MISSED with debt = required − verified
```

- `required = min(target + carried debt, cap)`; verified minutes pay the debt first, then the
  target (two progress bars). Debt above the cap is **written off** and kept for stats.
- Extra study beyond `required` is recorded but gives no credit for tomorrow.
- Minutes before the start don't count.
- **No auto-start.** A day starts only when you press Start Day or at a start time you set on
  the dashboard for **today or tomorrow** (one day at a time, never repeating). You can change
  or cancel it until it fires. A day nobody starts never locks the phone, but it still closes
  as MISSED with the whole requirement as debt, so the next morning starts locked.
- Rollover is lazy: every request runs `ensure_current_day()`, so no cron is needed and a
  sleeping host catches up correctly (each skipped day is missed; a scheduled one still
  counts as started at its time).

## Monthly report

`GET /reports/monthly` works the numbers out from stored days, minutes and events; nothing
extra is recorded. A month means study dates, so 02:00 on 1 March still belongs to February.

- **Daily average, best and worst day** use finished days only, missed ones included. Today is
  left out until it ends. The total study time does include today.
- **Met** includes today once its target is met; **missed** counts only finished days.
- **New debt** counts each missed minute once: a day's shortfall on its own target. Old debt
  that carries again isn't added again. The report also shows debt paid back, debt written
  off over the cap, and the debt owed now (this month) or at the end of the month (past months).
- **Calls** are counted from the phone's call log: silenced and blocked calls, contacts' calls
  that rang through, calls made to contacts, and emergency calls either way.
- **Top apps/domains:** browser minutes count under their domain, other minutes under the app.

## Anti-cheat on settings

Changes that make the lock **stricter apply immediately**; changes that **weaken** it are
stored in `pending_settings` and take effect from the **next study day**.

| Setting | Stricter direction |
|---|---|
| `daily_target_minutes`, `max_required_minutes`, `failsafe_minutes`, `face_presence_ratio`, `repeat_call_threshold` | higher |
| `emergency_unlock_minutes`, `otp_ttl_seconds`, `otp_max_attempts`, `otp_max_per_hour`, `face_sample_seconds`, `face_grace_seconds`, `repeat_call_window_seconds`, `late_heartbeat_grace_minutes` | lower |
| `payment_app_package` | cleared |
| `timezone`, `day_reset_time` | always next day (they move day boundaries) |

The allow/blocklist follows the same rule: adding a **block** or removing an **allow** is
immediate; adding an **allow** starts tomorrow and removing a **block** ends tonight.

## API overview (`/api/v1`, full schema at `/docs`)

| Who | Endpoint | Purpose |
|---|---|---|
| dashboard | `POST /auth/login` | username + password → session JWT |
| dashboard | `POST /pairing/codes` | one-time 10-min code for a Mac or phone |
| device | `POST /pairing/claim` | trade code for a long-lived device JWT |
| dashboard | `GET /devices`, `DELETE /devices/{id}` | list / revoke devices |
| any | `GET /state` | lock state, reason, two progress bars, `config_version` |
| dashboard | `POST /days/current/start` | Start Day |
| dashboard | `PUT`/`DELETE /days/{date}/scheduled-start` | set (`{"time": "10:00"}`) or cancel today's or tomorrow's start time |
| dashboard | `GET /days` | history incl. debt / written-off |
| dashboard | `/days/current/tasks`, `/tasks/{id}` | optional checklist |
| Mac agent | `POST /heartbeat` | batch of verified minutes (deduped per minute) |
| dashboard | `POST /emergency/otp` | reason (≥ 20 chars) → 6-digit code, 5 min |
| phone | `POST /emergency/redeem` | code → temporary unlock window |
| dashboard | `GET /unlock-events` | log book |
| dashboard | `GET /call-events` | calls screened while the phone was locked (only contacts' numbers are stored) |
| phone | `POST /events/sync` | offline queue: failsafe unlocks + call log |
| dashboard, phone | `GET /reports/monthly?month=YYYY-MM` | monthly report: study time, met/missed, debt, unlocks, calls, top apps/domains, per-day rows |
| any / dashboard | `GET/PATCH /settings`, `GET/POST/DELETE /rules`, `GET/POST/DELETE /contacts` | configuration |

## Security notes

- Passwords: Argon2. OTPs and pairing codes: HMAC-SHA256 with a server-side pepper, compared
  in constant time; an OTP is single-use, expires in 5 min, burns after 5 wrong tries, and at
  most 3 can be issued per hour.
- Device JWTs don't expire but are checked against `devices.revoked_at` on every request.
- Secrets only come from the environment (`.env`, never committed).
