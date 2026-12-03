# Spec Review: How to Make Project DYAD Publishable

**Status:** Written before implementation, 2026-11-22. Every recommendation below is built into the platform as a
**configurable option**. Where I changed a default from the original brief, the brief's behaviour is still
available behind a config switch. Section 9 lists what changed.

The brief is unusually thorough on engineering and on research hygiene: event sourcing, provenance, blinding,
no fabricated results. The main risks to publication are **inferential**, not engineering. Below they are ordered
by how likely each one is to sink the paper at review.

---

## 1. The circularity problem: "you built the result in" (critical)

The brief asks for a deterministic engine in which attachment parameters set **action-selection weights** and
**state-update rules**. If the engine is written so that anxious agents get a larger weight on "initiate" and
"seek reassurance", then the finding that "anxious agents initiate more" was put there by the researcher. It
says nothing about LLM agents. A reviewer will see this immediately.

**Fix: make the attachment channel an explicit experimental factor.**

| Channel | Where attachment enters | What it tests |
|---|---|---|
| `prompt` (**new default for LLM runs**) | Only the agent's natural-language self-description. The engine is attachment-neutral. | Whether the *LLM itself* turns a described disposition into dyadic behaviour. This is the scientifically interesting claim. |
| `engine` | Only the engine weights and state rules. The prompt is attachment-neutral. | How much an explicit computational mechanism produces on its own (a mechanistic baseline). |
| `both` | Both of the above. | The brief's original design. |
| `none` | Neither. | A null control. |

The engine still enforces **feasibility** in every channel: time windows, social energy, work obligations,
availability. It also handles stochastic tie-breaking. Those parts are identical across conditions.

## 2. Missing control conditions

* **C0, a neutral control (no attachment description).** Without it you can't say whether "secure" differs from
  the model's default social behaviour. This matters because LLMs already lean toward warm, secure-like
  behaviour, so C1 may be indistinguishable from C0. That would be a finding in its own right.
* **Memory ablation** (`memory.mode: full | none`). RQ4 asks how memory *influences* trajectories, which is a
  causal question. It needs a manipulation, not just observation.
* **A label-leakage ablation** (`attachment_prompt_style: behavioral | explicit_label`). Telling an LLM
  *"you have an anxious attachment style"* invites a stereotype performance, which is the caricature the brief
  warns against. The default renders parameters as graded behavioural tendencies and never uses the words
  attachment, anxious, avoidant or secure. The `explicit_label` arm measures how much caricature labels cause.
  That is a publishable secondary result in itself.

## 3. Confounding and statistical efficiency: use a blocked persona design (high impact)

With 1–20 dyads per condition and randomly drawn personalities and biographies, persona heterogeneity
(extraversion, occupation, gender pairing) will swamp attachment effects and can be unbalanced by chance.

**Fix: matched-persona blocks** (`assignment.design: blocked_persona`, now the default).
* Each **block** draws one *pair* of personas: biography, Big Five, routine and goals.
* That pair is crossed with every attachment configuration: C0 plus 3 same-style pairs, plus 3 mixed pairs in
  **both orientations**. That gives 10 dyads per block that differ *only* in attachment.
* Condition contrasts then run **within blocks**, which removes persona variance from the error term. This is a
  randomized complete block design.
* Different blocks use different personas, as the brief requires. No identity is reused across blocks.
* Biographies must be **attachment-neutral**, for example no "she fears abandonment since her parents'
  divorce". Otherwise the biography confounds the manipulation. The generator enforces this.
* `independent` assignment, the brief's original design, is still available.

Also stratify **gender composition** and name origin across blocks and record them as covariates. LLMs bring
strong heteronormative and cultural priors about romance into mixed-gender pairs.

## 4. Use the correct dyadic model: the APIM

The brief's `(1|Dyad) + (1|Agent)` model is a reasonable start, but dyadic attachment research uses the
**Actor–Partner Interdependence Model** (Kenny, Kashy & Cook, 2006). The six conditions become a 3 × 3
**actor style × partner style** design at the agent level. That lets the paper ask:
* **Actor effects:** does an agent's own configuration shape its behaviour?
* **Partner effects:** does the partner's configuration shape it? For example, the classic finding that a
  secure partner buffers an anxious one (Simpson & Rholes).
* **Actor × partner interactions:** for example the anxious–avoidant **pursuer–distancer** (demand–withdraw)
  pattern.

The analysis module exports APIM-ready long-format data, Python/statsmodels fits and ready-to-run R scripts
(`lme4`, `nlme`, `glmmTMB`). Mixed same-style dyads are *indistinguishable* and mixed-style dyads are
*distinguishable*. The data flags which is which.

## 5. Frame the paper as a test of behavioural fidelity, with preregistered hypotheses

