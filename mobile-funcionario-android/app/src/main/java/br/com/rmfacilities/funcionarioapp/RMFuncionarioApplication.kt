package br.com.rmfacilities.funcionarioapp

import android.app.Activity
import android.app.Application

internal object AppVersionCheckState {
    @Volatile var checked = false
    @Volatile var inProgress = false
}

class RMFuncionarioApplication : Application(), Application.ActivityLifecycleCallbacks {
    private var startedActivityCount = 0

    override fun onCreate() {
        super.onCreate()
        registerActivityLifecycleCallbacks(this)
        AppThemeManager.apply(this)
        val session = SessionManager(this)
        TelemetryLogger.init(this, session)
    }

    override fun onActivityStarted(activity: Activity) {
        if (startedActivityCount == 0) {
            AppVersionCheckState.checked = false
            AppVersionCheckState.inProgress = false
        }
        startedActivityCount++
    }

    override fun onActivityStopped(activity: Activity) {
        startedActivityCount = (startedActivityCount - 1).coerceAtLeast(0)
    }

    override fun onActivityCreated(activity: Activity, savedInstanceState: android.os.Bundle?) = Unit
    override fun onActivityResumed(activity: Activity) = Unit
    override fun onActivityPaused(activity: Activity) = Unit
    override fun onActivitySaveInstanceState(activity: Activity, outState: android.os.Bundle) = Unit
    override fun onActivityDestroyed(activity: Activity) = Unit
}
