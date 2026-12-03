# Deployment and operations

## Local (default)
```bash
make install          # uv venv (Python 3.12) + npm install
make db               # alembic upgrade head (the app also creates and stamps tables on first start)
make dev              # API :8000 + dashboard :3000 (dashboard proxies /api → :8000)
```
Open http://localhost:3000. API docs are at http://localhost:8000/docs.

## Real LLM runs
1. `export ANTHROPIC_API_KEY=…` (or `ant auth login`). The SDK resolves credentials; DYAD never stores keys.
2. Check the prices in `backend/dyad/providers/models.yaml`.
3. `make estimate CONFIG=experiments/pilot_llm_haiku.yaml`
4. Create the experiment in the dashboard (Advanced YAML: paste the config), validate, generate the population, start.
5. Runs execute in the background worker. Monitor on **Runs & costs**.

Notes for current Claude models: `temperature`/`top_p` are rejected (use `effort`); adaptive thinking is on and
billed as output; structured outputs use `output_config.format`; refusal fallback is off unless
`llm.allow_refusal_fallback: true` (which would switch models; the served model is always logged).

## Parallelism and databases
SQLite allows a single writer, and a simulation window holds a write transaction while it waits for LLM calls, so with
SQLite runs execute **sequentially** (worker forced to 1). For parallel dyads:
```bash
docker compose up -d
uv pip install --python backend/.venv/bin/python "psycopg[binary]"
export DYAD_DATABASE_URL=postgresql+psycopg://dyad:dyad@localhost:5432/dyad
export DYAD_WORKER_THREADS=4
make db && make backend
```

## Overnight or batch
`cd backend && .venv/bin/python -m dyad.cli run <experiment-id>` runs every pending run in the foreground and stops at the
budget limit. Wall-clock pacing (`experiment.pacing: realtime_like`, `seconds_per_window`) never affects simulated time.

## Failure recovery
- Crash mid-window: that window rolls back. Resume (dashboard or `dyad resume <run>`) re-executes it from the last
  checkpoint, and paid LLM responses are reused.
- After an API restart, runs left `running` are marked `interrupted` and can be resumed.
- Circuit breaker (5 consecutive provider failures) sets `paused_error`. Budget ceiling sets `paused_budget`.
- Dead letters: `failed_calls`. Missing decisions are logged, never fabricated.
