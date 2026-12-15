// RAPTOR - GPIO 19 / 23 ariza testi (encoder YOK, kutuphane YOK)
// ESP32 Arduino core 2.x ve 3.x ikisinde de derlenir.
//
// Serial Monitor: 115200 baud, satir sonu "Newline".
// Komutlar:
//   F 30  -> GPIO 23'e %30 PWM (driver RPWM -> ileri)
//   G 30  -> GPIO 19'a %30 PWM (driver LPWM -> geri)
//   P23   -> GPIO 23 surekli 3,3 V (olcum icin)
//   P19   -> GPIO 19 surekli 3,3 V (olcum icin)
//   S     -> hepsi 0, dur
// DIKKAT: P komutlarinda motor supply'i ACIKSA motor TAM HIZLA doner.
// Olcum yaparken motor supply'ini kapali tut.

#if __has_include("esp_arduino_version.h")
#include "esp_arduino_version.h"
#endif

const int PIN_RPWM = 23;   // driver RPWM
const int PIN_LPWM = 19;   // driver LPWM (sorunlu gorunen pin)
const int PWM_FREKANS = 20000;
const int PWM_BIT = 10;
const int TAM = (1 << PWM_BIT);       // %100 = surekli HIGH
const int MAKS_YUZDE = 60;

int dutyR = 0, dutyL = 0;            // 0..TAM
const char* durum = "DUR";

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void pwmKur(int pin, int kanal) { ledcAttach(pin, PWM_FREKANS, PWM_BIT); ledcWrite(pin, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(pin, duty); }
#else
void pwmKur(int pin, int kanal) { ledcSetup(kanal, PWM_FREKANS, PWM_BIT); ledcAttachPin(pin, kanal); ledcWrite(kanal, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(kanal, duty); }
#endif

void uygula() {
  // once kapatilacak olani sifirla, sonra digerini ver
  if (dutyR == 0) pwmYaz(PIN_RPWM, 0, 0);
  if (dutyL == 0) pwmYaz(PIN_LPWM, 1, 0);
  if (dutyR > 0) pwmYaz(PIN_RPWM, 0, dutyR);
  if (dutyL > 0) pwmYaz(PIN_LPWM, 1, dutyL);
}

int yuzdeToDuty(int y) {
  y = constrain(y, 0, MAKS_YUZDE);
  return y * (TAM - 1) / 100;
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  pwmKur(PIN_RPWM, 0);
  pwmKur(PIN_LPWM, 1);
  delay(300);
  Serial.println("\nRAPTOR pin testi hazir: F <yuzde>, G <yuzde>, P23, P19, S");
}

void loop() {
  if (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    s.toUpperCase();
    if (s.length() > 0) {
      char c = s.charAt(0);
      int deger = s.substring(1).toInt();
      if (c == 'F')      { dutyL = 0; dutyR = yuzdeToDuty(deger); durum = "ILERI (GPIO 23 PWM)"; }
      else if (c == 'G') { dutyR = 0; dutyL = yuzdeToDuty(deger); durum = "GERI (GPIO 19 PWM)"; }
      else if (c == 'P' && deger == 23) { dutyL = 0; dutyR = TAM; durum = "GPIO 23 = 3,3 V sabit"; }
      else if (c == 'P' && deger == 19) { dutyR = 0; dutyL = TAM; durum = "GPIO 19 = 3,3 V sabit"; }
      else if (c == 'S') { dutyR = 0; dutyL = 0; durum = "DUR"; }
      else { Serial.println("Komutlar: F <yuzde>, G <yuzde>, P23, P19, S"); }
      uygula();
      Serial.printf(">> %s   GPIO23 %d%%   GPIO19 %d%%\n", durum, dutyR * 100 / TAM, dutyL * 100 / TAM);
    }
  }
}
