import serial
import time

# Set the correct serial port and baud rate
SERIAL_PORT = '/dev/ttyUSB0'  # Change this to 'COM3', 'COM4', etc. on Windows
BAUD_RATE = 9600

# Values to send
temperature = 12
humidity = 76

# Format message
message = f"T:{temperature} H:{humidity}\n"

try:
    with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=2) as ser:
        time.sleep(2)  # Wait for Arduino to reset (important on some boards)
        ser.write(message.encode('utf-8'))
        print(f"Sent: {message.strip()}")
except serial.SerialException as e:
    print(f"Error opening serial port: {e}")
