# Retrofit, OkHttp, kotlinx.serialization and Room ship their own consumer rules.
# Keep the generic signatures of suspend API methods for Retrofit.
-keep,allowobfuscation,allowshrinking interface dev.focuslock.android.data.api.FocusLockApi
