# Personality model (sampler version 1.0.0)

## Big Five
z ~ MVN(0, R), with R an approximate meta-analytic inter-trait correlation matrix (order O, C, E, A, N):

```
        O      C      E      A      N
O    1.00   0.14   0.31   0.14  -0.12
C    0.14   1.00   0.21   0.31  -0.32
E    0.31   0.21   1.00   0.18  -0.26
A    0.14   0.31   0.18   1.00  -0.25
N   -0.12  -0.32  -0.26  -0.25   1.00
```
(approximating van der Linden, te Nijenhuis & Bakker, 2010; used as a sampling prior.)

Trait = clip(0.5 + 0.15·z, 0.05, 0.95), so about 95% of values fall in [0.2, 0.8] and extreme profiles are rare.
**Validation:** draws with Mahalanobis D² above the χ²(5) 99th percentile are rejected and redrawn, and profiles with three
or more extreme Big Five scores (< 0.12 or > 0.88) are resampled (up to 20 times). The number of resamples is stored in agent provenance.

## Additional behavioural traits
Each trait is a linear composite of Big Five z-scores (loadings in `TRAIT_LOADINGS`) plus a unique normal component,
scaled to unit variance, then mapped to [0, 1] in the same way. They are deliberately **not** redundant with the Big Five. For example:

| Trait | Loadings |
|---|---|
| assertiveness | E .50, A −.20, N −.15 |
| social_energy | E .65 |
| conflict_tolerance | A −.30, N −.25, E .15 |
| trust_propensity | A .45, N −.20 |
| disclosure_tendency | E .35, O .20, N .10 |
| sensitivity_to_rejection | N .55, A .10 |
| ambiguity_tolerance | O .35, N −.40 |
| … | see `backend/dyad/simulation/personality.py` |

Note: `sensitivity_to_rejection` overlaps conceptually with attachment anxiety. Because personas are held constant across
configurations within a block, it cannot confound the condition contrast.

## How personality enters
- **Prompt:** qualitative descriptors only, never numbers ("You are outgoing and energized by people").
- **State engine:** baselines (for example mood baseline = 0.55 + 0.2·(E−0.5) − 0.25·(N−0.5)) and energy costs.
- **Biography:** hobby category weights and communication/conflict style phrases.

All vectors are stored per agent (`agents.personality`) and exported.
