package dev.focuslock.android.call

import dev.focuslock.android.data.api.ContactOut

/**
 * Matches the caller ID / dialled number the phone sees against emergency contacts, which the
 * dashboard stores in international format (+919812345678).
 *
 * Phones show the same number in several forms: `+91 98123 45678`, `0091…`, `098123 45678`
 * or just `9812345678`. Without a full numbering-plan database, the rule is deliberately
 * conservative:
 * - International forms (`+…`, `00…`) must match the contact exactly.
 * - A national form matches if, after dropping trunk zeros, it's the end of the contact's
 *   number and at least 7 digits long, and what's left over (the country code) is 1–3 digits.
 */
object PhoneNumbers {
    private const val MIN_NATIONAL_DIGITS = 7
    private const val MAX_COUNTRY_CODE_DIGITS = 3

    fun matches(raw: String?, contactE164: String): Boolean {
        if (raw.isNullOrBlank()) return false
        val contact = contactE164.filter(Char::isDigit)
        val trimmed = raw.trim()
        val digits = trimmed.filter(Char::isDigit)
        if (digits.isEmpty()) return false
        return when {
            trimmed.startsWith("+") -> digits == contact
            digits.startsWith("00") -> digits.removePrefix("00") == contact
            else -> {
                val national = digits.trimStart('0')
                national.length >= MIN_NATIONAL_DIGITS &&
                    contact.endsWith(national) &&
                    contact.length - national.length in 1..MAX_COUNTRY_CODE_DIGITS
            }
        }
    }

    fun findContact(raw: String?, contacts: List<ContactOut>): ContactOut? =
        contacts.firstOrNull { matches(raw, it.phoneE164) }
}
