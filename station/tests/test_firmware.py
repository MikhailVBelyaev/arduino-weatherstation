"""Exercise the sketch loops against a host clock and fake Arduino libraries."""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CXX = shutil.which(os.environ.get("CXX", "c++"))
ARDUINO = """
#include <cassert>
#include <cmath>
#include <sstream>
#include <string>
using byte = unsigned char;
using std::isnan;
unsigned long clock_ms = 0;
unsigned long millis() { return clock_ms; }
void delay(unsigned long duration) { clock_ms += duration; }
struct FakeSerial {
    std::string input, output;
    void begin(int baud) { assert(baud == 9600); }
    int available() { return input.size(); }
    char read() { char first = input.front(); input.erase(0, 1); return first; }
    template <typename T> void print(T value) {
        std::ostringstream stream; stream << value; output += stream.str();
    }
    void println(const char* line) { print(line); print("\\r\\n"); }
} Serial;
"""


@unittest.skipUnless(CXX, "host C++ compiler unavailable")
class FirmwareTests(unittest.TestCase):
    def run_sketch(self, sketch, headers, declarations, program):
        source = (ROOT / "arduino" / sketch / (sketch + ".ino")).read_text(encoding="utf-8")
        constants = sorted(set(re.findall(r"\bB[01]{8}\b", source)))
        defines = "".join(f"#define {name} 0b{name[1:]}\n" for name in constants)
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            for name, text in headers.items():
                (work / name).write_text(text, encoding="utf-8")
            (work / "test.cpp").write_text(
                ARDUINO + defines + declarations + source + program, encoding="utf-8"
            )
            executable = work / ("sketch.exe" if os.name == "nt" else "sketch")
            for command in (
                [CXX, "-std=c++14", "-I", str(work), str(work / "test.cpp"), "-o", str(executable)],
                [str(executable)],
            ):
                result = subprocess.run(command, cwd=directory, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_sensor_waits_between_failures_and_keeps_wire_format(self):
        self.run_sketch("sensor", {"DHT.h": """
            #define DHT11 11
            struct DHT {
                bool fail = true;
                DHT(int pin, int type) { assert(pin == 7 && type == DHT11); }
                void begin() {}
                float readHumidity() { return fail ? NAN : 56; }
                float readTemperature() { return fail ? NAN : 24; }
            };
        """}, "", """
            int main() {
                setup();
                loop();
                assert(clock_ms == 10000);
                assert(Serial.output == "Failed to read from DHT sensor!\\r\\n");
                loop();
                assert(clock_ms == 20000);
                dht.fail = false;
                Serial.output.clear();
                loop();
                assert(Serial.output == "Humidity: 56 %\\tTemperature: 24 *C\\r\\n");
                assert(clock_ms == 30000);
            }
        """)

    def test_display_reads_during_digit_and_announces_and_shows_100(self):
        source = (ROOT / "arduino/display/display.ino").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"\bdelay\s*\(")
        self.run_sketch("display", {"LedControl.h": """
            struct LedControl {
                int rows_written = 0;
                byte first_row = 0;
                LedControl(int, int, int, int) {}
                void shutdown(int, bool) {}
                void setIntensity(int, int) {}
                void clearDisplay(int) { first_row = 0; }
                void setRow(int, int row, byte value) {
                    ++rows_written;
                    if (row == 0) first_row = value;
                }
            };
        """}, """
            void checkSerialInput();
            void displayTemperatureAndHumidity(unsigned long);
            void displayDigit(int);
            void displayCharacter(byte*);
        """, """
            int main() {
                setup();
                loop();
                assert(Serial.output == "WEATHER DISPLAY 1\\r\\n");
                assert(lc.rows_written == 0);
                Serial.input = "T:24 H:56\\n";
                loop();
                assert(lc.first_row == digits[2][0]);
                clock_ms = 500;
                Serial.input = "T:35 H:";
                loop();
                assert(temp == 24);
                Serial.input = "100\\r\\n";
                loop();
                assert(temp == 35 && humidity == 100);
                assert(clock_ms == 500 && lc.rows_written == 8);
                Serial.input = "T:88 H:56garbage\\n";
                loop();
                assert(temp == 35 && humidity == 100);
                for (clock_ms = 1000; clock_ms <= 30000; clock_ms += 500) {
                    loop();
                }
                assert(lc.first_row == digits[1][0]);
                assert(Serial.output.find("WEATHER DISPLAY 1", 1) != std::string::npos);
                clock_ms = 32500;
                loop(); // If the loop ran continuously, advance past the blank first.
                clock_ms = 33000;
                loop();
                assert(lc.first_row == digits[0][0]);
            }
        """)
