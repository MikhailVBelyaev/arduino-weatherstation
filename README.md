
# Arduino Weatherstation 🌡️

This project collects temperature & humidity from Arduino (DHT11) → sends data to Kafka → processes with ksqlDB → and visualizes in Grafana.

---

## 1. Start infrastructure

Run the Kafka + Confluent stack:

```bash
docker compose up -d

This starts Zookeeper, Kafka (localhost:9092), Schema Registry, ksqlDB, Elasticsearch, Grafana, and Control Center.

```

2. Create Kafka topic

Create the topic for Arduino data:

docker exec -it kafka kafka-topics \
  --create --topic arduino_temp_hum_sensor_1 \
  --partitions 1 --replication-factor 1 \
  --bootstrap-server localhost:9092


⸻

3. Define streams in ksqlDB

Open ksqlDB CLI:

docker compose exec ksqldb-cli ksql http://ksqldb-server:8088

Run:

```SQL
CREATE STREAM arduino_temp_hum_sensor_1_stream (
  timestamp VARCHAR,
  temperature DOUBLE,
  humidity DOUBLE
) WITH (
  KAFKA_TOPIC='arduino_temp_hum_sensor_1',
  VALUE_FORMAT='JSON',
  PARTITIONS=1
);

CREATE TABLE sensor_stats_per_hour AS
SELECT SUBSTRING(CAST(PARSE_TIMESTAMP(timestamp,'yyyy-MM-dd''T''HH:mm:ss.SSSSSS') AS STRING),1,13) AS hour,
       COUNT(*) AS messages,
       AVG(temperature) AS avg_temp,
       AVG(humidity) AS avg_hum
FROM arduino_temp_hum_sensor_1_stream
GROUP BY SUBSTRING(CAST(PARSE_TIMESTAMP(timestamp,'yyyy-MM-dd''T''HH:mm:ss.SSSSSS') AS STRING),1,13)
EMIT CHANGES;
```

4. Run Arduino collector

The Python script read_arduino.py is managed by systemd as weatherstation.service.

Restart or check logs:

sudo systemctl restart weatherstation.service
journalctl -u weatherstation.service -f

Logs are also written to:

tail -f ~/Projects/arduino_weatherstation/weatherstation.log


⸻

5. Dashboards
	•	Grafana → http://localhost:3000 (user/pass: user)
	•	Control Center → http://localhost:9021
	•	Elasticsearch → http://localhost:9200

Do you also want me to include in this README a **quick section showing the `weatherstation.service` unit file** so the setup is self-contained?
