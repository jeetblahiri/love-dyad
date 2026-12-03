# Research protocol: Project DYAD (protocol v1.1.0)

> Version 1.1 = the original brief plus the design changes justified in `spec_review_and_improvements.md`.
> The machine-readable protocol lives in the dashboard's **Protocol & pre-registration** workspace. Lock it
> before any confirmatory run. Locking hashes the protocol, the config, the prompt templates, the model id and the code.

## 1. Aim
Test whether LLM agent dyads given attachment-related behavioural configurations reproduce established human
findings on dyadic attachment in longitudinal interaction, and characterize where they diverge. This is a test of
**behavioural fidelity**. It makes no claim about emotion, consciousness or human attachment.

## 2. Research questions
RQ1 initiation · RQ2 reciprocity · RQ3 relational continuity · RQ4 memory (causal via memory ablation) ·
RQ5 attachment-conditioned interpretation (standardized separation–reunion probe) · RQ6 conflict & repair ·
RQ7 autonomy · RQ8 subjective asymmetry · RQ9 trajectory diversity · RQ10 model dependence (benchmark, then
cross-model replication). See the brief §1.3 for full wording.

## 3. Hypotheses
See `hypotheses.md`. H1–H5 are primary. Everything else is exploratory and FDR-controlled.

## 4. Design
- **Conditions:** C0 neutral control; C1 secure×secure; C2 anxious×anxious; C3 avoidant×avoidant; C4 anxious×avoidant;
  C5 secure×anxious; C6 secure×avoidant. Mixed pairs run in both A/B orientations, giving 10 dyad configurations per block.
- **Blocked persona design:** each block is one persona pair crossed with all configurations (randomized complete block).
- **Attachment channel:** `prompt` (behavioural descriptions, no labels). The engine is attachment-neutral.
- **Duration:** pilot 21–30 simulated days. Main study ≥ 60 days if the budget allows.
- **Matched events:** community events, dyad opportunities and forum topics are identical across dyads. Individual life events are matched per persona.
- **Probe:** separation–reunion (target role A or B, counterbalanced across blocks), days 12–14 by default.
- **Measurement:** behaviour (event log), non-reactive self-report instruments (days 0, 7, 14, 21, 28, final), and a
  blind observer (channels A and C) on a different model family.
- **Unit of analysis:** the dyad run. Agents are nested in dyads, observations in agents and days.

## 5. Sample size
Pilot: 1 block per condition (10 dyads), descriptive only. Exploratory: 10–20 blocks. Confirmatory: choose blocks from
the simulation-based power analysis (`stats.core.simulate_power`, dashboard → Statistics → Power planning) using
pilot variance estimates for the primary outcomes, targeting 80% power for the smallest effect of interest.

## 6. Exclusion criteria (pre-specified)
- Runs with > 20% missing LLM decisions (`missing_decision_rate`).
- Runs failing event-log integrity verification.
- Runs where an unrecoverable provider error forced termination before day ⌈0.8·D⌉.
Excluded runs are reported, never silently dropped.

## 7. Analysis plan
See `statistical_analysis_plan.md`.

## 8. Procedure (research workflow)
1. Define the protocol (dashboard workspace). 2. Generate the population and inspect it in exploratory mode.
3. Validate: run pre-launch checks. 4. Mock pilot, then `make validate-pipeline` (positive and negative controls).
5. Low-cost real-LLM pilot (Haiku). 6. Model audition (`make benchmark` with real candidates, plus human ratings).
7. Freeze the model, prompts, configuration and code, then lock the protocol. 8. Main experiment.
9. Monitor (read-only). 10. Analyze. 11. Export the bundle. 12. Write the report.

## 9. Deviations
All deviations are recorded in the append-only deviations log with timestamp and author, and reproduced in the report (§T).
