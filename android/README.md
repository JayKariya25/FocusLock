# FocusLock Android app

The phone side of FocusLock. Once it's the phone's **Device Owner**, it keeps the phone in
**Lock Task Mode** until the Mac has verified enough study time. It pairs with the backend,
shows why the phone is locked, accepts emergency codes, unlocks itself if the backend has been
unreachable for too long (failsafe), filters calls while locked (only emergency contacts in
and out, 112 always), and queues events offline.

> **Before setting up Device Owner on a real phone, read [`docs/RECOVERY.md`](../docs/RECOVERY.md)
> and do its checklist.** Do everything on the emulator first.

| Screen | What it does |
|---|---|
| **Pair** | Server URL, the 8-character code from the dashboard (Devices → Pair a Phone), and a name for the phone |
| **Lock screen / status** | Lock state and reason, two progress bars (yesterday's debt first, then today's target), and the emergency-unlock countdown. While locked it also shows the emergency-code field, the **emergency contacts** with a Call button each, and buttons for the **phone app** and the **payment app** |
| **Unpaired** | Shown when the dashboard revoked the phone. Offers "Pair again" and, if FocusLock is Device Owner, **Remove Device Owner** |

## Build and run

Requires JDK 17 and the Android SDK (platform 37.2, build-tools 37). Android Studio works,
or the command-line tools:

```bash
brew install --cask android-commandlinetools
sdkmanager --sdk_root="$HOME/Library/Android/sdk" "platform-tools" "emulator" \
  "platforms;android-37.2" "build-tools;37.0.0" "system-images;android-37.0;google_apis;arm64-v8a"
avdmanager create avd -n FocusLock_API37 -k "system-images;android-37.0;google_apis;arm64-v8a" -d pixel_8

cd android
echo "sdk.dir=$HOME/Library/Android/sdk" > local.properties
./gradlew testDebugUnitTest      # 107 JVM tests (Robolectric), no emulator needed
./gradlew installDebug           # builds and installs on the running emulator/phone
```

