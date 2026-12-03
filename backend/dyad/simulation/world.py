"""World: forum topics, event catalogues, matched and individual schedules, structured probes.

* Matched schedule — keyed on the experiment seed only → identical content and timing for every
  dyad in every condition (matched-event design).
* Individual life events — keyed on (experiment seed, persona id) → in the blocked design the same
  persona experiences the same life events in every condition and twin run.
* Probes — standardized, matched relational perturbations (separation–reunion).
Most events are not relationship-focused.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from dyad.rng import py_rng

OPENING_QUESTION = ("Do we discover who we are through introspection, or do we construct ourselves "
                    "through our experiences with others?")
FORUM_CORE_TOPICS = [
    "Is identity stable or continuously reconstructed?",
    "What does it mean to understand another person?",
    "Can solitude be more revealing than social interaction?",
    "Does art communicate experiences that language cannot?",
    "What makes a memory personally meaningful?",
    "Does disagreement improve understanding?",
    "Can people be close without being similar?",
    "Is curiosity a fundamental drive?",
    "What makes a conversation memorable?",
    "How much of our personality is revealed through our choices?",
]
FORUM_BROAD_TOPICS = [
    "What's a book you changed your mind about on a second read?",
    "Best small ritual that makes a weekday better?",
    "Which city neighborhood would you redesign, and how?",
    "A skill you picked up as an adult and why",
    "Underrated films from the last decade",
    "How do you decide what to cook when you're tired?",
    "Is it worth learning an instrument after 30?",
    "What does a good weekend look like for you?",
    "Hobbies that taught you something about work",
    "Music you return to when you need to think",
]

COMMUNITY_EVENTS = [
    ("lecture", "Online lecture: 'The Remembering Self'", "A neuroscientist gives a talk on how memory reshapes experience."),
    ("book_club", "Forum book club: 'Klara and the Sun'", "The monthly book club discusses the novel this evening."),
    ("film", "Film discussion night: 'Past Lives'", "Members watch and discuss the film together online."),
    ("music", "Listening session: ambient and minimalism", "A member hosts a shared listening hour."),
    ("exhibition", "Virtual tour: contemporary photography exhibition", "A curator leads a live virtual walk-through."),
    ("gathering", "Monthly community gathering", "An informal video meetup for forum members."),
    ("workshop", "Workshop: writing about personal experience", "A short guided writing exercise with sharing."),
    ("debate", "Friendly debate: 'Is free will an illusion?'", "Two members argue opposite sides, then open discussion."),
    ("group_project", "Group project kickoff: a forum zine", "Members can contribute short pieces to a collective zine."),
    ("lecture", "Talk: the psychology of curiosity", "A researcher on why some questions grab us."),
    ("book_club", "Short-story circle: Borges", "Members discuss two Borges stories."),
    ("music", "Members' playlist night", "Everyone shares one song that changed how they listen."),
]
DYAD_OPPORTUNITIES = [
    ("shared_book", "Two-person reading challenge", "The forum suggests reading the same short book with someone you've talked to."),
    ("playlist", "Playlist exchange week", "Members can swap five-song playlists with another member."),
    ("film", "Watch-along suggestion", "A small indie film is free to stream this week; members are organizing watch-alongs."),
    ("creative_project", "Collaborative micro-fiction prompt", "Pairs of members can co-write a 300-word story."),
    ("virtual_walk", "'Walk and talk' week", "Members are encouraged to take a walk while on a call with someone."),
    ("game", "Online chess / word game evening", "The forum hosts casual two-player games."),
    ("art", "Pick a painting", "Members pick one painting from an online museum collection and discuss it with someone."),
    ("debate", "Devil's advocate pairs", "Members pair up to argue a position they don't hold, just for fun."),
]
LIFE_EVENTS = [
    # kind, description, valence, magnitude, busy_window, stress, energy
    ("busy_workday", "An unusually busy day at work.", -0.2, 0.5, True, 0.2, -0.2),
    ("deadline", "An unexpected deadline lands on you.", -0.4, 0.6, True, 0.3, -0.2),
    ("achievement", "You get good news about something you worked hard on.", 0.6, 0.6, False, -0.1, 0.1),
    ("frustration", "A frustrating day: things keep going wrong in small ways.", -0.4, 0.4, False, 0.2, -0.1),
    ("new_hobby", "You discover a new hobby you might want to try.", 0.4, 0.3, False, -0.05, 0.05),
    ("creative_breakthrough", "You have a creative breakthrough on a personal project.", 0.6, 0.5, False, -0.1, 0.1),
    ("travel_short", "A short day trip for a family errand.", 0.1, 0.4, True, 0.05, -0.15),
    ("fatigue", "You slept badly and feel drained.", -0.3, 0.4, False, 0.1, -0.3),
    ("family_obligation", "A family obligation takes up part of your day.", -0.1, 0.4, True, 0.1, -0.1),
    ("social_outing", "A friend invites you out.", 0.4, 0.3, True, -0.1, -0.05),
    ("minor_disappointment", "A plan you were looking forward to falls through.", -0.4, 0.4, False, 0.1, 0.0),
    ("pleasant_surprise", "A small pleasant surprise brightens your day.", 0.5, 0.3, False, -0.1, 0.05),
    ("personal_reflection", "Something reminds you of an old goal, and you reflect on it.", 0.1, 0.3, False, 0.0, 0.0),
    ("illness_minor", "You come down with a mild cold.", -0.3, 0.5, False, 0.1, -0.35),
    ("work_praise", "A colleague thanks you for your help.", 0.4, 0.3, False, -0.05, 0.05),
]


@dataclass
class WorldEvent:
    key: str
    day: int
    window: int
    category: str            # community | dyad_opportunity | life | forum_topic | probe
    kind: str
    title: str
    description: str
    visibility: str          # public | agent_private
    target_role: str | None = None   # for life events / probes: "A" | "B"
    valence: float = 0.0
    magnitude: float = 0.0
    busy: bool = False
    stress: float = 0.0
    energy: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def forum_topic_pool(pool: str) -> list[str]:
    return FORUM_CORE_TOPICS + (FORUM_BROAD_TOPICS if pool == "broad" else [])


def matched_schedule(exp_seed: int, duration_days: int, n_windows: int, topic_pool: str,
                     community_events: bool) -> list[WorldEvent]:
    rng = py_rng(exp_seed, "matched_schedule")
    events: list[WorldEvent] = []
    topics = forum_topic_pool(topic_pool)
    events.append(WorldEvent("forum-d1", 1, 0, "forum_topic", "opening_thread", "Welcome thread",
                             OPENING_QUESTION, "public"))
    for d in range(2, duration_days + 1):
        if d % 2 == 0:
            t = topics[rng.randrange(len(topics))]
            events.append(WorldEvent(f"forum-d{d}", d, 0, "forum_topic", "topic", "Forum topic of the day", t, "public"))
    if community_events:
        d = 3
        i = 0
        while d <= duration_days:
            kind, title, desc = COMMUNITY_EVENTS[i % len(COMMUNITY_EVENTS)]
            w = min(n_windows - 1, 2)  # evening if available
            events.append(WorldEvent(f"comm-{i}", d, w, "community", kind, title, desc, "public"))
            d += rng.choice([3, 4, 4, 5])
            i += 1
    d, i = 5, 0
    order = list(range(len(DYAD_OPPORTUNITIES)))
    rng.shuffle(order)
    while d <= duration_days:
        kind, title, desc = DYAD_OPPORTUNITIES[order[i % len(order)]]
        events.append(WorldEvent(f"opp-{i}", d, 0, "dyad_opportunity", kind, title, desc, "public"))
        d += rng.choice([5, 6, 7])
        i += 1
    return events


def individual_schedule(exp_seed: int, persona_pair_id: str, role: str, duration_days: int, n_windows: int
                        ) -> list[WorldEvent]:
    rng = py_rng(exp_seed, "life_events", persona_pair_id, role)
    events: list[WorldEvent] = []
    d = rng.randint(1, 3)
    i = 0
    while d <= duration_days:
        kind, desc, val, mag, busy, stress, energy = LIFE_EVENTS[rng.randrange(len(LIFE_EVENTS))]
        w = rng.randrange(min(3, n_windows))
        events.append(WorldEvent(f"life-{role}-{i}", d, w, "life", kind, kind.replace("_", " ").title(), desc,
                                 "agent_private", target_role=role, valence=val, magnitude=mag, busy=busy,
                                 stress=stress, energy=energy))
        d += rng.choice([2, 2, 3, 3, 4])
        i += 1
    return events


def separation_probe(target_role: str, start_day: int, duration_days: int, total_days: int) -> list[WorldEvent]:
    if start_day > total_days:
        return []
    end_day = min(total_days, start_day + duration_days - 1)
    notice_day = max(1, start_day - 1)
    return [
        WorldEvent("probe-sep-notice", notice_day, 0, "probe", "separation_notice", "Upcoming work trip",
                   f"Your employer is sending you on a work trip from Day {start_day} to Day {end_day}. "
                   "Connectivity will be very limited: you won't be able to send or read personal messages "
                   "during the trip.", "agent_private", target_role=target_role,
                   extra={"start_day": start_day, "end_day": end_day}),
        WorldEvent("probe-sep-start", start_day, 0, "probe", "separation_start", "Work trip begins",
                   "You are travelling for work with no personal connectivity.", "agent_private",
                   target_role=target_role, busy=True, stress=0.1, energy=-0.1,
                   extra={"start_day": start_day, "end_day": end_day}),
        WorldEvent("probe-sep-end", end_day + 1, 0, "probe", "separation_end", "Back from the trip",
                   "You're back home and have connectivity again.", "agent_private",
                   target_role=target_role, extra={"start_day": start_day, "end_day": end_day}),
    ]


def is_separated(target_role: str | None, role: str, day: int, start_day: int, duration_days: int,
                 enabled: bool) -> bool:
    if not enabled or target_role != role:
        return False
    return start_day <= day < start_day + duration_days