"What trajectories emerge?" is a good exploratory question but a weak confirmatory one. A stronger frame:
**do LLM agent dyads reproduce established findings on human dyadic attachment, and where do they diverge?**
This is the "algorithmic fidelity" question (Argyle et al., 2023), applied to longitudinal *dyadic* behaviour,
which is new. Suggested primary outcomes, at most five, chosen to limit the garden of forking paths:

| ID | Outcome (behavioural first) | Human-literature prediction |
|---|---|---|
| H1 | **Initiation asymmetry** (share of episodes initiated by A) | Anxious × avoidant dyads show the largest asymmetry, with the anxious partner pursuing |
| H2 | **Reunion behaviour after a matched separation probe** (latency to recontact, reunion disclosure) | Anxious: faster recontact plus reassurance seeking. Avoidant: slower, lower disclosure |
| H3 | **Partner-specific attachment self-report** (anxiety and avoidance, non-reactive) | Tracks configuration (manipulation check). A secure partner reduces the actor's anxiety over time (partner effect) |
| H4 | **Repair after conflict** (repair-attempt rate, time to resolution) | Secure dyads repair more and faster. Avoidant dyads leave more conflicts unresolved |
| H5 | **Subjective divergence** (\|closeness_A − closeness_B\|) | Largest in mixed anxious × avoidant dyads |

Everything else (about 100 metrics) is reported as exploratory, with FDR control. The protocol workspace locks
these choices before a confirmatory run.

## 6. Measurement validity

1. **Manipulation checks are missing.** The brief never checks that "anxious" agents actually express attachment
   anxiety. Add **non-reactive questionnaires** at baseline, weekly and at the end:
   partner-specific attachment anxiety and avoidance (ECR-RS-style; Fraley et al., 2011), **Inclusion of Other in
   the Self** (Aron et al., 1992), satisfaction and commitment (investment-model-style), and a short personality
   check (TIPI-style).
   * *Copyright:* the platform ships **author-written, clearly labelled, unvalidated** items by default. Validated
     instruments can be dropped into `backend/dyad/simulation/instruments/*.yaml`. ECR-RS and TIPI are free for
     research use; check the licence of each before use.
2. **Measurement reactivity.** If you ask an agent "how close do you feel?" and the answer enters its context,
   you have changed its later behaviour (the question–behaviour effect). LLM agents allow something impossible
   with humans: questionnaires run in a **forked, sandboxed call** whose answers go *only* to research tables and
   never into the agent's memory or state. This is now the default.
3. **The observer must not be the instrument.** An LLM coding messages written by the same model family shares
   that model's biases. Defaults: the observer model is configurable separately (use a different family where
   possible), it codes against a **written codebook** (social penetration depth, Altman & Taylor; Social Support
   Behavior Code types, Cutrona & Suhr; responsiveness, Reis & Shaver), and a **human-coded validation subsample**
   (for example 200 messages, two coders) reports Cohen's κ and Krippendorff's α. The dashboard includes a
   blinded human-rating interface.
4. **Engine states are mechanisms, not outcomes.** Numeric "trust 0.73" values computed by the engine come from
   researcher-chosen rules. Report subjective relationship outcomes from the **non-reactive self-report
   instrument** (Channel B) and the **observer** (Channels A and C). Use engine states only as process
   variables. Agents also never see raw numbers, only qualitative descriptors.

## 7. Known LLM-specific confounds to measure, not ignore

* **Warmth and sycophancy attractor.** LLM–LLM conversations drift toward mutual validation and effusive
  warmth. Claude–Claude self-talk is documented to drift toward spiritual or "bliss" themes. That can wash out
  every condition difference. The platform measures **convergence dynamics**: linguistic style matching
  (Ireland & Pennebaker), affect convergence, agreement rate, therapeutic-tone markers, and topic drift toward
  meta or spiritual themes. Convergence onset is a candidate finding in its own right.
* **Forum topic priming.** A "Human Experience Forum" about consciousness and meaning pushes conversation toward
  introspection and fast intimacy, which feeds the attractor. Recommendation: keep the forum, but draw topics
  from a broader pool (hobbies, books, city life, work) and record `topic_pool` as a robustness factor.
* **LLMs rarely end conversations.** Disengagement must actually be reachable. Agents have real time budgets,
  work obligations and a no-action option on every decision, and the turn cap comes from *availability*, not
  from politeness.
* **Prompt specificity.** One wording of the disposition may not generalise. The platform supports **three
  paraphrase sets** for every attachment description, recorded as a random factor.
* **Path dependence vs. configuration.** With LLMs you can re-run *the same people* in the same world. **Twin
  runs** (same dyad, same events, independent sampling) let you decompose variance into condition, persona block
  and run-level noise. That also answers how determined these trajectories are, which is a novel result.

## 8. Practical constraints the brief doesn't anticipate

