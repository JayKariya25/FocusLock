# FocusLock

[![CI](https://github.com/JayKariya25/FocusLock/actions/workflows/ci.yml/badge.svg)](https://github.com/JayKariya25/FocusLock/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**My Android phone stays locked until my Mac has verified that I studied for the day.**

I start the day from a web dashboard and the phone locks. A menu bar agent on the Mac counts a
minute as study only if a study app or website is in front **and** the webcam sees a face. The
face check runs on the Mac and no image is ever stored. When the verified minutes reach the
daily target, the phone unlocks itself. Minutes I miss become debt for the next day.

<p align="center">
  <img src="docs/images/start-day.gif" width="760"
       alt="Pressing Start Day on the dashboard locks the emulator; the lock screen shows progress and the emergency code field">
</p>

| Dashboard: today | Dashboard: monthly report |
|---|---|
| <img src="docs/images/dashboard-today.png" alt="Today page: phone locked, today's progress, tomorrow's start time, task list"> | <img src="docs/images/dashboard-report.png" alt="Report page: monthly totals, hours-per-day chart, failsafe warning"> |

| Phone: locked | Phone: monthly report |
|---|---|
| <img src="docs/images/phone-locked.png" width="270" alt="Phone lock screen: 5 h 10 min of 7 h studied, emergency code entry and emergency contacts"> | <img src="docs/images/phone-report.png" width="270" alt="Phone report screen: failsafe warning, monthly totals and the hours-per-day chart"> |

All screenshots use made-up demo data.

## How it works

```mermaid
flowchart LR
    subgraph mac ["Mac"]
        agent["Mac agent (Python, menu bar)<br/>front app + browser domain<br/>face detection on the Mac"]
    end
    subgraph server ["Server"]
        api["Backend (FastAPI)<br/>study-day state machine<br/>OTP, events, reports"]
        db[("PostgreSQL")]
    end
    web["Web dashboard<br/>(React + Vite)"]
    phone["Android app (Kotlin)<br/>Device Owner + Lock Task Mode<br/>call screening"]

    agent -- "heartbeat every 60 s:<br/>verified minutes only" --> api
    web -- "Start Day, settings,<br/>emergency code" --> api
    phone -- "polls lock state,<br/>syncs unlock + call events" --> api
    api --- db
```

1. **Start.** I press **Start Day** on the dashboard and confirm, or set a start time for
   today or tomorrow. The backend marks the day ACTIVE and the phone locks within seconds.
   Nothing starts on its own.
2. **Verify.** Every few seconds the Mac agent checks three things: the app in front (and the
   browser tab's domain) is on the allowlist, it isn't on the blocklist, and a face is in the
   camera. A minute counts if a face was there in ~70% of samples, and a gap of under 2
   minutes doesn't break the session. Each minute is sent once and deduplicated on the server.
3. **Unlock.** When `verified ≥ target + carried debt`, the backend reports *unlocked*. The
   phone picks that up on its next poll (every 60 s while locked) and leaves Lock Task Mode.
4. **Miss.** If the day ends short, the shortfall becomes tomorrow's debt and the phone starts
   the next day locked. A cap (default 10 h) keeps debt from locking me out forever.
5. **Emergencies.** I type a reason (at least 20 characters) on the dashboard and get a
   6-digit code that's valid for 5 minutes. Entering it on the phone unlocks it for 30 minutes,
   and the reason goes into the log. Calls from and to my emergency contacts and 112 always
   work. A contact who calls twice within 3 minutes rings through.
6. **Failsafe.** If the phone can't reach the backend for 3 hours, it unlocks itself and records
   a failsafe event, which the monthly report shows at the top.

### Anti-cheat, in brief

- Settings that make the lock **stricter** apply immediately. Settings that **weaken** it
  apply from the next day only, so they can't rescue today.
- All configuration is edited on the dashboard only; the phone and Mac just read it.
- On the phone, FocusLock is the Device Owner. Uninstall, safe boot, factory reset and the
  notification shade are blocked, and Lock Task Mode allows only FocusLock, one payment app
  and the dialer.

## Privacy

**Face detection runs entirely on the Mac. Webcam images are never stored, uploaded or
logged.** Each frame is analysed in memory for "face present: yes/no" and then discarded. Only
that yes/no per sample is kept, and per minute only the share of samples with a face leaves
the Mac. Window titles are never read, and browser URLs are cut down to their domain. Phone
numbers are uploaded only for saved emergency contacts; other callers are counted without
their number. Details: [`mac-agent/README.md`](mac-agent/README.md#privacy),
[`android/README.md`](android/README.md#security-and-privacy).

## Repository

| Folder | What's in it | Tech |
|---|---|---|
| [`backend/`](backend/) | API, study-day state machine, debt + cap, OTP, events, monthly report | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL |
| [`web/`](web/) | Dashboard: Start Day, live progress, emergency code, settings, rules, contacts, devices, report | React 19, Vite, TypeScript, TanStack Query, Tailwind, Recharts |
| [`mac-agent/`](mac-agent/) | Menu bar app that verifies study minutes | Python, PyObjC, AppleScript, MediaPipe, rumps |
| [`android/`](android/) | Lock screen, Device Owner policies, failsafe, call screening, report | Kotlin, Jetpack Compose, Retrofit, Room, WorkManager |
| [`docs/`](docs/) | [Recovery](docs/RECOVERY.md), [deployment](docs/DEPLOYMENT.md) | |

## Setup

Run everything locally first. Lock a phone only after you've tried it on the emulator and
read [**docs/RECOVERY.md**](docs/RECOVERY.md).

1. **Backend:** start PostgreSQL, run the migrations, create your account and run the API
   on `localhost:8000`. See [`backend/README.md`](backend/README.md#run-it-locally).
2. **Dashboard:** run `npm install && npm run dev` in `web/`, then log in at
   `localhost:5173`. See [`web/README.md`](web/README.md#run-it).
3. **Mac agent:** install it, grant Camera, Accessibility and Automation permissions, and pair
   it with a code from the dashboard's *Devices* page. See
   [`mac-agent/README.md`](mac-agent/README.md#setup).
4. **Phone:** first set up an emulator, install the debug build, pair it and make it Device
   Owner. See [`android/README.md`](android/README.md#build-and-run). Debug builds have an
   `adb` kill switch:

   ```bash
   adb shell am broadcast -a dev.focuslock.android.debug.KILL_SWITCH -p dev.focuslock.android
   ```
5. **Deploying for real:** one Docker container, managed PostgreSQL and static hosting for
   the dashboard. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

Secrets live in `.env` files, which are gitignored; each part has a `.env.example`.

## Tests

| Part | Command | What runs |
|---|---|---|
| Backend | `cd backend && uv run pytest` | 136 tests against a real PostgreSQL, with a frozen clock to walk through days, debt and rollover |
| Dashboard | `cd web && npm test` | 50 component tests (Vitest + Testing Library, API mocked) |
| Mac agent | `cd mac-agent && uv run pytest` | 71 tests: minute verification, face-ratio and grace rules, offline queue |
| Android | `cd android && ./gradlew testDebugUnitTest` | 107 JVM tests (Robolectric): lock decisions, failsafe, call screening, UI |

[CI](.github/workflows/ci.yml) runs all four on every push. It also runs Ruff, a TypeScript
typecheck and Android lint, builds the dashboard, and uploads a debug APK.

## How it was built

In eight phases, each tested before the next. All lock behaviour was tried on an emulator
before a real phone:

1. Backend core · 2. Mac agent · 3. Web dashboard · 4. Android app (no lock yet) ·
5. Android lock + recovery kill switch · 6. Call screening · 7. Monthly report ·
8. Polish: docs, screenshots, CI, and an optional start time instead of auto-start.

## License

[MIT](LICENSE)
