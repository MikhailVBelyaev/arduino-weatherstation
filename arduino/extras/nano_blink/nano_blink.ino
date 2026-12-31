void setup() {
  Serial.begin(9600);         // Start serial communication at 9600 baud
  pinMode(13, OUTPUT);        // Optional: LED blink test
}

void loop() {
  digitalWrite(13, HIGH);
  Serial.println("LED ON");
  delay(500);

  digitalWrite(13, LOW);
  Serial.println("LED OFF");
  delay(500);
}
