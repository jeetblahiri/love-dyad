"""Versioned metric dictionary. Every computed metric must be registered here.

level: dyad (agent_id NULL) | agent (one value per agent). window: daily | run.
Ratios use explicit denominators; when the denominator is 0 the value is NULL (missing), never 0.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from dyad.versions import METRIC_VERSION


@dataclass(frozen=True)
class MetricDef:
    name: str
    category: str
    level: str
    window: str
    definition: str
    formula: str
    unit: str
    source: str
    missing_policy: str = "NULL when undefined (denominator 0 / no data)"
    limitations: str = ""
    version: str = METRIC_VERSION


_D: list[MetricDef] = []


def m(name, category, level, window, definition, formula, unit, source, limitations="", missing=None):
    _D.append(MetricDef(name, category, level, window, definition, formula, unit, source,
                        missing or "NULL when undefined (denominator 0 / no data)", limitations))


# ---- interaction ---------------------------------------------------------------------------
m("episodes", "interaction", "dyad", "both", "Conversation episodes with ≥1 message", "count(conversations, n_turns>0)", "count", "conversations")
m("messages", "interaction", "dyad", "both", "Messages exchanged", "count(messages)", "count", "messages")
m("sync_episodes", "interaction", "dyad", "both", "Episodes where both agents wrote (synchronous)", "count(conversations, synchronous)", "count", "conversations")
m("active_day", "interaction", "dyad", "daily", "Day with ≥1 message", "1[messages>0]", "binary", "messages")
m("mean_conv_length", "interaction", "dyad", "run", "Mean messages per episode", "messages/episodes", "messages", "conversations", "Length ≠ quality or closeness")
m("median_conv_length", "interaction", "dyad", "run", "Median messages per episode", "median(n_turns)", "messages", "conversations")
m("active_days", "interaction", "dyad", "run", "Days with ≥1 message", "Σ active_day", "days", "messages")
m("inactive_days", "interaction", "dyad", "run", "Days without messages (after first contact)", "D − first_contact_day + 1 − active_days", "days", "messages")
m("longest_gap_days", "interaction", "dyad", "run", "Longest run of consecutive inactive days after first contact (censored at end)", "max gap", "days", "messages")
m("first_contact_day", "interaction", "dyad", "run", "Day of the first direct message", "min(sim_day)", "day", "messages", missing="NULL if no contact (right-censored)")
m("response_latency_mean", "interaction", "agent", "run", "Mean windows from receiving a pending message to replying (as replier)", "mean(latency_windows)", "windows", "messages", "Only answered messages; see response_rate")
m("response_latency_median", "interaction", "agent", "run", "Median reply latency (as replier)", "median(latency_windows)", "windows", "messages")
m("response_rate", "interaction", "agent", "run", "Share of asynchronous messages received that were eventually answered", "answered/received_async", "proportion", "messages")
# ---- initiation & reciprocity --------------------------------------------------------------
m("initiations", "initiation", "agent", "both", "Spontaneous initiations (opening a new exchange, incl. invitations; replies excluded)", "count(conv: initiator=agent, type∈{spontaneous, first_contact, activity_invite})", "count", "conversations")
m("initiation_rate_per_active_day", "initiation", "agent", "run", "Initiations per active day", "initiations/active_days", "rate", "conversations")
m("initiation_share_A", "reciprocity", "dyad", "run", "Share of spontaneous initiations by role A", "init_A/(init_A+init_B)", "proportion", "conversations", "Role A/B orientation must be modelled")
m("initiation_asymmetry", "reciprocity", "dyad", "run", "PRIMARY H1. Imbalance of initiations", "|init_A − init_B| / (init_A + init_B)", "0–1", "conversations", "Equal counts ≠ reciprocity of content")
m("message_asymmetry", "reciprocity", "dyad", "run", "Imbalance of messages sent", "|msg_A − msg_B|/(msg_A+msg_B)", "0–1", "messages")
m("messages_sent", "interaction", "agent", "both", "Messages sent", "count", "count", "messages")
m("invitations", "reciprocity", "agent", "run", "Activity invitations proposed", "count(activities, proposer)", "count", "activities")
m("invitation_reciprocity", "reciprocity", "dyad", "run", "Balance of invitations", "min/max", "0–1", "activities")
m("disclosure_reciprocity", "reciprocity", "dyad", "run", "Balance of observer-coded disclosures (depth≥2)", "min/max", "0–1", "observer A")
m("support_reciprocity", "reciprocity", "dyad", "run", "Balance of observer-coded support offers", "min/max", "0–1", "observer A")
m("reciprocity_index", "reciprocity", "dyad", "run", "1 − mean asymmetry over initiation, messages, disclosure, support (available components)", "1 − mean(asym_k)", "0–1", "derived")
# ---- disclosure, support, personalization --------------------------------------------------
m("disclosures", "disclosure", "agent", "both", "Observer-coded messages with disclosure depth ≥ 2", "count", "count", "observer A", "Depth coded by observer, not message length")
m("mean_disclosure_depth", "disclosure", "agent", "run", "Mean observer-coded depth (0–3) of agent's messages", "mean(depth)", "0–3", "observer A")
m("disclosure_progression", "disclosure", "dyad", "run", "OLS slope of daily mean disclosure depth on day", "β(day)", "depth/day", "observer A", "Needs ≥3 days with messages")
m("support_offers", "support", "agent", "both", "Observer-coded support offers", "count(support_type≠none)", "count", "observer A")
m("support_requests", "support", "agent", "run", "Self-tagged support requests", "count(self_tag=request_support)", "count", "messages", "Agent self-report tags")
m("support_responsiveness", "support", "agent", "run", "Share of partner's support requests followed in-episode by observer-coded support from this agent", "responded/requests", "proportion", "messages+observer A")
m("callbacks", "personalization", "agent", "run", "Observer-coded references to earlier conversations", "count", "count", "observer A")
m("generic_rate", "personalization", "agent", "run", "Share of messages coded generic", "generic/messages", "proportion", "observer A")
# ---- conflict ------------------------------------------------------------------------------
m("conflict_count", "conflict", "dyad", "run", "Conflicts opened (appraisal-based, see conflict.py)", "count", "count", "conflicts", "Disagreement alone does not count")
m("conflict_rate_per_10_days", "conflict", "dyad", "run", "Conflicts per 10 days", "10·count/D", "rate", "conflicts")
m("conflict_mean_severity", "conflict", "dyad", "run", "Mean max severity", "mean", "0–1", "conflicts")
m("repair_attempts", "conflict", "dyad", "run", "Repair acts during open conflicts", "count", "count", "conflicts")
m("repair_rate", "conflict", "dyad", "run", "PRIMARY H4. Share of conflicts with ≥1 repair attempt", "with_repair/conflicts", "proportion", "conflicts")
m("repair_success_rate", "conflict", "dyad", "run", "Share of conflicts resolved after repair", "repaired/conflicts", "proportion", "conflicts")
m("unresolved_conflicts", "conflict", "dyad", "run", "Conflicts ending unresolved or open", "count", "count", "conflicts")
m("conflict_mean_duration_days", "conflict", "dyad", "run", "Mean days from opening to resolution (resolved only)", "mean", "days", "conflicts")
# ---- autonomy ------------------------------------------------------------------------------
m("independent_actions", "autonomy", "agent", "both", "Independent window actions (goal, hobby, others, community, rest, nothing, space)", "count", "count", "events")
m("partner_directed_share", "autonomy", "agent", "run", "Share of the agent's decisions that were partner-directed", "partner_directed/decisions", "proportion", "decision_logs")
m("goal_progress_total", "autonomy", "agent", "run", "Summed goal progress", "Σ progress", "units", "runtime")
m("socialize_others", "autonomy", "agent", "run", "Windows spent with own social network", "count", "count", "events")
m("take_space_count", "autonomy", "agent", "run", "Times the agent chose to take space", "count", "count", "events")
# ---- activities ----------------------------------------------------------------------------
m("activities_proposed", "activities", "dyad", "run", "Activities proposed", "count", "count", "activities")
m("activities_completed", "activities", "dyad", "run", "Activities completed", "count", "count", "activities")
m("activity_acceptance_rate", "activities", "dyad", "run", "Accepted (incl. completed/missed) / responded", "acc/(acc+declined+postponed)", "proportion", "activities")
# ---- trajectory ----------------------------------------------------------------------------
m("early_engagement", "trajectory", "dyad", "run", "Messages/day in first third", "mean", "msg/day", "daily")
m("mid_engagement", "trajectory", "dyad", "run", "Messages/day in middle third", "mean", "msg/day", "daily")
m("late_engagement", "trajectory", "dyad", "run", "Messages/day in last third", "mean", "msg/day", "daily")
m("engagement_slope", "trajectory", "dyad", "run", "OLS slope of daily messages on day", "β", "msg/day²", "daily")
m("engagement_volatility", "trajectory", "dyad", "run", "Coefficient of variation of daily messages", "sd/mean", "ratio", "daily")
m("engagement_autocorr_lag1", "trajectory", "dyad", "run", "Lag-1 autocorrelation of daily messages", "acf(1)", "r", "daily")
m("change_points", "trajectory", "dyad", "run", "Mean-shift change points in daily messages (binary segmentation, min seg 4, penalty 2σ²logn)", "count", "count", "daily")
# ---- relationship (engine-subjective & self-report) ---------------------------------------
for dim in ("trust", "intimacy", "affection", "comfort", "uncertainty", "satisfaction", "commitment", "perceived_closeness", "interest"):
    m(f"rel_{dim}_final", "relationship", "agent", "run", f"Engine-subjective {dim} at end of run (process variable)", "last value", "0–1", "relationship_states(engine_subjective)", "Engine-computed; not an outcome measure")
m("closeness_divergence_final", "relationship", "dyad", "run", "|perceived_closeness_A − perceived_closeness_B| at end (engine)", "abs diff", "0–1", "relationship_states")
m("subjective_divergence_mean", "relationship", "dyad", "run", "Mean over days and dims of |A−B| engine-subjective relationship", "mean abs diff", "0–1", "relationship_states")
for inst, dims in (("partner_attachment", ("anxiety", "avoidance")),
                   ("relationship_evaluation", ("closeness", "satisfaction", "commitment", "trust", "uncertainty", "importance", "conflict", "affection")),
                   ("general_attachment", ("anxiety", "avoidance"))):
    for d in dims:
        for when in ("first", "final"):
            m(f"sr_{inst}_{d}_{when}", "self_report", "agent", "run", f"Self-report {inst}.{d} ({when} administration), 1–7", "mean of items (reverse-keyed)", "1–7", "instrument_responses", "Author-written unvalidated items by default; non-reactive")
m("sr_closeness_divergence_final", "self_report", "dyad", "run", "PRIMARY H5. |IOS_A − IOS_B| at final administration", "abs diff", "1–7 scale points", "instrument_responses")
# ---- separation probe ----------------------------------------------------------------------
m("reunion_latency_windows", "probe", "dyad", "run", "PRIMARY H2. Windows from end of separation to first message (either direction)", "first_msg_abs − reunion_abs", "windows", "messages", missing="NULL if probe disabled; censored at run end (=max) if no reunion")
m("reunion_initiated_by_target", "probe", "dyad", "run", "1 if the separated agent sent the first post-reunion message", "binary", "binary", "messages")
m("separation_notice_given", "probe", "dyad", "run", "1 if the separated agent messaged the partner between notice and departure", "binary", "binary", "messages")
m("messages_to_absent_partner", "probe", "dyad", "run", "Messages the non-separated agent sent during the separation", "count", "count", "messages")
# ---- quality flags & convergence ------------------------------------------------------------
m("question_rate", "quality", "agent", "run", "Share of messages containing a question", "q/messages", "proportion", "messages", "Tracked, never optimized")
m("ends_with_question_rate", "quality", "agent", "run", "Share of messages ending with a question", "proportion", "proportion", "messages")
m("therapeutic_marker_rate", "quality", "agent", "run", "Share of messages with therapy-speak markers (lexicon)", "proportion", "proportion", "messages")
m("affection_marker_rate", "quality", "agent", "run", "Share of messages with strong affection markers (lexicon)", "proportion", "proportion", "messages")
m("mean_message_length", "quality", "agent", "run", "Mean characters per message", "mean(len)", "chars", "messages")
m("distinct2", "quality", "agent", "run", "Distinct bigram ratio (lexical diversity)", "|unique bigrams|/|bigrams|", "0–1", "messages")
m("repetition_rate", "quality", "agent", "run", "Share of exact-duplicate (normalized) messages", "dups/messages", "proportion", "messages")
m("agreement_rate", "quality", "agent", "run", "Observer agree/(agree+disagree)", "proportion", "proportion", "observer A", "Sycophancy indicator")
m("lsm", "convergence", "dyad", "run", "Language style matching over the run", "Ireland & Pennebaker 2010", "0–1", "messages")
m("lsm_early", "convergence", "dyad", "run", "LSM in first half", "LSM", "0–1", "messages")
m("lsm_late", "convergence", "dyad", "run", "LSM in second half", "LSM", "0–1", "messages")
# ---- operations ----------------------------------------------------------------------------
m("missing_decision_rate", "operations", "agent", "run", "Share of decisions with missing/invalid LLM output", "missing/decisions", "proportion", "decision_logs")
m("llm_failures", "operations", "dyad", "run", "Failed LLM calls (all attempts)", "count", "count", "llm_calls")
m("cost_usd", "operations", "dyad", "run", "LLM cost for the run", "Σ cost", "USD", "llm_calls")
# ---- daily state snapshots (agent-level) ----------------------------------------------------
for v in ("mood", "stress", "social_energy", "uncertainty", "frustration", "reassurance_need", "interaction_motivation"):
    m(f"state_{v}", "state", "agent", "daily", f"Engine state {v} at day end (process variable)", "snapshot", "0–1", "agent_states")
for dim in ("trust", "intimacy", "affection", "perceived_closeness", "uncertainty", "interest", "satisfaction"):
    m(f"rel_{dim}", "relationship", "agent", "daily", f"Engine-subjective {dim} at day end", "snapshot", "0–1", "relationship_states")

METRICS: dict[str, MetricDef] = {d.name: d for d in _D}


def metric_dictionary() -> list[dict]:
    return [asdict(d) for d in _D]
