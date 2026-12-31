#include <LedControl.h>

// Pin setup
const int dataIn = 11;   // Pin 11 for DIN (Data In)
const int clk = 13;       // Pin 13 for CLK (Clock)
const int load = 10;      // Pin 10 for CS (Chip Select)

// Create an instance of the LedControl library
LedControl lc = LedControl(dataIn, clk, load, 1);  // 1 for one MAX7219

// 3x3 binary representations for digits 0-9
byte digits[10][3] = {
  {B11100000, B10100000, B11100000},  // 0
  {B01000000, B01000000, B01000000},  // 1
  {B11100000, B01000000, B11100000},  // 2
  {B11100000, B01100000, B11100000},  // 3
  {B10100000, B11100000, B00100000},  // 4
  {B11110000, B10000000, B11100000},  // 5
  {B11110000, B10100000, B11100000},  // 6
  {B11100000, B01000000, B01000000},  // 7
  {B11110000, B11100000, B11110000},  // 8
  {B11110000, B11100000, B11100000}   // 9
};

void setup() {
  // Initialize the MAX7219
  for (int i = 0; i < 1; i++) {
    lc.shutdown(i, false);      // Wake up the MAX7219
    lc.setIntensity(i, 8);       // Set brightness level (0-15)
    lc.clearDisplay(i);          // Clear display at the start
  }

  // Display digits from 0 to 9 in cycle
  for (int i = 0; i < 10; i++) {
    displayDigit(i);
    delay(1000); // Wait for 1 second before showing next digit
  }
}

void loop() {
  // Loop through digits from 0 to 9 in an infinite cycle
  for (int i = 0; i < 10; i++) {
    displayDigit(i);
    delay(1000); // Wait for 1 second before showing next digit
  }
}

// Function to display a single digit (0 to 9) on the 3x3 matrix
void displayDigit(int digit) {
  // Loop through the 3 rows and display the digit
  for (int row = 0; row < 3; row++) {
    lc.setRow(0, row, digits[digit][row]);  // Display the digit row by row
  }
}
