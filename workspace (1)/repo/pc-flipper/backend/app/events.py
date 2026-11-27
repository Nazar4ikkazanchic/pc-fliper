"""Шина подій: прогрес сканування, логи та алерти -> WebSocket."""
import asyncio
import json
from datetime import datetime, timezone


class EventBus:
    def __init__(self):
        self.clients: set = set()
        self.history: list[dict] = []   # останні 200 логів для нових клієнтів

    async def emit(self, event: dict):
        event.setdefault("ts", datetime.now(timezone.utc).isoformat())
        if event.get("type") == "log":
            self.history.append(event)
            self.history = self.history[-200:]
        data = json.dumps(event, ensure_ascii=False, default=str)
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    def emit_soon(self, event: dict):
        try:
            asyncio.get_running_loop().create_task(self.emit(event))
        except RuntimeError:
            pass


bus = EventBus()
