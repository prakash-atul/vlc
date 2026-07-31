"""Watch Together JSON message protocol.

A single source of truth for the message types and their builders/parsers,
imported by both the FastAPI relay and the PySide6 client.

Design notes
------------
* Every message is a flat JSON object with a mandatory ``type`` field.
* Control messages (``create``/``join``) are interpreted by the server.
* Relay messages (``open``/``play``/``pause``/``seek``/``stop``/``speed``/
  ``sync``/``heartbeat``) are forwarded verbatim to the room peer; the server
  never inspects their payload.
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Any


class MessageType(StrEnum):
    """All message ``type`` values understood by the system."""

    # Client -> Server (control)
    CREATE = "create"
    JOIN = "join"

    # Server -> Client (control / status)
    ROOM_CREATED = "room_created"
    JOINED = "joined"
    PEER_JOINED = "peer_joined"
    PEER_LEFT = "peer_left"
    ERROR = "error"

    # Relayed peer-to-peer (server forwards verbatim)
    OPEN = "open"
    PLAY = "play"
    PAUSE = "pause"
    SEEK = "seek"
    STOP = "stop"
    SPEED = "speed"
    SYNC = "sync"
    HEARTBEAT = "heartbeat"


#: Message types the server relays to the peer without inspecting them.
RELAY_TYPES: frozenset[str] = frozenset(
    {
        MessageType.OPEN,
        MessageType.PLAY,
        MessageType.PAUSE,
        MessageType.SEEK,
        MessageType.STOP,
        MessageType.SPEED,
        MessageType.SYNC,
        MessageType.HEARTBEAT,
    }
)


class ErrorCode(StrEnum):
    """Machine-readable error codes carried by ``error`` messages."""

    ROOM_NOT_FOUND = "room_not_found"
    ROOM_FULL = "room_full"
    BAD_MESSAGE = "bad_message"
    NOT_IN_ROOM = "not_in_room"


# --------------------------------------------------------------------------
# Encoding / decoding helpers
# --------------------------------------------------------------------------
def encode(message: dict[str, Any]) -> str:
    """Serialise a message dict to a compact JSON string."""
    return json.dumps(message, separators=(",", ":"))


def decode(raw: str) -> dict[str, Any]:
    """Parse a JSON string into a message dict.

    Raises
    ------
    ValueError
        If ``raw`` is not a JSON object with a string ``type`` field.
    """
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:  # pragma: no cover - trivial
        raise ValueError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("type"), str):
        raise ValueError("message must be an object with a string 'type'")
    return data


# --------------------------------------------------------------------------
# Message builders (return plain dicts, ready for encode())
# --------------------------------------------------------------------------
# Control ------------------------------------------------------------------
def create() -> dict[str, Any]:
    return {"type": MessageType.CREATE}


def join(room: str) -> dict[str, Any]:
    return {"type": MessageType.JOIN, "room": room}


def room_created(room: str) -> dict[str, Any]:
    return {"type": MessageType.ROOM_CREATED, "room": room}


def joined(room: str, *, is_host: bool, peer_present: bool) -> dict[str, Any]:
    return {
        "type": MessageType.JOINED,
        "room": room,
        "is_host": is_host,
        "peer_present": peer_present,
    }


def peer_joined() -> dict[str, Any]:
    return {"type": MessageType.PEER_JOINED}


def peer_left() -> dict[str, Any]:
    return {"type": MessageType.PEER_LEFT}


def error(code: ErrorCode | str, message: str) -> dict[str, Any]:
    return {"type": MessageType.ERROR, "code": str(code), "message": message}


# Playback (relayed) -------------------------------------------------------
def open_file(file: str) -> dict[str, Any]:
    """Open a relative file path (e.g. ``"Marvel/IronMan.mp4"``)."""
    return {"type": MessageType.OPEN, "file": file}


def play(position: float) -> dict[str, Any]:
    return {"type": MessageType.PLAY, "position": position}


def pause(position: float) -> dict[str, Any]:
    return {"type": MessageType.PAUSE, "position": position}


def seek(position: float) -> dict[str, Any]:
    return {"type": MessageType.SEEK, "position": position}


def stop() -> dict[str, Any]:
    return {"type": MessageType.STOP}


def speed(rate: float) -> dict[str, Any]:
    return {"type": MessageType.SPEED, "rate": rate}


def sync(position: float, *, playing: bool, rate: float) -> dict[str, Any]:
    return {
        "type": MessageType.SYNC,
        "position": position,
        "playing": playing,
        "rate": rate,
    }


def heartbeat() -> dict[str, Any]:
    return {"type": MessageType.HEARTBEAT}
