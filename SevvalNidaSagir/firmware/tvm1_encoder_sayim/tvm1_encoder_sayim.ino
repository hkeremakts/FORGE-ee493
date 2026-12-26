// RAPTOR - T-VM1: 10 teker turunda encoder sayimi (Table 2)
// Motorlar SURULMEZ: teker elle 10 tur cevrilir (boya isareti + sabit gosterge ile sayilir).
// Kutuphane yok. ESP32 core 2.x / 3.x.
//
// Pinler (13.12.2026 kablaji):  SOL encoder A 21, B 22   |   SAG encoder A 32, B 33
// Isaretler Test 7-9 ile ayni: teker ILERI donunce sayim ARTI.
//
// Serial Monitor 115200, "New Line".
//   Z  -> iki sayimi sifirla (her denemeden once)
//   K  -> denemeyi kaydet: iki tekerin sayimi ve 8360'a gore hata (%) yazilir
//   T  -> kaydedilen tum denemeleri tablo halinde yaz (kopyalamak icin)
//   X  -> kayitlari temizle
// Her 0,5 sn canli sayim yazilir.

const float BEKLENEN = 8360.0;   // 836 sayim/tur x 10 tur (test belgesindeki deger)
const int MAKS_KAYIT = 40;

struct Enc { const char* ad; int pinA, pinB, yon; volatile int32_t sayim; volatile uint8_t onceki; };
Enc sol = {"SOL", 21, 22, 1, 0, 0};
Enc sag = {"SAG", 32, 33, -1, 0, 0};    // 13.12: sag encoder ters (ER)

portMUX_TYPE kilit = portMUX_INITIALIZER_UNLOCKED;
const int8_t QTABLO[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};

int32_t kayitSol[MAKS_KAYIT], kayitSag[MAKS_KAYIT];
int kayitSayisi = 0;
uint32_t sonYazma = 0;

void IRAM_ATTR guncelle(Enc& e) {
  uint8_t ab = (digitalRead(e.pinA) << 1) | digitalRead(e.pinB);
  e.sayim = e.sayim + QTABLO[(e.onceki << 2) | ab];
  e.onceki = ab;
}
void IRAM_ATTR solISR() { portENTER_CRITICAL_ISR(&kilit); guncelle(sol); portEXIT_CRITICAL_ISR(&kilit); }
void IRAM_ATTR sagISR() { portENTER_CRITICAL_ISR(&kilit); guncelle(sag); portEXIT_CRITICAL_ISR(&kilit); }

int32_t oku(Enc& e) {
  portENTER_CRITICAL(&kilit);
  int32_t c = e.sayim;
  portEXIT_CRITICAL(&kilit);
  return c * e.yon;
}

void kur(Enc& e, void (*isr)()) {
  pinMode(e.pinA, INPUT_PULLUP);
  pinMode(e.pinB, INPUT_PULLUP);
  e.onceki = (digitalRead(e.pinA) << 1) | digitalRead(e.pinB);
  attachInterrupt(digitalPinToInterrupt(e.pinA), isr, CHANGE);
  attachInterrupt(digitalPinToInterrupt(e.pinB), isr, CHANGE);
}

float hata(int32_t c) { return (fabs((float)c) - BEKLENEN) / BEKLENEN * 100.0; }

void sifirla() {
  portENTER_CRITICAL(&kilit);
  sol.sayim = 0; sag.sayim = 0;
  portEXIT_CRITICAL(&kilit);
}

void tabloYaz() {
  Serial.println("\n#   SOL sayim  hata%    SAG sayim  hata%");
  for (int i = 0; i < kayitSayisi; i++) {
    Serial.printf("%-3d %9ld  %+6.2f   %9ld  %+6.2f\n", i + 1,
                  (long)kayitSol[i], hata(kayitSol[i]), (long)kayitSag[i], hata(kayitSag[i]));
  }
  Serial.println("(Isaret: + ileri, - geri. Hata mutlak degere gore hesaplanir.)\n");
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  kur(sol, solISR);
  kur(sag, sagISR);
  delay(300);
  Serial.println("\nRAPTOR T-VM1 encoder sayimi hazir.  Z sifirla, K kaydet, T tablo, X temizle");
}

void loop() {
  if (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    s.toUpperCase();
    if (s == "Z") { sifirla(); Serial.println(">> sayimlar 0"); }
    else if (s == "K") {
      if (kayitSayisi < MAKS_KAYIT) {
        kayitSol[kayitSayisi] = oku(sol);
        kayitSag[kayitSayisi] = oku(sag);
        kayitSayisi++;
        Serial.printf(">> deneme %d kaydedildi:  SOL %ld (%+.2f %%)   SAG %ld (%+.2f %%)\n", kayitSayisi,
                      (long)kayitSol[kayitSayisi - 1], hata(kayitSol[kayitSayisi - 1]),
                      (long)kayitSag[kayitSayisi - 1], hata(kayitSag[kayitSayisi - 1]));
      } else Serial.println(">> kayit dolu, T ile yazdir sonra X ile temizle");
    }
    else if (s == "T") tabloYaz();
    else if (s == "X") { kayitSayisi = 0; Serial.println(">> kayitlar temizlendi"); }
    else if (s.length() > 0) Serial.println("Komutlar: Z sifirla, K kaydet, T tablo, X temizle");
  }
  if (millis() - sonYazma >= 500) {
    sonYazma = millis();
    Serial.printf("SOL %7ld   SAG %7ld\n", (long)oku(sol), (long)oku(sag));
  }
}
