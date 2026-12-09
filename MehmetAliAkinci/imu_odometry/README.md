# IMU ile 2B odometri testleri

IMU'nun (MPU6050 ya da MPU6500 uyumlu; kayıtlardaki sensör `who_am_i` = 0x70, yani MPU6500) tek başına konumu ne kadar doğru hesapladığını ölçer.

İki algoritma var:

- **Yeni (`tilt`, varsayılan):** üç gyro ekseninden roll, pitch ve yaw (tamamlayıcı süzgeç, *complementary filter*). Yerçekimi dünya çerçevesinde çıkarılır, ivmenin iki kez integrali alınır, durma anında hız sıfırlanır (ZUPT, *zero-velocity update*).
- **Eski (`yaw`):** 8 Aralık'taki algoritma, karşılaştırma için değiştirilmeden duruyor. Yalnız z gyro'sundan yaw; kalibrasyondaki ivme sensör çerçevesinde çıkarılır. IMU kalibrasyondaki eğimini koruduğu sürece doğrudur.

> **Durum (9 Aralık 2026): Yeni algoritma ve yeni sensör ayarı Pi'de çalıştırılmadı, donanımda test edilmedi.** Yazılım sentetik veriyle ve taklit (sahte) sensörle denendi.
>
> **Bu değişiklikten önce yapılan kayıtlar yeni kayıtlarla karşılaştırılamaz. 12 testin hepsi yeniden kaydedilmeli**, 9 Aralık'ta kaydedilen static 1–3 ve straight 1 de. Sebep: `live.py` artık MPU6500'ün ivmeölçer süzgecini (`ACCEL_CONFIG2`, 0x1D) 41 Hz'e ayarlıyor. Önceki kayıtlarda bu yazmaç sıfırlama değerindeydi (460 Hz) ve titreşim 100 Hz örneklemeyle karışıyordu (bkz. [8](#8-değişenler-9-aralık-2026)).

## 1. Pi'ye kopyala (bir kez)

PC'de, PowerShell:

```powershell
cd $HOME\FORGE-ee493\MehmetAliAkinci\imu_odometry
ssh -i $HOME\.ssh\raptor_logger raptor@100.67.246.121 "mkdir -p raptor/imu_odometry"
scp -i $HOME\.ssh\raptor_logger odometry.py recording.py live.py raptor@100.67.246.121:raptor/imu_odometry/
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

Her kayıt için yeni ve eski algoritmanın ZUPT'lu ve ZUPT'suz sonucunu (dört sütun) ve uyarıları yazar, CSV'nin yanına bir grafik (PNG: x-y yolu, hız, yaw, eğim değişimi, durma bayrağı) koyar. Grafik yeni algoritmayı gösterir; eski algoritmanın hatası başlıktadır. En sonda aşağıdaki tablonun satırlarını basar; kopyalayıp yapıştırabilirsin. Yalnız birini hesaplamak için `--algorithm tilt` veya `--algorithm yaw`.

- **ZUPT'suz**da durma kararı hiçbir şeyi değiştirmez. Eski algoritmada bu düz integraldir. Yenide ivmeölçerin eğimi düzeltmesi (`--tilt-gain`) yine çalışır.
- Sensör yazmaçlarını içermeyen (bu değişiklikten önceki) kayıtlar için `UYARI: sensör yazmaçları kayıtta yok ... karşılaştırılamaz` yazar. Kayıtlar farklı sensör ayarlarıyla yapılmışsa en sonda hangi kaydın hangi ayarla yapıldığını listeler.
- **a testinde** ZUPT'lu hata sıfıra yakın çıkmalı, çünkü program durduğunu bilir. Sensörün gerçek sürüklenmesi **eski** algoritmanın ZUPT'suz sütunudur. Yeninin ZUPT'suz sütunu `--tilt-gain`e bağlıdır (0 / 0,2 / 1,0 ile static 3: 44,9 / 9,5 / 2,1 m); sensörü ölçmez.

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

Konumlar metre, yaw derece. Tahmin sütunu ZUPT'lu sonuçtur. Algoritma: yeni (`tilt`) veya eski (`yaw`). Yalnız yeni `live.py` ile (sensör yazmaçları kayıtlı, `--accel-dlpf` hepsinde aynı) yapılan kayıtları gir.

| Test | Tekrar | Algoritma | Ölçülen x / y / yaw | Tahmin x / y / yaw | Konum hatası ZUPT'lu (m) | Konum hatası ZUPT'suz (m) | Yaw hatası ZUPT'lu (°) | Yaw hatası ZUPT'suz (°) |
|---|---|---|---|---|---|---|---|---|
| static | 1 | | | | | | | |
| static | 2 | | | | | | | |
| static | 3 | | | | | | | |
| straight | 1 | | | | | | | |
| straight | 2 | | | | | | | |
| straight | 3 | | | | | | | |
| lturn | 1 | | | | | | | |
| lturn | 2 | | | | | | | |
| lturn | 3 | | | | | | | |
| rotate360 | 1 | | | | | | | |
| rotate360 | 2 | | | | | | | |
| rotate360 | 3 | | | | | | | |
| **static** | ort. mutlak | | | | | | | |
| **straight** | ort. mutlak | | | | | | | |
| **lturn** | ort. mutlak | | | | | | | |
| **rotate360** | ort. mutlak | | | | | | | |

Test tarihi: ______  Yer / zemin: ______  `--accel-dlpf`: ______  Kullanılan eşikler: ______

`data/` Git'e girmez; kayıtları ekip Drive'ına yükle.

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
| `odometry.py` | Odometri hesabı (yeni ve eski algoritma); donanım ve ek paket gerektirmez |
| `live.py` | Pi'de sensör ayarı (geri okumalı), kalibrasyon, kayıt ve canlı sonuç |
| `recording.py` | CSV + JSON kayıt biçimi ve test listesi |
| `analyze.py` | Kayıttan yeniden hesap, grafik, hata, karşılaştırma |
| `simulate.py` | Sentetik kayıt üretir; hareket sırasında eğim değişimi ve başlangıç eğimi de verilebilir |
| `test_imu_odometry.py` | Otomatik testler (36 test) |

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
