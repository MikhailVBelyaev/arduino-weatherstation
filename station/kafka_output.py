"""Best-effort Kafka output. The collector does not wait for the broker."""

import json
import logging
from queue import Empty, Full, Queue
from threading import Event, Thread


TOPIC = "sensors.v1"


def events(sample_id, device, ts, temperature, humidity):
    for offset, (metric, value) in enumerate(
        (("temperature_c", temperature), ("humidity_pct", humidity)), start=1
    ):
        yield {
            "schema": 1,
            "source": "weather",
            "device": device,
            "metric": metric,
            "value": value,
            "ts": ts,
            "seq": (sample_id - 1) * 2 + offset,
        }


class KafkaOutput:
    def __init__(self, brokers):
        self.brokers = brokers
        self.queue = Queue(maxsize=256)
        self.stop = Event()
        self.thread = Thread(target=self.run, name="weather-kafka", daemon=True)
        self.thread.start()

    def submit(self, sample_id, device, ts, temperature, humidity):
        if self.thread.is_alive():
            try:
                self.queue.put_nowait((sample_id, device, ts, temperature, humidity))
            except Full:
                logging.debug("Kafka queue full; sample is still in SQLite")

    def run(self):
        try:
            from kafka import KafkaProducer
        except ImportError:
            logging.error("Kafka output requires kafka-python; SQLite collection continues")
            return
        producer = None
        try:
            while not self.stop.is_set():
                try:
                    sample = self.queue.get(timeout=0.25)
                except Empty:
                    continue
                try:
                    if producer is None:
                        producer = KafkaProducer(
                            bootstrap_servers=self.brokers,
                            api_version_auto_timeout_ms=2000,
                            max_block_ms=2000,
                            request_timeout_ms=5000,
                        )
                    key = f"weather/{sample[1]}".encode("utf-8")
                    for event in events(*sample):
                        producer.send(TOPIC, key=key, value=json.dumps(event).encode("utf-8")).get(timeout=5)
                except Exception as error:
                    logging.warning("Kafka publish failed (%s); sample is in SQLite", type(error).__name__)
                    if producer is not None:
                        producer.close(timeout=0)
                        producer = None
                    self.stop.wait(2)
        finally:
            if producer is not None:
                producer.close(timeout=0)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=0.5)
