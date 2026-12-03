# Pilot report: mock pilot, pipeline validation and benchmark dry run (2026-11-22)

> **All data in this report are SYNTHETIC** (parametric mock agents with planted effects). They show that the
> platform works and that the measurement and analysis pipeline recovers known effects. **They are not findings about
> LLM agents.** The real-LLM pilot has not been run: no API key was available in this environment.

## 1. What was run
| Run | Command | Scope | Wall time |
|---|---|---|---|
| Mock pilot (DYAD-EXP-001) | `make simulate-mock` | 7 conditions (incl. C0) → 10 dyads (mixed pairs in both orientations), 1 persona block, 30 simulated days, separation probe days 12–14 | ≈ 25 s incl. analysis, report, export |
| Pipeline validation (EXP-002/003) | `make validate-pipeline` | 6 blocks × 5 dyads × 14 days, prompt channel (planted effects) vs `none` (null) | ≈ 60 s |
| Benchmark dry run | `make benchmark` | 100 scenario items × 4 profiles × 2 mock candidates + blinded mock judge | ≈ 6 s |
| Dashboard flow | browser | create → validate (15/15 checks) → populate → start → monitor → verify integrity | interactive |

Generated artefacts (regenerate with the commands above): `exports/DYAD-EXP-001_report.md`,
`exports/DYAD-EXP-001_<timestamp>.zip` (research bundle), `exports/validation/pipeline_validation.json`,
`exports/benchmark_<id>_report.md`.

## 2. Operational feasibility (mock pilot)
- 10/10 runs completed. 0 failed LLM attempts. **0 missing decisions** out of 1,066.
- 14,253 hash-chained events, all chains verified. 4,429 logged model calls (instrument 280, forum 59, plan 600, deliberation
  ≈1,066, consolidation 600, turn ≈1,130, appraisal ≈310, observer coding ≈335, observer weekly 40).
- 335 conversation episodes, 1,132 messages. A mix of synchronous and asynchronous exchanges.
- Every milestone type the detector supports occurred at least once across dyads. First contact happened on day 1.8 on average.
- Separation probe: 60% of separated agents told their partner beforehand. Mean reunion latency 4.6 windows.
- Activities: 18 completed, 34 missed (agents chose other actions or were scheduled into a work window), plus declined, postponed and expired. These are behavioural, not errors.
- Observed mock call volume was ≈ 14.8 calls per dyad-day (4,429 / 300), including the observer. The cost estimator's heuristic of 26 calls per dyad-day is deliberately conservative for LLM agents, whose conversations may run longer. It switches to measured values automatically after the first real runs (`cost_estimation.md`).

## 3. Pipeline validation (positive and negative controls)
Block-level paired contrasts with t-intervals (df = blocks − 1), 6 blocks:

| Check | Positive control (planted) | Negative control (null) |
|---|---|---|
| Baseline general attachment anxiety, anxious − secure | **+2.56** [2.24, 2.87] ✓ recovered | −0.14 [−0.40, 0.12] ✓ includes 0 |
| Baseline general attachment avoidance, avoidant − secure | **+1.86** [1.52, 2.20] ✓ | +0.10 [−0.12, 0.31] ✓ |
| Initiations, anxious − avoidant actors | **+5.46** [4.39, 6.53] ✓ | −0.38 [−2.16, 1.41] ✓ |

Results are identical across independent processes (determinism check).

In the mock pilot's APIM (n = 18 agents in 9 dyad runs, C0 excluded), the planted actor effects are recovered:
initiations, anxious actor +7.8 [4.6, 11.1] and avoidant actor −7.2 [−10.4, −3.9]. Partner-specific anxiety, anxious actor
+2.5 [1.8, 3.2]. The **weak** planted disclosure effect is **not** detected (mean disclosure depth, avoidant actor −0.08
[−0.23, 0.08]). This shows the sensitivity limit at pilot scale and the need for adequately sized blocks.

## 4. Flaws found by the pilot and fixed
| # | Flaw | Effect if left | Fix |
|---|---|---|---|
| 1 | SQLite single-writer deadlock: LLM-call logging in a separate transaction | Runs crashed (database locked) | Calls are logged inside the window transaction **plus** a durable fsynced JSONL ledger. The ledger is re-imported on resume, so spend and the response cache survive crashes |
| 2 | Softmax at τ = 0.6 nearly ignored LLM preferences | Near-uniform, noise-dominated behaviour | τ = 0.15 (0.3 desirability gap gives ≈7× odds). Documented as a parameter |
| 3 | Agents busy with a solo activity couldn't see an incoming message | Almost no synchronous conversation | Reachability model: free agents not already in a conversation or with friends can answer, by their own choice |
| 4 | Mock RNG keyed on database UUIDs; Python set iteration order; retrieval ties broken by UUID | Same seed gave different runs | Run-independent keys, sorted iteration, content-based tie-breaks. Reproducibility test added |
| 5 | Observer prompt mentioned "hypotheses" | Potential priming | Reworded. Blindness test added |
| 6 | Validation resampled agents as independent units | False positive in the negative control | Block-level contrasts |
| 7 | Percentile cluster bootstrap with 4 blocks was anti-conservative | False positive in the negative control | t-intervals on block-level differences (also reported in the main analysis), plus a "few clusters" warning |
| 8 | Cox PH with 1 dyad per condition: quasi-separation overflow | Meaningless hazard ratios | Reported as non-estimable below 2 dyads per condition or with extreme estimates |
| 9 | Attended activity with a < 2-message conversation was recorded as "missed" | Biased plan-reliability metrics | Completion recorded before the early return. Regression test added |
| 10 | Partner already doing a solo activity couldn't join an agreed activity | Inflated "missed" | Reachable partners are offered attend or skip |
| 11 | Dark-mode heatmap: near-zero cells rendered light | Misleading magnitude | Separate dark-surface sequential steps |

## 5. What the pilot cannot tell us
Anything about LLM behaviour. The mock agents' effects were planted by construction. The pilot shows the platform is
operational, the measurements are sensitive to planted effects of plausible size, and the analysis does not
manufacture effects in the null configuration.

## 6. Readiness and next steps
1. **Real-LLM behavioural pilot** with `experiments/pilot_llm_haiku.yaml` (estimated $2.67 for 10 dyads × 21 days). Read
   transcripts for caricature, the warmth attractor, refusal behaviour and conversation-ending behaviour. Tune nothing
   condition-specific.
2. **Model audition** (`make benchmark` with real candidates and a cross-family judge) plus **two human raters** on the blinded
   rating page. Freeze the model.
3. **Replace the default instruments** with validated scales (licence-checked).
4. **Observer validation:** human-code a stratified subsample of about 200 messages and report κ/α.
5. **Power analysis** from pilot variances, then lock the protocol, then run the main study (PostgreSQL recommended for parallel runs).

Not ready for a confirmatory main experiment until steps 1–5 are done. See `IMPLEMENTATION_STATUS.md`.
