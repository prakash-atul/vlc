"""WebSocket connection handler: create/join a room, then relay peer messages.

The handler owns a single connection's lifecycle:

1. Accept the socket.
2. Wait for a ``create`` or ``join`` control message and register with the
   :class:`RoomManager`.
3. Relay every subsequent message verbatim to the room peer.
4. On disconnect (clean or abrupt), remove the participant and notify the peer.

The server never inspects relayed playback payloads — it only reads the ``type``
field to distinguish control messages from relay traffic.
"""

from __future__ import annotations

import logging

from fastapi import WebSocket, WebSocketDisconnect

from shared import protocol
from shared.protocol import ErrorCode, MessageType

from .models import Participant
from .room_manager import RoomFullError, RoomManager, RoomNotFoundError

logger = logging.getLogger("watch_together.ws")


async def _send(ws: WebSocket, message: dict) -> None:
    await ws.send_text(protocol.encode(message))


async def handle_connection(ws: WebSocket, rooms: RoomManager) -> None:
    """Drive one client connection from accept to teardown."""
    await ws.accept()
    participant = Participant(connection=ws)
    room_code: str | None = None

    try:
        # --- Phase 1: register (create or join) ---------------------------
        room_code = await _register(ws, rooms, participant)
        if room_code is None:
            return  # registration failed; error already sent, socket will close

        # --- Phase 2: relay loop ------------------------------------------
        while True:
            raw = await ws.receive_text()
            await _relay(ws, rooms, participant, room_code, raw)

    except WebSocketDisconnect:
        logger.info("client %s disconnected", participant.id)
    except Exception:  # pragma: no cover - defensive
        logger.exception("unexpected error for client %s", participant.id)
    finally:
        await _cleanup(rooms, participant, room_code)


async def _register(
    ws: WebSocket, rooms: RoomManager, participant: Participant
) -> str | None:
    """Handle the first message; return the joined room code or ``None``."""
    raw = await ws.receive_text()
    try:
        message = protocol.decode(raw)
    except ValueError as exc:
        await _send(ws, protocol.error(ErrorCode.BAD_MESSAGE, str(exc)))
        return None

    msg_type = message.get("type")

    if msg_type == MessageType.CREATE:
        room = await rooms.create_room(participant)
        await _send(ws, protocol.room_created(room.code))
        logger.info("room %s created by %s", room.code, participant.id)
        return room.code

    if msg_type == MessageType.JOIN:
        code = str(message.get("room", "")).upper()
        try:
            room = await rooms.join_room(code, participant)
        except RoomNotFoundError:
            await _send(
                ws, protocol.error(ErrorCode.ROOM_NOT_FOUND, f"No room '{code}'")
            )
            return None
        except RoomFullError:
            await _send(
                ws, protocol.error(ErrorCode.ROOM_FULL, f"Room '{code}' is full")
            )
            return None

        peer = room.other(participant)
        await _send(
            ws,
            protocol.joined(room.code, is_host=participant.is_host, peer_present=peer is not None),
        )
        if peer is not None:
            await _send(peer.connection, protocol.peer_joined())
        logger.info("client %s joined room %s", participant.id, room.code)
        return room.code

    await _send(
        ws,
        protocol.error(ErrorCode.BAD_MESSAGE, "expected 'create' or 'join' first"),
    )
    return None


async def _relay(
    ws: WebSocket,
    rooms: RoomManager,
    participant: Participant,
    room_code: str,
    raw: str,
) -> None:
    """Forward a relay message to the room peer, ignoring control types."""
    try:
        message = protocol.decode(raw)
    except ValueError:
        return  # silently drop malformed frames

    if message.get("type") not in protocol.RELAY_TYPES:
        return  # not a relayable message; ignore

    room = await rooms.get(room_code)
    if room is None:
        return
    peer = room.other(participant)
    if peer is not None:
        await peer.connection.send_text(raw)


async def _cleanup(
    rooms: RoomManager, participant: Participant, room_code: str | None
) -> None:
    """Remove the participant and tell any remaining peer they left."""
    if room_code is None:
        return
    room = await rooms.remove(room_code, participant)
    if room is not None:
        peer = room.other(participant) or (room.participants[0] if room.participants else None)
        if peer is not None:
            try:
                await _send(peer.connection, protocol.peer_left())
            except Exception:  # pragma: no cover - peer may also be gone
                logger.debug("failed to notify peer of departure")
