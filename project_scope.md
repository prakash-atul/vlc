# Watch Together - System Design Prompt

I want to build a **cross-platform desktop application** called **Watch Together** using **Python**.

The purpose of the application is **NOT to stream videos**. Both users already have identical video files stored locally on their own laptops. The application should only synchronize playback commands.

---

# Objective

If I press **Play** on my laptop, my partner's laptop should also play the same local video.

If I:

- Pause
- Seek
- Stop
- Change playback speed

the same action should happen on my partner's laptop.

Only lightweight control messages should travel over the internet.

**Video files must never be uploaded, streamed, or transferred.**

---

# Technology Stack

## Backend

- Python
- FastAPI
- WebSockets

## Desktop Client

- Python
- PySide6
- VLC Media Player
- VLC HTTP API (preferred over RC)

## Deployment

- AWS EC2
- Nginx
- HTTPS/WSS
- Domain: `vlc.wily.in`

---

# Design Principles

The application should be:

- Lightweight
- Fast
- Simple
- Modular
- Easy to maintain

No unnecessary complexity.

---

# Constraints

Do **NOT** implement:

- User authentication
- Login
- Registration
- OAuth
- JWT
- User profiles
- Analytics
- Chat
- Video upload
- Video streaming
- File synchronization
- Cloud storage
- Persistent room history

This application only synchronizes playback.

---

# Room System

Users connect using a room code.

Example:

**Host**

```
Create Room

Room Code

ABC123
```

**Partner**

```
Join Room

ABC123
```

If two users enter the same room code they become connected.

Rules:

- Maximum 2 participants
- No spectators
- Room exists only while users are connected
- When both disconnect, automatically destroy the room
- If the server restarts, all rooms disappear (acceptable)

---

# Room Storage

Do **NOT** use:

- Redis
- SQLite
- PostgreSQL
- MongoDB

Store rooms only in memory.

Example:

```python
rooms = {
    "ABC123": Room(...)
}
```

Use a clean `RoomManager` class instead of a global dictionary.

---

# Folder Selection

Each user selects a local root folder.

Example

User A

```
D:\Movies
```

User B

```
E:\Videos
```

Suppose both folders contain

```
Marvel/
    IronMan.mp4
```

Only send

```
Marvel/IronMan.mp4
```

Never send absolute paths.

Each client should resolve the relative path inside its own root directory.

---

# VLC Integration

Use VLC as the playback engine.

Control VLC using the HTTP API.

Required features:

- Open video
- Play
- Pause
- Stop
- Seek
- Playback speed
- Current playback position
- Duration

Do **NOT** build a custom media player.

---

# Synchronization

Supported synchronized actions:

- Open
- Play
- Pause
- Stop
- Seek
- Playback speed

Every second each client should send:

```json
{
  "type": "sync",
  "position": 123.42,
  "playing": true
}
```

If playback differs by more than approximately **300 ms**, automatically seek the receiving client to the correct position.

---

# WebSocket Protocol

Design a clean JSON protocol.

Example messages.

Open

```json
{
  "type": "open",
  "file": "Marvel/IronMan.mp4"
}
```

Play

```json
{
  "type": "play",
  "position": 125.3
}
```

Pause

```json
{
  "type": "pause",
  "position": 125.3
}
```

Seek

```json
{
  "type": "seek",
  "position": 240.5
}
```

Stop

```json
{
  "type": "stop"
}
```

Sync

```json
{
  "type": "sync",
  "position": 240.4,
  "playing": true
}
```

Heartbeat

```json
{
  "type": "heartbeat"
}
```

Feel free to improve the protocol while keeping it simple.

---

# Desktop UI

```
---------------------------------------

Watch Together

Folder

[ Browse ]

Current Folder

D:\Movies

---------------------------------------

Room

Room Code

[____________]

[ Create Room ]

[ Join Room ]

---------------------------------------

Partner

🟢 Connected

---------------------------------------

Videos

▶ movie1.mp4

▶ movie2.mp4

▶ anime01.mkv

---------------------------------------

Play

Pause

Stop

Current Position

01:23 / 45:18

---------------------------------------
```

Double-clicking a video should:

- Open it locally in VLC
- Notify the partner to open the same relative file

---

# Server Responsibilities

The backend should only:

- Create rooms
- Join rooms
- Relay WebSocket messages
- Limit room size to 2
- Remove empty rooms
- Detect dead connections
- Handle reconnects gracefully

The backend should **never** inspect video files.

---

# Suggested Project Structure

```
watch-together/

backend/
│
├── app/
│   ├── main.py
│   ├── room_manager.py
│   ├── websocket.py
│   ├── protocol.py
│   ├── models.py
│   └── config.py
│
└── requirements.txt


client/
│
├── main.py
├── ui/
├── vlc/
├── websocket/
├── sync/
├── services/
├── models/
└── resources/


shared/
│
├── protocol.py
└── constants.py


docs/
```

---

# Architecture Requirements

Before writing code, design the complete system.

I want:

1. High-level architecture
2. Component diagram
3. Sequence diagrams
4. Class diagrams
5. Folder structure
6. WebSocket protocol
7. Data flow
8. Synchronization algorithm
9. Error handling strategy
10. Reconnection strategy
11. Room lifecycle
12. VLC integration strategy

---

# Coding Standards

- Python 3.12+
- Type hints everywhere
- SOLID principles where appropriate
- Clean Architecture
- Separation of concerns
- Modular design
- Well-documented code
- No unnecessary abstractions
- Production-quality code

---

# Development Approach

Implement the project incrementally.

Suggested phases:

## Phase 1

- Overall architecture
- Backend design
- Client design
- Communication protocol

## Phase 2

- Room manager
- WebSocket server
- Room lifecycle

## Phase 3

- VLC controller
- HTTP API integration

## Phase 4

- Desktop UI
- Folder scanning
- Video listing

## Phase 5

- Synchronization engine
- Drift correction
- Playback control

## Phase 6

- Integration
- Testing
- Packaging

Do **NOT** jump directly into coding.

Start by reviewing the architecture, identifying potential improvements, and proposing any simplifications before implementation.