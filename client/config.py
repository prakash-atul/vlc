"""Client configuration and lightweight persistence.

The only thing persisted is the last-selected media folder (a convenience, not
room history) via ``QSettings``. The server URL comes from the environment so
the same build works against localhost or the deployed ``vlc.wily.in`` relay.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings

from shared.constants import DEFAULT_WS_URL

_ORG = "WatchTogether"
_APP = "WatchTogether"


def server_url() -> str:
    """WebSocket URL of the relay server."""
    return os.getenv("WATCH_TOGETHER_WS_URL", DEFAULT_WS_URL)


def load_last_folder() -> str:
    settings = QSettings(_ORG, _APP)
    value = settings.value("last_folder", "")
    return str(value) if value else ""


def save_last_folder(path: str) -> None:
    settings = QSettings(_ORG, _APP)
    settings.setValue("last_folder", path)
