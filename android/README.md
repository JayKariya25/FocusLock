# FocusLock Android app

The phone side of FocusLock. **Phase 4 is non-locking.** The app pairs with the backend, shows
whether the phone *should* be locked and why, accepts emergency codes, and keeps an offline
queue. Locking (Device Owner + Lock Task Mode) comes in Phase 5, after
[`docs/RECOVERY.md`](../docs/RECOVERY.md) is written.

| Screen | What it does |
|---|---|
| **Pair** | Server URL + the 8-character code from the dashboard (Devices → Pair a Phone) + a name for the phone |
| **Status** | Lock state and reason, two progress bars (yesterday's debt first, then today's target), emergency-unlock countdown, "Synced 19:42" |
| **Emergency code** | Shown only while locked. Type the 6-digit code from the dashboard. Wrong codes show the attempts left |
| **Unpaired** | Shown when the dashboard revoked the phone, with a "Pair again" button |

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
./gradlew testDebugUnitTest      # 48 JVM tests (Robolectric), no emulator needed
./gradlew assembleDebug          # app/build/outputs/apk/debug/app-debug.apk
```

The emulator image is the plain **Google APIs** image (no Play Store). Only that image allows
`adb root`, which makes Device Owner recovery easier in Phase 5.

### Pointing the phone at your backend

Use **`adb reverse`**. It makes the phone's `localhost:8000` reach the Mac's
`localhost:8000`, on the emulator and on a real phone over USB:

```bash
emulator -avd FocusLock_API37 &
adb reverse tcp:8000 tcp:8000
adb install -r app/build/outputs/apk/debug/app-debug.apk
# Pairing screen: server URL http://localhost:8000
```

`http://localhost:8000` is pre-filled in debug builds. `adb reverse` is used instead of the
emulator's usual `10.0.2.2` alias because, on this API 37 image, app traffic goes over the
emulated Wi-Fi and timed out reaching `10.0.2.2` (`adb shell` could reach it). On a phone using
Wi-Fi only, start the backend with `--host 0.0.0.0` and enter `http://<mac-ip>:8000`.

**Debug builds** allow `http://` (see `src/debug/res/xml/network_security_config.xml`).
**Release builds** accept only `https://`. Set the pre-filled URL for debug builds in
`~/.gradle/gradle.properties`:
`focuslock.debugServerUrl=http://localhost:8000`.

## How syncing works

- **While the app is visible:** `GET /state` every 15 s, plus pull-to-refresh.
- **In the background:** a WorkManager job every 15 min (Android's minimum) when the network
  is up. It refreshes the status and drains the offline queue. Phase 5's lock screen is always
  in front, so it will use the 15 s loop.
- **Settings** (`GET /settings`) are fetched only when `config_version` in `/state` changes.
- **Offline:** the last status is cached in Room and shown with a banner, "Can't reach the
  server — showing status from 16:54 (3 min ago)". `last_contact_at` (the last successful
  backend contact) is recorded for Phase 5's failsafe timer.
- **Countdowns use the server's clock.** Each response's `server_time` gives the phone's clock
  offset, so a wrong phone clock can't stretch or shorten an emergency window on screen.
- **Revoked:** a `401` from the backend drops the token and shows the "unpaired" screen.

### Offline queue

Room table `outbox`. It holds events the backend must hear about even if the phone was
offline: failsafe unlocks (Phase 5) and screened calls (Phase 6). They are sent with
`POST /events/sync`:

- In order, in batches of 200. Each event has a `client_event_id` (UUID), so re-sending is
  safe: the backend upserts failsafes and ignores duplicate calls.
- Queuing the same `client_event_id` again replaces the unsent copy. A failsafe is queued
  when it starts and again when it ends.
- If the network fails or the server returns 5xx, the events stay queued and their attempt
  counter goes up.
- If the backend refuses a batch (4xx), the events are re-sent one at a time. Only the refused
  ones are dropped, so one bad event can't block the queue forever.
- The queue survives re-pairing (event IDs are per account).

Phase 4 doesn't put anything in the queue yet. The tests cover it (`RepositoryTest`,
`SyncWorkerTest`).

## Security and privacy

- The **device token** (JWT) is encrypted with AES-256-GCM using a non-exportable **Android
  Keystore** key, and stored in DataStore.
- **Backups are disabled** (`allowBackup=false`, data-extraction rules exclude everything),
  so the token and cache never reach Google Drive or a device transfer.
- The app stores only the token, the server URL, the phone's name, the last status/settings,
  and the queue. It has no access to contacts, location or the camera.
- The phone **can't change settings**. That's dashboard-only, by design. In debug builds the
  ⋮ menu has **Forget pairing (debug)**. Release builds can only be unpaired from the
  dashboard.

## Code map

| Path | Role |
|---|---|
| `data/api/` | Retrofit interface, DTOs matching the backend's Pydantic schemas, error mapping (`{"error": …}` and `{"detail": …}`) |
| `data/local/` | Room (`outbox`, `sync_state`), DataStore + `KeystoreTokenCipher` |
| `data/FocusLockRepository.kt` | pair, refresh, redeem, queue + flush. A mutex serialises the UI and the worker |
| `sync/SyncWorker.kt` | WorkManager periodic job |
| `core/` | formatting (account timezone), labels (same wording as the dashboard), pairing input, server clock |
| `ui/` | Compose screens + `MainViewModel` |

Versions: AGP 9.5 (built-in Kotlin), Kotlin 2.5, Compose BOM 2026.12, Room 2.8, WorkManager
2.12, Retrofit 3, OkHttp 5. minSdk 29 (Android 10, for RoleManager call screening in Phase 6),
target/compile SDK 37.

Tests run Robolectric on API 35 because its API 36+ sandboxes need Java 21, and this project
builds with JDK 17. The emulator covers API 37.
