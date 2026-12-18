package dev.focuslock.android.data.api

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST

/** The device-facing part of the backend (`/api/v1`). Authenticated with the device JWT. */
interface FocusLockApi {
    @POST("pairing/claim")
    suspend fun claim(@Body body: PairingClaimIn): PairingClaimOut

    @GET("state")
    suspend fun state(): StatusOut

    @GET("settings")
    suspend fun settings(): SettingsOut

    @GET("contacts")
    suspend fun contacts(): List<ContactOut>

    @POST("emergency/redeem")
    suspend fun redeem(@Body body: OtpRedeemIn): StatusOut

    @POST("events/sync")
    suspend fun syncEvents(@Body body: EventSyncIn): EventSyncOut
}
