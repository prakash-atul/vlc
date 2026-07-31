# Watch Together

Watch the same **local** video in perfect sync with one other person. Both of
you already have the file on your own laptop — only tiny JSON control messages
(play / pause / seek / speed / open) travel over the internet. **No video is
ever streamed, uploaded, or transferred.**

- **Backend:** FastAPI + WebSockets — a stateless, in-memory relay.
- **Client:** PySide6 desktop app with an embedded VLC engine (`python-vlc`).
- **Rooms:** 2 people, memory-only, auto-destroyed when empty.

See [`docs/architecture.md`](docs/architecture.md) for the full design and
[`docs/deployment.md`](docs/deployment.md) for hosting on `vlc.wily.in`.

## Project layout

```
watch_together/
├── shared/          # protocol + constants (imported by both sides)
├── backend/app/     # FastAPI relay: main, websocket, room_manager, models, config
├── client/          # PySide6 client: ui, sync, player (VLC), net (QWebSocket), services
├── tests/           # room manager, relay, and folder-service tests
└── docs/            # architecture + deployment
```

## Prerequisites

- Python 3.12+
- [VLC media player](https://www.videolan.org/) installed (provides libvlc for
  the client).

## Setup

Run everything **from the repository root** so `import shared` resolves.

```powershell
# Backend
pip install -r backend/requirements.txt

# Client
pip install -r client/requirements.txt
```

## Run

### 1. Start the relay server

```powershell
python -m backend.app.main          # serves ws://localhost:8000/ws
```

Health check: `http://localhost:8000/health`.

### 2. Start a client (once per person)

By default the client connects to the hosted relay at `wss://vlc.wily.in/ws`,
so no configuration is needed:

```powershell
python -m client.main
```

To use a relay you run yourself (e.g. the local server from step 1), override
the endpoint:

```powershell
$env:WATCH_TOGETHER_WS_URL = "ws://localhost:8000/ws"
python -m client.main
```

## Usage

1. **Browse** to your media folder on each laptop (the folders may live at
   different paths — only relative paths are shared).
2. One person clicks **Create Room** and shares the 6-character code.
3. The other types the code and clicks **Join Room**. Both show 🟢 Connected.
4. **Double-click a video** — it opens locally in VLC on both machines.
5. Play / Pause / Stop / Seek / Speed are mirrored. If a follower drifts more
   than 0.3 s from the host, it re-seeks automatically.
6. **Full screen:** click **⛶ Full screen**, press **F** / **F11**, or
   double-click the video. Press **Esc** (or any of those again) to exit. Full
   screen is local to each viewer and is not synchronized.

## Configuration

| Variable                  | Side    | Default                  | Meaning                    |
|---------------------------|---------|--------------------------|----------------------------|
| `WATCH_TOGETHER_WS_URL`   | client  | `wss://vlc.wily.in/ws`   | Relay endpoint             |
| `WATCH_TOGETHER_PORT`     | backend | `8000`                   | Server port                |
| `WATCH_TOGETHER_HOST`     | backend | `0.0.0.0`                | Server bind address        |
| `WATCH_TOGETHER_CORS`     | backend | `*`                      | Allowed CORS origins       |

## Tests

```powershell
pip install pytest pytest-asyncio httpx
python -m pytest
```

Covers room lifecycle (`RoomManager`), the WebSocket relay end-to-end (two
concurrent clients), and folder scanning / safe path resolution.
