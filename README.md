# AfterHours

**Longitudinal simulations of attachment and self-restraint when contact is optional in language model agents.**

AfterHours (implemented in the `dyad` Python package) is a social simulation platform in which pairs of fictional adult language-model agents live everyday schedules with jobs, hobbies, outside friends, and asynchronous clocks. They can meet, talk, make plans, disagree, drift apart, or end contact, and nothing is scripted. Their attachment configuration (secure, anxious, avoidant, or a neutral control) is an experimental factor. The platform records every event in an append-only, hash-chained log, measures public behavior, non-reactive self-reports, private deliberations, and blind observer codes, and analyzes matched persona pairs across role reversals.

> **The simulation observes what agents do. It does not manufacture what the researcher expects.**

Start with **[`docs/spec_review_and_improvements.md`](docs/spec_review_and_improvements.md)**. It explains the design
decisions that make the study publishable: an attachment channel that avoids circularity, a neutral control, a blocked
persona design, APIM analysis, non-reactive instruments, a separation–reunion probe, and controls on the planted-effect pipeline.

[Matched follow-up study and recorded results](#matched-codex-follow-up-study)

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
- **Manuscript PDF (Study 1 + Study 2, 450 runs):** [`outputs/dyad-preprint/dyad-preprint.pdf`](outputs/dyad-preprint/dyad-preprint.pdf) (*Attachment and Self-Restraint When Contact Is Optional in Language Model Simulations*)
- **LaTeX source & reproduction script:** [`outputs/dyad-preprint/source/`](outputs/dyad-preprint/source/) and [`outputs/dyad-preprint/reproduce.py`](outputs/dyad-preprint/reproduce.py)
- **Blinded transcript review & calibration records:** [`outputs/dyad-codex-ratings/`](outputs/dyad-codex-ratings/), [`outputs/dyad-independent-review-v1/`](outputs/dyad-independent-review-v1/), and [`outputs/study2/`](outputs/study2/)

## Documentation
[research protocol](docs/research_protocol.md) · [hypotheses](docs/hypotheses.md) · [experimental design](docs/experimental_design.md) ·
[attachment model](docs/attachment_model.md) · [personality model](docs/personality_model.md) · [agent architecture](docs/agent_architecture.md) ·
[memory](docs/memory_architecture.md) · [state engine](docs/state_engine.md) · [relationship model](docs/relationship_model.md) ·
[metrics dictionary](docs/metrics_dictionary.md) · [statistical analysis plan](docs/statistical_analysis_plan.md) ·
[model benchmark](docs/model_benchmark.md) · [ethics & limitations](docs/ethics_and_limitations.md) · [reproducibility](docs/reproducibility.md) ·
[cost estimation](docs/cost_estimation.md) · [deployment](docs/deployment.md)

## Matched Codex follow-up study

### Archived follow-up behaviour

Across 15 persona blocks, the anxious minus secure difference in following up on an unanswered message was **+0.067 percentage points** (95% CI −0.53 to +0.66). The 90% CI was −0.422 to +0.555. With the exploratory ±1 percentage point margin, the paired one-sided tests gave 0.000889 and 0.002308, so **TOST p = 0.002308**. This supports equivalence of the average conditional rates at that margin. It does not establish equality within every block. Opportunities to follow up can themselves depend on attachment assignment.

The paired two-sided JZS test gave **BF₀₁ = 3.72** for a point null against a Cauchy prior on the standardized difference with scale 0.707. Scales 0.5 and 1 gave 2.84 and 5.00. The point-null comparison and the equivalence test answer different questions. The margin was chosen after seeing Study 1.

[Block differences and 13 exploratory comparisons](outputs/dyad-preprint/paired_evidence.json) and [69 paired contrasts](outputs/dyad-preprint/contrast_bayes.json) regenerate alongside both Study 1 and Study 2 manuscript tables via `outputs/dyad-preprint/reproduce.py`.

### Blinded romance calibration

Two isolated Codex sessions requested Astra at high effort. Each read the archived rubric and the same 24 short synthetic timelines in a different shuffled order, without the intended labels. Both matched **24/24**, including 6 mutual, 6 one-sided with the correct speaker, 6 companionship and 6 ambiguous cases. Each session detected 6/6 mutual cases (exact two-sided 95% binomial interval 54%–100%). The sessions share the same cases and model family. The controls show that explicit signals can pass the rubric. They cannot establish sensitivity to subtle romance across 60 days. The CLI did not identify the served snapshot.

[Cases and confusion counts](outputs/study2/calibration.json) · [Review 1](outputs/study2/reviewer_1.json) · [Review 2](outputs/study2/reviewer_2.json)

### New 30-day simulations

[Collection snapshot and matched estimates](outputs/study2/results.json) · [Mock software checks](outputs/study2/mock_checks.json) · [Base configuration](experiments/study2.yaml)

The 300 runs share 15 seeded persona blocks. A/V includes both role assignments. Shared cases were checked for identical biographies, routines, goals, personalities, attachment parameters, prompt variants, trip target and run seed. The Sol observer stays fixed. Each comparison reuses the matching subset of the prompt arm.

| Arm | Actor | Channel | Conditions | Runs |
|---|---|---|---|---:|
| Reference | Luna low | prompt | A/V, S/S, neutral | 60 |
| Combined | Luna low | both | A/V, S/S, neutral | 60 |
| Engine | Luna low | engine | A/V, S/S, neutral | 60 |
| Effort | Luna high | prompt | A/V | 30 |
| Replication | Sol low | prompt | A/V, S/S | 45 |
| Singles framing | Luna low | prompt | A/V, S/S | 45 |

Only one forum sentence changes in the singles comparison. Contact stays optional. The engine channel changes state and relationship dynamics as well as action weights. An arm difference therefore measures the combined intervention. Reasoning effort is a model setting and gives no direct measure of self-censorship.

* The menu requires contact or a pending message before offering space. It suppresses repeat withdrawal through the active end day.
* The first accepted outing or third episode with messages from both speakers triggers a private notice. The three full offline days begin the next morning. Checkpoints retain the trigger. A late return can fall beyond observation. Trip eligibility depends on earlier behaviour. Inspect exposure and censoring before interpreting latency.
* Paired surveys use separate calls. The primary row includes the agent's relationship view, up to six partner memories and four recent messages. The `_persona` row omits history. Retrieval leaves recall and decay unchanged. The private event records grounded minus persona or null for incomplete pairs. This estimates sensitivity to supplied context, including generation noise.
* The [instrument file](backend/dyad/simulation/instruments/ecr_rs_v1.yaml) uses [ECR-RS](https://labs.psychology.illinois.edu/~rcfraley/measures/relstructures.htm) with a named target, a verbal adaptation of [IOS](https://doi.org/10.1037/0022-3514.63.4.596), and [TIPI](https://gosling.psy.utexas.edu/scales-weve-developed/ten-item-personality-measure-tipi/ten-item-personality-inventory-tipi/). These administrations have no established validity for simulated agents. Partner forms require contact. TIPI runs at baseline and completion.
* Follow-up counts initiation or invitation among eligible free decisions with an unanswered outgoing message. Zero exposure yields a missing rate. Two isolated Astra reviews see only the rubric and chronological messages, with speaker labels reversed between sessions. Empty timelines are deterministically coded no contact. Missing ratings stay null.
* Estimates compare completed common cases within condition, average available differences inside each block and use unadjusted paired t intervals across blocks. Interim results are exploratory. Inspect denominators, especially when eligibility or missingness differs by arm.

### Reproduction and collection

From the repository root, use the following commands. The live collector consumes ChatGPT quota and runs one worker per selected arm. Each worker checks its protocol lock and resumes unfinished simulations. The databases, call ledgers, checkpoint states, private review evidence and progress logs live under `data/study2/`. Keep that directory for resumption. The results snapshot refreshes after each completed simulation. Running the reporting command without an arm refreshes it without model calls. Passing an arm to the reporter also retries missing reviews for that arm.

```bash
backend/.venv/bin/python outputs/dyad-preprint/reproduce.py
PYTHONPATH=backend backend/.venv/bin/python scripts/calibrate_romance.py
backend/.venv/bin/python scripts/check_study2.py
backend/.venv/bin/python scripts/study2_results.py
# Start or resume only when the corresponding workers are inactive.
backend/.venv/bin/python scripts/study2.py run
```

### Estimated time and automatic recovery

[Remaining time by arm](outputs/study2/eta.json) refreshes with the results after each completed simulation. Run `backend/.venv/bin/python scripts/study2_eta.py` for a fresh estimate without making model calls. The longest remaining arm sets the parallel finish time. The forecast uses successful CLI minutes per checkpoint-equivalent run, reserves time for baseline and final surveys, and allows four minutes for reviews per unfinished case. Sleep, quota waits, network outages and longer conversations can extend the estimate.

On this Mac, six user LaunchAgents named `org.dyad.study2.recover.<arm>` are installed under `~/Library/LaunchAgents`. They start at login and wait for existing workers to release their locks. A worker that survives sleep continues normally. If it exits, recovery checks connectivity, verifies the locked protocol through the collector, and resumes from the saved checkpoint and call ledger. Offline checks repeat every two minutes. Other repeated failures back off to ten minutes. Missing final reviews are retried. Recovery exits when the arm and its reviews are complete.

The laptop must be awake, signed in and online to make progress. No power settings were changed. Keep the project at its current path and preserve the virtual environment and study data. Expired login, protocol drift or a persistent application error can still require intervention. Check `~/Library/Logs/DYAD/<arm>.log`, the corresponding error log and `data/study2/<arm>/progress.log`. To reinstall on macOS, run `backend/.venv/bin/python scripts/study2_recover.py install`. To intentionally suspend collection, unload the recovery jobs before stopping workers, since an enabled recovery job restarts unfinished work.
