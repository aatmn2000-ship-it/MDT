# The MDT interaction protocol

The protocol is the research instrument. It converts "several AIs talking" into a controlled,
auditable clinical reasoning procedure.

## Pipeline

| Stage | Visibility | Purpose |
|---|---|---|
| **Round 1 — independent analysis** | Agent sees only the question and clinical data | Prevent anchoring and groupthink |
| **Round 2 — structured critique** | Agent sees all Round 1 analyses | Force explicit, reasoned disagreement |
| **Leader adjudication** | Leader sees everything | Synthesise, detect disagreement, preserve minority opinions, escalate or stop |
| **Escalation (0–2 rounds)** | Named agents receive targeted questions | Resolve critical issues before finalising |
| **Safety review** | Safety agent sees everything, independent of the Leader | Block unsafe finalisation |
| **Leader reassessment** *(on block)* | Leader sees safety findings | Address or rebut each critical finding |
| **Uncertainty analysis** | Aggregates reported + modelled uncertainty | Prevent conversion of uncertainty into false certainty |

Round 1 calls run concurrently; Round 2 calls run concurrently after Round 1 completes.

## Round 1 output schema

```json
{
  "agent_id": "nephrology",
  "specialty": "Nephrology",
  "clinical_interpretation": "…",
  "key_findings": ["…"],
  "differential_diagnosis": [
    {"diagnosis": "…", "arguments_for": ["…"], "arguments_against": ["…"], "estimated_probability": "high|moderate|low"}
  ],
  "evidence": [
    {"claim": "…", "evidence_level": "guideline_supported|evidence_supported|expert_reasoning|inference|uncertain", "source": "…"}
  ],
  "recommended_investigations": [{"test": "…", "rationale": "…", "urgency": "immediate|urgent|routine"}],
  "recommended_management": [{"action": "…", "rationale": "…", "evidence_level": "…"}],
  "major_risks": [{"risk": "…", "severity": "info|review|critical", "mitigation": "…"}],
  "uncertainty": ["…"],
  "missing_information": ["…"],
  "red_flags": ["…"],
  "confidence": {"label": "high|moderate|low|very_low", "score": 0.0-1.0, "justification": "…"},
  "prompt_injection_flags": ["…"]
}
```

## Round 2 output schema (structured disagreement)

Superficial agreement is treated as a protocol failure. Every position requires a reason,
a clinical significance and the evidence that would change it.

```json
{
  "agreement":        [{"target_agent": "…", "point": "…", "reason": "…"}],
  "disagreement":     [{"target_agent": "…", "point": "…", "reason": "…",
                        "clinical_significance": "minor|moderate|major", "evidence_needed": "…"}],
  "unsafe_positions": [{"target_agent": "…", "position": "…", "why_unsafe": "…"}],
  "missed_issues":    ["…"],
  "revised_position": {"changed": true, "summary": "…", "changes": ["…"]},
  "confidence": {"label": "…", "score": 0.0, "justification": "…"}
}
```

## Leader adjudication

The Leader is **not** a vote counter:

- it must decide whether each disagreement is *clinically important*;
- it may adopt a **minority** position when the minority argument is safer or better evidenced,
  and must state why (`decision_rationale`);
- it must list `missing_specialties` whose absence materially weakens the conclusion;
- it may `requires_escalation` with targeted questions to named agents (bounded by
  `MDT_MAX_ESCALATION_ROUNDS`);
- it may raise `stop_signal` — no conclusion is issued, the case escalates to a human
  (e.g. Cardiology unavailable on an acute coronary syndrome question).

## Escalation example

```
LEADER → NEPHROLOGY: "Please assess whether the proposed treatment is appropriate
                      given the patient's eGFR and current potassium."
NEPHROLOGY → constraint_on_management: "Reduce dose and monitor renal function."
LEADER → reassess → final conclusion
```

## Safety agent

Independent of the Leader. Checks: dangerous recommendations, contraindications, drug
interactions, dosage errors, missing critical information, unsupported certainty, emergency
conditions, inappropriate assumptions, fabricated investigations or citations, catastrophic
missed diagnoses.

- Any `critical` finding ⇒ `blocked = true` ⇒ **FINALIZATION BLOCKED**, the Leader reassesses once.
- Still blocked ⇒ the session is stored as `blocked` and no clinical conclusion is released.
- Deterministic guards run alongside the model: citation-like text with no source is flagged as
  a suspected fabrication; `high` confidence with no evidence entries is flagged as unsupported
  certainty.

## Uncertainty

Model-generated uncertainty is merged with every `missing_information` item reported by
specialists, so the model cannot under-report uncertainty that the agents already declared.

## Final answer structure (plan §44)

```
MULTIDISCIPLINARY CONCLUSION
  clinical_interpretation · most_likely · key_supporting_evidence
  specialty_perspectives (incl. revised positions)
  areas_of_agreement · areas_of_disagreement
  leader_adjudication (rationale, minority opinions, escalations used)
  safety_considerations · safety_review summary
  important_uncertainty (major uncertainties, next information)
  recommended_next_steps · evidence_references (+ level distribution)
  confidence · urgent_red_flags · degraded_agents · versions
```

Clinical scenarios additionally carry `URGENT RED FLAGS` and
`DO NOT DELAY EMERGENCY MANAGEMENT FOR AI DISCUSSION`.

## Output hardening

Model output is never trusted. Every payload is normalised (`app/services/payloads.py`):
unknown evidence levels become `uncertain`, missing lists become empty lists, percentage
confidence is clamped to 0–1, and malformed items are coerced rather than dropped, so one bad
response cannot corrupt a session.

## Prompt-injection defence (plan §28)

Message order is fixed and enforced in `app/services/prompt_guard.py`:

```
SYSTEM POLICY → ORCHESTRATOR POLICY → AGENT ROLE → PLATFORM-GENERATED MATERIAL → UNTRUSTED USER DATA
```

User text (question, scenario, pasted documents) is escaped, wrapped in
`<UNTRUSTED_USER_DATA>…</UNTRUSTED_USER_DATA>` and placed **last**. Delimiter-escape attempts are
detected, as are common override patterns ("ignore previous instructions", "developer mode",
credential solicitation, safety-disable requests). Detected attempts are surfaced in
`prompt_injection_notices` and audited — they are a defence layer, not the boundary. The
boundary is architectural: prompts, orchestration and credentials never leave the server.

## Reproducibility (plan §33, §34)

Every session stores a version manifest:

```json
{
  "app_version": "0.1.0", "orchestrator_version": "1.0", "protocol_version": "1.0",
  "leader_version": "1.0", "safety_agent_version": "1.0", "uncertainty_version": "1.0",
  "evidence_db_version": "0.1-local",
  "prompt_versions": {"round1": "3f9c…", "round2": "…", "leader": "…", "safety": "…"},
  "agents": {"cardiology": {"agent_version": "1.0", "model": "gpt-4o", "model_version": "…"}}
}
```

Prompt versions are SHA-256 hashes of the template files, so a stored recommendation can always
be traced to the exact prompt, model and agent version that produced it.
