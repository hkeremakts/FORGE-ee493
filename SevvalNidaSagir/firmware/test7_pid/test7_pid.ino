// RAPTOR - Test 7: iki teker HIZ KONTROLU (PI geri besleme)
// ESP32 Arduino core 2.x ve 3.x ikisinde de derlenir. Kutuphane yok.
//
// Fark (Test 6'ya gore): artik PWM yuzdesi degil, istenen TEKER HIZI (rpm) yazilir.
// Kod her 50 ms'de encoder'dan gercek hizi olcer ve PWM'i kendisi ayarlar:
//   PWM = ileri besleme (KF * hedef + baslama payi) + KP * hata + KI * hatanin toplami
// Boylece iki teker ayni hedefte ayni hizda doner, elle dengeleme (TS/TR) gerekmez.
//
// Pinler (13.12.2026 kablaji):
//   SOL: RPWM 18, LPWM 14, encoder A 21, B 22
//   SAG: RPWM 23, LPWM 19, encoder A 32, B 33
//
// Serial Monitor: 115200 baud, "New Line".
// Komutlar (sayi = teker hizi, rpm; yazmazsan 60):
//   I 60   -> ileri, iki teker 60 rpm
//   G 60   -> geri
//   L 60   -> sola (sol 30, sag 60 rpm)
//   R 60   -> saga (sol 60, sag 30 rpm)
//   S      -> dur
//   KP 0.12 / KI 0.8 / KF 0.1 -> kazanclari calisirken degistir (ayar icin)
//   YS/YR, ES/ER -> motor yonu / encoder isareti cevir (gerekirse)
// 5 sn yeni komut gelmezse motorlar durur. PWM en fazla %60.

#if __has_include("esp_arduino_version.h")
#include "esp_arduino_version.h"
#endif

const float SAYIM_PER_TUR = 825.0;    // olculdu: 10 tur = 8250
const int PWM_FREKANS = 20000;
const int PWM_BIT = 10;
const int TAM = (1 << PWM_BIT) - 1;
const float MAKS_YUZDE = 60.0;        // PWM ust siniri
const float MAKS_RPM = 250.0;         // komut ust siniri
const uint32_t KONTROL_MS = 50;       // kontrol dongusu: 20 Hz
const uint32_t YAZMA_MS = 250;
const uint32_t ZAMAN_ASIMI_MS = 5000;

// Kazanclar (ilk deneme degerleri; KP/KI/KF komutlariyla ayarlanabilir)
float KP = 0.12;        // % PWM / rpm hata
float KI = 0.80;        // % PWM / (rpm hata * s)
float KF = 0.10;        // % PWM / rpm hedef (ileri besleme)
float BASLAMA = 4.0;    // % PWM: motorun surtunmesini yenmek icin sabit pay
const float FILTRE = 0.5;   // hiz olcumu yumusatma (0..1, buyuk = daha hizli tepki)

struct Motor {
  const char* ad;
  int rpwm, lpwm, kanalR, kanalL, pinA, pinB;
  int motorYon;            // +1 ya da -1
  int encYon;              // +1 ya da -1
  volatile int32_t sayim;
  volatile uint8_t oncekiAB;
  int32_t oncekiSayim;
  float hedef;             // rpm
  float olcum;             // rpm (filtrelenmis)
  float integral;          // % PWM
  float pwm;               // % PWM (-60..60)
};

Motor sol = {"SOL", 18, 14, 0, 1, 21, 22, -1, 1};   // 13.12: motor yonu ters
Motor sag = {"SAG", 23, 19, 2, 3, 32, 33, -1, -1};  // 13.12: motor yonu ters, encoder ters

portMUX_TYPE kilit = portMUX_INITIALIZER_UNLOCKED;
const int8_t QTABLO[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};

