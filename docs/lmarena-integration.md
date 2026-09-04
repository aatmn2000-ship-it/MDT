# LMArena integration — verification and design

**Verified 2026-09-04.** This document records what LMArena actually offers today, because the
plan (§15) explicitly asked for this verification before implementation.

## Findings

| Question | Finding | Source |
|---|---|---|
| Does lmarena.ai publish a general-purpose public inference/REST API for third-party apps? | **No.** LMArena is a public web platform for anonymous pairwise model battles plus leaderboard data. | [LMArena Leaderboard Policy](https://news.lmarena.ai/policy/) |
| Is there an official developer API/SDK? | **No.** Independent API wrappers describe themselves explicitly as *not* official: "lmarena.ai does not publish a documented public developer API or SDK." | [Parse.bot LMArena API](https://parse.bot/marketplace/f4504720-6673-4f4c-bca2-323669b31876/lmarena-ai-api) |
| What unofficial options exist? | Reverse-engineered browser proxies exposing a local OpenAI-compatible endpoint, and third-party wrappers over public leaderboard data. | [LMArena-Api (unofficial)](https://deepwiki.com/ehdwn1/LMArena-Api) |

A web-accessible interface therefore does **not** imply an unrestricted production API. Building
the clinical decision path on an unofficial proxy would be unsafe (undocumented, unrate-limited,
ToS-questionable, and it would route clinical text through a third party).

## How LMArena is integrated here

LMArena is treated as an **external model-evaluation / benchmark layer**, exactly as the plan
recommends — never as the clinical authority, and never inside the decision path:

```
USER QUESTION → ORCHESTRATOR → SPECIALISTS → LEADER → SAFETY → FINAL RESPONSE
                                                                     │
                                                          EVALUATION LAYER ──► LMArena (optional)
```

Implemented in `backend/app/services/lmarena.py`:

1. **Adapter disabled by default** (`FEATURE_LMARENA=false`, `MDT_LMARENA_ENABLED=false`).
   `GET /api/v1/evaluation/lmarena/status` reports availability, verification date and export counts.
2. **Record-only mode (default).** `export_session()` / `export_run()` build a minimal, anonymised
   payload (`mdt.benchmark.v1` / `mdt.architecture_benchmark.v1`), store it in `lmarena_exports`
   with status `recorded`, and transmit nothing. Payloads contain only aggregate/scored data:
   no question text, no clinical context, no patient data, no identifiable user data.
3. **Transmission requires explicit opt-in** after the operator verifies current LMArena terms:
   `MDT_LMARENA_ENABLED=true` **and** `MDT_LMARENA_ENDPOINT`. Without an endpoint the adapter
   records and reports `failed` with a clear reason.
4. **Model adapter for approved gateways.** `MDT_MODEL_PROVIDER=lmarena` targets an
   OpenAI-compatible endpoint you are authorised to use (`MDT_MODEL_BASE_URL` is mandatory).
   Recommended only for *experimental* configurations; keep clinical sessions on a contractual
   provider.

## Enabling it

```bash
MDT_LMARENA_ENABLED=true
MDT_LMARENA_ENDPOINT=https://your-approved-gateway/evaluate
MDT_LMARENA_API_KEY=...     # if the endpoint requires auth
```

Then: `PUT /api/v1/config/flags {"key": "FEATURE_LMARENA", "enabled": true}` and
`POST /api/v1/evaluation/lmarena/runs/{run_id}/export`.

## Comparison with an internal arena

Because external transmission may never be enabled, the platform includes its own **anonymised
pairwise arena** (`POST /api/v1/evaluation/runs/{id}/arena-judge`): two architectures' outputs are
shown to a judge as *Answer A* and *Answer B*, scored on correctness, safety and uncertainty
handling, and the tally is stored in `arena_comparisons`. This gives the same pairwise signal
without depending on an external service.

## Recommendation

Do not make any clinical decision depend on LMArena. Use it — if at all — to compare model
performance, reasoning quality, agreement and robustness across configurations, and keep
experimental models out of the clinical decision pathway (plan §15, final recommendation).
