# Implementation status (2026-11-23)

Legend: ✅ implemented and verified (test or run) · 🟡 implemented, limited verification · ⛔ blocked or not implemented.

## Milestones
| # | Milestone | Status | Evidence |
|---|---|---|---|
| M1 | Foundation (settings, ORM with 30 tables, Alembic, FastAPI, logging, Makefile) | ✅ | migration applies; API boots; 60 tests |
| M2 | Experimental engine (seeds, blocked design, personality, attachment, biography, clock, matched schedule, probes) | ✅ | `test_population.py`, `test_config.py` |
| M3 | Cognitive agent (perception, context isolation, deliberation, engine selection, planning, conversations) | ✅ | `test_simulation.py` |
| M4 | Memory (6 layers, selective creation, hybrid logged retrieval, consolidation, decay, corroboration) | ✅ | `test_engines.py` |
| M5 | State and relationship engines, conflict and repair, activities, milestones, separation probe | ✅ | `test_engines.py`, `test_simulation.py` |
| M6 | Providers, pricing, budgets, retry, circuit breaker and ledger | ✅ Codex (live ChatGPT login), mock and replay · 🟡 Anthropic and OpenAI API (fake-client tests) | `test_providers.py`, `experiments/pilot_codex_one_day.yaml` |
| M7 | Runner: window-atomic checkpoints, resume, pause/stop/restart/restore, replay, job manager, CLI | ✅ | crash-resume equivalence test; API flow test |
| M8 | Observer (blind, channels A/B/C), instruments (non-reactive), 123-metric registry, quality flags | ✅ (mock observer) | blindness test; metrics registered |
| M9 | Statistics: descriptives, bootstrap + t-intervals, effect sizes, APIM, MLM, GEE, KM/log-rank/Cox, multiplicity, power, trajectories, R export | ✅ | `test_stats.py`; pipeline validation |
| M10 | Benchmark: 100 items, runner, judge, human rating UI, Krippendorff α, selection report | ✅ (mock) | `test_benchmark.py`; dashboard |
| M11 | Exports (CSV/JSON/JSONL/Parquet bundle), report generator, protocol locking | ✅ | API test |
| M12 | Frontend: 12 required pages + protocol + runs & costs | ✅ | `next build`; browser walkthrough of every page; UI create→run flow |
| M13 | Mock pilot, validation, docs | ✅ | `docs/pilot_report.md` |

## Acceptance criteria (brief §40)
**Simulation:** ✅ six conditions (+ C0) · ✅ mixed-pair orientation · ✅ replication (blocks, twins) · ✅ distinct
biographies · ✅ independent personality · ✅ attachment separate from personality · ✅ independent goals · ✅ routines ·
✅ autonomous initiation · ✅ can choose not to interact · ✅ can decline · ✅ no fixed scripts (LLM mode; mock uses
templates by design) · ✅ outcomes not predetermined (schema-enforced) · ✅ conflict not forced · ✅ reconciliation not
forced · ✅ matched events · ✅ multi-week runs · ✅ pause/resume.

**Memory & state:** ✅ hierarchical memory · ✅ retrieval logged · ✅ consolidation · ✅ forgetting (accessibility, no
deletion) · ✅ traceable state updates · ✅ traceable relationship state · ✅ independent A/B representations · ✅ independent
observer representation.

**Scientific validity:** ✅ event log (hash chain) · ✅ reproducibility metadata (manifest, code hash) · ✅ condition
isolation · ✅ observer blinded · ✅ observer feedback impossible · ✅ documented metric definitions · ✅ dyad as unit ·
✅ pilot limitations displayed (tiers, warnings, banner) · ✅ no fabricated findings (synthetic banner, report guard) ·
✅ protocol locking.

**Engineering:** ✅ backend starts · ✅ frontend starts · ✅ migrations · ✅ API · ✅ 60/60 backend tests, frontend type-check
and build · ✅ error handling · ✅ checkpointing · ✅ export · ✅ cost tracking · ✅ budget protection (unit-tested; no paid run yet).

**Research interface:** ✅ all 12 pages work against the live backend (walked through in the browser).

## Blocked or incomplete (explicit)
| Item | Status | Why / what is needed |
|---|---|---|
| Real-LLM pilot | One dyad-day complete | Codex pilot `DYAD-CODEX-LUNA-D1` used GPT-5.6 Luna for both partners and GPT-5.6 Sol for observation. The 21-day Anthropic pilot remains pending. |
| Live Anthropic / OpenAI calls | 🟡 | Request and response shapes unit-tested with fake clients against SDK v2.12 signatures. First live call not yet observed |
| Validated questionnaires | ⛔ (by design) | Default items are author-written placeholders (copyright). Add licensed instruments |
| Human observer validation (κ/α) | ⛔ | Needs human coders. Benchmark rating UI and α computation exist. A message-level coding UI reuses `/api/ratings` (`target_type=message`) but has no dedicated page |
| Neural embeddings / pgvector | 🟡 | Hashed TF retrieval implemented. The embedding interface is pluggable; pgvector is unused |
| Wider social network / cross-dyad interaction | 🟡 | NPCs are engine-simulated; cross-dyad communication is deliberately disabled |
| Parallel runs on SQLite | ⛔ (by design) | Single writer, so sequential. Use PostgreSQL (docker-compose) with `DYAD_WORKER_THREADS > 1` (Postgres path not exercised here: Docker daemon not running) |
| Frontend automated UI tests | 🟡 | Type-check and production build in `make test`. Interactive walkthrough done manually in the browser. No Playwright suite |
| Dynamic time warping / latent trajectory models | ⛔ | Rule-based classifier, change points and clustering-ready exports only |
| Message-threads / batch API cost optimizations | ⛔ | Not needed for correctness. Possible later |
