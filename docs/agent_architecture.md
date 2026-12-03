# Agent architecture (version 1.0.0)

## Cognitive cycle (per simulated window)
1. **Perceive**: world events (public plus the agent's own private events), pending messages from the partner and their age,
   whether its own last message is unanswered, days since contact, perceived initiation balance over the past week,
   the partner's recent public forum posts, invitations, scheduled activities, separation status.
2. **Retrieve memory**: hybrid retrieval (`memory_architecture.md`), logged.
3. **Interpret, update goals, generate and evaluate candidates**: one LLM call (`deliberation`) returns a situation
   interpretation, uncertainties, alternative explanations, a private feeling, and a **desirability rating for every feasible
   action**.
4. **Select (engine)**: P(a) = softmax(desirability/τ + engine_bias). τ = `simulation.selection_temperature` = 0.15, so a
   0.3 difference in desirability gives about 7× odds. engine_bias is 0 unless `attachment.channel ∈ {engine, both}`.
   Selection uses a seeded RNG. If the LLM output is missing or invalid, **no action is fabricated**: the decision
   is logged as missing.
5. **Execute**: a conversation episode, an invitation response, or an independent action (goal, hobby, own social network,
   community or forum, rest, nothing, take space). `end_relationship` is available after the first episode.
6. **Record**: event log, decision log (LLM proposals and engine probabilities, both kept), state and relationship audit.
7. **Appraise** after each mutual episode (LLM `appraisal`), giving signals that feed the engines (`state_engine.md`,
   `relationship_model.md`).
8. **Reflect and consolidate** at day end (LLM `consolidation`): reflection, memory candidates, private relationship narrative.
9. **Plan** at day start (LLM `daily_plan`), informed by routine, events, due intentions and state.

## Feasibility (engine, identical for all conditions)
Availability comes from the routine (work windows), the night-time sleep habit, busy life events and the separation
probe. Reachability for incoming messages: free, and not already in a conversation or out with other people. The
conversation length cap comes from the time window (`max_turns_per_episode`), never from politeness rules. Agents end
conversations themselves (`wants_to_continue = false`).

## LLM proposes, engine disposes
| Decided by LLM | Decided by engine |
|---|---|
| Interpretations, action desirabilities, message text and self-tags, appraisal signals, memory candidates, plans | Feasibility, availability, selection sampling, state and relationship arithmetic, memory storage threshold, decay, conflict open/resolve rules, activity scheduling, milestones, metrics |

## Prompt construction and isolation
`simulation/context.py` (`AgentContext`) is the only code path that builds agent prompts. The system prompt (stable per
agent and run, cached) holds the role-play frame, the biography, the personality descriptors, the tendency lines (prompt channel only),
the routine and goals. The user prompt holds time, situation, retrieved memories, qualitative state and relationship descriptors, and
the recent thread. Agents never see numeric state, condition codes, labels (in the default style), partner private data,
observer outputs or metrics. `tests/test_simulation.py::test_isolation_*` verifies this on logged prompts.

Naturalness guidelines in the turn prompt ("questions are optional; avoid therapy-speak; you may disagree or wrap up")
are a **constant across conditions**, not a manipulation.

## Structured outputs
Every LLM task has a Pydantic schema (`simulation/schemas.py`). Provider-side JSON schema plus client-side validation. Invalid
output gets one repair attempt, then is recorded as failed/missing. It is never coerced into valid data.

## Mock agents
`providers/mock.py` is a parametric synthetic agent with documented planted effects. It reads only the information the
prompt contains (attachment parameters only when the tendency lines are visible). It is used for testing and pipeline
validation, and is always labelled `synthetic_mock`.
