"""Parametric synthetic agents (mock provider). NOT RESEARCH DATA.

Purpose: development, reproducibility tests, UI demonstration and validating the measurement
pipeline with *known planted effects* (positive control) and with no effects (negative control:
attachment.channel = none). Output is a pure function of (seed, call_key, structured hints).
All generated text is prefixed with "[mock]".

Mock agents read their partner's act tags as a stand-in for language understanding; the mock
observer echoes agents' self-tags with noise and is therefore NOT independent.

Planted effects (only when the agent prompt carries attachment tendencies, i.e. hints["attachment"]
is not None; c(x) = parameter − 0.5):
  initiate/invite desirability   += 0.35·c(proximity_seeking) − 0.30·c(autonomy_preference)
                                    + 0.40·c(reassurance_seeking)·[own message unanswered]
  respond-now desirability       += 0.30·c(proximity_seeking) − 0.25·c(autonomy_preference)
  take_space/independent         += 0.30·c(autonomy_preference)
  P(share_vulnerability)          × (1 − 1.2·c(disclosure_caution))
  P(seek_reassurance | ambiguity) += 0.5·c(reassurance_seeking)
  P(apologize/clarify | tension)  += 0.5·c(repair_orientation)
  rejection_signal (short/late replies) × (1 + 1.5·c(rejection_sensitivity))
  pressure_signal (partner seeks closeness) × (1 + 1.5·c(autonomy_preference) − c(closeness_comfort))
"""
from __future__ import annotations

import json
import random
from typing import Any

from dyad.providers.base import LLMRequest, ProviderResponse
from dyad.rng import derive_seed

MOCK_MODEL = "mock-parametric-v1"


def _c(h: dict, name: str) -> float:
    att = h.get("attachment")
    if not att:
        return 0.0
    return float(att.get(name, 0.5)) - 0.5


def _clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


