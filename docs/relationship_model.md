# Relationship model (version 1.0.0)

Three representations are kept strictly separate:

| Channel | Who | Source | Use |
|---|---|---|---|
| `engine_subjective` (per agent) | Each agent's private model | Engine rules R1–R22 applied to that agent's own appraisals and observations | Process variable; rendered qualitatively into the agent's own prompt |
| `self_report` (Channel B) | Each agent | Non-reactive instruments (relationship evaluation, IOS-format closeness, partner-specific attachment), rescaled 0–1 | **Outcome measures** |
| `observer` (Channel C) | Independent observer | Weekly estimate from observable behaviour only (engagement, reciprocity, warmth, intimacy, conflict, stability, asymmetry) plus evidence ids | **Outcome measures**, independent of agent reports |

## Dimensions (engine_subjective)
trust, intimacy, affection, comfort, reciprocity, commitment, uncertainty, compatibility, respect, conflict,
resentment, dependency, shared_identity, importance, satisfaction, stability, perceived_availability,
perceived_closeness, interest. Stranger priors: trust 0.25 ± trust_propensity, intimacy 0.02, uncertainty 0.70, and so on.

## Rules (not mechanically coupled)
R1 trust ← felt_understood, repair, conflict×(1−repair) · R2 intimacy ← closeness signal, **mutual** disclosure
(own and partner disclosure acts), −pressure · R3 affection ← valence×enjoyment, closeness, −rejection · R4 comfort ←
enjoyment, −pressure, −conflict · R5 reciprocity → perceived initiation share (last 7 days) and felt_understood ·
R6 uncertainty ← uncertainty signal, rejection, −closeness · R7 conflict → conflict×(1−0.7·repair) · R8 resentment
← unrepaired conflict, −repair (slow) · R9 satisfaction → EMA of enjoyment and valence · R10 commitment ← satisfaction,
importance, −resentment · R11 importance · R12 perceived_closeness · R13 interest · R14 respect · R15
compatibility · R16 shared_identity ← completed activities, relationship talk · R17 dependency · R18 stability ← 1 −
|Δsatisfaction| · R19 perceived_availability → exp(−reply latency/4) · R20 absence raises uncertainty (after 2 days) ·
R21 absence decays closeness, interest and affection (after 3 days); conflict cools · R22 trust ± kept or missed plans.

Interaction frequency **does not** feed closeness directly. Conflict alone does not move intimacy
(`tests/test_engines.py::test_relationship_dimensions_not_mechanically_coupled`).

## Conflict and repair
Conflict opens only when an agent appraises negative tension (conflict_signal ≥ 0.45 and valence ≤ 0.1). Ordinary
disagreement never opens one. Repair attempts are apologize, clarify or reassure acts during an open conflict. A conflict is resolved when
every participant reports conflict < 0.25 and (repair ≥ 0.3 or valence > 0.2) in a later episode. After 5 days open it
becomes `unresolved`. Repair is never forced. Records include category, trigger, both interpretations, escalation, severity,
residual tension, repair attempts, boundaries and outcome.
