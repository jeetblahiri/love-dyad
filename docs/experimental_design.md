# Experimental design

## Factors
| Factor | Levels | Role |
|---|---|---|
| Actor attachment configuration | secure, anxious, avoidant (+ neutral control) | Primary (APIM actor) |
| Partner attachment configuration | secure, anxious, avoidant (+ neutral) | Primary (APIM partner) |
| A/B orientation (mixed pairs) | AB, BA | Counterbalancing (who is role A; who is the separation target in a block) |
| Persona block | 1…B | Blocking factor (random effect) |
| Twin run | 0…T−1 | Run-level stochasticity (variance decomposition) |
| Paraphrase set | 1–3 | Prompt-wording robustness (random factor) |
| Attachment channel | prompt / engine / both / none | Ablation experiments (separate experiments) |
| Memory | full / none | Ablation (RQ4) |
| Prompt style | behavioral / explicit_label | Label-leakage ablation |

## Configurations per block (default)
C0 neutral×neutral · C1 S×S · C2 A×A · C3 V×V · C4 A×V (AB, BA) · C5 S×A (AB, BA) · C6 S×V (AB, BA) gives **10 dyads per block**.
`generate_design()` in `simulation/conditions.py` is the authoritative implementation.

## Randomization and seeds
All randomness derives from `derive_seed(master_seed, *path)` (SHA-256 of a JSON path), so streams are independent
of call order:
- persona pair: `("persona_block", b)` in the blocked design, `("persona_independent", b, cond, orient)` otherwise
- attachment parameters: `("attachment", dyad_code, role)`; paraphrase set: `("paraphrase", dyad_code, role)`
- dyad seed: `("dyad", b, cond, orient)`; run seed: `(dyad_seed, "run", twin)`
- matched schedule: `("matched_schedule")`; life events: `("life_events", persona_pair, role)`
- engine selection: `(run_seed, "select", day, window, role, trigger, k)`
- mock agent randomness: `(run_seed, "mock_agent")`, then `(seed, call key without run id, purpose)`

Gender composition is **stratified** across blocks (woman/man, woman/woman, man/man, man/woman, nonbinary/woman,
man/nonbinary, cycling). Names come from culturally diverse pools. Both are recorded as covariates.

## Environment
- Clock: days × {morning, afternoon, evening, night}. Day 0 is the pre-contact baseline (instruments only).
- Agents have individual routines (standard, academic, flexible, shift or evening work patterns), hobbies, a social network of
  4 NPCs, goals, and life events about every 2–4 days. Most events are not relationship-focused.
- First contact: both agents post in the forum's welcome thread on day 1 and can see each other's post. Any contact
  after that is their own choice. Never contacting each other is a valid outcome.
- Messaging is asynchronous. A message is answered synchronously only if the partner is reachable in that window and
  chooses to answer now. Response latency is measured in windows.

## Matched-event design
Community events, dyad opportunities and forum topics depend only on the experiment seed, so they are identical across all
dyads and conditions. Individual life events depend on the persona, so they are identical across conditions within a block.
The separation probe is identical in timing for all dyads in a block, and its target role alternates across blocks.

## Unit of analysis
The dyad run. Agents are nested in dyads, and repeated observations (days, episodes, messages) in agents and dyads.
Bootstrap resampling is done over dyads or persona blocks, never over messages or days.
