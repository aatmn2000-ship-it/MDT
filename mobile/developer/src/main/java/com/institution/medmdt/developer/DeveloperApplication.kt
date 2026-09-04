package com.institution.medmdt.developer

import android.app.Application

class DeveloperApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        // The developer app is a privileged client: it can flip global feature
        // flags and operate the kill switch. Access is granted by role on the
        // server; nothing here bypasses that.
    }
}
