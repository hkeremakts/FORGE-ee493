// RAPTOR - GPIO 21 / 22 lehim testi (multimetre ile)
// ENCODER BAGLI OLMASIN: pinler burada CIKIS olarak suruluyor.
//
// Serial Monitor: 115200 baud, satir sonu "Newline".
// Komutlar:
//   H21 -> GPIO 21 = 3,3 V     L21 -> GPIO 21 = 0 V
//   H22 -> GPIO 22 = 3,3 V     L22 -> GPIO 22 = 0 V
//   Y   -> ikisi 1 sn arayla yanip soner (tekrar Y ile durur)
//   S   -> ikisi 0 V

const int PINLER[2] = {21, 22};
bool yanip = false;
bool seviye = false;
uint32_t sonDegisim = 0;

void yaz(int pin, int deger) {
  digitalWrite(pin, deger);
  Serial.printf(">> GPIO %d = %s\n", pin, deger ? "3,3 V (HIGH)" : "0 V (LOW)");
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  for (int i = 0; i < 2; i++) { pinMode(PINLER[i], OUTPUT); digitalWrite(PINLER[i], LOW); }
  delay(300);
  Serial.println("\nRAPTOR GPIO 21/22 testi hazir: H21, L21, H22, L22, Y, S");
}

void loop() {
  if (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    s.toUpperCase();
    if (s.length() > 0) {
      char c = s.charAt(0);
      int pin = s.substring(1).toInt();
      if ((c == 'H' || c == 'L') && (pin == 21 || pin == 22)) {
        yanip = false;
        yaz(pin, c == 'H' ? HIGH : LOW);
      } else if (c == 'Y') {
        yanip = !yanip;
        Serial.println(yanip ? ">> yanip sonme BASLADI (21 ve 22 birlikte)" : ">> yanip sonme DURDU");
      } else if (c == 'S') {
        yanip = false;
        yaz(21, LOW);
        yaz(22, LOW);
      } else {
        Serial.println("Komutlar: H21, L21, H22, L22, Y, S");
      }
    }
  }
  if (yanip && millis() - sonDegisim >= 1000) {
    sonDegisim = millis();
    seviye = !seviye;
    digitalWrite(21, seviye);
    digitalWrite(22, seviye);
    Serial.printf("   21 ve 22 = %s\n", seviye ? "3,3 V" : "0 V");
  }
}
