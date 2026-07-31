"""The Watch Together main window.

A control sidebar (folder, room, partner status, video list) beside a large
embedded VLC video surface with transport controls and a seek bar. All wiring
between the UI, the relay ``WsClient`` and the ``SyncEngine`` lives here; the
window owns those objects and routes messages between them.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from shared.protocol import MessageType, RELAY_TYPES

from client import config
from client.net import WsClient
from client.player import VlcController, VlcUnavailableError
from client.services import FolderService
from client.sync import SyncEngine

_PLAYBACK_RATES = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]


def _format_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class MainWindow(QWidget):
    """Top-level application window."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Watch Together")
        self.resize(1024, 640)

        self._folder: FolderService | None = None
        self._room: str | None = None
        self._pending_join: str | None = None
        self._seeking = False
        self._is_fullscreen = False

        self._build_ui()

        # --- transport / networking objects -------------------------------
        self._ws = WsClient(self)
        self._player: VlcController | None = self._create_player()
        self._engine: SyncEngine | None = None
        if self._player is not None:
            self._engine = SyncEngine(self._player, self._ws, self)
            self._engine.notice.connect(self._show_notice)
            self._engine.remote_opened.connect(self._on_remote_opened)

        self._wire_signals()

        # --- position poll -------------------------------------------------
        self._pos_timer = QTimer(self)
        self._pos_timer.setInterval(500)
        self._pos_timer.timeout.connect(self._update_position)
        self._pos_timer.start()

        # --- restore last folder & connect --------------------------------
        last = config.load_last_folder()
        if last:
            self._set_folder(last)
        self._ws.open(config.server_url())

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QHBoxLayout(self)

        # Sidebar --------------------------------------------------------
        sidebar = QVBoxLayout()
        sidebar.setSpacing(8)

        sidebar.addWidget(self._section_label("Folder"))
        self._browse_btn = QPushButton("Browse…")
        self._browse_btn.clicked.connect(self._on_browse)
        sidebar.addWidget(self._browse_btn)
        self._folder_label = QLabel("(no folder selected)")
        self._folder_label.setWordWrap(True)
        sidebar.addWidget(self._folder_label)

        sidebar.addWidget(self._divider())
        sidebar.addWidget(self._section_label("Room"))
        self._room_input = QLineEdit()
        self._room_input.setPlaceholderText("Room code")
        self._room_input.setMaxLength(6)
        sidebar.addWidget(self._room_input)
        self._create_btn = QPushButton("Create Room")
        self._create_btn.clicked.connect(self._on_create_room)
        sidebar.addWidget(self._create_btn)
        self._join_btn = QPushButton("Join Room")
        self._join_btn.clicked.connect(self._on_join_room)
        sidebar.addWidget(self._join_btn)

        sidebar.addWidget(self._divider())
        sidebar.addWidget(self._section_label("Partner"))
        self._partner_label = QLabel("⚪ Not connected")
        sidebar.addWidget(self._partner_label)

        sidebar.addWidget(self._divider())
        sidebar.addWidget(self._section_label("Videos"))
        self._video_list = QListWidget()
        self._video_list.itemDoubleClicked.connect(self._on_video_activated)
        sidebar.addWidget(self._video_list, stretch=1)

        self._sidebar_widget = QWidget()
        self._sidebar_widget.setLayout(sidebar)
        self._sidebar_widget.setFixedWidth(300)
        root.addWidget(self._sidebar_widget)

        # Main area ------------------------------------------------------
        main = QVBoxLayout()

        self._video_frame = QFrame()
        self._video_frame.setMinimumSize(640, 360)
        self._video_frame.setAutoFillBackground(True)
        palette = self._video_frame.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor("black"))
        self._video_frame.setPalette(palette)
        # Double-clicking the video toggles full screen (VLC-player convention).
        self._video_frame.installEventFilter(self)
        main.addWidget(self._video_frame, stretch=1)

        # Transport row
        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        self._play_btn = QPushButton("▶ Play")
        self._play_btn.clicked.connect(self._on_play)
        self._pause_btn = QPushButton("⏸ Pause")
        self._pause_btn.clicked.connect(self._on_pause)
        self._stop_btn = QPushButton("⏹ Stop")
        self._stop_btn.clicked.connect(self._on_stop)
        controls.addWidget(self._play_btn)
        controls.addWidget(self._pause_btn)
        controls.addWidget(self._stop_btn)

        controls.addWidget(QLabel("Speed"))
        self._speed_combo = QComboBox()
        for rate in _PLAYBACK_RATES:
            self._speed_combo.addItem(f"{rate}×", rate)
        self._speed_combo.setCurrentIndex(_PLAYBACK_RATES.index(1.0))
        self._speed_combo.activated.connect(self._on_speed)
        controls.addWidget(self._speed_combo)
        controls.addStretch(1)
        self._fullscreen_btn = QPushButton("⛶ Full screen")
        self._fullscreen_btn.clicked.connect(self._toggle_fullscreen)
        controls.addWidget(self._fullscreen_btn)
        self._controls_widget = QWidget()
        self._controls_widget.setLayout(controls)
        main.addWidget(self._controls_widget)

        # Seek row
        seek_row = QHBoxLayout()
        seek_row.setContentsMargins(0, 0, 0, 0)
        self._seek_slider = QSlider(Qt.Orientation.Horizontal)
        self._seek_slider.setRange(0, 0)
        self._seek_slider.sliderPressed.connect(self._on_seek_pressed)
        self._seek_slider.sliderReleased.connect(self._on_seek_released)
        seek_row.addWidget(self._seek_slider, stretch=1)
        self._time_label = QLabel("00:00 / 00:00")
        seek_row.addWidget(self._time_label)
        self._seek_widget = QWidget()
        self._seek_widget.setLayout(seek_row)
        main.addWidget(self._seek_widget)

        # Non-modal status line (connection state, transient messages).
        self._status_label = QLabel("Connecting to server…")
        self._status_label.setStyleSheet("color: gray;")
        main.addWidget(self._status_label)

        root.addLayout(main, stretch=1)
        self._install_shortcuts()

    def _section_label(self, text: str) -> QLabel:
        label = QLabel(text)
        font = label.font()
        font.setBold(True)
        label.setFont(font)
        return label

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        return line

    def _create_player(self) -> VlcController | None:
        # winId() forces creation of a native window handle for VLC to draw on.
        handle = int(self._video_frame.winId())
        try:
            return VlcController(handle)
        except VlcUnavailableError as exc:
            QMessageBox.critical(self, "VLC not available", str(exc))
            return None

    # ----------------------------------------------------------- Fullscreen
    def _install_shortcuts(self) -> None:
        for key in ("F", "F11"):
            QShortcut(QKeySequence(key), self, self._toggle_fullscreen)
        QShortcut(QKeySequence("Escape"), self, self._exit_fullscreen)

    def _toggle_fullscreen(self) -> None:
        self._set_fullscreen(not self._is_fullscreen)

    def _exit_fullscreen(self) -> None:
        if self._is_fullscreen:
            self._set_fullscreen(False)

    def _set_fullscreen(self, enabled: bool) -> None:
        """Expand the video to fill the screen, hiding the surrounding chrome."""
        self._is_fullscreen = enabled
        # Hide/show everything except the video surface.
        for widget in (
            self._sidebar_widget,
            self._controls_widget,
            self._seek_widget,
            self._status_label,
        ):
            widget.setVisible(not enabled)
        self._fullscreen_btn.setText("⛶ Exit full screen" if enabled else "⛶ Full screen")
        if enabled:
            self.showFullScreen()
        else:
            self.showNormal()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self._video_frame and event.type() == QEvent.Type.MouseButtonDblClick:
            self._toggle_fullscreen()
            return True
        return super().eventFilter(obj, event)

    def _wire_signals(self) -> None:
        self._ws.connected.connect(self._on_connected)
        self._ws.disconnected.connect(self._on_disconnected)
        self._ws.message_received.connect(self._on_message)
        self._ws.error.connect(self._on_transport_error)

    # -------------------------------------------------------------- Folder
    def _on_browse(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Select media folder")
        if directory:
            self._set_folder(directory)

    def _set_folder(self, directory: str) -> None:
        self._folder = FolderService(directory)
        self._folder_label.setText(directory)
        config.save_last_folder(directory)
        if self._engine is not None:
            self._engine.set_folder(self._folder)
        self._reload_videos()

    def _reload_videos(self) -> None:
        self._video_list.clear()
        if self._folder is None:
            return
        for video in self._folder.scan():
            item = QListWidgetItem(f"▶ {video.relative_path}")
            item.setData(Qt.ItemDataRole.UserRole, video.relative_path)
            self._video_list.addItem(item)

    # ---------------------------------------------------------------- Room
    def _on_create_room(self) -> None:
        from shared import protocol

        self._pending_join = None
        self._ws.send(protocol.create())

    def _on_join_room(self) -> None:
        from shared import protocol

        code = self._room_input.text().strip().upper()
        if not code:
            self._show_notice("Enter a room code to join.")
            return
        self._pending_join = code
        self._ws.send(protocol.join(code))

    # ------------------------------------------------------------ Playback
    def _require_engine(self) -> SyncEngine | None:
        if self._engine is None:
            self._show_notice("Playback is unavailable (VLC not loaded).")
        return self._engine

    def _on_video_activated(self, item: QListWidgetItem) -> None:
        engine = self._require_engine()
        if engine is not None:
            engine.local_open(str(item.data(Qt.ItemDataRole.UserRole)))

    def _on_play(self) -> None:
        engine = self._require_engine()
        if engine is not None:
            engine.local_play()

    def _on_pause(self) -> None:
        engine = self._require_engine()
        if engine is not None:
            engine.local_pause()

    def _on_stop(self) -> None:
        engine = self._require_engine()
        if engine is not None:
            engine.local_stop()

    def _on_speed(self, _index: int) -> None:
        engine = self._require_engine()
        if engine is not None:
            engine.local_speed(float(self._speed_combo.currentData()))

    def _on_seek_pressed(self) -> None:
        self._seeking = True

    def _on_seek_released(self) -> None:
        self._seeking = False
        engine = self._require_engine()
        if engine is not None:
            engine.local_seek(float(self._seek_slider.value()))

    # ------------------------------------------------------- WS callbacks
    def _on_connected(self) -> None:
        # On (re)connect, resume the room we were in, if any.
        from shared import protocol

        self._status_label.setText("Connected to server")
        if self._room is not None:
            self._ws.send(protocol.join(self._room))
        elif self._pending_join is not None:
            self._ws.send(protocol.join(self._pending_join))

    def _on_disconnected(self) -> None:
        self._status_label.setText("Disconnected — reconnecting…")
        if self._room is not None:
            self._partner_label.setText("⚪ Reconnecting…")

    def _on_transport_error(self, text: str) -> None:
        # Transport errors are frequent during reconnect; show them quietly in
        # the status line rather than interrupting with a modal dialog.
        self._status_label.setText(f"Server: {text}")

    def _on_message(self, message: dict[str, Any]) -> None:
        msg_type = message.get("type")

        if msg_type == MessageType.ROOM_CREATED:
            self._room = str(message["room"])
            self._room_input.setText(self._room)
            self._start_session(is_host=True)
            self._partner_label.setText("⚪ Waiting for partner…")
        elif msg_type == MessageType.JOINED:
            self._room = str(message["room"])
            self._pending_join = None
            self._start_session(is_host=bool(message.get("is_host")))
            if message.get("peer_present"):
                self._partner_label.setText("🟢 Connected")
            else:
                self._partner_label.setText("⚪ Waiting for partner…")
        elif msg_type == MessageType.PEER_JOINED:
            self._partner_label.setText("🟢 Connected")
        elif msg_type == MessageType.PEER_LEFT:
            self._partner_label.setText("🔴 Partner left")
        elif msg_type == MessageType.ERROR:
            self._pending_join = None
            self._show_notice(str(message.get("message", "Server error")))
        elif msg_type in RELAY_TYPES and self._engine is not None:
            self._engine.apply_remote(message)

    def _start_session(self, *, is_host: bool) -> None:
        if self._engine is not None:
            self._engine.set_host(is_host)
            if self._folder is not None:
                self._engine.set_folder(self._folder)
            self._engine.start()

    # ------------------------------------------------------------ Feedback
    def _on_remote_opened(self, relative_path: str) -> None:
        self.setWindowTitle(f"Watch Together — {relative_path}")

    def _show_notice(self, text: str) -> None:
        QMessageBox.information(self, "Watch Together", text)

    def _update_position(self) -> None:
        if self._player is None or not self._player.has_media():
            return
        length = self._player.length()
        position = self._player.position()
        if length > 0 and self._seek_slider.maximum() != int(length):
            self._seek_slider.setRange(0, int(length))
        if not self._seeking:
            self._seek_slider.blockSignals(True)
            self._seek_slider.setValue(int(position))
            self._seek_slider.blockSignals(False)
        self._time_label.setText(
            f"{_format_time(position)} / {_format_time(length)}"
        )

    # ----------------------------------------------------------- Lifecycle
    def closeEvent(self, event: Any) -> None:  # noqa: N802 (Qt signature)
        self._ws.close()
        if self._player is not None:
            self._player.release()
        super().closeEvent(event)
