// RAPTOR - Test 9: Wi-Fi surus + ENCODER ILE KONUM TAHMINI (odometri)
// 450 rpm surumu (14.12.2026): MAKS_RPM 150 -> 450, PWM tavani %60 -> %100, web hiz surgusu 450'ye kadar.
// Geri kalan her sey test9_odometri.ino ile ayni.
// Test 8'in aynisi; ek olarak sayfada x, y, aci, gidilen yol, SIFIRLA butonu ve yol haritasi var.
//
// ODOMETRI: her 50 ms'de iki tekerin ne kadar dondugu okunur.
//   d  = (sol + sag) / 2          -> aracin ilerledigi mesafe
//   da = (sag - sol) / IZ         -> aracin dondugu aci (IZ = iki teker arasi)
//   x += d*cos(a + da/2),  y += d*sin(a + da/2),  a += da
// Eksenler: SIFIRLA'ya basildigi andaki yer (0,0); x = aracin o anki onu, y = sol tarafi,
//           aci saat yonunun tersine (sola donus) pozitif.
// Kalibrasyon (Serial'den): TC <mm> teker capi, TI <mm> iki teker arasi. Ornek: TC 64.3
// ESP32 Arduino core 3.x (3.3.13 ile denendi). Ek kutuphane yok (WiFi ve WebServer core'la gelir).
//
// KULLANIM
//   1) Kodu USB ile yukle.
//   2) Bilgisayar / telefon Wi-Fi listesinden "RAPTOR" agina baglan (sifre: raptor123).
//   3) Safari'de  192.168.4.1  adresini ac.
//   4) Butona BASILI TUTTUKCA arac gider, birakinca durur. Bilgisayarda ok tuslari da calisir.
//   Guvenlik: sayfadan 0,5 sn komut gelmezse (Wi-Fi koptu, sekme kapandi) motorlar durur.
//
//   USB takiliysa Serial Monitor (115200) da calisir: rpm satirlari akar, Test 7 komutlari
//   (I 60, G 60, L 60, R 60, S, KP/KI/KF) yazilabilir. Serial komutlarinda zaman asimi 5 sn.
//
// Pinler (13.12.2026 kablaji):
//   SOL: RPWM 18, LPWM 14, encoder A 21, B 22
//   SAG: RPWM 23, LPWM 19, encoder A 32, B 33

#include <WiFi.h>
#include <WebServer.h>
#if __has_include("esp_arduino_version.h")
#include "esp_arduino_version.h"
#endif

// ---------- Wi-Fi ----------
const char* AG_ADI = "RAPTOR";
const char* AG_SIFRE = "raptor123";      // en az 8 karakter olmali
WebServer sunucu(80);

// ---------- Surus ayarlari ----------
const float SAYIM_PER_TUR = 825.0;       // olculdu: 10 tur = 8250
const int PWM_FREKANS = 20000;
const int PWM_BIT = 10;
const int TAM = (1 << PWM_BIT) - 1;
const float MAKS_YUZDE = 100.0;          // PWM ust siniri (450 rpm'e yetismesi icin; eskisi 60)
const float MAKS_RPM = 450.0;            // en yuksek teker hizi (65 mm teker: 1,53 m/s; eskisi 150)
const uint32_t KONTROL_MS = 50;          // kontrol dongusu 20 Hz
const uint32_t YAZMA_MS = 500;           // Serial'e yazma araligi
const uint32_t WEB_ZAMAN_ASIMI = 500;    // web komutu kesilirse dur
const uint32_t SERIAL_ZAMAN_ASIMI = 5000;

float KP = 0.12;        // % PWM / rpm hata
float KI = 0.80;        // % PWM / (rpm hata * s)
float KF = 0.10;        // % PWM / rpm hedef
float BASLAMA = 4.0;    // % PWM surtunme payi
const float FILTRE = 0.5;

// ---------- Odometri ----------
float TEKER_CAP_MM = 65.0;      // kalibrasyonla duzeltilecek (3 m duz surus testi)
float IZ_MM = 184.0;            // iki tekerin temas noktalari arasi (yerinde 5 tur testi)
float odoX = 0, odoY = 0, odoA = 0;   // mm, mm, radyan
float odoYol = 0;                     // toplam gidilen yol, mm

