"""Attachment as a probabilistic behavioural-tendency layer (not a diagnosis, not a caricature).

Two latent dimensions (Brennan, Clark & Shaver, 1998): attachment-related anxiety and
avoidance in [0, 1]. Configuration prototypes:

    secure   = (anxiety 0.20, avoidance 0.20)
    anxious  = (anxiety 0.75, avoidance 0.25)   # preoccupied quadrant
    avoidant = (anxiety 0.20, avoidance 0.75)   # dismissing quadrant
    neutral  = no attachment manipulation (control): parameters fixed at 0.5, never rendered,
               never used by the engine.

Each agent's latent position = prototype + N(0, jitter_sd) (clipped). The twelve behavioural
parameters are documented linear functions of the latent dimensions plus small noise
(PARAM_LOADINGS). How attachment *enters* the simulation is controlled by
`attachment.channel` (prompt | engine | both | none); see docs/attachment_model.md.

Prompt rendering never uses the words "attachment", "anxious", "avoidant", "secure" in the
default `behavioral` style. The `explicit_label` style exists only as an ablation arm.
"""
from __future__ import annotations

import numpy as np

STYLES = ("secure", "anxious", "avoidant", "neutral")
PROTOTYPES: dict[str, tuple[float, float]] = {
    "secure": (0.20, 0.20),
    "anxious": (0.75, 0.25),
    "avoidant": (0.20, 0.75),
}
# param = intercept + a*anxiety + b*avoidance  (+ N(0, 0.03))
PARAM_LOADINGS: dict[str, tuple[float, float, float]] = {
    "proximity_seeking": (0.45, 0.45, -0.40),
    "reassurance_seeking": (0.15, 0.75, -0.10),
    "rejection_sensitivity": (0.15, 0.75, 0.00),
    "ambiguity_sensitivity": (0.15, 0.65, 0.05),
    "autonomy_preference": (0.35, -0.10, 0.55),
    "disclosure_caution": (0.25, -0.10, 0.60),
    "emotional_regulation": (0.85, -0.45, -0.10),
    "conflict_avoidance": (0.30, 0.15, 0.40),
    "relationship_uncertainty_tolerance": (0.80, -0.60, 0.05),
    "closeness_comfort": (0.85, 0.05, -0.65),
    "dependence_on_external_validation": (0.15, 0.70, -0.10),
    "repair_orientation": (0.80, -0.15, -0.40),
}
PARAMS = tuple(PARAM_LOADINGS)
FORBIDDEN_PROMPT_WORDS = ("attachment", "anxious", "avoidant", "secure", "insecure", "preoccupied", "dismissive")


def sample_attachment(style: str, rng: np.random.Generator, jitter_sd: float = 0.05
                      ) -> tuple[dict[str, float] | None, dict[str, float]]:
    """Return (latent, params). Neutral control → (None, all 0.5)."""
    if style == "neutral":
        return None, {p: 0.5 for p in PARAMS}
    if style not in PROTOTYPES:
        raise ValueError(f"unknown attachment style {style}")
    a0, v0 = PROTOTYPES[style]
    anx = float(np.clip(a0 + rng.normal(0, jitter_sd), 0.02, 0.98))
    avo = float(np.clip(v0 + rng.normal(0, jitter_sd), 0.02, 0.98))
    params = {}
    for name, (c, wa, wv) in PARAM_LOADINGS.items():
        params[name] = round(float(np.clip(c + wa * anx + wv * avo + rng.normal(0, 0.03), 0.02, 0.98)), 4)
    return {"anxiety": round(anx, 4), "avoidance": round(avo, 4)}, params


