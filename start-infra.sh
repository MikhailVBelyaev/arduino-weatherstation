#!/bin/bash

# Stop containers if already running
docker compose down

# Start infrastructure services
docker compose up -d

echo "✅ Kafka infrastructure started. Available services:"
echo "- Kafka broker:            localhost:9092"
echo "- Zookeeper:               localhost:2181"
echo "- Control Center (if used): http://localhost:9021"
