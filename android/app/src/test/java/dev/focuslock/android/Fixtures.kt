package dev.focuslock.android

import dev.focuslock.android.data.local.TokenCipher
import java.time.Instant

/** A `/state` response in the backend's exact JSON shape. */
fun statusJson(
    locked: Boolean = true,
    reason: String = "STUDY_REQUIRED",
    dayStatus: String = "ACTIVE",
    serverTime: String = "2026-12-15T06:00:00Z",
    configVersion: Int = 3,
    unlockedUntil: String? = null,
    debtRequired: Int = 0,
    debtDone: Int = 0,
    targetDone: Int = 90,
    scheduledStartAt: String? = null,
    tomorrowStartAt: String? = null,
): String = """
{
  "server_time": "$serverTime",
  "config_version": $configVersion,
  "finalizing": false,
  "day": {
    "study_date": "2026-12-15",
    "status": "$dayStatus",
    "starts_at": "2026-12-14T23:30:00Z",
    "ends_at": "2026-12-15T23:30:00Z",
    "scheduled_start_at": ${scheduledStartAt?.let { "\"$it\"" } ?: "null"},
    "started_at": "2026-12-15T03:00:00Z",
    "start_source": "MANUAL",
    "met_at": null,
    "closed_at": null
  },
  "progress": {
    "verified_minutes": ${debtDone + targetDone},
    "required_minutes": ${debtRequired + 420},
    "remaining_minutes": ${debtRequired + 420 - debtDone - targetDone},
    "carried_debt_minutes": $debtRequired,
    "written_off_minutes": 0,
    "debt": {"required_minutes": $debtRequired, "done_minutes": $debtDone},
    "target": {"required_minutes": 420, "done_minutes": $targetDone}
  },
  "lock": {
    "locked": $locked,
    "reason": "$reason",
    "unlocked_until": ${unlockedUntil?.let { "\"$it\"" } ?: "null"}
  },
  "tomorrow_start_at": ${tomorrowStartAt?.let { "\"$it\"" } ?: "null"}
}
""".trimIndent()

fun settingsJson(version: Int = 3, timezone: String = "Asia/Kolkata") = """
{
  "config_version": $version,
  "values": {
    "timezone": "$timezone", "day_reset_time": "05:00:00",
    "late_heartbeat_grace_minutes": 15, "daily_target_minutes": 420, "max_required_minutes": 600,
    "emergency_unlock_minutes": 30, "otp_ttl_seconds": 300, "otp_max_attempts": 5,
    "otp_max_per_hour": 3, "failsafe_minutes": 180, "face_sample_seconds": 8,
    "face_presence_ratio": 0.7, "face_grace_seconds": 120, "repeat_call_window_seconds": 180,
    "repeat_call_threshold": 2, "payment_app_package": null
  },
  "pending": []
}
""".trimIndent()

fun contactsJson(vararg contacts: Pair<String, String> = arrayOf("Mom" to "+919812345678")) =
    contacts.mapIndexed { i, (name, phone) -> """{"id": ${i + 1}, "name": "$name", "phone_e164": "$phone"}""" }
        .joinToString(prefix = "[", postfix = "]")

fun claimJson(kind: String = "ANDROID") = """
{"device": {"id": 7, "kind": "$kind", "name": "Pixel 8", "created_at": "2026-12-15T06:00:00Z",
 "last_seen_at": "2026-12-15T06:00:00Z", "revoked_at": null},
 "token": "device.jwt.token"}
""".trimIndent()

fun errorJson(code: String, message: String, extra: String = "") =
    """{"error": {"code": "$code", "message": "$message"${if (extra.isNotEmpty()) ", $extra" else ""}}}"""

/** Reversible stand-in: the Android Keystore isn't available under Robolectric. */
class FakeCipher : TokenCipher {
    override fun encrypt(plain: String) = "enc:" + plain.reversed()
    override fun decrypt(cipherText: String) =
        if (cipherText.startsWith("enc:")) cipherText.removePrefix("enc:").reversed() else null
}

val T0: Instant = Instant.parse("2026-12-15T06:00:00Z")

/** A monthly report as the backend sends it: two finished days and today. */
fun reportJson(
    month: String = "2026-12", currentMonth: String = "2026-12", firstMonth: String = "2026-11",
    failsafes: Int = 0, empty: Boolean = false,
) = """
{
  "month": "$month", "current_month": "$currentMonth", "first_month": "$firstMonth",
  "timezone": "Asia/Kolkata",
  "study": {"total_verified_minutes": 870, "finished_days": 2, "daily_average_minutes": 390,
            "best_day": {"study_date": "2026-12-01", "verified_minutes": 420},
            "worst_day": {"study_date": "2026-12-02", "verified_minutes": 360}},
  "target": {"met_days": 1, "missed_days": 1},
  "debt": {"times_carried_over": 1, "new_debt_minutes": 60, "paid_back_minutes": 60,
           "written_off_minutes": 0, "owed_minutes": 0, "owed_is_current": true},
  "emergency_unlocks": {"count": 1, "events": [{"id": 7, "started_at": "2026-12-02T12:30:00Z",
      "ends_at": "2026-12-02T13:00:00Z", "reason": "Landlord called about a water leak"}]},
  "failsafe_unlocks": {"count": $failsafes, "events": [${
    (1..failsafes).joinToString(",") { """{"id": $it, "started_at": "2026-12-0${it + 1}T07:40:00Z", "ends_at": null, "reason": null}""" }
}]},
  "calls": {"blocked_total": 4, "incoming_silenced": 3, "outgoing_blocked": 1,
            "contacts_rang_through": 1, "contacts_called": 0, "emergency_services": 0},
  "top_activities": [{"label": "Code", "kind": "APP", "minutes": 600},
                     {"label": "leetcode.com", "kind": "DOMAIN", "minutes": 270}],
  "days": ${if (empty) "[]" else """[
    {"study_date": "2026-12-01", "status": "MET", "finished": true, "target_minutes": 420,
     "debt_required_minutes": 0, "required_minutes": 420, "verified_minutes": 420,
     "debt_out_minutes": 0, "written_off_minutes": 0, "emergency_unlocks": 0, "failsafe_unlocks": 0},
    {"study_date": "2026-12-02", "status": "MISSED", "finished": true, "target_minutes": 420,
     "debt_required_minutes": 0, "required_minutes": 420, "verified_minutes": 360,
     "debt_out_minutes": 60, "written_off_minutes": 0, "emergency_unlocks": 1, "failsafe_unlocks": 0},
    {"study_date": "2026-12-03", "status": "ACTIVE", "finished": false, "target_minutes": 420,
     "debt_required_minutes": 60, "required_minutes": 480, "verified_minutes": 90,
     "debt_out_minutes": null, "written_off_minutes": 0, "emergency_unlocks": 0, "failsafe_unlocks": 0}
  ]"""}
}
"""
