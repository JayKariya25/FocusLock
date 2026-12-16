package dev.focuslock.android.core

import java.time.Duration
import java.time.Instant

/**
 * The phone's clock can be wrong. Countdowns (e.g. "relocks in 12:03") use the server's clock,
 * estimated from the last response: offset = server_time − midpoint of the request.
 */
data class ServerClock(val offsetMillis: Long = 0) {
    fun now(local: Instant = Instant.now()): Instant = local.plusMillis(offsetMillis)

    companion object {
        fun estimate(serverTime: Instant, sentAt: Instant, receivedAt: Instant): ServerClock {
            val midpoint = sentAt.plus(Duration.between(sentAt, receivedAt).dividedBy(2))
            return ServerClock(Duration.between(midpoint, serverTime).toMillis())
        }
    }
}
