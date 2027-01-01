"""A deliberately small scheduling protocol with a switchable stale-callback bug."""
import json
import re
import sqlite3
import struct
from math import sqrt

from websockets.asyncio.server import serve

SAMPLES = 320  # 20 ms mono PCM16 at 16 kHz
THRESHOLD = 800


def active(frame):
    if len(frame) != SAMPLES * 2:
        raise ValueError("Expected a 20 ms PCM16 frame")
    samples = struct.unpack("<320h", frame)
    return sqrt(sum(x*x for x in samples) / SAMPLES) >= THRESHOLD


class Session:
    def __init__(self, guarded=True):
        self.guarded = guarded
        self.pending = {}
        self.seen = {}
        self.staff = False
        self.voiced = 0
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE visits (request TEXT PRIMARY KEY, slot TEXT UNIQUE)")

    def abandon(self):
        if self.guarded:
            self.pending.clear()

    def step(self, event):
        if isinstance(event, bytes):
            self.voiced = self.voiced + 1 if active(event) else 0
            if self.voiced == 2 and self.pending:
                self.abandon()
                return "stop_audio"
            return "listening"
        if not isinstance(event, dict):
            raise ValueError
        kind = event.get("kind")
        if kind == "partial":
            return "listening"
        key = event.get("id")
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9]{1,16}", key):
            raise ValueError
        if kind == "final":
            text = event.get("text")
            if not isinstance(text, str) or len(text) > 180:
                raise ValueError
            if key in self.seen:
                return "duplicate" if text == self.seen[key] else "conflict"
            self.seen[key] = text
            self.voiced = 0
            self.abandon()
            if self.staff:
                return "staff_only"
            tokens = set(re.findall("[a-z]+", text.lower()))
            if tokens & {"reception", "person", "human", "staff", "operator"}:
                self.staff = True
                return "handoff"
            if tokens & {"stop", "cancel", "no", "not", "never"}:
                return "withdrawn"
            match = re.fullmatch(r"book (09:00|11:00)", text.strip().lower())
            if not match:
                return "clarify"
            self.pending[key] = match[1]
            return "lookup"
        if kind in ("timeout", "result"):
            if kind == "result" and type(event.get("available")) is not bool:
                raise ValueError
            if key not in self.pending:
                return "ignored"
            if kind == "timeout":
                if self.guarded:
                    del self.pending[key]
                return "retry"
            slot = self.pending.pop(key)
            if not event["available"]:
                return "unavailable"
            with self.db:
                cursor = self.db.execute("INSERT OR IGNORE INTO visits VALUES (?,?)", (key, slot))
            return "confirmed" if cursor.rowcount else "already_booked"
        raise ValueError

    def receive(self, raw):
        try:
            event = raw if isinstance(raw, bytes) else json.loads(raw)
            return self.step(event)
        except (ValueError, RecursionError):
            return "invalid"

    def snapshot(self):
        return [row[0] for row in self.db.execute("SELECT slot FROM visits ORDER BY slot")]


async def handle(ws, guarded):
    call = Session(guarded)
    try:
        async for raw in ws:
            action = call.receive(raw)
            await ws.send(json.dumps({"action": action, "visits": call.snapshot()}))
    finally:
        call.db.close()


def server(guarded=True):
    return serve(lambda ws: handle(ws, guarded), "127.0.0.1", 0,
                 max_size=4096, origins=[None], compression=None)
