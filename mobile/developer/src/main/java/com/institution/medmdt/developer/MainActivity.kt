package com.institution.medmdt.developer

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.lifecycle.viewmodel.compose.viewModel
import com.institution.medmdt.developer.ui.DeveloperViewModel
import com.institution.medmdt.developer.ui.screens.DashboardScreen
import com.institution.medmdt.developer.ui.screens.LoginView

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { DeveloperApp() }
    }
}

@Composable
fun DeveloperApp(viewModel: DeveloperViewModel = viewModel()) {
    val state by viewModel.state.collectAsState()
    MaterialTheme(colorScheme = lightColorScheme()) {
        if (!state.signedIn) {
            LoginView(onLogin = viewModel::login, error = state.error)
        } else {
            DashboardScreen(
                state = state,
                onSetFlag = viewModel::setFlag,
                onSetAgent = viewModel::setAgentEnabled,
                onSystemState = { newState ->
                    viewModel.setSystemState(
                        newState,
                        if (newState == "disabled") "emergency disable from developer app" else "restored",
                    )
                },
                onAcknowledge = viewModel::acknowledge,
                onReport = viewModel::generateReport,
                onRunComparison = viewModel::runComparison,
                onRefresh = viewModel::refreshAll,
                onSignOut = { viewModel.signOut { } },
            )
        }
    }
}
