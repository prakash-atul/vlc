"""SyncEngine: bridges local UI actions, the VLC player, and the relay.

Two directions of flow:

* **Local -> peer.** A UI action (play, pause, seek, open, …) applies to the
  local player *and* is sent to the peer. Because commands originate only from
  explicit UI actions (never from VLC state-change events), there is no echo
  loop to break.
* **Peer -> local.** An incoming relay message is applied to the local player
  under an ``_applying_remote`` guard and is never re-sent.

Drift is corrected with a **host-authoritative** scheme: only the host emits the
periodic ``sync`` message; the guest compares and re-seeks when it has drifted
more than :data:`DRIFT_THRESHOLD_SECONDS`. This avoids two peers fighting to
correct each other.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from shared import protocol
from shared.constants import (
    DRIFT_THRESHOLD_SECONDS,
    HEARTBEAT_INTERVAL_SECONDS,
    SYNC_INTERVAL_SECONDS,
)
from shared.protocol import MessageType

from client.net import WsClient
from client.player import VlcController
from client.services import FolderService


class SyncEngine(QObject):
    """Coordinates playback between the local player and the room peer.

    Signals
    -------
    notice(str)
        A non-fatal, user-facing message (e.g. a file the peer opened that is
        missing locally).
    remote_opened(str)
        The peer opened the given relative file (so the UI can reflect it).
    """

    notice = Signal(str)
    remote_opened = Signal(str)

    def __init__(
        self, player: VlcController, ws: WsClient, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._player = player
        self._ws = ws
        self._folder: FolderService | None = None
        self._is_host = False
        self._applying_remote = False

        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(int(SYNC_INTERVAL_SECONDS * 1000))
        self._sync_timer.timeout.connect(self._broadcast_sync)

        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(int(HEARTBEAT_INTERVAL_SECONDS * 1000))
        self._heartbeat_timer.timeout.connect(lambda: self._ws.send(protocol.heartbeat()))

    # -- configuration -----------------------------------------------------
    def set_folder(self, folder: FolderService) -> None:
        self._folder = folder

    def set_host(self, is_host: bool) -> None:
        self._is_host = is_host

    def start(self) -> None:
        """Begin heartbeat and (host-only) periodic sync broadcasts."""
        self._heartbeat_timer.start()
        self._sync_timer.start()

    def stop(self) -> None:
        self._heartbeat_timer.stop()
        self._sync_timer.stop()

    # -- local actions (UI -> peer) ---------------------------------------
    def local_open(self, relative_path: str) -> None:
        """Open a video the user picked, and tell the peer to do the same."""
        if self._folder is None:
            return
        abs_path = self._folder.resolve(relative_path)
        if abs_path is None:
            self.notice.emit(f"File not found in your folder: {relative_path}")
            return
        self._player.open(abs_path)
        self._ws.send(protocol.open_file(relative_path))

    def local_play(self) -> None:
        self._player.play()
        self._ws.send(protocol.play(self._player.position()))

    def local_pause(self) -> None:
        self._player.pause()
        self._ws.send(protocol.pause(self._player.position()))

    def local_stop(self) -> None:
        self._player.stop()
        self._ws.send(protocol.stop())

    def local_seek(self, seconds: float) -> None:
        self._player.seek(seconds)
        self._ws.send(protocol.seek(seconds))

    def local_speed(self, rate: float) -> None:
        self._player.set_rate(rate)
        self._ws.send(protocol.speed(rate))

    # -- remote actions (peer -> local) -----------------------------------
    def apply_remote(self, message: dict[str, Any]) -> None:
        """Apply an incoming relay message to the local player."""
        msg_type = message.get("type")
        self._applying_remote = True
        try:
            if msg_type == MessageType.OPEN:
                self._apply_open(str(message.get("file", "")))
            elif msg_type == MessageType.PLAY:
                self._maybe_seek(message.get("position"))
                self._player.play()
            elif msg_type == MessageType.PAUSE:
                self._maybe_seek(message.get("position"))
                self._player.pause()
            elif msg_type == MessageType.SEEK:
                self._maybe_seek(message.get("position"))
            elif msg_type == MessageType.STOP:
                self._player.stop()
            elif msg_type == MessageType.SPEED:
                self._player.set_rate(float(message.get("rate", 1.0)))
            elif msg_type == MessageType.SYNC:
                self._apply_sync(message)
            # heartbeat: nothing to do locally
        finally:
            self._applying_remote = False

    def _apply_open(self, relative_path: str) -> None:
        if self._folder is None or not relative_path:
            return
        abs_path = self._folder.resolve(relative_path)
        if abs_path is None:
            self.notice.emit(
                f"Partner opened '{relative_path}', but it isn't in your folder."
            )
            return
        self._player.open(abs_path)
        self.remote_opened.emit(relative_path)

    def _maybe_seek(self, position: Any) -> None:
        if isinstance(position, (int, float)):
            self._player.seek(float(position))

    def _apply_sync(self, message: dict[str, Any]) -> None:
        """Guest-side drift correction against the host's authoritative state."""
        if self._is_host or not self._player.has_media():
            return

        host_pos = float(message.get("position", 0.0))
        host_playing = bool(message.get("playing", False))
        host_rate = float(message.get("rate", 1.0))

        if abs(self._player.position() - host_pos) > DRIFT_THRESHOLD_SECONDS:
            self._player.seek(host_pos)
        if host_playing and not self._player.is_playing():
            self._player.play()
        elif not host_playing and self._player.is_playing():
            self._player.pause()
        if abs(self._player.rate() - host_rate) > 0.01:
            self._player.set_rate(host_rate)

    # -- periodic broadcast (host only) -----------------------------------
    def _broadcast_sync(self) -> None:
        if not self._is_host or not self._player.has_media():
            return
        self._ws.send(
            protocol.sync(
                self._player.position(),
                playing=self._player.is_playing(),
                rate=self._player.rate(),
            )
        )
