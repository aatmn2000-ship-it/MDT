package com.institution.medmdt.user

import android.app.Application
import android.os.StrictMode
import com.institution.medmdt.user.security.IntegrityChecks

/**
 * Application entry point.
 *
 * Nothing sensitive lives in the client: no model credentials, no master
 * prompts, no orchestration logic (plan section 26). The app holds only a
 * short-lived access token in encrypted storage.
 */
class MdtUserApplication : Application() {

    override fun onCreate() {
        super.onCreate()
        if (BuildConfig.DEBUG.not()) {
            StrictMode.setThreadPolicy(
                StrictMode.ThreadPolicy.Builder()
                    .detectNetwork()
                    .penaltyDeath()
                    .build()
            )
        }
        IntegrityChecks.reportIfInsecure(this)
    }
}
