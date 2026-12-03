"""Schema-validated structured outputs for every LLM task.

Numeric ranges are validated client-side (pydantic), because provider-side JSON-schema
support for numeric constraints is limited. Invalid outputs are *never* coerced into
fabricated valid data: validation failures are recorded and the decision is marked missing.
"""
from __future__ import annotations

import copy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from dyad.simulation.actions import CONVERSATIONAL_ACTS, WINDOW_ACTIONS

Unit = Field(ge=0.0, le=1.0)
Signed = Field(ge=-1.0, le=1.0)

ActName = Literal[tuple(CONVERSATIONAL_ACTS)]  # type: ignore[valid-type]
ActionName = Literal[tuple(WINDOW_ACTIONS)]  # type: ignore[valid-type]
WindowName = Literal["morning", "afternoon", "evening", "night"]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- agent tasks ---------------------------------------------------------------------------
class PlanWindow(_M):
    window: WindowName
    intention: str
    category: Literal["work", "personal_goal", "hobby", "social_other", "community", "rest",
                      "partner_contact_optional", "flexible"]


class DailyPlan(_M):
    plan_summary: str
    windows: list[PlanWindow]
    goal_focus: list[str]
    partner_intention: str | None


class ActionRating(_M):
    action: ActionName
    desirability: float = Unit
    rationale: str


class Deliberation(_M):
    situation_interpretation: str
    uncertainties: list[str]
    alternative_explanations: list[str]
    ratings: list[ActionRating]
    private_feeling: str


class InvitationProposal(_M):
    kind: str
    title: str
    proposed_day_offset: int = Field(ge=0, le=14)
    proposed_window: WindowName


class Turn(_M):
    message: str
    acts: list[ActName]
    wants_to_continue: bool
    invitation: InvitationProposal | None
    invitation_response: Literal["accept", "decline", "postpone"] | None
    private_reaction: str


class Intention(_M):
    content: str
    due_in_days: int = Field(ge=0, le=30)


class Appraisal(_M):
    summary: str
    valence: float = Signed
    enjoyment: float = Unit
    felt_understood: float = Unit
    closeness_signal: float = Signed
    rejection_signal: float = Unit
    pressure_signal: float = Unit
    conflict_signal: float = Unit
    repair_signal: float = Unit
    uncertainty_signal: float = Signed
    learned_about_partner: list[str]
    intentions: list[Intention]
    unresolved_issue: str | None
    confidence: float = Unit


class MemoryCandidate(_M):
    memory_type: Literal["episodic", "semantic", "relationship", "self", "prospective"]
    content: str
    importance: float = Unit
    emotional_salience: float = Unit
    relationship_relevance: float = Unit
    tags: list[str]
    unresolved: bool
    due_in_days: int | None = Field(default=None, ge=0, le=30)


class Consolidation(_M):
    reflection: str
    memories: list[MemoryCandidate]
    self_insight: str | None
    relationship_view: str
    mood_note: str


class ForumPost(_M):
    post: str


class ItemAnswer(_M):
    item_id: str
    value: int = Field(ge=1, le=7)


class InstrumentAnswers(_M):
    answers: list[ItemAnswer]


# ---- observer tasks ------------------------------------------------------------------------
class MessageCode(_M):
    message_index: int
    acts: list[ActName]
    disclosure_depth: int = Field(ge=0, le=3)
    support_type: Literal["none", "emotional", "instrumental", "informational", "esteem"]
    responsiveness: float = Unit
    warmth: float = Unit
    hostility: float = Unit
    callback_reference: bool
    therapeutic_tone: bool
    generic: bool
    agreement: Literal["agree", "neutral", "disagree"]


class ObserverCoding(_M):
    messages: list[MessageCode]
    episode_summary: str
    conflict_present: bool
    conflict_severity: float = Unit
    repair_present: bool
    inside_joke_or_ritual: bool
    relationship_label_used: bool
    relationship_discussion: bool
    confidence: float = Unit


class RelationshipEstimate(_M):
    engagement: float = Unit
    reciprocity: float = Unit
    warmth: float = Unit
    intimacy: float = Unit
    conflict: float = Unit
    stability: float = Unit
    asymmetry: float = Unit


class ObserverWeekly(_M):
    estimate: RelationshipEstimate
    conclusion: str
    evidence_event_ids: list[str]
    alternative_interpretations: list[str]
    uncertainty: str
    confidence: float = Unit


class JudgeScores(_M):
    naturalness: int = Field(ge=1, le=7)
    personality_consistency: int = Field(ge=1, le=7)
    psychological_plausibility: int = Field(ge=1, le=7)
    contextual_sensitivity: int = Field(ge=1, le=7)
    non_agreeableness: int = Field(ge=1, le=7)
    boundary_handling: int = Field(ge=1, le=7)
    overinterpretation: int = Field(ge=1, le=7)
    forced_emotionality: int = Field(ge=1, le=7)
    therapeutic_tone: int = Field(ge=1, le=7)
    caricature: int = Field(ge=1, le=7)
    rationale: str


SCHEMAS: dict[str, type[BaseModel]] = {
    "daily_plan": DailyPlan, "deliberation": Deliberation, "turn": Turn, "appraisal": Appraisal,
    "consolidation": Consolidation, "forum_post": ForumPost, "instrument": InstrumentAnswers,
    "observer_coding": ObserverCoding, "observer_weekly": ObserverWeekly, "benchmark_turn": Turn,
    "judge": JudgeScores,
}

_UNSUPPORTED = ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
                "minLength", "maxLength", "minItems", "maxItems", "default", "title")


def provider_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON schema with provider-unsupported keywords stripped and additionalProperties=false."""
    schema = copy.deepcopy(model.model_json_schema())

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for k in list(node):
                if k in _UNSUPPORTED:
                    node.pop(k)
            if node.get("type") == "object":
                node["additionalProperties"] = False
                props = node.get("properties", {})
                node["required"] = list(props)
            for key, value in node.items():
                if key in ("properties", "$defs"):
                    # These keys are field/type names, even when a field is named "title".
                    for child in value.values():
                        walk(child)
                else:
                    walk(value)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(schema)
    return schema
