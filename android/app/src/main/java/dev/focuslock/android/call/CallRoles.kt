package dev.focuslock.android.call

import android.app.role.RoleManager
import android.content.Context
import android.content.Intent
import android.telephony.TelephonyManager

/**
 * The two Android roles call filtering needs. Each is granted once by the user through a
 * system dialog (a Device Owner can't grant roles itself):
 * - call screening: see incoming calls before they ring ([FocusLockScreeningService]);
 * - call redirection: see outgoing calls before they're placed ([FocusLockRedirectionService]).
 *
 * Both roles are exclusive: granting them takes them away from the app that held them (often
 * the phone app's spam filter).
 */
class CallRoles(context: Context) {
    private val roles = context.getSystemService(RoleManager::class.java)

    fun allHeld(): Boolean = ROLES.all { roles.isRoleAvailable(it) && roles.isRoleHeld(it) }

    /** Roles still to grant, in the order they're asked for. */
    fun missing(): List<String> = ROLES.filter { roles.isRoleAvailable(it) && !roles.isRoleHeld(it) }

    fun requestIntent(role: String): Intent = roles.createRequestRoleIntent(role)

    companion object {
        val ROLES = listOf(RoleManager.ROLE_CALL_SCREENING, RoleManager.ROLE_CALL_REDIRECTION)
    }
}

/** 112 and friends. Android also never passes real emergency calls to the call filter. */
class EmergencyNumbers(context: Context) {
    private val telephony = context.getSystemService(TelephonyManager::class.java)

    fun isEmergency(number: String): Boolean = try {
        telephony?.isEmergencyNumber(number) ?: fallback(number)
    } catch (_: RuntimeException) { // no telephony, or the phone process is restarting
        fallback(number)
    }

    private fun fallback(number: String) = number.filter(Char::isDigit) in FALLBACK

    private companion object {
        /** Used only if Android can't answer: India's numbers plus the common international ones. */
        val FALLBACK = setOf("112", "100", "101", "102", "108", "911", "999", "000")
    }
}
