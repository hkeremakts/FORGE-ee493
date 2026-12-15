// RAPTOR - SAG motor pin testi (kutuphane YOK)
// ESP32 Arduino core 2.x ve 3.x ikisinde de derlenir.
//
// Pinler (lehim sorunu yuzunden 27/25/26 yerine):
//   RPWM 18, LPWM 14, encoder A 21, encoder B 22
//   NOT: GPIO 14 acilista kisa bir PWM verebilir; ESP'yi motor supply
//   kapaliyken baslat.
//
// Serial Monitor: 115200 baud, satir sonu "Newline".
// Komutlar:
//   F 30  -> RPWM'ye %30 PWM (ileri)
//   G 30  -> LPWM'ye %30 PWM (geri)
//   P18   -> GPIO 18 surekli 3,3 V (olcum icin)
//   P14   -> GPIO 14 surekli 3,3 V (olcum icin)
//   S     -> hepsi 0, dur
//   Z     -> encoder sayimini sifirla
// Encoder durumu her 0,5 s'de otomatik yazilir.
// DIKKAT: P komutlarinda motor supply'i ACIKSA motor TAM HIZLA doner.
// Olcum yaparken motor supply'ini kapali tut.

#if __has_include("esp_arduino_version.h")
#include "esp_arduino_version.h"
#endif

const int PIN_RPWM = 18;   // driver RPWM
const int PIN_LPWM = 14;   // driver LPWM
const int PIN_A = 21;      // encoder sari
const int PIN_B = 22;      // encoder yesil

const int PWM_FREKANS = 20000;
const int PWM_BIT = 10;
const int TAM = (1 << PWM_BIT);       // %100 = surekli HIGH
const int MAKS_YUZDE = 60;

volatile int32_t sayim = 0;
volatile uint8_t oncekiAB = 0;
// 4x quadrature tablosu: indeks = (onceki << 2) | simdiki
const int8_t QTABLO[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};

int dutyR = 0, dutyL = 0;            // 0..TAM
const char* durum = "DUR";
uint32_t sonYazma = 0;

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void pwmKur(int pin, int kanal) { ledcAttach(pin, PWM_FREKANS, PWM_BIT); ledcWrite(pin, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(pin, duty); }
#else
void pwmKur(int pin, int kanal) { ledcSetup(kanal, PWM_FREKANS, PWM_BIT); ledcAttachPin(pin, kanal); ledcWrite(kanal, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(kanal, duty); }
#endif

void IRAM_ATTR encoderISR() {
  uint8_t ab = (digitalRead(PIN_A) << 1) | digitalRead(PIN_B);
  sayim += QTABLO[(oncekiAB << 2) | ab];
  oncekiAB = ab;
}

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
  pinMode(PIN_A, INPUT_PULLUP);
  pinMode(PIN_B, INPUT_PULLUP);
  oncekiAB = (digitalRead(PIN_A) << 1) | digitalRead(PIN_B);
  attachInterrupt(digitalPinToInterrupt(PIN_A), encoderISR, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_B), encoderISR, CHANGE);
  delay(300);
  Serial.printf("\nRAPTOR SAG motor pin testi: RPWM %d, LPWM %d, enc A %d, B %d\n",
                PIN_RPWM, PIN_LPWM, PIN_A, PIN_B);
  Serial.printf("Komutlar: F <yuzde>, G <yuzde>, P%d, P%d, S, Z\n", PIN_RPWM, PIN_LPWM);
}

void loop() {
  if (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    s.toUpperCase();
    if (s.length() > 0) {
      char c = s.charAt(0);
      int deger = s.substring(1).toInt();
      if (c == 'F')      { dutyL = 0; dutyR = yuzdeToDuty(deger); durum = "ILERI (RPWM)"; }
      else if (c == 'G') { dutyR = 0; dutyL = yuzdeToDuty(deger); durum = "GERI (LPWM)"; }
      else if (c == 'P' && deger == PIN_RPWM) { dutyL = 0; dutyR = TAM; durum = "RPWM = 3,3 V sabit"; }
      else if (c == 'P' && deger == PIN_LPWM) { dutyR = 0; dutyL = TAM; durum = "LPWM = 3,3 V sabit"; }
      else if (c == 'S') { dutyR = 0; dutyL = 0; durum = "DUR"; }
      else if (c == 'Z') { noInterrupts(); sayim = 0; interrupts(); Serial.println(">> sayim 0"); }
      else { Serial.printf("Komutlar: F <yuzde>, G <yuzde>, P%d, P%d, S, Z\n", PIN_RPWM, PIN_LPWM); }
      uygula();
      Serial.printf(">> %s   GPIO%d %d%%   GPIO%d %d%%\n", durum,
                    PIN_RPWM, dutyR * 100 / TAM, PIN_LPWM, dutyL * 100 / TAM);
    }
  }
  if (millis() - sonYazma >= 500) {
    sonYazma = millis();
    noInterrupts();
    int32_t c = sayim;
    interrupts();
    Serial.printf("enc sayim %8ld   A B %d%d\n", (long)c, digitalRead(PIN_A), digitalRead(PIN_B));
  }
}
