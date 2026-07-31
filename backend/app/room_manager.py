"""RoomManager: the single owner of all in-memory rooms.

Encapsulates room creation, joining, and teardown behind an ``asyncio.Lock`` so
concurrent connection handlers never corrupt the shared state. No globals leak
out — handlers talk only to a ``RoomManager`` instance.
"""

from __future__ import annotations

import asyncio
import secrets

from shared.constants import ROOM_CODE_ALPHABET, ROOM_CODE_LENGTH

from .models import Participant, Room


class RoomError(Exception):
    """Base class for room operations that fail for a client-visible reason."""


class RoomNotFoundError(RoomError):
    """Raised when joining a code that has no live room."""


class RoomFullError(RoomError):
    """Raised when joining a room that already holds the maximum participants."""


class RoomManager:
    """Owns the ``code -> Room`` mapping and enforces room rules."""

    def __init__(self) -> None:
        self._rooms: dict[str, Room] = {}
        self._lock = asyncio.Lock()

    def _generate_code(self) -> str:
        """Return a room code not currently in use."""
        while True:
            code = "".join(
                secrets.choice(ROOM_CODE_ALPHABET) for _ in range(ROOM_CODE_LENGTH)
            )
            if code not in self._rooms:
                return code

    async def create_room(self, participant: Participant) -> Room:
        """Create a fresh room and add ``participant`` as its host."""
        async with self._lock:
            code = self._generate_code()
            room = Room(code=code)
            room.add(participant)
            self._rooms[code] = room
            return room

    async def join_room(self, code: str, participant: Participant) -> Room:
        """Add ``participant`` to an existing room.

        Raises
        ------
        RoomNotFoundError
            No room exists for ``code``.
        RoomFullError
            The room already holds the maximum number of participants.
        """
        async with self._lock:
            room = self._rooms.get(code.upper())
            if room is None:
                raise RoomNotFoundError(code)
            if room.is_full:
                raise RoomFullError(code)
            room.add(participant)
            return room

    async def remove(self, code: str, participant: Participant) -> Room | None:
        """Remove ``participant``; delete the room if it becomes empty.

        Returns the room (so the caller can notify a remaining peer) or ``None``
        if the room no longer exists.
        """
        async with self._lock:
            room = self._rooms.get(code)
            if room is None:
                return None
            room.remove(participant)
            if room.is_empty:
                del self._rooms[code]
                return None
            return room

    async def get(self, code: str) -> Room | None:
        async with self._lock:
            return self._rooms.get(code)

    @property
    def room_count(self) -> int:
        """Number of live rooms (for health/diagnostics)."""
        return len(self._rooms)
