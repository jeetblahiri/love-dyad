# Cost estimation and budget protection

## Pre-launch estimate (`make estimate CONFIG=…`, dashboard → Experimental setup → Validate)
estimated USD = dyad-days × (input tokens/dyad-day × input price + output tokens/dyad-day × output price).
It uses **measured** usage from completed runs with the same provider and model when available, and otherwise the heuristic of about
26 calls, 72k input tokens and 11k output tokens per dyad-day (both agents plus observer, including adaptive-thinking output).

Prices live in `backend/dyad/providers/models.yaml` (Anthropic list prices cached 2026-11-03). **Verify them before paid runs.**
Unknown models are refused: the gateway won't start without a price.

| Model | ≈ per dyad-day | Pilot: 10 dyads × 30 d | 10 blocks × 10 dyads × 45 d |
|---|---|---|---|
| Claude Opus 5.5 ($4 / $20 per MTok) | $0.51 | ≈ $150 | ≈ $2,300 |
| Claude Sonnet 5.5 ($2 / $10) | $0.25 | ≈ $76 | ≈ $1,150 |
| Claude Haiku 5.5 ($0.10 / $0.50) | $0.013 | ≈ $3.80 | ≈ $57 |

Prompt caching on the stable per-agent system prompt (on by default) reduces input cost. Measure cache hits in
`llm_calls.cache_read_tokens`.

## Protection
- Per-experiment ceiling (`budget.max_total_usd`), per-run (`per_run_usd`, overridable per run from the dashboard),
  per-simulated-day (`per_sim_day_usd`), plus a global process ceiling (`DYAD_GLOBAL_BUDGET_USD`).
- The check runs **before every call** using a conservative estimate. If it would exceed a limit, the window is rolled back and the run
  becomes `paused_budget` (resumable after you raise the limit). Warnings are logged at `warning_threshold` (80%).
- Failed calls are costed and shown separately. Spend survives crashes through the fsynced ledger.
- With `pause_at_limit: false` the limit becomes a warning only. Don't use this for paid runs.
