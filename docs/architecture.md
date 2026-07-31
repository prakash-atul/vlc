# Watch Together — Architecture

## 1. High-level architecture

Two desktop clients each play their **own local copy** of a video. A tiny
stateless relay server forwards small JSON control messages between the two
participants of a room. **No video data ever leaves a machine.**

```
   Laptop A                         Server (EC2)                    Laptop B
 ┌───────────┐   WSS control msgs  ┌──────────────┐  WSS control msgs ┌───────────┐
 │  Client A │◀───────────────────▶│ FastAPI relay│◀─────────────────▶│  Client B │
 │  + VLC    │                     │ RoomManager  │                   │  + VLC    │
 └─────┬─────┘                     └──────────────┘                   └─────┬─────┘
       │ plays D:\Movies\...             (in-memory rooms)                  │ plays E:\Videos\...
   local file                                                          local file
```

## 2. Component diagram

```
shared/                     backend/app/                 client/
┌────────────┐              ┌───────────────┐            ┌──────────────────────────┐
│ protocol   │◀── imports ──│ websocket.py  │            │ ui/main_window.py        │
│ constants  │              │ room_manager  │            │   owns & wires everything│
└────────────┘              │ models.py     │            │   ├─ net/ws_client (QWS) │
       ▲                    │ main.py       │            │   ├─ sync/engine         │
       └──────── imports ───┼───────────────┼── imports ─│   ├─ player/controller   │
                            └───────────────┘            │   └─ services/folder     │
                                                         └──────────────────────────┘
```

- **shared** — the wire contract (`protocol.py`) and tunables (`constants.py`),
  imported by both sides so they can never disagree.
- **backend** — an opaque relay: it interprets only `create`/`join`; all
  playback messages are forwarded to the peer untouched.
- **client** — Qt UI owning a `WsClient` (QWebSocket), a `SyncEngine`, a
  `VlcController` (embedded libvlc), and a `FolderService`.

## 3. Sequence diagrams

### Create / join a room
```
A → Server : create
Server → A : room_created {ABC123}      (A becomes host)
B → Server : join {ABC123}
Server → B : joined {is_host:false, peer_present:true}
Server → A : peer_joined
```

### Open + play a video
```
User A double-clicks "Marvel/IronMan.mp4"
A: VlcController.open(D:\Movies\Marvel\IronMan.mp4)   (local)
A → Server → B : open {file:"Marvel/IronMan.mp4"}
B: resolve inside E:\Videos → open(E:\Videos\Marvel\IronMan.mp4)  (under _applying_remote)
A → Server → B : play {position}
B: seek+play   (no echo — remote application never re-sends)
```

### Drift correction (host-authoritative)
```
every 1s:  A(host) → Server → B : sync {position, playing, rate}
B: if |B.position − A.position| > 0.3s → B.seek(A.position)
   match playing state and rate
(guest never broadcasts sync → no oscillation)
```

### Disconnect
```
B socket closes
Server: RoomManager.remove(B) → room still has A
Server → A : peer_left
(if A also leaves → room deleted from memory)
```

## 4. Class diagram (essentials)

```
RoomManager                       Room                     Participant
 ─ _rooms: dict[str,Room]          ─ code: str              ─ connection
 ─ _lock: asyncio.Lock            ─ participants: list      ─ is_host: bool
 + create_room(p) -> Room         + add/remove/other        ─ id: str
 + join_room(code,p) -> Room      + is_full / is_empty
 + remove(code,p) -> Room|None

SyncEngine                        VlcController             WsClient (QObject)
 ─ player, ws, folder              ─ _instance,_player       signals: connected,
 ─ _is_host, _applying_remote      + open/play/pause/stop      disconnected,
 + local_*()  (UI → peer)          + seek/set_rate            message_received(dict),
 + apply_remote(msg) (peer→local)  + position/length/rate     error(str)
 + _broadcast_sync() (host, 1s)    + is_playing/has_media    + open/send/close
```

## 5. Folder structure

See the repository tree in `README.md`.

## 6. WebSocket protocol

Defined once in `shared/protocol.py`. Control: `create`, `join`,
`room_created`, `joined`, `peer_joined`, `peer_left`, `error`. Relayed
verbatim: `open`, `play`, `pause`, `seek`, `stop`, `speed`, `sync`,
`heartbeat`. Every message is a flat JSON object with a `type` field.

## 7. Data flow

UI action → `SyncEngine.local_*` → (apply to `VlcController`) + (`WsClient.send`)
→ Server relay → peer `WsClient.message_received` → `SyncEngine.apply_remote`
→ `VlcController`. Positions cross the wire in **seconds**; the controller
converts to/from libvlc milliseconds internally.

## 8. Synchronisation algorithm

- Explicit actions (open/play/pause/seek/stop/speed) are peer-to-peer and
  applied immediately on receipt, seeking to the sender's reported position.
- The **host** broadcasts `sync {position, playing, rate}` every
  `SYNC_INTERVAL_SECONDS` (1 s). The **guest** re-seeks only when drift exceeds
  `DRIFT_THRESHOLD_SECONDS` (0.3 s) and matches play state + rate. The guest
  never broadcasts `sync`, eliminating correction feedback loops.

## 9. Error handling

| Situation                         | Handling                                        |
|-----------------------------------|-------------------------------------------------|
| Malformed frame                   | Server drops it; client ignores undecodable     |
| Join unknown / full room          | Server `error {code}` → client modal dialog     |
| Peer opened a file you don't have | Non-modal notice; local player unchanged        |
| libvlc / VLC missing              | Startup dialog with install instructions        |
| Transport error / server down     | Non-modal status line + auto-reconnect          |

## 10. Reconnection strategy

`WsClient` reconnects with capped exponential backoff
(`RECONNECT_INITIAL_DELAY_SECONDS` → `RECONNECT_MAX_DELAY_SECONDS`). On
reconnect it re-sends `join {current_room}`; if the room still exists the
session resumes, otherwise the server returns an `error` and the client returns
to idle.

## 11. Room lifecycle

A room is created on `create`, holds at most `MAX_PARTICIPANTS` (2), and is
deleted the instant it becomes empty. All state is in memory — a server restart
clears every room (acceptable by design).

## 12. VLC integration strategy

`python-vlc` (libvlc) is embedded directly into the Qt video frame via
`set_hwnd` (Windows) / `set_xwindow` (X11) / `set_nsobject` (macOS). This gives
precise, event-driven control with no HTTP polling or subprocess management.
`VlcController` is the only module aware of libvlc, keeping the engine
replaceable.
