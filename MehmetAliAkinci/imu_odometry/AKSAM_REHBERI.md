# Akşam rehberi: MPU6500 altı yön kalibrasyonu

Yaklaşık 15 dakika. **LIS2DW12 gerekmez**; o ayrı bölümde (6) ve bu akışı engellemez.

> Programlar yalnız benzetimle sınandı. Pi'de ve gerçek sensörle ilk kez bu akşam çalışacak. Beklenmeyen bir metin çıkarsa olduğu gibi kaydet.

## 1. Ön koşullar

- Pi açık, Tailscale bağlı, MPU6500 bağlı. Sensör en az 5 dakikadır açık (ısınırken değerleri kayar).
- Füzyon ve `live.py` kapalı: aynı sensörü iki program okuyamaz. PC'de: `..\fusion\fusion_live.ps1 -Stop`. Program yine de başka bir okuyucu bulursa adını yazıp durur.
- Sensörün altı yöne de çevrilip **bırakılabilmesi**: düz bir masa ve dik duran sağlam bir yüzey (kutu, takoz). Kablolar sensörü çekmesin.
- Kart üzerindeki X, Y, Z okları görünmüyorsa sorun değil: program o anda hangi eksenin yukarı baktığını söyler.

## 2. Dosyaları Pi'ye kopyala (PC, PowerShell)

```powershell
cd $HOME\FORGE-ee493\MehmetAliAkinci\imu_odometry
ssh -i $HOME\.ssh\raptor_logger raptor@100.67.246.121 "mkdir -p raptor/imu_odometry"
scp -i $HOME\.ssh\raptor_logger odometry.py recording.py live.py i2c_guard.py accel_profile.py lis2dw12.py raw_recording.py calibrate_faces.py calibrate_record.py record_sensors.py raptor@100.67.246.121:raptor/imu_odometry/
```

İstersen önce PC'de donanımsız prova: `python calibrate_record.py --sensor-id DENEME --synthetic` (her soruda ENTER; çıktı `data/calibration/DENEME_...`, içinde "synthetic": true).

## 3. Kalibrasyon (Pi)

```powershell
ssh -t -i $HOME\.ssh\raptor_logger raptor@100.67.246.121
```

```bash
cd ~/raptor/imu_odometry
python3 calibrate_record.py --sensor-id MPU-A
```

`MPU-A` bu karta verdiğin addır; karta da yaz. Başka kart takarsan başka ad kullan.

| Sıra | Poz | Nasıl |
|---|---|---|
| 1–2 | +X, −X yukarı | X oku tavana, sonra yere baksın |
| 3–4 | +Y, −Y yukarı | Y oku tavana, sonra yere |
| 5–6 | +Z, −Z yukarı | düz duruş, sonra baş aşağı |
| 7–10 | eğik kontrol pozları | 30–45° eğik: bir yana, öbür yana, öne, iki eksende birden |

Her pozda: yerleştir → ENTER → elini çek. Program 2–30 s sakinleşmeyi bekler, 5 s kaydeder, `KABUL` ya da `REDDEDİLDİ: sebep` yazar. Reddedilen poz yeniden istenir. `a` pozu atlar, `q` kaydedip çıkar.

- Altı yönde 5°'ye kadar eğrilik sorun değil, hesap bunu düzeltir.
- Eğik pozlarda açıyı ölçme; yalnız sabit dursun. Bu pozlar hesaba **girmez**, sonucu sınar.
- Yarım kaldıysa (kopan SSH, kapanan Pi): `python3 calibrate_record.py --resume data/calibration/MPU-A_TARİH`
- Tek pozu yenilemek için: aynı komuta `--redo=-x` ekle.

## 4. Başarı ölçütleri

| Ölçüt | Sınır |
|---|---|
| Altı yön | 6/6 KABUL |
| Örnek sayısı / en uzun boşluk | en az 400 / en çok 50 ms |
| Pozdaki ivme std / jiroskop std | en çok 8 mg / 0,3 °/s |
| Doygun örnek | 0 |
| Eğik kontrol pozu | en az 3, `Bağımsız doğrulama GEÇTİ` |

`GEÇTİ`: eğik pozlarda ivme büyüklüğü 1 g'den en çok 10 mg ayrı. 10 mg bir **varsayımdır**, proje isterinden gelmez. `KALDI` çıkarsa profili kullanma; kabloyu ve sabitliği kontrol edip yeni oturum al.

**Bu neyi kanıtlamaz:** Konum hatasının düzeldiğini kanıtlamaz. Jiroskop ile ivmeölçer eksenleri arasındaki açıyı ölçmez; kaldırma ve dönüş hataları açık kalır.

## 5. Sonuçları PC'ye al

```powershell
scp -r -i $HOME\.ssh\raptor_logger raptor@100.67.246.121:raptor/imu_odometry/data/calibration data/
python calibrate_faces.py --poses data/calibration/MPU-A_TARİH --profile profiles/MPU-A_20261211.json
```

Kayıt yerleri: Pi'de `~/raptor/imu_odometry/data/calibration/MPU-A_TARİH/`, PC'de `imu_odometry/data/calibration/` (Git'e girmez). Klasörde her deneme için ham `mpu.csv`, ilerleme için `calibration.json`, sonuç için `profile_mpu.json` var. İkinci komut profili ham kayıttan yeniden hesaplar; küçük olan bu dosya Git'e eklenebilir.

Daha güçlü doğrulama, başka bir gün: Pi'de `python3 calibrate_record.py --sensor-id MPU-A --only-checks`, sonra PC'de `python calibrate_faces.py --poses data/calibration/MPU-A_kontrol_TARİH --verify profiles/MPU-A_20261211.json`.

Profil hiçbir yerde kendiliğinden kullanılmaz. Denemek istersen, varsayılanı değiştirmeden:

```powershell
..\fusion\fusion_live.ps1 -ImuProfile "$PWD\profiles\MPU-A_20261211.json" -Set 'imu.algorithm=strapdown'
```

Varsayılan `tilt` profili kullanmaz; `strapdown` deneyseldir ve eski kayıtlarda `tilt`'ten kötüydü. Başka bir sensör takılıysa IMU bağlantısı "bu sensöre ait değil" diyerek açılmaz.

## 6. LIS2DW12 (yalnız kablolama kesinleşince)

Önce [LIS2DW12.md](LIS2DW12.md) bölüm 1: kartın fotoğrafı ya da modeli olmadan bağlama. Sonra Pi'de:

```bash
python3 record_sensors.py check
python3 record_sensors.py record sabit --seconds 60 --mpu-id MPU-A --lis-id LIS-A --lis-axes=+x,+y,+z
python3 record_sensors.py record titresim --seconds 60 --mpu-id MPU-A --lis-id LIS-A --lis-axes=+x,+y,+z
```

`check` satırında `LIS: LIS2DW12 (WHO_AM_I 0x44)`, yaklaşık 200 Hz ve |a| ≈ 1 g beklenir. Adres 0x18 çıkarsa komutlara `--lis-address 0x18` ekle. `--lis-axes` için LIS2DW12.md bölüm 2.

PC'de:

```powershell
scp -r -i $HOME\.ssh\raptor_logger raptor@100.67.246.121:raptor/imu_odometry/data/raw data/
python compare_sensors.py data/raw/titresim_TARİH --mpu-profile profiles/MPU-A_20261211.json
```

Rapor: `data/raw/titresim_TARİH/karsilastirma/rapor.md`.