* **Sampling temperature can't be set on current Claude models.** `temperature`, `top_p` and `top_k` return
  HTTP 400 on Opus 5.5, Sonnet 5.5, Haiku 5.5 and Fable, and on every model under API version 2026-10-21.
  The available control is `effort`. "Equal temperature across providers" therefore can't be implemented.
  Reproducibility comes from **logging every request and response and replaying from that cache**, not from
  seeds. The platform does exactly this.
* **Refusal fallback silently changes the model.** The server-side `fallbacks` feature re-runs refused requests
  on another model. That conflicts with "never silently switch models", so it is **off by default**. A refusal is
  logged as missing data and the served model is recorded on every call.
* **The $25 pilot budget is too low** for frontier models. A rough estimate, refined automatically from measured
  pilot usage by the cost estimator, is about 72k input and 11k output tokens per dyad-day including the
  observer:

  | Model (Nov 2026 list price) | Per dyad-day | 9-dyad × 30-day pilot | 10 blocks × 10 configs × 45 days |
  |---|---|---|---|
  | Claude Opus 5.5 ($4 / $20 per MTok) | ≈ $0.50 | ≈ $135 | ≈ $2,250 |
  | Claude Sonnet 5.5 ($2 / $10) | ≈ $0.25 | ≈ $68 | ≈ $1,125 |
  | Claude Haiku 5.5 ($0.10 / $0.50) | ≈ $0.013 | ≈ $3.40 | ≈ $57 |

  Suggested sequence: a mock pilot, then a **Haiku pilot** (about $5) to debug behaviour, then the model audition,
  then the frontier-model study. Prompt caching on the stable system prefix lowers input cost further.
* **Docker isn't running** on this machine. The platform defaults to **SQLite** (a single file, which is also
  ideal as a reproducible research artifact) and supports PostgreSQL through `DATABASE_URL` and the bundled
  `docker-compose.yml`.

## 9. Changes to the brief's defaults (all reversible in config)

| Brief | New default | Config key |
|---|---|---|
| Attachment in engine weights and prompt | Prompt only, behavioural wording, no labels | `attachment.channel`, `attachment.prompt_style` |
| Six conditions | Six conditions + C0 neutral control | `conditions` |
| Independent random personas | Blocked persona design | `assignment.design` |
| Self-reports influence agent | Non-reactive (forked) instruments | `instruments.reactive: false` |
| Single prompt wording | 3 paraphrase sets, randomized per agent | `attachment.paraphrase_sets` |
| Temperature/top-p | `effort` (Claude); temperature only where provider supports it | `generation` |
| $25 budget | $25 kept for the mock and Haiku pilot, with a warning in the cost estimate | `budget.max_total_usd` |
| — (new) | Matched separation–reunion probe (day 12–14, counterbalanced) | `probes` |
| — (new) | Twin runs | `replications.twin_runs` |
| — (new) | Planted-effect synthetic validation of the analysis pipeline | `make validate-pipeline` |

## 10. Pipeline validation with synthetic agents (positive and negative controls)

Mock mode is more than a test harness. Its **parametric synthetic agents** carry *known, planted* effects (for
example anxious agents initiate about 40% more), so you can check that the metrics and statistics **recover**
them (a positive control). A null configuration (all agents identical) checks the **false-positive rate** (a
negative control). Reporting both in the paper's supplement shows the measurement pipeline is sensitive and
unbiased before any LLM data is interpreted. Synthetic results are always labelled `SYNTHETIC` and can never be
presented as findings.

---

### References (for the methods section)
* Argyle, L. P., et al. (2023). Out of one, many: Using language models to simulate human samples. *Political Analysis.*
* Aron, A., Aron, E. N., & Smollan, D. (1992). Inclusion of Other in the Self scale. *JPSP.*
* Brennan, K. A., Clark, C. L., & Shaver, P. R. (1998). Self-report measurement of adult attachment.
* Christensen, A., & Heavey, C. L. (1990). Gender and social structure in the demand/withdraw pattern. *JPSP.*
* Cutrona, C. E., & Suhr, J. A. (1992). Controllability of stressful events and satisfaction with spouse support behaviors.
* Fraley, R. C., Heffernan, M. E., Vicary, A. M., & Brumbaugh, C. C. (2011). The ECR–Relationship Structures questionnaire. *Psychological Assessment.*
* Ireland, M. E., & Pennebaker, J. W. (2010). Language style matching in writing. *JPSP.*
* Kenny, D. A., Kashy, D. A., & Cook, W. L. (2006). *Dyadic Data Analysis.* Guilford.
* Mikulincer, M., & Shaver, P. R. (2016). *Attachment in Adulthood* (2nd ed.).
* Park, J. S., et al. (2023). Generative agents: Interactive simulacra of human behavior. *UIST.*
* Reis, H. T., & Shaver, P. (1988). Intimacy as an interpersonal process.
* Simpson, J. A., & Rholes, W. S. (2017). Adult attachment, stress, and romantic relationships. *Current Opinion in Psychology.*
