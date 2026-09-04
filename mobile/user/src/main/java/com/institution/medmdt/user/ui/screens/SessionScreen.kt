package com.institution.medmdt.user.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.institution.medmdt.user.data.AgentDto

/** Question entry + manual specialty selection (plan section 5). */
@Composable
fun SessionScreen(
    sessionType: String,
    agents: List<AgentDto>,
    selected: Set<String>,
    running: Boolean,
    onToggle: (String, Boolean) -> Unit,
    onStart: (String, String?) -> Unit,
) {
    var question by remember { mutableStateOf("") }
    var context by remember { mutableStateOf("") }
    val isScenario = sessionType == "clinical_scenario"

    Column(
        modifier = Modifier.fillMaxSize().padding(20.dp).verticalScroll(rememberScrollState()),
    ) {
        Text(
            if (isScenario) "Clinical Scenario" else "Medical Question",
            style = MaterialTheme.typography.headlineSmall,
        )

        OutlinedTextField(
            value = question,
            onValueChange = { question = it },
            label = { Text(if (isScenario) "Clinical scenario" else "Question") },
            placeholder = {
                Text(
                    if (isScenario) "e.g. 68-year-old male with chest pain, ST depression, elevated troponin, CKD…"
                    else "e.g. Preferred management of severe symptomatic aortic stenosis with CKD?"
                )
            },
            minLines = 3,
            modifier = Modifier.fillMaxWidth().padding(top = 16.dp),
        )

        if (isScenario) {
            OutlinedTextField(
                value = context,
                onValueChange = { context = it },
                label = { Text("Additional context (avoid identifiable data)") },
                minLines = 3,
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
            )
        }

        Text(
            "Select specialists",
            style = MaterialTheme.typography.titleSmall,
            modifier = Modifier.padding(top = 20.dp),
        )
        Text(
            "Availability is controlled by the platform administrator and cannot be overridden.",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Column(modifier = Modifier.padding(top = 8.dp)) {
            agents.forEach { agent ->
                Row(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Checkbox(
                        checked = selected.contains(agent.agent_key),
                        onCheckedChange = { onToggle(agent.agent_key, agent.selectable) },
                        enabled = agent.selectable,
                    )
                    Column(modifier = Modifier.padding(start = 8.dp)) {
                        Text(agent.display_name, style = MaterialTheme.typography.bodyMedium)
                        Text(
                            "● ${agent.availability_label}",
                            style = MaterialTheme.typography.labelSmall,
                            color = if (agent.selectable) MaterialTheme.colorScheme.onSurfaceVariant
                            else MaterialTheme.colorScheme.error,
                        )
                    }
                }
            }
        }

        Button(
            onClick = { onStart(question.trim(), context.trim().ifBlank { null }) },
            enabled = !running && question.trim().length >= 10 && selected.size >= 2,
            modifier = Modifier.fillMaxWidth().padding(top = 20.dp),
        ) {
            if (running) CircularProgressIndicator() else Text("START MDT")
        }

        if (running) {
            Column(
                modifier = Modifier.fillMaxWidth().padding(top = 16.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                listOf(
                    "Round 1 — independent specialty analyses",
                    "Round 2 — structured cross-specialty critique",
                    "Leader adjudication",
                    "Independent safety review",
                    "Final structured answer",
                ).forEach { step ->
                    Text(
                        "• $step",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}
