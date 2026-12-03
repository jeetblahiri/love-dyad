# Project DYAD — Implementation Plan

Living document. Status per milestone lives in `IMPLEMENTATION_STATUS.md` (2026-11-22: M1–M13 implemented; real-LLM pilot blocked on credentials).
Design rationale for deviations from the original brief: `docs/spec_review_and_improvements.md`.

## Phase 0 audit (2026-11-22)

* Repository: empty directory, not a git repo. Nothing to preserve.
* Runtimes: Python 3.12/3.13/3.14 (uv 0.9), Node 26 / npm 11, GNU make. Docker CLI present but daemon not running.
* Credentials: no `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` in env → real-LLM runs are blocked; the provider is
  implemented and unit-tested against recorded/mocked responses, ready for a key.
* Consequences: SQLite default DB (Postgres via `DATABASE_URL`), in-process worker (no Redis), mock provider
  for all end-to-end runs in this session.

## Architecture (modular monolith)

```
                 ┌────────────────────────── frontend (Next.js, TS, Tailwind, Recharts) ──┐
                 │ 12 research pages · provenance banner (SYNTHETIC vs LLM) · drill-down  │
                 └───────────────▲────────────────────────────────────────────────────────┘
                                 │ REST (JSON)
┌────────────────────────────────┴───────────────────────────────────────────────────────┐
│ FastAPI  /api/...   experiments · protocols · runs(control) · agents · dyads · events   │
│                     conversations · memory · analytics · statistics · benchmark · export │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ JobManager (thread worker) → SimulationRunner (one dyad-run per job, window-atomic)      │
│   World/Clock/Events ─► Agent cognitive cycle ─► Conversation engine ─► State/Rel engines │
│   Memory (6 layers, hybrid retrieval, decay) · Conflict · Activities · Probes            │
│   Instruments (non-reactive, forked) · Observer (blind, separate model, channels A/B/C)  │
│   Providers: Mock(parametric synthetic) | Anthropic | OpenAI | Replay(cache)  + Budget   │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ Post-hoc: Metrics registry → Daily/Run metrics → Statistics (desc, bootstrap, APIM/MLM,   │
│           GEE, survival, multiplicity, power) → Trajectories → Report → Export bundle     │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ SQLAlchemy 2 + Alembic · SQLite(WAL) default / PostgreSQL · append-only hash-chained log │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

### Key design decisions

1. **Event log = source of truth.** Append-only `events` table with per-run hash chain. Derived tables
   (messages, memories, states…) reference `event_id`. All writes for one simulated window commit atomically
   with the window checkpoint → crash-safe resume without partial windows. LLM call logs commit independently
   (money spent is never lost).
2. **LLM proposes, engine disposes.** LLM returns interpretation + candidate actions with self-rated utility;
   the engine applies a feasibility mask (time, energy, availability), optional attachment weights (only if
   `attachment.channel ∈ {engine, both}`), then softmax-samples with a seeded RNG. Both the proposal and the
   selection are logged (`decision_logs`).
3. **Isolation by construction.** `ContextBuilder` is the only path to a prompt. It reads only the agent's own
   memories/state and `public` events. Condition labels, partner private state and observer output are not
   reachable from it. Tests assert this on rendered prompts.
4. **Determinism.** All randomness derives from `derive_seed(master_seed, *path)` (SHA-256), so streams are
   independent of call order. Mock provider is a pure function of (seed, request). LLM runs are replayable
   from the logged response cache (`ReplayProvider`).
5. **Non-reactive measurement.** Questionnaires run as forked calls; responses are `research_only` and never
   enter memory/state/context.
6. **Mock ≠ data.** Every run carries `data_provenance ∈ {synthetic_mock, llm, replay}`; API and UI always show
   it; reports refuse to call synthetic results "findings".

## Milestones

| # | Milestone | Done when |
|---|---|---|
| M1 | Foundation: package, settings, DB models, Alembic, FastAPI skeleton, logging, Makefile | `make test` green; API boots; migration applies |
| M2 | Experimental engine: seeds, conditions/blocks, personality, attachment, biography, clock, events, schedules | Deterministic population + matched schedule; unit tests |
| M3 | Cognitive agent: perception, context builder, deliberation, selection, planning, conversation engine | Agents act autonomously incl. no-action; decision logs |
| M4 | Memory (6 layers), retrieval logging, consolidation, decay | Retrieval logs; decay affects access not archive |
| M5 | State + relationship engines, conflict/repair, activities, milestones, probes | Traceable updates; bounded; tests |
| M6 | Providers: base, mock, Anthropic, OpenAI, replay; pricing, budget guard, retry, circuit breaker | Mock e2e; provider unit tests with fake transport |
| M7 | Runner: daily loop, checkpoint/resume, pause/stop, replay, job manager, CLI | Mock 9-dyad × 14-day pilot runs; resume test |
| M8 | Observer (blind, channels A/B/C), instruments, metrics registry + compute, quality flags | Metrics with definitions; evidence links |
| M9 | Statistics: descriptives, bootstrap, effect sizes, MLM/APIM, GEE, KM/log-rank/Cox, multiplicity, power, trajectories, R export | Planted-effect recovery test passes |
| M10 | Benchmark: 100 scenarios, runner, automated eval, human rating, IRR, selection report | Mock benchmark runs end-to-end |
| M11 | Exports + report generator + protocol locking | Bundle zip; report with provenance |
| M12 | Frontend: 12 pages wired to API | `npm run build` passes; pages load real API data |
| M13 | Pilot (mock) + validation runs + docs + status | Pilot report generated from real pipeline output |

## Out of scope for this session (documented, interfaces in place)

* Real-LLM pilot and model audition (needs API key + budget approval).
* Human coding of the observer validation subsample (needs human raters; UI provided).
* pgvector / neural embeddings (lexical hashed-TF-IDF fallback implemented; interface pluggable).
* Cross-dyad social network (disabled by design for the initial study; NPCs are engine-simulated).
