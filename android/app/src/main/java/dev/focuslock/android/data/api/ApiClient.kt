package dev.focuslock.android.data.api

import android.util.Log
import dev.focuslock.android.BuildConfig
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.HttpException
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import java.io.IOException
import java.util.concurrent.TimeUnit

val ApiJson = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
}

/** Every failure an API call can end in. The UI only ever sees these. */
sealed class ApiException(message: String, cause: Throwable? = null) : Exception(message, cause) {
    /** No network, DNS failure, timeout, or a 5xx. Retry later; queued work stays queued. */
    class Unavailable(message: String, cause: Throwable? = null) : ApiException(message, cause)

    /** Token rejected: the phone was unpaired from the dashboard. Pairing is needed again. */
    class Unauthorized(val code: String, message: String) : ApiException(message)

    /** The server understood the request and refused it (4xx other than 401). */
    class Rejected(
        val status: Int,
        val code: String,
        message: String,
        val extra: JsonObject = JsonObject(emptyMap()),
    ) : ApiException(message) {
        fun extraInt(key: String): Int? = (extra[key] as? JsonPrimitive)?.intOrNull
    }
}

object ApiClient {
    fun create(serverUrl: HttpUrl, token: () -> String?, client: OkHttpClient = baseClient): FocusLockApi {
        val http = client.newBuilder()
            .addInterceptor { chain ->
                val req = chain.request().newBuilder()
                    .header("User-Agent", "focuslock-android/${BuildConfig.VERSION_NAME}")
                token()?.let { req.header("Authorization", "Bearer $it") }
                chain.proceed(req.build())
            }
            .build()
        return Retrofit.Builder()
            .baseUrl(serverUrl.newBuilder().addPathSegments("api/v1/").build())
            .client(http)
            .addConverterFactory(ApiJson.asConverterFactory("application/json".toMediaType()))
            .build()
            .create(FocusLockApi::class.java)
    }

    private val baseClient: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(15, TimeUnit.SECONDS)
            .callTimeout(20, TimeUnit.SECONDS)
            .build()
    }
}

/** Runs an API call and maps every failure to an [ApiException]. */
suspend fun <T> apiCall(block: suspend () -> T): T = try {
    block()
} catch (e: HttpException) {
    throw toApiException(e.code(), e.response()?.errorBody()?.string())
} catch (e: IOException) {
    Log.w("FocusLockApi", "Request failed: ${e.javaClass.simpleName}: ${e.message}")
    throw ApiException.Unavailable(e.message ?: "Network error", e)
} catch (e: kotlinx.serialization.SerializationException) {
    throw ApiException.Unavailable("Unexpected response from the server", e)
}

/**
 * Parses both error shapes the backend produces:
 * domain errors `{"error": {"code", "message", ...extra}}` and validation errors
 * `{"detail": [{"loc", "msg"}]}`.
 */
fun toApiException(status: Int, body: String?): ApiException {
    if (status >= 500) return ApiException.Unavailable("Server error ($status)")
    val root = body?.let { runCatching { ApiJson.parseToJsonElement(it).jsonObject }.getOrNull() }
    val error = root?.get("error") as? JsonObject
    var code = "http_$status"
    var message = "Request failed ($status)"
    var extra = JsonObject(emptyMap())
    if (error != null) {
        code = error["code"]?.jsonPrimitive?.contentOrNull ?: code
        message = error["message"]?.jsonPrimitive?.contentOrNull ?: message
        extra = JsonObject(error - "code" - "message")
    } else if (root?.get("detail") != null) {
        code = "validation_error"
        message = runCatching {
            root["detail"]!!.jsonArray.first().jsonObject["msg"]!!.jsonPrimitive.content
        }.getOrDefault("Invalid request")
    }
    return if (status == 401) ApiException.Unauthorized(code, message)
    else ApiException.Rejected(status, code, message, extra)
}
