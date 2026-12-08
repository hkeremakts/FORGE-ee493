# IMU ile 2B odometri testleri

MPU6050'nin tek başına konumu ne kadar doğru hesapladığını ölçer. Yöntem: gyro'dan yaw, ivmenin iki kez integrali ve durma anında hızı sıfırlama (ZUPT, *zero-velocity update*).

> **Durum (8 Aralık 2026): Donanımda hiçbir şey test edilmedi.** Yazılım yalnız sentetik veri ve taklit (sahte) sensörle denendi.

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

`0x68` yazmalı. Yazmazsa [Sorun giderme](#6-sorun-giderme).

## 2. Hazırlık

- IMU'yu araca sıkıca bağla: düz, yüzü yukarı, X ekseni ileri.
- Pi açıldıktan sonra yaklaşık 5 dakika bekle; sensör ısınırken değerleri kayar.
- Zemine bir başlangıç noktası ve iki çizgi bantla: **x ileri, y sola**.
- Aracı, **IMU başlangıç noktasının tam üstünde** ve oku x yönünde olacak şekilde koy. Bitişte de IMU'nun yerini ölç, aracın köşesini değil.
- Komutları dizüstünden SSH ile ver; araca dokunma.

**Hareket kuralları**

- 1 m'yi tek seferde, **yaklaşık 2–2,5 saniyede** it. Yavaş itersen program aracı duruyor sanır: sentetik veride, titreşimsiz 1 m itişin hatası 2,5 saniyede ortalama 4 cm, 4 saniyede 92 cm çıktı.
- 360° dönüşü yaklaşık 8 saniyede yap. Sensör saniyede 250°'den hızlısını ölçemez.
- Zemin düz olsun; aracı kaldırma, eğme.

## 3. Testler

Her komut aynı sırayla ilerler:

1. Komutu ver. **5 saniye dokunma** (kalibrasyon).
2. `BAŞLA` yazınca 2 saniye bekle, sonra hareketi yap.
3. Hareket bitince **3 saniye bekle**, sonra **Ctrl+C** (a testi kendiliğinden biter).
4. Ölçtüğün x, y (metre) ve yaw (derece) değerlerini yaz. Sola dönüş artıdır. Enter, köşeli parantezdeki planlanan değeri kullanır ve "ölçülmedi" diye işaretler.

Komutlar Pi'de, `~/raptor/imu_odometry` içinde. Sondaki sayı tekrar numarasıdır. Bozulan bir denemeyi aynı numarayla tekrarla; eski dosyanın üstüne yazılmaz, onu kendin sil.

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

Her kayıt için ZUPT'lu ve ZUPT'suz sonucu ve uyarıları yazar, CSV'nin yanına bir grafik (PNG: x-y yolu, hız, yaw, durma bayrağı) koyar. En sonda aşağıdaki tablonun satırlarını basar; kopyalayıp yapıştırabilirsin.

- **ZUPT'suz** düz integraldir; durma anında hiçbir düzeltme yapmaz.
- **a testinde** ZUPT'lu hata sıfıra yakın çıkmalı, çünkü program durduğunu bilir. Sensörün gerçek sürüklenmesi ZUPT'suz sütundur.

**Eşikleri değiştirmek:** aynı kayıt yeni eşiklerle yeniden hesaplanır, testi tekrarlamak gerekmez.

```powershell
python analyze.py data/*.csv --acc-std 0.012 --gyro-std 0.5
```

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `--acc-std` | 0.008 g | Durma sayılacak en büyük ivme titreşimi |
| `--gyro-std` | 0.3 °/s | Durma sayılacak en büyük dönüş titreşimi |
| `--acc-max` | 0.03 g | Ortalama ivmenin kalibrasyondan en büyük farkı |
| `--gyro-max` | 1.0 °/s | Ortalama dönüş hızının kalibrasyondan en büyük farkı |
| `--window` | 50 | Karar penceresi, örnek (50 = 0,5 s) |
| `--bias-gain` | 0.02 | Dururken sapmayı (bias) güncelleme hızı |

Dururken bayrak `moving` ise `--acc-std` veya `--gyro-std` büyüt; hareket ederken `still` ise küçült. Seçtiğin değerleri **12 kaydın hepsine** uygula, sonra `odometry.py` içindeki `Params`'a yaz ve Pi'ye yeniden kopyala.

Gerçek bitiş konumu yanlış girildiyse: `python analyze.py data/<dosya>.csv --truth 0.98 0.02 0` (kalıcı olması için `.json` dosyasını düzelt).

## 5. Sonuç tablosu

Konumlar metre, yaw derece. Tahmin sütunu ZUPT'lu sonuçtur.

| Test | Tekrar | Ölçülen x / y / yaw | Tahmin x / y / yaw | Konum hatası ZUPT'lu (m) | Konum hatası ZUPT'suz (m) | Yaw hatası ZUPT'lu (°) | Yaw hatası ZUPT'suz (°) |
|---|---|---|---|---|---|---|---|
| static | 1 | | | | | | |
| static | 2 | | | | | | |
| static | 3 | | | | | | |
| straight | 1 | | | | | | |
| straight | 2 | | | | | | |
| straight | 3 | | | | | | |
| lturn | 1 | | | | | | |
| lturn | 2 | | | | | | |
| lturn | 3 | | | | | | |
| rotate360 | 1 | | | | | | |
| rotate360 | 2 | | | | | | |
| rotate360 | 3 | | | | | | |
| **static** | ort. mutlak | | | | | | |
| **straight** | ort. mutlak | | | | | | |
| **lturn** | ort. mutlak | | | | | | |
| **rotate360** | ort. mutlak | | | | | | |

Test tarihi: ______  Yer / zemin: ______  Kullanılan eşikler: ______

`data/` Git'e girmez; kayıtları ekip Drive'ına yükle.

## 6. Sorun giderme

| Mesaj | Çözüm |
|---|---|
| `smbus yok` | `sudo apt install python3-smbus` (smbus2 bu Pi'de çöküyor) |
| `MPU6050 açılamadı ... Permission denied` | `sudo usermod -aG i2c $USER`, çık ve yeniden bağlan |
| `MPU6050 açılamadı ... Remote I/O error` | Kabloları ve beslemeyi kontrol et |
| `kalibrasyonda hareket veya titreşim var` | Dokunmadan tekrarla. Hep çıkıyorsa yine de kaydet; sensörün gürültüsü eşikten büyüktür |
| `Z ekseni ... g` | IMU ters veya eğik takılmış |
| `sensör sınırına ulaşılmış` | Daha yavaş, sarsmadan hareket ettir |
| `kayıt, IMU durmadan ... bitmiş` | Ctrl+C'den önce 3 saniye bekle |
| `veride ... ms boşluk`, `I2C okuma hatası` | Kablolar gevşek olabilir |

## 7. Dosyalar ve doğrulama

| Dosya | Görevi |
|---|---|
| `odometry.py` | Odometri hesabı; donanım ve ek paket gerektirmez |
| `live.py` | Pi'de kalibrasyon, kayıt ve canlı sonuç |
| `recording.py` | CSV + JSON kayıt biçimi ve test listesi |
| `analyze.py` | Kayıttan yeniden hesap, grafik, hata, karşılaştırma |
| `simulate.py` | Sentetik kayıt üretir |
| `test_imu_odometry.py` | Otomatik testler |

Donanımsız denemek için:

```powershell
python simulate.py
python analyze.py data/synthetic/*.csv
python -m unittest
```

`../imu_odom.py` başlangıç kodudur, kullanılmıyor. Ondan farkı: durma kararı, güncellenen bias yerine kalibrasyona göre verilir. Eski hâli, çok yavaş başlayan sentetik 100°'lik bir dönüşü hiç görmüyordu (0°).
