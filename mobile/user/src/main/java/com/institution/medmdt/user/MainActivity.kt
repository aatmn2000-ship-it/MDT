package com.institution.medmdt.user

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.institution.medmdt.user.ui.MdtViewModel
import com.institution.medmdt.user.ui.screens.ConsentScreen
import com.institution.medmdt.user.ui.screens.HomeScreen
import com.institution.medmdt.user.ui.screens.LoginScreen
import com.institution.medmdt.user.ui.screens.ResultScreen
import com.institution.medmdt.user.ui.screens.SessionScreen
import com.institution.medmdt.user.ui.theme.MdtTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { MdtTheme { MdtApp() } }
    }
}

private object Routes {
    const val LOGIN = "login"
    const val CONSENT = "consent"
    const val HOME = "home"
    const val SESSION = "session/{type}"
    const val RESULT = "result"
}

@Composable
fun MdtApp(viewModel: MdtViewModel = viewModel()) {
    val navController: NavHostController = rememberNavController()
    val state by viewModel.state.collectAsState()

    LaunchedEffect(Unit) { if (viewModel.isSignedIn) viewModel.loadMe() }

    val start = if (viewModel.isSignedIn) Routes.HOME else Routes.LOGIN

    NavHost(navController = navController, startDestination = start) {
        composable(Routes.LOGIN) {
            LoginScreen(
                loading = state.loading,
                error = state.error,
                onSignIn = { email, password ->
                    viewModel.signIn(email, password) { ok ->
                        if (ok) {
                            val me = viewModel.state.value.me
                            navController.navigate(
                                if (me?.consent_required == true) Routes.CONSENT else Routes.HOME
                            ) { popUpTo(Routes.LOGIN) { inclusive = true } }
                        }
                    }
                },
            )
        }

        composable(Routes.CONSENT) {
            val policies = state.me?.outstanding_policies.orEmpty()
            ConsentScreen(policies = policies) { accepted ->
                viewModel.acceptConsent(accepted)
                navController.navigate(Routes.HOME) { popUpTo(Routes.CONSENT) { inclusive = true } }
            }
        }

        composable(Routes.HOME) {
            HomeScreen(
                me = state.me,
                config = state.config,
                onModeSelected = { type ->
                    navController.navigate("session/$type")
                },
                onSignOut = {
                    viewModel.signOut {
                        navController.navigate(Routes.LOGIN) { popUpTo(0) { inclusive = true } }
                    }
                },
            )
        }

        composable(Routes.SESSION) { backStackEntry ->
            val type = backStackEntry.arguments?.getString("type") ?: "medical_question"
            SessionScreen(
                sessionType = type,
                agents = state.agents,
                selected = state.selectedAgents,
                running = state.running,
                onToggle = viewModel::toggleAgent,
                onStart = { question, context ->
                    viewModel.runSession(type, question, context)
                    navController.navigate(Routes.RESULT)
                },
            )
        }

        composable(Routes.RESULT) {
            val result = state.result
            ResultScreen(
                answer = result?.final_answer,
                status = result?.status ?: "unknown",
                onFeedback = { useful ->
                    result?.public_id?.let { viewModel.sendFeedback(it, useful) }
                },
                onDone = { navController.navigate(Routes.HOME) { popUpTo(Routes.HOME) { inclusive = true } } },
            )
        }
    }
}
