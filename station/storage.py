"""SQLite storage and legacy CSV import."""

import csv
import math
import sqlite3
from datetime import datetime, timezone


def utc_text(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def is_busy(error):
    code = getattr(error, "sqlite_errorcode", None)
    if code is None:
        # Python 3.9 and 3.10 expose only the SQLite error message.
        return str(error) == "database is locked"
    return (code & 0xFF) == sqlite3.SQLITE_BUSY


def initialize(db):
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS samples (
            id INTEGER PRIMARY KEY,
            device TEXT NOT NULL,
            ts TEXT NOT NULL,
            temperature_c REAL NOT NULL,
            humidity_pct REAL NOT NULL,
            UNIQUE (device, ts, temperature_c, humidity_pct)
        );
        CREATE INDEX IF NOT EXISTS samples_history ON samples (device, ts, id);
    """)


def insert(db, device, ts, temperature, humidity):
    cursor = db.execute(
        """INSERT OR IGNORE INTO samples (device, ts, temperature_c, humidity_pct)
           VALUES (?, ?, ?, ?)""",
        (device, ts, temperature, humidity),
    )
    return cursor.lastrowid if cursor.rowcount else None


def valid_values(temperature, humidity):
    return math.isfinite(temperature) and math.isfinite(humidity) and 0 <= humidity <= 100


def import_csv(db, path, device, naive_timezone):
    header = ["timestamp", "temperature", "humidity"]
    inserted = skipped = 0
    with open(path, encoding="utf-8-sig", newline="") as file, db:
        rows = csv.reader(file, strict=True)
        try:
            for row in rows:
                if not row or row == header:
                    continue
                raw_ts, raw_temperature, raw_humidity = row
                ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=naive_timezone)
                temperature, humidity = float(raw_temperature), float(raw_humidity)
                if not valid_values(temperature, humidity):
                    raise ValueError("invalid temperature or humidity")
                if insert(db, device, utc_text(ts), temperature, humidity) is None:
                    skipped += 1
                else:
                    inserted += 1
        except (csv.Error, ValueError, OverflowError) as error:
            raise ValueError(f"CSV line {rows.line_num}: {error}") from error
    return inserted, skipped
