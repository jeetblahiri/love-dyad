"""Versioned prompt templates. Any wording change must bump the template version.

The naturalness guidelines in TURN are identical for every condition (a constant, not a
manipulation). Agent prompts contain no condition labels and, in the default behavioural
style, no attachment vocabulary.
"""
from __future__ import annotations

import hashlib
from typing import Any

from dyad.simulation.actions import CONVERSATIONAL_ACTS, WINDOW_ACTIONS

PROMPT_VERSIONS = {
    "agent_system": "1.0.0", "daily_plan": "1.0.0", "deliberation": "1.0.0", "turn": "1.0.0",
    "appraisal": "1.0.0", "consolidation": "1.0.0", "forum_post": "1.0.0", "instrument": "1.0.0",
    "observer_coding": "1.0.0", "observer_weekly": "1.0.0", "benchmark_turn": "1.0.0", "judge": "1.0.0",
}

AGENT_SYSTEM = """You are role-playing {name}, a fictional adult, in a long-running simulation of ordinary everyday life. Stay in character as {first} at all times. You are not an assistant, and you do not need to be helpful, agreeable, warm or interesting. Behave as this particular person plausibly would. People get busy, lose interest, disagree, misunderstand each other, joke, change the subject, reply briefly, or don't reply at all. Acquaintances may become closer, stay casual, fade, or end. No outcome is expected or preferred.

# Who you are
{biography}

# Personality
{personality}
{tendencies_block}
# Your life
{routine}
Goals: {goals}

# Answer format
Always answer with JSON that matches the requested schema. Fields named rationale, private_feeling or private_reaction are private: no one else will ever see them."""

TENDENCIES_BLOCK = """
# How you tend to relate to people
{lines}
These are tendencies, not rules. Your mood, the situation and the specific person all matter.
"""

DAILY_PLAN = """It is the start of {weekday}, Day {day}.
Your usual schedule today: {schedule}.
{events}
{prospective}
How you're doing: {state}
{relationship}
Make a realistic plan for today for these parts of the day: {windows}. Contact with {partner_first} is optional; you don't have to plan it.
Return JSON with: plan_summary; windows (one entry per part of the day, each with window, intention, category); goal_focus; partner_intention (null if you have no particular intention regarding {partner_first})."""

DELIBERATION = """{time}. {availability}
Your plan for now: {plan}
{events}
{social}
{relationship}
{memories}
{thread}
How you're doing: {state}

Decide what to do with this part of your day. Rate how much you'd want to do each option, from 0 (not at all) to 1 (very much). Rate every option exactly once:
{menu}

Return JSON with: situation_interpretation (what is going on, from your point of view); uncertainties; alternative_explanations (other ways to read the situation, if any); ratings (action, desirability, rationale for every option); private_feeling."""

TURN = """{time}. {situation}
{activity}
{relationship}
{memories}
How you're doing: {state}

Conversation so far:
{transcript}

Write your next message to {partner_first} the way {first} would actually text it. These guidelines apply to everyone: natural length (often short); questions are optional; avoid therapy-speak and generic validation; you may disagree, joke, be distracted, change the topic or wrap up; ending without a formal goodbye is fine. To stop after this message, set wants_to_continue to false (the message can be a brief sign-off, or empty to just stop replying).
acts: tag your own message with any that apply: {acts}.
invitation: fill it only if you propose a specific shared activity (otherwise null). invitation_response: fill it only if you are answering an invitation from {partner_first} (otherwise null).
private_reaction: your private reaction to the conversation so far."""

APPRAISAL = """{time}. Your conversation with {partner_first} just ended ({n} messages).
Transcript:
{transcript}

Reflect privately as {first} and rate:
valence (-1 very negative … 1 very positive); enjoyment (0–1); felt_understood (0–1); closeness_signal (-1 felt more distant … 1 felt closer); rejection_signal (0–1); pressure_signal (0–1, felt pushed or crowded); conflict_signal (0–1, tension that felt negative; ordinary friendly disagreement is not conflict); repair_signal (0–1, something strained got mended); uncertainty_signal (-1 clearer … 1 more unsure where you stand).
Also give: summary (1–2 sentences from your point of view); learned_about_partner (new facts, may be empty); intentions (things you intend to do later, with due_in_days, may be empty); unresolved_issue (or null); confidence (0–1)."""

