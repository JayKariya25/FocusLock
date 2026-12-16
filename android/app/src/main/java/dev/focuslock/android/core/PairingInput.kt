package dev.focuslock.android.core

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** Validation for what the user types on the pairing screen. */
object PairingInput {
    private const val CODE_LENGTH = 8

    /** "abcd efgh" / "ABCD-EFGH" → "ABCDEFGH" (the backend ignores case and separators). */
    fun normalizeCode(raw: String): String = raw.uppercase().filter { it.isLetterOrDigit() }

    fun isCodeComplete(raw: String): Boolean = normalizeCode(raw).length == CODE_LENGTH

    /**
     * Returns the parsed base URL or an error message. Release builds require https so the
     * device token never travels in clear text.
     */
    fun parseServerUrl(raw: String, allowCleartext: Boolean): Result<HttpUrl> {
        val text = raw.trim().trimEnd('/')
        if (text.isEmpty()) return Result.failure(IllegalArgumentException("Enter the server URL"))
        val url = text.toHttpUrlOrNull()
            ?: return Result.failure(IllegalArgumentException("Not a valid http(s) URL"))
        if (!url.isHttps && !allowCleartext) {
            return Result.failure(IllegalArgumentException("Use an https:// URL"))
        }
        if (url.query != null || url.fragment != null) {
            return Result.failure(IllegalArgumentException("Remove the ?query or #fragment"))
        }
        return Result.success(url)
    }

    fun isValidName(name: String): Boolean = name.trim().length in 1..100
}