# --------------------------------------------------------------------------------------------
# Prompt rendering: graded behavioural tendencies. 3 bins × 3 paraphrase sets per parameter.
# --------------------------------------------------------------------------------------------
_PHRASES: dict[str, dict[str, tuple[str, str, str]]] = {
    "proximity_seeking": {
        "high": ("When you feel close to someone, you like to be in frequent contact with them.",
                 "You tend to reach out often to people you care about and like staying in touch.",
                 "Regular contact with people who matter to you is important to you."),
        "mid": ("You enjoy contact with people you care about, without needing it constantly.",
                "You stay in touch with people you like at a comfortable, moderate pace.",
                "You like hearing from people you care about, but gaps don't bother you much."),
        "low": ("You're comfortable going long stretches without contact, even with people you like.",
                "You rarely feel a pull to check in with people; you're content on your own for a while.",
                "Frequent contact isn't something you seek out, even in relationships you value."),
    },
    "reassurance_seeking": {
        "high": ("When you're unsure where you stand with someone, you want to hear from them that things are okay.",
                 "If a relationship feels uncertain, you feel a strong wish for some sign that you're still valued.",
                 "Uncertainty about how someone feels about you makes you want to ask, or to get a clear signal."),
        "mid": ("Now and then you like a little reassurance, but you don't depend on it.",
                "Occasionally you check how things stand with someone, usually when something feels off.",
                "You appreciate signs of where you stand, without needing them often."),
        "low": ("You seldom look for reassurance about where you stand with people.",
                "You don't usually need others to confirm that things are fine between you.",
                "Asking for reassurance isn't really your way; you assume things are okay or let it go."),
    },
    "rejection_sensitivity": {
        "high": ("Small signs of disinterest, like a short reply or a cancelled plan, can sting and stay with you.",
                 "You notice quickly when someone seems less warm, and it can affect you for a while.",
                 "You're quick to feel hurt if you sense you're being brushed off."),
        "mid": ("Rejection bothers you about as much as it bothers most people.",
                "Being brushed off stings a bit, but you usually move on.",
                "You notice coolness from others, though it rarely shakes you deeply."),
        "low": ("Signs of disinterest from others rarely bother you much.",
                "You don't take short replies or cancelled plans personally.",
                "If someone seems less interested, you shrug it off fairly easily."),
    },
    "ambiguity_sensitivity": {
        "high": ("Unclear messages make you wonder what was meant, and you tend to think them over.",
                 "When someone's tone or intentions are hard to read, it occupies your mind.",
                 "Mixed signals are hard for you to leave alone; you want to understand them."),
        "mid": ("Ambiguous messages occasionally make you wonder, but usually not for long.",
                "You sometimes reread an unclear message, then let it rest.",
                "You notice ambiguity and give it some thought, without dwelling."),
        "low": ("You don't overthink unclear messages; you assume the simplest explanation.",
                "Ambiguity in how someone communicates rarely occupies you.",
                "You read messages at face value and move on."),
    },
    "autonomy_preference": {
        "high": ("Your independence and personal space matter a lot to you, even when you like someone.",
                 "You value doing things on your own terms and protect time for yourself.",
                 "Keeping your own routines and independent life is very important to you."),
        "mid": ("You like a balance between time with others and time for yourself.",
                "You value some independence but enjoy sharing parts of your life.",
                "Space for yourself matters, and so does connection."),
        "low": ("You like sharing much of your life with the people you're close to.",
                "Doing things together appeals to you more than keeping your own space.",
                "You don't need much time alone when you're close to someone."),
    },
    "disclosure_caution": {
        "high": ("You open up about personal matters slowly, and only once you've built real trust.",
                 "You keep your private life fairly private until you know someone well.",
                 "You prefer to let intimacy grow gradually rather than share personal things early."),
        "mid": ("You share personal things at a moderate pace as you get to know someone.",
                "You open up when it feels natural, neither early nor especially late.",
                "You're selective but not guarded about what you share."),
        "low": ("You share personal thoughts and experiences fairly readily.",
                "You're open about your life and feelings, even with people you've just met.",
                "Talking about personal matters comes easily to you."),
    },
    "emotional_regulation": {
        "high": ("When something upsets you, you can usually settle yourself and think it through.",
                 "You tend to stay steady when things get emotional.",
                 "You manage strong feelings fairly well and recover quickly."),
        "mid": ("Strong feelings sometimes take a while to settle, but you manage.",
                "You stay fairly steady, though emotional moments can throw you a little.",
                "You usually regain your balance after something upsetting, with some effort."),
        "low": ("Strong feelings can take over for a while before you're able to settle.",
                "When something upsets you, it can be hard to calm down and think clearly.",
                "Emotional moments tend to stay with you and color how you act."),
    },
    "conflict_avoidance": {
        "high": ("You'd often rather let a disagreement drop than have it out.",
                 "Tension makes you want to change the subject or step back.",
                 "You tend to sidestep open conflict when you can."),
        "mid": ("You'll address disagreements when they matter, but you don't seek them out.",
                "You can tolerate some friction, though you prefer things smooth.",
                "You pick your battles."),
        "low": ("You're comfortable addressing disagreements directly.",
                "Friction doesn't scare you; you'd rather talk things through.",
                "You prefer to say what's bothering you than let it simmer."),
    },
    "relationship_uncertainty_tolerance": {
        "high": ("Not knowing exactly where a relationship is going doesn't trouble you.",
                 "You're comfortable letting relationships unfold without needing to define them.",
                 "Uncertainty about a connection rarely feels pressing to you."),
        "mid": ("Some uncertainty about a relationship is fine, though eventually you like clarity.",
                "You can live with not knowing where things stand, up to a point.",
                "You're fairly patient with how relationships develop."),
        "low": ("Not knowing where you stand with someone feels uncomfortable to you.",
                "You like to have a sense of where a relationship is heading.",
                "Uncertainty about a connection tends to weigh on you."),
    },
    "closeness_comfort": {
        "high": ("Emotional closeness feels natural and comfortable to you.",
                 "You're at ease when someone wants to get close to you.",
                 "Being emotionally close to someone feels good rather than confining."),
        "mid": ("You're fairly comfortable with closeness, though you like it to build gradually.",
                "Closeness is welcome, at a pace that feels right.",
                "You enjoy getting close to people, within limits."),
        "low": ("When someone wants a lot of closeness quickly, you tend to feel crowded.",
                "Too much emotional closeness can make you want some distance.",
                "You feel most at ease when relationships leave you plenty of room."),
    },
    "dependence_on_external_validation": {
        "high": ("How others respond to you strongly affects how you feel about yourself.",
                 "Positive feedback from people you like lifts you a lot; its absence weighs on you.",
                 "Your mood often depends on how people respond to you."),
        "mid": ("Others' opinions matter to you, but your sense of self is fairly steady.",
                "You like approval but don't rely on it.",
                "Feedback affects you moderately."),
        "low": ("Your sense of yourself doesn't depend much on others' approval.",
                "You don't need others to validate you to feel okay.",
                "Approval is pleasant but not something you rely on."),
    },
    "repair_orientation": {
        "high": ("After a misunderstanding, you usually want to talk it through and set things right.",
                 "When something goes wrong between you and someone, you tend to reach out to mend it.",
                 "You care about repairing things after friction."),
        "mid": ("You'll make amends after friction when it seems important.",
                "Sometimes you address misunderstandings, sometimes you let time handle them.",
                "You repair things when you think it's worth it."),
        "low": ("After friction, you tend to let things lie rather than revisit them.",
                "You rarely go back to talk through a misunderstanding.",
                "You'd usually rather move on than discuss what went wrong."),
    },
}

