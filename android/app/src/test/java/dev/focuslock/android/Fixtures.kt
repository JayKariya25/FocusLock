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
    "auto_start_at": "2026-12-15T02:30:00Z",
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
  }
}
""".trimIndent()

fun settingsJson(version: Int = 3, timezone: String = "Asia/Kolkata") = """
{
  "config_version": $version,
  "values": {
    "timezone": "$timezone", "day_reset_time": "05:00:00", "auto_start_time": "08:00:00",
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