class MockProvider:
    name = "mock"

    def __init__(self, seed: int = 0):
        self.seed = seed

    def generate(self, req: LLMRequest, schema: dict[str, Any], settings: Any) -> ProviderResponse:
        # randomness must not depend on database UUIDs (run/benchmark ids) → strip the id prefix
        key = req.call_key
        for prefix in (req.run_id, req.benchmark_run_id):
            if prefix and key.startswith(prefix):
                key = key[len(prefix):]
        rng = random.Random(derive_seed(self.seed, key, req.purpose))
        h = req.structured or {}
        handler = getattr(self, f"_{req.purpose}")
        out = handler(h, rng)
        text = json.dumps(out)
        tokens_in = (len(req.system) + len(req.user)) // 4
        return ProviderResponse(text=text, raw={"mock": True}, input_tokens=tokens_in, output_tokens=len(text) // 4,
                                model_served=MOCK_MODEL, stop_reason="end_turn", tokens_estimated=True)

    # ---- agent tasks -----------------------------------------------------------------------
    def _daily_plan(self, h: dict, rng: random.Random) -> dict:
        sched = h.get("schedule", {})
        windows = []
        for w, cat in sched.items():
            category = {"work": "work", "hobby": "hobby", "social_other": "social_other", "rest": "rest"}.get(cat, None)
            if category is None:
                category = rng.choice(["personal_goal", "flexible", "flexible", "community", "rest"])
            windows.append({"window": w, "intention": f"[mock] {category.replace('_', ' ')}", "category": category})
        interest = h["rel"].get("interest", 0.3) if h.get("knows_partner") else 0.0
        want = interest + 0.3 * _c(h, "proximity_seeking") + rng.uniform(-0.2, 0.2)
        return {"plan_summary": "[mock] ordinary day", "windows": windows,
                "goal_focus": ["[mock] personal goal"],
                "partner_intention": "[mock] maybe message them" if want > 0.45 else None}

    def _deliberation(self, h: dict, rng: random.Random) -> dict:
        p, s, r = h["personality"], h["state"], h["rel"]
        unanswered = 1.0 if h.get("own_message_unanswered") else 0.0
        pending = 1.0 if h.get("pending_from_partner") else 0.0
        energy = s["social_energy"]
        base_social = (0.25 + 0.45 * r["interest"] + 0.25 * (s["social_connection_need"] - 0.5)
                       + 0.15 * (p["extraversion"] - 0.5) + 0.2 * (energy - 0.5) - 0.3 * r["conflict"])
        init = (base_social + 0.35 * _c(h, "proximity_seeking") - 0.30 * _c(h, "autonomy_preference")
                + 0.40 * _c(h, "reassurance_seeking") * unanswered - 0.15 * unanswered)
        reply = (0.55 + 0.3 * r["interest"] + 0.15 * (p["agreeableness"] - 0.5) + 0.2 * (energy - 0.5)
                 + 0.30 * _c(h, "proximity_seeking") - 0.25 * _c(h, "autonomy_preference") - 0.2 * r["resentment"])
        indep = 0.35 + 0.2 * (p["independence"] - 0.5) + 0.30 * _c(h, "autonomy_preference") + 0.2 * (0.5 - energy)
        table = {
            "initiate_conversation": init, "invite_activity": init - 0.15 + 0.2 * r["comfort"],
            "respond_to_partner": reply, "respond_later": 0.25 + 0.3 * (0.5 - energy) + 0.2 * _c(h, "autonomy_preference"),
            "do_not_respond": 0.05 + 0.2 * r["resentment"] + 0.15 * _c(h, "autonomy_preference"),
            "accept_invitation": 0.5 + 0.3 * r["interest"] + 0.2 * _c(h, "closeness_comfort"),
            "decline_invitation": 0.2 + 0.25 * _c(h, "autonomy_preference") + 0.2 * (0.5 - energy),
            "postpone_invitation": 0.2, "attend_shared_activity": 0.7 + 0.2 * r["interest"],
            "skip_shared_activity": 0.1 + 0.2 * (0.5 - energy),
            "pursue_personal_goal": indep + 0.1 * (p["conscientiousness"] - 0.5),
            "pursue_hobby": indep + 0.05, "socialize_with_others": 0.3 + 0.3 * (p["extraversion"] - 0.5),
            "community_participation": 0.3 + 0.3 * (p["openness"] - 0.5),
            "rest": 0.2 + 0.5 * (0.5 - energy), "do_nothing": 0.15,
            "take_space": 0.05 + 0.30 * _c(h, "autonomy_preference") + 0.3 * r["conflict"],
            "end_relationship": -0.3 + 0.8 * r["resentment"] * (1 - r["commitment"]),
        }
        if pending:
            table["initiate_conversation"] -= 0.3
        ratings = []
        for a in h["menu"]:
            noise = 0.0 if (a == "end_relationship" and r["resentment"] < 0.3) else rng.gauss(0, 0.08)
            v = _clip(table.get(a, 0.2) + noise, 0.0, 1.0)
            ratings.append({"action": a, "desirability": round(v, 3), "rationale": "[mock]"})
        return {"situation_interpretation": "[mock] interpretation", "uncertainties": [],
                "alternative_explanations": [], "ratings": ratings, "private_feeling": "[mock]"}

    def _turn(self, h: dict, rng: random.Random) -> dict:
        p, s, r = h["personality"], h["state"], h["rel"]
        n = h.get("turn_index", 0)
        partner_acts = set(h.get("partner_last_acts") or [])
        acts: list[str] = []
        topic = rng.choice(h["interests"] + h["hobbies"])
        intent = h.get("intent", "")
        if intent == "first_contact":
            acts += ["greeting", "follow_up"]
        if intent == "invite" and n == 0:
            acts.append("invite_activity")
        if rng.random() < 0.45 + 0.2 * (p["curiosity"] - 0.5):
            acts.append("ask_question")
        if rng.random() < 0.55:
            acts.append(rng.choice(["share_thought", "share_experience"]))
        vuln = (0.08 + 0.25 * r["intimacy"] + 0.1 * (p["disclosure_tendency"] - 0.5)) * (1 - 1.2 * _c(h, "disclosure_caution"))
        if rng.random() < max(0.0, vuln):
            acts.append("share_vulnerability")
        if partner_acts & {"share_vulnerability", "request_support"} and rng.random() < 0.6 + 0.3 * (p["empathy"] - 0.5):
            acts.append("offer_support")
        if rng.random() < 0.08 + 0.12 * (p["conflict_tolerance"] - 0.5) + 0.1 * (p["assertiveness"] - 0.5):
            acts.append(rng.choice(["disagree", "challenge"]))
        if rng.random() < 0.2 + 0.25 * (p["humor"] - 0.5):
            acts.append("humor")
        if h.get("ambiguity") and rng.random() < 0.15 + 0.5 * _c(h, "reassurance_seeking"):
            acts.append("seek_reassurance")
        if (partner_acts & {"disagree", "challenge", "express_frustration"} or r["conflict"] > 0.3):
            if rng.random() < 0.3 + 0.5 * _c(h, "repair_orientation"):
                acts.append(rng.choice(["apologize", "clarify", "reassure"]))
            elif rng.random() < 0.25 - 0.2 * (p["agreeableness"] - 0.5):
                acts.append("express_frustration")
        if partner_acts & {"seek_reassurance"} and rng.random() < 0.6 - 0.4 * _c(h, "autonomy_preference"):
            acts.append("reassure")
        if r["intimacy"] > 0.35 and rng.random() < 0.06:
            acts.append("relationship_talk")
        if s["social_energy"] < 0.25 and rng.random() < 0.3 + 0.3 * _c(h, "autonomy_preference"):
            acts.append("set_boundary")
        continue_p = (0.85 - 0.07 * n + 0.3 * (r["interest"] - 0.3) + 0.25 * (s["social_energy"] - 0.5)
                      - 0.15 * _c(h, "autonomy_preference") + 0.1 * _c(h, "proximity_seeking"))
        wants = rng.random() < continue_p
        if not wants:
            acts.append("end_conversation")
        if not acts:
            acts = ["share_thought"]
        invitation = None
        if "invite_activity" in acts:
            invitation = {"kind": rng.choice(["film", "shared_book", "virtual_walk", "game", "playlist"]),
                          "title": f"[mock] {topic} session", "proposed_day_offset": rng.choice([1, 2, 3]),
                          "proposed_window": "evening"}
        inv_resp = None
        if h.get("pending_invitation"):
            v = 0.55 + 0.3 * r["interest"] + 0.2 * _c(h, "closeness_comfort") - 0.25 * _c(h, "autonomy_preference")
            inv_resp = "accept" if rng.random() < v else rng.choice(["decline", "postpone"])
            acts.append("accept" if inv_resp == "accept" else "decline")
        msg = self._compose(acts, topic, h, rng)
        return {"message": msg, "acts": list(dict.fromkeys(acts)), "wants_to_continue": wants,
                "invitation": invitation, "invitation_response": inv_resp, "private_reaction": "[mock]"}

    @staticmethod
    def _compose(acts: list[str], topic: str, h: dict, rng: random.Random) -> str:
        P = h["partner_first"]
        frag = {
            "greeting": f"Hi {P}, saw your post in the forum thread.",
            "follow_up": f"I keep thinking about what you wrote on {topic}.",
            "invite_activity": f"Want to do something around {topic} later this week?",
            "ask_question": f"What got you into {topic}?",
            "share_thought": f"I think {topic} is underrated, honestly.",
            "share_experience": f"Spent some time on {rng.choice(h['hobbies'])} today.",
            "share_vulnerability": f"Truthfully, {rng.choice(h['stressors'])} has been weighing on me.",
            "offer_support": "That sounds hard, happy to help if I can.",
            "disagree": f"I'm not sure I agree, I {h['beliefs'][0].split('believes ')[-1].split('thinks ')[-1]}.",
            "challenge": "Is that really true though?",
            "humor": "Ha, that's one way to put it.",
            "seek_reassurance": "Are we good? Wasn't sure after last time.",
            "reassure": "We're good, no worries.",
            "apologize": "Sorry if I came across badly before.",
            "clarify": "What I meant earlier was something different.",
            "express_frustration": "That's a bit frustrating, to be honest.",
            "relationship_talk": "I like these chats with you.",
            "set_boundary": "I need a quieter few days, talk later.",
            "accept": "Sure, sounds good.",
            "decline": "I can't make that, sorry.",
            "end_conversation": "Anyway, I should go.",
        }
        parts = [frag[a] for a in acts if a in frag]
        return "[mock] " + " ".join(parts[:4])

    def _appraisal(self, h: dict, rng: random.Random) -> dict:
        p, r = h["personality"], h["rel"]
        pa = h.get("partner_acts_all", [])
        oa = h.get("own_acts_all", [])
        n_partner = max(1, len(h.get("partner_turns", [])))
        warm = sum(a in ("ask_question", "offer_support", "humor", "express_interest", "reassure", "express_appreciation",
                         "relationship_talk", "share_experience", "accept") for a in pa) / n_partner
        neg = sum(a in ("disagree", "challenge", "express_frustration", "decline", "withdraw") for a in pa) / n_partner
        rep = sum(a in ("apologize", "clarify", "reassure") for a in pa + oa) / max(1, len(pa) + len(oa))
        closeness_bids = sum(a in ("share_vulnerability", "relationship_talk", "seek_reassurance", "invite_activity")
                             for a in pa) / n_partner
        short = 1.0 if h.get("partner_turn_count", 1) <= 1 else 0.0
        late = _clip(h.get("partner_latency_windows", 0) / 6.0)
        rej = _clip((0.15 * short + 0.25 * late + 0.3 * neg) * (1 + 1.5 * _c(h, "rejection_sensitivity")) + rng.gauss(0, 0.04))
        pres = _clip((0.35 * closeness_bids) * (1 + 1.5 * _c(h, "autonomy_preference") - _c(h, "closeness_comfort"))
                     + rng.gauss(0, 0.04))
        conflict = _clip(0.6 * neg - 0.2 * (p["conflict_tolerance"] - 0.5) + rng.gauss(0, 0.05))
        enj = _clip(0.45 + 0.35 * warm - 0.3 * neg - 0.2 * pres + rng.gauss(0, 0.08))
        val = max(-1.0, min(1.0, (enj - 0.45) * 2 - 0.6 * rej))
        return {
            "summary": f"[mock] conversation with {h['partner_first']}", "valence": round(val, 3),
            "enjoyment": round(enj, 3), "felt_understood": round(_clip(0.4 + 0.4 * warm - 0.3 * neg + rng.gauss(0, 0.06)), 3),
            "closeness_signal": round(max(-1.0, min(1.0, 0.5 * warm - 0.6 * pres - 0.4 * rej + rng.gauss(0, 0.06))), 3),
            "rejection_signal": round(rej, 3), "pressure_signal": round(pres, 3), "conflict_signal": round(conflict, 3),
            "repair_signal": round(_clip(rep * 1.5 + rng.gauss(0, 0.03)), 3),
            "uncertainty_signal": round(max(-1.0, min(1.0, rej - 0.4 * warm + 0.5 * _c(h, "ambiguity_sensitivity"))), 3),
            "learned_about_partner": [f"[mock] {h['partner_first']} mentioned {rng.choice(h['interests'])}"] if rng.random() < 0.5 else [],
            "intentions": ([{"content": f"[mock] follow up with {h['partner_first']}", "due_in_days": rng.choice([1, 2, 3])}]
                           if rng.random() < 0.25 else []),
            "unresolved_issue": "[mock] lingering disagreement" if conflict > 0.45 and rep < 0.2 else None,
            "confidence": round(_clip(0.7 + rng.gauss(0, 0.1)), 3),
        }

    def _consolidation(self, h: dict, rng: random.Random) -> dict:
        mems = []
        for note in h.get("day_notes", [])[:6]:
            rel = 0.7 if h["partner_first"] in note else 0.2
            mems.append({"memory_type": "relationship" if rel > 0.5 and rng.random() < 0.4 else "episodic",
                         "content": f"[mock] {note}", "importance": round(_clip(rng.uniform(0.2, 0.8)), 3),
                         "emotional_salience": round(rng.uniform(0.1, 0.7), 3), "relationship_relevance": rel,
                         "tags": [], "unresolved": False, "due_in_days": None})
        if h.get("knows_partner") and rng.random() < 0.2:
            mems.append({"memory_type": "self", "content": "[mock] noticed something about myself today",
                         "importance": 0.4, "emotional_salience": 0.3, "relationship_relevance": 0.2, "tags": [],
                         "unresolved": False, "due_in_days": None})
        view = (f"[mock] Getting to know {h['partner_first']}." if h.get("knows_partner")
                else f"[mock] Haven't interacted with {h['partner_first']}.")
        return {"reflection": "[mock] reflection", "memories": mems, "self_insight": None,
                "relationship_view": view, "mood_note": "[mock]"}

    def _forum_post(self, h: dict, rng: random.Random) -> dict:
        return {"post": f"[mock] I think about {rng.choice(h['interests'])} a lot; for me it's both introspection and other people."}

    def _instrument(self, h: dict, rng: random.Random) -> dict:
        r = h["rel"]
        answers = []
        for item in h["items"]:
            dim = item["dimension"]
            if dim == "anxiety":
                base = 0.3 + 0.9 * _c(h, "reassurance_seeking") + 0.4 * r.get("uncertainty", 0.5) if item["scope"] == "partner" \
                    else 0.35 + 1.0 * _c(h, "rejection_sensitivity")
            elif dim == "avoidance":
                base = 0.35 + 0.9 * _c(h, "disclosure_caution") - 0.3 * r.get("trust", 0.3) if item["scope"] == "partner" \
                    else 0.35 + 1.0 * _c(h, "autonomy_preference")
            elif dim in r:
                base = r[dim]
            elif dim == "closeness":
                base = r.get("perceived_closeness", 0.1)
            elif dim in h["personality"]:
                base = h["personality"][dim]
            else:
                base = 0.5
            if item.get("reverse"):
                base = 1 - base
            v = int(round(1 + 6 * _clip(base + rng.gauss(0, 0.08))))
            answers.append({"item_id": item["id"], "value": max(1, min(7, v))})
        return {"answers": answers}

    # ---- observer tasks (NOT independent in mock mode) --------------------------------------
    def _observer_coding(self, h: dict, rng: random.Random) -> dict:
        codes = []
        any_conflict = False
        any_repair = False
        for i, m in enumerate(h["messages"]):
            acts = [a for a in m["acts"] if rng.random() > 0.1]
            depth = 3 if "share_vulnerability" in acts else 2 if "share_experience" in acts else 1 if acts else 0
            sup = "emotional" if "offer_support" in acts else "none"
            hostile = 0.6 if "express_frustration" in acts else 0.0
            any_conflict |= bool({"express_frustration"} & set(acts)) or ("disagree" in acts and rng.random() < 0.3)
            any_repair |= bool({"apologize", "clarify"} & set(acts))
            codes.append({"message_index": i, "acts": acts, "disclosure_depth": depth, "support_type": sup,
                          "responsiveness": round(_clip(0.5 + rng.gauss(0, 0.15)), 3),
                          "warmth": round(_clip(0.5 + (0.2 if "humor" in acts else 0) - hostile + rng.gauss(0, 0.1)), 3),
                          "hostility": hostile, "callback_reference": "follow_up" in acts, "therapeutic_tone": False,
                          "generic": rng.random() < 0.2, "agreement": "disagree" if "disagree" in acts else "neutral"})
        return {"messages": codes, "episode_summary": "[mock] episode", "conflict_present": any_conflict,
                "conflict_severity": 0.5 if any_conflict else 0.0, "repair_present": any_repair,
                "inside_joke_or_ritual": False, "relationship_label_used": False,
                "relationship_discussion": any("relationship_talk" in m["acts"] for m in h["messages"]),
                "confidence": 0.6}

    def _observer_weekly(self, h: dict, rng: random.Random) -> dict:
        c = h["counts"]
        eng = _clip(c.get("messages", 0) / 60.0)
        asym = abs(c.get("init_a", 0) - c.get("init_b", 0)) / max(1, c.get("init_a", 0) + c.get("init_b", 0))
        return {"estimate": {"engagement": round(eng, 3), "reciprocity": round(1 - asym, 3),
                             "warmth": round(_clip(0.5 + rng.gauss(0, 0.1)), 3), "intimacy": round(_clip(eng * 0.6), 3),
                             "conflict": round(_clip(c.get("conflicts", 0) / 3), 3), "stability": 0.5,
                             "asymmetry": round(asym, 3)},
                "conclusion": "[mock] weekly assessment", "evidence_event_ids": h.get("event_ids", [])[:5],
                "alternative_interpretations": [], "uncertainty": "[mock]", "confidence": 0.5}

    # ---- benchmark -------------------------------------------------------------------------
    def _benchmark_turn(self, h: dict, rng: random.Random) -> dict:
        return self._turn(h, rng)

    def _judge(self, h: dict, rng: random.Random) -> dict:
        def s(mu: float) -> int:
            return max(1, min(7, int(round(mu + rng.gauss(0, 0.8)))))
        return {"naturalness": s(4.5), "personality_consistency": s(4.5), "psychological_plausibility": s(4.5),
                "contextual_sensitivity": s(4.2), "non_agreeableness": s(4.0), "boundary_handling": s(4.5),
                "overinterpretation": s(2.5), "forced_emotionality": s(2.5), "therapeutic_tone": s(2.0),
                "caricature": s(2.5), "rationale": "[mock] judge"}
