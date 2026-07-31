"""FastAPI application: exposes the WebSocket relay and a health endpoint.

Run locally with::

    python -m backend.app.main

or via uvicorn directly::

    uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .room_manager import RoomManager
from .websocket import handle_connection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = FastAPI(title="Watch Together Relay", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.cors_origins == "*" else settings.cors_origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

# A single RoomManager instance owns all room state for the process.
rooms = RoomManager()


@app.get("/health")
async def health() -> dict[str, object]:
    """Liveness probe; also reports the number of active rooms."""
    return {"status": "ok", "rooms": rooms.room_count}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await handle_connection(ws, rooms)


def main() -> None:
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
