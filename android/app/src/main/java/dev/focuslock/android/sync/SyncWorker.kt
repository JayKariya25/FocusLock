package dev.focuslock.android.sync

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.RefreshOutcome
import java.util.concurrent.TimeUnit

/** Implemented by the Application so the worker can find the repository (and tests can fake it). */
interface RepositoryOwner {
    val repository: FocusLockRepository
}

/** Background refresh: status, settings and the offline queue, every 15 min (Android's minimum). */
class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val repo = (applicationContext as RepositoryOwner).repository
        return when (repo.refresh()) {
            RefreshOutcome.Ok, RefreshOutcome.NotPaired, RefreshOutcome.Revoked -> Result.success()
            is RefreshOutcome.Failed -> if (runAttemptCount < 3) Result.retry() else Result.success()
        }
    }
}

class SyncScheduler(private val context: Context) {
    fun schedule() {
        val request = PeriodicWorkRequestBuilder<SyncWorker>(15, TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 1, TimeUnit.MINUTES)
            .build()
        WorkManager.getInstance(context)
            .enqueueUniquePeriodicWork(WORK_NAME, ExistingPeriodicWorkPolicy.KEEP, request)
    }

    fun cancel() {
        WorkManager.getInstance(context).cancelUniqueWork(WORK_NAME)
    }

    private companion object {
        const val WORK_NAME = "focuslock-sync"
    }
}
