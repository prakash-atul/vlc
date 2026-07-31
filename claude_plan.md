Watch Together — Implementation Plan

     Context

     Greenfield build. The repo currently contains only project_scope.md. Goal: a
     cross-platform desktop app where two people with identical local video files
     watch in sync. Only lightweight JSON control messages cross the network — no
     video is ever streamed, uploaded, or transferred. A tiny FastAPI server relays
     messages between the two participants of a room; each client plays its own local
     file via an embedded VLC engine.

     Decisions confirmed with the user:
     - VLC control = python-vlc (libvlc), embedded into the PySide6 window
     (event-driven, precise, no HTTP/subprocess/polling). Deviates from the scope's
     HTTP-API choice by request.
     - Build the full end-to-end app this session (all phases), runnable and
     testable locally between two client instances.

     Architectural refinements over the raw scope

     - Client transport = QWebSocket (PySide6.QtWebSockets) instead of
     asyncio/websockets. Rides the Qt event loop, emits signals — no qasync
     bridging. All client work runs on Qt timers/signals.
     - Server is an opaque relay: parses only create/join; every playback
     message is forwarded to the peer verbatim, never inspected.
     - Host-authoritative drift sync: both peers may issue explicit actions
     (open/play/pause/seek/stop/speed), all relayed. Only the host emits the
     periodic 1 s sync; the guest self-corrects when drift > 300 ms. This
     avoids the oscillation of two peers correcting each other.
     - Commands originate from UI actions only, never from VLC state-change
     events, guarded by an _applying_remote flag → no echo loops.
     - Rename client/vlc/ → client/player/ so the package doesn't shadow the
     import vlc (python-vlc) module. Client subpackages: player/, net/,
     sync/, services/, models/, ui/.

     Project layout

     watch_together/
     ├── shared/
     │   ├── __init__.py
     │   ├── protocol.py      # message types (enum) + typed builders/parsers
     │   └── constants.py     # SYNC_INTERVAL, DRIFT_THRESHOLD, HEARTBEAT_*, code len
     ├── backend/
     │   ├── requirements.txt
     │   └── app/
     │       ├── __init__.py
     │       ├── main.py          # FastAPI app + /ws route + /health
     │       ├── config.py        # settings (env-driven)
     │       ├── models.py        # Participant, Room
     │       ├── room_manager.py  # RoomManager (async-lock protected)
     │       └── websocket.py     # connection lifecycle, create/join, relay, cleanup
     ├── client/
     │   ├── requirements.txt
     │   ├── __init__.py
     │   ├── main.py              # QApplication bootstrap + wiring
     │   ├── config.py            # server URL, QSettings (last folder only)
     │   ├── models/…             # VideoItem, RoomState, PlaybackState
     │   ├── player/controller.py # VlcController (python-vlc wrapper, embed hwnd)
     │   ├── net/ws_client.py     # QWebSocket wrapper -> Qt signals, reconnect
     │   ├── sync/engine.py       # SyncEngine: action->msg, msg->apply, drift, heartbeat
     │   ├── services/folder.py   # recursive scan for video files, path resolution
     │   └── ui/main_window.py    # full UI + embedded video frame
     ├── docs/
     │   ├── architecture.md      # diagrams (component/sequence/class), data flow
     │   └── deployment.md        # Nginx WSS + systemd + certbot for vlc.wily.in
     ├── tests/
     │   └── test_room_manager.py # pure-logic unit tests
     └── README.md

     Run without packaging: launch from repo root as modules so import shared works
     for both sides — python -m backend.app.main and python -m client.main.

     WebSocket protocol (shared/protocol.py)

     Control (client→server, server→client):
     - create → server replies room_created {room}
     - join {room} → server replies joined {room, is_host, peer_present};
     notifies the other side peer_joined
     - error {code, message} (room not found / room full / bad message)
     - peer_joined / peer_left

     Relay (client→server→peer, forwarded verbatim):
     - open {file} — relative path e.g. "Marvel/IronMan.mp4" (never absolute)
     - play {position} · pause {position} · seek {position} · stop
     - speed {rate}
     - sync {position, playing, rate} — host only, every 1 s
     - heartbeat

     Each message = a small typed structure with encode()/decode() helpers so both
     sides share one source of truth. Server only reads type for create/join;
     all other types are relayed as raw text.

     Component responsibilities

     backend/app/room_manager.py — RoomManager: create_room() (generates a
     unique code, ROOM_CODE_LEN chars A–Z0–9), join_room(code, participant)
     (validates existence + < MAX_PARTICIPANTS), remove(participant) (notifies
     peer, deletes room when empty), get(code). Guarded by asyncio.Lock.

     backend/app/websocket.py — per-connection loop: accept → await create/join
     → then relay any received text to the room peer via room.other(participant).
     On disconnect/exception, call RoomManager.remove and notify peer peer_left.
     Dead-connection detection via WebSocket close events + client heartbeats.

     client/player/controller.py — VlcController wrapping vlc.MediaPlayer.
     Methods: open(abs_path), play/pause/stop, seek(seconds), set_rate(rate),
     position()->float, length()->float, is_playing()->bool. Embeds video via
     set_hwnd(int(widget.winId())) on Windows (set_xwindow/set_nsobject guarded
     for Linux/macOS). Detects libvlc load failure at startup → dialog with install
     hint.

     client/net/ws_client.py — WsClient over QWebSocket: connect(url),
     send(message), signals connected, disconnected, message_received(dict),
     error(str). Auto-reconnect with capped backoff via QTimer; on reconnect,
     re-issues the stored join {room} so the session resumes.

     client/sync/engine.py — SyncEngine ties UI ↔ VLC ↔ WS:
     - Local UI action → build message, ws.send, and apply to VLC locally.
     - Incoming relay message → set _applying_remote=True, apply to VLC, clear flag
     (no re-emit). open resolves the relative path inside this client's root.
     - QTimer 1 s: host sends sync {position, playing, rate}.
     - Guest on sync: match playing/rate; if abs(local_pos - host_pos) > 0.3
     → seek(host_pos) (300 ms threshold absorbs network latency).
     - QTimer heartbeat every HEARTBEAT_INTERVAL.

     client/services/folder.py — recursive scan of the chosen root for known video
     extensions (.mp4 .mkv .avi .mov .webm .m4v …), returns sorted relative
     paths (POSIX-style separators for wire consistency). resolve(root, rel)→ abs
     path; validate existence before open, else surface a non-fatal UI notice.

     client/ui/main_window.py — the scope's layout: Browse + current-folder label;
     room-code input with Create/Join; partner status (🟢/⚪); video QListWidget
     (double-click = open locally + send open); embedded video frame; Play/Pause/Stop
     transport; seek slider + mm:ss / mm:ss position label (updated by a QTimer
     polling VlcController.position()).

     Data flow — "open a video"

     1. User double-clicks Marvel/IronMan.mp4 → resolve to root/Marvel/IronMan.mp4.
     2. Local VlcController.open() plays it; UI updates.
     3. Send {type:"open", file:"Marvel/IronMan.mp4"}.
     4. Server relays to the peer.
     5. Peer resolves inside its own root, opens in its VLC under _applying_remote
     (no echo). Missing file → local notice, no crash.

     Error handling & lifecycle

     - Room full / not found / malformed → server error; client shows dialog.
     - Missing local file on open → non-fatal notice.
     - libvlc missing → startup dialog with install instructions.
     - WS drop → status indicator ⚪ + backoff reconnect + auto-rejoin room.
     - Room is memory-only; empty room auto-destroyed; server restart clears all
     (acceptable per scope).

     Library APIs to confirm during implementation (via Context7)

     - python-vlc: MediaPlayer, set_hwnd, set_time/get_time, set_rate,
     get_state, event manager.
     - PySide6.QtWebSockets.QWebSocket: signal names, sendTextMessage, states.
     - FastAPI/Starlette WebSocket: accept, receive_text, send_text, disconnect
     exception handling.

     Verification

     - Unit: tests/test_room_manager.py — create → unique code, join (2nd ok,
     3rd rejected), remove → peer notified + empty room destroyed. Run pytest.
     - Backend up: python -m backend.app.main; GET /health returns ok; connect
     a WS client, create, confirm room_created.
     - Manual E2E (single machine): start server; launch two python -m client.main
     instances, each pointed at a folder containing the same relative file. Create a
     room in A, join with the code in B (both show 🟢). Double-click a video in A →
     both play the same local file. Verify pause, seek, and speed propagate, and that
     an induced drift on the guest self-corrects within ~1 s.
     - Deployment: docs/deployment.md provides Nginx WSS reverse-proxy +
     systemd + certbot for vlc.wily.in (documented, not executed here).

     Build order

     1. shared/ (protocol + constants) — the contract both sides depend on.
     2. backend/ (models → room_manager → websocket → main) + tests/.
     3. client/ core: config, models, player/controller, net/ws_client.
     4. client/ UI + services/folder + sync/engine; wire in main.py.
     5. docs/ (architecture + deployment) and README.md.

● Plan approved. Let me build it. Starting with the shared contract, then backend, then client, docs, and tests.