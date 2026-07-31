"""WebSocket transport built on Qt's ``QWebSocket``.

Using ``QWebSocket`` (instead of asyncio ``websockets``) lets the client live
entirely on the Qt event loop — every network event arrives as a Qt signal, so
no thread bridging or ``qasync`` glue is needed. Messages are exchanged as JSON
dicts; reconnection uses capped exponential backoff.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QAbstractSocket
from PySide6.QtWebSockets import QWebSocket

from shared import protocol
from shared.constants import (
    RECONNECT_INITIAL_DELAY_SECONDS,
    RECONNECT_MAX_DELAY_SECONDS,
)


class WsClient(QObject):
    """A reconnecting JSON WebSocket client.

    Signals
    -------
    connected()
        The socket is open and ready to send.
    disconnected()
        The socket closed (a reconnect may be pending).
    message_received(dict)
        A decoded JSON message arrived.
    error(str)
        A human-readable transport error.
    """

    connected = Signal()
    disconnected = Signal()
    message_received = Signal(dict)
    error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._url: str = ""
        self._closing = False
        self._backoff = RECONNECT_INITIAL_DELAY_SECONDS

        self._socket = QWebSocket()
        self._socket.connected.connect(self._on_connected)
        self._socket.disconnected.connect(self._on_disconnected)
        self._socket.textMessageReceived.connect(self._on_text)
        self._socket.errorOccurred.connect(self._on_error)

        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self._reconnect)

    # -- public API --------------------------------------------------------
    def open(self, url: str) -> None:
        """Connect to ``url`` and keep the connection alive across drops."""
        self._url = url
        self._closing = False
        self._socket.open(QUrl(url))

    def send(self, message: dict[str, Any]) -> None:
        """Send a JSON message if the socket is open (dropped otherwise)."""
        if self._socket.state() == QAbstractSocket.SocketState.ConnectedState:
            self._socket.sendTextMessage(protocol.encode(message))

    def close(self) -> None:
        """Close permanently and cancel any pending reconnect."""
        self._closing = True
        self._reconnect_timer.stop()
        self._socket.close()

    # -- socket callbacks --------------------------------------------------
    def _on_connected(self) -> None:
        self._backoff = RECONNECT_INITIAL_DELAY_SECONDS
        self.connected.emit()

    def _on_disconnected(self) -> None:
        self.disconnected.emit()
        if not self._closing:
            self._schedule_reconnect()

    def _on_text(self, raw: str) -> None:
        try:
            message = protocol.decode(raw)
        except ValueError:
            return
        self.message_received.emit(message)

    def _on_error(self, _err: object) -> None:
        self.error.emit(self._socket.errorString())

    # -- reconnection ------------------------------------------------------
    def _schedule_reconnect(self) -> None:
        delay = self._backoff
        self._backoff = min(self._backoff * 2, RECONNECT_MAX_DELAY_SECONDS)
        self._reconnect_timer.start(int(delay * 1000))

    def _reconnect(self) -> None:
        if not self._closing and self._url:
            self._socket.open(QUrl(self._url))