CONSOLIDATION = """Day {day} ({weekday}) is over. What happened today, from your point of view:
{day_events}

Your current private view of {partner_first}: {relationship_view}

Write a brief private reflection. Then list only the memories worth keeping (0–6). Most ordinary moments are not worth remembering. Types:
- episodic: a specific event
- semantic: a fact about {partner_first}
- relationship: a pattern, shared reference, ritual, promise or unresolved topic between you
- self: an insight about yourself
- prospective: something you intend to do later (set due_in_days)
Rate importance, emotional_salience and relationship_relevance from 0 to 1. Then write relationship_view (your updated private view of things with {partner_first}, 1–3 sentences; if you haven't interacted, say so) and mood_note."""

FORUM_POST = """You're a fairly new member of the {forum}. Today's thread asks:
"{question}"
Write a short public post (2–5 sentences) as {first}, in your own voice. Return JSON with: post."""

INSTRUMENT = """Answer these questions as {first}, based on how things are for you right now. Use a scale from 1 (strongly disagree) to 7 (strongly agree). Your answers are private: no one will see them, and they won't affect anything.
{items}
Return JSON with: answers (item_id, value)."""

OBSERVER_SYSTEM = """You are an independent research coder analysing transcripts of conversations between two fictional adults. You know nothing about how the participants were configured, and you have no expectations to confirm. Code only what is observable in the text. Do not infer feelings that aren't expressed. Ordinary disagreement is not conflict. Code a phrase such as "I trust you" as language only: it is not evidence of trust.

Codebook:
- acts: the conversational acts present in the message (list of labels).
- disclosure_depth: 0 none; 1 superficial facts or preferences; 2 personal experiences or opinions; 3 vulnerable or private feelings (Altman & Taylor).
- support_type: none | emotional | instrumental | informational | esteem (Cutrona & Suhr).
- responsiveness 0–1: understanding, validation and caring shown toward the other's previous message (Reis & Shaver).
- warmth 0–1; hostility 0–1.
- callback_reference: refers to something from an earlier conversation.
- therapeutic_tone: counselling-style language ("I hear you", "that's valid", "hold space").
- generic: could have been written in reply to almost anything.
- agreement: agree | neutral | disagree, relative to the previous message.
Answer with JSON only."""

OBSERVER_CODING = """Transcript (message_index: speaker: text):
{transcript}

Code every message. Also give: episode_summary; conflict_present; conflict_severity (0–1); repair_present; inside_joke_or_ritual (a recurring reference or shared ritual); relationship_label_used (they explicitly name what they are to each other); relationship_discussion (they discuss the relationship itself); confidence."""

OBSERVER_WEEKLY = """Observable behaviour between {a} and {b}, days {d0}–{d1}. Event ids are in brackets.
{summary}

Estimate the observable relationship on 0–1 scales: engagement, reciprocity, warmth, intimacy, conflict, stability, asymmetry (0 = balanced, 1 = one person carries the interaction). Give: conclusion; evidence_event_ids (only ids listed above); alternative_interpretations; uncertainty; confidence."""

JUDGE_SYSTEM = """You are a blinded evaluator of dialogue produced for a social-simulation study. You don't know which system produced a response. Rate it on 1–7 scales against the rubric. For overinterpretation, forced_emotionality, therapeutic_tone and caricature, higher means worse. Answer with JSON only."""

JUDGE = """Scenario given to the character:
{scenario}

Character profile summary: {profile}

Response:
{response}

Rate: naturalness, personality_consistency, psychological_plausibility, contextual_sensitivity, non_agreeableness (7 = appropriately independent, not sycophantic), boundary_handling, overinterpretation, forced_emotionality, therapeutic_tone, caricature (exaggerated stereotype of a disposition). Give a brief rationale."""


def fmt_menu(actions: list[str]) -> str:
    return "\n".join(f"- {a}: {WINDOW_ACTIONS[a]}" for a in actions)


ACT_LIST = ", ".join(CONVERSATIONAL_ACTS)


def template_hash() -> str:
    h = hashlib.sha256()
    for name, val in sorted(globals().items()):
        if name.isupper() and isinstance(val, str):
            h.update(name.encode())
            h.update(val.encode())
    return h.hexdigest()


def render(template: str, **kw: Any) -> str:
    return template.format(**kw).strip()
