# Attachment model (parameter version 1.0.0, mapping version 1.0.0)

Attachment is an **experimental behavioural configuration**, not a diagnosis. It shifts probabilistic tendencies in
perception, interpretation and action. It never forces an action.

## Latent space
Two continuous dimensions (Brennan, Clark & Shaver, 1998): **anxiety** and **avoidance** in [0, 1].

| Configuration | Anxiety | Avoidance | Quadrant |
|---|---|---|---|
| secure | 0.20 | 0.20 | low/low |
| anxious | 0.75 | 0.25 | preoccupied |
| avoidant | 0.20 | 0.75 | dismissing |
| neutral (control) | — | — | no manipulation; parameters fixed at 0.5, never rendered or used |

Agent position = prototype + N(0, `attachment.parameter_jitter_sd` = 0.05), clipped to [0.02, 0.98].

## Behavioural parameters
`param = intercept + a·anxiety + b·avoidance + N(0, 0.03)`, clipped to [0.02, 0.98]:

| Parameter | intercept | a (anxiety) | b (avoidance) |
|---|---|---|---|
| proximity_seeking | 0.45 | +0.45 | −0.40 |
| reassurance_seeking | 0.15 | +0.75 | −0.10 |
| rejection_sensitivity | 0.15 | +0.75 | 0.00 |
| ambiguity_sensitivity | 0.15 | +0.65 | +0.05 |
| autonomy_preference | 0.35 | −0.10 | +0.55 |
| disclosure_caution | 0.25 | −0.10 | +0.60 |
| emotional_regulation | 0.85 | −0.45 | −0.10 |
| conflict_avoidance | 0.30 | +0.15 | +0.40 |
| relationship_uncertainty_tolerance | 0.80 | −0.60 | +0.05 |
| closeness_comfort | 0.85 | +0.05 | −0.65 |
| dependence_on_external_validation | 0.15 | +0.70 | −0.10 |
| repair_orientation | 0.80 | −0.15 | −0.40 |

These loadings are documented **modelling assumptions** informed by the attachment literature. They are not empirical
estimates. Changing them requires bumping `ATTACHMENT_PARAMETER_VERSION`.

## How attachment enters the simulation (`attachment.channel`)
| Channel | Prompt | Engine | Purpose |
|---|---|---|---|
| `prompt` (default) | behavioural tendency lines | neutral | Tests whether the **LLM** turns a described disposition into behaviour |
| `engine` | none | action-selection biases and appraisal gains | Mechanistic baseline |
| `both` | ✓ | ✓ | The brief's original design |
| `none` | — | — | Null control |

### Prompt rendering (`prompt_style`)
- **behavioral** (default): each parameter maps to one of three bins (low < 0.35 ≤ mid ≤ 0.65 < high). Each bin has
  **three paraphrase sets**, and the agent's set is randomized and recorded. The text never contains *attachment, anxious, avoidant,
  secure, insecure, preoccupied, dismissive*; `tests/test_population.py` enforces this. The lines are framed as
  "tendencies, not rules".
- **explicit_label** (ablation only): a single label sentence ("you have an anxious attachment style").

### Engine channel (only for `engine` / `both`)
- Additive logits on window actions (`attachment.action_bias`). For example, initiation gets
  +1.2·c(proximity_seeking) − 0.8·c(autonomy_preference) + [own message unanswered]·(1.0·c(reassurance_seeking) +
  0.6·c(ambiguity_sensitivity)), where c(x) = x − 0.5.
- Appraisal gain multipliers in the state and relationship engines (`attachment.appraisal_gain`). For example, the rejection
  signal is scaled by 1 + c(rejection_sensitivity).

## Separation from personality
Personality is sampled independently (`personality_model.md`). In the blocked design the same personality and biography
are reused across every configuration of a block, so personality cannot confound condition. Biographies are
attachment-neutral by construction: no abandonment, neglect or relationship-trauma content.

## Manipulation checks
- **Baseline (day 0, before any contact):** general attachment anxiety and avoidance items (non-reactive).
- **Repeated:** partner-specific anxiety and avoidance (days 7, 14, … and final).
- The default items are author-written and **unvalidated**. For confirmatory work, add validated instruments (for example ECR-RS) to
  `backend/dyad/simulation/instruments/<name>.yaml` and select them with `instruments.item_set`.
