"""Serializable runtime state of one dyad run (stored in checkpoints)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class AgentRuntime:
    agent_id: str
    role: str
    state: dict[str, float]
    rel: dict[str, float]
    plan: dict[str, Any] | None = None
    relationship_view: str = ""
    last_episode_summary: str = ""
    taking_space_until: int | None = None
    ended_relationship_day: int | None = None
    knows_partner: bool = False
    last_forum_post: dict[str, Any] | None = None
    last_sent_abs: int | None = None
    last_received_abs: int | None = None
    acted_windows: list[int] = field(default_factory=list)   # abs windows in which the agent already acted
    engaged_windows: list[int] = field(default_factory=list)  # abs windows in which the agent is unreachable
    goal_progress: dict[str, float] = field(default_factory=dict)
    day_log: list[str] = field(default_factory=list)          # own-perspective notes for consolidation
    day_event_ids: list[str] = field(default_factory=list)


@dataclass
class PendingMessage:
    message_id: str
    conversation_id: str
    sender_role: str
    recipient_role: str
    text: str
    acts: list[str]
    sent_abs: int
    event_id: str


@dataclass
class RuntimeState:
    day: int
    window: int
    seq: int
    last_hash: str
    agents: dict[str, AgentRuntime]
    pending: list[PendingMessage] = field(default_factory=list)
    reciprocal_episodes: int = 0
    trip_start: int | None = None
    episode_counter: int = 0
    episodes: list[dict[str, Any]] = field(default_factory=list)   # {day, abs, initiator, spontaneous}
    last_contact_abs: int | None = None
    contact_today: bool = False
    first_contact_done: bool = False
    baseline_done: bool = False
    finalized: bool = False

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> "RuntimeState":
        agents = {k: AgentRuntime(**v) for k, v in d["agents"].items()}
        pending = [PendingMessage(**p) for p in d.get("pending", [])]
        rest = {k: v for k, v in d.items() if k not in ("agents", "pending")}
        return cls(agents=agents, pending=pending, **rest)

    def other(self, role: str) -> str:
        return "B" if role == "A" else "A"
