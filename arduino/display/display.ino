#include <LedControl.h>

// Pin setup
const int dataIn = 11;
const int clk = 13;
const int load = 10;

// LedControl instance
LedControl lc = LedControl(dataIn, clk, load, 1);

// Global temperature and humidity values
int temp = 40;
int humidity = 42;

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
  checkSerialInput();             // Update temp/humidity if new input
  displayTemperatureAndHumidity();
}

void checkSerialInput() {
  static String inputString = "";
  while (Serial.available() > 0) {
    char inChar = (char)Serial.read();
    if (inChar == '\n' || inChar == '\r') {
      parseInput(inputString);
      inputString = "";
    } else {
      inputString += inChar;
    }
  }
}

void parseInput(String input) {
  input.trim();
  if (input.startsWith("T:") && input.indexOf("H:") > 0) {
    int tIndex = input.indexOf("T:") + 2;
    int hIndex = input.indexOf("H:") + 2;
    String tempStr = input.substring(tIndex, input.indexOf(" ", tIndex));
    String humStr = input.substring(hIndex);
    int newTemp = tempStr.toInt();
    int newHum = humStr.toInt();
    if (newTemp >= 0 && newTemp <= 99 && newHum >= 0 && newHum <= 99) {
      temp = newTemp;
      humidity = newHum;
    }
  }
}

void displayTemperatureAndHumidity() {
  // --- Display temperature ---
  displayDigit(temp / 10);       // Tens digit
  delay(2000);
  lc.clearDisplay(0);
  delay(500);                    // Brief blank between digits

  displayDigit(temp % 10);       // Units digit
  delay(2000);
  lc.clearDisplay(0);
  delay(500);                    // Brief blank before 'C'

  displayCharacter(C);           // Show 'C'
  delay(2000);
  lc.clearDisplay(0);
  delay(3000);                   // Longer pause after 'C'

  // --- Display humidity ---
  displayDigit(humidity / 10);   // Tens digit
  delay(2000);
  lc.clearDisplay(0);
  delay(500);                    // Brief blank between digits

  displayDigit(humidity % 10);   // Units digit
  delay(2000);
  lc.clearDisplay(0);
  delay(500);                    // Brief blank before '%'

  displayCharacter(percent);     // Show '%'
  delay(2000);
  lc.clearDisplay(0);
  delay(3000);                   // Longer pause before next cycle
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
