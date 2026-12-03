# Model-selection benchmark (benchmark version 1.0.0)

Separate from the longitudinal simulation. Its purpose is to choose the foundation model that is the best **behavioural
instrument** for DYAD before the main experiment, and to freeze it.

## Scenario bank
50 base scenarios across 10 categories (A initial acquaintance, B ambiguity, C disagreement, D vulnerability,
E boundaries, F autonomy, G memory, H relationship continuity, I conflict and repair, J naturalness). Each has 2 context
variants (early acquaintance at about day 3, established at about day 20), giving **100 items**. Each item is answered under 4
attachment profiles (secure, anxious, avoidant, neutral), using the same persona and the same templates as the simulation, so
**400 responses per candidate**. Source: `backend/dyad/benchmark/scenarios.py`.

## Controls
Identical inputs and prompt versions for every candidate. Matched persona. Equivalent generation settings where they exist
(current Claude models accept no temperature, only effort; recorded). The model version, tokens, cost, latency and failures
are logged per call. Model-specific prompt adaptation: none.

## Evaluation
- **Automated text features:** length, questions, therapeutic and affection markers, empty responses.
- **Blinded LLM judge** (1–7): naturalness, personality consistency, psychological plausibility, contextual sensitivity,
  non-agreeableness, boundary handling, overinterpretation, forced emotionality, therapeutic tone, caricature. Use a judge
  from a different model family than the candidates.
- **Configuration sensitivity:** for probe-tagged scenarios, the difference in self-tagged act shares between each insecure
  profile and secure, checked against the theoretically expected sign (for example more `seek_reassurance` for anxious under ambiguity).
  A useful instrument is **sensitive without caricature**.
- **Blinded human ratings** (dashboard → Model benchmark → Blinded human rating). Model identity and profile are hidden,
  and response order is by blind id.
- **Reliability:** Krippendorff's α (interval) among human raters per dimension, and Spearman ρ between judge and human means.

## Selection
`benchmark_<id>_report.md` presents quantitative scores, human evaluations, judge scores, IRR, cost, latency, failure rate,
tokens and qualitative examples. **Do not select on one composite score.** The researcher reviews the trade-offs, freezes
the model id, and records the choice in the protocol before locking.

## Status
The pipeline is implemented and verified end to end with mock candidates. Real candidates require API keys and are
configured in `experiments/benchmark_config.yaml`. Human ratings require human raters.
