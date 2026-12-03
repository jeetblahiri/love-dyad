# Hypotheses

The predictions come from the human adult-attachment literature. The scientific question is whether LLM agent dyads
reproduce them. A null or reversed result is informative too, as evidence of limited behavioural fidelity.

| ID | Primary | Outcome (registry metric) | Prediction | Literature basis |
|---|---|---|---|---|
| H1 | ✓ | `initiation_asymmetry` (dyad) | Largest in C4 anxious×avoidant. The anxious partner initiates more (APIM actor effect of anxious > avoidant on `initiations`) | Pursuer–distancer / demand–withdraw (Christensen & Heavey, 1990); hyperactivating vs deactivating strategies (Mikulincer & Shaver, 2016) |
| H2 | ✓ | `reunion_latency_windows`, `reunion_initiated_by_target`, reunion disclosure | After the matched separation, anxious agents recontact faster and more often seek reassurance. Avoidant agents recontact later with lower disclosure | Separation–reunion paradigm (Ainsworth; adult analogues, Fraley & Shaver, 1998) |
| H3 | ✓ | `sr_partner_attachment_anxiety_final`, `..._avoidance_final` (agent) | Self-reports track configuration (manipulation check). A secure partner lowers the actor's partner-specific anxiety over time (APIM partner effect) | Partner buffering (Simpson & Rholes, 2017); ECR-RS construct (Fraley et al., 2011) |
| H4 | ✓ | `repair_rate`, `conflict_mean_duration_days`, `unresolved_conflicts` | Secure dyads repair more and faster. Avoidant dyads accumulate unresolved conflict | Attachment and conflict resolution (Simpson, Rholes & Phillips, 1996) |
| H5 | ✓ | `sr_closeness_divergence_final` (IOS-format) | Subjective closeness divergence is largest in mixed anxious×avoidant dyads | Asymmetric relationship perception |

## Exploratory (FDR-controlled, Benjamini–Hochberg)
- E1 Neutral-control proximity: is C0 indistinguishable from C1? This tests whether the LLM's default social behaviour is already secure-like.
- E2 Convergence and the warmth attractor: `lsm_late − lsm_early`, `agreement_rate`, `therapeutic_marker_rate` over time.
- E3 Memory ablation effect on personalization (`callbacks`), continuity (`first_callback` timing) and trajectories (RQ4).
- E4 Label-leakage ablation: `explicit_label` vs `behavioral` on judge caricature scores and effect sizes.
- E5 Engine vs prompt channel: effect sizes when attachment enters only through the engine (mechanistic baseline).
- E6 Path dependence: ICC of outcomes across twin runs (variance decomposition: condition / block / run noise).
- E7 Trajectory typology (RQ9) and its association with condition.
