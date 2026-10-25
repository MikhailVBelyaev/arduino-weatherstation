#!/bin/bash

# Navigate to project directory
cd ~/Projects/arduino-weatherstation || exit

# Activate virtual environment
source venv/bin/activate

# Handle Ctrl+C gracefully
trap "echo -e '\nStopped by user.'; deactivate; exit 0" SIGINT

# Run the Python script
echo "Running read_arduino.py..."
exec python3 read_arduino.py
