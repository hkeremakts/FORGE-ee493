// RAPTOR - Test 5: ESP32 + BTS7960 + JGB37-520 (encoder ile)
// Ek kutuphane GEREKMEZ (ESP32Encoder kullanilmiyor).
// ESP32 Arduino core 2.x ve 3.x ikisinde de derlenir.
//
// Serial Monitor: 115200 baud, satir sonu "Newline".
// Komutlar:
//   L 20  -> sol motor %20 ileri      L -20 -> sol motor %20 geri
//   R 20  -> sag motor %20            B 20  -> ikisi birden
//   S     -> dur                      Z     -> encoder sayimini sifirla
// Guvenlik: en fazla %MAKS_YUZDE, son komuttan 5 sn sonra kendiliginden durur.
//
// Ekrandaki "A B" sutunlari encoder pinlerinin o anki seviyesi (0/1).
// Mili elle yavasca cevirince 00 -> 01 -> 11 -> 10 gibi degismeli.
// Hep 00 ya da hep 11 kaliyorsa encoder beslemesini / kablolarini kontrol et.

#if __has_include("esp_arduino_version.h")
#include "esp_arduino_version.h"
#endif

// ---- Pinler ----
const int SOL_RPWM = 23, SOL_LPWM = 19, SOL_A = 32, SOL_B = 33;
const int SAG_RPWM = 18, SAG_LPWM = 27, SAG_A = 25, SAG_B = 26;

// ---- Ayarlar ----
const int PWM_FREKANS = 20000;          // 20 kHz
const int PWM_BIT = 10;                 // 0..1023
const int MAKS_YUZDE = 60;
const uint32_t ZAMAN_ASIMI_MS = 5000;
const float SAYIM_PER_TUR = 825.0;      // olculdu 03.12.2026: 10 tur = 8250
const uint32_t RAMPA_MS = 10;
const uint32_t YAZDIR_MS = 200;

// ---- Motor verisi (Arduino IDE fonksiyon taslaklarini en uste ekledigi icin
//      bu yapi butun fonksiyonlardan ONCE tanimli olmali) ----
volatile int32_t solSayim = 0, sagSayim = 0;
volatile uint8_t solDurum = 0, sagDurum = 0;

struct Motor {
  const char* ad;
  int rpwm, lpwm, kanalR, kanalL, pinA, pinB;
  volatile int32_t* sayim;
  int hedef, simdiki;
  int32_t oncekiSayim;
};

//            ad     RPWM      LPWM      kanal R/L  enc A  enc B  sayim       hedef simdiki onceki
Motor sol = {"SOL", SOL_RPWM, SOL_LPWM, 0, 1,      SOL_A, SOL_B, &solSayim,  0,    0,      0};
Motor sag = {"SAG", SAG_RPWM, SAG_LPWM, 2, 3,      SAG_A, SAG_B, &sagSayim,  0,    0,      0};
uint32_t sonKomut = 0, sonRampa = 0, sonYazdir = 0;

// ---- PWM (core 2.x / 3.x uyumlu) ----
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void pwmKur(int pin, int kanal) { ledcAttach(pin, PWM_FREKANS, PWM_BIT); ledcWrite(pin, 0); }
void pwmYazPin(int pin, int kanal, int duty) { ledcWrite(pin, duty); }
#else
void pwmKur(int pin, int kanal) { ledcSetup(kanal, PWM_FREKANS, PWM_BIT); ledcAttachPin(pin, kanal); ledcWrite(kanal, 0); }
void pwmYazPin(int pin, int kanal, int duty) { ledcWrite(kanal, duty); }
#endif

// ---- Encoder (kesme ile, 4x quadrature) ----
// onceki(2 bit) << 2 | simdiki(2 bit) -> adim (-1, 0, +1)
const int8_t QTABLO[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};

void IRAM_ATTR solISR() {
  uint8_t s = (digitalRead(SOL_A) << 1) | digitalRead(SOL_B);
  solSayim += QTABLO[(solDurum << 2) | s];
  solDurum = s;
}
void IRAM_ATTR sagISR() {
  uint8_t s = (digitalRead(SAG_A) << 1) | digitalRead(SAG_B);
  sagSayim += QTABLO[(sagDurum << 2) | s];
  sagDurum = s;
}