Debug builds are marked `testOnly` (that's what makes recovery step 3 work), so installing
them by hand needs `adb install -t`. `./gradlew installDebug` handles that.

The emulator image is the plain **Google APIs** image (no Play Store). It has no Google
account, so Device Owner can be set straight away, and `adb root` works.

### Pointing the phone at your backend

Use **`adb reverse`**. It makes the phone's `localhost:8000` reach the Mac's
`localhost:8000`, on the emulator and on a real phone over USB:

```bash
emulator -avd FocusLock_API37 &
adb reverse tcp:8000 tcp:8000
# Pairing screen: server URL http://localhost:8000 (pre-filled in debug builds)
```

`adb reverse` is used instead of the emulator's usual `10.0.2.2` alias because, on this API 37
image, app traffic goes over the emulated Wi-Fi and timed out reaching `10.0.2.2`. On a phone
using Wi-Fi only, start the backend with `--host 0.0.0.0` and enter `http://<mac-ip>:8000`.

**Debug builds** allow `http://`. **Release builds** accept only `https://`. Set the pre-filled
URL for debug builds in `~/.gradle/gradle.properties`:
`focuslock.debugServerUrl=http://localhost:8000`.

## Device Owner setup

Android only allows a Device Owner to be set on a phone with **no accounts** (Google, Samsung,
WhatsApp backup and so on) and no secondary users. The emulator image has none, so start with
step 3 there.

1. **Real phone only:** do the checklist in [`docs/RECOVERY.md`](../docs/RECOVERY.md)
   (USB debugging, "Always allow from this computer", no adb authorization timeout).
2. **Real phone only:** Settings → Passwords & accounts. **Remove every account** for now. Your
   data stays in the cloud and comes back when you add the account again in step 6.
3. Install the app (`./gradlew installDebug`) and pair it.
4. Run:
   ```bash
   adb shell dpm set-device-owner dev.focuslock.android/.admin.FocusLockAdminReceiver
   ```
   Expected: `Success: Device owner set to package dev.focuslock.android/...`. If it says
   "there are already some accounts on the device", go back to step 2. A secondary user or work
   profile has to be removed too.
5. Check: `adb shell dpm list-owners`. The app's yellow "Lock not set up" banner disappears.
   If the day is running, the phone locks within a few seconds.
6. **Real phone only:** add your accounts back. Device Owner stays.

To undo it, see [`docs/RECOVERY.md`](../docs/RECOVERY.md). In a debug build the quickest way is
`adb shell am broadcast -a dev.focuslock.android.debug.KILL_SWITCH -p dev.focuslock.android`.

## What "locked" means

| | While locked | While unlocked |
|---|---|---|
| Lock Task Mode | on. Only FocusLock, the default phone app and the payment app can open | off |
| Home button | back to FocusLock (it's the Home app while locked) | your launcher |
| Notification shade, Quick Settings, Recents | blocked | normal |
| Your PIN/fingerprint lock screen | **stays on**, with its emergency-call button | normal |
| Status bar clock/battery, power menu | shown / available | normal |
| Safe mode, factory reset in Settings | blocked | allowed |
| Uninstalling FocusLock | blocked | still blocked by Device Owner (see RECOVERY step 4) |
| Calls | only emergency contacts, in and out; 112 always | normal, nothing logged |
| Settings → Default apps | blocked (Android 14+) | still blocked while paired |

- **Phone app:** the phone's default dialer (from `TelecomManager`), so calls work and 112 can
  always be dialled. Which numbers it can reach is limited by call filtering, below.
- **Payment app:** the package set on the dashboard (Settings → payment app). If it isn't
  installed, it's skipped and the lock screen says so. Changing it on the dashboard takes
  effect the next day (the backend's anti-cheat rule).

## How the lock decision is made

Everything goes through one place: `lock/LockEnforcer.kt`. On every status change, every
service tick, and exactly when an emergency window ends, it decides:

```
not paired / revoked      → Off       (policies removed)
backend says unlocked     → Unlocked
backend says locked       → Locked    (or Failsafe, see below)
```

**Offline, two changes are predicted locally,** so switching off the internet doesn't dodge
them:

- An **emergency window** relocks at its `unlocked_until` on the server's clock.
- A **day with a start time set on the dashboard** locks at `scheduled_start_at`, the same rule as the backend. Without one the phone waits for Start Day (there is no auto-start).

**Failsafe (spec 4.5).** If the backend hasn't answered for `failsafe_minutes` (180 by
default, set on the dashboard) of **phone-on time** while the phone should be locked, it
unlocks itself.

- Time is measured with the uptime clock, so changing the date or time doesn't speed it up.
- The total is saved every tick, so a reboot doesn't reset it. Time spent switched off doesn't
  count.
- A `FAILSAFE` event is queued when it starts (`ended_at` empty) and queued again with its end
  as soon as the backend answers. The phone then follows the backend again, which usually
  means it relocks right away.
- The events show on the dashboard's log book and, in Phase 7, the monthly report.

**Background service.** While the phone is paired *and* FocusLock is Device Owner, a
foreground service (type `systemExempted`, the type meant for Device Owner apps) polls
`/state` **every 60 s**. It also polls right away when the screen turns on or the network
comes back. So Start Day locks the phone within about a minute, even when the app isn't open.
It shows a silent "FocusLock is active" notification. Polls pause while the phone is in deep
sleep. The screen-on poll catches up before anyone can use the phone.

**After a reboot or app update,** the boot receiver (and FocusLock being Home) brings the lock
back as soon as you've unlocked the phone with your PIN.

## Calls while locked (Phase 6)

Call filtering uses two Android roles that you grant once, from the **"Turn on call filtering"**
card on the status screen. It only appears while FocusLock is Device Owner and the phone is
unlocked, because Android's role dialog can't open inside Lock Task Mode.

| Role | Service | Job |
|---|---|---|
| Call screening ("Caller ID & spam app") | `call/FocusLockScreeningService` | decides before an incoming call rings |
| Call redirection | `call/FocusLockRedirectionService` | decides before an outgoing call is placed |

Both roles are exclusive, so granting them takes them away from the phone app's own spam filter.

The rules (`call/CallScreener.kt`) only apply while the phone is **locked**. Unlocked or in
failsafe, every call goes through and nothing is logged.

| Call | While locked |
|---|---|
| Emergency number (112, 100, 108…), either way | always goes through. Android never even asks FocusLock about emergency calls |
| Outgoing to an emergency contact | placed |
| Outgoing to anyone else | cancelled, and FocusLock comes back with "That number can't be called while the phone is locked" |
| Incoming from a stranger or a hidden number | doesn't ring; it's in the phone's call log afterwards (Android files it under "blocked") |
| Incoming from an emergency contact | doesn't ring, **unless** it's their 2nd call (`repeat_call_threshold`, 2 or 3) within 3 min (`repeat_call_window_seconds`). All the calls have to fall inside one window. The ones that ring open the phone app's full answer screen |

**Why the answer screen is opened by FocusLock.** While the phone is in use, the phone app shows
an incoming call as a notification banner, and Lock Task Mode hides notifications. So a call
that is allowed to ring would ring with no way to answer it. FocusLock therefore calls
`TelecomManager.showInCallScreen`, which needs `READ_PHONE_STATE`. FocusLock grants itself
that permission as Device Owner (no prompt) and uses it for nothing else.

**Matching numbers.** Contacts are stored as `+919812345678`. Caller ID can arrive as
`+91 98123 45678`, `0091…`, `098123 45678` or `9812345678`:

- International forms must match exactly.
- A national form matches if it's the end of the contact's number, at least 7 digits long, and
  what's left over (the country code) is 1–3 digits. (`call/PhoneNumbers.kt`)

**Contacts on the phone.** They're fetched with the settings whenever `config_version` changes
(adding or removing a contact bumps it), so a change on the dashboard reaches the phone within
about a minute. New contacts work right away. Offline, the phone uses its cached list.

**What the backend hears.** Every decision made while locked is queued in the outbox
(`direction` + `outcome`):

| Outcome | Incoming | Outgoing |
|---|---|---|
| `REJECTED` | silenced | cancelled |
| `RANG_THROUGH` | a contact's repeat call | call to a contact |
| `EMERGENCY_SERVICE` | emergency callback | emergency call |

Only emergency contacts' numbers are sent. A stranger's call is counted without the number,
and the backend drops it too if an older build sends one. The dashboard shows the list under
**Contacts → Calls while locked**.

**Keeping the roles.** Once both roles are granted, FocusLock blocks Settings → Default apps
(`DISALLOW_CONFIG_DEFAULT_APPS`, Android 14+) for as long as it's Device Owner and paired, so
the roles can't be switched off between locks. This also blocks changing the default browser,
launcher or SMS app. Revoking, the kill switch and `dpm remove-active-admin` all lift it (see
[`docs/RECOVERY.md`](../docs/RECOVERY.md)). On Android 13 it can't be blocked. If a role goes
missing while locked, the lock screen warns that calls aren't being filtered.

**Fails open.** If screening throws an error or takes longer than 3 s, the call goes through.
Missing an emergency because of a bug is worse than one call getting through.

### Testing calls on the emulator

The emulator's console can simulate incoming calls:

```bash
adb emu gsm call +15550001111   # stranger: silenced
adb emu gsm call 09812345678    # a contact (+919812345678): 1st silenced…
adb emu gsm call 09812345678    # …2nd within 3 min rings, with the answer screen
adb emu gsm cancel 09812345678  # hang up
adb shell dumpsys telecom | grep SCREENING_COMPLETED   # what FocusLock decided
```

For outgoing calls, use the lock screen's Call buttons or the Phone button and dial.
`adb shell am start -a android.intent.action.CALL` doesn't work while locked: it goes through
a system screen that isn't on the allowlist. **On a real phone, don't test with 112.**

### Testing the lock on the emulator

Debug builds have two `adb`-only broadcasts (the receiver requires the `DUMP` permission,
which only the adb shell has):

```bash
# Pretend the phone has been offline for 3 hours: triggers the failsafe if the backend is down
adb shell am broadcast -a dev.focuslock.android.debug.ADD_OFFLINE --ei minutes 180 -p dev.focuslock.android
# Kill switch: leave Lock Task Mode, drop every policy, give up Device Owner
adb shell am broadcast -a dev.focuslock.android.debug.KILL_SWITCH -p dev.focuslock.android
```

Useful checks:

```bash
adb shell dumpsys activity activities | grep mLockTaskModeState   # LOCKED or NONE
adb shell dpm list-owners
adb logcat -s FocusLockLock FocusLockKill FocusLockService
```

## Monthly report (Phase 7)

A **📊 Monthly report** button at the bottom of the FocusLock screen opens the same report as
the dashboard's Report page: hours studied (with a per-day chart against hours required),
days met and missed, debt, emergency unlocks with their reasons, failsafe unlocks, calls while
locked, top apps and websites, and each day of the month. **‹ ›** switch months.

- **It opens while the phone is locked too.** It's read-only and inside FocusLock, so the lock
  doesn't change: Lock Task Mode stays on, and Back or ← returns to the lock screen.
- **Fetched when opened, never stored** (`GET /reports/monthly`). Offline it says so and
  offers *Try again*; nothing about the lock depends on it.
- The numbers are worked out by the backend; their definitions are in
  [`backend/README.md`](../backend/README.md#monthly-report).

## How syncing works

- **While the app is visible:** `GET /state` every 15 s, plus pull-to-refresh.
- **Lock service** (Device Owner only): every 60 s, on screen-on, and when the network comes
  back.
- **WorkManager** every 15 min as a backup, and for phones without Device Owner.
- **Settings and contacts** (`GET /settings`, `GET /contacts`) are fetched only when `config_version` in `/state` changes.
- **Offline:** the last status is cached in Room and shown with a banner, "Can't reach the
  server — showing status from 16:54 (3 min ago)".
- **Countdowns use the server's clock.** Each response's `server_time` gives the phone's clock
  offset, so a wrong phone clock can't stretch an emergency window.
- **Revoked:** a `401` drops the token, unlocks the phone and shows the "unpaired" screen.

### Offline queue

Room table `outbox`. It holds events the backend must hear about even if the phone was
offline: failsafe unlocks and calls screened while locked. They are sent with
`POST /events/sync`:

- In order, in batches of 200. Each event has a `client_event_id` (UUID), so re-sending is
  safe: the backend upserts failsafes and ignores duplicate calls.
- Queuing the same `client_event_id` again replaces the unsent copy. That's how a failsafe's
  end replaces its start if neither was sent yet.
- If the network fails or the server returns 5xx, the events stay queued and their attempt
  counter goes up.
- If the backend refuses a batch (4xx), the events are re-sent one at a time. Only the refused
  ones are dropped, so one bad event can't block the queue forever.
- The queue survives re-pairing (event IDs are per account).

## Security and privacy

- The **device token** (JWT) is encrypted with AES-256-GCM using a non-exportable **Android
  Keystore** key, and stored in DataStore. **Backups are disabled.**
- The app stores only the token, the server URL, the phone's name, the last status/settings,
  the failsafe timer and the queue.
- **Permissions:** internet, network state, boot completed, foreground service, and phone state
  (only to open the answer screen, see above). It has no access to your contacts app, call
  log, location, camera or files. Call screening and redirection come from roles you grant.
- The phone **can't change settings**. That's dashboard-only, by design.
- **Ways to escape the lock are deliberately limited:**
  - The emergency code, the failsafe and revoking on the dashboard all work in any build and
    are all logged.
  - "Remove Device Owner" only appears while the phone **isn't paired**.
  - "Forget pairing (debug)" is hidden while the phone is locked.
  - The `adb` kill switch exists only in debug builds.

## Known limits (Phase 7)

- Call filtering was tested with the emulator's simulated phone network, not real calls.
  Phone apps other than Google's (Samsung, Xiaomi) may behave differently in Lock Task Mode.
- The phone app's in-call screen may offer "Message" (quick SMS reply). It only works if the
  messaging app is on the allowlist.
- On Android 13, the call roles can be switched off in Settings while the phone is unlocked.
- The release build compiles and passes lint, but has only been run as a debug build. Use the
  debug build on your phone for now, because it has the kill switch.
- Tested on the API 37 emulator, not yet on a real phone. Some manufacturers (Xiaomi, Samsung)
  add their own restrictions to background services and Lock Task Mode.

## Code map

| Path | Role |
|---|---|
| `lock/LockPolicy.kt` | pure decision: Off / Unlocked / Locked / Failsafe, and the offline predictions |
| `lock/FailsafeMeter.kt` | phone-on time without contact (uptime clock, survives reboots) |
| `lock/LockEnforcer.kt` | runs the decision, starts and ends failsafes, applies it, keeps the service running |
| `lock/DeviceController.kt` | `DevicePolicyManager` calls: Lock Task allowlist and features, restrictions, FocusLock as Home |
| `lock/LockService.kt` | foreground service: 60 s polls, screen-on and network triggers |
| `lock/BootReceiver.kt`, `admin/` | boot / update / Device Owner granted, then enforce |
| `call/CallScreener.kt` | the call rules: locked?, emergency?, contact?, repeat-call window; logs decisions |
| `call/PhoneNumbers.kt` | matches caller ID against contacts |
| `call/FocusLock*Service.kt`, `call/CallRoles.kt` | the two Android services and their roles |
| `src/debug/…/DebugReceiver.kt` | kill switch and failsafe test (debug builds only) |
| `data/` | Retrofit API, Room (`outbox`, `sync_state`, `recent_calls`; v2, auto-migrated from v1), DataStore + Keystore token, repository |
| `sync/SyncWorker.kt` | WorkManager periodic job |
| `core/` | formatting (account timezone), labels, pairing input, server clock |
| `ui/` | Compose screens + `MainViewModel`; `ReportScreen.kt` is the monthly report (chart drawn on a Canvas, no chart library) |

Versions: AGP 9.5 (built-in Kotlin), Kotlin 2.5, Compose BOM 2026.12, Room 2.8, WorkManager
2.12, Retrofit 3, OkHttp 5. minSdk 29, target/compile SDK 37.

Tests run Robolectric on API 35 because its API 36+ sandboxes need Java 21, and this project
builds with JDK 17. The emulator covers API 37.
