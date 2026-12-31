#include <LedControl.h>
#include <stdlib.h>

// Pin setup
const int dataIn = 11;
const int clk = 13;
const int load = 10;

// LedControl instance
LedControl lc = LedControl(dataIn, clk, load, 1);

// Global temperature and humidity values
int temp = 0;
int humidity = 0;
bool hasReading = false;

// Digits 0–9
byte digits[10][8] = {
  {B01111110, B10000001, B10000001, B10000001, B10000001, B10000001, B10000001, B01111110}, // 0
  {B00011000, B00111000, B00011000, B00011000, B00011000, B00011000, B00011000, B00111100}, // 1
  {B00111100, B01000010, B00000010, B00000100, B00001000, B00010000, B00100000, B01111110}, // 2
  {B11111111, B00000010, B00000110, B00001110, B00000011, B00000001, B00000001, B11111111}, // 3
  {B00011000, B00101000, B01001000, B10001000, B11111110, B00001000, B00001000, B00001000}, // 4
  {B11111111, B10000000, B10000000, B11111100, B00000010, B00000010, B00000010, B11111100}, // 5
  {B00111110, B01000000, B10000000, B11111100, B10000010, B10000010, B10000010, B01111100}, // 6
  {B11111111, B00000010, B00000100, B00001000, B00010000, B00100000, B00100000, B00100000}, // 7
  {B01111110, B10000001, B10000001, B01111110, B10000001, B10000001, B10000001, B01111110}, // 8
  {B01111110, B10000001, B10000001, B01111111, B00000001, B00000001, B00000010, B01111100}  // 9
};

// Special characters
byte percent[8] = {
  B11000001,
  B11000010,
  B00000100,
  B00001000,
  B00010000,
  B00100000,
  B01000011,
  B10000011
};

byte C[8] = {
  B00111001,
  B01000100,
  B10000000,
  B10000000,
  B10000000,
  B10000000,
  B01000100,
  B00111000
};

void setup() {
  Serial.begin(9600);
  lc.shutdown(0, false);
  lc.setIntensity(0, 8);
  lc.clearDisplay(0);
}

void loop() {
  checkSerialInput();
  unsigned long now = millis();
  static unsigned long lastAnnouncement = 0;
  static bool announced = false;
  if (!announced || now - lastAnnouncement >= 2000) {
    Serial.println("WEATHER DISPLAY 1");
    announced = true;
    lastAnnouncement = now;
  }
  if (hasReading) {
    displayTemperatureAndHumidity(now);
  }
}

void parseInput(const char *input) {
  if (input[0] != 'T' || input[1] != ':') {
    return;
  }
  char *end;
  long newTemp = strtol(input + 2, &end, 10);
  if (end == input + 2 || end[0] != ' ' || end[1] != 'H' || end[2] != ':') {
    return;
  }
  const char *humidityStart = end + 3;
  long newHum = strtol(humidityStart, &end, 10);
  if (end != humidityStart && *end == '\0' &&
      newTemp >= 0 && newTemp <= 99 && newHum >= 0 && newHum <= 100) {
    temp = newTemp;
    humidity = newHum;
    hasReading = true;
  }
}

void checkSerialInput() {
  static char input[24];
  static byte length = 0;
  static bool overflow = false;
  while (Serial.available() > 0) {
    char inChar = (char)Serial.read();
    if (inChar == '\n' || inChar == '\r') {
      if (length > 0 && !overflow) {
        input[length] = '\0';
        parseInput(input);
      }
      length = 0;
      overflow = false;
    } else if (length < sizeof(input) - 1 && inChar != '\0' && !overflow) {
      input[length++] = inChar;
    } else {
      overflow = true;
    }
  }
}

void displayTemperatureAndHumidity(unsigned long now) {
  // Alternate glyphs with blanks. Humidity uses an extra digit at 100%.
  static const unsigned int duration[] = {
    2000, 500, 2000, 500, 2000, 3000, 2000, 500, 2000, 500, 2000, 500, 2000, 3000
  };
  static byte frame = 0;
  static unsigned long started = 0;
  static unsigned int hold = 0;
  static int shownTemp = 0;
  static int shownHumidity = 0;
  if (now - started < hold) {
    return;
  }
  if (frame == 0) {
    shownTemp = temp;
    shownHumidity = humidity;
  }
  if (frame == 6 && shownHumidity < 100) {
    frame = 8;
  }
  switch (frame) {
    case 0: displayDigit(shownTemp / 10); break;
    case 2: displayDigit(shownTemp % 10); break;
    case 4: displayCharacter(C); break;
    case 6: displayDigit(1); break;
    case 8: displayDigit((shownHumidity / 10) % 10); break;
    case 10: displayDigit(shownHumidity % 10); break;
    case 12: displayCharacter(percent); break;
    default: lc.clearDisplay(0); break;
  }
  started = now;
  hold = duration[frame];
  frame = (frame + 1) % (sizeof(duration) / sizeof(duration[0]));
}

void displayDigit(int digit) {
  for (int row = 0; row < 8; row++) {
    lc.setRow(0, row, digits[digit][row]);
  }
}

void displayCharacter(byte character[8]) {
  for (int row = 0; row < 8; row++) {
    lc.setRow(0, row, character[row]);
  }
}
