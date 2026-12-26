// RAPTOR - iki motor icin pin kontrol testi (kutuphane YOK)
// ESP32 Arduino core 2.x ve 3.x ikisinde de derlenir.
//
// Serial Monitor: 115200 baud, satir sonu "Newline".
// Komutlar:
//   P23 / P19 / P18 / P27 -> o pin surekli 3,3 V, digerleri 0 (olcum icin)
//   S                     -> hepsi 0
//   E                     -> encoder pinlerinin seviyesini bir kez yaz
// DIKKAT: P komutlarinda motor supply'i ACIKSA ilgili motor TAM HIZLA doner.
// Olcum yaparken motor supply'ini kapali tut.

#if __has_include("esp_arduino_version.h")
#include "esp_arduino_version.h"
#endif

// sol: RPWM 23, LPWM 19 | sag: RPWM 18, LPWM 27
const int PWM_PINLERI[4] = {23, 19, 18, 27};
const char* PWM_ADLARI[4] = {"SOL RPWM", "SOL LPWM", "SAG RPWM", "SAG LPWM"};
// sol enc A/B: 32/33 | sag enc A/B: 25/26
const int ENC_PINLERI[4] = {32, 33, 25, 26};
const char* ENC_ADLARI[4] = {"SOL A", "SOL B", "SAG A", "SAG B"};

const int PWM_FREKANS = 20000;
const int PWM_BIT = 10;
const int TAM = (1 << PWM_BIT);

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void pwmKur(int pin, int kanal) { ledcAttach(pin, PWM_FREKANS, PWM_BIT); ledcWrite(pin, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(pin, duty); }
#else
void pwmKur(int pin, int kanal) { ledcSetup(kanal, PWM_FREKANS, PWM_BIT); ledcAttachPin(pin, kanal); ledcWrite(kanal, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(kanal, duty); }
#endif

void hepsiSifir() {
  for (int i = 0; i < 4; i++) pwmYaz(PWM_PINLERI[i], i, 0);
}

void encoderYaz() {
  Serial.print(">> encoder pinleri: ");
  for (int i = 0; i < 4; i++) {
    Serial.printf("%s(GPIO %d)=%d  ", ENC_ADLARI[i], ENC_PINLERI[i], digitalRead(ENC_PINLERI[i]));
  }
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  for (int i = 0; i < 4; i++) pwmKur(PWM_PINLERI[i], i);
  for (int i = 0; i < 4; i++) pinMode(ENC_PINLERI[i], INPUT_PULLUP);
  delay(300);
  Serial.println("\nRAPTOR iki motor pin testi hazir: P23, P19, P18, P27, S, E");
}

void loop() {
  if (!Serial.available()) return;
  String s = Serial.readStringUntil('\n');
  s.trim();
  s.toUpperCase();
  if (s.length() == 0) return;
  char c = s.charAt(0);
  int pin = s.substring(1).toInt();
  if (c == 'S') { hepsiSifir(); Serial.println(">> hepsi 0"); return; }
  if (c == 'E') { encoderYaz(); return; }
  if (c == 'P') {
    for (int i = 0; i < 4; i++) {
      if (PWM_PINLERI[i] == pin) {
        hepsiSifir();
        pwmYaz(pin, i, TAM);
        Serial.printf(">> GPIO %d (%s) = 3,3 V, digerleri 0\n", pin, PWM_ADLARI[i]);
        return;
      }
    }
    Serial.println(">> Bu pin listede yok. P23, P19, P18 ya da P27 yaz.");
    return;
  }
  Serial.println("Komutlar: P23, P19, P18, P27, S, E");
}
