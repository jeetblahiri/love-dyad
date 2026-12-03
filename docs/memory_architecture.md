# Memory architecture (version 1.0.0)

| Layer | Implementation |
|---|---|
| Working | Current episode transcript plus the last messages of the shared thread (4 with full memory; `working_memory_turns` when memory is ablated) |
| Episodic | Specific events, from end-of-day consolidation |
| Semantic | Facts about the partner (`learned_about_partner` after episodes, plus consolidation). Similar facts are **corroborated** (confidence +0.1) instead of duplicated |
| Relationship | Patterns, shared references, rituals, promises, unresolved topics |
| Self | The agent's insights about itself |
| Prospective | Intentions with a `due_day`, surfaced in planning and retrieval when due, and marked fulfilled |

## Creation (selective)
combined = 0.5·importance(LLM) + 0.2·novelty + 0.15·emotional_salience + 0.15·relationship_relevance (+0.1 if
unresolved). Novelty = 1 − max cosine similarity to the agent's accessible memories. Stored only if combined ≥
`memory.importance_threshold` (0.35). Prospective memories with a due day are always stored. Every decision is logged as a
`memory_candidate` event.

## Retrieval (hybrid, logged)
score = 0.45·similarity + 0.20·recency + 0.20·importance + 0.10·relationship_relevance + type boost (+0.15 for due
prospective memories). Similarity uses hashed TF (unigram plus bigram, 1024 buckets) cosine. This is deterministic, needs no
dependencies, and can be swapped for neural embeddings. recency = exp(−age_days/7). The top k (6) are injected. Every retrieval writes a
`memory_retrievals` row with the query, the top-30 candidate scores, the injected ids and the reason. Recall increments
`recall_count`, which slows decay (spacing effect).

## Forgetting
accessibility = exp(−ln2 · days_since_last_recall / (half_life_type · (1 + 0.6·importance) · (1 + 0.3·min(recalls, 10)))).
Half-lives (days): episodic 10, semantic 45, relationship 30, self 40, prospective 7. A memory becomes inaccessible below
0.15. **Rows are never deleted.** The archive is complete, and forgetting only affects what the agent can retrieve.

## Isolation
All queries filter on (run_id, agent_id). The simulation has no code path that reads another agent's memories.
Tested in `tests/test_engines.py::test_memory_selective_retrieval_decay_isolation` and
`tests/test_simulation.py::test_isolation_private_memory_and_labels_never_leak`.

## Memory ablation (RQ4)
`memory.mode: none` disables the long-term store (no consolidation or retrieval). Agents see only the recent message
transcript, as a chat app would show it.
