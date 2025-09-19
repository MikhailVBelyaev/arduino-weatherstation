import serial
import time
import csv
from datetime import datetime
from kafka import KafkaProducer
import json
import logging
from logging.handlers import RotatingFileHandler

# ---------------- Logging Setup ---------------- #
log_file = "weatherstation.log"

logger = logging.getLogger("weatherstation")
logger.setLevel(logging.INFO)

# Formatter with timestamp + log level
formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

# Console handler (for systemd journal)
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)

# Rotating file handler (max 5 MB, keep 5 files)
file_handler = RotatingFileHandler(log_file, maxBytes=5*1024*1024, backupCount=5)
file_handler.setFormatter(formatter)

logger.addHandler(console_handler)
logger.addHandler(file_handler)

# ---------------- Serial & Kafka Settings ---------------- #
SERIAL_PORT = '/dev/ttyACM0'
BAUD_RATE = 9600

KAFKA_BROKER = 'localhost:9092'
KAFKA_TOPIC = 'arduino_temp_hum_sensor_1'

csv_file = 'dht11_data.csv'

# Kafka producer
producer = KafkaProducer(
    bootstrap_servers=KAFKA_BROKER,
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)

# ---------------- Functions ---------------- #
def send_temp_hum_to_nano(nano_ser, temperature, humidity):
    try:
        temperature_int = int(float(temperature))
        humidity_int = int(float(humidity))
        message = f"T:{temperature_int} H:{humidity_int}\n"
        nano_ser.write(message.encode('utf-8'))
        logger.info(f"Sent to Nano: {message.strip()}")
    except Exception as e:
        logger.error(f"Error sending to Nano: {e}")

# ---------------- Main Loop ---------------- #
with open(csv_file, mode='a', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(["timestamp", "temperature", "humidity"])

    try:
        with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1) as ser, \
             serial.Serial('/dev/ttyUSB0', 9600, timeout=2) as nano_ser:

            logger.info(f"Listening to {SERIAL_PORT}...")
            time.sleep(2)  # wait for Arduino to reset

            while True:
                line = ser.readline().decode('utf-8').strip()
                if line.startswith("Humidity"):
                    try:
                        parts = line.replace("*C", "").split()
                        humidity = parts[1]
                        temperature = parts[4]

                        send_temp_hum_to_nano(nano_ser, temperature, humidity)
                        timestamp = datetime.now().isoformat()

                        logger.info(f"{timestamp} | Temp: {temperature}°C | Humidity: {humidity}%")
                        writer.writerow([timestamp, temperature, humidity])
                        file.flush()

                        payload = {
                            "timestamp": timestamp,
                            "temperature": float(temperature),
                            "humidity": float(humidity)
                        }
                        producer.send(KAFKA_TOPIC, payload)
                        producer.flush()
                        logger.debug(f"Sent payload to Kafka: {payload}")

                    except Exception as e:
                        logger.error(f"Failed to process line '{line}': {e}")

    except KeyboardInterrupt:
        logger.warning("Stopped by user.")
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