struct Motor {
  const char* ad;
  int rpwm, lpwm, kanalR, kanalL, pinA, pinB;
  int motorYon;
  int encYon;
  volatile int32_t sayim;
  volatile uint8_t oncekiAB;
  int32_t oncekiSayim;
  float hedef;
  float olcum;
  float integral;
  float pwm;
  int32_t adim;            // son kontrol adimindaki sayim farki (odometri icin)
};

Motor sol = {"SOL", 18, 14, 0, 1, 21, 22, -1, 1};   // 13.12: motor yonu ters
Motor sag = {"SAG", 23, 19, 2, 3, 32, 33, -1, -1};  // 13.12: motor yonu ters, encoder ters

portMUX_TYPE kilit = portMUX_INITIALIZER_UNLOCKED;
const int8_t QTABLO[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};

const char* durum = "DUR";
uint32_t sonKomut = 0, zamanAsimi = SERIAL_ZAMAN_ASIMI;
uint32_t sonKontrol = 0, sonYazma = 0;

// ---------- Web sayfasi ----------
const char SAYFA[] PROGMEM = R"rawliteral(<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>RAPTOR</title><style>
*{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
body{margin:0;font-family:-apple-system,Helvetica,Arial,sans-serif;background:#14181d;color:#eef1f4;
display:flex;flex-direction:column;align-items:center;padding:18px}
h1{margin:4px 0 2px;font-size:22px;letter-spacing:.08em}.alt{color:#8b96a3;font-size:13px;margin-bottom:14px}
.pad{display:grid;grid-template-columns:repeat(3,96px);grid-template-rows:repeat(3,96px);gap:10px;touch-action:none}
button{border:0;border-radius:16px;background:#2a3139;color:#eef1f4;font-size:16px;font-weight:600;touch-action:none}
button.on{background:#2f7de1}#dur{background:#b3261e}
.bos{visibility:hidden}.kutu{margin-top:18px;width:318px;background:#1d232a;border-radius:14px;padding:14px}
input[type=range]{width:100%}.satir{display:flex;justify-content:space-between;margin:6px 0;font-size:15px}
.sayi{font-variant-numeric:tabular-nums;font-weight:600}#bag{font-size:13px}
button.kucuk{width:auto;height:auto;padding:6px 12px;font-size:13px;border-radius:10px;background:#3a4450}
canvas{width:290px;height:290px;display:block;margin:10px auto 4px;background:#11161b;border-radius:10px}
.alt2{color:#8b96a3;font-size:12px;text-align:center}
</style></head><body>
<h1>RAPTOR</h1><div class="alt">Butona basılı tut: gider · bırak: durur · klavyede ok tuşları</div>
<div class="pad">
<div class="bos"></div><button data-c="I">▲<br>İLERİ</button><div class="bos"></div>
<button data-c="L">◀<br>SOL</button><button id="dur" data-c="S">■<br>DUR</button><button data-c="R">▶<br>SAĞ</button>
<div class="bos"></div><button data-c="G">▼<br>GERİ</button><div class="bos"></div></div>
<div class="kutu">
<div class="satir"><span>Hız</span><span class="sayi"><span id="hv">60</span> rpm</span></div>
<input id="hiz" type="range" min="20" max="450" step="10" value="60">
<div class="satir"><span>SOL teker</span><span class="sayi" id="sol">–</span></div>
<div class="satir"><span>SAĞ teker</span><span class="sayi" id="sag">–</span></div>
<div class="satir"><span>Durum</span><span class="sayi" id="du">–</span></div>
<div class="satir"><span>Bağlantı</span><span id="bag">bekleniyor</span></div></div>
<div class="kutu"><div class="satir"><b>Konum tahmini (encoder)</b><button id="sif" class="kucuk">SIFIRLA</button></div>
<div class="satir"><span>x (ileri)</span><span class="sayi" id="ox">–</span></div>
<div class="satir"><span>y (sol)</span><span class="sayi" id="oy">–</span></div>
<div class="satir"><span>Açı</span><span class="sayi" id="oa">–</span></div>
<div class="satir"><span>Gidilen yol</span><span class="sayi" id="oyol">–</span></div>
<canvas id="harita" width="580" height="580"></canvas>
<div class="alt2">Kare = 50 cm · artı işareti = başlangıç · üçgen = araç</div></div>
<script>
let aktif=null,zam=null;const hiz=document.getElementById('hiz'),hv=document.getElementById('hv');
hiz.oninput=()=>hv.textContent=hiz.value;
function gonder(c){fetch('/k?c='+c+'&h='+hiz.value,{cache:'no-store'}).catch(()=>{});}
function basla(c,el){if(c==='S'){bitir();return;}if(aktif===c)return;bitir(true);aktif=c;
 if(el)el.classList.add('on');gonder(c);zam=setInterval(()=>gonder(c),150);}
function bitir(sessiz){if(zam)clearInterval(zam);zam=null;aktif=null;
 document.querySelectorAll('button.on').forEach(b=>b.classList.remove('on'));if(!sessiz)gonder('S');}
document.querySelectorAll('button[data-c]').forEach(b=>{const c=b.dataset.c;
 b.addEventListener('pointerdown',e=>{e.preventDefault();b.setPointerCapture(e.pointerId);basla(c,b);});
 ['pointerup','pointercancel','lostpointercapture'].forEach(t=>b.addEventListener(t,()=>{if(aktif===c)bitir();}));});
const tus={ArrowUp:'I',ArrowDown:'G',ArrowLeft:'L',ArrowRight:'R',' ':'S'};
document.addEventListener('keydown',e=>{const c=tus[e.key];if(!c)return;e.preventDefault();
 basla(c,document.querySelector('button[data-c="'+c+'"]'));});
document.addEventListener('keyup',e=>{if(tus[e.key]&&aktif===tus[e.key])bitir();});
document.addEventListener('visibilitychange',()=>{if(document.hidden)bitir();});
window.addEventListener('blur',()=>bitir());
let yolu=[];const cv=document.getElementById('harita'),cx=cv.getContext('2d');
document.getElementById('sif').onclick=()=>{fetch('/s',{cache:'no-store'}).catch(()=>{});yolu=[];};
function ciz(x,y,a){const W=cv.width,M=W/2;let r=100;
 for(const p of yolu)r=Math.max(r,Math.abs(p[0])+30,Math.abs(p[1])+30);
 const k=(M-14)/r;const ek=(px,py)=>[M-py*k,M-px*k];
 cx.clearRect(0,0,W,W);cx.strokeStyle='#243039';cx.lineWidth=1;
 const adim=50*k;for(let g=M%adim;g<W;g+=adim){cx.beginPath();cx.moveTo(g,0);cx.lineTo(g,W);cx.stroke();
  cx.beginPath();cx.moveTo(0,g);cx.lineTo(W,g);cx.stroke();}
 cx.strokeStyle='#8b96a3';cx.lineWidth=2;cx.beginPath();cx.moveTo(M-10,M);cx.lineTo(M+10,M);cx.moveTo(M,M-10);cx.lineTo(M,M+10);cx.stroke();
 if(yolu.length>1){cx.strokeStyle='#2f7de1';cx.lineWidth=3;cx.beginPath();
  yolu.forEach((p,i)=>{const q=ek(p[0],p[1]);i?cx.lineTo(q[0],q[1]):cx.moveTo(q[0],q[1]);});cx.stroke();}
 const q=ek(x,y),r2=a*Math.PI/180,fx=-Math.sin(r2),fy=-Math.cos(r2);
 cx.fillStyle='#f2b134';cx.beginPath();cx.moveTo(q[0]+fx*16,q[1]+fy*16);
 cx.lineTo(q[0]-fx*9-fy*9,q[1]-fy*9+fx*9);cx.lineTo(q[0]-fx*9+fy*9,q[1]-fy*9-fx*9);cx.closePath();cx.fill();}
ciz(0,0,0);
setInterval(()=>{fetch('/d',{cache:'no-store'}).then(r=>r.json()).then(d=>{
 document.getElementById('ox').textContent=d.x.toFixed(1)+' cm';
 document.getElementById('oy').textContent=d.y.toFixed(1)+' cm';
 document.getElementById('oa').textContent=d.a.toFixed(1)+'°';
 document.getElementById('oyol').textContent=d.yol.toFixed(0)+' cm';
 const s=yolu[yolu.length-1];if(!s||Math.hypot(s[0]-d.x,s[1]-d.y)>1)yolu.push([d.x,d.y]);
 if(yolu.length>3000)yolu.shift();ciz(d.x,d.y,d.a);
 document.getElementById('sol').textContent=d.so.toFixed(0)+' / '+d.sh.toFixed(0)+' rpm';
 document.getElementById('sag').textContent=d.ro.toFixed(0)+' / '+d.rh.toFixed(0)+' rpm';
 document.getElementById('du').textContent=d.du;const b=document.getElementById('bag');
 b.textContent='bağlı';b.style.color='#5cc98a';}).catch(()=>{const b=document.getElementById('bag');
 b.textContent='KOPUK';b.style.color='#ff6b5e';});},250);
</script></body></html>)rawliteral";

// ---------- PWM ----------
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void pwmKur(int pin, int kanal) { ledcAttach(pin, PWM_FREKANS, PWM_BIT); ledcWrite(pin, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(pin, duty); }
#else
void pwmKur(int pin, int kanal) { ledcSetup(kanal, PWM_FREKANS, PWM_BIT); ledcAttachPin(pin, kanal); ledcWrite(kanal, 0); }
void pwmYaz(int pin, int kanal, int duty) { ledcWrite(kanal, duty); }
#endif

// ---------- Encoder ----------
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

// ---------- Motor ve PI kontrol (Test 7 ile ayni) ----------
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
  if (rpm == 0 || (rpm > 0) != (m.hedef > 0)) m.integral = 0;
  m.hedef = rpm;
}

void kontrolEt(Motor& m, float dt) {
  int32_t c = sayimOku(m);
  m.adim = c - m.oncekiSayim;
  float ham = m.adim / SAYIM_PER_TUR / dt * 60.0;
  m.oncekiSayim = c;
  m.olcum = FILTRE * ham + (1.0 - FILTRE) * m.olcum;
  if (m.hedef == 0) { m.integral = 0; pwmUygula(m, 0); return; }
  float hata = m.hedef - m.olcum;
  float ileri = KF * m.hedef + (m.hedef > 0 ? BASLAMA : -BASLAMA);
  float u = ileri + KP * hata + m.integral;
  bool doymus = (u >= MAKS_YUZDE && hata > 0) || (u <= -MAKS_YUZDE && hata < 0);
  if (!doymus) m.integral += KI * hata * dt;
  m.integral = constrain(m.integral, -MAKS_YUZDE, MAKS_YUZDE);
  pwmUygula(m, ileri + KP * hata + m.integral);
}

void odometriGuncelle() {
  float mmSayim = PI * TEKER_CAP_MM / SAYIM_PER_TUR;
  float dSol = sol.adim * mmSayim;
  float dSag = sag.adim * mmSayim;
  float d = (dSol + dSag) / 2.0;
  float da = (dSag - dSol) / IZ_MM;
  odoX += d * cos(odoA + da / 2.0);
  odoY += d * sin(odoA + da / 2.0);
  odoA += da;
  while (odoA > PI) odoA -= 2 * PI;
  while (odoA <= -PI) odoA += 2 * PI;
  odoYol += fabs(d);
}

void odometriSifirla() { odoX = 0; odoY = 0; odoA = 0; odoYol = 0; }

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

// Ortak surus komutu (web ve Serial ikisi de bunu cagirir)
//   I ileri, G geri, L yerinde sola, R yerinde saga, S dur
void surus(char c, float h, uint32_t asim) {
  h = constrain(fabs(h), 0.0f, MAKS_RPM);
  if (c == 'I')      { hedefVer(sol, h);      hedefVer(sag, h);      durum = "ILERI"; }
  else if (c == 'G') { hedefVer(sol, -h);     hedefVer(sag, -h);     durum = "GERI"; }
  else if (c == 'L') { hedefVer(sol, -h / 2); hedefVer(sag, h / 2);  durum = "SOLA"; }
  else if (c == 'R') { hedefVer(sol, h / 2);  hedefVer(sag, -h / 2); durum = "SAGA"; }
  else               { dur(); }
  sonKomut = millis();
  zamanAsimi = asim;
}

// ---------- Web ----------
void webSayfa() { sunucu.send_P(200, "text/html; charset=utf-8", SAYFA); }

void webKomut() {
  String c = sunucu.arg("c");
  float h = sunucu.arg("h").toFloat();
  if (c.length() == 0) { sunucu.send(400, "text/plain", "c yok"); return; }
  surus(c.charAt(0), h, WEB_ZAMAN_ASIMI);
  sunucu.send(200, "text/plain", "ok");
}

void webSifirla() { odometriSifirla(); sunucu.send(200, "text/plain", "ok"); Serial.println(">> konum sifirlandi (web)"); }

void webDurum() {
  char b[260];
  snprintf(b, sizeof(b), "{\"du\":\"%s\",\"sh\":%.1f,\"so\":%.1f,\"rh\":%.1f,\"ro\":%.1f,"
           "\"x\":%.1f,\"y\":%.1f,\"a\":%.1f,\"yol\":%.1f}",
           durum, sol.hedef, sol.olcum, sag.hedef, sag.olcum,
           odoX / 10.0, odoY / 10.0, odoA * 180.0 / PI, odoYol / 10.0);
  sunucu.send(200, "application/json", b);
}

// ---------- Serial (Test 7 komutlari) ----------
void serialKomut(String s) {
  s.trim();
  s.replace("\xC4\xB1", "I");
  s.replace("\xC4\xB0", "I");
  s.toUpperCase();
  if (s.length() == 0) return;
  char c = s.charAt(0);
  char c2 = s.length() > 1 ? s.charAt(1) : ' ';
  if (c == 'O') { odometriSifirla(); Serial.println(">> konum sifirlandi"); return; }
  if (c == 'T' && (c2 == 'C' || c2 == 'I')) {
    float v = s.substring(2).toFloat();
    if (v > 10) { if (c2 == 'C') TEKER_CAP_MM = v; else IZ_MM = v; }
    Serial.printf(">> teker capi %.2f mm   iki teker arasi %.2f mm\n", TEKER_CAP_MM, IZ_MM);
    return;
  }
  if (c == 'K' && (c2 == 'P' || c2 == 'I' || c2 == 'F')) {
    float v = s.substring(2).toFloat();
    if (v < 0) v = 0;
    if (c2 == 'P') KP = v; else if (c2 == 'I') KI = v; else KF = v;
    Serial.printf(">> kazanclar: KP %.3f  KI %.3f  KF %.3f\n", KP, KI, KF);
    return;
  }
  if (c != 'I' && c != 'G' && c != 'L' && c != 'R' && c != 'S') {
    Serial.println("Komutlar: I/G/L/R <rpm>, S dur, O konum sifirla, TC/TI <mm> kalibrasyon, KP/KI/KF <sayi>");
    return;
  }
  float h = fabs(s.substring(1).toFloat());
  if (h == 0) h = 60;
  surus(c, h, SERIAL_ZAMAN_ASIMI);
  Serial.printf(">> %s   hedef SOL %.0f   SAG %.0f rpm\n", durum, sol.hedef, sag.hedef);
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  motorKur(sol, solISR);
  motorKur(sag, sagISR);
  dur();

  WiFi.mode(WIFI_AP);
  WiFi.softAP(AG_ADI, AG_SIFRE);
  sunucu.on("/", webSayfa);
  sunucu.on("/k", webKomut);
  sunucu.on("/d", webDurum);
  sunucu.on("/s", webSifirla);
  sunucu.begin();

  delay(300);
  sol.oncekiSayim = sayimOku(sol);
  sag.oncekiSayim = sayimOku(sag);
  sonKontrol = millis();
  Serial.println("\nRAPTOR Test 9 - Wi-Fi surus + odometri hazir");
  Serial.printf("Wi-Fi agi: %s   sifre: %s   adres: http://%s\n",
                AG_ADI, AG_SIFRE, WiFi.softAPIP().toString().c_str());
}

void loop() {
  sunucu.handleClient();
  if (Serial.available()) serialKomut(Serial.readStringUntil('\n'));

  uint32_t simdi = millis();
  if ((sol.hedef != 0 || sag.hedef != 0) && simdi - sonKomut > zamanAsimi) {
    dur();
    Serial.println(">> komut kesildi, DURDU");
  }

  if (simdi - sonKontrol >= KONTROL_MS) {
    float dt = (simdi - sonKontrol) / 1000.0;
    sonKontrol = simdi;
    kontrolEt(sol, dt);
    kontrolEt(sag, dt);
    odometriGuncelle();
  }

  if (simdi - sonYazma >= YAZMA_MS) {
    sonYazma = simdi;
    Serial.printf("%-5s | SOL %5.0f/%6.1f rpm %5.1f%% | SAG %5.0f/%6.1f rpm %5.1f%% | x %7.1f cm  y %7.1f cm  aci %6.1f  yol %7.1f cm | wifi %d\n",
                  durum, sol.hedef, sol.olcum, sol.pwm, sag.hedef, sag.olcum, sag.pwm,
                  odoX / 10.0, odoY / 10.0, odoA * 180.0 / PI, odoYol / 10.0, WiFi.softAPgetStationNum());
  }
}
