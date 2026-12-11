# Devam notu: MPU6500 kalibrasyonu ve LIS2DW12 karşılaştırması

Güncelleme: 11 Aralık 2026. Donanıma dokunulmadı, Pi'ye dağıtım yapılmadı. Aşağıdaki her şey benzetimle sınandı.

## Bitti

- Codex'in başlangıç kalibrasyonu kontrolü incelendi ve ayrı commit edildi (0054b7f).
- Altı yön + eğik kontrol pozu kaydı, kalite denetimi, sürdürme, profil dosyası, bağımsız doğrulama.
- Aynı sensörü iki programın açmasını engelleyen kilit.
- LIS2DW12 sürücüsü, MPU + LIS ortak ham kaydı, çevrimdışı karşılaştırma.
- Füzyonda açık profil seçimi (`-ImuProfile`; yalnız deneysel `strapdown` kullanır, varsayılan `tilt`).
- Testler: imu_odometry 122, fusion 116, tools 7.

## Yapılmadı

- Pi'de hiçbir şey çalıştırılmadı (Python 3.14, gerçek I²C, SSH terminali, kilit dosyası).
- Gerçek altı yön kalibrasyonu ve eğik pozlarla doğrulama alınmadı.
- MPU6500'ün fabrika ofset yazmaçları (parçayı tanımak için) gerçek sensörden okunmadı. Hepsi sıfır gelirse profil füzyonda reddedilir; kalibrasyon yine yapılır.
- LIS2DW12 kartının modeli, pinleri ve beslemesi bilinmiyor: fotoğraf gerekli.
- Kaldırma/eğim ve dönüş hataları çözülmedi.

## Sıradaki kesin komut

Önce `imu_odometry/AKSAM_REHBERI.md` bölüm 1–2 (füzyonu durdur, dosyaları kopyala), sonra Pi'de:

```bash
cd ~/raptor/imu_odometry && python3 calibrate_record.py --sensor-id MPU-A
```
