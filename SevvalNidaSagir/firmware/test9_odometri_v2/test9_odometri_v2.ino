// RAPTOR - Test 9 v2: Wi-Fi surus + odometri + test butonlari (15.12.2026)
// Taban: test9_odometri_450rpm.ino (MAKS_RPM 450, PWM tavani %100). Yenilikler:
//   1) KILITLI SURUS paneli (sayfanin asagisinda): bir kez bas -> DUR'a basana kadar gider.
//   2) Wi-Fi KESME TESTI butonu: ESP kendi agini 3 sn kapatir; arac komut alamayinca durur,
//      durma suresi (ms) kaydedilir ve baglanti gelince sayfada gosterilir.
//   3) ACI artik sarmalanmiyor: "Toplam donus" 0'dan baslar, 200 derece sola donunce 200 yazar.
//   4) rpm'in yaninda m/s hiz.
//   5) OTOMATIK HAREKETLER (encoder'a gore, hiz surgusundeki rpm ile):
//      180 sola, 180 saga, 360 sola, 360 saga, 100 / 200 / 300 cm ileri.
//      Mesafe hareketinde yon sabit tutulur (aci farkina gore teker hizlari duzeltilir).
//      Sona 15 cm / 20 derece kala yavaslar (asmayi azaltir).
//   6) Teker capi kalibrasyonu: TEKER_CAP_MM = 60.9375 (3 m duz surus testinden).
//
// KULLANIM: "RAPTOR" agina baglan (sifre raptor123), Safari'de 192.168.4.1.
// Guvenlik: elle surus ve kilitli surus 0,5 sn komut gelmezse durur; otomatik hareket
//           sayfa 1 sn cevap vermezse durur. DUR her seyi iptal eder.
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
const char* AG_SIFRE = "raptor123";
WebServer sunucu(80);
const uint32_t WIFI_KES_MS = 3000;      // Wi-Fi kesme testinde agin kapali kalma suresi

// ---------- Surus ayarlari ----------
const float SAYIM_PER_TUR = 825.0;       // olculdu: 10 tur = 8250
const int PWM_FREKANS = 20000;
const int PWM_BIT = 10;
const int TAM = (1 << PWM_BIT) - 1;
const float MAKS_YUZDE = 100.0;
const float MAKS_RPM = 450.0;
const uint32_t KONTROL_MS = 50;
const uint32_t YAZMA_MS = 500;
const uint32_t WEB_ZAMAN_ASIMI = 500;    // elle / kilitli surus: komut kesilirse dur
const uint32_t SERIAL_ZAMAN_ASIMI = 5000;
const uint32_t GOREV_ZAMAN_ASIMI = 1000; // otomatik hareket: sayfa susarsa dur

float KP = 0.12;
float KI = 0.80;
float KF = 0.10;
float BASLAMA = 4.0;
const float FILTRE = 0.5;

// ---------- Odometri ----------
float TEKER_CAP_MM = 60.9375;   // 15.12.2026 kalibrasyon (eskisi 65.0)
float IZ_MM = 184.0;            // yerinde donus testiyle kalibre edilecek
float odoX = 0, odoY = 0, odoA = 0;   // mm, mm, rad (harita icin, -180..180)
float odoToplam = 0;                  // rad, SARMALANMAZ (sola +, saga -)
float odoYol = 0;                     // mm
float sonD = 0, sonDA = 0;            // son kontrol adiminda ilerleme (mm) ve donus (rad)

// ---------- Otomatik hareket (gorev) ----------
enum GorevTip { G_YOK, G_MESAFE, G_DONUS };
GorevTip gorev = G_YOK;
float gHedef = 0, gIlerleme = 0, gHiz = 0, gAci0 = 0;
int gYon = 1;
const float KH = 60.0;          // yon tutma: rpm / rad
const float YAVAS_MM = 150.0;   // mesafe hareketinde sona bu kadar kala yavasla
const float YAVAS_RAD = 0.35;   // donuste sona ~20 derece kala yavasla
const float MIN_RPM = 40.0;
const float DURMA_PAYI_S = 0.08;   // motor durana kadar kayma suresi: o hizla bu kadar once fren
uint32_t gBitis = 0;               // gorev bitti, sonuc 0,5 sn sonra (arac durunca) yazilir
GorevTip gBitenTip = G_YOK;
float gAciBas = 0;
char gorevYazi[110] = "yok";
char sonDurma[90] = "-";
uint32_t sonKalp = 0;

