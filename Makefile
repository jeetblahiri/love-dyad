# Project DYAD — developer commands. Every target performs the operation it names.
SHELL := /bin/bash
PY := backend/.venv/bin/python
CONFIG ?= experiments/pilot_config.yaml

.PHONY: help install install-backend install-frontend db dev backend frontend test test-backend test-frontend \
        simulate-mock validate-pipeline benchmark analyze export report estimate replay verify build clean-scratch

help:
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: install-backend install-frontend ## Install backend (uv venv) and frontend (npm) dependencies

install-backend:
	cd backend && uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"

install-frontend:
	cd frontend && npm install --no-audit --no-fund

db: ## Create database tables (SQLite default; set DYAD_DATABASE_URL for PostgreSQL)
	cd backend && .venv/bin/alembic upgrade head

backend: ## Start the API on :8000
	cd backend && .venv/bin/python -m dyad.cli serve --host 127.0.0.1 --port 8000

frontend: ## Start the dashboard on :3000 (proxies /api to :8000)
	cd frontend && npm run dev

dev: ## Start backend and frontend together (Ctrl-C stops both)
	@trap 'kill 0' EXIT; $(MAKE) backend & $(MAKE) frontend & wait

test: test-backend test-frontend ## Run all tests

test-backend: ## Backend unit/integration/reproducibility/isolation/reliability tests
	cd backend && .venv/bin/python -m pytest -q

test-frontend: ## Type-check and production-build the dashboard
	cd frontend && npx tsc --noEmit && npx next build

simulate-mock: ## Create + run + analyze + report + export the mock pilot (CONFIG=...)
	cd backend && .venv/bin/python -m dyad.cli simulate-mock --config ../$(CONFIG)

validate-pipeline: ## Positive/negative control runs with planted synthetic effects
	cd backend && .venv/bin/python -m dyad.cli validate-pipeline --blocks 6 --days 14

benchmark: ## Model-selection benchmark (experiments/benchmark_config.yaml)
	cd backend && .venv/bin/python -m dyad.cli benchmark --config ../experiments/benchmark_config.yaml

analyze: ## Statistical analysis: make analyze EXP=<experiment-id>
	cd backend && .venv/bin/python -m dyad.cli analyze $(EXP)

export: ## Research bundle: make export EXP=<experiment-id>
	cd backend && .venv/bin/python -m dyad.cli export $(EXP)

report: ## Experiment report: make report EXP=<experiment-id>
	cd backend && .venv/bin/python -m dyad.cli report $(EXP)

estimate: ## Pre-launch cost estimate: make estimate CONFIG=experiments/pilot_llm_haiku.yaml
	cd backend && .venv/bin/python -m dyad.cli estimate-cost --config ../$(CONFIG)

replay: ## Deterministic replay of a completed run: make replay RUN=<run-id>
	cd backend && .venv/bin/python -m dyad.cli replay $(RUN)

verify: ## Verify a run's hash-chained event log: make verify RUN=<run-id>
	cd backend && .venv/bin/python -m dyad.cli verify $(RUN)

build: test-frontend ## Production build of the dashboard
