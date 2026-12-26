# UWB + IMU füzyon çalışma alanı

Selectable MPU accelerometer range (2026-12-15, maa-2026-12-15-mpu-range).
From MehmetAliAkinci run `.\fusion\fusion_live.ps1 -AccelRangeG 4` to request ±4 g.
The default remains ±2 g. Finish any active recording before changing range.
If the Pi program is already running, stop it first with `.\fusion\fusion_live.ps1 -Stop`.
Verify imu_sensor.range_g and imu_sensor.accel_lsb_per_g in session.json.
Hardware accuracy and the built-in S3 calibration at ±4 g remain unverified.

Deployment completed 2026-12-14: current backend running on Pi; localhost:8090 /state confirms
`raptor.diagnostics/1` and `raptor.motion/1`, session `6fede9e6`. Configuration and recordings
preserved; S3/nhc restored; GUI left running. Deployment record: `maa-2026-12-14-deploy-live-diagnostics`.
This supersedes the deployment-pending note below; no accuracy tests or Git writes.


**Live diagnostic follow-up (2026-12-14):** read-only `/state` inspection found the running Pi backend
still omits INVALID coordinates (no `diagnostic_pose`), despite fresh 100 Hz IMU input. Local fixes
are not deployed. The station can attach to an existing Pi process without copying new code;
verify `details.diagnostics_contract=raptor.diagnostics/1` after an authorized deployment/restart.
The IMU details panel now exposes detector reasons/statistics, velocity, ZUPT/ZARU outcomes and
counters, or explicitly reports unavailable backend telemetry. S3/nhc and S6/s3_nhc disable
ZUPT/ZARU by design. Thresholds and estimator defaults are unchanged. See [API contract](GUI_CONTRACT.md#6-diagnostic-telemetry-2026-12-14).


> Live ESKF update (2026-12-14): the page uses [uwb_ins/](uwb_ins/README.md). Fresh finite INVALID estimates appear as red diagnostic positions, never navigation poses or trail points. Stale data are labelled separately; readouts, status and details show current sigma, heading and reasons. Calibration requires **30 s at rest**. The planar engine remains available explicitly.

Pi dependency for this engine: `python3-numpy` in addition to `python3-yaml`, `python3-serial` and `python3-smbus` (`sudo apt install python3-numpy` if missing). No dependency installation or Pi verification was performed for this fix.

Restart from `MehmetAliAkinci/fusion`: finish any recording, stop the running station with Ctrl+C, then run `.\fusion_live.ps1` and reload the browser. For a Pi process left running, use `.\fusion_live.ps1 -Stop` first. The launch and recording workflow is unchanged.

> Startup validation update (2026-12-11): fusion now rejects a calibration disturbed on any accelerometer or gyro axis. This does not fix lift/turn drift. See [resumed investigation](RESUME_AUDIT_20261211.md). No Pi deployment has been performed.

> **Durum (11 Aralık 2026, sürüm 0.2.0):** Varsayılan IMU algoritması `tilt` (önceki davranış; eski kayıtlar aynı sonucu verir). Düzeneği kaldırınca ya da eğince duruşta görülen 3–4 m'lik sıçrama **varsayılan algoritmada sürüyor**; nedenleri ve sayılar [DRIFT_AUDIT_20261211.md](DRIFT_AUDIT_20261211.md) içinde. 0.2.0 Pi'de henüz çalıştırılmadı.
>
> Deneysel seçenek: `.\fusion_live.ps1 -Set 'imu.algorithm=strapdown'`. Sıçramaz ama ölçülmüş ivmeölçer sapması (`imu.accel_bias_g`) olmadan, özellikle dönüşlerde, çok daha fazla sürüklenir. Hızı yalnız **Gelişmiş** panelindeki "Araç duruyor: onayla" ile sıfırlar; hareketten önce onayı kaldırın.
>
> İki algoritmada da sensör ölçüm sınırına (±2 g, ±250 °/s) dayanırsa durum satırı uyarır.
>
> **Saha testi planı: [YARIN_TEST_PLANI.md](YARIN_TEST_PLANI.md).**
>
> **Deneysel Adaptive Board / Adaptive Robot IMU profilleri (yalnız çevrimdışı doğrulandı): sabah testi [SABAH_IMU_TEST_REHBERI.md](SABAH_IMU_TEST_REHBERI.md), rapor [imu_research/OVERNIGHT_IMU_RESEARCH.md](imu_research/OVERNIGHT_IMU_RESEARCH.md).**

IMU ve UWB etiketi aynı Pi'de, **tek monotonik saatle** okunur; her ölçüm ham hâliyle ve bütün zaman damgalarıyla tek bir oturum klasörüne yazılır. Aynı kayıt PC'de donanımsız tekrar oynatılır ve aynı sonucu verir.

## Gerçek sistemi başlatma (tek komut)

PC'de, PowerShell, bu klasörden (`MehmetAliAkinci/fusion`):

```powershell
.\fusion_live.ps1
```

(aynısı: `python fusion_cli.py station`). Tarayıcıda **`http://127.0.0.1:8090/`** açılır. Sayfa bu PC'de çalışır; sensörler, UWB konum çözücüsü ve tahminciler Pi'de çalışır.

Başlatınca ne olur:

1. Sayfa hemen açılır; Pi'ye ulaşılamasa da açılır ve **ne olduğunu yazar** (ör. "Raspberry Pi'ye bağlanılamıyor: ağ üzerinden yanıt gelmedi (zaman aşımı)…", "SSH anahtarı kabul edilmedi"). Ağ hatası hiçbir zaman "Pi kapalı" diye yorumlanmaz. 2, 4, 8, 15, 30 s aralıklarla kendisi yeniden dener; "Yeniden dene" düğmesi beklemeden dener.
2. Pi'de eski UWB canlı haritası (`uwb_cli.py map live`) ya da bir IMU kayıt programı (`live.py`, `calibrate_record.py`, `record_sensors.py`) çalışıyorsa seri portu/IMU'yu iki program okumasın diye **başlatmaz, onları kapatmaz**; ne yapılacağını yazar (`..\raptor\UWB\live_map.ps1 -Stop`) ve 10 s'de bir yeniden bakar.
3. PC'deki alan dosyası (`raptor/UWB/config/arena_live.yaml`) haritanın kendi kontrolünden geçmezse program kopyalanmaz; sayfa "Alan ve Anchor Ayarları"nı gösterir.
4. Kod Pi'ye kopyalanır ve program SSH'tan bağımsız başlatılır (`setsid nohup`): ağ koparsa Pi'de hesap ve kayıt sürer, sayfa yeniden bağlanınca kesik süreyi söyler. Program hemen durursa son log satırları sayfada gösterilir; kendi kendine yeniden başlatılmaz.
5. Bağlanınca UWB konumu hemen görünür (IMU'yu beklemez). IMU ve füzyon "Başlangıç Konumu" girilince başlar.

Ctrl+C: Pi'deki program durdurulur (süren kayıt EKSİK kapanır; önce sayfada durdurun) ve yeni oturumlar `data/sessions`'a kopyalanır. SSH anahtarı yalnız bu PC programında kalır; tarayıcıya parola ya da anahtar gitmez.

## Sayfa

Eski canlı haritanın sadeliğiyle: üstte üç büyük konum, ortada geniş harita; ayarlar ve açıklamalar yalnız istenince açılır.

- **Üst satır:** mod (**CANLI** / **GERÇEK SİSTEM · Pi bağlı değil** / **KAYIT İNCELEME — CANLI DEĞİL** / **DEMO — SENTETİK VERİ**), kayıt durumu, **durum özeti** (Pi · UWB · IMU · Füzyon noktaları ve en önemli sorunun bir-iki satırlık metni; hata varsa kırmızı, "+N" diğer sorunlar) ve düğmeler: **Alan ve Anchor Ayarları**, **Başlangıç Konumu**, **Kaydı Başlat / Durdur**, **Gelişmiş**. Özetin yanında gerekirse tek işlem düğmesi (ör. **Yeniden dene**). Özete tıklayınca **Durum** paneli açılır: altı satır (Pi bağlantısı, UWB verisi, UWB konumu, IMU verisi, IMU konumu, Füzyon), her birinin açıklaması ve ne yapılacağı, Pi'deki programın son log satırları.
- **Üç konum göstergesi:** `UWB X: … m Y: … m` (turuncu), `IMU …` (mavi), `Füzyon …` (yeşil); renkler haritadakiyle aynı. Geçerli konum yoksa **—** (asla 0, 0); veri eskiyse değerler soluklaşır ve **"Güncel değil · N s önce"**, bağlantı yoksa **"Bağlantı yok"** yazar. Bir göstergeye tıklayınca o kaynağın ayrıntıları açılır: durum, son geçerli konumun yaşı, yaw (−180…180°), HDOP/residual (UWB), düzeltmesiz/düzeltmeli konum ve toplam dönüş (IMU), σ, NIS, kabul/red (füzyon) ve ilgili durum satırları. Esc ya da dışarı tıklamak kapatır.
- **Göstergelerin alt satırı (2026-12-14):** IMU ve füzyonda `yön` (°, −180…180), her kaynakta sayfaya gelen güncelleme hızı (Hz, son 2 s) ve geçerlilik (`geçerli` / `kısıtlı` / `geçersiz` / `eski`). Durum yazısı kalibrasyonu ("Kalibrasyon: robotu kıpırdatmayın · N s"), başlatmayı, kesilmeyi, bağlantı kopmasını ve kısıtlı çalışmayı (DEGRADED) ayrıca söyler. Sentetik veri her zaman **SİMÜLE** diye işaretlenir; canlı modda simüle veri görülürse gösterge kırmızı olur ve durum satırı uyarır.
- **IMU kestirici (S1–S6):** göstergelerin yanında seçim kutusu (S1 strapdown, S2 ZUPT/ZARU, S3 NHC, S4 RINS-W, S5 AI-IMU, S6 hibrit ve modları; **önerilen: S3 yalnız NHC**) ve **Uygula**. Seçim yalnız arka uç onu desteklediğini bildirirse gönderilir; altındaki satır gerçekten çalışanı yazar. Bugünkü arka uç (imu_odometry `tilt`/`strapdown`) S1–S6'yı desteklemez: satır bunu ve çalışan algoritmayı yazar, **Uygula** kapalıdır, hiçbir şey değişmez. Başka kestiriciye ya da simüle veriye kendiliğinden geçilmez. Arka uçla sözleşme: [GUI_CONTRACT.md](GUI_CONTRACT.md).
- **Füzyonda UWB kullan:** göstergelerin yanında ayrı bir anahtar; füzyonun hesabını değiştirir (kapalıyken füzyon yalnız IMU ile ilerler; UWB konumu yine hesaplanır, gösterilir, kaydedilir). Haritadaki görünürlükle ilgisi yoktur.
- **Harita:** ekranın geri kalanı (panel kapalıyken tam genişlik). Gerçek en-boy oranı, metre ızgarası ve eksenler, anchor adları ve konumları; UWB, IMU ve füzyon noktaları ve izleri; IMU ve füzyonda yön oku. Tekerlekle yakınlaştır, sürükleyerek kaydır, **Haritaya sığdır** ile geri dön. Veri kesilirse son geçerli konum soluk halkayla ve yaşıyla ("Son geçerli konum · 12 s") kalır; iz veri boşluğunda ve NO_FIX'te kopar. Hata metinleri haritanın üstüne kutu olarak basılmaz.
- **Görünüm** (haritanın sağ üstünde, yalnız çizim): **UWB**, **IMU**, **Füzyon** kutuları o kaynağın noktasını, izini ve yön okunu birlikte açıp kapatır; ilk açılışta üçü de açıktır. Altında **İzler**, **Yön okları**, **Mesafe çemberleri (UWB)** (güncel UWB mesajındaki her anchor'a yatay mesafe; varsayılan kapalı) ve **İzleri Temizle**. Seçimler bu tarayıcıda saklanır (yenileyince korunur) ve **sunucuya hiç gönderilmez**: gizlemek X/Y değerlerini, sensör okumayı, hesabı, kaydı ve kayıt incelemedeki "birebir tekrarlandı" karşılaştırmasını etkilemez. Gizliyken iz birikmeye devam eder; açınca görünür.
- **Paneller** (sağda, yalnız açıkken; **Kapat ✕**): **Alan ve Anchor Ayarları** x/y en küçük–en büyük (genişlik ve uzunluk metre olarak yazılır), A1–A4 x, y, z, tag z; birimler dosyanın birimidir (cm). Yazarken haritada önizleme görünür; **Uygula ve Kaydet** Pi'deki UWB çözücüsünü hemen günceller ve PC'deki `raptor/UWB/config/arena_live.yaml`'ı yazar (Pi bağlı değilse yalnız PC dosyası). Kayıt sürerken kilitlidir; çalışan IMU/füzyon deneyi kaydedince durur (çerçeve değişti). Kaydedilmiş oturumların `arena.yaml` kopyası hiç değişmez. Dosya adı, birim ve sürüm başlığın yanındaki **i** düğmesinde. **Başlangıç Konumu:** elle (x0, y0, yaw0) ya da UWB'den (x0, y0 UWB ortalaması, yaw0 elle); "Başlangıcı Uygula / Yeni Deney" 30 s kalibrasyon başlatır; alanlar boş gelir, uydurma 0 yazılmaz. **Kayıt**, **Kayıt Aç** (inceleme) ve **Gelişmiş** (örnek hızları, veri yaşları, zamanlama, uyarılar, işaret koyma, ölçülen bitiş referansı, parametreler ve dosyalar, bağlantı ayrıntısı).
- Uzun açıklamalar başlıkların yanındaki **i** düğmesine tıklayınca açılır (fareyle üzerine gelmek gerekmez); ilk açılışta hepsi kapalıdır. İşlem sonuçları haritanın altında kısa bir bildirim olarak görünür (hatalar kapatılana kadar kalır).

## Komutlar (bu klasörden: `MehmetAliAkinci/fusion`)

| Ne | Nerede | Komut |
|---|---|---|
| **Gerçek sistem (normal kullanım)** | PC, PowerShell | `.\fusion_live.ps1` → `http://127.0.0.1:8090/` |
| Gerçek sistem, IMU okuyucusu olmadan | PC | `.\fusion_live.ps1 -NoImu` |
| Ölçülmüş ivmeölçer profiliyle (yalnız deneysel `strapdown` kullanır) | PC | `.\fusion_live.ps1 -ImuProfile ..\imu_odometry\profiles\MPU-A_....json -Set 'imu.algorithm=strapdown'`. Profil adı verilmezse hiçbiri kullanılmaz; başka bir sensöre aitse IMU açılmaz. Hazırlama: [AKSAM_REHBERI.md](../imu_odometry/AKSAM_REHBERI.md) |
| Pi'deki programı durdur / oturumları kopyala | PC | `.\fusion_live.ps1 -Stop` / `.\fusion_live.ps1 -Fetch` |
| **Kayıt inceleme (CANLI DEĞİL)** | PC | `python fusion_cli.py review` → `http://127.0.0.1:8091/`; hiçbir şey kendiliğinden oynamaz, "Kayıt Aç" ile füzyon oturumu ya da `imu_odometry/data` IMU-only kaydı seçilir |
| Demo (yalnız geliştirici; sentetik sensör ve anchor) | PC | `python fusion_cli.py demo` → `http://127.0.0.1:8092/` |
| Kullanılacak parametreleri gör / denetle | PC | `python fusion_cli.py params --set 'mount.tag_offset_m=[0.12,0.0]'` |
| Kayıt (sayfasız, yalnız terminal) | Pi, SSH | `python3 fusion_cli.py record --test static --repeat 1` (Ctrl+C ile biter; yalnız kayıt, tahminciler başlamaz) |
| Kayıt + IMU-only + füzyon, elle başlangıç | Pi, SSH | `python3 fusion_cli.py record --test lturn --repeat 1 --start manual --x0 -1.20 --y0 -0.60 --yaw0 0` (ilk 30 s robot kıpırdamaz) |
| Kayıt + füzyon, x0/y0 UWB'den | Pi, SSH | `python3 fusion_cli.py record --test lturn --repeat 1 --start uwb --yaw0 0` (yaw0 yine elle girilir) |
| Kayıtlı oturumları listele | PC veya Pi | `python fusion_cli.py sessions` |
| Replay ile kaydın birebir tekrarlandığını doğrula | PC | `python fusion_cli.py check data/sessions/<oturum>` |
| Ölçülen bitiş referansını gir | PC veya Pi | `python fusion_cli.py reference data/sessions/<oturum> --x 1.02 --y 0.01 --yaw 0.5 --how "metre"` |
| Ölçülen referanslara göre rapor + kampanya özeti | PC | `python fusion_cli.py report data/sessions` (çıktı `data/analysis/report_<zaman>/`) |
| Testler | PC | `python -m unittest discover -s fusion/tests -t .` (`MehmetAliAkinci` klasöründen) |
| Arayüz ve S1–S6 sözleşmesi testleri (simüle girdiler) | PC | `python -m unittest fusion.tests.test_estimator_ui` (`MehmetAliAkinci` klasöründen) |

Eski IMU-only kayıtları (`imu_odometry/data`) canlı değildir: yalnız `review` içinde, kendi başlangıç çerçevesinde (0, 0, yaw 0) ve UWB'siz oynatılır; canlı UWB ile ya da başka zamanın UWB'siyle birleştirilmez, eksik UWB uydurulmaz.

## Oturum klasörü

`data/sessions/<test>_r<tekrar>_<tarih_saat>/` (Git'e girmez; kök `.gitignore` `data/` klasörlerini dışlar):

| dosya | içerik |
|---|---|
| `session.json` | test adı, tekrar, yer, zemin, montaj notu; yazılım sürümü, Git commit, kaynak özeti; arena; tüm parametreler; IMU yazmaç okuması; nominal hedef ve ölçülen referans ayrı; `complete` yalnız düzgün kapanışta `true` |
| `inputs.jsonl` | ham IMU ve UWB ölçümleri, kontroller, bağlantı olayları; geliş sırasıyla. Replay bunu okur |
| `outputs.jsonl` | tahminler, kabul/red kararları, olaylar (replay yeniden hesaplar) |
| `uwb_serial_raw.log` | etiketin seri baytları, değiştirilmeden |
| `arena.yaml` | kullanılan arena dosyasının kopyası |

## Üç yöntem

| yöntem | hangi nokta | ne kullanır | yaw |
|---|---|---|---|
| UWB-only | etiket anteni | yalnız UWB fix'i | yok |
| IMU-only | IMU | yalnız IMU (`imu_odometry`, varsayılan: tilt + durma düzeltmesi `both`); başlangıçtan sonra UWB görmez | gyro |
| Füzyon | IMU | IMU + UWB fix'i (x, y, HDOP, durum); EKF | EKF |

- Koordinatlar: arena çerçevesi, **metre**; yaw derece, 0 = arena +x, **sola (saat yönü tersine) dönüş pozitif**.
- Etiket IMU'nun tam üstünde değilse `--set 'mount.tag_offset_m=[0.10,0.0]'` ([ileri, sol], metre) verilmeli; dönüşte fark eder.
- IMU kartı farklı yönde takılıysa `--set 'mount.body_from_sensor=["-y","+x","+z"]'` gibi (Pi'de tek tırnakla) (robotun ileri, sol, yukarı eksenleri hangi sensör ekseni).
- Füzyonda UWB düzeltmesi kapatılırsa UWB-only ve ham kayıt sürer; tekrar açılınca kapalıyken gelen ölçümler uygulanmaz.
- IMU verisi `timing.imu_stale_s` (0,5 s) kesilirse deney **kesilir**: IMU-only ve füzyon konum göstermez, yeni başlangıç gerekir.
- "IMU sakin" kesin durma demek değildir: titreşimsiz sabit hız da sakin görünebilir (sentetik `cruise` testi).

Mimari, zamanlama politikası, kayıt biçimi, EKF modeli ve gürültü varsayımları: [DESIGN.md](DESIGN.md) (İngilizce).
