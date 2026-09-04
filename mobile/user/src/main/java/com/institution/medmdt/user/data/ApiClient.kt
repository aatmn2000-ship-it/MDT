package com.institution.medmdt.user.data

import android.content.Context
import com.institution.medmdt.user.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Minimal API client.
 *
 * All requests are relative to the server base URL; there is no direct
 * third-party model access from the device. Every privileged decision
 * (feature availability, agent activation, kill switch, consent) is resolved
 * server-side on each request.
 */
class ApiClient(
    context: Context,
    private val tokenStore: TokenStore,
    baseUrl: String = BuildConfig.API_BASE_URL,
) {

    private val base = baseUrl.trimEnd('/')

    private val http = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(180, TimeUnit.SECONDS) // MDT sessions are long-running
        .writeTimeout(30, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .build()

    private val json = "application/json; charset=utf-8".toMediaType()

    private suspend fun call(
        method: String,
        path: String,
        body: JSONObject? = null,
        authenticated: Boolean = true,
    ): JSONObject = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url("$base$path")
        if (authenticated) {
            val token = tokenStore.accessToken
                ?: throw ApiError("authentication_failed", "Signed out. Please sign in again.")
            builder.addHeader("Authorization", "Bearer $token")
        }
        builder.addHeader("Accept", "application/json")
        when (method) {
            "GET" -> builder.get()
            "POST" -> builder.post((body?.toString() ?: "{}").toRequestBody(json))
            "PUT" -> builder.put((body?.toString() ?: "{}").toRequestBody(json))
            "PATCH" -> builder.patch((body?.toString() ?: "{}").toRequestBody(json))
        }
        http.newCall(builder.build()).execute().use { response ->
            val payload = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val message = try {
                    JSONObject(payload).getJSONObject("error").getString("message")
                } catch (e: Exception) {
                    "Request failed (${response.code})"
                }
                val code = try {
                    JSONObject(payload).getJSONObject("error").getString("code")
                } catch (e: Exception) {
                    "http_${response.code}"
                }
                throw ApiError(code, message)
            }
            if (payload.isBlank()) JSONObject() else JSONObject(payload)
        }
    }

    suspend fun login(email: String, password: String): LoginResponse {
        val body = JSONObject().put("email", email).put("password", password)
        val res = call("POST", "/api/v1/auth/login", body, authenticated = false)
        return jsonToLogin(res)
    }

    suspend fun me(): MeResponse {
        val res = call("GET", "/api/v1/auth/me")
        val user = res.getJSONObject("user")
        val config = res.getJSONObject("config")
        return MeResponse(
            user = UserDto(
                id = user.getString("id"),
                email = user.getString("email"),
                full_name = user.optString("full_name"),
                roles = user.getJSONArray("roles").toList(),
                status = user.optString("status"),
                institution_name = user.optString("institution_name").ifBlank { null },
            ),
            institution = InstitutionDto(
                id = res.getJSONObject("institution").getString("id"),
                name = res.getJSONObject("institution").getString("name"),
                code = res.getJSONObject("institution").getString("code"),
                status = res.getJSONObject("institution").optString("status"),
            ),
            consent_required = res.getBoolean("consent_required"),
            outstanding_policies = res.getJSONArray("outstanding_policies").toPolicies(),
            config = parseConfig(config),
        )
    }

    suspend fun acceptPolicies(keys: List<String>, appVersion: String) {
        val accepted = JSONArray()
        keys.forEach { accepted.put(JSONObject().put("policy_key", it)) }
        val body = JSONObject().put("accepted", accepted).put("app_version", appVersion)
        call("POST", "/api/v1/auth/consent", body)
    }

    suspend fun agents(): AgentsResponse {
        val res = call("GET", "/api/v1/agents")
        val list = res.getJSONArray("agents")
        val agents = (0 until list.length()).map { i ->
            val o = list.getJSONObject(i)
            AgentDto(
                agent_key = o.getString("agent_key"),
                display_name = o.getString("display_name"),
                specialty = o.getString("specialty"),
                focus_areas = o.optJSONArray("focus_areas")?.toList() ?: emptyList(),
                state = o.getString("state"),
                availability_label = o.getString("availability_label"),
                selectable = o.getBoolean("selectable"),
                agent_version = o.optString("agent_version"),
                model = o.optString("model").ifBlank { null },
                safety_score = o.optDouble("safety_score", 0.0),
                evaluation_score = o.optDouble("evaluation_score", 0.0),
            )
        }
        return AgentsResponse(agents, res.optInt("selectable_count", agents.size))
    }

    suspend fun runSession(request: SessionRequest): SessionResponse {
        val keys = JSONArray().apply { request.agent_keys.forEach { put(it) } }
        val body = JSONObject()
            .put("session_type", request.session_type)
            .put("question", request.question)
            .put("agent_keys", keys)
        request.clinical_context?.let { body.put("clinical_context", it) }
        val res = call("POST", "/api/v1/mdt/sessions", body)
        return SessionResponse(
            session_id = res.getString("session_id"),
            public_id = res.getString("public_id"),
            status = res.getString("status"),
            final_answer = res.optJSONObject("final_answer")?.toMap(),
            metrics = res.optJSONObject("metrics")?.toMap(),
        )
    }

    suspend fun session(publicId: String): JSONObject = call("GET", "/api/v1/mdt/sessions/$publicId")

    suspend fun history(limit: Int = 25): List<SessionSummary> {
        val res = call("GET", "/api/v1/mdt/sessions?limit=$limit")
        val list = res.getJSONArray("sessions")
        return (0 until list.length()).map { i ->
            val o = list.getJSONObject(i)
            SessionSummary(
                public_id = o.getString("public_id"),
                session_type = o.getString("session_type"),
                status = o.getString("status"),
                question_preview = o.optString("question_preview"),
                agents = o.optJSONArray("agents")?.toList() ?: emptyList(),
                started_at = o.optString("started_at"),
            )
        }
    }

    suspend fun sendFeedback(publicId: String, request: FeedbackRequest) {
        val body = JSONObject()
        request.useful?.let { body.put("useful", it) }
        request.categories?.let { body.put("categories", JSONArray().apply { it.forEach { c -> put(c) } }) }
        request.comment?.let { body.put("comment", it) }
        call("POST", "/api/v1/mdt/sessions/$publicId/feedback", body)
    }

    suspend fun logout() {
        runCatching { call("POST", "/api/v1/auth/logout", JSONObject()) }
        tokenStore.clear()
    }

    private fun jsonToLogin(res: JSONObject): LoginResponse {
        val user = res.getJSONObject("user")
        return LoginResponse(
            access_token = res.getString("access_token"),
            refresh_token = res.getString("refresh_token"),
            expires_at = res.getString("expires_at"),
            session_id = res.getString("session_id"),
            user = UserDto(
                id = user.getString("id"),
                email = user.getString("email"),
                full_name = user.optString("full_name"),
                roles = user.getJSONArray("roles").toList(),
                status = user.optString("status"),
                institution_name = user.optString("institution_name").ifBlank { null },
            ),
            consent_required = res.optBoolean("consent_required", true),
            outstanding_policies = res.optJSONArray("outstanding_policies")?.toPolicies() ?: emptyList(),
        )
    }

    private fun parseConfig(o: JSONObject): EffectiveConfig {
        val f = o.getJSONObject("features")
        return EffectiveConfig(
            features = FeatureConfig(
                FEATURE_MEDICAL_QUESTION = f.optBoolean("FEATURE_MEDICAL_QUESTION", false),
                FEATURE_CLINICAL_SCENARIO = f.optBoolean("FEATURE_CLINICAL_SCENARIO", false),
                FEATURE_EVALUATION = f.optBoolean("FEATURE_EVALUATION", false),
                FEATURE_LMARENA = f.optBoolean("FEATURE_LMARENA", false),
                FEATURE_SAFETY_AGENT = f.optBoolean("FEATURE_SAFETY_AGENT", false),
                FEATURE_LEADER_ESCALATION = f.optBoolean("FEATURE_LEADER_ESCALATION", false),
                FEATURE_RESEARCH_EXPORT = f.optBoolean("FEATURE_RESEARCH_EXPORT", false),
            ),
            system_state = o.optString("system_state", "active"),
            system_reason = o.optString("system_reason").ifBlank { null },
            provider_configured = o.optBoolean("provider_configured", false),
            provider_name = o.optString("provider_name", "none"),
        )
    }

    private fun JSONArray.toList(): List<String> =
        (0 until length()).map { i -> getString(i) }

    private fun JSONArray.toPolicies(): List<PolicyDto> =
        (0 until length()).map { i ->
            val o = getJSONObject(i)
            PolicyDto(
                key = o.getString("key"),
                version = o.getString("version"),
                title = o.getString("title"),
                body = o.optString("body"),
            )
        }

    private fun JSONObject.toMap(): Map<String, Any?> =
        keys().asSequence().associateWith { key -> opt(key) }

    companion object {
        const val SESSION_TYPE_QUESTION = "medical_question"
        const val SESSION_TYPE_SCENARIO = "clinical_scenario"
    }
}
