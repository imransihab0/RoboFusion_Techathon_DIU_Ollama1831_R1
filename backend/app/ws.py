"""WebSocket connection manager — pushes live state to every dashboard (TC12a).

Any state change (a zone escalating, an ack, an override, a recovery) calls
`broadcast()`, so dashboards update without a manual refresh. A reconnecting
browser immediately gets a full snapshot so it never shows stale data (TC23d).
"""
from __future__ import annotations

import asyncio
import json
from typing import List

from starlette.websockets import WebSocket


class WSManager:
    def __init__(self) -> None:
        self._clients: List[WebSocket] = []
        self._lock = asyncio.Lock()

    def has_clients(self) -> bool:
        return len(self._clients) > 0

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._clients.append(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            if ws in self._clients:
                self._clients.remove(ws)

    async def broadcast(self, message: dict) -> None:
        data = json.dumps(message, default=str)
        async with self._lock:
            dead = []
            for ws in self._clients:
                try:
                    await ws.send_text(data)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                if ws in self._clients:
                    self._clients.remove(ws)


manager = WSManager()
