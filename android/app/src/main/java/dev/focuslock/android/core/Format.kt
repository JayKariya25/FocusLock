package dev.focuslock.android.core

import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/** Formatting helpers. Instants are shown in the account's timezone, not the phone's. */
object Format {
    private val TIME = DateTimeFormatter.ofPattern("HH:mm", Locale.UK)
    private val DATE = DateTimeFormatter.ofPattern("EEE d MMM", Locale.UK)

    /** 45 → "45 min", 90 → "1 h 30 min", 120 → "2 h" (same as the dashboard). */
    fun minutes(total: Int): String {
        if (total < 60) return "$total min"
        val h = total / 60
        val m = total % 60
        return if (m == 0) "$h h" else "$h h $m min"
    }

    /** 90 → "1:30" (compact, for progress bars). */
    fun hm(total: Int): String = "%d:%02d".format(total / 60, total % 60)

    fun time(instant: Instant, zone: ZoneId): String = TIME.format(instant.atZone(zone))

    fun date(date: LocalDate): String = DATE.format(date)

    /** Remaining time as "m:ss", never negative. */
    fun countdown(remaining: Duration): String {
        val s = maxOf(0L, (remaining.toMillis() + 999) / 1000)
        return "%d:%02d".format(s / 60, s % 60)
    }

    /** "just now", "3 min ago", "2 h ago". */
    fun ago(then: Instant, now: Instant): String {
        val min = Duration.between(then, now).toMinutes()
        return when {
            min < 1 -> "just now"
            min < 60 -> "$min min ago"
            else -> "${min / 60} h ago"
        }
    }

    fun zoneOrDefault(id: String?): ZoneId =
        id?.let { runCatching { ZoneId.of(it) }.getOrNull() } ?: ZoneId.systemDefault()
}