uint8_t wifiDurum = 0;          // 0 normal, 1 kesilecek, 2 kesik
uint32_t wifiZaman = 0, komutEngel = 0;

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
  int32_t adim;
};

Motor sol = {"SOL", 18, 14, 0, 1, 21, 22, -1, 1};
Motor sag = {"SAG", 23, 19, 2, 3, 32, 33, -1, -1};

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
h1{margin:4px 0 2px;font-size:22px;letter-spacing:.08em}.alt{color:#8b96a3;font-size:13px;margin-bottom:14px;text-align:center}
h2{font-size:15px;margin:0 0 8px}
.pad{display:grid;grid-template-columns:repeat(3,96px);grid-template-rows:repeat(3,96px);gap:10px;touch-action:none}
button{border:0;border-radius:16px;background:#2a3139;color:#eef1f4;font-size:16px;font-weight:600;touch-action:none}
button.on{background:#2f7de1}.dur{background:#b3261e}
.kutu .pad{grid-template-columns:repeat(3,86px);grid-template-rows:repeat(3,78px);justify-content:center}
.bos{visibility:hidden}.kutu{margin-top:18px;width:318px;background:#1d232a;border-radius:14px;padding:14px}
input[type=range]{width:100%}.satir{display:flex;justify-content:space-between;margin:6px 0;font-size:15px}
.sayi{font-variant-numeric:tabular-nums;font-weight:600;text-align:right}#bag{font-size:13px}
button.kucuk{width:auto;height:auto;padding:6px 12px;font-size:13px;border-radius:10px;background:#3a4450}
.izgara{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.izgara button{height:46px;font-size:14px;border-radius:12px}.izgara .genis{grid-column:span 2}
.kirmizi{background:#7a2a24!important}.not{color:#8b96a3;font-size:12px;margin-top:8px}
canvas{width:290px;height:290px;display:block;margin:10px auto 4px;background:#11161b;border-radius:10px}
.alt2{color:#8b96a3;font-size:12px;text-align:center}
</style></head><body>
<h1>RAPTOR</h1><div class="alt">Butona basılı tut: gider · bırak: durur · klavyede ok tuşları</div>
<div class="pad" id="basili">
<div class="bos"></div><button data-c="I">▲<br>İLERİ</button><div class="bos"></div>
<button data-c="L">◀<br>SOL</button><button class="dur" data-c="S">■<br>DUR</button><button data-c="R">▶<br>SAĞ</button>
<div class="bos"></div><button data-c="G">▼<br>GERİ</button><div class="bos"></div></div>
<div class="kutu">
<div class="satir"><span>Hız (sürgü)</span><span class="sayi"><span id="hv">60</span> rpm · <span id="hms">–</span> m/s</span></div>
<input id="hiz" type="range" min="20" max="450" step="10" value="60">
<div class="satir"><span>SOL teker</span><span class="sayi" id="sol">–</span></div>
<div class="satir"><span>SAĞ teker</span><span class="sayi" id="sag">–</span></div>
<div class="satir"><span>Araç hızı</span><span class="sayi" id="arv">–</span></div>
<div class="satir"><span>Durum</span><span class="sayi" id="du">–</span></div>
<div class="satir"><span>Bağlantı</span><span id="bag">bekleniyor</span></div></div>
<div class="kutu"><div class="satir"><b>Konum tahmini (encoder)</b><button id="sif" class="kucuk">SIFIRLA</button></div>
<div class="satir"><span>x (ileri)</span><span class="sayi" id="ox">–</span></div>
<div class="satir"><span>y (sol)</span><span class="sayi" id="oy">–</span></div>
<div class="satir"><span>Toplam dönüş</span><span class="sayi" id="otop">–</span></div>
<div class="satir"><span>Gidilen yol</span><span class="sayi" id="oyol">–</span></div>
<canvas id="harita" width="580" height="580"></canvas>
<div class="alt2">Kare = 50 cm · artı işareti = başlangıç · üçgen = araç</div></div>
<div class="kutu"><h2>Otomatik hareket (encoder, sürgüdeki hızla)</h2>
<div class="izgara">
<button data-g="D:180:1">↺ 180° sola</button><button data-g="D:180:-1">↻ 180° sağa</button>
<button data-g="D:360:1">↺ 360° sola</button><button data-g="D:360:-1">↻ 360° sağa</button>
<button data-g="M:1000:1">↑ 100 cm</button><button data-g="M:2000:1">↑ 200 cm</button>
<button data-g="M:3000:1" class="genis">↑ 300 cm</button>
<button class="dur genis" data-x="S">■ DUR</button></div>
<div class="satir"><span>Görev</span><span class="sayi" id="gs">–</span></div>
<div class="not">Başlamadan önce SIFIRLA'ya basabilirsin. Dönüşte sonuç "Toplam dönüş"te okunur.</div></div>
<div class="kutu"><h2>Kilitli sürüş (bir kez bas, DUR'a kadar gider)</h2>
<div class="pad" id="kilitli">
<div class="bos"></div><button data-k="I">▲<br>İLERİ</button><div class="bos"></div>
<button data-k="L">◀<br>SOL</button><button class="dur" data-k="S">■<br>DUR</button><button data-k="R">▶<br>SAĞ</button>
<div class="bos"></div><button data-k="G">▼<br>GERİ</button><div class="bos"></div></div>
<div class="not">Aynı butona tekrar basmak da durdurur. Bağlantı koparsa araç kendisi durur.</div></div>
<div class="kutu"><h2>Wi-Fi kesme testi</h2>
<button id="wkes" class="kirmizi" style="width:100%;height:46px;font-size:14px;border-radius:12px">Wi-Fi'ı 3 sn kes</button>
<div class="not">Araç kilitli sürüşte giderken bas. ESP ağı 3 sn kapatır, araç komut alamayınca durur. Bağlantı geri gelince durma süresi aşağıda görünür.</div>
<div class="satir"><span>Son otomatik durma</span><span class="sayi" id="son">–</span></div></div>
<script>
const D_MM=60.9375;let aktif=null,zam=null;const hiz=document.getElementById('hiz'),hv=document.getElementById('hv');
const rpm2ms=r=>r*Math.PI*D_MM/1000/60;
function hizYaz(){hv.textContent=hiz.value;document.getElementById('hms').textContent=rpm2ms(+hiz.value).toFixed(2);}
hiz.oninput=hizYaz;hizYaz();
function gonder(c){fetch('/k?c='+c+'&h='+hiz.value,{cache:'no-store'}).catch(()=>{});}
function basla(c,el){if(c==='S'){bitir();return;}if(aktif===c)return;bitir(true);aktif=c;
 if(el)el.classList.add('on');gonder(c);zam=setInterval(()=>gonder(c),150);}
function bitir(sessiz){if(zam)clearInterval(zam);zam=null;aktif=null;
 document.querySelectorAll('button.on').forEach(b=>b.classList.remove('on'));if(!sessiz)gonder('S');}
document.querySelectorAll('button[data-c]').forEach(b=>{const c=b.dataset.c;
 b.addEventListener('pointerdown',e=>{e.preventDefault();b.setPointerCapture(e.pointerId);basla(c,b);});
 ['pointerup','pointercancel','lostpointercapture'].forEach(t=>b.addEventListener(t,()=>{if(aktif===c)bitir();}));});
document.querySelectorAll('button[data-k]').forEach(b=>{const c=b.dataset.k;
 b.addEventListener('pointerdown',e=>{e.preventDefault();if(c==='S'||aktif===c){bitir();return;}basla(c,b);});});
document.querySelectorAll('button[data-g]').forEach(b=>b.addEventListener('click',()=>{
 const p=b.dataset.g.split(':');bitir(true);
 fetch('/g?t='+p[0]+'&v='+p[1]+'&y='+p[2]+'&h='+hiz.value,{cache:'no-store'}).catch(()=>{});}));
document.querySelectorAll('button[data-x]').forEach(b=>b.addEventListener('click',()=>bitir()));
document.getElementById('wkes').onclick=()=>{fetch('/w',{cache:'no-store'}).catch(()=>{});
 document.getElementById('son').textContent='Wi-Fi kesiliyor…';};
const tus={ArrowUp:'I',ArrowDown:'G',ArrowLeft:'L',ArrowRight:'R',' ':'S'};
document.addEventListener('keydown',e=>{const c=tus[e.key];if(!c)return;e.preventDefault();
 basla(c,document.querySelector('button[data-c="'+c+'"]'));});
document.addEventListener('keyup',e=>{if(tus[e.key]&&aktif===tus[e.key])bitir();});
document.addEventListener('visibilitychange',()=>{if(document.hidden)bitir();});
window.addEventListener('blur',()=>{if(aktif&&document.querySelector('#basili button.on'))bitir();});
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
const yaz=(id,t)=>document.getElementById(id).textContent=t;
setInterval(()=>{fetch('/d',{cache:'no-store'}).then(r=>r.json()).then(d=>{
 yaz('ox',d.x.toFixed(1)+' cm');yaz('oy',d.y.toFixed(1)+' cm');
 const t=d.top;yaz('otop',Math.abs(t)<0.05?'0.0°':Math.abs(t).toFixed(1)+'° '+(t>0?'sola':'sağa'));
 yaz('oyol',d.yol.toFixed(0)+' cm');
 const s=yolu[yolu.length-1];if(!s||Math.hypot(s[0]-d.x,s[1]-d.y)>1)yolu.push([d.x,d.y]);
 if(yolu.length>3000)yolu.shift();ciz(d.x,d.y,d.a);
 yaz('sol',d.so.toFixed(0)+' / '+d.sh.toFixed(0)+' rpm · '+d.vl.toFixed(2)+' m/s');
 yaz('sag',d.ro.toFixed(0)+' / '+d.rh.toFixed(0)+' rpm · '+d.vr.toFixed(2)+' m/s');
 yaz('arv',((d.vl+d.vr)/2).toFixed(2)+' m/s');yaz('du',d.du);yaz('gs',d.gs);yaz('son',d.son);
 const b=document.getElementById('bag');b.textContent='bağlı';b.style.color='#5cc98a';})
 .catch(()=>{const b=document.getElementById('bag');b.textContent='KOPUK';b.style.color='#ff6b5e';
  if(aktif)bitir(true);});},250);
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

float rpm2ms(float rpm) { return rpm * PI * TEKER_CAP_MM / 1000.0 / 60.0; }

// ---------- Motor ve PI kontrol ----------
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
  sonD = (dSol + dSag) / 2.0;
  sonDA = (dSag - dSol) / IZ_MM;
  odoX += sonD * cos(odoA + sonDA / 2.0);
  odoY += sonD * sin(odoA + sonDA / 2.0);
  odoA += sonDA;
  odoToplam += sonDA;
  while (odoA > PI) odoA -= 2 * PI;
  while (odoA <= -PI) odoA += 2 * PI;
  odoYol += fabs(sonD);
}

void odometriSifirla() { odoX = 0; odoY = 0; odoA = 0; odoToplam = 0; odoYol = 0; }

void motorKur(Motor& m, void (*isr)()) {
  pwmKur(m.rpwm, m.kanalR);
  pwmKur(m.lpwm, m.kanalL);
  pinMode(m.pinA, INPUT_PULLUP);
  pinMode(m.pinB, INPUT_PULLUP);
  m.oncekiAB = (digitalRead(m.pinA) << 1) | digitalRead(m.pinB);
  attachInterrupt(digitalPinToInterrupt(m.pinA), isr, CHANGE);
  attachInterrupt(digitalPinToInterrupt(m.pinB), isr, CHANGE);
}

// Her seyi durdurur, otomatik hareketi de iptal eder
void dur() {
  gorev = G_YOK;
  hedefVer(sol, 0); hedefVer(sag, 0);
  pwmUygula(sol, 0); pwmUygula(sag, 0);
  durum = "DUR";
}

// Elle surus: I ileri, G geri, L yerinde sola, R yerinde saga, S dur
void surus(char c, float h, uint32_t asim) {
  if (c != 'I' && c != 'G' && c != 'L' && c != 'R') { dur(); return; }
  if (gorev != G_YOK) { dur(); snprintf(gorevYazi, sizeof(gorevYazi), "elle surusle iptal edildi"); }
  gBitis = 0;
  h = constrain(fabs(h), 0.0f, MAKS_RPM);
  if (c == 'I')      { hedefVer(sol, h);      hedefVer(sag, h);      durum = "ILERI"; }
  else if (c == 'G') { hedefVer(sol, -h);     hedefVer(sag, -h);     durum = "GERI"; }
  else if (c == 'L') { hedefVer(sol, -h / 2); hedefVer(sag, h / 2);  durum = "SOLA"; }
  else               { hedefVer(sol, h / 2);  hedefVer(sag, -h / 2); durum = "SAGA"; }
  sonKomut = millis();
  zamanAsimi = asim;
}

// ---------- Otomatik hareket ----------
void gorevBaslat(GorevTip tip, float hedef, float hiz, int yon) {
  dur();
  gorev = tip;
  gHedef = hedef;           // mm ya da rad
  gIlerleme = 0;
  gHiz = constrain(hiz, 20.0f, MAKS_RPM);
  gYon = (yon >= 0) ? 1 : -1;
  gAci0 = odoToplam;
  gAciBas = odoToplam;
  gBitis = 0;
  sonKalp = millis();
  if (tip == G_MESAFE) {
    durum = "OTO ILERI";
    snprintf(gorevYazi, sizeof(gorevYazi), "%.0f cm gidiyor...", hedef / 10.0);
  } else {
    durum = (gYon > 0) ? "OTO SOLA" : "OTO SAGA";
    snprintf(gorevYazi, sizeof(gorevYazi), "%.0f derece %s donuyor...", hedef * 180.0 / PI, gYon > 0 ? "sola" : "saga");
  }
}

// Gorev bittikten 0,5 sn sonra (arac tamamen durunca) sonucu yaz
void gorevSonucYaz() {
  if (gBitis == 0 || millis() - gBitis < 500) return;
  gBitis = 0;
  if (gBitenTip == G_MESAFE) {
    // gIlerleme: baslangictan arac duruncaya kadar encoder ile olculen ilerleme
    snprintf(gorevYazi, sizeof(gorevYazi), "%.0f cm: encoder %.1f cm, yon sapmasi %.1f derece",
             gHedef / 10.0, gIlerleme / 10.0, (odoToplam - gAciBas) * 180.0 / PI);
  } else {
    snprintf(gorevYazi, sizeof(gorevYazi), "%.0f derece %s: encoder %.1f derece",
             gHedef * 180.0 / PI, gYon > 0 ? "sola" : "saga", fabs(odoToplam - gAciBas) * 180.0 / PI);
  }
}

void gorevAdim() {
  if (gBitis != 0 && gorev == G_YOK) {
    if (gBitenTip == G_MESAFE) gIlerleme += sonD;   // duruncaya kadar kaymayi da say
    gorevSonucYaz();
    return;
  }
  if (gorev == G_YOK) return;
  if (millis() - sonKalp > GOREV_ZAMAN_ASIMI) {
    dur();
    snprintf(gorevYazi, sizeof(gorevYazi), "baglanti yok, iptal edildi");
    return;
  }
  float tabanMin = (gHiz < MIN_RPM) ? gHiz : MIN_RPM;
  if (gorev == G_MESAFE) {
    gIlerleme += sonD;
    float kalan = gHedef - gIlerleme;
    float pay = fabs(sonD) / (KONTROL_MS / 1000.0) * DURMA_PAYI_S;   // mm
    if (kalan <= pay) {
      dur();
      gBitenTip = G_MESAFE; gBitis = millis();
      snprintf(gorevYazi, sizeof(gorevYazi), "%.0f cm bitti, arac duruyor...", gHedef / 10.0);
      return;
    }
    float v = gHiz;
    if (kalan < YAVAS_MM) v = max(tabanMin, gHiz * kalan / YAVAS_MM);
    float duz = KH * (gAci0 - odoToplam);   // sola kaydiysa saga cevir
    hedefVer(sol, v - duz);
    hedefVer(sag, v + duz);
  } else {
    gIlerleme += sonDA * gYon;
    float kalan = gHedef - gIlerleme;
    float pay = fabs(sonDA) / (KONTROL_MS / 1000.0) * DURMA_PAYI_S;  // rad
    if (kalan <= pay) {
      dur();
      gBitenTip = G_DONUS; gBitis = millis();
      snprintf(gorevYazi, sizeof(gorevYazi), "%.0f derece bitti, arac duruyor...", gHedef * 180.0 / PI);
      return;
    }
    float v = gHiz;
    if (kalan < YAVAS_RAD) v = max(tabanMin, gHiz * kalan / YAVAS_RAD);
    hedefVer(sol, -gYon * v / 2);
    hedefVer(sag, gYon * v / 2);
  }
}

// ---------- Web ----------
void webSayfa() { sunucu.send_P(200, "text/html; charset=utf-8", SAYFA); }

void webKomut() {
  String c = sunucu.arg("c");
  float h = sunucu.arg("h").toFloat();
  if (c.length() == 0) { sunucu.send(400, "text/plain", "c yok"); return; }
  char k = c.charAt(0);
  if (k != 'S' && millis() < komutEngel) { sunucu.send(200, "text/plain", "engel"); return; }
  surus(k, h, WEB_ZAMAN_ASIMI);
  sunucu.send(200, "text/plain", "ok");
}

void webGorev() {
  if (millis() < komutEngel) { sunucu.send(200, "text/plain", "engel"); return; }
  String t = sunucu.arg("t");
  float v = sunucu.arg("v").toFloat();
  int y = sunucu.arg("y").toInt();
  float h = sunucu.arg("h").toFloat();
  if (t == "M" && v > 0)      gorevBaslat(G_MESAFE, v, h, 1);                 // v: mm
  else if (t == "D" && v > 0) gorevBaslat(G_DONUS, v * PI / 180.0, h, y);     // v: derece
  else { sunucu.send(400, "text/plain", "gecersiz"); return; }
  sunucu.send(200, "text/plain", "ok");
}

void webSifirla() { odometriSifirla(); sunucu.send(200, "text/plain", "ok"); Serial.println(">> konum sifirlandi (web)"); }

void webWifiKes() {
  sunucu.send(200, "text/plain", "ok");
  wifiDurum = 1;
  wifiZaman = millis() + 150;   // cevap gitsin diye kisa bekle
  Serial.println(">> Wi-Fi kesme testi basliyor");
}

void webDurum() {
  sonKalp = millis();           // sayfa yasiyor: otomatik hareket devam edebilir
  char b[600];
  snprintf(b, sizeof(b),
           "{\"du\":\"%s\",\"sh\":%.1f,\"so\":%.1f,\"rh\":%.1f,\"ro\":%.1f,\"vl\":%.3f,\"vr\":%.3f,"
           "\"x\":%.1f,\"y\":%.1f,\"a\":%.1f,\"top\":%.1f,\"yol\":%.1f,\"gs\":\"%s\",\"son\":\"%s\"}",
           durum, sol.hedef, sol.olcum, sag.hedef, sag.olcum, rpm2ms(sol.olcum), rpm2ms(sag.olcum),
           odoX / 10.0, odoY / 10.0, odoA * 180.0 / PI, odoToplam * 180.0 / PI, odoYol / 10.0,
           gorevYazi, sonDurma);
  sunucu.send(200, "application/json", b);
}

// ---------- Serial ----------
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
    Serial.printf(">> teker capi %.4f mm   iki teker arasi %.2f mm\n", TEKER_CAP_MM, IZ_MM);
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

void wifiAc() {
  WiFi.mode(WIFI_AP);
  WiFi.softAP(AG_ADI, AG_SIFRE);
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  motorKur(sol, solISR);
  motorKur(sag, sagISR);
  dur();

  wifiAc();
  sunucu.on("/", webSayfa);
  sunucu.on("/k", webKomut);
  sunucu.on("/g", webGorev);
  sunucu.on("/d", webDurum);
  sunucu.on("/s", webSifirla);
  sunucu.on("/w", webWifiKes);
  sunucu.begin();

  delay(300);
  sol.oncekiSayim = sayimOku(sol);
  sag.oncekiSayim = sayimOku(sag);
  sonKontrol = millis();
  Serial.println("\nRAPTOR Test 9 v2 - Wi-Fi surus + odometri + test butonlari hazir");
  Serial.printf("Wi-Fi agi: %s   sifre: %s   adres: http://%s   teker capi %.4f mm\n",
                AG_ADI, AG_SIFRE, WiFi.softAPIP().toString().c_str(), TEKER_CAP_MM);
}

void loop() {
  sunucu.handleClient();
  if (Serial.available()) serialKomut(Serial.readStringUntil('\n'));

  uint32_t simdi = millis();

  // Wi-Fi kesme testi
  if (wifiDurum == 1 && (int32_t)(simdi - wifiZaman) >= 0) {
    WiFi.softAPdisconnect(true);
    wifiDurum = 2;
    wifiZaman = simdi;
    Serial.println(">> Wi-Fi KAPALI");
  } else if (wifiDurum == 2 && simdi - wifiZaman >= WIFI_KES_MS) {
    wifiAc();
    wifiDurum = 0;
    komutEngel = millis() + 1500;   // baglanti gelince eski komutla tekrar kalkmasin
    Serial.println(">> Wi-Fi ACIK");
  }

  // Elle / kilitli surus: komut kesilirse dur ve gecikmeyi kaydet
  if (gorev == G_YOK && (sol.hedef != 0 || sag.hedef != 0) && simdi - sonKomut > zamanAsimi) {
    uint32_t gec = simdi - sonKomut;
    dur();
    snprintf(sonDurma, sizeof(sonDurma), "%lu ms (%s)", (unsigned long)gec,
             wifiDurum == 2 ? "Wi-Fi kesildi" : "komut kesildi");
    Serial.printf(">> komut kesildi, %lu ms sonra DURDU\n", (unsigned long)gec);
  }

  if (simdi - sonKontrol >= KONTROL_MS) {
    float dt = (simdi - sonKontrol) / 1000.0;
    sonKontrol = simdi;
    kontrolEt(sol, dt);
    kontrolEt(sag, dt);
    odometriGuncelle();
    gorevAdim();
  }

  if (simdi - sonYazma >= YAZMA_MS) {
    sonYazma = simdi;
    Serial.printf("%-9s | SOL %5.0f/%6.1f rpm %5.2f m/s | SAG %5.0f/%6.1f rpm %5.2f m/s | x %7.1f  y %7.1f cm  donus %7.1f  yol %7.1f cm | %s\n",
                  durum, sol.hedef, sol.olcum, rpm2ms(sol.olcum), sag.hedef, sag.olcum, rpm2ms(sag.olcum),
                  odoX / 10.0, odoY / 10.0, odoToplam * 180.0 / PI, odoYol / 10.0, gorevYazi);
  }
}
