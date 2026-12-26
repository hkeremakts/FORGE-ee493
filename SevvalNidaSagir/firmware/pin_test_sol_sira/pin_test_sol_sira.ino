// RAPTOR - sol sira pin testi: 13 12 14 27 26 25 33 32 (cikis) + 34 35 (sadece giris)
// Kutuphane yok. Serial Monitor 115200, "New Line".
//
// Komut: pin numarasini yaz, Enter.
//   13  -> sadece GPIO 13 = 3,3 V, digerleri 0 V
//   0   -> hepsi 0 V
// 34 ve 35 CIKIS OLAMAZ (ESP32'de sadece giris). Onlarin seviyesi
// her saniye ekrana yazilir: jumper ile 3V3'e degdir -> 1, GND'ye degdir -> 0.

const int CIKIS[] = {13, 12, 14, 27, 26, 25, 33, 32};
const int N = sizeof(CIKIS) / sizeof(CIKIS[0]);
uint32_t sonYazma = 0;

void hepsiSifir() {
  for (int i = 0; i < N; i++) digitalWrite(CIKIS[i], LOW);
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  for (int i = 0; i < N; i++) { pinMode(CIKIS[i], OUTPUT); digitalWrite(CIKIS[i], LOW); }
  pinMode(34, INPUT);
  pinMode(35, INPUT);
  delay(300);
  Serial.println("\nSol sira testi hazir. Pin numarasi yaz: 13 12 14 27 26 25 33 32  (0 = hepsi kapali)");
}

void loop() {
  if (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    if (s.length() > 0) {
      int pin = s.toInt();
      hepsiSifir();
      bool bulundu = false;
      for (int i = 0; i < N; i++) {
        if (CIKIS[i] == pin) { digitalWrite(pin, HIGH); bulundu = true; }
      }
      if (bulundu)        Serial.printf(">> GPIO %d = 3,3 V, digerleri 0 V\n", pin);
      else if (pin == 0)  Serial.println(">> hepsi 0 V");
      else if (pin == 34 || pin == 35) Serial.println(">> 34/35 cikis olamaz, asagidaki satirdan seviyesine bak");
      else                Serial.println(">> Bu pin listede yok: 13 12 14 27 26 25 33 32");
    }
  }
  if (millis() - sonYazma >= 1000) {
    sonYazma = millis();
    Serial.printf("   giris: GPIO34=%d  GPIO35=%d\n", digitalRead(34), digitalRead(35));
  }
}
