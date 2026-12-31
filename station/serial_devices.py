"""Identify 9600-baud USB devices from complete lines, then keep polling them."""

import logging
import re
from dataclasses import dataclass, field

from .storage import valid_values


DISPLAY_ID = b"WEATHER DISPLAY 1"
SENSOR_ERROR = b"Failed to read from DHT sensor!"
SENSOR_LINE = re.compile(
    rb"Humidity:\s+(-?\d+(?:\.\d+)?)\s+%\s+Temperature:\s+(-?\d+(?:\.\d+)?)\s+\*C"
)
SCAN_INTERVAL = 2
PROBE_TIMEOUT = 25
DISPLAY_TIMEOUT = 8


def sensor_values(line):
    match = SENSOR_LINE.fullmatch(line)
    if match:
        humidity, temperature = map(float, match.groups())
        if valid_values(temperature, humidity):
            return temperature, humidity
    return None


@dataclass
class Port:
    connection: object
    last_seen: float
    pending: bytearray = field(default_factory=bytearray)
    discard_line: bool = False

    def read_lines(self):
        data = self.connection.read(min(1024, self.connection.in_waiting))
        for byte in data:
            if byte == 10:
                if not self.discard_line:
                    yield bytes(self.pending).strip()
                self.pending.clear()
                self.discard_line = False
            elif not self.discard_line:
                self.pending.append(byte)
                if len(self.pending) > 128:
                    self.pending.clear()
                    self.discard_line = True


class SerialDevices:
    def __init__(self, list_ports, open_port, display_enabled=True):
        self.list_ports = list_ports
        self.open_port = open_port
        self.display_enabled = display_enabled
        self.ports = {}
        self.sensor = None
        self.display = None
        self.last_display_sample = None
        self.next_scan = 0

    def drop(self, name):
        port = self.ports.pop(name)
        if name == self.sensor:
            self.sensor = None
        if name == self.display:
            self.display = None
            self.last_display_sample = None
        try:
            port.connection.close()
        except OSError:
            pass

    def scan(self, now):
        try:
            names = {port.device for port in self.list_ports() if port.vid is not None}
        except OSError as error:
            logging.warning("USB discovery failed: %s", error)
            return
        for name in self.ports.keys() - names:
            self.drop(name)
        if self.sensor and (self.display or not self.display_enabled):
            return
        for name in sorted(names - self.ports.keys()):
            try:
                self.ports[name] = Port(self.open_port(name), now)
            except OSError as error:
                logging.debug("Cannot open serial port %s: %s", name, error)

    def poll(self, now):
        if now >= self.next_scan:
            self.next_scan = now + SCAN_INTERVAL
            self.scan(now)
        for name, port in list(self.ports.items()):
            try:
                for line in port.read_lines():
                    values = sensor_values(line)
                    if (values is not None or line == SENSOR_ERROR) and name != self.display:
                        if self.sensor is None:
                            self.sensor = name
                        if name == self.sensor:
                            port.last_seen = now
                            if values is not None:
                                yield values
                    elif line == DISPLAY_ID and name != self.sensor and self.display_enabled:
                        if self.display is None:
                            self.display = name
                        if name == self.display:
                            port.last_seen = now
                            # The Nano may have reset while its USB bridge stayed connected.
                            self.last_display_sample = None
            except OSError:
                self.drop(name)
                continue
            timeout = DISPLAY_TIMEOUT if name == self.display else PROBE_TIMEOUT
            if now - port.last_seen >= timeout:
                self.drop(name)

    def show(self, sample):
        if self.display is None or sample is None or self.last_display_sample == sample:
            return
        temperature, humidity = sample
        if not 0 <= temperature < 100:
            return
        data = f"T:{int(temperature)} H:{int(humidity)}\n".encode("ascii")
        try:
            if self.ports[self.display].connection.write(data) == len(data):
                self.last_display_sample = sample
            else:
                self.drop(self.display)
        except OSError:
            self.drop(self.display)

    def close(self):
        for name in list(self.ports):
            self.drop(name)
