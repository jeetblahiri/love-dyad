# Live full-scale study

Study **DYAD-CODEX-MAIN-002** uses four workers and a dedicated local PostgreSQL database. The original one-day pilot and the November 25 commissioning attempt are outside the analysis population. The study contains 150 dyads, four daily windows and 9,000 planned dyad-days.

## Follow collection

[Live status](../data/main_codex/status.json) gives the last refresh time in UTC, the number of runs in each state, completed dyad-days, and the day and window of each active pair. Day 0 is the baseline. Windows 0–3 are morning, afternoon, evening and night. Token usage covers committed attempts and refreshes about once a minute. The per-call ledger includes attempts in the current uncommitted window.

[Progress history](../data/main_codex/progress.jsonl) records dispatches, committed days, interruptions, allowance waits and completion. Each run has its own file in [the response ledger](../data/main_codex/llm_ledger). The private ledger contains character prompts, private decisions and model outputs. The final research bundle uses DYAD’s standard export settings.

## Resume

The worker runs under macOS launchd for the signed-in user. A quota wait stores the retry time as Unix seconds in the status file. When Codex supplies a reset time, the worker also checks the account every five minutes and resumes early if capacity returns. If an interrupted call supplies no verifiable reset time, the worker retries after 15 minutes and progressively increases that interval up to six hours. An allowance interruption rolls back the active window. At restart, DYAD recovers journaled responses and reuses successful calls whose request keys and prompt hashes match. A fresh model call may be necessary for an in-flight request interrupted before its response was journaled.

After sleep or a reboot, the Mac needs to be awake, logged in, online, and running Docker Desktop. PostgreSQL uses the Docker volume `dyad-main-data`. The collector uses the frozen source in `data/main_codex/frozen` and verifies its protocol lock on startup. The registered worker label is `org.dyad.codex-main-001`. That label identifies the operating-system service. The research experiment ID ends in `002`.

For a `needs_attention` state, the reason appears in the status file and the progress history. Once that underlying issue has been resolved, restart the existing worker using `launchctl kickstart gui/$(id -u)/org.dyad.codex-main-001`. This resumes the same experiment. The ordinary project dashboard defaults to the separate pilot SQLite database.

## Results

After all 150 runs complete, the worker checks eligibility, runs the statistical analysis, writes the Markdown report, and exports the research bundle. The status file then records the bundle path. The [locked analysis plan](../data/main_codex/frozen/analysis_plan.md) defines the comparisons, exclusions, unit of analysis, multiplicity correction and limits on interpretation.
