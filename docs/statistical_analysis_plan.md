# Statistical analysis plan (statistics version 1.0.0)

## Principles
- Experimental unit: the **dyad run**. Agents are nested in dyads; days, episodes and messages are repeated observations.
- Resampling is over dyads, or over persona blocks in the blocked design. Messages and days are never resampled as if independent.
- Effect sizes with CIs come first and p-values second. Every output carries its **tier**:
  `descriptive` (< 3 dyads per condition) · `exploratory` · `inferential` (≥ `min_dyads_per_condition_for_inference`,
  not pre-registered) · `confirmatory` (locked protocol, adequate n).
- Synthetic (mock) data is flagged on every output and never reported as findings.

## Analyses (implemented in `backend/dyad/stats/`)
| Question | Method | Implementation |
|---|---|---|
| Condition summaries | n, mean, median, SD, IQR, min/max, t-CI, bootstrap CI | `core.describe`, `core.bootstrap_mean_ci` |
| Condition contrasts vs C1 (and C0) | Difference in means. Blocked: paired within blocks, resampling blocks. Independent: resampling dyads within condition. Reports the **percentile-bootstrap CI and a t-interval** (paired t, or Welch). With < 10 clusters, use the t-interval: percentile bootstraps are anti-conservative with few clusters | `core.bootstrap_diff` |
| Effect sizes | Hedges' g with approximate CI; Cliff's δ | `core.hedges_g`, `core.cliffs_delta` |
| Actor and partner effects (H1, H3) | **APIM** via linear mixed model: `y ~ actor_style * partner_style + personality covariates + role (+ block) + (1 | dyad run)`. Interaction only when every cell has ≥ 2 dyads. Neutral control analysed separately | `models.apim` (statsmodels MixedLM, REML). R template: `lmer` |
| Longitudinal change | `value ~ condition * day_c (+ block) + (1 | run)` (+ agent variance component for agent-level series) | `models.longitudinal_mlm` |
| Counts (messages, episodes, conflicts) | GEE Poisson with log(duration) offset, exchangeable within block, robust SE (rate ratios) | `models.gee_counts` |
| Binary outcomes | GEE binomial (odds ratios) | `models.gee_counts(family="binomial")` |
| Time-to-event (first contact, disclosure, shared activity, conflict, repair, separation, reconnection, disengagement, termination) | Kaplan–Meier with right-censoring at run end; multi-group log-rank; Cox PH (Efron ties, stratified by block). Cox is reported as non-estimable under quasi-separation or with < 2 dyads per condition | `core.kaplan_meier`, `core.logrank`, `models.cox_ph` |
| Multiplicity | Holm (confirmatory family), Benjamini–Hochberg (exploratory), Bonferroni available. Configurable via `analysis.multiple_comparison` | `core.adjust_pvalues` (checked against statsmodels) |
| Trajectories (RQ9) | Exploratory rule-based labels with confidence, change points (binary segmentation, BIC-like penalty), lag-1 autocorrelation, early/mid/late engagement, slope, volatility | `stats.trajectory`, `metrics.compute` |
| Path dependence (E6) | ICC across twin runs (dyad-level random intercept) | APIM/MLM with twin runs; R template |
| Power and precision | Monte Carlo power for two-condition contrasts, blocked (with a persona-variance share) or independent; expected CI half-width | `core.simulate_power`, `core.power_curve` |

## Primary analyses (confirmatory family, Holm-adjusted)
- **H1:** APIM on `initiations` (actor anxious vs avoidant; partner effects) plus the condition contrast on `initiation_asymmetry` (C4 vs C1).
- **H2:** contrast on `reunion_latency_windows` (and logistic GEE on `reunion_initiated_by_target`), plus APIM with the probe target's style.
- **H3:** APIM on `sr_partner_attachment_anxiety_final` and `..._avoidance_final`, with baseline general attachment as a covariate.
- **H4:** contrasts on `repair_rate` (dyads with ≥ 1 conflict) and Cox on time to resolution.
- **H5:** contrast on `sr_closeness_divergence_final` (C4 vs C1, C5, C6).

## Missing data
Missing LLM outputs are recorded, never imputed by the simulation. Runs above the 20% missing-decision threshold are
excluded (pre-registered). Metric ratios with zero denominators are NULL, and models use complete cases for that outcome.
Missingness is reported per run (`missing_decision_rate`, `llm_failures`).

## Validation of the pipeline (supplementary)
`make validate-pipeline`: synthetic agents with planted effects (positive control) recover every planted contrast, and the null
configuration (negative control) yields intervals that include 0. Lesson recorded during development: agent-level
resampling, and percentile cluster bootstraps with few clusters, produced false positives in the negative control. Block-level
t-intervals did not. This motivates the interval choice above.

## Export for R / Python
`make export EXP=…` writes `analysis/agent_level.csv` (APIM-ready, with actor and partner style, latent anxiety and
avoidance, personality covariates, role, block, run), `analysis/dyad_level.csv`, `apim_template.R` (lme4 / lmerTest /
glmer) and `apim_template.py`.
