"""Tunable constants shared across the backend and the desktop client.

Keeping these in one place guarantees both sides agree on timing and limits
without a network round-trip to negotiate them.
"""

from __future__ import annotations

# --- Room rules -----------------------------------------------------------
ROOM_CODE_LENGTH: int = 6
"""Number of characters in a generated room code."""

ROOM_CODE_ALPHABET: str = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
"""Unambiguous alphabet for room codes (no 0/O, 1/I confusion)."""

MAX_PARTICIPANTS: int = 2
"""Hard cap on participants per room."""

# --- Synchronisation timing ----------------------------------------------
SYNC_INTERVAL_SECONDS: float = 1.0
"""How often the host broadcasts its authoritative playback position."""

DRIFT_THRESHOLD_SECONDS: float = 0.3
"""If the guest is off from the host by more than this, it re-seeks."""

# --- Liveness -------------------------------------------------------------
HEARTBEAT_INTERVAL_SECONDS: float = 15.0
"""How often a client sends a heartbeat while connected."""

# --- Client reconnect -----------------------------------------------------
RECONNECT_INITIAL_DELAY_SECONDS: float = 1.0
RECONNECT_MAX_DELAY_SECONDS: float = 15.0

# --- Networking defaults --------------------------------------------------
DEFAULT_WS_URL: str = "wss://vlc.wily.in/ws"
"""Default server endpoint; override via the WATCH_TOGETHER_WS_URL env var
(e.g. ``ws://localhost:8000/ws`` when running the relay locally)."""

# --- Media ----------------------------------------------------------------
VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".flv", ".wmv", ".mpg", ".mpeg"}
)
"""File extensions treated as playable videos when scanning a folder."""
