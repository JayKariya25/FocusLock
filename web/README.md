# FocusLock dashboard

React + Vite + TypeScript dashboard. All configuration happens here, and the Mac agent and
phone pick it up from the backend.

| Page | What it does |
|---|---|
| **Today** | Start Day (with the "Are you sure you want to start the day?" confirmation) or a start time for today or tomorrow (one-off, changeable until it fires), live lock state, **two progress bars** (yesterday's debt first, then today's target), optional task list |
| **Emergency** | Reason (≥ 20 characters) → 6-digit code shown once with a countdown; log book of every unlock (emergency, failsafe, target met) |
| **Rules** | Allow/blocklist for websites and Mac apps, quick-add for common study apps, a badge showing when each rule takes effect |
| **Settings** | Every setting. Before saving, each change is marked **applies now** (stricter) or **from tomorrow** (weaker). A scheduled change can be cancelled |
| **Contacts** | Emergency contacts (E.164 format), and the calls the phone screened while locked |
| **Devices** | One-time pairing codes for the Mac and phone (shows when the device has claimed the code), revoke |
| **Report** | The monthly report: studied hours, daily average, best/worst day, a per-day chart (studied vs required), days met/missed, debt (new, paid back, over the cap, owed), emergency unlocks with reasons, failsafe unlocks (flagged at the top), calls while locked, top apps and websites, and the month's day table. Replaces the old History page (`/history` redirects here). Recharts is loaded only when this page opens |

## Run it

```bash
cd web
npm install
npm run dev          # http://localhost:5173 — /api is proxied to http://localhost:8000
npm test             # Vitest + Testing Library, API mocked (no backend needed)
npm run typecheck
npm run build        # static files in dist/
```

The backend must be running for `npm run dev` (see [`../backend`](../backend)). Log in with the
user you created via `python -m app.cli create-user`.

- **Dev:** the browser only talks to the Vite server, which forwards `/api` to the backend, so
  no CORS setup is needed. Use `API_PROXY_TARGET=http://host:port npm run dev` for a different
  backend.
- **Production build:** set `VITE_API_URL` (see `.env.example`) if the API is on another origin,
  and add the dashboard's origin to the backend's `CORS_ORIGINS`. See
  [`docs/DEPLOYMENT.md`](../docs/DEPLOYMENT.md#3-dashboard).

## API types

`src/api/schema.d.ts` is generated from the backend's OpenAPI schema, so every request and
response is type-checked against the real API:

```bash
npm run gen:api      # with the backend running on :8000 (or API_SCHEMA_URL=…)
```

Regenerate after changing a backend schema. `npm run typecheck` then flags every place the
dashboard needs updating. The generator needs the TypeScript compiler API, so TypeScript is
pinned to 5.9 (TypeScript 7's native compiler doesn't expose it).

## Design notes

- **Session:** the login JWT (12 h) is kept in `sessionStorage`. It survives a reload and is
  cleared when the tab closes. A 401 sends you back to the login page.
- **Live progress:** `GET /state` is polled every 15 s and refetched when the tab regains focus.
  The Mac sends minutes once per minute, so push updates wouldn't add anything.
- **Times** are shown in the account's timezone (Settings → Timezone), not the browser's.
- **Anti-cheat preview:** [`src/lib/policy.ts`](src/lib/policy.ts) mirrors the backend's rules
  so the UI can say what happens before you save. The backend's answer is what's shown after
  saving.
- **The OTP** is only in memory on this page. The server stores a hash and can't show it again.
- **Styling:** Tailwind CSS 4. Light and dark mode follow the system.
