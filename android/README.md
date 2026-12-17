# FocusLock Android app

The phone side of FocusLock. Once it's the phone's **Device Owner**, it keeps the phone in
**Lock Task Mode** until the Mac has verified enough study time. It pairs with the backend,
shows why the phone is locked, accepts emergency codes, unlocks itself if the backend has been
unreachable for too long (failsafe), and queues events offline.

> **Before setting up Device Owner on a real phone, read [`docs/RECOVERY.md`](../docs/RECOVERY.md)
> and do its checklist.** Do everything on the emulator first.

| Screen | What it does |
|---|---|
| **Pair** | Server URL, the 8-character code from the dashboard (Devices → Pair a Phone), and a name for the phone |
| **Lock screen / status** | Lock state and reason, two progress bars (yesterday's debt first, then today's target), and the emergency-unlock countdown. While locked it also shows the emergency-code field and buttons for the **phone app** and the **payment app** |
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
./gradlew testDebugUnitTest      # 75 JVM tests (Robolectric), no emulator needed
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

- **Phone app:** the phone's default dialer (from `TelecomManager`), so incoming calls work and
  112 can always be dialled. In Phase 5 *any* number can be dialled from it. Restricting
  outgoing calls to emergency contacts is Phase 6.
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
- A **day that hasn't started** locks at `auto_start_at`, the same rule as the backend.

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

## How syncing works

- **While the app is visible:** `GET /state` every 15 s, plus pull-to-refresh.
- **Lock service** (Device Owner only): every 60 s, on screen-on, and when the network comes
  back.
- **WorkManager** every 15 min as a backup, and for phones without Device Owner.
- **Settings** (`GET /settings`) are fetched only when `config_version` in `/state` changes.
- **Offline:** the last status is cached in Room and shown with a banner, "Can't reach the
  server — showing status from 16:54 (3 min ago)".
- **Countdowns use the server's clock.** Each response's `server_time` gives the phone's clock
  offset, so a wrong phone clock can't stretch an emergency window.
- **Revoked:** a `401` drops the token, unlocks the phone and shows the "unpaired" screen.

### Offline queue

Room table `outbox`. It holds events the backend must hear about even if the phone was
offline: failsafe unlocks (now) and screened calls (Phase 6). They are sent with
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
- **Permissions:** internet, network state, boot completed, foreground service. It has no
  access to contacts, location, the camera or your files. (Phase 6 adds call screening.)
- The phone **can't change settings**. That's dashboard-only, by design.
- **Ways to escape the lock are deliberately limited:**
  - The emergency code, the failsafe and revoking on the dashboard all work in any build and
    are all logged.
  - "Remove Device Owner" only appears while the phone **isn't paired**.
  - "Forget pairing (debug)" is hidden while the phone is locked.
  - The `adb` kill switch exists only in debug builds.

## Known limits (Phase 5)

- Outgoing calls aren't restricted yet: the dialer can call any number. Phase 6 limits them to
  emergency contacts (emergency numbers always work).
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
| `src/debug/…/DebugReceiver.kt` | kill switch and failsafe test (debug builds only) |
| `data/` | Retrofit API, Room (`outbox`, `sync_state`), DataStore + Keystore token, repository |
| `sync/SyncWorker.kt` | WorkManager periodic job |
| `core/` | formatting (account timezone), labels, pairing input, server clock |
| `ui/` | Compose screens + `MainViewModel` |

Versions: AGP 9.5 (built-in Kotlin), Kotlin 2.5, Compose BOM 2026.12, Room 2.8, WorkManager
2.12, Retrofit 3, OkHttp 5. minSdk 29, target/compile SDK 37.

Tests run Robolectric on API 35 because its API 36+ sandboxes need Java 21, and this project
builds with JDK 17. The emulator covers API 37.
