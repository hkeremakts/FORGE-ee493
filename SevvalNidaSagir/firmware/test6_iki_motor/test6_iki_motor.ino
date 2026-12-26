// RAPTOR - Test 6: iki motor birlikte (ileri / geri / sola / saga), PID YOK
// ESP32 Arduino core 2.x ve 3.x ikisinde de derlenir. Kutuphane yok.
//
// Pinler:
//   SOL: RPWM 18, LPWM 14, encoder A 21, B 22
//   SAG: RPWM 23, LPWM 19, encoder A 32, B 33
//   (13.12.2026: kablajda sol/sag yer degistirdi, pinler buna gore)
//
// Serial Monitor: 115200 baud, satir sonu "Newline".
// Komutlar (sayi = PWM yuzdesi, en fazla 60):
//   I 30  -> ileri  (iki motor %30)
//   G 30  -> geri   (iki motor %30 ters)
//   L 30  -> sola   (sol %15, sag %45: sag hizlanir, sol yavaslar)
//   R 30  -> saga   (sol %45, sag %15)
//   S     -> dur
//   YS / YR -> SOL / SAG motorun yonunu cevir (teker ters donuyorsa)
//   ES / ER -> SOL / SAG encoder isaretini cevir (rpm eksi cikiyorsa)
// 5 sn yeni komut gelmezse motorlar kendiliginden durur.
// Her 0,5 sn: iki motorun PWM'i, rpm'i ve aradaki fark yazilir.

#if __has_include("esp_arduino_version.h")
#include "esp_arduino_version.h"
#endif

const float SAYIM_PER_TUR = 825.0;   // olculdu: 10 tur = 8250
const int PWM_FREKANS = 20000;
const int PWM_BIT = 10;
const int TAM = (1 << PWM_BIT) - 1;
const int MAKS_YUZDE = 60;
// Teker dengeleme (yuzde). Yavas kalan tekerin degerini artir.
// Ornek: SOL yavassa SOL_KAZANC = 110 (sol tekere %10 fazla guc).
// Calisirken TS <sayi> / TR <sayi> ile de degistirilebilir (yeniden baslayinca buraya doner).
int SOL_KAZANC = 100;
int SAG_KAZANC = 100;
const uint32_t ZAMAN_ASIMI_MS = 5000;
const uint32_t YAZMA_MS = 500;

struct Motor {
  const char* ad;
  int rpwm, lpwm, kanalR, kanalL, pinA, pinB;
  int motorYon;            // +1 ya da -1
  int encYon;              // +1 ya da -1
  volatile int32_t sayim;
  volatile uint8_t oncekiAB;
  int32_t oncekiSayim;
  int yuzde;               // -60..60, + = ileri
};

Motor sol = {"SOL", 18, 14, 0, 1, 21, 22, -1, 1};   // 13.12: motor yonu ters (YS)
Motor sag = {"SAG", 23, 19, 2, 3, 32, 33, -1, -1};  // 13.12: motor yonu ters (YR), encoder ters (ER)

portMUX_TYPE kilit = portMUX_INITIALIZER_UNLOCKED;
const int8_t QTABLO[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};

const char* durum = "DUR";
uint32_t sonKomut = 0, sonYazma = 0;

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

void motorSur(Motor& m, int yuzde) {
  yuzde = constrain(yuzde, -MAKS_YUZDE, MAKS_YUZDE);
  m.yuzde = yuzde;
  int kazanc = (&m == &sol) ? SOL_KAZANC : SAG_KAZANC;
  int y = constrain(yuzde * kazanc / 100, -MAKS_YUZDE, MAKS_YUZDE) * m.motorYon;
  int duty = abs(y) * TAM / 100;
  if (y > 0)      { pwmYaz(m.lpwm, m.kanalL, 0); pwmYaz(m.rpwm, m.kanalR, duty); }
  else if (y < 0) { pwmYaz(m.rpwm, m.kanalR, 0); pwmYaz(m.lpwm, m.kanalL, duty); }
  else            { pwmYaz(m.rpwm, m.kanalR, 0); pwmYaz(m.lpwm, m.kanalL, 0); }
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

void dur() { motorSur(sol, 0); motorSur(sag, 0); durum = "DUR"; }

void yardim() {
  Serial.println("Komutlar: I <yuzde> ileri, G <yuzde> geri, L <yuzde> sola, R <yuzde> saga, S dur");
  Serial.println("          YS/YR motor yonu cevir, ES/ER encoder isareti cevir");
  Serial.println("          TS <yuzde> / TR <yuzde> sol / sag teker dengeleme (ornek: TS 110)");
}

void yonleriYaz() {
  Serial.printf(">> SOL motorYon %d encYon %d | SAG motorYon %d encYon %d\n",
                sol.motorYon, sol.encYon, sag.motorYon, sag.encYon);
  Serial.println("   (kalici yapmak icin koddaki 'Motor sol/sag = {...}' satirlarinda son iki sayiyi bunlarla degistir)");
}

void komutIsle(String s) {
  s.trim();
  s.replace("\xC4\xB1", "I");   // Turkce klavye: noktasiz i -> I
  s.replace("\xC4\xB0", "I");   // buyuk noktali I
  s.toUpperCase();
  if (s.length() == 0) return;
  char c = s.charAt(0);
  char c2 = s.length() > 1 ? s.charAt(1) : ' ';
  int h = abs(s.substring(1).toInt());
  if (h == 0) h = 30;                 // sayi yazmazsan %30
  h = constrain(h, 0, MAKS_YUZDE);
  int yavas = h / 2;
  int hizli = constrain(h + h / 2, 0, MAKS_YUZDE);

  if (c == 'T' && (c2 == 'S' || c2 == 'R')) {
    int k = constrain((int)s.substring(2).toInt(), 50, 150);
    if (c2 == 'S') SOL_KAZANC = k; else SAG_KAZANC = k;
    motorSur(sol, sol.yuzde); motorSur(sag, sag.yuzde);
    Serial.printf(">> dengeleme: SOL %d%%  SAG %d%%  (kalici yapmak icin koddaki SOL_KAZANC / SAG_KAZANC)\n", SOL_KAZANC, SAG_KAZANC);
    return;
  }
  if (c == 'Y' && (c2 == 'S' || c2 == 'R')) {
    dur();
    Motor& m = (c2 == 'S') ? sol : sag;
    m.motorYon = -m.motorYon;
    yonleriYaz();
    return;
  }
  if (c == 'E' && (c2 == 'S' || c2 == 'R')) {
    Motor& m = (c2 == 'S') ? sol : sag;
    m.encYon = -m.encYon;
    yonleriYaz();
    return;
  }
  if (c == 'I')      { motorSur(sol, h);      motorSur(sag, h);      durum = "ILERI"; }
  else if (c == 'G') { motorSur(sol, -h);     motorSur(sag, -h);     durum = "GERI"; }
  else if (c == 'L') { motorSur(sol, yavas);  motorSur(sag, hizli);  durum = "SOLA"; }
  else if (c == 'R') { motorSur(sol, hizli);  motorSur(sag, yavas);  durum = "SAGA"; }
  else if (c == 'S') { dur(); }
  else { yardim(); return; }
  sonKomut = millis();
  Serial.printf(">> %s   SOL %d%%   SAG %d%%\n", durum, sol.yuzde, sag.yuzde);
}

float rpmHesapla(Motor& m, float dt) {
  int32_t c = sayimOku(m);
  int32_t fark = c - m.oncekiSayim;
  m.oncekiSayim = c;
  return fark / SAYIM_PER_TUR / dt * 60.0;
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  motorKur(sol, solISR);
  motorKur(sag, sagISR);
  dur();
  delay(300);
  Serial.println("\nRAPTOR Test 6 - iki motor hazir");
  yardim();
}

void loop() {
  if (Serial.available()) komutIsle(Serial.readStringUntil('\n'));

  if ((sol.yuzde != 0 || sag.yuzde != 0) && millis() - sonKomut > ZAMAN_ASIMI_MS) {
    dur();
    Serial.println(">> 5 sn komut yok, DURDU");
  }

  uint32_t simdi = millis();
  if (simdi - sonYazma >= YAZMA_MS) {
    float dt = (simdi - sonYazma) / 1000.0;
    sonYazma = simdi;
    float rSol = rpmHesapla(sol, dt);
    float rSag = rpmHesapla(sag, dt);
    float ort = (fabs(rSol) + fabs(rSag)) / 2.0;
    float farkYuzde = ort > 1.0 ? (rSag - rSol) / ort * 100.0 : 0.0;
    Serial.printf("%-5s | SOL %4d%% %7.1f rpm | SAG %4d%% %7.1f rpm | fark(sag-sol) %6.1f%%\n",
                  durum, sol.yuzde, rSol, sag.yuzde, rSag, farkYuzde);
  }
}
