"""In-memory domain models for the relay: participants and rooms.

These hold no persistence — a room lives only as long as someone is connected,
and disappears entirely when empty (or when the process restarts).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4


class Connection(Protocol):
    """Minimal transport interface a participant needs.

    Abstracting over the concrete ``WebSocket`` keeps the room logic testable
    without a real network connection.
    """

    async def send_text(self, data: str) -> None: ...


@dataclass(slots=True)
class Participant:
    """One connected client inside a room."""

    connection: Connection
    is_host: bool = False
    id: str = field(default_factory=lambda: uuid4().hex)


@dataclass(slots=True)
class Room:
    """A room holding at most two participants."""

    code: str
    participants: list[Participant] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.participants

    @property
    def is_full(self) -> bool:
        from shared.constants import MAX_PARTICIPANTS

        return len(self.participants) >= MAX_PARTICIPANTS

    def add(self, participant: Participant) -> None:
        participant.is_host = self.is_empty
        self.participants.append(participant)

    def remove(self, participant: Participant) -> None:
        if participant in self.participants:
            self.participants.remove(participant)

    def other(self, participant: Participant) -> Participant | None:
        """Return the room peer of ``participant``, if one is present."""
        for member in self.participants:
            if member is not participant:
                return member
        return None
