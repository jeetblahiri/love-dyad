# State engine (version 1.0.0)

Simulated person-level state variables in [0, 1]: mood, stress, social_energy, curiosity, social_connection_need,
confidence, arousal, frustration, uncertainty, interaction_motivation, reassurance_need, emotional_regulation,
autonomy_need. These are **computational representations, not emotions**. Partner-directed variables (trust, affection,
closeness and so on) live in the relationship model.

## Update maths
- Saturating update: x′ = x + g·s·(1 − x) for s ≥ 0, and x′ = x + g·s·x for s < 0, with s ∈ [−1, 1]. Values can't leave [0, 1], and
  increments shrink near the bounds.
- Gain g = `state.gain` (0.25) × (0.5 + 0.5·appraisal confidence).
- Daily homeostasis: x′ = x + h·(baseline − x), h = `state.homeostasis_rate` (0.15). Baselines come from personality.
  social_connection_need's target rises by 0.03 per day without contact (up to 7 days).

## Rules (rule_id → inputs)
| Rule | Variable | Signal |
|---|---|---|
| S1 | mood | valence × (1.2 − 0.4·emotional_regulation) |
| S2 | reassurance_need | rejection − 0.3·felt_understood |
| S3 | confidence | 0.5·valence − 0.6·rejection (g×0.6) |
| S4 | frustration | conflict − 0.8·repair − 0.2·max(0, valence) |
| S5 | uncertainty | uncertainty_signal |
| S6 | interaction_motivation | 1.5·(enjoyment − 0.5) − 0.5·pressure |
| S7 | stress | 0.6·conflict + 0.4·rejection − 0.4·max(0, valence) (g×0.7) |
| S8 | social_connection_need | −0.5·enjoyment (satiation) |
| S9 | arousal | 0.6·abs(valence) + 0.4·conflict − 0.2 |
| S10 | social_energy | −turns·0.04·(1.3 − social_energy trait) |
| S11–S13 | mood, stress, energy | life-event valence×magnitude, stress, energy |
| S14–S18 | energy, mood, connection need, confidence, stress | independent activity outcomes |
| H1 | all | homeostasis |

With `attachment.channel ∈ {engine, both}`, the rejection, uncertainty, pressure, closeness and repair signals are multiplied
by the attachment appraisal gains (`attachment_model.md`). By default, in the prompt channel, the rules are attachment-neutral.

## Audit
Every change writes a `state_updates` row: previous value, proposed signal, engine delta, new value, rule id, confidence,
the agent's interpretation (appraisal summary) and evidence event ids. A summarizing `state_updated` event goes into the chain.
The Agent explorer shows the full audit trail.

## Bounds tests
`tests/test_engines.py`: 3,000 random updates per channel stay in [0, 1]; saturation prevents unbounded accumulation;
homeostasis returns to baseline; the engine-attachment coupling is active only when enabled.
