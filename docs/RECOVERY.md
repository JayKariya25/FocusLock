# Recovery: getting a phone out of FocusLock

FocusLock makes itself **Device Owner** and pins the phone in **Lock Task Mode**. This page
lists every way out, starting with the gentlest. Read it **before** you set up Device Owner on a
real phone, and do the checklist below first.

Names used on this page:

| Thing | Value |
|---|---|
| Package | `dev.focuslock.android` |
| Admin component | `dev.focuslock.android/.admin.FocusLockAdminReceiver` |
| Kill switch (debug builds only) | broadcast `dev.focuslock.android.debug.KILL_SWITCH` |
| `adb` on this Mac | `~/Library/Android/sdk/platform-tools/adb` |

## What FocusLock changes, and when

| While the phone is **locked** | While it's **unlocked** |
|---|---|
| Lock Task Mode: only FocusLock, the phone app and the payment app can open | normal phone |
| Notification shade and Quick Settings blocked | normal |
| FocusLock is the Home app | your normal launcher |
| Safe mode blocked (`DISALLOW_SAFE_BOOT`) | allowed |
| Factory reset in Settings blocked (`DISALLOW_FACTORY_RESET`) | allowed |
| FocusLock can't be uninstalled | still can't: a Device Owner app can't be uninstalled until it gives up that role |

Your own PIN or fingerprint lock screen stays on, with its emergency-call button. Emergency
numbers (112 and others) can always be dialled.

FocusLock **never** turns off USB debugging and never touches Developer options. Everything on
this page that uses `adb` depends on that.

## Before you lock a real phone: checklist

1. **Test on the emulator first.** Do every step below at least once on `FocusLock_API37`.
2. **Install a debug build** (`./gradlew installDebug`). Only debug builds have the kill switch
   and the `adb` fallback.
3. **Turn on USB debugging** and connect the phone to your Mac once. Tick **"Always allow from
   this computer"**. While the phone is locked, the "Allow USB debugging?" prompt may not
   appear, so the Mac has to be authorised beforehand.
4. **Turn on Developer options → "Disable adb authorization timeout"**. Without it, Android
   forgets your Mac after 7 days without a connection.
5. **Test the kill switch while the phone is still unlocked** (step 2 below). Check that
   `dpm list-owners` comes back empty afterwards, then set Device Owner up again.
6. **Check that the dashboard can reach the phone:** revoke and re-pair it once.

## Ways out, gentlest first

### 1. Normal ways (any build)

| Way out | How | What happens |
|---|---|---|
| Study | reach today's requirement on the Mac | unlocks for the rest of the day |
| Emergency code | dashboard → Emergency unlock → type the code on the phone | unlocks for 30 min (configurable), then locks again |
| Failsafe | the phone can't reach the backend for 3 h of phone-on time (configurable 2–3 h) | unlocks until contact comes back, then follows the backend again. Logged as `FAILSAFE` |
| Revoke | dashboard → Devices → Revoke on the phone | unlocks within about a minute and drops every policy. The "unpaired" screen then offers **Remove Device Owner** (see step 4) |

Failsafe time only counts while the phone is switched on, and changing the date or time
doesn't speed it up. Time spent switched off doesn't count.

### 2. Debug kill switch (debug builds)

Connect the phone over USB (or start the emulator), then run:

```bash
adb shell am broadcast -a dev.focuslock.android.debug.KILL_SWITCH -p dev.focuslock.android
```

Within a second it:

1. Leaves Lock Task Mode.
2. Removes the safe-mode and factory-reset restrictions and the uninstall block.
3. Gives Home back to your normal launcher.
4. Calls `clearDeviceOwnerApp`.

The app stays installed and paired, but it can't lock anything any more.

To check:

```bash
adb shell dpm list-owners      # should print "no owners"
adb logcat -d -s FocusLockKill  # logs each step
```

Only `adb` (the shell user) can trigger it. The receiver requires the `DUMP` permission, which
other apps on the phone can't get. Release builds don't contain the receiver at all.

### 3. `adb` fallback when the app is broken (debug builds)

Use this if the kill switch does nothing, for example because the app crashes on start.

Debug builds are marked `testOnly`, so the system lets `adb` remove the admin role without the
app's help:

```bash
adb shell dpm remove-active-admin --user 0 dev.focuslock.android/.admin.FocusLockAdminReceiver
adb shell am force-stop dev.focuslock.android   # ends Lock Task Mode
adb uninstall dev.focuslock.android             # optional
```

If you keep the app installed, it notices it's no longer Device Owner the next time it starts
(press Home once) and gives Home back to your launcher. If Home still opens FocusLock, run
`adb shell am start -a android.settings.HOME_SETTINGS` and choose your launcher.

**Emulator only:** you can always wipe it with
`~/Library/Android/sdk/emulator/emulator -avd FocusLock_API37 -wipe-data`.

### 4. Removing Device Owner without `adb` (release builds)

A release build has no kill switch. To take FocusLock off the phone:

1. Dashboard → Devices → **Revoke** the phone. Within about a minute it unlocks and shows
   "This phone was unpaired".
2. Tap **Remove Device Owner** and confirm. (The button also appears on the pairing screen
   whenever the phone isn't paired.)
3. Settings → Apps → FocusLock → Uninstall.

**If the backend is gone for good:** wait for the failsafe (up to 3 h of phone-on time).
While the failsafe keeps the phone unlocked, the factory-reset restriction is lifted, so
**Settings → System → Reset options → Erase all data** works. You'll lose everything on the
phone.

### 5. Last resort: recovery-mode factory reset

Hold the phone's key combination for recovery mode (Pixel: Power + Volume down) and choose
**Wipe data/factory reset**. Everything on the phone is lost. Afterwards, Factory Reset
Protection asks for the Google account that was on the phone. That's why the checklist above
comes first.

## Setting Device Owner up again

See [android/README.md → Device Owner setup](../android/README.md#device-owner-setup). In
short: remove all accounts, run
`adb shell dpm set-device-owner dev.focuslock.android/.admin.FocusLockAdminReceiver`, then add
the accounts back.
