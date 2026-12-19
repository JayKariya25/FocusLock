# FocusLock

My Android phone stays locked until my Mac verifies I've studied for my daily target.

> Work in progress — built phase by phase. A full README with architecture diagram,
> screenshots and setup guide comes in Phase 8.

| Component | Status |
|---|---|
| [`backend/`](backend/) — FastAPI + PostgreSQL, study-day logic, OTP, events | Phase 1 ✅ |
| [`mac-agent/`](mac-agent/) — menu bar app: active app/domain + on-device face detection, heartbeat | Phase 2 ✅ |
| [`web/`](web/) — React dashboard: Start Day, live progress, emergency OTP, settings, rules, contacts, devices | Phase 3 ✅ |
| [`android/`](android/) — Kotlin + Compose app: pairing, live status, emergency code entry, offline queue | Phase 4 ✅ |
| [`android/`](android/) — the lock: Device Owner + Lock Task Mode, allowlist, policies, failsafe, debug kill switch ([recovery](docs/RECOVERY.md)) | Phase 5 ✅ |
| [`android/`](android/) — calls while locked: only emergency contacts in and out, repeat-call rule, 112 always | Phase 6 ✅ |
| [`web/`](web/) + [`android/`](android/) — monthly report: study time, met/missed, debt, unlocks, calls, top apps ([backend definitions](backend/README.md#monthly-report)) | Phase 7 ✅ |

## Privacy

Face detection runs **entirely on the Mac**. Webcam images are never stored, uploaded, or
logged: each frame is analysed in memory for "face present: yes/no" and discarded. Window
titles are never read, and browser URLs are reduced to their domain. Per verified minute,
only the timestamp, face-presence %, app name and domain leave the Mac. Details:
[`mac-agent/README.md`](mac-agent/README.md#privacy).
