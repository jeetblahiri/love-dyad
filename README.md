# Project DYAD

**A longitudinal computational study of attachment-conditioned relational dynamics in autonomous LLM agents.**

DYAD is a research platform. Pairs of fictional adult LLM agents live simulated everyday lives in a shared social
environment. They can meet, talk, plan, disagree, drift apart or end contact, and nothing is scripted. Their attachment
configuration (secure, anxious, avoidant, or a neutral control) is an experimental factor. The platform records everything
in an append-only, hash-chained event log, measures behaviour, non-reactive self-reports and blind observer codes, and
analyses dyads with appropriate dyadic statistics.

> **The simulation observes what agents do. It does not manufacture what the researcher expects.**

Start with **[`docs/spec_review_and_improvements.md`](docs/spec_review_and_improvements.md)**. It explains the design
decisions that make the study publishable: an attachment channel that avoids circularity, a neutral control, a blocked
persona design, APIM analysis, non-reactive instruments, a separation–reunion probe, and controls on the planted-effect pipeline.

## Quick start
```bash
make install            # Python 3.12 venv via uv + npm install
make test               # 60 backend tests + frontend type-check and build
make simulate-mock      # mock pilot: 10 dyads × 30 days → analysis, report, export bundle (~25 s)
make validate-pipeline  # positive/negative controls with planted synthetic effects
make benchmark          # model-selection benchmark (mock candidates by default)
make dev                # API on :8000 and dashboard on http://localhost:3000
```

### Run one pair using your ChatGPT login

The `codex` provider runs a fresh, read-only Codex CLI session for each model turn. Sign in to Codex with ChatGPT under the OS account that runs the DYAD backend. The provider checks this login and charges usage against your Codex allowance. DYAD records CLI-reported tokens and zero metered API spend. Its USD budget does not measure your remaining subscription allowance.

```bash
backend/.venv/bin/python -m dyad.cli create --config experiments/pilot_codex_one_day.yaml
backend/.venv/bin/python -m dyad.cli run <experiment-id-from-create>
```

The preset uses GPT-5.6 Luna for both partners in the neutral control and GPT-5.6 Sol for blinded observation, including an end-of-day assessment. Set `DYAD_CODEX_BIN` to select a specific CLI. By default DYAD uses the desktop runtime, the macOS ChatGPT app's bundled CLI, or `codex` on PATH. Codex manages its output token limit and prompt caching. Only model and reasoning effort are configurable generation settings for this provider.

The [full-study operations guide](docs/main_codex_operations.md) links the live status, day-by-day history and recovery instructions for the 150-pair study. The [analysis plan](docs/main_codex_analysis_plan.md) specifies the comparisons and eligibility rules.

### Run with API credentials
```bash
export ANTHROPIC_API_KEY=...
make estimate CONFIG=experiments/pilot_llm_haiku.yaml   # ≈ $2.67 for 10 dyads × 21 days
```
Then create the experiment in the dashboard (Experimental setup → Advanced YAML), validate it, generate the population and start.

## Repository layout
```
backend/dyad/
  config.py            experiment schema (rejects forced outcomes)
  simulation/          clock, conditions & blocked design, personality, attachment, biography, world & probes,
                       context (isolation), prompts, schemas, memory, state, relationship, conflict, observer,
                       instruments, milestones, cognition/episode/runner (window-atomic), checkpoints, population
  providers/           mock (synthetic agents), codex (ChatGPT login), anthropic, openai, replay, gateway (cache, budget, retry, ledger)
  metrics/             123-metric registry, computation, text features (LSM, quality flags)
  stats/               descriptives, bootstrap + t-intervals, effect sizes, APIM/MLM/GEE/Cox, power, trajectories
  benchmark/           100-item scenario bank, runner, judge, IRR, selection report
  api/                 FastAPI routers;  exports.py, report.py, protocol.py, jobs.py, cli.py, validation.py
backend/tests/         unit, integration, reproducibility, isolation, reliability, API
frontend/              Next.js dashboard (12 research pages + protocol + runs & costs)
experiments/           pilot, LLM pilot, main-study template, ablations, benchmark configs
docs/                  protocol, hypotheses, design, models, SAP, metrics dictionary, ethics, reproducibility, …
```

## Status
See [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md) for implementation milestones. The Codex pilot uses ChatGPT sign-in.
Validated questionnaires and human observer validation need researchers. The mock pilot
results are in [`docs/pilot_report.md`](docs/pilot_report.md). **Mock data is synthetic and is never research evidence.**

## Preprint and blinded review records
- **Manuscript PDF:** [`outputs/dyad-preprint/dyad-preprint.pdf`](outputs/dyad-preprint/dyad-preprint.pdf) (*Attachment and Self-Restraint Under Optional Contact in Language Model Simulations*)
- **LaTeX source & reproduction script:** [`outputs/dyad-preprint/source/`](outputs/dyad-preprint/source/) and [`outputs/dyad-preprint/reproduce.py`](outputs/dyad-preprint/reproduce.py)
- **Blinded transcript review records:** [`outputs/dyad-codex-ratings/`](outputs/dyad-codex-ratings/) and [`outputs/dyad-independent-review-v1/`](outputs/dyad-independent-review-v1/)

## Documentation
[research protocol](docs/research_protocol.md) · [hypotheses](docs/hypotheses.md) · [experimental design](docs/experimental_design.md) ·
[attachment model](docs/attachment_model.md) · [personality model](docs/personality_model.md) · [agent architecture](docs/agent_architecture.md) ·
[memory](docs/memory_architecture.md) · [state engine](docs/state_engine.md) · [relationship model](docs/relationship_model.md) ·
[metrics dictionary](docs/metrics_dictionary.md) · [statistical analysis plan](docs/statistical_analysis_plan.md) ·
[model benchmark](docs/model_benchmark.md) · [ethics & limitations](docs/ethics_and_limitations.md) · [reproducibility](docs/reproducibility.md) ·
[cost estimation](docs/cost_estimation.md) · [deployment](docs/deployment.md)
