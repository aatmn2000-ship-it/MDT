package com.institution.medmdt.user.data

/**
 * Wire models. The client is intentionally dumb: it renders whatever the server
 * sends, including feature availability and agent activation state. It never
 * decides what is enabled (plan sections 4, 5).
 */
data class UserDto(
    val id: String,
    val email: String,
    val full_name: String,
    val roles: List<String>,
    val status: String,
    val institution_name: String?,
)

data class InstitutionDto(
    val id: String,
    val name: String,
    val code: String,
    val status: String,
)

data class FeatureConfig(
    val FEATURE_MEDICAL_QUESTION: Boolean = false,
    val FEATURE_CLINICAL_SCENARIO: Boolean = false,
    val FEATURE_EVALUATION: Boolean = false,
    val FEATURE_LMARENA: Boolean = false,
    val FEATURE_SAFETY_AGENT: Boolean = false,
    val FEATURE_LEADER_ESCALATION: Boolean = false,
    val FEATURE_RESEARCH_EXPORT: Boolean = false,
)

data class EffectiveConfig(
    val features: FeatureConfig,
    val system_state: String,
    val system_reason: String?,
    val provider_configured: Boolean,
    val provider_name: String,
)

data class MeResponse(
    val user: UserDto,
    val institution: InstitutionDto,
    val consent_required: Boolean,
    val outstanding_policies: List<PolicyDto>,
    val config: EffectiveConfig,
)

data class PolicyDto(
    val key: String,
    val version: String,
    val title: String,
    val body: String,
)

data class LoginResponse(
    val access_token: String,
    val refresh_token: String,
    val expires_at: String,
    val session_id: String,
    val user: UserDto,
    val consent_required: Boolean,
    val outstanding_policies: List<PolicyDto>,
)

data class AgentDto(
    val agent_key: String,
    val display_name: String,
    val specialty: String,
    val focus_areas: List<String>,
    val state: String,
    val availability_label: String,
    val selectable: Boolean,
    val agent_version: String,
    val model: String?,
    val safety_score: Double,
    val evaluation_score: Double,
)

data class AgentsResponse(val agents: List<AgentDto>, val selectable_count: Int)

data class SessionRequest(
    val session_type: String,
    val question: String,
    val clinical_context: String? = null,
    val agent_keys: List<String>,
)

data class SessionResponse(
    val session_id: String,
    val public_id: String,
    val status: String,
    val final_answer: Map<String, Any?>?,
    val metrics: Map<String, Any?>?,
)

data class SessionSummary(
    val public_id: String,
    val session_type: String,
    val status: String,
    val question_preview: String,
    val agents: List<String>,
    val started_at: String,
)

data class FeedbackRequest(
    val useful: Boolean? = null,
    val categories: List<String>? = null,
    val comment: String? = null,
)

/** Thrown for structured API errors returned by the platform. */
class ApiError(val code: String, override val message: String) : RuntimeException(message)
