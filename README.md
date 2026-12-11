# FocusLock

My Android phone stays locked until my Mac verifies I've studied for my daily target.

> Work in progress — built phase by phase. A full README with architecture diagram,
> screenshots and setup guide comes in Phase 8.

| Component | Status |
|---|---|
| [`backend/`](backend/) — FastAPI + PostgreSQL, study-day logic, OTP, events | Phase 1 ✅ |
| `mac-agent/` — active app/URL + on-device face detection, heartbeat | Phase 2 |
| `web/` — React dashboard | Phase 3 |
| `android/` — Kotlin lock (Device Owner + Lock Task Mode) | Phases 4–6 |

## Privacy

Face detection runs **entirely on the Mac**. Webcam images are never stored, uploaded, or
logged; the only thing that leaves the Mac is a number per minute (share of samples in which
a face was present).
