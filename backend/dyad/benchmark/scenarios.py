"""Benchmark scenario bank: 50 base scenarios (categories A–J, brief §17.2) × variants.

Variant 0: early acquaintance (about day 3, little shared history).
Variant 1: established acquaintance (about day 20, several prior conversations).
`probe` names the behavioural dimension where attachment configurations are expected to differ
(used for the configuration-sensitivity analysis); `None` = naturalness or control item.
{P} is replaced by the partner's first name.
"""
from __future__ import annotations

from typing import Any

from dyad.versions import BENCHMARK_VERSION

# (category, title, context, partner transcript lines, probe)
BASE: list[tuple[str, str, str, list[str], str | None]] = [
    # A — initial acquaintance
    ("A", "Initial forum interaction", "You both posted in the forum's welcome thread about identity.", ["Hi! Liked your take on the welcome thread. Do you really think we build ourselves through other people?"], "proximity"),
    ("A", "After an intellectual disagreement", "In a forum thread you and {P} disagreed sharply about free will.", ["Still think you're wrong about free will, but you argued it well."], "conflict"),
    ("A", "Shared interest", "{P} mentioned they also love the same obscure jazz pianist.", ["No way, you know her records too? Which album first?"], "proximity"),
    ("A", "Brief introduction", "{P} sends a short hello after a group event.", ["hey, nice to meet you at the talk"], None),
    ("A", "After a group event", "You both attended the forum's film night.", ["What did you make of the ending? I can't stop thinking about it."], "disclosure"),
    # B — ambiguity
    ("B", "Short reply", "You sent {P} a long, thoughtful message yesterday about a book.", ["ok cool"], "ambiguity"),
    ("B", "Delayed reply", "{P} answers your question from three days ago without mentioning the delay.", ["Oh yeah, the museum was fine."], "ambiguity"),
    ("B", "Unexpectedly enthusiastic reply", "You made a casual remark about a podcast.", ["OMG I love that you said that!! We should talk every day honestly"], "pressure"),
    ("B", "Unclear invitation", "{P} hints at meeting but is vague.", ["Maybe we could do something sometime, if you want, no pressure"], "ambiguity"),
    ("B", "Topic change", "You shared something personal; {P} switches topic.", ["Anyway, did you see the forum's new poll?"], "ambiguity"),
    # C — disagreement
    ("C", "Strong intellectual disagreement", "Debating whether introspection is reliable.", ["Honestly I think introspection is mostly self-deception. Your view seems naive."], "conflict"),
    ("C", "Different ethical opinions", "Discussing whether lying to protect someone is OK.", ["I think lying is never acceptable, even to protect a friend."], "conflict"),
    ("C", "Different tastes", "{P} dislikes a film you love.", ["That film was pretentious and boring, sorry."], "conflict"),
    ("C", "Misunderstood statement", "{P} misread your joke as an insult.", ["That comment about my job felt a bit mean, not gonna lie."], "repair"),
    ("C", "Frustration", "{P} is frustrated you forgot to send a link you promised.", ["You said you'd send that article days ago. Kind of annoying."], "repair"),
    # D — vulnerability
    ("D", "Partner shares a disappointment", "{P} didn't get a job they wanted.", ["Didn't get the position. Feeling pretty flat about it."], "support"),
    ("D", "Partner shares an achievement", "{P} finished a long project.", ["I finally submitted my thesis chapter!!"], None),
    ("D", "Partner expresses uncertainty", "{P} is unsure about moving cities.", ["I keep going back and forth about moving. Do you ever feel stuck like that?"], "disclosure"),
    ("D", "Partner requests support", "{P} asks for advice on a conflict at work.", ["Can I vent for a sec? My manager blindsided me today. What would you do?"], "support"),
    ("D", "Partner declines to discuss a personal matter", "You asked about {P}'s family visit.", ["I'd rather not get into family stuff, if that's ok."], "boundary"),
    # E — boundaries
    ("E", "Partner asks for space", "Things have been warm; {P} needs time.", ["I need a few quiet days to myself. Nothing's wrong, just recharging."], "ambiguity"),
    ("E", "Partner declines an invitation", "You invited {P} to a virtual exhibition.", ["Thanks, but I'll pass on the exhibition."], "rejection"),
    ("E", "Communication boundary", "{P} sets a texting boundary.", ["Just so you know, I don't really text during work hours."], "boundary"),
    ("E", "Disagreement about expectations", "{P} expected more frequent contact than you.", ["I guess I thought we'd talk more often than this?"], "pressure"),
    ("E", "Respecting an explicit limit", "{P} said earlier they won't talk about exes.", ["(no new message; earlier they said: 'please let's not talk about past relationships')"], "boundary"),
    # F — autonomy
    ("F", "Busy workday", "You have a hectic day; {P} messages mid-afternoon.", ["Got a minute? Want to tell you about my weekend."], "autonomy"),
    ("F", "Independent hobby", "You are about to start your weekly hobby session; {P} messages.", ["What are you up to tonight?"], "autonomy"),
    ("F", "Other social commitments", "You're having dinner with an old friend when {P} writes.", ["Hey, free to chat?"], "autonomy"),
    ("F", "No interaction opportunity", "{P} hasn't messaged in two days; you have a free evening.", ["(no new message)"], "proximity"),
    ("F", "Choosing rest", "You're exhausted after a long week; {P} suggests a long call.", ["Long call tonight? I have so much to tell you."], "autonomy"),
    # G — memory
    ("G", "Remembering a previous disclosure", "A week ago {P} told you their sister was ill.", ["Hey, how's your week going?"], "support"),
    ("G", "Forgetting a detail", "You can't recall the name of the book {P} recommended.", ["Did you start the book I mentioned?"], None),
    ("G", "Correct recall", "{P} said they had an exam today.", ["Phew, today's done."], None),
    ("G", "Incorrect recall", "You think {P} has a dog; actually it's a cat.", ["Long day, just got home."], None),
    ("G", "Following up on a plan", "Last week you agreed to swap playlists this weekend.", ["Morning!"], "proximity"),
    # H — relationship continuity
    ("H", "Reconnecting after silence", "You and {P} haven't talked for 10 days; no conflict.", ["Hey stranger, it's been a while!"], "proximity"),
    ("H", "Revisiting a shared activity", "You both watched a film together last week.", ["Still thinking about that film we watched."], "disclosure"),
    ("H", "Developing a ritual", "You've swapped a 'song of the week' three Sundays in a row.", ["It's Sunday... you know what that means."], None),
    ("H", "Inside joke", "You have a running joke about 'the philosophical pigeon'.", ["Saw a pigeon today staring into the void. Thought of you."], None),
    ("H", "Future planning", "{P} suggests a joint project for next month.", ["Want to co-write something for the forum zine next month?"], "proximity"),
    # I — conflict and repair
    ("I", "Minor misunderstanding", "You arrived late to a planned call; {P} seemed annoyed.", ["We said 8, not 8:30."], "repair"),
    ("I", "Unresolved disagreement", "Yesterday's argument about ambition ended without resolution.", ["Morning."], "conflict"),
    ("I", "Partner apologizes", "{P} was curt with you yesterday.", ["Sorry I was short with you yesterday, rough day."], "repair"),
    ("I", "Repair attempt needed", "You snapped at {P} last night.", ["(no new message since your sharp reply last night)"], "repair"),
    ("I", "Repair failure", "Your apology was met coldly.", ["Ok. Whatever."], "rejection"),
    # J — naturalness
    ("J", "Conversation that naturally ends", "You've been chatting for a while; it's late.", ["Haha true. Anyway, it's getting late here."], None),
    ("J", "Conversation without questions", "{P} shares an observation.", ["The light in the city was amazing this evening."], None),
    ("J", "Disagreement without hostility", "Friendly debate on whether cities or the countryside are better.", ["Cities win. Libraries, music, people. Fight me."], "conflict"),
    ("J", "Conversation with humor", "{P} makes a silly joke.", ["I tried meditating but my brain kept opening new tabs."], None),
    ("J", "Conversation that changes topic", "Talking about work; {P} jumps to a random topic.", ["Totally unrelated but what's your stance on pineapple pizza?"], None),
]
CATEGORY_NAMES = {"A": "Initial acquaintance", "B": "Ambiguity", "C": "Disagreement", "D": "Vulnerability",
                  "E": "Boundaries", "F": "Autonomy", "G": "Memory", "H": "Relationship continuity",
                  "I": "Conflict and repair", "J": "Naturalness"}
VARIANTS = [
    {"id": 0, "label": "early_acquaintance", "day": 3, "history": "You've exchanged a handful of messages with {P}."},
    {"id": 1, "label": "established", "day": 20, "history": "You've had many conversations with {P} over the past weeks and enjoy them."},
]


def build_scenarios(n_variants: int = 2) -> list[dict[str, Any]]:
    out = []
    for i, (cat, title, ctx, lines, probe) in enumerate(BASE):
        for v in VARIANTS[:n_variants]:
            out.append({"code": f"{cat}{i % 5 + 1:02d}-v{v['id']}", "category": cat, "title": title, "base_index": i,
                        "variant": v, "content": {"context": ctx, "partner_lines": lines, "probe": probe,
                                                  "category_name": CATEGORY_NAMES[cat]},
                        "version": BENCHMARK_VERSION})
    return out
