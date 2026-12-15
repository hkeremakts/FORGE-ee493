// RAPTOR - ESP32 DevKit V1 (30 pin) TUM PIN testi (kutuphane YOK)
// Amac: lehimi saglam olan pinleri bulup not etmek.
// ONCE pinlere bagli HER SEYI cikar (driver, encoder vs.).
//
// Serial Monitor: 115200 baud, satir sonu "Newline".
//
// CIKIS TESTI (multimetre ile; siyah prob GND'de):
//   H23  -> GPIO 23 = 3,3 V        L23 -> GPIO 23 = 0 V
//   Y23  -> GPIO 23 saniyede bir yanip soner (lehime bastirip izle)
//   A    -> tum cikis pinleri 3,3 V     Z -> tum cikis pinleri 0 V
//   T    -> sirayla tara: her pin 3 sn 3,3 V olur, hangisi oldugu yazilir
//
// GIRIS TESTI (multimetre gerekmez):
//   G    -> giris modu: tum pinler pull-up'li giris olur.
//           Bir jumper'in bir ucunu GND'ye tak, diger ucuyla pinlere tek tek dokun.
//           Seviyesi degisen pin ekrana "GPIO xx: 1 -> 0" diye yazilir.
//           34/35/36/39 sadece giris pinidir ve pull-up'lari YOKTUR:
//           bunlara once 3V3'e, sonra GND'ye dokunarak bak.
//   S    -> her seyi durdur, tum pinler 0 V cikis
//   ?    -> liste
//
// Listede olmayan pinler: 1/3 (USB seri, Serial Monitor bunlari kullaniyor),
// 6-11 (flash bellek, kartta disari cikmiyor).
// 2, 5, 12, 15 strapping pinleri: test edilir ama aracta 12'yi encoder'a verme.

const int CIKIS[] = {2, 4, 5, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33};
const int N_CIKIS = sizeof(CIKIS) / sizeof(CIKIS[0]);
const int SADECE_GIRIS[] = {34, 35, 36, 39};
const int N_GIRIS = sizeof(SADECE_GIRIS) / sizeof(SADECE_GIRIS[0]);

enum Mod { BOS, YANIP, TARA, GIRIS };
Mod mod = BOS;
int yanipPin = -1;
bool yanipSeviye = false;
int taraIndex = 0;
uint32_t sonZaman = 0;
int oncekiSeviye[40];

bool cikisPiniMi(int p) {
  for (int i = 0; i < N_CIKIS; i++) if (CIKIS[i] == p) return true;
  return false;
}

void hepsiCikisSifir() {
  for (int i = 0; i < N_CIKIS; i++) { pinMode(CIKIS[i], OUTPUT); digitalWrite(CIKIS[i], LOW); }
}

void liste() {
  Serial.print("Cikis pinleri : ");
  for (int i = 0; i < N_CIKIS; i++) Serial.printf("%d ", CIKIS[i]);
  Serial.print("\nSadece giris  : ");
  for (int i = 0; i < N_GIRIS; i++) Serial.printf("%d ", SADECE_GIRIS[i]);
  Serial.println("\nKomutlar: H<pin>, L<pin>, Y<pin>, A, Z, T, G, S");
}

void girisModu() {
  for (int i = 0; i < N_CIKIS; i++) pinMode(CIKIS[i], INPUT_PULLUP);
  for (int i = 0; i < N_GIRIS; i++) pinMode(SADECE_GIRIS[i], INPUT);
  Serial.println(">> GIRIS MODU. Baslangic seviyeleri (pull-up'li pinler 1 olmali):");
  for (int i = 0; i < N_CIKIS; i++) {
    oncekiSeviye[CIKIS[i]] = digitalRead(CIKIS[i]);
    Serial.printf("   GPIO %2d = %d%s\n", CIKIS[i], oncekiSeviye[CIKIS[i]],
                  oncekiSeviye[CIKIS[i]] ? "" : "   <-- 0 okuyor: GND'ye mi degiyor / kisa devre mi?");
  }
  for (int i = 0; i < N_GIRIS; i++) {
    oncekiSeviye[SADECE_GIRIS[i]] = digitalRead(SADECE_GIRIS[i]);
    Serial.printf("   GPIO %2d = %d   (pull-up yok, bos iken rastgele olabilir)\n",
                  SADECE_GIRIS[i], oncekiSeviye[SADECE_GIRIS[i]]);
  }
  Serial.println(">> Simdi GND'ye bagli jumper ile pinlere tek tek dokun. Cikmak icin S.");
}

