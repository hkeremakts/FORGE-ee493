# UWB + IMU füzyon çalışma alanı

> **Durum (10 Aralık 2026):** Ortak zaman tabanı, oturum kaydı, donanımsız replay, IMU-only (mevcut `imu_odometry`), gevşek bağlı EKF füzyonu, üç yöntemi aynı haritada gösteren sayfa ve ölçülen referanslara göre rapor hazır; yalnız PC'de, sentetik veriyle ve sahte sensörlerle test edildi (sayfa headless Chrome ile açılıp ekran görüntüsüyle kontrol edildi). Hiçbir parça henüz Pi'de veya gerçek sensörle çalıştırılmadı; gürültü değerleri **başlangıç varsayımıdır**.
>
> **Yarınki saha testi için: [YARIN_TEST_PLANI.md](YARIN_TEST_PLANI.md).**

IMU ve UWB etiketi aynı Pi'de, **tek monotonik saatle** okunur; her ölçüm ham hâliyle ve bütün zaman damgalarıyla tek bir oturum klasörüne yazılır. Aynı kayıt PC'de donanımsız tekrar oynatılır ve aynı sonucu verir.

## Komutlar (bu klasörden: `MehmetAliAkinci/fusion`)

| Ne | Nerede | Komut |
|---|---|---|
| **Demo / replay sayfası (donanımsız)** | PC, PowerShell | `python fusion_cli.py serve` → tarayıcıda `http://127.0.0.1:8090/` açılır |
| **Canlı sayfa + kayıt (yarın)** | PC, PowerShell | `.\fusion_live.ps1` → Pi'ye kopyalar, çalıştırır; adres: `http://100.67.246.121:8090/` |
| Kullanılacak parametreleri gör / denetle | PC | `python fusion_cli.py params --set 'mount.tag_offset_m=[0.12,0.0]'` |
| Kayıt (sayfasız, yalnız terminal) | Pi, SSH | `python3 fusion_cli.py record --test static --repeat 1` (Ctrl+C ile biter; yalnız kayıt, tahminciler başlamaz) |
| Kayıt + IMU-only + füzyon, elle başlangıç | Pi, SSH | `python3 fusion_cli.py record --test lturn --repeat 1 --start manual --x0 -1.20 --y0 -0.60 --yaw0 0` (ilk 5 s robot kıpırdamaz) |
| Kayıt + füzyon, x0/y0 UWB'den | Pi, SSH | `python3 fusion_cli.py record --test lturn --repeat 1 --start uwb --yaw0 0` (yaw0 yine elle girilir) |
| Kayıtlı oturumları listele | PC veya Pi | `python fusion_cli.py sessions` |
| Replay ile kaydın birebir tekrarlandığını doğrula | PC | `python fusion_cli.py check data/sessions/<oturum>` |
| Ölçülen bitiş referansını gir | PC veya Pi | `python fusion_cli.py reference data/sessions/<oturum> --x 1.02 --y 0.01 --yaw 0.5 --how "metre"` |
| Ölçülen referanslara göre rapor + kampanya özeti | PC | `python fusion_cli.py report data/sessions` (çıktı `data/analysis/report_<zaman>/`) |
| Testler | PC | `python -m unittest discover -s fusion/tests -t .` (`MehmetAliAkinci` klasöründen) |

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
