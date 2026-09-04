package com.institution.medmdt.user.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.institution.medmdt.user.data.ApiClient
import com.institution.medmdt.user.data.AgentDto
import com.institution.medmdt.user.data.ApiError
import com.institution.medmdt.user.data.EffectiveConfig
import com.institution.medmdt.user.data.FeedbackRequest
import com.institution.medmdt.user.data.MeResponse
import com.institution.medmdt.user.data.PolicyDto
import com.institution.medmdt.user.data.SessionRequest
import com.institution.medmdt.user.data.SessionResponse
import com.institution.medmdt.user.data.TokenStore
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class MdtUiState(
    val loading: Boolean = false,
    val error: String? = null,
    val me: MeResponse? = null,
    val config: EffectiveConfig? = null,
    val agents: List<AgentDto> = emptyList(),
    val selectedAgents: Set<String> = emptySet(),
    val running: Boolean = false,
    val result: SessionResponse? = null,
)

class MdtViewModel(application: Application) : AndroidViewModel(application) {

    private val tokenStore = TokenStore(application)
    private val api = ApiClient(application, tokenStore)

    private val _state = MutableStateFlow(MdtUiState())
    val state: StateFlow<MdtUiState> = _state.asStateFlow()

    val isSignedIn: Boolean get() = tokenStore.accessToken != null

    fun signIn(email: String, password: String, onDone: (Boolean) -> Unit) {
        viewModelScope.launch {
            _state.value = _state.value.copy(loading = true, error = null)
            runCatching {
                val login = api.login(email, password)
                tokenStore.accessToken = login.access_token
                tokenStore.refreshToken = login.refresh_token
                tokenStore.sessionId = login.session_id
                tokenStore.userEmail = login.user.email
                loadMe()
            }.onFailure { e ->
                _state.value = _state.value.copy(loading = false, error = friendlyError(e))
                onDone(false)
            }.onSuccess {
                _state.value = _state.value.copy(loading = false)
                onDone(true)
            }
        }
    }

    fun loadMe() {
        viewModelScope.launch {
            runCatching { api.me() }.onSuccess { me ->
                _state.value = _state.value.copy(me = me, config = me.config)
                if (!me.consent_required) loadAgents()
            }.onFailure { e ->
                _state.value = _state.value.copy(error = friendlyError(e))
            }
        }
    }

    fun loadAgents() {
        viewModelScope.launch {
            runCatching { api.agents() }.onSuccess { res ->
                _state.value = _state.value.copy(agents = res.agents)
            }.onFailure { e ->
                _state.value = _state.value.copy(error = friendlyError(e))
            }
        }
    }

    fun acceptConsent(policies: List<PolicyDto>) {
        viewModelScope.launch {
            runCatching {
                api.acceptPolicies(policies.map { it.key }, "android-0.1.0")
                loadMe()
            }.onFailure { e ->
                _state.value = _state.value.copy(error = friendlyError(e))
            }
        }
    }

    fun toggleAgent(key: String, selectable: Boolean) {
        if (!selectable) return // server decides availability (plan section 5)
        val current = _state.value.selectedAgents.toMutableSet()
        if (!current.add(key)) current.remove(key)
        _state.value = _state.value.copy(selectedAgents = current)
    }

    fun runSession(sessionType: String, question: String, context: String?) {
        viewModelScope.launch {
            _state.value = _state.value.copy(running = true, error = null, result = null)
            runCatching {
                api.runSession(
                    SessionRequest(
                        session_type = sessionType,
                        question = question,
                        clinical_context = context.takeUnless { it.isNullOrBlank() },
                        agent_keys = _state.value.selectedAgents.toList(),
                    )
                )
            }.onSuccess { response ->
                _state.value = _state.value.copy(running = false, result = response)
            }.onFailure { e ->
                _state.value = _state.value.copy(running = false, error = friendlyError(e))
            }
        }
    }

    fun sendFeedback(publicId: String, useful: Boolean?, comment: String? = null) {
        viewModelScope.launch {
            runCatching {
                api.sendFeedback(
                    publicId,
                    FeedbackRequest(
                        useful = useful,
                        categories = if (useful == false && comment != null) listOf("other") else null,
                        comment = comment,
                    ),
                )
            }
        }
    }

    fun signOut(onDone: () -> Unit) {
        viewModelScope.launch {
            runCatching { api.logout() }
            tokenStore.clear()
            _state.value = MdtUiState()
            onDone()
        }
    }

    fun clearError() {
        _state.value = _state.value.copy(error = null)
    }

    private fun friendlyError(e: Throwable): String = when {
        e is ApiError && e.code == "model_provider_not_configured" ->
            "No model provider is configured on the server. Contact your administrator."
        e is ApiError && e.code == "system_disabled" ->
            "The service has been disabled by the administrator."
        e is ApiError && e.code == "feature_disabled" ->
            "This feature is disabled for your institution."
        e is ApiError -> e.message
        else -> "Network error. Please check your connection and try again."
    }
}
