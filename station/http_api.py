"""JSON endpoints shared by the HTTP handler and offline tests."""

import json
import math
import sqlite3
from contextlib import closing
from datetime import timedelta
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

from .storage import connect, utc_text


class Api:
    def __init__(self, path, device, stale_after, simulated):
        self.path = path
        self.device = device
        self.stale_after = stale_after
        self.simulated = simulated
        self.last_sample = None

    def get(self, target, now, monotonic_now):
        url = urlsplit(target)
        if url.path == "/health":
            last_sample = self.last_sample
            age = None
            if last_sample is not None:
                ts, received_at = last_sample
                age = max(monotonic_now - received_at, (now - ts).total_seconds())
            healthy = age is not None and age < self.stale_after
            return (200 if healthy else 503), {
                "status": "ok" if healthy else "waiting" if last_sample is None else "stale",
                "device": self.device,
                "simulated": self.simulated,
                "last_sample_ts": None if last_sample is None else utc_text(ts),
                "age_seconds": None if age is None else round(age, 3),
                "stale_after_seconds": self.stale_after,
            }
        if url.path not in ("/latest", "/history"):
            return 404, {"error": "not found"}
        cutoff = None
        if url.path == "/history":
            hours = parse_qs(url.query, keep_blank_values=True).get("hours", ["24"])
            try:
                if len(hours) != 1:
                    raise ValueError
                hours = float(hours[0])
                if not math.isfinite(hours) or not 0 < hours <= 168:
                    raise ValueError
                cutoff = utc_text(now - timedelta(hours=hours))
            except ValueError:
                return 400, {"error": "hours must be greater than 0 and at most 168"}
        with closing(connect(self.path)) as db:
            if cutoff is None:
                row = db.execute(
                    "SELECT * FROM samples WHERE device = ? ORDER BY ts DESC, id DESC LIMIT 1",
                    (self.device,),
                ).fetchone()
                return (404, {"error": "no samples"}) if row is None else (200, dict(row))
            rows = db.execute(
                "SELECT * FROM samples WHERE device = ? AND ts BETWEEN ? AND ? ORDER BY ts, id",
                (self.device, cutoff, utc_text(now)),
            )
            return 200, [dict(row) for row in rows]


def make_handler(api, clock, monotonic):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                status, data = api.get(self.path, clock(), monotonic())
            except sqlite3.Error:
                status, data = 503, {"error": "database unavailable"}
            except ValueError:
                status, data = 400, {"error": "invalid request"}
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler
