# IMU ile 2B odometri testleri

> **Altı yön kalibrasyonu:** adım adım [AKSAM_REHBERI.md](AKSAM_REHBERI.md) (`calibrate_record.py`). **LIS2DW12** ham kaydı ve MPU ile karşılaştırma: [LIS2DW12.md](LIS2DW12.md). İkisi de yalnız benzetimle sınandı, gerçek sensörle henüz çalıştırılmadı.

> **11 Aralık 2026:** Varsayılan yine `tilt`. Üçüncü, **deneysel** algoritma `--algorithm strapdown`: eğimi yalnız gyro ile izler, duruşu kendisi algılamaz, ölçülmüş ivmeölçer sapması ister (`--accel-bias-g X Y Z`). Aşağıdaki kayıtlarda `tilt`'ten kötüdür; sayılar [DRIFT_AUDIT_20261211.md](../fusion/DRIFT_AUDIT_20261211.md) içinde.
>
> Sapmayı ölçmek için: `python calibrate_spin.py data/rotate360_r*.csv` (düz zeminde yerinde yavaş tam tur) ya da `python calibrate_faces.py --session ../fusion/data/sessions/OTURUM` (altı yüz). `analyze.py --algorithm both` iki eski algoritmayı, `all` üçünü karşılaştırır.

IMU'nun (MPU6050 ya da MPU6500 uyumlu; kayıtlardaki sensör `who_am_i` = 0x70, yani MPU6500) tek başına konumu ne kadar doğru hesapladığını ölçer.

İki algoritma var:

- **Yeni (`tilt`, varsayılan):** üç gyro ekseninden roll, pitch ve yaw (tamamlayıcı süzgeç, *complementary filter*). Yerçekimi dünya çerçevesinde çıkarılır, ivmenin iki kez integrali alınır, durma anında hız sıfırlanır (ZUPT, *zero-velocity update*).
- **Eski (`yaw`):** 8 Aralık'taki algoritma, karşılaştırma için değiştirilmeden duruyor. Yalnız z gyro'sundan yaw; kalibrasyondaki ivme sensör çerçevesinde çıkarılır. IMU kalibrasyondaki eğimini koruduğu sürece doğrudur.

