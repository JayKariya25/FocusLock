# FocusLock Mac agent

A menu bar app that decides, minute by minute, whether I'm actually studying, and sends the
verified minutes to the backend. Once the minutes reach today's requirement, the phone unlocks.

## Privacy

- **Face detection runs entirely on this Mac** (MediaPipe BlazeFace, bundled model).
- **Webcam images are never stored, uploaded, or logged.** A frame exists only in memory long
  enough to answer "is a face present?" and is then discarded. The only output is a boolean.
  A test (`tests/test_privacy.py`) fails if code that writes or encodes images is ever added.
- **Window titles are never read.** For browsers, the tab URL is reduced to its domain right
  away. Paths and query strings are never kept.
- **What leaves the Mac, per verified minute:** timestamp, face-presence % (0–100), app bundle
  ID and name, and domain.
- The camera is only on while the day is being counted **and** an allowed app is in front. It's
  released 30 s after that stops. The green camera light tells you when it's on.

## When does a minute count?

The agent takes a sample every `face_sample_seconds` (8 s by default; every setting here
comes from the dashboard). Each sample records the frontmost app, the browser's domain, and
whether a face is present. When the minute ends, it is classified:

| Result | Condition |
|---|---|
| ❌ rejected | any **blocklisted** sample, or an allowed app/domain in **< 70%** of the expected samples (paused or asleep time counts against it) |
| ✅ verified | activity OK **and** a face in **≥ 70%** (`face_presence_ratio`) of samples |
| ⏳ candidate | activity OK, too little face. It may still count through the grace period |

**Face grace (strict, retroactive).** Leaving your desk for **less than 2 minutes**
(`face_grace_seconds`) doesn't break the session. A run of candidate minutes counts only if:

- a verified minute comes right before it and right after it,
- it's at most 2 minutes long, and
- no single face-absent stretch reaches 2 minutes.

Otherwise **none** of those minutes count. Because of this, candidate minutes are held back
(up to ~2 min) until the outcome is known.

**Rules:**

- Blocklist beats allowlist.
- When a browser is in front, only the domain decides. Allowlisting "Chrome" doesn't allow
  YouTube.
- `leetcode.com` also matches `us.leetcode.com`.
- Unknown apps don't count, and neither do unreadable URLs or non-web pages (`file://`,
  `chrome://`).
- Unsupported browsers never count. Firefox, Opera, Vivaldi, Zen and Orion can't report
  their tab URL.
- Supported browsers: **Safari, Chrome, Arc, Brave, Edge**.
- A locked screen, screensaver or sleeping display never counts.

**When the agent records:** only while the day is ACTIVE or MET (minutes after MET are kept
for stats only), or once the auto-start time has passed. Before Start Day it records nothing.
If the backend has been unreachable for over 5 minutes, it keeps recording and queues the
minutes in SQLite. The backend then decides what counts and accepts late minutes until the
day closes (05:15).

## Setup

Requires macOS 13+, [uv](https://docs.astral.sh/uv/), the Xcode command line tools (for
`clang`), and a running backend (see [`../backend`](../backend)).

```bash
cd mac-agent
uv sync                                  # Python 3.13 + deps into .venv
uv run pytest                            # 70 tests, no camera needed
scripts/build_app.sh                     # builds ~/Applications/FocusLock Agent.app
scripts/build_app.sh --login             # same, and start it at login
open ~/Applications/"FocusLock Agent.app"
```

On first launch it:

1. **Asks for Camera access.** Click Allow.
2. **Opens "Pair this Mac…".** Enter the backend URL and a code from the dashboard.
   (Until the dashboard exists in Phase 3, get one from `POST /api/v1/pairing/codes`.)
3. **Asks for Automation access** the first time each browser is in front. Click OK.

Why an `.app`? macOS only grants camera access to an app bundle with a usage description. A
plain Python process started at login would be refused. `scripts/launcher.c` is a tiny
binary that starts the venv's Python as a child process, so permission prompts say "FocusLock
Agent". Rebuilding changes the ad-hoc signature, so macOS may ask again.

To remove it: `scripts/uninstall_app.sh` (removes the app, login item and permissions), then
`uv run python -m focuslock_agent unpair` (removes the Keychain token).

### Running from a terminal (development)

```bash
uv run python -m focuslock_agent pair --server http://localhost:8000 --code ABCD-EFGH
uv run python -m focuslock_agent run -v     # Terminal must have Camera/Automation access
uv run python -m focuslock_agent status     # today's progress from the backend
uv run python -m focuslock_agent doctor     # permissions + setup check
```

## Permissions

| Permission | Why | If denied |
|---|---|---|
| Camera | face present? (local only) | no minute can be verified |
| Automation → each browser | read the active tab's domain | browser minutes never count |

No Accessibility or Screen Recording permission is needed. Use **Check permissions…** in the
menu (or `doctor`) to see what's missing, with a button to the right System Settings pane.

## Menu bar

```
● 🔒 1:30/8:00                      ● = this sample counts
  Studying — phone locked
  Debt     ▰▰▰▰▰▰▰▰▰▰  1:00 / 1:00   yesterday's debt (paid first)
  Target  ▰▱▱▱▱▱▱▱▱▱  0:30 / 7:00   today's target
  Now: ✓ counting — Code is allowed, face ✓
  Synced 19:42
  ───────────
  Pause tracking  ·  Pair this Mac…  ·  Check permissions…  ·  Quit
```

Pause and Quit are always available. They can only cost you minutes, so they're not a
cheat vector.

## Files

| Path | Contents |
|---|---|
| Keychain, service "FocusLock Agent" | device JWT |
| `~/Library/Application Support/FocusLock/agent.json` | server URL, device ID and name |
| `…/remote-config.json` | last settings and rules (for offline restarts) |
| `…/outbox.sqlite3` | verified minutes not yet sent |
| `~/Library/Logs/FocusLock/agent.log` | sync results and errors. No domains, no images |

## Code map

| Module | Role |
|---|---|
| `rules.py` | allow/block matching (pure) |
| `verifier.py` | samples → minutes, 70% rules, grace (pure) |
| `agent.py` | sampling loop, 60 s sync, tracking gate, config refresh |
| `activity.py` | frontmost app (NSWorkspace), tab URL (osascript), screen lock |
| `face.py` | camera + BlazeFace → bool |
| `outbox.py` | SQLite offline queue |
| `api.py` | backend client |
| `view.py` / `menubar.py` | menu text (pure) and rumps UI |
| `permissions.py` | first-run check |
