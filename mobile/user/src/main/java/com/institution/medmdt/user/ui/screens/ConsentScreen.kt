package com.institution.medmdt.user.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.institution.medmdt.user.data.PolicyDto

/**
 * Consent gate (plan section 18). Acceptance is recorded server-side with the
 * policy version; if a policy changes materially the user must re-accept.
 */
@Composable
fun ConsentScreen(
    policies: List<PolicyDto>,
    onAccept: (List<PolicyDto>) -> Unit,
) {
    val checked = remember(policies) { mutableStateMapOf<String, Boolean>().apply { policies.forEach { put(it.key, false) } } }
    val allAccepted = policies.isNotEmpty() && policies.all { checked[it.key] == true }

    Column(
        modifier = Modifier.fillMaxSize().padding(20.dp).verticalScroll(rememberScrollState()),
    ) {
        Text("Consent & policy", style = MaterialTheme.typography.headlineSmall)
        Text(
            "All items must be accepted before use. Your acceptance is recorded with the policy version and timestamp.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(top = 4.dp, bottom = 12.dp),
        )

        policies.forEach { policy ->
            Row(
                modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp),
                verticalAlignment = Alignment.Top,
            ) {
                Checkbox(
                    checked = checked[policy.key] == true,
                    onCheckedChange = { checked[policy.key] = it },
                )
                Column(modifier = Modifier.padding(start = 8.dp)) {
                    Text(policy.title, style = MaterialTheme.typography.titleSmall)
                    Text(policy.body, style = MaterialTheme.typography.bodySmall)
                    Text("Version ${policy.version}", style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }

        Button(
            onClick = { onAccept(policies) },
            enabled = allAccepted,
            modifier = Modifier.fillMaxWidth().padding(top = 16.dp),
        ) { Text("Accept and continue") }
    }
}
