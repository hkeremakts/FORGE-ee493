// RAPTOR - Hangi pin ESP'yi resetliyor? (kutuphane YOK)
// Pinleri TEK TEK, 0,5 sn arayla HIGH yapar. Her pinden once numarasini
// resetten etkilenmeyen RTC hafizasina yazar. ESP resetlenirse acilista
// hangi pinde resetlendigini ve reset sebebini yazar.
//
// Serial Monitor: 115200 baud, "Newline".  ONCE pinlere bagli her seyi cikar.
// Komut:  B -> basla      S -> hepsini 0 yap
#include "esp_system.h"
#include "esp_attr.h"

const int P[] = {2, 4, 5, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33};
const int N = sizeof(P) / sizeof(P[0]);
const uint32_t SIHIR = 0xC0FFEE42;

RTC_NOINIT_ATTR uint32_t rtcSihir;
RTC_NOINIT_ATTR int rtcIndex;

const char* sebepAdi(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON:  return "guc verildi (normal)";
    case ESP_RST_EXT:      return "EN dugmesi";
    case ESP_RST_SW:       return "yazilim (kod / yukleme)";
    case ESP_RST_PANIC:    return "KOD COKTU (panic)";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:      return "KOD KILITLENDI (watchdog)";
    case ESP_RST_BROWNOUT: return "VOLTAJ DUSTU (brownout) -> kisa devre / zayif USB";
    default:               return "diger";
  }
}

void hepsiSifir() {
  for (int i = 0; i < N; i++) { pinMode(P[i], OUTPUT); digitalWrite(P[i], LOW); }
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  hepsiSifir();
  delay(500);
  esp_reset_reason_t r = esp_reset_reason();
  Serial.printf("\n=== RAPTOR pin bul ===\nSon reset sebebi: %s\n", sebepAdi(r));
  if (rtcSihir == SIHIR && rtcIndex >= 0 && rtcIndex < N) {
    Serial.printf("!!! Onceki denemede GPIO %d HIGH yapilirken ESP RESETLENDI.\n", P[rtcIndex]);
    Serial.printf("!!! O ana kadar HIGH olan pinler: ");
    for (int i = 0; i <= rtcIndex; i++) Serial.printf("%d ", P[i]);
    Serial.println("\n!!! En supheli pin: son yazilan. Tek basina H ile tekrar dene.");
  }
  rtcSihir = 0;
  Serial.println("Baslatmak icin B yaz.");
}

void loop() {
  if (!Serial.available()) return;
  String s = Serial.readStringUntil('\n');
  s.trim();
  s.toUpperCase();
  if (s == "S") { hepsiSifir(); Serial.println(">> hepsi 0"); return; }
  if (s != "B") { Serial.println("B = basla, S = hepsi 0"); return; }

  hepsiSifir();
  Serial.println(">> Pinler tek tek HIGH yapiliyor (oncekiler HIGH kaliyor):");
  for (int i = 0; i < N; i++) {
    rtcSihir = SIHIR;
    rtcIndex = i;
    Serial.printf("   [%2d/%d] GPIO %2d -> HIGH ... ", i + 1, N, P[i]);
    Serial.flush();
    delay(50);
    digitalWrite(P[i], HIGH);
    delay(500);
    Serial.println("tamam");
  }
  rtcSihir = 0;
  Serial.println(">> 19 pinin hepsi HIGH, RESET YOK. Kod ve pinler sorunsuz.");
  Serial.println(">> Yani A komutundaki reset, pinlerin ayni anda acilmasindan / USB beslemesinden.");
}
