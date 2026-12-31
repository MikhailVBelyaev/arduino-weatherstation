import io
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from station import __main__ as cli
from station.__main__ import Simulation, main, record
from station.http_api import Api, make_handler
from station.kafka_output import KafkaOutput
from station.serial_devices import SerialDevices
from station.storage import connect, import_csv, initialize, insert, utc_text


NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
READING = b"Humidity: 56.00 %\tTemperature: 24.00 *C\r\n"
DISPLAY = b"WEATHER DISPLAY 1\r\n"


class SerialPort:
    def __init__(self, incoming=b""):
        self.incoming = incoming
        self.writes = []
        self.closed = False
        self.failed = False

    @property
    def in_waiting(self):
        if self.failed:
            raise OSError("unplugged")
        return len(self.incoming)

    def read(self, size):
        received, self.incoming = self.incoming[:size], self.incoming[size:]
        return received

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def close(self):
        self.closed = True


class SerialTests(unittest.TestCase):
    def setUp(self):
        self.ports = {}
        self.devices = SerialDevices(
            lambda: [SimpleNamespace(device=name, vid=1) for name in self.ports],
            self.ports.__getitem__,
        )
        self.addCleanup(self.devices.close)

    def test_content_detection_and_fragmented_lines(self):
        screen = self.ports["/dev/ttyACM0"] = SerialPort(DISPLAY)
        sensor = self.ports["COM7"] = SerialPort(b"unrelated\n" + READING[:20])
        unrelated = self.ports["/dev/cu.other"] = SerialPort(b"x" * 150 + DISPLAY)
        self.assertEqual(list(self.devices.poll(0)), [])
        sensor.incoming += READING[20:]
        self.assertEqual(list(self.devices.poll(1)), [(24.0, 56.0)])
        self.devices.show((24.0, 100.0))
        self.devices.show((24.0, 100.0))
        self.assertEqual(screen.writes, [b"T:24 H:100\n"])
        self.assertEqual(sensor.writes + unrelated.writes, [])

    def test_unplug_reconnect_under_new_names_without_screen(self):
        sensor = self.ports["first"] = SerialPort(READING)
        screen = self.ports["old-screen"] = SerialPort(DISPLAY)
        self.assertEqual(list(self.devices.poll(0)), [(24, 56)])
        self.devices.show((24, 56))
        sensor.failed = True
        del self.ports["first"]
        del self.ports["old-screen"]
        self.assertEqual(list(self.devices.poll(1)), [])
        self.assertTrue(sensor.closed)
        self.ports["COM20"] = SerialPort(READING)
        self.assertEqual(list(self.devices.poll(2)), [(24, 56)])
        self.assertTrue(screen.closed)
        self.devices.show((24, 56))
        new_screen = self.ports["new-screen"] = SerialPort(DISPLAY)
        list(self.devices.poll(4))
        self.devices.show((24, 56))
        self.assertEqual(new_screen.writes, [b"T:24 H:56\n"])

    def test_error_line_and_invalid_data_are_not_samples_and_silence_expires(self):
        sensor = self.ports["sensor"] = SerialPort(
            b"Failed to read from DHT sensor!\n" + READING.replace(b"56.00", b"105.00")
        )
        self.assertEqual(list(self.devices.poll(0)), [])
        self.assertEqual(self.devices.sensor, "sensor")
        list(self.devices.poll(25))
        self.assertIsNone(self.devices.sensor)
        self.assertTrue(sensor.closed)

    def test_display_heartbeat_resends_after_reset_without_usb_disconnect(self):
        screen = self.ports["screen"] = SerialPort(DISPLAY)
        list(self.devices.poll(0))
        self.devices.show((24, 56))
        screen.incoming = DISPLAY
        list(self.devices.poll(2))
        self.devices.show((24, 56))
        self.assertEqual(screen.writes, [b"T:24 H:56\n"] * 2)

    def test_display_can_be_disabled(self):
        self.devices.display_enabled = False
        screen = self.ports["display"] = SerialPort(DISPLAY)
        self.ports["sensor"] = SerialPort(READING)
        self.assertEqual(list(self.devices.poll(0)), [(24, 56)])
        self.devices.show((24, 56))
        self.assertEqual(screen.writes, [])


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.sqlite3"
        self.db = self.enter_db()
        initialize(self.db)

    def enter_db(self):
        db = connect(self.path)
        self.addCleanup(db.close)
        return db

    def test_simulation_commit_and_duplicates(self):
        api = Api(self.path, "dht11-simulated", 30, True)
        source = Simulation(2)
        publisher = Mock()
        sample, = source.poll(0)
        self.assertEqual(list(source.poll(1)), [])
        self.assertNotEqual(list(source.poll(2)), [sample])
        record(self.db, api, sample, NOW, publisher)
        record(self.db, api, sample, NOW, publisher)
        record(self.db, api, sample, NOW + timedelta(seconds=2), publisher)
        self.assertEqual([row["id"] for row in self.db.execute("SELECT id FROM samples")], [1, 2])
        self.assertEqual(publisher.submit.call_count, 2)

    def test_simulate_cli_runs_with_default_loopback_and_no_external_libraries(self):
        with patch.dict(os.environ, {"STATION_DB": str(self.path)}, clear=True):
            with patch.dict(sys.modules, {"serial": None, "kafka": None}):
                with patch.multiple(
                    "station.__main__",
                    ThreadingHTTPServer=MagicMock(),
                    Thread=Mock(),
                    Event=Mock(),
                    signal=Mock(),
                    KafkaOutput=Mock(),
                ):
                    cli.ThreadingHTTPServer.return_value.server_address = ("127.0.0.1", 8765)
                    cli.Event.return_value.is_set.side_effect = [False, True]
                    self.assertEqual(main(["--simulate"]), 0)
                    self.assertEqual(cli.ThreadingHTTPServer.call_args.args[0], ("127.0.0.1", 8765))
                    cli.KafkaOutput.assert_not_called()
                    cli.ThreadingHTTPServer.return_value.shutdown.assert_called_once()
        row = self.db.execute("SELECT * FROM samples").fetchone()
        self.assertEqual(row["device"], "dht11-simulated")
        self.assertTrue(row["ts"].endswith("Z"))

    def test_csv_cli_repeated_headers_timezone_and_idempotence(self):
        csv_path = self.path.with_suffix(".csv")
        header = "timestamp,temperature,humidity\n"
        csv_path.write_text(
            header + "2026-01-01T17:00:00,24,56\n" + header + "2026-01-01T12:00:00Z,24.0,56.0\n",
            encoding="utf-8-sig",
        )
        with patch.dict(os.environ, {"STATION_DB": str(self.path)}, clear=True):
            for expected in ("Imported 1; skipped 1", "Imported 0; skipped 2"):
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(["--import-csv", str(csv_path), "--utc-offset", "+05:00"]), 0)
                self.assertIn(expected, output.getvalue())
        self.assertEqual(self.db.execute("SELECT ts FROM samples").fetchone()["ts"], utc_text(NOW))

    def test_bad_csv_rollback(self):
        path = self.path.with_suffix(".csv")
        path.write_text("2026-01-01T12:00:00,24,56\n2026-01-01T13:00:00,24,nan\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "CSV line 2"):
            import_csv(self.db, path, "dht11", timezone.utc)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 0)

    def test_simulate_retries_write_during_csv_import(self):
        csv_path = self.path.with_suffix(".csv")
        csv_path.write_text("timestamp,temperature,humidity\n2026-01-01T11:00:00Z,23,55\n", encoding="utf-8")
        locked = Event()
        release = Event()

        def pause_after_insert(*args):
            sample_id = insert(*args)
            locked.set()
            if not release.wait(10):
                raise TimeoutError("test did not release the CSV import")
            return sample_id

        def load_csv():
            with closing(connect(self.path)) as importer:
                return import_csv(importer, csv_path, "dht11-simulated", timezone.utc)

        collector = self.enter_db()
        collector.execute("PRAGMA busy_timeout=0")
        api = Api(self.path, "dht11-simulated", 30, True)
        server = MagicMock()
        stopped = Mock()
        stopped.is_set.side_effect = [False, True]

        def wait_after_busy(_delay):
            if not release.is_set():
                server.return_value.shutdown.assert_not_called()
                self.assertEqual(api.get("/health", NOW, 0)[1]["status"], "waiting")
                self.assertEqual(api.get("/latest", NOW, 0)[0], 404)
                if stopped.wait.call_count == 2:
                    release.set()
                    self.assertEqual(imported.result(timeout=5), (1, 0))
            return False

        stopped.wait.side_effect = wait_after_busy
        with ThreadPoolExecutor(max_workers=1) as pool, patch("station.storage.insert", pause_after_insert):
            imported = pool.submit(load_csv)
            try:
                self.assertTrue(locked.wait(5))
                with patch.dict(os.environ, {"STATION_DB": str(self.path)}, clear=True), patch.multiple(
                    cli, ThreadingHTTPServer=server, Thread=Mock(), Event=Mock(return_value=stopped),
                    signal=Mock(), connect=Mock(return_value=collector), Api=Mock(return_value=api),
                    utc_now=Mock(return_value=NOW),
                ):
                    server.return_value.server_address = ("127.0.0.1", 8765)
                    self.assertEqual(main(["--simulate"]), 0)
                    cli.utc_now.assert_called_once()
            finally:
                release.set()
            self.assertEqual(imported.result(timeout=5), (1, 0))

        server.return_value.shutdown.assert_called_once()
        rows = api.get("/history?hours=2", NOW, 0)[1]
        self.assertEqual([row["ts"] for row in rows], ["2026-01-01T11:00:00.000000Z", utc_text(NOW)])

    def test_api_latest_history_and_health_from_live_samples(self):
        api = Api(self.path, "dht11", 30, False)
        self.assertEqual(api.get("/latest", NOW, 0)[0], 404)
        with self.db:
            insert(self.db, "dht11", utc_text(NOW - timedelta(hours=5)), 23, 55)
            insert(self.db, "dht11", utc_text(NOW - timedelta(minutes=25)), 24, 56)
            insert(self.db, "another-device", utc_text(NOW), 27, 59)
        self.assertEqual(api.get("/latest", NOW, 0)[1]["humidity_pct"], 56)
        self.assertEqual([row["temperature_c"] for row in api.get("/history?hours=1", NOW, 0)[1]], [24])
        self.assertEqual(len(api.get("/history", NOW, 0)[1]), 2)
        for query in ("", "0", "-1", "NaN", "1000", "1&hours=2"):
            self.assertEqual(api.get("/history?hours=" + query, NOW, 0)[0], 400)
        self.assertEqual(api.get("/missing", NOW, 0)[0], 404)
        self.assertEqual(api.get("/health", NOW, 0)[1]["status"], "waiting")
        with patch("station.__main__.time.monotonic", return_value=100):
            record(self.db, api, (24, 56), NOW, None)
        status, body = api.get("/health", NOW, 129)
        self.assertEqual((status, body["status"], body["age_seconds"]), (200, "ok", 29))
        status, body = api.get("/health", NOW, 130)
        self.assertEqual((status, body["status"], body["age_seconds"]), (503, "stale", 30))
        # A suspended machine can advance wall time while its monotonic clock stalls.
        self.assertEqual(api.get("/health", NOW + timedelta(seconds=40), 101)[0], 503)

    def test_http_handler_uses_http_status_and_json_without_socket(self):
        api = Api(self.path, "dht11", 30, False)
        request = Mock()
        request.makefile.return_value = io.BytesIO(b"GET /health HTTP/1.0\r\n\r\n")
        handler = make_handler(api, lambda: NOW, lambda: 0)
        with patch.object(handler, "log_request"):
            handler(request, ("127.0.0.1", 0), object())
        response = b"".join(call.args[0] for call in request.sendall.call_args_list)
        headers, body = response.split(b"\r\n\r\n", 1)
        self.assertIn(b"503 Service Unavailable", headers)
        self.assertIn(b"Content-Type: application/json", headers)
        self.assertEqual(json.loads(body)["status"], "waiting")

    def test_kafka_failure_leaves_sqlite_and_worker_recovers(self):
        failed = Event()
        published = Event()
        packets = []
        producer = Mock()

        def send(topic, *, key, value):
            packets.append((topic, key, json.loads(value)))
            if len(packets) == 2:
                published.set()
            return Mock()

        producer.send.side_effect = send

        def factory(**kwargs):
            if not failed.is_set():
                failed.set()
                raise OSError("test broker failure")
            return producer

        with patch.dict(sys.modules, {"kafka": SimpleNamespace(KafkaProducer=factory)}):
            with self.assertLogs(level="WARNING") as logs:
                output = KafkaOutput(["unused"])
                try:
                    api = Api(self.path, "unit-device", 30, False)
                    record(self.db, api, (24, 56), NOW, output)
                    self.assertTrue(failed.wait(3))
                    with closing(connect(self.path)) as reader:
                        self.assertEqual(reader.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
                    later = NOW + timedelta(seconds=1)
                    record(self.db, api, (25, 57), later, output)
                    self.assertTrue(published.wait(5))
                finally:
                    output.close()
            self.assertIn("Kafka publish failed", logs.output[0])
        expected = {"schema": 1, "source": "weather", "device": "unit-device", "ts": utc_text(later)}
        self.assertEqual(packets, [
            ("sensors.v1", b"weather/unit-device", dict(expected, metric="temperature_c", value=25, seq=3)),
            ("sensors.v1", b"weather/unit-device", dict(expected, metric="humidity_pct", value=57, seq=4)),
        ])
