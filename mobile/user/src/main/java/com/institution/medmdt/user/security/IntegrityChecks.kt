package com.institution.medmdt.user.security

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import android.util.Log
import com.institution.medmdt.user.BuildConfig

/**
 * Client-side hardening. These are detection and delay mechanisms, NOT a
 * security boundary — assume the client can be compromised. The authoritative
 * controls (authentication, authorization, kill switch, audit) are enforced by
 * the server (plan sections 23, 25, 26).
 *
 * Server-side attestation (Play Integrity / App Attest) should be the real gate
 * for sensitive operations; this class only informs local risk decisions and
 * telemetry.
 */
object IntegrityChecks {

    private const val TAG = "IntegrityChecks"

    data class Result(
        val debuggable: Boolean,
        val debugBuild: Boolean,
        val likelyRooted: Boolean,
        val debuggerAttached: Boolean,
        val emulator: Boolean,
    ) {
        val insecure: Boolean
            get() = debuggable || likelyRooted || debuggerAttached
    }

    fun evaluate(context: Context): Result {
        val flags = context.applicationInfo.flags
        return Result(
            debuggable = (flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0,
            debugBuild = BuildConfig.DEBUG,
            likelyRooted = detectRoot(),
            debuggerAttached = android.os.Debug.isDebuggerConnected(),
            emulator = detectEmulator(),
        )
    }

    fun reportIfInsecure(context: Context) {
        val result = evaluate(context)
        if (result.insecure) {
            Log.w(TAG, "Insecure environment detected: $result")
            // Production: send a signal to the server so the session can be
            // flagged or refused, rather than trusting the device.
        }
    }

    private fun detectRoot(): Boolean {
        val paths = arrayOf(
            "/system/app/Superuser.apk",
            "/sbin/su",
            "/system/bin/su",
            "/system/xbin/su",
            "/data/local/xbin/su",
            "/data/local/bin/su",
            "/system/sd/xbin/su",
            "/system/bin/failsafe/su",
            "/data/local/su",
            "/magisk",
        )
        if (paths.any { java.io.File(it).exists() }) return true
        return try {
            Runtime.getRuntime().exec(arrayOf("which", "su")).inputStream.bufferedReader().readText().isNotBlank()
        } catch (e: Exception) {
            false
        }
    }

    private fun detectEmulator(): Boolean =
        Build.FINGERPRINT.startsWith("generic") ||
            Build.FINGERPRINT.startsWith("unknown") ||
            Build.MODEL.contains("google_sdk") ||
            Build.MODEL.contains("Emulator") ||
            Build.MODEL.contains("Android SDK built for x86") ||
            Build.MANUFACTURER.contains("Genymotion") ||
            Build.PRODUCT.contains("sdk_gphone")

    /** Non-persistent telemetry flag; never used as the only control. */
    fun installationSource(context: Context): String? = try {
        context.packageManager.getInstallerPackageName(context.packageName)
    } catch (e: PackageManager.NameNotFoundException) {
        null
    }

    fun isUsbDebuggingEnabled(context: Context): Boolean =
        Settings.Global.getInt(context.contentResolver, Settings.Global.ADB_ENABLED, 0) == 1
}
