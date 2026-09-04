package com.institution.medmdt.developer.data

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.institution.medmdt.developer.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class FlagDto(val key: String, val enabled: Boolean, val scope: String, val note: String?)
data class AgentAdminDto(
    val agent_key: String,
    val display_name: String,
    val state: String,
    val availability_label: String,
    val selectable: Boolean,
    val agent_version: String,
    val model: String?,
    val safety_score: Double,
    val evaluation_score: Double,
)
data class AlertDto(
    val id: String,
    val severity: String,
    val category: String,
    val title: String,
    val detail: String,
    val acknowledged: Boolean,
)
data class DashboardDto(
    val state: String,
    val label: String,
    val counts: Map<String, Int>,
    val alerts: List<AlertDto>,
)
data class LmarenaStatusDto(
    val enabled: Boolean,
    val endpoint_configured: Boolean,
    val verified_on: String,
    val note: String,
    val exports: Map<String, Int>,
)

class ApiError(val code: String, override val message: String) : RuntimeException(message)

/**
 * Administrative API. Every call is authorised server-side by role; hiding a
 * screen in this app is a convenience, never the control (plan section 24).
 */
class AdminApi(context: Context, baseUrl: String = BuildConfig.API_BASE_URL) {

    private val base = baseUrl.trimEnd('/')
    private val masterKey = MasterKey.Builder(context)
        .setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
    private val prefs = EncryptedSharedPreferences.create(
        context, "mdt_dev_prefs", masterKey,
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    )
    private val http = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .build()
    private val json = "application/json; charset=utf-8".toMediaType()

    var token: String?
        get() = prefs.getString("access_token", null)
        set(value) = prefs.edit().apply {
            if (value == null) remove("access_token") else putString("access_token", value)
        }.apply()

    private suspend fun call(method: String, path: String, body: JSONObject? = null): JSONObject =
        withContext(Dispatchers.IO) {
            val builder = Request.Builder().url("$base$path")
                .addHeader("Accept", "application/json")
            token?.let { builder.addHeader("Authorization", "Bearer $it") }
            when (method) {
                "GET" -> builder.get()
                "POST" -> builder.post((body?.toString() ?: "{}").toRequestBody(json))
                "PUT" -> builder.put((body?.toString() ?: "{}").toRequestBody(json))
                "PATCH" -> builder.patch((body?.toString() ?: "{}").toRequestBody(json))
            }
            http.newCall(builder.build()).execute().use { response ->
                val payload = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    val err = runCatching { JSONObject(payload).getJSONObject("error") }.getOrNull()
                    throw ApiError(
                        err?.optString("code") ?: "http_${response.code}",
                        err?.optString("message") ?: "Request failed (${response.code})",
                    )
                }
                if (payload.isBlank()) JSONObject() else JSONObject(payload)
            }
        }

    suspend fun login(email: String, password: String) {
        val res = call("POST", "/api/v1/auth/login",
            JSONObject().put("email", email).put("password", password))
        token = res.getString("access_token")
    }

    suspend fun dashboard(): DashboardDto {
        val res = call("GET", "/api/v1/analytics/dashboard")
        val status = res.getJSONObject("system_status")
        val alerts = res.getJSONArray("recent_alerts").let { arr ->
            (0 until arr.length()).map { i ->
                val o = arr.getJSONObject(i)
                AlertDto(
                    id = o.getString("id"),
                    severity = o.getString("severity"),
                    category = o.getString("category"),
                    title = o.getString("title"),
                    detail = o.optString("detail"),
                    acknowledged = o.getBoolean("acknowledged"),
                )
            }
        }
        val counts = res.getJSONObject("counts").let { obj ->
            obj.keys().asSequence().associateWith { obj.getInt(it) }
        }
        return DashboardDto(status.getString("state"), status.getString("label"), counts, alerts)
    }

    suspend fun flags(): List<FlagDto> {
        val res = call("GET", "/api/v1/config/flags")
        return res.getJSONArray("flags").let { arr ->
            (0 until arr.length()).map { i ->
                val o = arr.getJSONObject(i)
                FlagDto(o.getString("key"), o.getBoolean("enabled"), o.getString("scope"),
                    o.optString("note").ifBlank { null })
            }
        }
    }

    suspend fun setFlag(key: String, enabled: Boolean) {
        call("PUT", "/api/v1/config/flags",
            JSONObject().put("key", key).put("enabled", enabled))
    }

    suspend fun agents(): List<AgentAdminDto> {
        val res = call("GET", "/api/v1/agents")
        return res.getJSONArray("agents").let { arr ->
            (0 until arr.length()).map { i ->
                val o = arr.getJSONObject(i)
                AgentAdminDto(
                    agent_key = o.getString("agent_key"),
                    display_name = o.getString("display_name"),
                    state = o.getString("state"),
                    availability_label = o.getString("availability_label"),
                    selectable = o.getBoolean("selectable"),
                    agent_version = o.optString("agent_version"),
                    model = o.optString("model").ifBlank { null },
                    safety_score = o.optDouble("safety_score", 0.0),
                    evaluation_score = o.optDouble("evaluation_score", 0.0),
                )
            }
        }
    }

    suspend fun setAgentEnabled(agentKey: String, enabled: Boolean) {
        call("PATCH", "/api/v1/agents/$agentKey", JSONObject().put("enabled", enabled))
    }

    suspend fun setSystemState(state: String, reason: String) {
        call("PUT", "/api/v1/config/system-state",
            JSONObject().put("state", state).put("reason", reason))
    }

    suspend fun acknowledgeAlert(id: String) {
        call("POST", "/api/v1/analytics/alerts/$id/acknowledge", JSONObject())
    }

    suspend fun dailyReport(): String {
        val res = call("POST", "/api/v1/analytics/daily/generate", JSONObject())
        return res.getString("rendered")
    }

    suspend fun audit(limit: Int = 40): List<String> {
        val res = call("GET", "/api/v1/audit?limit=$limit")
        return res.getJSONArray("entries").let { arr ->
            (0 until arr.length()).map { i ->
                val o = arr.getJSONObject(i)
                "${o.getString("created_at")} · ${o.getString("action")} · ${o.optString("actor_email")}"
            }
        }
    }

    suspend fun lmarenaStatus(): LmarenaStatusDto {
        val res = call("GET", "/api/v1/evaluation/lmarena/status")
        val exports = res.getJSONObject("exports").let { obj ->
            obj.keys().asSequence().associateWith { obj.getInt(it) }
        }
        return LmarenaStatusDto(
            enabled = res.getBoolean("enabled"),
            endpoint_configured = res.getBoolean("endpoint_configured"),
            verified_on = res.optString("verified_on"),
            note = res.optString("note"),
            exports = exports,
        )
    }

    suspend fun runComparison(name: String, caseIds: List<String>): String {
        val arr = JSONArray().apply { caseIds.forEach { put(it) } }
        val res = call("POST", "/api/v1/evaluation/runs",
            JSONObject().put("name", name).put("case_ids", arr))
        return res.optJSONObject("aggregate_metrics")?.toString(2) ?: "Run started."
    }

    suspend fun logout() {
        runCatching { call("POST", "/api/v1/auth/logout", JSONObject()) }
        token = null
    }
}
