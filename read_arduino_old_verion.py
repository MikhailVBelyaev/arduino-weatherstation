import serial
import time
import csv
from datetime import datetime
from kafka import KafkaProducer
import json

# Serial port settings
SERIAL_PORT = '/dev/ttyACM0'
BAUD_RATE = 9600

# Kafka settings
KAFKA_BROKER = 'localhost:9092'
KAFKA_TOPIC = 'arduino_temp_hum_sensor_1'

# Output CSV file
csv_file = 'dht11_data.csv'

# Set up Kafka producer
producer = KafkaProducer(
    bootstrap_servers=KAFKA_BROKER,
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)

def send_temp_hum_to_nano(nano_ser, temperature, humidity):
    try:
        temperature_int = int(float(temperature))
        humidity_int = int(float(humidity))
        message = f"T:{temperature_int} H:{humidity_int}\n"
        nano_ser.write(message.encode('utf-8'))
        print(f"Sent to Nano: {message.strip()}")
    except Exception as e:
        print(f"Error sending to Nano: {e}")

# Open CSV and write header
with open(csv_file, mode='a', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(["timestamp", "temperature", "humidity"])

    try:
        with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1) as ser, \
             serial.Serial('/dev/ttyUSB0', 9600, timeout=2) as nano_ser:
            print(f"Listening to {SERIAL_PORT}...")
            time.sleep(2)  # Wait for Arduino to reset
            while True:
                line = ser.readline().decode('utf-8').strip()
                if line.startswith("Humidity"):
                    parts = line.replace("*C", "").split()
                    humidity = parts[1]
                    temperature = parts[4]
                    send_temp_hum_to_nano(nano_ser, temperature, humidity)
                    timestamp = datetime.now().isoformat()

                    print(f"{timestamp} | Temp: {temperature}°C | Humidity: {humidity}%")
                    writer.writerow([timestamp, temperature, humidity])
                    file.flush()

                    # Send to Kafka
                    payload = {
                        "timestamp": timestamp,
                        "temperature": float(temperature),
                        "humidity": float(humidity)
                    }
                    producer.send(KAFKA_TOPIC, payload)
                    producer.flush()

    except KeyboardInterrupt:
        print("Stopped by user.")
