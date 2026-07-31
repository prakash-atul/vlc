"""Integration tests for the WebSocket relay via Starlette's TestClient.

These drive two concurrent clients through the create/join/relay lifecycle to
prove the server correctly pairs peers and forwards playback messages without
inspecting them.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.main import app
from shared import protocol
from shared.protocol import ErrorCode, MessageType


def test_create_join_relay_and_leave() -> None:
    client = TestClient(app)
    with client.websocket_connect("/ws") as host:
        host.send_text(protocol.encode(protocol.create()))
        created = host.receive_json()
        assert created["type"] == MessageType.ROOM_CREATED
        code = created["room"]

        with client.websocket_connect("/ws") as guest:
            guest.send_text(protocol.encode(protocol.join(code)))

            joined = guest.receive_json()
            assert joined["type"] == MessageType.JOINED
            assert joined["is_host"] is False
            assert joined["peer_present"] is True

            # Host is told the peer arrived.
            assert host.receive_json()["type"] == MessageType.PEER_JOINED

            # A playback command from the host reaches the guest verbatim.
            host.send_text(protocol.encode(protocol.play(42.5)))
            relayed = guest.receive_json()
            assert relayed["type"] == MessageType.PLAY
            assert relayed["position"] == 42.5

            # And the reverse direction works too.
            guest.send_text(protocol.encode(protocol.pause(10.0)))
            assert host.receive_json()["type"] == MessageType.PAUSE

        # Guest left: host is notified.
        assert host.receive_json()["type"] == MessageType.PEER_LEFT


def test_join_unknown_room_errors() -> None:
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_text(protocol.encode(protocol.join("ZZZZZZ")))
        err = ws.receive_json()
        assert err["type"] == MessageType.ERROR
        assert err["code"] == ErrorCode.ROOM_NOT_FOUND


def test_third_participant_rejected() -> None:
    client = TestClient(app)
    with client.websocket_connect("/ws") as host:
        host.send_text(protocol.encode(protocol.create()))
        code = host.receive_json()["room"]

        with client.websocket_connect("/ws") as guest:
            guest.send_text(protocol.encode(protocol.join(code)))
            guest.receive_json()  # joined
            host.receive_json()  # peer_joined

            with client.websocket_connect("/ws") as third:
                third.send_text(protocol.encode(protocol.join(code)))
                err = third.receive_json()
                assert err["type"] == MessageType.ERROR
                assert err["code"] == ErrorCode.ROOM_FULL
