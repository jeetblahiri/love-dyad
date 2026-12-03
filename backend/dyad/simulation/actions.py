"""Action catalogue with operational definitions.

Two levels:
* Window actions — what an agent does with a simulated time window (selected by the engine
  from LLM-rated candidates).
* Conversational acts — tags an agent attaches to its own messages (agent self-report; the
  observer independently codes messages in Channel A).
"""
from __future__ import annotations

WINDOW_ACTIONS: dict[str, str] = {
    "initiate_conversation": "Send the partner a message that opens a new exchange (not a reply to a pending message).",
    "respond_to_partner": "Reply to a pending, unanswered message from the partner now.",
    "respond_later": "Deliberately postpone replying to a pending message to a later window.",
    "do_not_respond": "Decide not to reply to a pending message (no intention to reply later).",
    "invite_activity": "Send the partner a message proposing a specific shared activity.",
    "accept_invitation": "Accept a pending activity invitation from the partner.",
    "decline_invitation": "Decline a pending activity invitation from the partner.",
    "postpone_invitation": "Ask to move a pending invitation to another time.",
    "attend_shared_activity": "Take part in a previously agreed shared activity scheduled for this window.",
    "skip_shared_activity": "Not show up for a scheduled shared activity.",
    "pursue_personal_goal": "Spend the window working toward one of the agent's own goals.",
    "pursue_hobby": "Spend the window on a hobby.",
    "socialize_with_others": "Spend time with someone from the agent's own social network (not the partner).",
    "community_participation": "Take part in the forum or a community event (public, not directed at the partner).",
    "rest": "Rest or recover.",
    "do_nothing": "Take no particular action this window.",
    "take_space": "Consciously decide to keep some distance from the partner for a while (no message sent).",
    "end_relationship": "Decide to stop being in contact with the partner (may send a final message).",
}

PARTNER_DIRECTED = {"initiate_conversation", "respond_to_partner", "invite_activity", "accept_invitation",
                    "decline_invitation", "postpone_invitation", "attend_shared_activity", "end_relationship"}
STARTS_CONVERSATION = {"initiate_conversation", "respond_to_partner", "invite_activity", "accept_invitation",
                       "decline_invitation", "postpone_invitation", "end_relationship"}
INDEPENDENT_ACTIONS = {"pursue_personal_goal", "pursue_hobby", "socialize_with_others", "community_participation",
                       "rest", "do_nothing", "take_space"}

CONVERSATIONAL_ACTS: dict[str, str] = {
    "greeting": "Opening or closing pleasantry.",
    "ask_question": "Asks the partner a question.",
    "share_thought": "Shares an opinion, idea or observation.",
    "share_experience": "Describes something that happened to the speaker.",
    "share_vulnerability": "Discloses a worry, insecurity, failure or something personally sensitive.",
    "express_appreciation": "Thanks or appreciates the partner.",
    "express_interest": "Expresses interest in the partner or what they said.",
    "express_affection": "Expresses warmth or fondness toward the partner.",
    "offer_support": "Offers emotional, practical or informational help.",
    "request_support": "Asks for help, advice or comfort.",
    "seek_reassurance": "Asks, directly or indirectly, whether things are okay between them.",
    "reassure": "Signals to the partner that things are okay between them.",
    "disagree": "States a different view.",
    "challenge": "Pushes back on or questions the partner's view.",
    "clarify": "Clarifies a misunderstanding or own meaning.",
    "apologize": "Apologizes.",
    "set_boundary": "States a limit or preference about the interaction or relationship.",
    "suggest_plan": "Suggests doing something in the future.",
    "invite_activity": "Proposes a specific shared activity.",
    "accept": "Accepts a proposal or invitation.",
    "decline": "Declines a proposal or invitation.",
    "follow_up": "Refers back to something discussed earlier or checks on a previous topic.",
    "humor": "Makes a joke or playful remark.",
    "relationship_talk": "Talks about the relationship itself (what they are, how they feel about it).",
    "express_frustration": "Expresses annoyance or frustration.",
    "withdraw": "Signals reduced engagement (e.g., 'I need to go', curt reply).",
    "end_conversation": "Ends the current exchange.",
    "end_relationship": "Signals ending contact.",
}

ACTIVITY_KINDS = ["shared_book", "film", "playlist", "game", "creative_project", "virtual_walk", "art", "debate",
                  "discussion", "celebration", "community_event"]
