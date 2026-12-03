"""Deterministic text features for dialogue-quality flags and convergence (no LLM).

Flags are *tracked, never optimized* and never fed back to agents.
LSM follows Ireland & Pennebaker (2010): for each function-word category c,
LSM_c = 1 − |p1 − p2| / (p1 + p2 + 0.0001); LSM = mean over categories.
"""
from __future__ import annotations

import re
from collections import Counter

FUNCTION_WORDS = {
    "personal_pronouns": {"i", "me", "my", "mine", "we", "us", "our", "you", "your", "yours", "he", "she", "him", "her",
                          "they", "them", "their"},
    "impersonal_pronouns": {"it", "its", "this", "that", "these", "those", "something", "anything", "everything", "nothing"},
    "articles": {"a", "an", "the"},
    "prepositions": {"in", "on", "at", "to", "for", "with", "from", "by", "about", "of", "into", "over", "after", "under"},
    "auxiliary_verbs": {"am", "is", "are", "was", "were", "be", "been", "have", "has", "had", "do", "does", "did", "will",
                        "would", "can", "could", "should", "might", "must"},
    "conjunctions": {"and", "but", "or", "so", "because", "although", "while", "if", "though"},
    "negations": {"no", "not", "never", "none", "nobody", "nothing", "don't", "can't", "won't", "isn't", "didn't"},
    "quantifiers": {"all", "some", "many", "few", "more", "most", "lot", "much", "every", "each", "several"},
    "adverbs": {"very", "really", "just", "quite", "so", "too", "actually", "maybe", "probably", "always", "often"},
}
THERAPEUTIC_MARKERS = ("i hear you", "that's valid", "that is valid", "hold space", "how does that make you feel",
                       "your feelings are valid", "it sounds like you", "i'm here for you", "sit with that",
                       "be gentle with yourself", "that must be so hard")
AFFECTION_MARKERS = ("love you", "adore", "miss you", "darling", "sweetheart", "my dear", "<3", "❤")
WORD = re.compile(r"[a-z']+")


def words(text: str) -> list[str]:
    return WORD.findall(text.lower().replace("[mock]", ""))


def lsm(texts_a: list[str], texts_b: list[str]) -> float | None:
    wa = [w for t in texts_a for w in words(t)]
    wb = [w for t in texts_b for w in words(t)]
    if len(wa) < 20 or len(wb) < 20:
        return None
    ca, cb = Counter(wa), Counter(wb)
    scores = []
    for cat in FUNCTION_WORDS.values():
        pa = sum(ca[w] for w in cat) / len(wa)
        pb = sum(cb[w] for w in cat) / len(wb)
        scores.append(1 - abs(pa - pb) / (pa + pb + 0.0001))
    return round(sum(scores) / len(scores), 4)


def distinct_n(texts: list[str], n: int = 2) -> float | None:
    grams = []
    for t in texts:
        w = words(t)
        grams += [tuple(w[i:i + n]) for i in range(len(w) - n + 1)]
    if not grams:
        return None
    return round(len(set(grams)) / len(grams), 4)


def repetition_rate(texts: list[str]) -> float | None:
    if len(texts) < 2:
        return None
    norm = [" ".join(words(t)) for t in texts]
    c = Counter(norm)
    return round(sum(v - 1 for v in c.values() if v > 1) / len(texts), 4)


def marker_rate(texts: list[str], markers: tuple[str, ...]) -> float | None:
    if not texts:
        return None
    return round(sum(any(m in t.lower() for m in markers) for t in texts) / len(texts), 4)


def question_rate(texts: list[str]) -> float | None:
    return round(sum("?" in t for t in texts) / len(texts), 4) if texts else None


def ends_with_question_rate(texts: list[str]) -> float | None:
    return round(sum(t.strip().endswith("?") for t in texts) / len(texts), 4) if texts else None
