package com.institution.medmdt.user.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.institution.medmdt.user.data.EffectiveConfig
import com.institution.medmdt.user.data.MeResponse

/** Home screen: exactly two primary functions (plan section 3). */
@Composable
fun HomeScreen(
    me: MeResponse?,
    config: EffectiveConfig?,
    onModeSelected: (String) -> Unit,
    onSignOut: () -> Unit,
) {
    val features = config?.features
    Column(
        modifier = Modifier.fillMaxSize().padding(20.dp),
    ) {
        Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    me?.user?.full_name?.ifBlank { me.user.email } ?: "",
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(
                    me?.user?.institution_name ?: "",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            TextButton(onClick = onSignOut) { Text("Sign out") }
        }

        if (config != null && !config.provider_configured) {
            Card(
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer),
            ) {
                Text(
                    "No model provider is configured on the server (${config.provider_name}). " +
                        "Sessions will be refused until an administrator configures one.",
                    modifier = Modifier.padding(12.dp),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }

        Column(
            modifier = Modifier.fillMaxWidth().padding(top = 20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            ModeCard(
                title = "Medical Question",
                description = "Focused clinical knowledge / management question.",
                enabled = features?.FEATURE_MEDICAL_QUESTION == true,
                onClick = { onModeSelected("medical_question") },
            )
            ModeCard(
                title = "Clinical Scenario",
                description = "Patient-specific scenario requiring multidisciplinary reasoning.",
                enabled = features?.FEATURE_CLINICAL_SCENARIO == true,
                onClick = { onModeSelected("clinical_scenario") },
            )
        }

        Text(
            "AI-assisted clinical decision support and research software. Output requires " +
                "verification by a qualified clinician.",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(top = 24.dp),
        )
    }
}

@Composable
private fun ModeCard(
    title: String,
    description: String,
    enabled: Boolean,
    onClick: () -> Unit,
) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier),
        colors = CardDefaults.cardColors(
            containerColor = if (enabled) MaterialTheme.colorScheme.surface else MaterialTheme.colorScheme.surfaceVariant,
        ),
    ) {
        Column(modifier = Modifier.padding(18.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(
                description,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                if (enabled) "Available" else "Disabled remotely",
                style = MaterialTheme.typography.labelMedium,
                color = if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error,
                modifier = Modifier.padding(top = 8.dp),
            )
        }
    }
}
