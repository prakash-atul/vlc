"""Unit tests for RoomManager — pure logic, no real network."""

from __future__ import annotations

import pytest

from backend.app.models import Participant
from backend.app.room_manager import (
    RoomFullError,
    RoomManager,
    RoomNotFoundError,
)
from shared.constants import MAX_PARTICIPANTS, ROOM_CODE_LENGTH


class FakeConnection:
    """Records everything sent to it so tests can assert on notifications."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send_text(self, data: str) -> None:
        self.sent.append(data)


def _participant() -> Participant:
    return Participant(connection=FakeConnection())


@pytest.mark.asyncio
async def test_create_room_generates_code_and_sets_host() -> None:
    manager = RoomManager()
    host = _participant()

    room = await manager.create_room(host)

    assert len(room.code) == ROOM_CODE_LENGTH
    assert host.is_host is True
    assert manager.room_count == 1


@pytest.mark.asyncio
async def test_second_participant_joins_and_is_not_host() -> None:
    manager = RoomManager()
    host = _participant()
    guest = _participant()

    room = await manager.create_room(host)
    joined = await manager.join_room(room.code, guest)

    assert joined is room
    assert guest.is_host is False
    assert room.other(host) is guest
    assert room.other(guest) is host


@pytest.mark.asyncio
async def test_third_participant_is_rejected() -> None:
    manager = RoomManager()
    room = await manager.create_room(_participant())
    await manager.join_room(room.code, _participant())

    assert room.is_full
    with pytest.raises(RoomFullError):
        await manager.join_room(room.code, _participant())
    assert len(room.participants) == MAX_PARTICIPANTS


@pytest.mark.asyncio
async def test_join_unknown_room_raises() -> None:
    manager = RoomManager()
    with pytest.raises(RoomNotFoundError):
        await manager.join_room("ZZZZZZ", _participant())


@pytest.mark.asyncio
async def test_join_is_case_insensitive() -> None:
    manager = RoomManager()
    host = _participant()
    room = await manager.create_room(host)

    joined = await manager.join_room(room.code.lower(), _participant())

    assert joined is room


@pytest.mark.asyncio
async def test_remove_returns_room_while_peer_remains() -> None:
    manager = RoomManager()
    host = _participant()
    guest = _participant()
    room = await manager.create_room(host)
    await manager.join_room(room.code, guest)

    remaining = await manager.remove(room.code, host)

    assert remaining is room
    assert room.participants == [guest]
    assert manager.room_count == 1


@pytest.mark.asyncio
async def test_room_destroyed_when_last_participant_leaves() -> None:
    manager = RoomManager()
    host = _participant()
    room = await manager.create_room(host)

    result = await manager.remove(room.code, host)

    assert result is None
    assert manager.room_count == 0
    assert await manager.get(room.code) is None