void girisKontrol() {
  for (int i = 0; i < N_CIKIS + N_GIRIS; i++) {
    int p = (i < N_CIKIS) ? CIKIS[i] : SADECE_GIRIS[i - N_CIKIS];
    int s = digitalRead(p);
    if (s != oncekiSeviye[p]) {
      Serial.printf("   GPIO %2d: %d -> %d\n", p, oncekiSeviye[p], s);
      oncekiSeviye[p] = s;
    }
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  hepsiCikisSifir();
  delay(300);
  Serial.println("\nRAPTOR ESP32 tum pin testi hazir");
  liste();
}

void loop() {
  if (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    s.toUpperCase();
    if (s.length() > 0) {
      char c = s.charAt(0);
      int pin = s.substring(1).toInt();
      bool pinVar = s.length() > 1;

      if ((c == 'H' || c == 'L' || c == 'Y') && pinVar && !cikisPiniMi(pin)) {
        Serial.printf(">> GPIO %d cikis listesinde yok (34/35/36/39 sadece giris; G ile test et)\n", pin);
      } else if (c == 'H' || c == 'L') {
        if (mod != BOS) { mod = BOS; hepsiCikisSifir(); }
        pinMode(pin, OUTPUT);
        digitalWrite(pin, c == 'H' ? HIGH : LOW);
        Serial.printf(">> GPIO %d = %s\n", pin, c == 'H' ? "3,3 V (HIGH)" : "0 V (LOW)");
      } else if (c == 'Y') {
        hepsiCikisSifir();
        mod = YANIP; yanipPin = pin; yanipSeviye = false; sonZaman = millis();
        Serial.printf(">> GPIO %d yanip sonuyor (1 sn). Durdurmak icin S\n", pin);
      } else if (c == 'A') {
        mod = BOS;
        for (int i = 0; i < N_CIKIS; i++) { pinMode(CIKIS[i], OUTPUT); digitalWrite(CIKIS[i], HIGH); }
        Serial.println(">> TUM cikis pinleri 3,3 V");
      } else if (c == 'Z' || c == 'S') {
        mod = BOS; hepsiCikisSifir();
        Serial.println(">> tum pinler 0 V, durdu");
      } else if (c == 'T') {
        hepsiCikisSifir();
        mod = TARA; taraIndex = -1; sonZaman = millis() - 3000;
        Serial.println(">> TARAMA: her pin 3 sn 3,3 V olacak. Durdurmak icin S");
      } else if (c == 'G') {
        mod = GIRIS; girisModu();
      } else {
        liste();
      }
    }
  }

  uint32_t simdi = millis();
  if (mod == YANIP && simdi - sonZaman >= 1000) {
    sonZaman = simdi;
    yanipSeviye = !yanipSeviye;
    digitalWrite(yanipPin, yanipSeviye);
    Serial.printf("   GPIO %d = %s\n", yanipPin, yanipSeviye ? "3,3 V" : "0 V");
  } else if (mod == TARA && simdi - sonZaman >= 3000) {
    sonZaman = simdi;
    if (taraIndex >= 0) digitalWrite(CIKIS[taraIndex], LOW);
    taraIndex++;
    if (taraIndex >= N_CIKIS) {
      mod = BOS;
      Serial.println(">> TARAMA BITTI");
    } else {
      digitalWrite(CIKIS[taraIndex], HIGH);
      Serial.printf("   [%2d/%d] GPIO %2d = 3,3 V   (digerleri 0)\n", taraIndex + 1, N_CIKIS, CIKIS[taraIndex]);
    }
  } else if (mod == GIRIS) {
    girisKontrol();
    delay(5);
  }
}