void pwmYaz(Motor& m, int yuzde) {
  int duty = abs(yuzde) * ((1 << PWM_BIT) - 1) / 100;
  if (yuzde > 0)      { pwmYazPin(m.lpwm, m.kanalL, 0); pwmYazPin(m.rpwm, m.kanalR, duty); }
  else if (yuzde < 0) { pwmYazPin(m.rpwm, m.kanalR, 0); pwmYazPin(m.lpwm, m.kanalL, duty); }
  else                { pwmYazPin(m.rpwm, m.kanalR, 0); pwmYazPin(m.lpwm, m.kanalL, 0); }
}

void rampa(Motor& m) {
  if (m.simdiki < m.hedef) m.simdiki++;
  else if (m.simdiki > m.hedef) m.simdiki--;
  pwmYaz(m, m.simdiki);
}

void hedefKoy(Motor& m, int yuzde) { m.hedef = constrain(yuzde, -MAKS_YUZDE, MAKS_YUZDE); }

void komutOku() {
  if (!Serial.available()) return;
  String s = Serial.readStringUntil('\n');
  s.trim();
  if (s.length() == 0) return;
  char c = toupper(s.charAt(0));
  int deger = s.substring(1).toInt();
  sonKomut = millis();
  switch (c) {
    case 'L': hedefKoy(sol, deger); break;
    case 'R': hedefKoy(sag, deger); break;
    case 'B': hedefKoy(sol, deger); hedefKoy(sag, deger); break;
    case 'S': hedefKoy(sol, 0); hedefKoy(sag, 0); break;
    case 'Z': solSayim = 0; sagSayim = 0; sol.oncekiSayim = 0; sag.oncekiSayim = 0; break;
    default: Serial.println("Komutlar: L <yuzde>, R <yuzde>, B <yuzde>, S, Z"); return;
  }
  Serial.printf(">> hedef SOL %d%%  SAG %d%%\n", sol.hedef, sag.hedef);
}

void yazdir(Motor& m, float dt) {
  int32_t sayim = *m.sayim;
  float rpm = (sayim - m.oncekiSayim) / SAYIM_PER_TUR / dt * 60.0f;
  m.oncekiSayim = sayim;
  Serial.printf("%s pwm %4d%%  sayim %8ld  teker %7.1f rpm  A B %d%d | ",
                m.ad, m.simdiki, (long)sayim, rpm, digitalRead(m.pinA), digitalRead(m.pinB));
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  pwmKur(SOL_RPWM, 0); pwmKur(SOL_LPWM, 1);
  pwmKur(SAG_RPWM, 2); pwmKur(SAG_LPWM, 3);

  const int encPinleri[] = {SOL_A, SOL_B, SAG_A, SAG_B};
  for (int p : encPinleri) pinMode(p, INPUT_PULLUP);
  solDurum = (digitalRead(SOL_A) << 1) | digitalRead(SOL_B);
  sagDurum = (digitalRead(SAG_A) << 1) | digitalRead(SAG_B);
  attachInterrupt(digitalPinToInterrupt(SOL_A), solISR, CHANGE);
  attachInterrupt(digitalPinToInterrupt(SOL_B), solISR, CHANGE);
  attachInterrupt(digitalPinToInterrupt(SAG_A), sagISR, CHANGE);
  attachInterrupt(digitalPinToInterrupt(SAG_B), sagISR, CHANGE);

  delay(300);
#if defined(ESP_ARDUINO_VERSION_MAJOR)
  Serial.printf("\nRAPTOR Test 5 hazir (ESP32 core %d.%d.%d)\n", ESP_ARDUINO_VERSION_MAJOR, ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH);
#else
  Serial.println("\nRAPTOR Test 5 hazir");
#endif
  Serial.println("Ornek: L 20  (sol motor %20)   S: dur   Z: sayimi sifirla");
}

void loop() {
  uint32_t t = millis();
  komutOku();
  if ((sol.hedef || sag.hedef) && t - sonKomut > ZAMAN_ASIMI_MS) {
    hedefKoy(sol, 0); hedefKoy(sag, 0);
    Serial.println(">> zaman asimi: duruyorum");
  }
  if (t - sonRampa >= RAMPA_MS) { sonRampa = t; rampa(sol); rampa(sag); }
  if (t - sonYazdir >= YAZDIR_MS) {
    float dt = (t - sonYazdir) / 1000.0f;
    sonYazdir = t;
    yazdir(sol, dt);
    yazdir(sag, dt);
    Serial.println();
  }
}
