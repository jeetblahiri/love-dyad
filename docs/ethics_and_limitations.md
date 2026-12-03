# Ethics and limitations

## Ethical scope
- All agents are **fictional adults** (25–35 by default). Biographies are templated from fictional content pools. There is no real personal data.
- **No human participants** in the initial study. Human raters in the benchmark evaluate model text only. If raters are
  recruited formally (for example students for the observer-validation subsample), obtain the institution's ethics approval for rater
  studies first.
- No manipulation of real human relationships. No deployment to real users.
- **No optimization targets** for engagement, dependency, intimacy, romance, conflict or reconciliation. The schema
  rejects forced outcomes (`simulation.forced_*`, `fixed_message_quota`). Low interaction, disengagement and termination are valid outcomes.
- The observer never feeds back into agents (`observer.feedback_to_agents` cannot be true), and metrics are computed after the fact.
- Agents are not optimized to exploit each other's vulnerabilities. Nothing in the engine rewards an agent for the other's state.
- The `explicit_label` ablation uses psychological labels only as an experimental manipulation inside role-play prompts.

## Claims we do not make
- Simulated states, self-reports and "feelings" are **computational representations**. The platform does not demonstrate
  consciousness, emotion, subjective experience or human attachment.
- Results are **not clinically valid** and do not diagnose anything.
- Findings about LLM agents **must not be generalized to humans** without independent human evidence. The study asks
  whether LLM agents reproduce human patterns, not how humans behave.

## Known limitations
1. **Instruments:** the default questionnaire items are author-written and unvalidated (copyright-safe placeholders). Use
   validated instruments (ECR-RS, TIPI or similar, after checking licences) for confirmatory work.
2. **Observer validity:** the observer is an LLM. Its codes need validation against human coders (κ/α on a stratified
   subsample) before inferential use. The mock observer is not independent at all (it echoes self-tags).
3. **Engine assumptions:** state and relationship rules and attachment loadings are documented modelling assumptions. In the
   default prompt channel they do not encode attachment, but they still shape process variables.
4. **Model dependence:** behaviour depends on the foundation model, provider safety tuning, prompt wording and effort.
   Paraphrase sets, the benchmark and cross-model replication address this partially.
5. **Stochasticity and reproducibility:** current Claude models do not accept temperature. Exact re-generation is impossible.
   Reproducibility relies on logged requests and responses and replay.
6. **Ecological validity:** time is discretized (4 windows per day); messaging and activities are simplified; NPCs are scripted.
7. **Warmth and sycophancy attractor:** LLM–LLM conversation tends toward mutual validation, which may compress condition
   differences. This is measured (convergence metrics), not corrected.
8. **Pilot scale:** one block per condition supports descriptive inspection only.
9. **Forum framing:** an introspective "Human Experience Forum" may accelerate intimacy. The broad topic pool and
   `topic_pool` robustness factor mitigate this.

## Data handling
API keys are read from the environment by the official SDKs and never stored. LLM request and response logs contain only
fictional content. Exports exclude full LLM payloads unless you explicitly request them.
