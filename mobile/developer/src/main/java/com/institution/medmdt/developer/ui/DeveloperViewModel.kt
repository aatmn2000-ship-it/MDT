package com.institution.medmdt.developer.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.institution.medmdt.developer.data.AdminApi
import com.institution.medmdt.developer.data.AgentAdminDto
import com.institution.medmdt.developer.data.AlertDto
import com.institution.medmdt.developer.data.DashboardDto
import com.institution.medmdt.developer.data.FlagDto
import com.institution.medmdt.developer.data.LmarenaStatusDto
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class DevUiState(
    val loading: Boolean = false,
    val signedIn: Boolean = false,
    val error: String? = null,
    val dashboard: DashboardDto? = null,
    val flags: List<FlagDto> = emptyList(),
    val agents: List<AgentAdminDto> = emptyList(),
    val report: String? = null,
    val audit: List<String> = emptyList(),
    val lmarena: LmarenaStatusDto? = null,
    val runOutput: String? = null,
)

class DeveloperViewModel(application: Application) : AndroidViewModel(application) {

    private val api = AdminApi(application)

    private val _state = MutableStateFlow(DevUiState(signedIn = api.token != null))
    val state: StateFlow<DevUiState> = _state.asStateFlow()

    init {
        if (api.token != null) refreshAll()
    }

    fun login(email: String, password: String) {
        viewModelScope.launch {
            _state.value = _state.value.copy(loading = true, error = null)
            runCatching {
                api.login(email, password)
                refreshAll()
            }.onFailure { e ->
                _state.value = _state.value.copy(loading = false, error = e.message)
            }.onSuccess {
                _state.value = _state.value.copy(loading = false, signedIn = true)
            }
        }
    }

    fun refreshAll() {
        viewModelScope.launch {
            _state.value = _state.value.copy(loading = true, error = null)
            try {
                _state.value = _state.value.copy(
                    dashboard = api.dashboard(),
                    flags = api.flags(),
                    agents = api.agents(),
                    lmarena = runCatching { api.lmarenaStatus() }.getOrNull(),
                    audit = runCatching { api.audit(20) }.getOrNull().orEmpty(),
                )
            } catch (e: Exception) {
                _state.value = _state.value.copy(error = e.message)
            } finally {
                _state.value = _state.value.copy(loading = false)
            }
        }
    }

    fun setFlag(key: String, enabled: Boolean) {
        viewModelScope.launch {
            runCatching { api.setFlag(key, enabled); api.flags() }
                .onSuccess { _state.value = _state.value.copy(flags = it) }
                .onFailure { e -> _state.value = _state.value.copy(error = e.message) }
        }
    }

    fun setAgentEnabled(key: String, enabled: Boolean) {
        viewModelScope.launch {
            runCatching { api.setAgentEnabled(key, enabled); api.agents() }
                .onSuccess { _state.value = _state.value.copy(agents = it) }
                .onFailure { e -> _state.value = _state.value.copy(error = e.message) }
        }
    }

    fun setSystemState(state: String, reason: String) {
        viewModelScope.launch {
            runCatching { api.setSystemState(state, reason); api.dashboard() }
                .onSuccess { _state.value = _state.value.copy(dashboard = it) }
                .onFailure { e -> _state.value = _state.value.copy(error = e.message) }
        }
    }

    fun acknowledge(id: String) {
        viewModelScope.launch {
            runCatching { api.acknowledgeAlert(id); api.dashboard() }
                .onSuccess { _state.value = _state.value.copy(dashboard = it) }
        }
    }

    fun generateReport() {
        viewModelScope.launch {
            runCatching { api.dailyReport() }
                .onSuccess { _state.value = _state.value.copy(report = it) }
                .onFailure { e -> _state.value = _state.value.copy(error = e.message) }
        }
    }

    fun runComparison(name: String, caseIds: List<String>) {
        viewModelScope.launch {
            _state.value = _state.value.copy(runOutput = "Running…")
            runCatching { api.runComparison(name, caseIds) }
                .onSuccess { _state.value = _state.value.copy(runOutput = it) }
                .onFailure { e -> _state.value = _state.value.copy(runOutput = "Failed: ${e.message}") }
        }
    }

    fun signOut(onDone: () -> Unit) {
        viewModelScope.launch {
            api.logout()
            _state.value = DevUiState()
            onDone()
        }
    }
}

// Convenience accessor used by the UI for alert severity colours.
fun severityColor(severity: String): Long = when (severity) {
    "critical" -> 0xFFB42318
    "review" -> 0xFFB8860B
    else -> 0xFF62707F
}
