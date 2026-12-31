"""Run with python -m station."""

import argparse
import logging
import math
import os
import re
import signal
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

from .http_api import Api, make_handler
from .kafka_output import KafkaOutput
from .serial_devices import SerialDevices
from .storage import connect, import_csv, initialize, insert, is_busy, utc_text


def utc_now():
    return datetime.now(timezone.utc)


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("expected a finite positive number")
    return number


def utc_offset(value):
    match = re.fullmatch(r"([+-])([01][0-9]|2[0-3]):([0-5][0-9])", value)
    if not match:
        raise ValueError("expected a UTC offset in ±HH:MM format")
    sign, hours, minutes = match.groups()
    delta = timedelta(hours=int(hours), minutes=int(minutes))
    return timezone(delta if sign == "+" else -delta)


class Simulation:
    def __init__(self, interval):
        self.interval = interval
        self.next_sample = 0
        self.index = 0

    def poll(self, now):
        if now >= self.next_sample:
            self.next_sample = now + self.interval
            self.index += 1
            yield 20 + self.index % 7 / 2, 45 + self.index % 11


def record(db, api, sample, now, publisher):
    timestamp = utc_text(now)
    with db:
        sample_id = insert(db, api.device, timestamp, *sample)
    api.last_sample = now, time.monotonic()
    if sample_id is not None and publisher is not None:
        publisher.submit(sample_id, api.device, timestamp, *sample)


def serve(db, args, path, device):
    host = os.environ.get("STATION_HTTP_HOST", "127.0.0.1").strip()
    if not host:
        raise ValueError("STATION_HTTP_HOST must be nonempty")
    port = int(os.environ.get("STATION_HTTP_PORT", "8765"))
    if not 0 <= port <= 65535:
        raise ValueError("STATION_HTTP_PORT must be between 0 and 65535")
    stale_after = positive(os.environ.get("STATION_STALE_SECONDS", "30"))
    brokers = [part.strip() for part in os.environ.get("STATION_KAFKA_BROKERS", "").split(",") if part.strip()]
    display_setting = os.environ.get("STATION_DISPLAY", "1")
    if display_setting not in ("0", "1"):
        raise ValueError("STATION_DISPLAY must be 0 or 1")
    if args.simulate:
        devices = None
        source = Simulation(positive(os.environ.get("STATION_SIM_INTERVAL", "2")))
    else:
        try:
            from serial import Serial
            from serial.tools.list_ports import comports
        except ImportError as error:
            raise ValueError("install pyserial from station/requirements.txt for USB mode") from error
        devices = SerialDevices(
            comports, lambda name: Serial(name, 9600, timeout=0, write_timeout=0.2),
            display_enabled=display_setting == "1",
        )
        source = devices

    api = Api(path, device, stale_after, args.simulate)
    stopped = Event()

    def stop(signum, frame):
        stopped.set()

    server = ThreadingHTTPServer((host, port), make_handler(api, utc_now, time.monotonic))
    with server:
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        http = Thread(target=server.serve_forever, name="weather-http", daemon=True)
        http.start()
        publisher = None
        latest = None
        logging.info("HTTP is listening on %s:%s", *server.server_address)
        try:
            if brokers:
                publisher = KafkaOutput(brokers)
            while not stopped.is_set():
                for sample in source.poll(time.monotonic()):
                    received_at = utc_now()
                    while True:
                        try:
                            record(db, api, sample, received_at, publisher)
                            break
                        except sqlite3.OperationalError as error:
                            if not is_busy(error):
                                raise
                            logging.warning("SQLite is busy; retrying sample write")
                            if stopped.wait(0.2):
                                return
                    latest = sample
                if devices is not None:
                    devices.show(latest)
                stopped.wait(0.2)
        finally:
            if devices is not None:
                devices.close()
            if publisher is not None:
                publisher.close()
            server.shutdown()
            http.join()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Arduino weather station")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--simulate", action="store_true", help="generate synthetic samples without USB")
    mode.add_argument("--import-csv", metavar="PATH", help="load legacy CSV, then exit")
    parser.add_argument("--utc-offset", metavar="±HH:MM", help="offset for CSV timestamps without a zone (default +00:00)")
    args = parser.parse_args(argv)
    if args.utc_offset is not None and args.import_csv is None:
        parser.error("--utc-offset requires --import-csv")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        device = os.environ.get("STATION_DEVICE", "dht11-simulated" if args.simulate else "dht11").strip()
        if not device or "/" in device:
            raise ValueError("STATION_DEVICE must be nonempty and must not contain '/'")
        path = Path(os.environ.get("STATION_DB", "data/weatherstation.sqlite3")).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(connect(path)) as db:
            initialize(db)
            if args.import_csv is not None:
                inserted, skipped = import_csv(db, args.import_csv, device, utc_offset(args.utc_offset or "+00:00"))
                print(f"Imported {inserted}; skipped {skipped} duplicates")
            else:
                serve(db, args, path, device)
    except (ValueError, OSError, sqlite3.Error) as error:
        logging.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
