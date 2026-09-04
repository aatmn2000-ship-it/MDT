# Roadmap

## Phase 1 — Research MVP (this repository)

Enabled:

- Medical Question **ON**, Clinical Scenario **OFF** (developer can enable remotely)
- 17 specialty agents as extensible YAML definitions; 5–8 recommended for pilots
- Independent Round 1 → structured Round 2 → Leader adjudication → escalation (≤2 rounds)
- Independent Safety agent with block-and-reassess
- Uncertainty assessment and evidence labelling
- Institutional login, consent, RBAC, audit, kill switch, remote feature flags
- Anonymised research dataset + JSONL export
- Evaluation layer: four-architecture comparison + internal anonymised arena
- LMArena adapter: integrated, disabled by default, record-only (see [lmarena-integration.md](lmarena-integration.md))
- Web console for the user flow and developer dashboard
- Android sources for both apps (built in Android Studio / CI, not in this environment)

Deliberately out of scope: patient-identifiable data, document upload, image interpretation.

## Phase 2 — Clinical scenario support

Gate: adequate safety evaluation of Phase 1 output (block rate, hallucination reports,
disagreement quality, user feedback).

- Enable `FEATURE_CLINICAL_SCENARIO`
- Structured patient data entry: history, examination, investigations, imaging metadata,
  laboratory values, medications, comorbidities, clinical question
- ECG / image attachment pipeline with a redaction step
- Document upload (PDF) with the same untrusted-input handling
- Evidence retrieval service: claim → retrieval → source verification → citation
  (never manufacture citations; unverifiable claims stay `uncertain`)
- Additional specialties and per-agent model routing

## Phase 3 — Research platform

- Multiple model providers behind one adapter interface, per-agent model assignment
- Alternative Leader architectures (rotation, adversarial, human-in-the-loop) and Safety
  architectures (rule-based + model, dual-model consensus)
- External benchmarking (LMArena or another evaluator) **only** if terms permit, always
  separated from the clinical path
- Human expert comparison studies and prospective institutional evaluation
- Prospective metrics: diagnostic accuracy, reasoning quality, MDT performance, safety,
  efficiency (see `docs/protocol.md` and `app/services/evaluation.py`)

## Not planned

- Autonomous diagnosis or treatment ordering
- Consumer-facing public registration
- Storing patient-identifiable data without explicit institutional governance approval