> **Durum (10 Aralık 2026):** 12 testin hepsi yeni `live.py` ile kaydedildi (static ve straight 9 Aralık, lturn ve rotate360 10 Aralık; hepsinde `ACCEL_CONFIG2 0x03` geri okundu) ve PC'de yeniden hesaplandı: sonuçlar [5](#5-sonuç-tablosu)'te. Varsayılanlar artık yeni algoritma (`tilt`) ve durma düzeltmesi `both`; eski algoritma `--algorithm yaw` (analyze.py'de karşılaştırma için `--algorithm both`) ile seçilebilir. JSON'daki `live.params`'a göre lturn r2–r3 ve rotate360 r1–r3'ün canlı ekranı `rewind` ile çalıştı, diğer kayıtlarınki durma düzeltmesi olmayan önceki sürümle; **`both` varsayılanı Pi'ye henüz kopyalanmadı ve Pi'de çalıştırılmadı.** Kayıtların JSON'daki bilgileri yazılımın donanımda doğrulandığı anlamına gelmez.
>
> **İvmeölçer süzgeci ayarından önce yapılan kayıtlar (9 Aralık 17:16–17:27, şimdi `data/eski/`) yeni kayıtlarla karşılaştırılamaz. 12 testin hepsi yeni ayarla kaydedilmeli.** Durma düzeltmesi ham veriyi değiştirmez; akşam kayıtları geçerli kalır. Sebep: `live.py` artık MPU6500'ün ivmeölçer süzgecini (`ACCEL_CONFIG2`, 0x1D) 41 Hz'e ayarlıyor. Önceki kayıtlarda bu yazmaç sıfırlama değerindeydi (460 Hz) ve titreşim 100 Hz örneklemeyle karışıyordu (bkz. [8](#8-değişenler-9-aralık-2026)).

## 1. Pi'ye kopyala (bir kez)

PC'de, PowerShell:

```powershell
cd $HOME\FORGE-ee493\MehmetAliAkinci\imu_odometry
ssh -i $HOME\.ssh\raptor_logger raptor@100.67.246.121 "mkdir -p raptor/imu_odometry"
scp -i $HOME\.ssh\raptor_logger odometry.py recording.py live.py i2c_guard.py raptor@100.67.246.121:raptor/imu_odometry/
```

Pi'ye bağlan ve sensörü kontrol et:

```powershell
ssh -i $HOME\.ssh\raptor_logger raptor@100.67.246.121
```

```bash
cd ~/raptor/imu_odometry
python3 -c "from smbus import SMBus; print(hex(SMBus(1).read_byte_data(0x68, 0x75)))"
```

`0x70` (MPU6500, bizim sensör) veya `0x68` (MPU6050) yazmalı. Hata verirse [Sorun giderme](#6-sorun-giderme).

## 2. Hazırlık

- **IMU araca rijit bağlanmalı (zorunlu):** vidayla ya da kelepçeyle, oynamayacak şekilde; bant, lastik veya kabloların taşıdığı bir kart yetmez. Düz, yüzü yukarı, X ekseni ileri. İtişte veya iki test arasında oynayan bir IMU eğim değiştirir: 9 Aralık kayıtlarında eğim itiş sırasında 2,6°, sabit testlerle düz test arasında da yaklaşık 2° değişti. Yeni algoritma gyro'nun gördüğü eğim değişimini düzeltir, ama sensörün araca göre oynaması dönüşlerde ve titreşimde yine hata verir.
- Pi açıldıktan sonra yaklaşık 5 dakika bekle; sensör ısınırken değerleri kayar.
- Zemine bir başlangıç noktası ve iki çizgi bantla: **x ileri, y sola**.
- Aracı, **IMU başlangıç noktasının tam üstünde** ve oku x yönünde olacak şekilde koy. Bitişte de IMU'nun yerini ölç, aracın köşesini değil.
- Komutları dizüstünden SSH ile ver; araca dokunma.

**Hareket kuralları**

- 1 m'yi tek seferde, **yaklaşık 2–2,5 saniyede** it. Yavaş itersen program aracı duruyor sanır: sentetik veride, titreşimsiz 1 m itişin hatası 2,5 saniyede ortalama 4 cm, 4 saniyede eski algoritmayla 92 cm, yeni algoritmayla 99 cm çıktı.
- 360° dönüşü yaklaşık 8 saniyede yap. Sensör saniyede 250°'den hızlısını ölçemez.
- Zemin düz olsun; aracı kaldırma, eğme.

## 3. Testler

Her komut aynı sırayla ilerler:

1. Komutu ver. **5 saniye dokunma** (kalibrasyon).
2. `BAŞLA` yazınca 2 saniye bekle, sonra hareketi yap.
3. Hareket bitince **3 saniye bekle**, sonra **Ctrl+C** (a testi kendiliğinden biter).
4. Ölçtüğün x, y (metre) ve yaw (derece) değerlerini yaz. Sola dönüş artıdır. Enter, köşeli parantezdeki planlanan değeri kullanır ve "ölçülmedi" diye işaretler.

Komutlar Pi'de, `~/raptor/imu_odometry` içinde. Sondaki sayı tekrar numarasıdır. Bozulan bir denemeyi aynı numarayla tekrarla; eski dosyanın üstüne yazılmaz, onu kendin sil.

Canlı ekran yeni algoritmayı kullanır ve `eğim` sütununda roll ile pitch değişimini (derece) gösterir. Eski algoritmayı görmek için komutun sonuna `--algorithm yaw` ekle. Ham veri her iki durumda aynı kaydedilir; PC'de iki algoritma da yeniden hesaplanır.

**Sensör ayarı:** Her komut başta bir satır yazar, örneğin:

```text
Sensör: MPU6500 (WHO_AM_I 0x70); yazmaçlar: CONFIG 0x03, GYRO_CONFIG 0x00, ACCEL_CONFIG 0x00, ACCEL_CONFIG2 0x03
```

Bunlar yazıldıktan sonra sensörden geri okunan değerlerdir ve kaydın `.json` dosyasına da yazılır (`sensor` altında: ad, WHO_AM_I, yazılan ve okunan değerler). MPU6500'de `ACCEL_CONFIG2 0x03` görmelisin. `UYARI` satırı çıkarsa testi kaydetme, önce [Sorun giderme](#6-sorun-giderme).

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `--accel-dlpf` | 3 | MPU6500 ivmeölçer süzgeci (A_DLPF_CFG): 0 = 460 Hz, 1 = 184, 2 = 92, **3 = 41**, 4 = 20, 5 = 10, 6 = 5, 7 = 460 Hz. `off`: yazmacı hiç yazma (eski kayıtların ayarı, sıfırlama değeri 460 Hz). MPU6050'de 0x1D hiç yazılmaz. |

Bütün testlerde aynı değeri kullan; farklı ayarla yapılan kayıtlar karşılaştırılamaz.

**Durma düzeltmesi (canlı):** Araç durduktan sonra program, durduğunu ancak bir süre sonra anlar ve o arada konum kaymaya devam eder (bkz. [9](#9-durma-düzeltmesi-9-aralık-2026)). Durma onaylanınca düzeltilmiş konum bir kerede geri sıçrar ve şöyle bir satır çıkar (straight r3 kaydının PC'de `live.py`'ye taklit sensörle, o zamanki varsayılan `rewind` ile oynatılmasından; `both` ile sıçrama farklıdır):

```text
  7.2 s | DURDU: düzeltme -0.096 +0.061 m (sessiz aralık 6.7 s'de başladı) | düzeltilmiş x   1.10  y  -0.03 m, düzeltmesiz x   1.20  y  -0.10 m
```

Her yarım saniyelik satırda düzeltmesiz `x y` yanında `(düz. x y)` da yazar. Sondaki sonuç ikisini de verir. JSON'da `live.state` altında `x`, `y` düzeltmesiz, `cx`, `cy` düzeltilmiştir; `live.stops` her sıçramayı listeler. Ham veri değişmez, PC'de her düzeltme yeniden hesaplanır.

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `--stop-correction` | `both` | `off`: düzeltme yok (önceki, nedensel davranış). `rewind` (a): sessiz aralığın başına geri sar (10 Aralık'a kadar varsayılan). `debias` (b): hareket boyunca sabit bir artık ivmeyi çıkar. `both`: (a) ve (b) |

### a) 60 saniye sabit (sürüklenme)

```bash
python3 live.py static 1
python3 live.py static 2
python3 live.py static 3
```

Araca dokunma. Sorulara üç kez Enter.

### b) 1 m düz, 3 saniye bekle

```bash
python3 live.py straight 1
python3 live.py straight 2
python3 live.py straight 3
```

x yönünde 1 m it, dur, 3 saniye bekle, Ctrl+C. Planlanan bitiş: x 1, y 0, yaw 0.

### c) 1 m, 90° sola dönüş, 1 m

```bash
python3 live.py lturn 1
python3 live.py lturn 2
python3 live.py lturn 3
```

1 m it, 1 saniye dur, yerinde **sola** 90° dön, 1 saniye dur, 1 m it, 3 saniye bekle, Ctrl+C. Planlanan bitiş: x 1, y 1, yaw 90.

### d) 360° dönüş (yaw hatası)

```bash
python3 live.py rotate360 1
python3 live.py rotate360 2
python3 live.py rotate360 3
```

Yerinde **sola** tam tur at, başlangıç çizgisine hizala, 3 saniye bekle, Ctrl+C. Planlanan bitiş: x 0, y 0, yaw 360. Sağa döndüysen yaw için `-360` yaz.

## 4. Sonuçları hesapla

PC'de, PowerShell. matplotlib yoksa önce `python -m pip install matplotlib`.

```powershell
cd $HOME\FORGE-ee493\MehmetAliAkinci\imu_odometry
mkdir -Force data
scp -i $HOME\.ssh\raptor_logger "raptor@100.67.246.121:raptor/imu_odometry/data/*" data/
python analyze.py data/*.csv
```

Her kayıt için yeni algoritmanın ZUPT'lu ve ZUPT'suz sonucunu ve uyarıları yazar, CSV'nin yanına bir grafik (PNG: x-y yolu, hız, yaw, eğim değişimi, durma bayrağı) koyar. En sonda aşağıdaki tablonun satırlarını basar; kopyalayıp yapıştırabilirsin. Her testin özetinde **ortalama, ortanca (medyan) ve min–maks** satırları var: tek bir kötü tekrar (örneğin rotate360 r1) ortalamayı çok kaydırır, ortancayı kaydırmaz.

Eski algoritmayla karşılaştırmak için `--algorithm both` (iki algoritma, dört sütun; grafik yeniyi gösterir, eskinin hatası başlıktadır). Yalnız eski: `--algorithm yaw`.

```powershell
python analyze.py data/*.csv --algorithm both
```

- **ZUPT'suz**da durma kararı hiçbir şeyi değiştirmez. Eski algoritmada bu düz integraldir. Yenide ivmeölçerin eğimi düzeltmesi (`--tilt-gain`) yine çalışır.
- Sensör yazmaçlarını içermeyen (bu değişiklikten önceki) kayıtlar için `UYARI: sensör yazmaçları kayıtta yok ... karşılaştırılamaz` yazar. Kayıtlar farklı sensör ayarlarıyla yapılmışsa en sonda hangi kaydın hangi ayarla yapıldığını listeler.
- **a testinde** ZUPT'lu hata sıfıra yakın çıkmalı, çünkü program durduğunu bilir. Sensörün gerçek sürüklenmesi **eski** algoritmanın ZUPT'suz sütunudur (`--algorithm both` ile görünür). Yeninin ZUPT'suz sütunu `--tilt-gain`e bağlıdır (0 / 0,2 / 1,0 ile static 3: 44,9 / 9,5 / 2,1 m); sensörü ölçmez.

- **Durma düzeltmesi:** ZUPT'lu sütunlar için `konum hatası, (a) geri sarma`, `(b) sabit ivme` ve `(a)+(b)` satırları ile her sıçramanın zamanı ve büyüklüğü yazılır. En sonda, bitişi **ölçülmüş** kayıtlar için düzeltmesiz (nedensel) ve üç düzeltmeli hatayı yan yana veren tablo gelir; altında her test için ve birden çok test varsa hepsi için (`hepsi`) ortalama, ortanca ve min–maks. Kayıtlar farklı sensör ayarlarıyla yapılmışsa özetler ayrı verilir. Grafikte kesikli mavi çizgi, `--stop-correction` ile seçilen düzeltmedir (varsayılan `both`).

**Eşikleri değiştirmek:** aynı kayıt yeni eşiklerle yeniden hesaplanır, testi tekrarlamak gerekmez.

```powershell
python analyze.py data/*.csv --acc-std 0.012 --gyro-std 0.5
```

Durma kararı (iki algoritmada ortak seçenekler; anlamları biraz farklı):

| Seçenek | Varsayılan | Yeni (`tilt`) | Eski (`yaw`) |
|---|---|---|---|
| `--window` | 50 | Karar penceresi, örnek (50 = 0,5 s) | aynı |
| `--acc-std` | 0.008 g | Pencerede x, y, z ivme titreşiminin en büyüğü | aynı |
| `--gyro-std` | 0.3 °/s | x, y, z dönüş titreşiminin en büyüğü | yalnız z |
| `--acc-max` | 0.03 g | Ortalama ivme büyüklüğünün 1 g'den farkı, \|\|a\| − 1 g\| | Ortalama ax ve ay'nin kalibrasyondan farkı |
| `--gyro-max` | 1.0 °/s | Ortalama dönüş hızının kalibrasyondan farkı (x, y, z vektörü) | yalnız z |
| `--bias-gain` | 0.02 | Dururken gyro sapmasını (bias) ve eğimi yerçekimine göre düzeltme hızı | Dururken ivme ve gyro sapmasını güncelleme hızı |

Yalnız yeni algoritmada:

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `--acc-horizontal-max` | 0.03 g | Durma için ortalama ivmenin yatay kısmı (gyro'nun eğimiyle, dünya çerçevesinde) bundan küçük olmalı |
| `--tilt-wait` | 1.0 s | Diğer durma koşulları bu kadar süre sağlanırsa yatay koşul aranmaz (gyro'nun kaçırdığı eğim ZUPT'u kilitlemesin) |
| `--tilt-gain` | 0.2 1/s | Hareket hâlinde ivmeölçerle eğim düzeltme hızı (0: yalnız gyro) |
| `--tilt-acc-gate` | 0.01 g | Hareket hâlinde düzeltme yalnız ivme beklenen yerçekiminden bu kadar az farklıysa |
| `--tilt-gyro-gate` | 2.0 °/s | Hareket hâlinde düzeltme yalnız dönüş hızı bundan küçükse |
| `--turn-rate` | 10 °/s | Ortalama dönüş hızı bunun üstündeyken (dönüş) eğim gyro ile değiştirilmez (0: kapalı) |

Dururken bayrak `moving` ise `--acc-std` veya `--gyro-std` büyüt; hareket ederken `still` ise küçült. Seçtiğin değerleri **12 kaydın hepsine** uygula, tek bir kayda göre ayarlama. Sonra `odometry.py` içindeki `Params`'a yaz ve Pi'ye yeniden kopyala.

Gerçek bitiş konumu yanlış girildiyse: `python analyze.py data/<dosya>.csv --truth 0.98 0.02 0` (kalıcı olması için `.json` dosyasını düzelt).

## 5. Sonuç tablosu

Komut: `python analyze.py data/*.csv --algorithm both --no-plot` (PC, 10 Aralık 2026). Konumlar metre, yaw derece. Tahmin ve konum hatası sütunları **nedensel** sonuçtur (durma düzeltmesi yok); düzeltmeli hatalar sonraki tabloda. Static testlerin bitişi ölçülmedi, planlanan (0, 0, 0) kullanıldı; ZUPT'lu 0 hata bu yüzden bir ölçüm değildir. Özet satırları mutlak hataların ortalaması, ortancası (medyan) ve en küçük–en büyük değeridir.

| Test | Tekrar | Algoritma | Ölçülen x / y / yaw | Tahmin x / y / yaw | Konum hatası ZUPT'lu (m) | Konum hatası ZUPT'suz (m) | Yaw hatası ZUPT'lu (°) | Yaw hatası ZUPT'suz (°) |
|---|---|---|---|---|---|---|---|---|
| static | 1 | yeni | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 6.384 | +0.0 | -0.2 |
| static | 1 | eski | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 1.870 | +0.0 | -0.2 |
| static | 2 | yeni | 0.00 / 0.00 / 0 | 0.00 / 0.00 / -0 | 0.000 | 1.853 | -0.0 | +0.2 |
| static | 2 | eski | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 4.297 | +0.0 | +0.2 |
| static | 3 | yeni | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 5.420 | +0.0 | +0.2 |
| static | 3 | eski | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 3.413 | +0.0 | +0.2 |
| straight | 1 | yeni | 1.00 / 0.00 / -2 | 1.34 / -0.10 / -3 | 0.358 | 3.449 | -1.3 | -1.3 |
| straight | 1 | eski | 1.00 / 0.00 / -2 | 1.35 / -0.24 / -3 | 0.430 | 4.172 | -1.3 | -1.3 |
| straight | 2 | yeni | 1.00 / -0.01 / -1 | 1.03 / -0.17 / -2 | 0.159 | 0.817 | -0.9 | -0.9 |
| straight | 2 | eski | 1.00 / -0.01 / -1 | 1.32 / -0.29 / -2 | 0.424 | 2.778 | -0.9 | -0.9 |
| straight | 3 | yeni | 1.00 / 0.01 / -1 | 1.20 / -0.10 / -2 | 0.224 | 4.276 | -0.6 | -0.6 |
| straight | 3 | eski | 1.00 / 0.01 / -1 | 1.20 / -0.10 / -2 | 0.222 | 6.348 | -0.6 | -0.6 |
| lturn | 1 | yeni | 1.03 / 1.01 / 89 | 1.23 / 1.27 / 89 | 0.332 | 1.676 | -0.2 | -0.1 |
| lturn | 1 | eski | 1.03 / 1.01 / 89 | 1.11 / 1.01 / 89 | 0.081 | 13.941 | -0.3 | -0.1 |
| lturn | 2 | yeni | 1.02 / 1.01 / 89 | 1.83 / 1.15 / 90 | 0.823 | 10.011 | +0.9 | +1.0 |
| lturn | 2 | eski | 1.02 / 1.01 / 89 | 1.30 / 0.86 / 90 | 0.316 | 18.726 | +0.9 | +1.1 |
| lturn | 3 | yeni | 1.03 / 1.04 / 90 | 0.95 / 2.08 / 93 | 1.044 | 14.560 | +3.5 | +3.7 |
| lturn | 3 | eski | 1.03 / 1.04 / 90 | 2.79 / 2.09 / 93 | 2.048 | 21.202 | +3.3 | +3.7 |
| rotate360 | 1 | yeni | 0.00 / 0.00 / 360 | 16.72 / -9.61 / 354 | 19.279 | 33.113 | -6.0 | -8.1 |
| rotate360 | 1 | eski | 0.00 / 0.00 / 360 | 17.12 / -8.36 / 354 | 19.051 | 30.185 | -6.0 | -8.2 |
| rotate360 | 2 | yeni | 0.00 / 0.00 / -359 | 0.48 / -0.49 / -360 | 0.685 | 0.902 | -1.0 | -1.0 |
| rotate360 | 2 | eski | 0.00 / 0.00 / -359 | 0.23 / -0.18 / -360 | 0.294 | 0.683 | -1.0 | -1.0 |
| rotate360 | 3 | yeni | 0.00 / 0.00 / 358 | 0.37 / 0.22 / 357 | 0.432 | 1.737 | -1.0 | -0.8 |
| rotate360 | 3 | eski | 0.00 / 0.00 / 358 | 0.11 / -0.13 / 357 | 0.171 | 0.663 | -1.1 | -0.8 |
| **static** | ortalama mutlak, n=3 | yeni | | | 0.000 | 4.553 | 0.0 | 0.2 |
| **static** | ortanca mutlak | yeni | | | 0.000 | 5.420 | 0.0 | 0.2 |
| **static** | min–maks mutlak | yeni | | | 0.000–0.000 | 1.853–6.384 | 0.0–0.0 | 0.2–0.2 |
| **static** | ortalama mutlak, n=3 | eski | | | 0.000 | 3.193 | 0.0 | 0.2 |
| **static** | ortanca mutlak | eski | | | 0.000 | 3.413 | 0.0 | 0.2 |
| **static** | min–maks mutlak | eski | | | 0.000–0.000 | 1.870–4.297 | 0.0–0.0 | 0.2–0.2 |
| **straight** | ortalama mutlak, n=3 | yeni | | | 0.247 | 2.847 | 0.9 | 0.9 |
| **straight** | ortanca mutlak | yeni | | | 0.224 | 3.449 | 0.9 | 0.9 |
| **straight** | min–maks mutlak | yeni | | | 0.159–0.358 | 0.817–4.276 | 0.6–1.3 | 0.6–1.3 |
| **straight** | ortalama mutlak, n=3 | eski | | | 0.358 | 4.433 | 0.9 | 0.9 |
| **straight** | ortanca mutlak | eski | | | 0.424 | 4.172 | 0.9 | 0.9 |
| **straight** | min–maks mutlak | eski | | | 0.222–0.430 | 2.778–6.348 | 0.6–1.3 | 0.6–1.3 |
| **lturn** | ortalama mutlak, n=3 | yeni | | | 0.733 | 8.749 | 1.5 | 1.6 |
| **lturn** | ortanca mutlak | yeni | | | 0.823 | 10.011 | 0.9 | 1.0 |
| **lturn** | min–maks mutlak | yeni | | | 0.332–1.044 | 1.676–14.560 | 0.2–3.5 | 0.1–3.7 |
| **lturn** | ortalama mutlak, n=3 | eski | | | 0.815 | 17.956 | 1.5 | 1.6 |
| **lturn** | ortanca mutlak | eski | | | 0.316 | 18.726 | 0.9 | 1.1 |
| **lturn** | min–maks mutlak | eski | | | 0.081–2.048 | 13.941–21.202 | 0.3–3.3 | 0.1–3.7 |
| **rotate360** | ortalama mutlak, n=3 | yeni | | | 6.799 | 11.917 | 2.7 | 3.3 |
| **rotate360** | ortanca mutlak | yeni | | | 0.685 | 1.737 | 1.0 | 1.0 |
| **rotate360** | min–maks mutlak | yeni | | | 0.432–19.279 | 0.902–33.113 | 1.0–6.0 | 0.8–8.1 |
| **rotate360** | ortalama mutlak, n=3 | eski | | | 6.505 | 10.510 | 2.7 | 3.3 |
| **rotate360** | ortanca mutlak | eski | | | 0.294 | 0.683 | 1.1 | 1.0 |
| **rotate360** | min–maks mutlak | eski | | | 0.171–19.051 | 0.663–30.185 | 1.0–6.0 | 0.8–8.2 |

Test tarihi: 9 Aralık 2026 (static, straight), 10 Aralık 2026 (lturn, rotate360).  Yer / zemin: ______ (kayıtlarda yazmıyor).  `--accel-dlpf`: 3 (12 kaydın hepsinde `ACCEL_CONFIG2 0x03` geri okundu).  Kullanılan eşikler: varsayılan (`odometry.Params`); hiçbiri bu kayıtlara göre ayarlanmadı.

Kayıtlar (`data/`): `static_r1_20261209_203139`, `static_r2_20261209_203726`, `static_r3_20261209_203926`, `straight_r1_20261209_210252`, `straight_r2_20261209_210559`, `straight_r3_20261209_205853`, `lturn_r1_20261210_163416`, `lturn_r2_20261210_164706`, `lturn_r3_20261210_165158`, `rotate360_r1_20261210_170041`, `rotate360_r2_20261210_170322`, `rotate360_r3_20261210_170513`.

- İki bitiş değeri kayıttan sonra elle düzeltildi (JSON'daki `note`): lturn r3'te y (yanlış girilen 89,8 yerine ölçülen 1,04 m) ve rotate360 r2'de yaw işareti (araç sağa döndü: −358,8°).
- lturn r3 için `analyze.py` "kayıt, IMU durmadan ... bitmiş" uyarısı veriyor (son hız 0,02 m/s).
- Tabloya girmeyenler (`data/eski/`, silinmedi): `static_r3_20261209_205655` (boş CSV, eski biçim) ve `straight_r1_20261209_204436` (bitiş gerçekte ölçülmedi, JSON'daki değerler planlananla aynı; `analyze.py` sensör sınırına ulaşıldığını bildiriyor). `data/eski/` içindeki diğer kayıtlar daha önce ayrılmıştı.

`data/` Git'e girmez; kayıtları ekip Drive'ına yükle.

### Durma düzeltmesi: bitişi ölçülmüş 9 kayıt

Aynı komuttan. Konum hatası ZUPT'lu, metre. Varsayılan düzeltme artık `both`, yani (a)+(b) (bkz. [9](#9-durma-düzeltmesi-9-aralık-2026)).

| Kayıt | Algoritma | Ölçülen x / y | nedensel | (a) geri sarma | (b) sabit ivme | (a)+(b) |
|---|---|---|---|---|---|---|
| straight_r1_20261209_210252 | yeni | 1.000 / 0.000 | 0.358 | 0.232 | 0.146 | 0.122 |
| straight_r1_20261209_210252 | eski | 1.000 / 0.000 | 0.430 | 0.281 | 0.151 | 0.128 |
| straight_r2_20261209_210559 | yeni | 1.000 / -0.010 | 0.159 | 0.098 | 0.080 | 0.072 |
| straight_r2_20261209_210559 | eski | 1.000 / -0.010 | 0.424 | 0.276 | 0.156 | 0.132 |
| straight_r3_20261209_205853 | yeni | 1.005 / 0.005 | 0.224 | 0.105 | 0.234 | 0.194 |
| straight_r3_20261209_205853 | eski | 1.005 / 0.005 | 0.222 | 0.105 | 0.261 | 0.212 |
| lturn_r1_20261210_163416 | yeni | 1.030 / 1.010 | 0.332 | 0.198 | 0.169 | 0.132 |
| lturn_r1_20261210_163416 | eski | 1.030 / 1.010 | 0.081 | 0.043 | 0.242 | 0.187 |
| lturn_r2_20261210_164706 | yeni | 1.020 / 1.010 | 0.823 | 0.569 | 0.200 | 0.171 |
| lturn_r2_20261210_164706 | eski | 1.020 / 1.010 | 0.316 | 0.197 | 0.100 | 0.083 |
| lturn_r3_20261210_165158 | yeni | 1.030 / 1.040 | 1.044 | 0.857 | 0.224 | 0.258 |
| lturn_r3_20261210_165158 | eski | 1.030 / 1.040 | 2.048 | 1.690 | 0.607 | 0.494 |
| rotate360_r1_20261210_170041 | yeni | 0.000 / 0.000 | 19.279 | 17.954 | 2.391 | 2.229 |
| rotate360_r1_20261210_170041 | eski | 0.000 / 0.000 | 19.051 | 17.890 | 3.405 | 3.162 |
| rotate360_r2_20261210_170322 | yeni | 0.000 / 0.000 | 0.685 | 0.538 | 0.054 | 0.065 |
| rotate360_r2_20261210_170322 | eski | 0.000 / 0.000 | 0.294 | 0.236 | 0.107 | 0.068 |
| rotate360_r3_20261210_170513 | yeni | 0.000 / 0.000 | 0.432 | 0.352 | 0.661 | 0.637 |
| rotate360_r3_20261210_170513 | eski | 0.000 / 0.000 | 0.171 | 0.139 | 0.053 | 0.079 |
| **straight, ortalama, n=3** | yeni | | 0.247 | 0.145 | 0.153 | 0.129 |
| **straight, ortanca** | yeni | | 0.224 | 0.105 | 0.146 | 0.122 |
| **straight, min–maks** | yeni | | 0.159–0.358 | 0.098–0.232 | 0.080–0.234 | 0.072–0.194 |
| **straight, ortalama, n=3** | eski | | 0.358 | 0.221 | 0.189 | 0.158 |
| **straight, ortanca** | eski | | 0.424 | 0.276 | 0.156 | 0.132 |
| **straight, min–maks** | eski | | 0.222–0.430 | 0.105–0.281 | 0.151–0.261 | 0.128–0.212 |
| **lturn, ortalama, n=3** | yeni | | 0.733 | 0.541 | 0.198 | 0.187 |
| **lturn, ortanca** | yeni | | 0.823 | 0.569 | 0.200 | 0.171 |
| **lturn, min–maks** | yeni | | 0.332–1.044 | 0.198–0.857 | 0.169–0.224 | 0.132–0.258 |
| **lturn, ortalama, n=3** | eski | | 0.815 | 0.643 | 0.316 | 0.254 |
| **lturn, ortanca** | eski | | 0.316 | 0.197 | 0.242 | 0.187 |
| **lturn, min–maks** | eski | | 0.081–2.048 | 0.043–1.690 | 0.100–0.607 | 0.083–0.494 |
| **rotate360, ortalama, n=3** | yeni | | 6.799 | 6.281 | 1.035 | 0.977 |
| **rotate360, ortanca** | yeni | | 0.685 | 0.538 | 0.661 | 0.637 |
| **rotate360, min–maks** | yeni | | 0.432–19.279 | 0.352–17.954 | 0.054–2.391 | 0.065–2.229 |
| **rotate360, ortalama, n=3** | eski | | 6.505 | 6.088 | 1.188 | 1.103 |
| **rotate360, ortanca** | eski | | 0.294 | 0.236 | 0.107 | 0.079 |
| **rotate360, min–maks** | eski | | 0.171–19.051 | 0.139–17.890 | 0.053–3.405 | 0.068–3.162 |
| **hepsi, ortalama, n=9** | yeni | | 2.593 | 2.323 | 0.462 | 0.431 |
| **hepsi, ortanca** | yeni | | 0.432 | 0.352 | 0.200 | 0.171 |
| **hepsi, min–maks** | yeni | | 0.159–19.279 | 0.098–17.954 | 0.054–2.391 | 0.065–2.229 |
| **hepsi, ortalama, n=9** | eski | | 2.560 | 2.317 | 0.565 | 0.505 |
| **hepsi, ortanca** | eski | | 0.316 | 0.236 | 0.156 | 0.132 |
| **hepsi, min–maks** | eski | | 0.081–19.051 | 0.043–17.890 | 0.053–3.405 | 0.068–3.162 |

### Değerlendirme ve sınırlamalar

- **Elle itme ve döndürme.** Hareketin hızı, süresi ve yolu tekrardan tekrara değişiyor. Örneğin hareket süresi (durma algılanmayan aralık) rotate360 r1'de 13,9 s, r2'de 7,9 s, r3'te 9,8 s. Sonuçlar bu el hareketlerini ölçer, bir robot sürüşünü değil.
- **Her testte 3 tekrar.** n = 3 ile ortalama ve ortanca kabadır; tek bir tekrar sonucu çok değiştirir, güven aralığı verilmedi. Static ve straight 9 Aralık'ta, lturn ve rotate360 10 Aralık'ta kaydedildi.
- **rotate360 r1 aykırı değer.** Uzun ve yavaş bir dönüş: yaklaşık 14 s, ortalama ~26 °/s ([3](#3-testler) yaklaşık 8 s istiyor). ZUPT'lu nedensel hata 19,279 m, diğer iki tekrar 0,432 ve 0,685 m. rotate360'ın ortalaması 6,799 m, ortancası 0,685 m. 9 kaydın (a)+(b) hatası da ortalamada 0,431 m, ortancada 0,171 m.
- **Eski ve yeni algoritma, düzeltmeli sonuçta istatistiksel olarak ayırt edilemiyor.** (a)+(b) ile yeni, 9 kaydın 7'sinde daha iyi, ama işaret testi (iki yönlü) p = 0,18 ve eşli farkların ortancası yalnız 0,018 m. Ortanca hata yeni 0,171 m, eski 0,132 m; rotate360 r1 hariç ortalama 0,206 / 0,173 m.
- **Yeni algoritmanın avantajı düzeltmesiz sapmada, yani ZUPT'suz hatada, ve yalnız itişli testlerde.** ZUPT'suz konum hatasında straight ve lturn'ün 6 kaydının 6'sında yeni daha iyi (ortanca yeni / eski: straight 3,449 / 4,172 m, lturn 10,011 / 18,726 m). rotate360'ta 3 kaydın 3'ünde (1,737 / 0,683 m) ve static'te 3 kaydın 2'sinde (5,420 / 3,413 m) eski daha iyi. ZUPT'lu ama durma düzeltmesiz (nedensel) hatada yeni, 9 kaydın yalnız 3'ünde daha iyi (ortanca 0,432 / 0,316 m). 3 kayıtta 3 bile işaret testinde p = 0,25'tir: bunlar eğilimdir, kanıt değil.
- **Durma düzeltmesi.** (a)+(b), nedensel hatayı iki algoritmada da 9 kaydın 8'inde küçültüyor (işaret testi p = 0,039). Büyüttüğü kayıtlar: yenide rotate360 r3 (0,432 → 0,637 m), eskide lturn r1 (0,081 → 0,187 m). Yeni algoritmada (a)+(b), (a)'dan 9 kaydın 7'sinde iyi (p = 0,18).
- **Teşhis (yalnız bilgi; varsayılanlar buna göre değiştirilmedi):** rotate360 r1'de 5–15 s arasındaki sahte yatay ivme dünya çerçevesinde yaklaşık sabit yönlüdür (ortalama 26 mg, −18°; 1 s'lik ortalamalar −49° ile +6° arasında, sensöre göre yönü ise +172°'den +19°'ye döndü) ve eğim tahmini bu sürenin %85'inde `--turn-rate` kuralıyla donmuştur (roll ve pitch yalnız üç kısa aralıkta, en çok 0,29° ve 0,35° değişti), ama kural tek başına sebep görünmüyor, çünkü `--turn-rate 0` ile hata 20,5 m, eğim tahmini olmayan eski algoritmayla 19,1 m kalıyor ve kural r2 ile r3'te de benzer oranda (%73–74) devredeyken onlarda sabit bileşen yalnız 2–4 mg.
- **Canlı değil.** Bütün sayılar PC'de yeniden hesaptır; `both` varsayılanı Pi'de çalıştırılmadı.

### Eski kayıtlar (9 Aralık 2026, ivmeölçer süzgeci ayarlanmadan): karşılaştırılamaz

Pi 4, MPU6500 uyumlu sensör, 100 Hz; `ACCEL_CONFIG2` yazılmamıştı ve geri okunmadı (sıfırlama değeri 460 Hz olmalı). PC'de varsayılan eşiklerle yeniden hesaplandı. Sabit testlerin bitişi ölçülmedi, planlanan (0, 0, 0) kullanıldı; düz testin bitişi ölçüldü. Bu satırlar yalnız iki algoritmayı aynı veri üzerinde karşılaştırmak için duruyor; yukarıdaki tabloya girmez.

| Test | Tekrar | Algoritma | Ölçülen x / y / yaw | Tahmin x / y / yaw | Konum hatası ZUPT'lu (m) | Konum hatası ZUPT'suz (m) | Yaw hatası ZUPT'lu (°) | Yaw hatası ZUPT'suz (°) |
|---|---|---|---|---|---|---|---|---|
| static | 1 | yeni | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 2.258 | -0.0 | -0.2 |
| static | 1 | eski | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 3.389 | +0.0 | -0.2 |
| static | 2 | yeni | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 4.552 | +0.0 | +0.6 |
| static | 2 | eski | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 6.589 | +0.0 | +0.6 |
| static | 3 | yeni | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 9.544 | -0.0 | -0.4 |
| static | 3 | eski | 0.00 / 0.00 / 0 | 0.00 / 0.00 / 0 | 0.000 | 2.262 | +0.0 | -0.4 |
| straight | 1 | yeni | 1.00 / 0.00 / 0 | 1.14 / 1.16 / -4 | 1.165 | 10.952 | -4.5 | -6.4 |
| straight | 1 | eski | 1.00 / 0.00 / 0 | -128.66 / 73.08 / -7 | 148.837 | 148.220 | -6.5 | -6.4 |
| **static** | ort. mutlak, n=3 | yeni | | | 0.000 | 5.451 | 0.0 | 0.4 |
| **static** | ort. mutlak, n=3 | eski | | | 0.000 | 4.080 | 0.0 | 0.4 |

Eski algoritma düz testte ancak `--acc-max 0.05` ve üstüyle durmayı görür; o zaman hata 3,715 m olur.

## 6. Sorun giderme

| Mesaj | Çözüm |
|---|---|
| `smbus yok` | `sudo apt install python3-smbus` (smbus2 bu Pi'de çöküyor) |
| `IMU açılamadı ... Permission denied` | `sudo usermod -aG i2c $USER`, çık ve yeniden bağlan |
| `IMU açılamadı ... Remote I/O error` | Kabloları ve beslemeyi kontrol et |
| `sensör ... başka bir programda açık` | Aynı IMU'yu füzyon, `live.py` ya da kalibrasyon okuyor; onu kapat |
| `No module named 'i2c_guard'` | `i2c_guard.py` Pi'ye kopyalanmamış ([1](#1-piye-kopyala-bir-kez)) |
| `UYARI: bilinmeyen sensör (WHO_AM_I ...)` | Sensör MPU6050 (0x68), MPU6500 (0x70) veya MPU9255 (0x73) değil; ivmeölçer süzgeci ayarlanmadı. Bu kaydı kullanma, sensörü sor |
| `UYARI: ACCEL_CONFIG2 yazılan 0x03, okunan ...` (veya başka bir yazmaç) | Ayar tutmadı. Testi tekrarla; yine çıkarsa kayıtları kullanma, kabloları ve sensör modelini kontrol et |
| `analyze.py`: `sensör yazmaçları kayıtta yok` | Kayıt bu değişiklikten önce yapılmış; testi yeni `live.py` ile tekrarla |
| `kalibrasyonda hareket veya titreşim var` | Dokunmadan tekrarla. Hep çıkıyorsa yine de kaydet; sensörün gürültüsü eşikten büyüktür |
| `Z ekseni ... g` | IMU ters veya eğik takılmış |
| `sensör sınırına ulaşılmış` | Daha yavaş, sarsmadan hareket ettir |
| `kayıt, IMU durmadan ... bitmiş` | Ctrl+C'den önce 3 saniye bekle |
| `veride ... ms boşluk`, `I2C okuma hatası` | Kablolar gevşek olabilir |

## 7. Dosyalar ve doğrulama

| Dosya | Görevi |
|---|---|
| `odometry.py` | Odometri hesabı (yeni ve eski algoritma, durma düzeltmesi); donanım ve ek paket gerektirmez |
| `live.py` | Pi'de sensör ayarı (geri okumalı), kalibrasyon, kayıt ve canlı sonuç |
| `recording.py` | CSV + JSON kayıt biçimi ve test listesi |
| `analyze.py` | Kayıttan yeniden hesap, grafik, hata, karşılaştırma |
| `i2c_guard.py` | Sensör başına tek okuyucu kilidi |
| `calibrate_record.py` | Pi'de altı yön + eğik kontrol pozu kaydı (Türkçe, sürdürülebilir) |
| `calibrate_faces.py` | Pozlardan ofset/ölçek, profil dosyası, bağımsız doğrulama |
| `accel_profile.py` | Profil dosyası: sensör kimliği denetimi, eksen dönüşümü |
| `lis2dw12.py`, `raw_recording.py`, `record_sensors.py` | LIS2DW12 sürücüsü, ham kayıt biçimi, MPU + LIS ortak kaydı |
| `compare_sensors.py` | PC'de çevrimdışı MPU–LIS karşılaştırması (numpy, matplotlib) |
| `sim_sensors.py` | Testler ve prova için benzetilmiş iki sensör |
| `simulate.py` | Sentetik kayıt üretir; hareket sırasında eğim değişimi, başlangıç eğimi, duruşta sallantı (`shake`) ve gyro'nun görmediği eğim (`tilt_rates=False`) de verilebilir |
| `test_*.py` | Otomatik testler (122 test) |

Donanımsız denemek için:

```powershell
python simulate.py
python analyze.py data/synthetic/*.csv
python -m unittest
```

## 8. Değişenler (9 Aralık 2026)

**Sorun:** 9 Aralık düz itiş kaydında IMU itiş sırasında 2,6° eğildi (ax −0,043 g, ay +0,015 g değişti). Eski algoritma yalnız yaw hesapladığı için bu, sabit 0,046 g ivme gibi görüldü: konum hatası ZUPT'lu 148,8 m. Durma algılaması da hiç çalışmadı, çünkü ortalama ax ve ay kalibrasyondan 0,03 g'den fazla uzaklaşmıştı. Gyro bu eğimi görmüş: x ve y gyro'su 2,37° ve 1,1° gösterdi, ivmeölçer 2,36° ve 0,79°.

**Yapılanlar:**

- Yeni algoritma: üç gyro ekseninden roll, pitch, yaw (kuaterniyon). Yerçekimi dünya çerçevesinde çıkarılır. Başlangıç tanım gereği düzdür: kalibrasyondaki okuma eksi Z'de 1 g, ivmeölçer sapması sayılır (eski algoritmanın da varsayımı). Sensör tek konumda dururken eğim ile sapma birbirinden ayrılamaz; kayıtlardaki sensör dururken Z'de 1,057 g okuyor, yani onlarca mg sapma gerçekten var.
- Eğim ivmeölçerle düzeltilir: **dururken** yerçekimi vektörüne göre; **hareket hâlinde** yalnız ivme 1 g'ye ve beklenen yerçekimi yönüne 0,01 g'den yakın ve gyro 2 °/s'den sakinken, yavaşça (0,2 1/s).
- Dönüşte (pencere ortalaması 10 °/s'nin üstünde) eğim tutulur. Tutulmazsa, kalibrasyonda 1° eğik bir IMU ile sentetik 360° dönüşün hatası 0,28 m yerine 3,73 m çıktı; tutunca 0,37 m.
- Durma kararı eğimden etkilenmez: pencerede ivme ve gyro titreşimi, \|\|a\| − 1 g\|, ortalama gyro hızının kalibrasyondan farkı. Ek olarak ortalama ivmenin dünya çerçevesindeki yatay kısmı 0,03 g'nin altında olmalı. Yalnız \|a\| ile, titreşimsiz bir itiş durma sanıldı (sentetik, 2,5 s'de 1 m: 1,076 m hata; yatay koşulla 0,035 m). Gyro'nun görmediği bir eğim bu koşulu bozarsa, diğer koşullar 1 s sağlanınca yine durma sayılır.
- Dururken gyro sapması (x, y, z) ve eğim yeniden tahmin edilir; tutum (yaw dahil) sabit tutulur.
- Eski algoritma `--algorithm yaw` ile seçilir. Sonuçları 8 Aralık koduyla birebir aynı (otomatik test ve dört gerçek kaydın canlı sonucu).

**Sentetik karşılaştırma** (varsayılan `Errors`, 20 tohum, ortalama konum hatası m; eski ZUPT'lu / yeni ZUPT'lu): düz 0,069 / 0,070; lturn 0,130 / 0,129; rotate360 0,277 / 0,280; itişte 3° pitch 4,55 / 0,071; itişte 3° roll 4,86 / 0,068; ilk itişte 2° roll ve −2° pitch ile lturn 23,8 / 0,129. Kalibrasyonda 1° eğik IMU: lturn 0,130 / 0,151, rotate360 0,277 / 0,370 (yeni biraz kötü).

**Gerçek kayıtlar** (PC'de yeniden hesap, bkz. [5](#5-sonuç-tablosu)): Düz testte hata 148,8 m'den 1,17 m'ye indi, ama 1,17 m hâlâ büyük. Hatanın çoğu yanlamasına (y 1,16 m). İtişin en sarsıntılı 0,5 saniyesinde (\|gz\| 114 °/s'ye, az 1,8 g'ye çıktı) ~0,5 m/s yan hız birikiyor; eski algoritmada da aynı anda var. Titreşim yüzünden durma ancak 5,8 s'de algılanıyor. Sabit testlerde ZUPT'lu hata ikisinde de 0. ZUPT'suzda yeni ikisinde iyi, birinde kötü (ortalama 5,45 m, eski 4,08 m). Tek bir düz kayıt var; yeni algoritmanın genel olarak daha iyi olduğu henüz gösterilmedi.

**Bilinen sınırlar:**

- Kalibrasyonda eğik duran bir IMU veya eğimli zemin, dönüşlerde eski algoritmadan biraz fazla hata verir (yukarıdaki 1° satırı).
- Titreşimsiz ve dönmeden, 1,5 saniyeden (`tilt_wait` + pencere) uzun süren düzgün bir ivme eğim sanılır. El ile itişte titreşim çok büyük (0,17–0,35 g), bu yüzden beklenmez.
- İvmeölçer süzgeci (aşağıda) artık ayarlanıyor; donanımda henüz denenmedi.

**Sensör ayarı (ikinci değişiklik, 9 Aralık 2026):**

- Sensör MPU6500 (`WHO_AM_I` 0x70). Önceki `live.py` yalnız `CONFIG` (0x1A) yazıyordu. MPU6500'de bu yalnız gyro süzgecini ayarlar (41 Hz). İvmeölçer süzgeci ayrı bir yazmaçtadır: `ACCEL_CONFIG2` (0x1D). Sıfırlama değeri 0x00, yani 460 Hz. 100 Hz okumada 50 Hz'in üstündeki titreşim düşük frekansa katlanır (*aliasing*). İtişteki büyük ivme saçılması (0,17–0,35 g) ve 0,5 m/s yan hız bununla ilgili olabilir; doğrulanmadı.
- `live.py` artık önce `WHO_AM_I`'yı okuyor. Sensör MPU6500 (0x70) veya MPU9255 (0x73) ise `ACCEL_CONFIG2 = 0x03` yazıyor: bit 3 `ACCEL_FCHOICE_B` = 0 (süzgeç açık), bit 2:0 `A_DLPF_CFG` = 3 (41 Hz, 11,8 ms gecikme, 1 kHz), bit 7:4 ayrılmış = 0. MPU6050'de (0x68) 0x1D hiç yazılmaz; orada `CONFIG` iki sensörün süzgecini birlikte ayarlar (MPU6050 belgesine göre; bu kez ayrıca kontrol edilmedi). Bilinmeyen bir sensörde de yazılmaz ve uyarı verilir.
- Yazdıktan sonra 0x1A, 0x1B, 0x1C ve 0x1D geri okunur. Okunan değerler, `WHO_AM_I` ve ondan çıkan sensör adı kaydın `.json` dosyasına yazılır. Önceden ad her zaman "MPU6050" yazılıyordu, bu da yanlıştı.
- Kaynaklar (kodda `live.py` başında): MPU-6500 Product Specification PS-MPU-6500A-01 rev 1.3, bölüm 5.1, s. 27 (0x1D'de `ACCEL_FCHOICE_B` ve `A_DLPFCFG[2:0]`; `A_DLPFCFG` = 1 → 184 Hz). Bit konumları ve bant genişliği tablosu: MPU-9255 Register Map RM-000008 rev 1.0, bölüm 4.8, s. 14–15 (aynı yazmaç). MPU6500'ün kendi yazmaç belgesi (RM-MPU-6500A-00 rev 2.1) 9 Aralık'ta TDK sunucu hataları yüzünden indirilemedi; değerler onunla ayrıca karşılaştırılmadı.

`../imu_odom.py` başlangıç kodudur, kullanılmıyor. Ondan farkı: durma kararı, güncellenen bias yerine kalibrasyona göre verilir. Eski hâli, çok yavaş başlayan sentetik 100°'lik bir dönüşü hiç görmüyordu (0°).

## 9. Durma düzeltmesi (9 Aralık 2026)

**Sorun:** Elle itişten sonra yeni algoritma, araç durduktan sonra da bir süre hız biriktiriyor. Bitişi ölçülmüş dört akşam kaydında (yeni algoritma), hız 0,35 m/s'nin altına indikten sonra durma 1,9–2,0 s sonra onaylanıyor. O arada hız 0,02–0,36 m/s ve konum 0,11–0,47 m kayıyor. Bunun ne kadarının aracın gerçekten hâlâ yürümesi olduğu kayıttan anlaşılamaz. Onaydan sonraki 2 s'de eğim tahmini 0,25–0,69° sıçrıyor (roll ve pitch birlikte). Yani tahmin, duruşta gerçek eğimin gerisinde. Bu kadar eğim hatası 0,004–0,012 g'lik sahte yatay ivme verir.

**Kayıtların gösterdiği, beklenenden farklı olan:** Gecikmenin sebebi yatay ivme koşulu ve 1 saniyelik bekleme (`--tilt-wait`) **değil**. Dört kayıtta da durma, ilk düşük titreşimli pencerede onaylandı. Yatay koşul o anda zaten sağlanıyordu, 1 saniyelik yedek hiç kullanılmadı. Gecikme, itişten sonraki sönümlü yaw salınımından geliyor (straight r3'te gz ±10–25 °/s, yaklaşık 1 s periyot, 6,6 s'ye kadar). Bu sırada pencerede titreşim büyük, program aracı hareket ediyor sayıyor. Salınım sırasında pencerenin ortalama dönüş hızı 10 °/s'yi aştığı için eğim tutuluyor (`--turn-rate`); eğim gecikmesi büyük olasılıkla buradan. `--turn-rate 0` ile onay anındaki hız dört kaydın üçünde 0,13–0,29'dan 0,05–0,08 m/s'ye düştü. Bitiş hataları karışık değişti: 0,033 / 0,358 / 0,159 / 0,224 yerine 0,105 / 0,047 / 0,120 / 0,203 m. Bu ayar değiştirilmedi: tek test türü var ve tutma, dönüşler için konmuştu (bkz. [8](#8-değişenler-9-aralık-2026)).

**Yapılanlar:** Durma onaylanınca konum geriye dönük düzeltilir. Hız zaten sıfırlanıyor; geçmiş durumlar yalnız bu iş için tutulur. Düzeltme canlı ekranda bir sıçrama olarak görünür. Düzeltmesiz (nedensel) konum her zaman ayrıca hesaplanır ve kaydedilir.

- **(a) `rewind`, geri sarma:** Konum, sessiz aralığın başındaki değerine döner. Sessiz aralık, onayla biten kesintisiz düşük titreşimli pencereler dizisidir: titreşim `--acc-std` ve `--gyro-std` altında. Başı, bunlardan ilkinin ilk örneğidir. Gerekçe: durma kararı pencerenin tamamı hakkındadır, yalnız son örneği hakkında değil. Son durma anından öteye gidilmez. Bu kayıtlarda sessiz aralık hep onaydan 0,5 s (bir pencere) önce başladı; (a) yalnız bu kadarını geri alabildi. Pencere standart sapması ortalama aldığı için aralık, titreşimin son ~0,1–0,2 s'sine taşabilir.
- **(b) `debias`, sabit ivme:** Son durmadan onaya kadarki hareket boyunca sabit bir yatay artık ivme (dünya çerçevesinde) varsayılır ve son hızı sıfırlayacak kadarı çıkarılır. Konum −v·T/2 kadar düzelir (v: onaydaki hız, T: hareket süresi). Hata hareketin sonlarında birikmişse fazla düzeltir. Örneğin eğim gecikmesi itişin ortasında başlıyor; 204436'da konum 0,11 m kötüleşti. Dönüşte sensör çerçevesindeki bir sapma dünya çerçevesinde sabit kalmaz. 9 Aralık'ta dönüş kaydı yoktu; 10 Aralık dönüş kayıtlarındaki sonuç için bkz. [5](#5-sonuç-tablosu).
- **(a)+(b) `both`:** (a), ardından hareketin başından sessiz aralığın başına kadar (b).
- **Varsayılan `both` (10 Aralık 2026'dan beri; önce `rewind`).** 9 Aralık'ta dört düz kayıtla `rewind` seçilmişti: ek varsayım yapmıyordu ve ortalaması (a)+(b) ile aynıydı (0,123 / 0,122 m). 12 kayıttan sonra kullanıcı kararıyla `both` oldu. Bitişi ölçülmüş 9 kayıtta (yeni algoritma) (a)+(b), (a)'dan 7 kayıtta, nedensel sonuçtan 8 kayıtta iyi; ortanca 0,171 m, (a) 0,352 m, nedensel 0,432 m (bkz. [5](#5-sonuç-tablosu)). (b)'nin sabit ivme varsayımı yine doğrulanmadı; dönüşlü 6 kaydın 5'inde de (a)'dan iyi olması bir gözlemdir, açıklaması değil. `--stop-correction off` önceki, nedensel davranıştır; `rewind` seçilebilir.

**Sentetik** (20 tohum, varsayılan `Errors`, ortalama konum hatası m; nedensel / (a) / (b) / (a)+(b)): düz 0,070 / 0,050 / 0,029 / 0,029; lturn 0,129 / 0,093 / 0,045 / 0,042; rotate360 0,280 / 0,252 / 0,189 / 0,163. Titreşimsiz, 4 s'lik yavaş itişte hepsi başarısız: 0,986 / 1,000 / 1,002 / 1,000. Program yavaş hareketi durma sanıyor; düzeltme bunu biraz kötüleştiriyor. Test senaryosu: gyro'nun görmediği 0,4° eğimli 1 m itiş, ardından 1,5 s sallantı. Yalnız titreşimle, 20 tohumda gecikme 0,36–0,38° ve hatalar 0,382 / 0,281 / 0,108 / 0,091. Sentetik hata modeli (sapma kayması) (b)'nin varsayımına uyuyor; bu yüzden sentetik veri (b)'yi gerçek kayıtlardan daha iyi gösteriyor.

**Bilinen sınırlar:** Eşikler değişmedi. Sallantı sırasında biriken kaymayı (salınım 1–1,5 s) yalnız (b) hedefliyor, o da sabit ivme varsayımıyla. Dönüş testleriyle (lturn, rotate360) karşılaştırma 10 Aralık'ta tekrarlandı, bkz. [5](#5-sonuç-tablosu).
