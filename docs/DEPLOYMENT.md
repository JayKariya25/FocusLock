# Deploying FocusLock

FocusLock is a single-user system with three deployable pieces:

| Piece | What it is | Where it can run |
|---|---|---|
| Backend | One Docker container (FastAPI). It runs the database migrations when it starts. | Any host that runs a Docker image and gives it HTTPS |
| Database | PostgreSQL (developed and tested on 18) | Any managed PostgreSQL |
| Dashboard | Static files (`web/dist/`) | Any static host, or behind the same domain as the API |

The Mac agent and the phone app are installed on your own devices and only need the
backend's HTTPS URL. This guide doesn't assume a particular provider.

## Before you start

- **HTTPS is required.** Release builds of the Android app refuse plain `http://`. Only debug
  builds allow it, and only for local testing.
- **The backend must be reachable from the phone's mobile data**, not only from your home
  Wi-Fi. If the phone can't reach it for 3 hours, the failsafe unlocks it (spec 4.5).
- **Free tiers that sleep are fine.** The backend has no cron job. Days roll over lazily on
  the next request, so a host that sleeps and wakes up catches up correctly. The phone polls
  every 60 s while locked, which usually keeps it awake anyway.

## 1. Database

Create a PostgreSQL database and copy its connection string. SQLAlchemy needs the
`postgresql+psycopg://` prefix:

```
postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require
```

The schema is created by Alembic when the container starts, so there's nothing else to run.

## 2. Backend container

Build from `backend/` (the image is also what `docker compose up --build` runs locally):

```bash
cd backend
docker build -t focuslock-api .
```

Set these environment variables on the host. They are the same names as
[`backend/.env.example`](../backend/.env.example). Don't upload a `.env` file and don't commit one.

| Variable | Value |
|---|---|
| `DATABASE_URL` | the connection string from step 1 |
| `JWT_SECRET` | a new random string: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `OTP_PEPPER` | another new random string (not the same as `JWT_SECRET`) |
| `CORS_ORIGINS` | JSON list with the dashboard's origin, e.g. `["https://focuslock.example.com"]` |
| `USER_TOKEN_TTL_MINUTES` | optional, default 720 (dashboard session length) |
| `PORT` | optional; set by most hosts automatically, default 8000 |

The container listens on `$PORT`, runs `alembic upgrade head`, then serves the API. Check it
works by opening `https://<api-host>/docs`.

Rotating `JWT_SECRET` logs the dashboard out and un-pairs every device: re-pair the phone
**while it's unlocked**, or it stays locked until the failsafe. Rotating `OTP_PEPPER` only
invalidates codes that haven't been used yet.

### Create your account

Run the account command once inside the container (most hosts have a "run command" or
"shell" option):

```bash
python -m app.cli create-user --username <you>
```

It asks for a password. There is no sign-up page on purpose.

## 3. Dashboard

Build it with the API's URL baked in, then upload `web/dist/` to any static host:

```bash
cd web
npm ci
VITE_API_URL=https://<api-host> npm run build
```

The dashboard uses client-side routes (`/report`, `/settings`, …), so configure the host to
serve `index.html` for unknown paths (often called "SPA fallback" or a rewrite to
`/index.html`). Add the dashboard's origin to the backend's `CORS_ORIGINS`.

If you serve the dashboard and the API from the **same origin** (a reverse proxy that sends
`/api/*` to the container and everything else to `dist/`), leave `VITE_API_URL` empty and
CORS isn't involved.

## 4. Devices

1. **Mac:** menu bar → *Pair this Mac…* → enter `https://<api-host>` and a pairing code from
   the dashboard's *Devices* page. See [`mac-agent/README.md`](../mac-agent/README.md#setup).
2. **Phone:** build a release APK and sign it with your own key. Keystores are gitignored;
   never commit one.

   ```bash
   cd android && ./gradlew assembleRelease     # app/build/outputs/apk/release/app-release-unsigned.apk
   keytool -genkeypair -keystore ~/focuslock.jks -alias focuslock -keyalg RSA -validity 10000
   $ANDROID_HOME/build-tools/37.0.0/apksigner sign --ks ~/focuslock.jks \
     --out focuslock.apk app/build/outputs/apk/release/app-release-unsigned.apk
   ```

   Pair it with `https://<api-host>`, then follow
   [Device Owner setup](../android/README.md#device-owner-setup). Read
   [`RECOVERY.md`](RECOVERY.md) first: a release build has no `adb` kill switch.

## Upgrading

Deploy the new image; migrations run on start. Update the **backend, Mac agent and phone
app together**. Older apps may not understand a newer `/state` response. For example, the
release that replaced auto-start renamed `auto_start_at` to `scheduled_start_at`, and a
Phase 7 phone app can't read the new response. A phone that can't sync stays locked until the
failsafe, so update it while it's unlocked.

## Backups

The database holds everything: settings, days, minutes, events. Use your provider's daily
backups. Nothing on the Mac or the phone needs backing up; they re-sync after pairing.
