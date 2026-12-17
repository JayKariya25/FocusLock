package dev.focuslock.android

import android.app.Application
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.sync.RepositoryOwner

class FocusLockApp : Application(), RepositoryOwner {
    lateinit var container: AppContainer
        private set

    override val repository: FocusLockRepository get() = container.repository

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        // Harmless when unpaired: the worker returns immediately.
        container.syncScheduler.schedule()
        // Applies the lock right away (also after a reboot or update) and keeps it applied.
        container.lockEnforcer.start()
    }
}
