"""Thin, typed wrapper around a python-vlc ``MediaPlayer``.

The rest of the app speaks in **seconds** and simple verbs (play/pause/seek/…);
this class is the only place that knows about libvlc, milliseconds, and native
window handles. That keeps the sync engine and UI free of VLC details and makes
the playback engine swappable in principle.
"""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

try:
    import vlc  # python-vlc
except (ImportError, OSError) as exc:  # OSError => libvlc shared lib missing
    vlc = None  # type: ignore[assignment]
    _IMPORT_ERROR: Exception | None = exc
else:
    _IMPORT_ERROR = None


class VlcUnavailableError(RuntimeError):
    """Raised when libvlc / python-vlc cannot be loaded."""


class VlcController:
    """Controls a single embedded VLC media player.

    Parameters
    ----------
    window_handle:
        The native window id of the widget VLC should render into
        (``int(widget.winId())``).
    """

    def __init__(self, window_handle: int) -> None:
        if vlc is None:
            raise VlcUnavailableError(
                "Could not load libvlc. Install VLC media player "
                "(https://www.videolan.org) and the 'python-vlc' package."
            ) from _IMPORT_ERROR

        self._instance: "vlc.Instance" = vlc.Instance()
        self._player: "vlc.MediaPlayer" = self._instance.media_player_new()
        self._bind_window(window_handle)

    # -- window embedding --------------------------------------------------
    def _bind_window(self, handle: int) -> None:
        if sys.platform.startswith("win"):
            self._player.set_hwnd(ctypes.c_void_p(handle))
        elif sys.platform == "darwin":
            self._player.set_nsobject(ctypes.c_void_p(handle))
        else:  # Linux / X11
            self._player.set_xwindow(handle)

    # -- transport ---------------------------------------------------------
    def open(self, path: str | Path) -> None:
        """Load ``path`` and begin playback."""
        media = self._instance.media_new(str(path))
        self._player.set_media(media)
        self._player.play()

    def play(self) -> None:
        self._player.set_pause(0)

    def pause(self) -> None:
        self._player.set_pause(1)

    def stop(self) -> None:
        self._player.stop()

    def seek(self, seconds: float) -> None:
        """Jump to an absolute position, in seconds."""
        self._player.set_time(max(0, int(seconds * 1000)))

    def set_rate(self, rate: float) -> None:
        self._player.set_rate(float(rate))

    # -- state -------------------------------------------------------------
    def position(self) -> float:
        """Current playback time in seconds (0.0 if unknown)."""
        ms = self._player.get_time()
        return ms / 1000.0 if ms and ms > 0 else 0.0

    def length(self) -> float:
        """Total media length in seconds (0.0 if unknown)."""
        ms = self._player.get_length()
        return ms / 1000.0 if ms and ms > 0 else 0.0

    def rate(self) -> float:
        return float(self._player.get_rate())

    def is_playing(self) -> bool:
        return bool(self._player.is_playing())

    def has_media(self) -> bool:
        return self._player.get_media() is not None

    # -- lifecycle ---------------------------------------------------------
    def release(self) -> None:
        """Release native resources (call on shutdown)."""
        self._player.stop()
        self._player.release()
        self._instance.release()
