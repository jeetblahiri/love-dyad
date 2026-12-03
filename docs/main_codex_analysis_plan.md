# DYAD full-scale Codex study

The question is whether attachment descriptions change the behaviour of GPT-5.6 Luna partners across 60 simulated days. GPT-5.6 Sol codes conversations blind to condition and receives no private states. The study uses 15 matched persona blocks, seven conditions and both orientations of each mixed pair, for 150 runs. The seed is 20270101. The model identifiers and low reasoning effort apply to every condition. Each completed window is checkpointed. Paused windows are retried using previously validated responses when their prompts match.

## Interpretation

This is a pre-specified exploratory study. The actors and observer are from the same model family. Questionnaire responses use the author-written DYAD v1 items. The one-day technical pilot supplied no estimate of between-block variation. Silence, no conflict, declined invitations and relationships ending are all admissible outcomes. Report the distribution of these outcomes alongside any effect estimates. Interpret behaviour as generated under this protocol.

## Analysis population

Report counts of planned, complete, eligible, excluded, and incomplete runs by condition. Use the original completed runs for outcome analysis. Exclude a run when more than 20% of its logged decisions across both partners are missing, or its event log fails integrity checks. Show excluded and incomplete run IDs and reasons. Report eligibility separately for conditional outcomes such as repair given conflict and self-report given contact. Report censoring at day 60. Do not count an absent final questionnaire score as an earlier observation.

## Comparisons

The research questions follow H1–H5 in the repository protocol. Examine initiation asymmetry, post-separation recontact, partner-specific questionnaire scores, repair given conflict, and divergence of self-reported closeness. Compare condition means to secure–secure. Pair contrasts within persona blocks, averaging both orientations for mixed conditions in each block. Report the number of contributing blocks, the mean difference, the block-paired t interval and the bootstrap interval. Apply Benjamini–Hochberg adjustment across the available dyad-outcome contrast tests as one exploratory family. Report actor–partner, GEE, longitudinal and time-to-event model coefficients as secondary estimates, with their denominators, convergence and uncertainty. Coefficients from these model families do not receive the dyad-contrast adjustment.

For H5, also compare anxious–avoidant pairs to secure–anxious and secure–avoidant pairs in the same adjusted contrast family. For H4, estimate time to resolution from each dyad’s first conflict, censoring unresolved conflicts at the end of observation. For recontact, distinguish an observed latency from a run censored at the end of follow-up. The registered latency metric caps waiting time at the end of follow-up. Initiator identity is defined for observed recontacts only. Report dyads that never met, the number that experienced a conflict, and the number that had a repair. Read transcript examples alongside frequencies and individual trajectories. Differences across conditions are exploratory even when intervals exclude zero.

## Design sensitivity

For a single two-sided paired t test with 15 independent blocks, power is approximately 44% at a paired standardized difference of 0.5 and 82% at 0.8 (alpha 0.05). At alpha 0.01 these values are 19% and 56%. These are planning scenarios under normal paired differences and complete blocks. Missing or conditional outcomes reduce precision.

## Collection and recovery

The local supervisor uses four PostgreSQL-backed workers. It records progress under `data/main_codex`, waits when the shared Codex allowance is exhausted and resumes from committed windows. The frozen source and protocol hash identify this collection. Analysis and export run after all 150 simulations complete.
