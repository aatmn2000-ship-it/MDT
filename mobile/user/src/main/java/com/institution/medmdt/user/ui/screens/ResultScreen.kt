package com.institution.medmdt.user.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.institution.medmdt.user.ui.components.Bullets
import com.institution.medmdt.user.ui.components.DisclaimerBanner
import com.institution.medmdt.user.ui.components.Section

/**
 * Renders the standardised final answer (plan section 44).
 *
 * The output map is produced by the server; the client renders it verbatim and
 * never rewrites or "improves" clinical content.
 */
@Composable
fun ResultScreen(
    answer: Map<String, Any?>?,
    status: String,
    onFeedback: (Boolean) -> Unit,
    onDone: () -> Unit,
) {
    Column(
        modifier = Modifier.fillMaxSize().padding(20.dp).verticalScroll(rememberScrollState()),
    ) {
        when {
            answer == null -> Text("No result available.", style = MaterialTheme.typography.bodyMedium)
            status == "blocked" -> BlockedView(answer)
            status == "stopped" -> StoppedView(answer)
            status == "failed" -> FailedView(answer)
            else -> FullAnswerView(answer)
        }

        if (answer != null && status !in listOf("blocked", "stopped", "failed")) {
            Row(modifier = Modifier.fillMaxWidth().padding(top = 20.dp)) {
                OutlinedButton(onClick = { onFeedback(true) }, modifier = Modifier.weight(1f)) {
                    Text("👍 Useful")
                }
                OutlinedButton(
                    onClick = { onFeedback(false) },
                    modifier = Modifier.weight(1f).padding(start = 8.dp),
                ) { Text("👎 Not useful") }
            }
        }

        Button(onClick = onDone, modifier = Modifier.fillMaxWidth().padding(top = 12.dp)) {
            Text("Back to home")
        }
    }
}

@Composable
private fun FullAnswerView(answer: Map<String, Any?>) {
    DisclaimerBanner(
        text = "AI OUTPUT — CLINICIAN VERIFICATION REQUIRED. " +
            "This output does not replace clinical assessment, local protocols, " +
            "specialist consultation, or professional judgement.",
        highlight = true,
    )

    Section("Clinical interpretation") { Text(answer.string("clinical_interpretation")) }
    Section("Most likely diagnosis / answer") { Text(answer.string("most_likely")) }
    Section("Key supporting evidence") { Bullets(answer.list("key_supporting_evidence")) }

    Section("Specialty perspectives") {
        answer.mapList("specialty_perspectives").forEach { p ->
            Column(modifier = Modifier.padding(vertical = 6.dp)) {
                Text(
                    "${p.string("specialty")} — confidence ${p.nested("confidence").string("label")}",
                    style = MaterialTheme.typography.titleSmall,
                )
                Text(p.string("clinical_interpretation"), style = MaterialTheme.typography.bodySmall)
                if (p.nested("revised_position").boolean("changed")) {
                    Text(
                        "Revised after critique: ${p.nested("revised_position").string("summary")}",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
            }
        }
    }

    Section("Areas of agreement") { Bullets(answer.list("areas_of_agreement")) }

    Section("Areas of disagreement") {
        answer.mapList("areas_of_disagreement").forEach { d ->
            Column(modifier = Modifier.padding(vertical = 4.dp)) {
                Text(
                    d.string("topic") + if (d.boolean("clinically_important")) " · clinically important" else "",
                    style = MaterialTheme.typography.titleSmall,
                )
                Text(d.string("reason"), style = MaterialTheme.typography.bodySmall)
            }
        }
    }

    Section("Leader adjudication") {
        Text(answer.nested("leader_adjudication").string("decision_rationale"))
        Text(
            "Escalation rounds used: ${answer.nested("leader_adjudication").int("escalations_used")}",
            style = MaterialTheme.typography.labelSmall,
        )
        Bullets(answer.nested("leader_adjudication").list("minority_opinions_preserved"))
    }

    Section("Safety considerations") { Bullets(answer.list("safety_considerations")) }

    Section("Important uncertainty") {
        val u = answer.nested("important_uncertainty")
        Text("Overall confidence: ${u.string("overall_confidence")}")
        u.mapList("major_uncertainties").forEach { x ->
            Text("• ${x.string("uncertainty")} (impact: ${x.string("impact")})",
                style = MaterialTheme.typography.bodySmall)
        }
        Text("Recommended next information:", style = MaterialTheme.typography.labelSmall,
            modifier = Modifier.padding(top = 6.dp))
        Bullets(u.list("recommended_next_information"))
    }

    Section("Recommended next steps") { Bullets(answer.list("recommended_next_steps")) }

    Section("Evidence / references") {
        answer.mapList("evidence_references").take(20).forEach { e ->
            Text(
                "• [${e.string("evidence_level")}] ${e.string("claim")}" +
                    (e.string("source").takeIf { it.isNotBlank() }?.let { " — $it" } ?: " — no source (unverified)"),
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }

    val redFlags = answer.list("urgent_red_flags")
    if (redFlags.isNotEmpty()) {
        Section("Urgent red flags") { Bullets(redFlags) }
    }
}

@Composable
private fun BlockedView(answer: Map<String, Any?>) {
    DisclaimerBanner("FINALIZATION BLOCKED — critical safety issue detected.", highlight = true)
    Text(answer.string("message"), style = MaterialTheme.typography.bodyMedium)
    Text(answer.string("block_reason"), style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun StoppedView(answer: Map<String, Any?>) {
    DisclaimerBanner("ESCALATED — human specialist input required.", highlight = true)
    Text(answer.string("message"), style = MaterialTheme.typography.bodyMedium)
    Text(answer.string("stop_reason"), style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun FailedView(answer: Map<String, Any?>) {
    DisclaimerBanner("SESSION FAILED — no conclusion was produced.", highlight = true)
    Text(answer.string("message"), style = MaterialTheme.typography.bodyMedium)
}

/* --- defensive readers for the server-provided map ------------------------ */
private fun Map<String, Any?>.string(key: String): String = this[key] as? String ?: ""
private fun Map<String, Any?>.int(key: String): Int = (this[key] as? Number)?.toInt() ?: 0
private fun Map<String, Any?>.boolean(key: String): Boolean = this[key] as? Boolean ?: false

@Suppress("UNCHECKED_CAST")
private fun Map<String, Any?>.nested(key: String): Map<String, Any?> =
    this[key] as? Map<String, Any?> ?: emptyMap()

private fun Map<String, Any?>.list(key: String): List<String> =
    (this[key] as? List<*>)?.mapNotNull { it as? String } ?: emptyList()

@Suppress("UNCHECKED_CAST")
private fun Map<String, Any?>.mapList(key: String): List<Map<String, Any?>> =
    (this[key] as? List<*>)?.mapNotNull { it as? Map<String, Any?> } ?: emptyList()
