# Devam notu — MPU kalibrasyonu ve LIS2DW12 karşılaştırması

Güncelleme: 2026-12-11. Donanıma dokunulmadı; aşağıdaki her şey benzetimle sınandı.

**Bitti**
- Codex'in başlangıç kalibrasyonu kontrolü incelendi, ayrı commit (0054b7f).
- Sensör kilidi (`imu_odometry/i2c_guard.py`), MPU ham sayım okuması.
- LIS2DW12 sürücüsü, ortak ham kayıt katmanı, altı yön kalibrasyon akışı, profil dosyası.
- Füzyonda açık profil seçimi (`--imu-profile`, yalnız deneysel strapdown kullanır).

**Sırada**
- `record_sensors.py` (bağlantı kontrolü + ortak kayıt), `compare_sensors.py` (çevrimdışı karşılaştırma) ve testleri.
- `AKSAM_REHBERI.md`, `LIS2DW12.md`, README'ler, İngilizce LOG kaydı, commit/push.

**Sıradaki komut**
`python -m unittest discover -s imu_odometry -p "test_*.py"`
