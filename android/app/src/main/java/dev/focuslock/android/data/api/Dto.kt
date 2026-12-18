package dev.focuslock.android.data.api

import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.PrimitiveSerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime

// Mirrors the backend's Pydantic schemas (backend/app/schemas). Unknown fields are ignored so
// the backend can add fields without breaking older app builds.

object InstantSerializer : KSerializer<Instant> {
    override val descriptor = PrimitiveSerialDescriptor("Instant", PrimitiveKind.STRING)
    override fun serialize(encoder: Encoder, value: Instant) = encoder.encodeString(value.toString())
    override fun deserialize(decoder: Decoder): Instant =
        OffsetDateTime.parse(decoder.decodeString()).toInstant()
}

object LocalDateSerializer : KSerializer<LocalDate> {
    override val descriptor = PrimitiveSerialDescriptor("LocalDate", PrimitiveKind.STRING)
    override fun serialize(encoder: Encoder, value: LocalDate) = encoder.encodeString(value.toString())
    override fun deserialize(decoder: Decoder): LocalDate = LocalDate.parse(decoder.decodeString())
}

typealias UtcInstant = @Serializable(with = InstantSerializer::class) Instant

// --- pairing -------------------------------------------------------------------------------

@Serializable
data class PairingClaimIn(
    val code: String,
    @SerialName("device_name") val deviceName: String,
)

@Serializable
data class DeviceOut(
    val id: Int,
    val kind: String,
    val name: String,
)

@Serializable
data class PairingClaimOut(val device: DeviceOut, val token: String)

// --- state -----------------------------------------------------------------------------------

@Serializable
data class DayOut(
    @SerialName("study_date") @Serializable(with = LocalDateSerializer::class) val studyDate: LocalDate,
    val status: String,
    @SerialName("starts_at") val startsAt: UtcInstant,
    @SerialName("ends_at") val endsAt: UtcInstant,
    @SerialName("auto_start_at") val autoStartAt: UtcInstant,
    @SerialName("started_at") val startedAt: UtcInstant? = null,
    @SerialName("start_source") val startSource: String? = null,
    @SerialName("met_at") val metAt: UtcInstant? = null,
)

@Serializable
data class ProgressBarOut(
    @SerialName("required_minutes") val required: Int,
    @SerialName("done_minutes") val done: Int,
)

@Serializable
data class ProgressOut(
    @SerialName("verified_minutes") val verified: Int,
    @SerialName("required_minutes") val required: Int,
    @SerialName("remaining_minutes") val remaining: Int,
    @SerialName("carried_debt_minutes") val carriedDebt: Int,
    @SerialName("written_off_minutes") val writtenOff: Int,
    val debt: ProgressBarOut,
    val target: ProgressBarOut,
)

@Serializable
data class LockOut(
    val locked: Boolean,
    val reason: String,
    @SerialName("unlocked_until") val unlockedUntil: UtcInstant? = null,
)

@Serializable
data class StatusOut(
    @SerialName("server_time") val serverTime: UtcInstant,
    @SerialName("config_version") val configVersion: Int,
    val finalizing: Boolean = false,
    val day: DayOut,
    val progress: ProgressOut,
    val lock: LockOut,
)

// --- settings (only what the phone uses) -----------------------------------------------------

@Serializable
data class SettingsValues(
    val timezone: String,
    @SerialName("emergency_unlock_minutes") val emergencyUnlockMinutes: Int,
    @SerialName("otp_max_attempts") val otpMaxAttempts: Int,
    @SerialName("failsafe_minutes") val failsafeMinutes: Int,
    @SerialName("repeat_call_window_seconds") val repeatCallWindowSeconds: Int,
    @SerialName("repeat_call_threshold") val repeatCallThreshold: Int,
    @SerialName("payment_app_package") val paymentAppPackage: String? = null,
)

@Serializable
data class SettingsOut(
    @SerialName("config_version") val configVersion: Int,
    val values: SettingsValues,
)

// --- emergency contacts ---------------------------------------------------------------------

@Serializable
data class ContactOut(
    val id: Int,
    val name: String,
    /** Always international format, e.g. +919812345678 (the backend enforces it). */
    @SerialName("phone_e164") val phoneE164: String,
)

// --- emergency + offline events --------------------------------------------------------------

@Serializable
data class OtpRedeemIn(val code: String)

@Serializable
data class FailsafeIn(
    @SerialName("client_event_id") val clientEventId: String,
    @SerialName("started_at") val startedAt: UtcInstant,
    @SerialName("ended_at") val endedAt: UtcInstant? = null,
)

@Serializable
data class CallIn(
    @SerialName("client_event_id") val clientEventId: String,
    @SerialName("occurred_at") val occurredAt: UtcInstant,
    val direction: String,
    val outcome: String,
    @SerialName("phone_number") val phoneNumber: String? = null,
)

@Serializable
data class EventSyncIn(
    @SerialName("failsafe_unlocks") val failsafeUnlocks: List<FailsafeIn> = emptyList(),
    val calls: List<CallIn> = emptyList(),
)

@Serializable
data class EventSyncOut(
    @SerialName("failsafe_upserted") val failsafeUpserted: Int,
    @SerialName("calls_inserted") val callsInserted: Int,
    @SerialName("calls_duplicate") val callsDuplicate: Int,
)