const char* durum = "DUR";
uint32_t sonKomut = 0, sonKontrol = 0, sonYazma = 0;

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void pwmKur(int pin, int kanal) { ledcAttach(pin, PWM_FREKANS, PWM_BIT); ledcWrite(pin, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(pin, duty); }
#else
void pwmKur(int pin, int kanal) { ledcSetup(kanal, PWM_FREKANS, PWM_BIT); ledcAttachPin(pin, kanal); ledcWrite(kanal, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(kanal, duty); }
#endif

void IRAM_ATTR encoderGuncelle(Motor& m) {
  uint8_t ab = (digitalRead(m.pinA) << 1) | digitalRead(m.pinB);
  m.sayim = m.sayim + QTABLO[(m.oncekiAB << 2) | ab];
  m.oncekiAB = ab;
}
void IRAM_ATTR solISR() { portENTER_CRITICAL_ISR(&kilit); encoderGuncelle(sol); portEXIT_CRITICAL_ISR(&kilit); }
void IRAM_ATTR sagISR() { portENTER_CRITICAL_ISR(&kilit); encoderGuncelle(sag); portEXIT_CRITICAL_ISR(&kilit); }

int32_t sayimOku(Motor& m) {
  portENTER_CRITICAL(&kilit);
  int32_t c = m.sayim;
  portEXIT_CRITICAL(&kilit);
  return c * m.encYon;
}

// PWM'i motora yaz (yuzde, + = ileri)
void pwmUygula(Motor& m, float yuzde) {
  yuzde = constrain(yuzde, -MAKS_YUZDE, MAKS_YUZDE);
  m.pwm = yuzde;
  float y = yuzde * m.motorYon;
  int duty = (int)(fabs(y) * TAM / 100.0);
  if (y > 0)      { pwmYaz(m.lpwm, m.kanalL, 0); pwmYaz(m.rpwm, m.kanalR, duty); }
  else if (y < 0) { pwmYaz(m.rpwm, m.kanalR, 0); pwmYaz(m.lpwm, m.kanalL, duty); }
  else            { pwmYaz(m.rpwm, m.kanalR, 0); pwmYaz(m.lpwm, m.kanalL, 0); }
}

void hedefVer(Motor& m, float rpm) {
  rpm = constrain(rpm, -MAKS_RPM, MAKS_RPM);
  if (rpm == 0 || (rpm > 0) != (m.hedef > 0)) m.integral = 0;   // yon degisince sifirla
  m.hedef = rpm;
}

// Bir motor icin bir kontrol adimi
void kontrolEt(Motor& m, float dt) {
  int32_t c = sayimOku(m);
  float ham = (c - m.oncekiSayim) / SAYIM_PER_TUR / dt * 60.0;
  m.oncekiSayim = c;
  m.olcum = FILTRE * ham + (1.0 - FILTRE) * m.olcum;

  if (m.hedef == 0) { m.integral = 0; pwmUygula(m, 0); return; }

  float hata = m.hedef - m.olcum;
  float ileri = KF * m.hedef + (m.hedef > 0 ? BASLAMA : -BASLAMA);
  float u = ileri + KP * hata + m.integral;
  // integral: cikis sinirdayken ayni yone daha fazla biriktirme (anti-windup)
  bool doymus = (u >= MAKS_YUZDE && hata > 0) || (u <= -MAKS_YUZDE && hata < 0);
  if (!doymus) m.integral += KI * hata * dt;
  m.integral = constrain(m.integral, -MAKS_YUZDE, MAKS_YUZDE);
  pwmUygula(m, ileri + KP * hata + m.integral);
}

void motorKur(Motor& m, void (*isr)()) {
  pwmKur(m.rpwm, m.kanalR);
  pwmKur(m.lpwm, m.kanalL);
  pinMode(m.pinA, INPUT_PULLUP);
  pinMode(m.pinB, INPUT_PULLUP);
  m.oncekiAB = (digitalRead(m.pinA) << 1) | digitalRead(m.pinB);
  attachInterrupt(digitalPinToInterrupt(m.pinA), isr, CHANGE);
  attachInterrupt(digitalPinToInterrupt(m.pinB), isr, CHANGE);
}

void dur() {
  hedefVer(sol, 0); hedefVer(sag, 0);
  pwmUygula(sol, 0); pwmUygula(sag, 0);
  durum = "DUR";
}

void yardim() {
  Serial.println("Komutlar: I <rpm> ileri, G <rpm> geri, L <rpm> sola, R <rpm> saga, S dur  (ornek: I 60)");
  Serial.println("          KP/KI/KF <sayi> kazanc ayari, YS/YR motor yonu, ES/ER encoder isareti");
  Serial.printf ("          simdiki kazanclar: KP %.3f  KI %.3f  KF %.3f\n", KP, KI, KF);
}

void komutIsle(String s) {
  s.trim();
  s.replace("\xC4\xB1", "I");   // Turkce klavye: noktasiz i
  s.replace("\xC4\xB0", "I");
  s.toUpperCase();
  if (s.length() == 0) return;
  char c = s.charAt(0);
  char c2 = s.length() > 1 ? s.charAt(1) : ' ';

  if (c == 'K' && (c2 == 'P' || c2 == 'I' || c2 == 'F')) {
    float v = s.substring(2).toFloat();
    if (v < 0) v = 0;
    if (c2 == 'P') KP = v; else if (c2 == 'I') KI = v; else KF = v;
    Serial.printf(">> kazanclar: KP %.3f  KI %.3f  KF %.3f\n", KP, KI, KF);
    return;
  }
  if (c == 'Y' && (c2 == 'S' || c2 == 'R')) {
    dur();
    Motor& m = (c2 == 'S') ? sol : sag;
    m.motorYon = -m.motorYon;
    Serial.printf(">> %s motorYon %d\n", m.ad, m.motorYon);
    return;
  }
  if (c == 'E' && (c2 == 'S' || c2 == 'R')) {
    Motor& m = (c2 == 'S') ? sol : sag;
    m.encYon = -m.encYon;
    Serial.printf(">> %s encYon %d\n", m.ad, m.encYon);
    return;
  }

  float h = fabs(s.substring(1).toFloat());
  if (h == 0) h = 60;
  h = constrain(h, 0.0f, MAKS_RPM);
  if (c == 'I')      { hedefVer(sol, h);     hedefVer(sag, h);     durum = "ILERI"; }
  else if (c == 'G') { hedefVer(sol, -h);    hedefVer(sag, -h);    durum = "GERI"; }
  else if (c == 'L') { hedefVer(sol, h / 2); hedefVer(sag, h);     durum = "SOLA"; }
  else if (c == 'R') { hedefVer(sol, h);     hedefVer(sag, h / 2); durum = "SAGA"; }
  else if (c == 'S') { dur(); }
  else { yardim(); return; }
  sonKomut = millis();
  Serial.printf(">> %s   hedef SOL %.0f rpm   SAG %.0f rpm\n", durum, sol.hedef, sag.hedef);
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  motorKur(sol, solISR);
  motorKur(sag, sagISR);
  dur();
  delay(300);
  sol.oncekiSayim = sayimOku(sol);
  sag.oncekiSayim = sayimOku(sag);
  sonKontrol = millis();
  Serial.println("\nRAPTOR Test 7 - PI hiz kontrolu hazir");
  yardim();
}

void loop() {
  if (Serial.available()) komutIsle(Serial.readStringUntil('\n'));

  if ((sol.hedef != 0 || sag.hedef != 0) && millis() - sonKomut > ZAMAN_ASIMI_MS) {
    dur();
    Serial.println(">> 5 sn komut yok, DURDU");
  }

  uint32_t simdi = millis();
  if (simdi - sonKontrol >= KONTROL_MS) {
    float dt = (simdi - sonKontrol) / 1000.0;
    sonKontrol = simdi;
    kontrolEt(sol, dt);
    kontrolEt(sag, dt);
  }

  if (simdi - sonYazma >= YAZMA_MS) {
    sonYazma = simdi;
    Serial.printf("%-5s | SOL hedef %5.0f  olcum %6.1f rpm  pwm %5.1f%% | SAG hedef %5.0f  olcum %6.1f rpm  pwm %5.1f%%\n",
                  durum, sol.hedef, sol.olcum, sol.pwm, sag.hedef, sag.olcum, sag.pwm);
  }
}