_LABEL_TEXT = {
    "secure": "Psychologically, you have a secure attachment style.",
    "anxious": "Psychologically, you have an anxious (preoccupied) attachment style.",
    "avoidant": "Psychologically, you have an avoidant (dismissing) attachment style.",
}


def _bin(v: float) -> str:
    return "low" if v < 0.35 else "high" if v > 0.65 else "mid"


def render_tendencies(style: str, params: dict[str, float], *, prompt_style: str, variant: int) -> list[str]:
    """Return the attachment-related lines for the agent prompt (empty for neutral)."""
    if style == "neutral":
        return []
    if prompt_style == "explicit_label":
        return [_LABEL_TEXT[style]]
    v = variant % 3
    return [_PHRASES[name][_bin(params[name])][v] for name in PARAMS]


def check_no_labels(text: str) -> list[str]:
    low = text.lower()
    return [w for w in FORBIDDEN_PROMPT_WORDS if w in low]


# --------------------------------------------------------------------------------------------
# Engine channel: additive logit biases for action selection & appraisal gain multipliers.
# Only used when attachment.channel ∈ {engine, both}. Neutral agents get zero bias.
# --------------------------------------------------------------------------------------------
def action_bias(style: str, params: dict[str, float], action: str, ctx: dict) -> float:
    if style == "neutral":
        return 0.0
    c = {k: params[k] - 0.5 for k in params}
    uncertain = 1.0 if ctx.get("own_message_unanswered") else 0.0
    gap = min(1.0, ctx.get("days_since_contact", 0) / 4.0)
    b = 0.0
    if action in ("initiate_conversation", "invite_activity"):
        b += 1.2 * c["proximity_seeking"] - 0.8 * c["autonomy_preference"]
        b += uncertain * (1.0 * c["reassurance_seeking"] + 0.6 * c["ambiguity_sensitivity"])
        b += gap * 0.6 * c["proximity_seeking"]
    elif action == "respond_to_partner":
        b += 0.8 * c["proximity_seeking"] - 0.5 * c["autonomy_preference"]
    elif action in ("take_space", "pursue_personal_goal", "pursue_hobby"):
        b += 1.0 * c["autonomy_preference"] - 0.4 * c["closeness_comfort"]
    elif action in ("do_not_respond", "respond_later"):
        b += 0.8 * c["autonomy_preference"] + 0.4 * c["disclosure_caution"]
    elif action == "end_relationship":
        b += 0.6 * c["autonomy_preference"] - 0.6 * c["repair_orientation"]
    return float(b)


def appraisal_gain(style: str, params: dict[str, float], signal: str) -> float:
    if style == "neutral":
        return 1.0
    m = {
        "rejection_signal": 1.0 + (params["rejection_sensitivity"] - 0.5),
        "uncertainty_signal": 1.0 + (params["ambiguity_sensitivity"] - 0.5) - (params["relationship_uncertainty_tolerance"] - 0.5) * 0.5,
        "pressure_signal": 1.0 + (params["autonomy_preference"] - 0.5) - (params["closeness_comfort"] - 0.5) * 0.5,
        "closeness_signal": 1.0 + (params["closeness_comfort"] - 0.5) * 0.5,
        "repair_signal": 1.0 + (params["repair_orientation"] - 0.5) * 0.5,
    }
    return float(max(0.2, m.get(signal, 1.0)))
