package com.institution.medmdt.developer.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.institution.medmdt.developer.data.AgentAdminDto
import com.institution.medmdt.developer.data.DashboardDto
import com.institution.medmdt.developer.data.FlagDto
import com.institution.medmdt.developer.data.LmarenaStatusDto
import com.institution.medmdt.developer.ui.DevUiState

@Composable
fun DashboardScreen(
    state: DevUiState,
    onSetFlag: (String, Boolean) -> Unit,
    onSetAgent: (String, Boolean) -> Unit,
    onSystemState: (String) -> Unit,
    onAcknowledge: (String) -> Unit,
    onReport: () -> Unit,
    onRunComparison: (String, List<String>) -> Unit,
    onRefresh: () -> Unit,
    onSignOut: () -> Unit,
) {
    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("MDT Developer", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
            Button(onClick = onRefresh) { Text("Refresh") }
            Button(onClick = onSignOut) { Text("Sign out") }
        }

        state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }

        state.dashboard?.let { StatusCard(it, onSystemState) }
        FlagsCard(state.flags, onSetFlag)
        AgentsCard(state.agents, onSetAgent)
        AlertsCard(state.dashboard, onAcknowledge)
        ReportCard(state.report, onReport)
        EvaluationCard(state, onRunComparison)
        AuditCard(state.audit)
    }
}

@Composable
private fun StatusCard(dashboard: DashboardDto, onSystemState: (String) -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("System status", fontWeight = FontWeight.SemiBold)
            Text(dashboard.label, fontSize = 18.sp)
            Row(modifier = Modifier.fillMaxWidth().padding(top = 10.dp)) {
                dashboard.counts.entries.forEach { (k, v) ->
                    Column(modifier = Modifier.padding(end = 16.dp)) {
                        Text("$v", fontWeight = FontWeight.Bold)
                        Text(k.replace("_", " "), fontSize = 11.sp, color = Color(0xFF62707F))
                    }
                }
            }
            Row(modifier = Modifier.padding(top = 12.dp)) {
                Button(
                    onClick = { onSystemState("disabled") },
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFB42318)),
                ) { Text("Emergency disable") }
                Button(
                    onClick = { onSystemState("active") },
                    modifier = Modifier.padding(start = 8.dp),
                ) { Text("Restore service") }
            }
        }
    }
}

@Composable
private fun FlagsCard(flags: List<FlagDto>, onSetFlag: (String, Boolean) -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("Feature flags", fontWeight = FontWeight.SemiBold)
            Text(
                "Remote configuration. Changes apply to every client immediately — no app update required.",
                fontSize = 11.sp, color = Color(0xFF62707F),
            )
            flags.forEach { flag ->
                Row(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(flag.key, modifier = Modifier.weight(1f), fontSize = 13.sp)
                    Switch(checked = flag.enabled, onCheckedChange = { onSetFlag(flag.key, it) })
                }
            }
        }
    }
}

@Composable
private fun AgentsCard(agents: List<AgentAdminDto>, onSetAgent: (String, Boolean) -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("Agents", fontWeight = FontWeight.SemiBold)
            agents.forEach { agent ->
                Row(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(agent.display_name, fontSize = 13.sp)
                        Text(
                            "${agent.agent_version} · ${agent.model ?: "default"} · safety ${agent.safety_score}",
                            fontSize = 11.sp, color = Color(0xFF62707F),
                        )
                    }
                    Checkbox(checked = agent.selectable, onCheckedChange = { onSetAgent(agent.agent_key, it) })
                }
            }
        }
    }
}

@Composable
private fun AlertsCard(dashboard: DashboardDto?, onAcknowledge: (String) -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("Safety alerts", fontWeight = FontWeight.SemiBold)
            val alerts = dashboard?.alerts.orEmpty()
            if (alerts.isEmpty()) Text("No alerts.", fontSize = 12.sp, color = Color(0xFF62707F))
            alerts.forEach { alert ->
                Card(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                    colors = CardDefaults.cardColors(
                        containerColor = when (alert.severity) {
                            "critical" -> Color(0xFFFDECEB)
                            "review" -> Color(0xFFFDF6E3)
                            else -> Color(0xFFF1F5F9)
                        },
                    ),
                ) {
                    Column(modifier = Modifier.padding(10.dp)) {
                        Text(alert.title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        Text(alert.detail, fontSize = 11.sp)
                        if (!alert.acknowledged) {
                            Button(onClick = { onAcknowledge(alert.id) }) { Text("Acknowledge") }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ReportCard(report: String?, onReport: () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("Daily report", fontWeight = FontWeight.SemiBold)
            Button(onClick = onReport) { Text("Generate today's report") }
            report?.let {
                Text(it, fontSize = 10.sp, modifier = Modifier.padding(top = 8.dp))
            }
        }
    }
}

@Composable
private fun EvaluationCard(state: DevUiState, onRunComparison: (String, List<String>) -> Unit) {
    var caseIds by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("Architecture comparison") }
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("Evaluation & LMArena", fontWeight = FontWeight.SemiBold)
            state.lmarena?.let { lm: LmarenaStatusDto ->
                Text("Enabled: ${lm.enabled} · endpoint: ${lm.endpoint_configured} · verified ${lm.verified_on}",
                    fontSize = 11.sp)
                Text(lm.note, fontSize = 11.sp, color = Color(0xFF62707F))
                Text("exports: ${lm.exports}", fontSize = 11.sp, color = Color(0xFF62707F))
            }
            OutlinedTextField(
                value = name, onValueChange = { name = it },
                label = { Text("Run name") }, modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
            )
            OutlinedTextField(
                value = caseIds, onValueChange = { caseIds = it },
                label = { Text("Case IDs (comma separated)") },
                modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
            )
            Button(onClick = { onRunComparison(name, caseIds.split(",").map { it.trim() }.filter { it.isNotEmpty() }) }) {
                Text("Run comparison")
            }
            state.runOutput?.let { Text(it, fontSize = 10.sp, modifier = Modifier.padding(top = 8.dp)) }
        }
    }
}

@Composable
private fun AuditCard(audit: List<String>) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("Audit log", fontWeight = FontWeight.SemiBold)
            audit.forEach { Text(it, fontSize = 10.sp) }
        }
    }
}
