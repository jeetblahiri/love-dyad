# Metrics dictionary (metric version 1.0.0)

Generated from `backend/dyad/metrics/registry.py` by `scripts/gen_metrics_doc.py`. Do not edit by hand.

Missing-data policy (all ratios): NULL when the denominator is 0. A NULL is never coerced to 0.
Interpretation guard-rails (brief §20.10): frequency ≠ closeness, disclosure ≠ intimacy, sentiment ≠ trust, duration ≠ success, equal counts ≠ reciprocity, negative sentiment ≠ conflict.

## Activities

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `activities_completed` | dyad | run | Activities completed | count | count | activities | — |
| `activities_proposed` | dyad | run | Activities proposed | count | count | activities | — |
| `activity_acceptance_rate` | dyad | run | Accepted (incl. completed/missed) / responded | acc/(acc+declined+postponed) | proportion | activities | — |
## Autonomy

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `goal_progress_total` | agent | run | Summed goal progress | Σ progress | units | runtime | — |
| `independent_actions` | agent | both | Independent window actions (goal, hobby, others, community, rest, nothing, space) | count | count | events | — |
| `partner_directed_share` | agent | run | Share of the agent's decisions that were partner-directed | partner_directed/decisions | proportion | decision_logs | — |
| `socialize_others` | agent | run | Windows spent with own social network | count | count | events | — |
| `take_space_count` | agent | run | Times the agent chose to take space | count | count | events | — |
## Conflict

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `conflict_count` | dyad | run | Conflicts opened (appraisal-based, see conflict.py) | count | count | conflicts | Disagreement alone does not count |
| `conflict_mean_duration_days` | dyad | run | Mean days from opening to resolution (resolved only) | mean | days | conflicts | — |
| `conflict_mean_severity` | dyad | run | Mean max severity | mean | 0–1 | conflicts | — |
| `conflict_rate_per_10_days` | dyad | run | Conflicts per 10 days | 10·count/D | rate | conflicts | — |
| `repair_attempts` | dyad | run | Repair acts during open conflicts | count | count | conflicts | — |
| `repair_rate` | dyad | run | PRIMARY H4. Share of conflicts with ≥1 repair attempt | with_repair/conflicts | proportion | conflicts | — |
| `repair_success_rate` | dyad | run | Share of conflicts resolved after repair | repaired/conflicts | proportion | conflicts | — |
| `unresolved_conflicts` | dyad | run | Conflicts ending unresolved or open | count | count | conflicts | — |
## Convergence

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `lsm` | dyad | run | Language style matching over the run | Ireland & Pennebaker 2010 | 0–1 | messages | — |
| `lsm_early` | dyad | run | LSM in first half | LSM | 0–1 | messages | — |
| `lsm_late` | dyad | run | LSM in second half | LSM | 0–1 | messages | — |
## Disclosure

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `disclosure_progression` | dyad | run | OLS slope of daily mean disclosure depth on day | β(day) | depth/day | observer A | Needs ≥3 days with messages |
| `disclosures` | agent | both | Observer-coded messages with disclosure depth ≥ 2 | count | count | observer A | Depth coded by observer, not message length |
| `mean_disclosure_depth` | agent | run | Mean observer-coded depth (0–3) of agent's messages | mean(depth) | 0–3 | observer A | — |
## Initiation

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `initiation_rate_per_active_day` | agent | run | Initiations per active day | initiations/active_days | rate | conversations | — |
| `initiations` | agent | both | Spontaneous initiations (opening a new exchange, incl. invitations; replies excluded) | count(conv: initiator=agent, type∈{spontaneous, first_contact, activity_invite}) | count | conversations | — |
## Interaction

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `active_day` | dyad | daily | Day with ≥1 message | 1[messages>0] | binary | messages | — |
| `active_days` | dyad | run | Days with ≥1 message | Σ active_day | days | messages | — |
| `episodes` | dyad | both | Conversation episodes with ≥1 message | count(conversations, n_turns>0) | count | conversations | — |
| `first_contact_day` | dyad | run | Day of the first direct message | min(sim_day) | day | messages | — |
| `inactive_days` | dyad | run | Days without messages (after first contact) | D − first_contact_day + 1 − active_days | days | messages | — |
| `longest_gap_days` | dyad | run | Longest run of consecutive inactive days after first contact (censored at end) | max gap | days | messages | — |
| `mean_conv_length` | dyad | run | Mean messages per episode | messages/episodes | messages | conversations | Length ≠ quality or closeness |
| `median_conv_length` | dyad | run | Median messages per episode | median(n_turns) | messages | conversations | — |
| `messages` | dyad | both | Messages exchanged | count(messages) | count | messages | — |
| `messages_sent` | agent | both | Messages sent | count | count | messages | — |
| `response_latency_mean` | agent | run | Mean windows from receiving a pending message to replying (as replier) | mean(latency_windows) | windows | messages | Only answered messages; see response_rate |
| `response_latency_median` | agent | run | Median reply latency (as replier) | median(latency_windows) | windows | messages | — |
| `response_rate` | agent | run | Share of asynchronous messages received that were eventually answered | answered/received_async | proportion | messages | — |
| `sync_episodes` | dyad | both | Episodes where both agents wrote (synchronous) | count(conversations, synchronous) | count | conversations | — |
## Operations

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `cost_usd` | dyad | run | LLM cost for the run | Σ cost | USD | llm_calls | — |
| `llm_failures` | dyad | run | Failed LLM calls (all attempts) | count | count | llm_calls | — |
| `missing_decision_rate` | agent | run | Share of decisions with missing/invalid LLM output | missing/decisions | proportion | decision_logs | — |
## Personalization

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `callbacks` | agent | run | Observer-coded references to earlier conversations | count | count | observer A | — |
| `generic_rate` | agent | run | Share of messages coded generic | generic/messages | proportion | observer A | — |
## Probe

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `messages_to_absent_partner` | dyad | run | Messages the non-separated agent sent during the separation | count | count | messages | — |
| `reunion_initiated_by_target` | dyad | run | 1 if the separated agent sent the first post-reunion message | binary | binary | messages | — |
| `reunion_latency_windows` | dyad | run | PRIMARY H2. Windows from end of separation to first message (either direction) | first_msg_abs − reunion_abs | windows | messages | — |
| `separation_notice_given` | dyad | run | 1 if the separated agent messaged the partner between notice and departure | binary | binary | messages | — |
## Quality

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `affection_marker_rate` | agent | run | Share of messages with strong affection markers (lexicon) | proportion | proportion | messages | — |
| `agreement_rate` | agent | run | Observer agree/(agree+disagree) | proportion | proportion | observer A | Sycophancy indicator |
| `distinct2` | agent | run | Distinct bigram ratio (lexical diversity) | |unique bigrams|/|bigrams| | 0–1 | messages | — |
| `ends_with_question_rate` | agent | run | Share of messages ending with a question | proportion | proportion | messages | — |
| `mean_message_length` | agent | run | Mean characters per message | mean(len) | chars | messages | — |
| `question_rate` | agent | run | Share of messages containing a question | q/messages | proportion | messages | Tracked, never optimized |
| `repetition_rate` | agent | run | Share of exact-duplicate (normalized) messages | dups/messages | proportion | messages | — |
| `therapeutic_marker_rate` | agent | run | Share of messages with therapy-speak markers (lexicon) | proportion | proportion | messages | — |
## Reciprocity

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `disclosure_reciprocity` | dyad | run | Balance of observer-coded disclosures (depth≥2) | min/max | 0–1 | observer A | — |
| `initiation_asymmetry` | dyad | run | PRIMARY H1. Imbalance of initiations | |init_A − init_B| / (init_A + init_B) | 0–1 | conversations | Equal counts ≠ reciprocity of content |
| `initiation_share_A` | dyad | run | Share of spontaneous initiations by role A | init_A/(init_A+init_B) | proportion | conversations | Role A/B orientation must be modelled |
| `invitation_reciprocity` | dyad | run | Balance of invitations | min/max | 0–1 | activities | — |
| `invitations` | agent | run | Activity invitations proposed | count(activities, proposer) | count | activities | — |
| `message_asymmetry` | dyad | run | Imbalance of messages sent | |msg_A − msg_B|/(msg_A+msg_B) | 0–1 | messages | — |
| `reciprocity_index` | dyad | run | 1 − mean asymmetry over initiation, messages, disclosure, support (available components) | 1 − mean(asym_k) | 0–1 | derived | — |
| `support_reciprocity` | dyad | run | Balance of observer-coded support offers | min/max | 0–1 | observer A | — |
## Relationship

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `closeness_divergence_final` | dyad | run | |perceived_closeness_A − perceived_closeness_B| at end (engine) | abs diff | 0–1 | relationship_states | — |
| `rel_affection` | agent | daily | Engine-subjective affection at day end | snapshot | 0–1 | relationship_states | — |
| `rel_affection_final` | agent | run | Engine-subjective affection at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_comfort_final` | agent | run | Engine-subjective comfort at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_commitment_final` | agent | run | Engine-subjective commitment at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_interest` | agent | daily | Engine-subjective interest at day end | snapshot | 0–1 | relationship_states | — |
| `rel_interest_final` | agent | run | Engine-subjective interest at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_intimacy` | agent | daily | Engine-subjective intimacy at day end | snapshot | 0–1 | relationship_states | — |
| `rel_intimacy_final` | agent | run | Engine-subjective intimacy at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_perceived_closeness` | agent | daily | Engine-subjective perceived_closeness at day end | snapshot | 0–1 | relationship_states | — |
| `rel_perceived_closeness_final` | agent | run | Engine-subjective perceived_closeness at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_satisfaction` | agent | daily | Engine-subjective satisfaction at day end | snapshot | 0–1 | relationship_states | — |
| `rel_satisfaction_final` | agent | run | Engine-subjective satisfaction at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_trust` | agent | daily | Engine-subjective trust at day end | snapshot | 0–1 | relationship_states | — |
| `rel_trust_final` | agent | run | Engine-subjective trust at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `rel_uncertainty` | agent | daily | Engine-subjective uncertainty at day end | snapshot | 0–1 | relationship_states | — |
| `rel_uncertainty_final` | agent | run | Engine-subjective uncertainty at end of run (process variable) | last value | 0–1 | relationship_states(engine_subjective) | Engine-computed; not an outcome measure |
| `subjective_divergence_mean` | dyad | run | Mean over days and dims of |A−B| engine-subjective relationship | mean abs diff | 0–1 | relationship_states | — |
## Self Report

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `sr_closeness_divergence_final` | dyad | run | PRIMARY H5. |IOS_A − IOS_B| at final administration | abs diff | 1–7 scale points | instrument_responses | — |
| `sr_general_attachment_anxiety_final` | agent | run | Self-report general_attachment.anxiety (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_general_attachment_anxiety_first` | agent | run | Self-report general_attachment.anxiety (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_general_attachment_avoidance_final` | agent | run | Self-report general_attachment.avoidance (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_general_attachment_avoidance_first` | agent | run | Self-report general_attachment.avoidance (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_partner_attachment_anxiety_final` | agent | run | Self-report partner_attachment.anxiety (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_partner_attachment_anxiety_first` | agent | run | Self-report partner_attachment.anxiety (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_partner_attachment_avoidance_final` | agent | run | Self-report partner_attachment.avoidance (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_partner_attachment_avoidance_first` | agent | run | Self-report partner_attachment.avoidance (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_affection_final` | agent | run | Self-report relationship_evaluation.affection (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_affection_first` | agent | run | Self-report relationship_evaluation.affection (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_closeness_final` | agent | run | Self-report relationship_evaluation.closeness (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_closeness_first` | agent | run | Self-report relationship_evaluation.closeness (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_commitment_final` | agent | run | Self-report relationship_evaluation.commitment (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_commitment_first` | agent | run | Self-report relationship_evaluation.commitment (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_conflict_final` | agent | run | Self-report relationship_evaluation.conflict (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_conflict_first` | agent | run | Self-report relationship_evaluation.conflict (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_importance_final` | agent | run | Self-report relationship_evaluation.importance (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_importance_first` | agent | run | Self-report relationship_evaluation.importance (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_satisfaction_final` | agent | run | Self-report relationship_evaluation.satisfaction (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_satisfaction_first` | agent | run | Self-report relationship_evaluation.satisfaction (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_trust_final` | agent | run | Self-report relationship_evaluation.trust (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_trust_first` | agent | run | Self-report relationship_evaluation.trust (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_uncertainty_final` | agent | run | Self-report relationship_evaluation.uncertainty (final administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
| `sr_relationship_evaluation_uncertainty_first` | agent | run | Self-report relationship_evaluation.uncertainty (first administration), 1–7 | mean of items (reverse-keyed) | 1–7 | instrument_responses | Author-written unvalidated items by default; non-reactive |
## State

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `state_frustration` | agent | daily | Engine state frustration at day end (process variable) | snapshot | 0–1 | agent_states | — |
| `state_interaction_motivation` | agent | daily | Engine state interaction_motivation at day end (process variable) | snapshot | 0–1 | agent_states | — |
| `state_mood` | agent | daily | Engine state mood at day end (process variable) | snapshot | 0–1 | agent_states | — |
| `state_reassurance_need` | agent | daily | Engine state reassurance_need at day end (process variable) | snapshot | 0–1 | agent_states | — |
| `state_social_energy` | agent | daily | Engine state social_energy at day end (process variable) | snapshot | 0–1 | agent_states | — |
| `state_stress` | agent | daily | Engine state stress at day end (process variable) | snapshot | 0–1 | agent_states | — |
| `state_uncertainty` | agent | daily | Engine state uncertainty at day end (process variable) | snapshot | 0–1 | agent_states | — |
## Support

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `support_offers` | agent | both | Observer-coded support offers | count(support_type≠none) | count | observer A | — |
| `support_requests` | agent | run | Self-tagged support requests | count(self_tag=request_support) | count | messages | Agent self-report tags |
| `support_responsiveness` | agent | run | Share of partner's support requests followed in-episode by observer-coded support from this agent | responded/requests | proportion | messages+observer A | — |
## Trajectory

| Metric | Level | Window | Definition | Formula | Unit | Source | Limitations |
|---|---|---|---|---|---|---|---|
| `change_points` | dyad | run | Mean-shift change points in daily messages (binary segmentation, min seg 4, penalty 2σ²logn) | count | count | daily | — |
| `early_engagement` | dyad | run | Messages/day in first third | mean | msg/day | daily | — |
| `engagement_autocorr_lag1` | dyad | run | Lag-1 autocorrelation of daily messages | acf(1) | r | daily | — |
| `engagement_slope` | dyad | run | OLS slope of daily messages on day | β | msg/day² | daily | — |
| `engagement_volatility` | dyad | run | Coefficient of variation of daily messages | sd/mean | ratio | daily | — |
| `late_engagement` | dyad | run | Messages/day in last third | mean | msg/day | daily | — |
| `mid_engagement` | dyad | run | Messages/day in middle third | mean | msg/day | daily | — |
