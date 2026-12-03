# Reproducibility

## What is recorded for every run (`runs.manifest`)
Experiment code and config hash · protocol / engine / agent / memory / metric / observer versions plus every component version ·
**code hash** (SHA-256 over all package sources) · provider, model id and observer model · prompt template versions and
template hash · generation parameters (effort, temperature, top-p, max tokens, refusal fallback) · experiment, dyad and run
seeds · condition, orientation, block and twin index · attachment channel and prompt style · duration · event-schedule version,
matched events and probe target · memory and state configs · data provenance (`synthetic_mock` | `llm` | `replay`).

## Determinism guarantees
- **Mock mode:** identical seeds produce identical agent profiles, biographies, events, decisions, messages, state
  trajectories and metrics, and the same event-type sequence. Tested in `tests/test_simulation.py::test_reproducibility_same_seed_identical_outputs`.
- **Crash and resume:** a run interrupted mid-window and resumed is identical to an uninterrupted run
  (`test_crash_resume_equals_uninterrupted_run`). Each window commits atomically with its checkpoint. LLM calls already
  paid for are served from the response cache on re-execution (deterministic call keys).
- **LLM mode:** provider sampling is not reproducible. Every request (system and user prompt, settings) and response is logged
  (`llm_calls`, plus a durable fsynced JSONL ledger in `data/llm_ledger/`). **Replay** (`make replay RUN=…`, or the
  dashboard's Replay button) re-executes the simulation from recorded outputs without new generation. The engine side is
  deterministic given those outputs (`test_replay_reproduces_messages_without_new_generation`).
- Randomness is derived per purpose via SHA-256 seed paths (`experimental_design.md`), never from global RNG state.
  Iteration orders and retrieval tie-breaks are deterministic.

## Integrity
The event log is append-only and hash-chained per run (`integrity_hash = sha256(prev_hash ‖ canonical event)`). Verify it
with `make verify RUN=…`, the dashboard, or `GET /api/runs/{id}/verify`. Tampering is detected (`test_event_chain_detects_tampering`).
Checkpoint restores archive discarded rows to `data/archive/` and log a `checkpoint_restored` event that extends the chain.

## Protocol locking
Locking stores a snapshot and hash of the protocol, config, prompt template hash, component versions, code hash and model.
`/protocol/verify` reports drift in config, prompts or code after locking.

## Reproducing the pilot
```bash
make install
make test
make simulate-mock                      # experiment DYAD-EXP-xxx, 10 dyads × 30 days, analysis, report, bundle
make validate-pipeline                  # positive/negative controls
make benchmark                          # mock model audition
```

## Environment
Python 3.12 (uv-managed venv; versions resolved in `backend/pyproject.toml`), Node 26, Next.js 16.4, SQLite by default.
The export bundle contains everything needed to re-analyse a study without the platform.
