# UWB + IMU füzyon çalışma alanı

> **Durum (10 Aralık 2026, akşam):** Ortak zaman tabanı, oturum kaydı, donanımsız replay, IMU-only (mevcut `imu_odometry`), gevşek bağlı EKF füzyonu, ölçülen referanslara göre rapor ve **sadeleştirilmiş gerçek sistem arayüzü** hazır. Normal başlatma artık PC'de sayfayı açar, Pi'yi SSH ile kontrol edip programı orada başlatır; demo ya da kayıt kendiliğinden oynamaz. Yalnız PC'de, sentetik veriyle ve sahte sensörlerle (sahte SSH, yerel sahte "Pi") test edildi; sayfa headless Chrome'da gerçek tıklamalarla denendi. **Hiçbir parça henüz gerçek Pi'de, gerçek SSH/scp ile veya gerçek sensörle çalıştırılmadı**; gürültü değerleri başlangıç varsayımıdır.
>
> **Yarınki saha testi için: [YARIN_TEST_PLANI.md](YARIN_TEST_PLANI.md).**

IMU ve UWB etiketi aynı Pi'de, **tek monotonik saatle** okunur; her ölçüm ham hâliyle ve bütün zaman damgalarıyla tek bir oturum klasörüne yazılır. Aynı kayıt PC'de donanımsız tekrar oynatılır ve aynı sonucu verir.

## Gerçek sistemi başlatma (tek komut)

PC'de, PowerShell, bu klasörden (`MehmetAliAkinci/fusion`):

```powershell
.\fusion_live.ps1
```

(aynısı: `python fusion_cli.py station`). Tarayıcıda **`http://127.0.0.1:8090/`** açılır. Sayfa bu PC'de çalışır; sensörler, UWB konum çözücüsü ve tahminciler Pi'de çalışır.

Başlatınca ne olur:

1. Sayfa hemen açılır; Pi'ye ulaşılamasa da açılır ve **ne olduğunu yazar** (ör. "Raspberry Pi'ye bağlanılamıyor: ağ üzerinden yanıt gelmedi (zaman aşımı)…", "SSH anahtarı kabul edilmedi"). Ağ hatası hiçbir zaman "Pi kapalı" diye yorumlanmaz. 2, 4, 8, 15, 30 s aralıklarla kendisi yeniden dener; "Yeniden dene" düğmesi beklemeden dener.
2. Pi'de eski UWB canlı haritası (`uwb_cli.py map live`) ya da IMU kayıt programı (`live.py`) çalışıyorsa seri portu/IMU'yu iki program okumasın diye **başlatmaz, onları kapatmaz**; ne yapılacağını yazar (`..\raptor\UWB\live_map.ps1 -Stop`) ve 10 s'de bir yeniden bakar.
3. PC'deki alan dosyası (`raptor/UWB/config/arena_live.yaml`) haritanın kendi kontrolünden geçmezse program kopyalanmaz; sayfa "Alan ve Anchor Ayarları"nı gösterir.
4. Kod Pi'ye kopyalanır ve program SSH'tan bağımsız başlatılır (`setsid nohup`): ağ koparsa Pi'de hesap ve kayıt sürer, sayfa yeniden bağlanınca kesik süreyi söyler. Program hemen durursa son log satırları sayfada gösterilir; kendi kendine yeniden başlatılmaz.
5. Bağlanınca UWB konumu hemen görünür (IMU'yu beklemez). IMU ve füzyon "Başlangıç Konumu" girilince başlar.

Ctrl+C: Pi'deki program durdurulur (süren kayıt EKSİK kapanır; önce sayfada durdurun) ve yeni oturumlar `data/sessions`'a kopyalanır. SSH anahtarı yalnız bu PC programında kalır; tarayıcıya parola ya da anahtar gitmez.

## Sayfa

- Üstte: mod (**CANLI** / **GERÇEK SİSTEM · Pi bağlı değil** / **KAYIT İNCELEME — CANLI DEĞİL** / **DEMO — SENTETİK VERİ**), kayıt durumu, Pi · UWB · IMU · Füzyon durum noktaları ve düğmeler: **Alan ve Anchor Ayarları**, **Başlangıç Konumu**, **Kaydı Başlat / Durdur**, **İzleri Temizle**, **Gelişmiş**.
- Harita: gerçek en-boy oranı, metre ızgarası ve eksenler, anchor adları ve konumları, UWB (turuncu), IMU (mavi), füzyon (yeşil) noktaları; IMU ve füzyonda yön oku. Tekerlekle yakınlaştır, sürükleyerek kaydır, **Haritaya sığdır** ile geri dön. Veri kesilirse son geçerli konum soluk halkayla ve yaşıyla ("Son geçerli konum · 12 s") kalır, güncelmiş gibi hareket etmez; iz veri boşluğunda ve NO_FIX'te kopar.
- Sağda: her yöntem için x, y, (IMU ve füzyonda) yaw −180…180°, durum (veri yok / güncel / eski / bağlantı kesildi), "nokta" ve "iz" kutuları. Gizlemek hesabı ve kaydı değiştirmez. **Füzyonda UWB kullan** ayrı bir anahtardır. Altında altı durum satırı: Pi bağlantısı, UWB verisi, UWB konumu, IMU verisi, IMU konumu, Füzyon.
- **Alan ve Anchor Ayarları:** x/y en küçük–en büyük (genişlik ve uzunluk metre olarak yazılır), A1–A4 x, y, z, etiket yüksekliği tag z; birimler dosyanın birimidir (cm). Yazarken haritada önizleme görünür; **Uygula ve Kaydet** Pi'deki UWB çözücüsünü hemen günceller ve PC'deki `raptor/UWB/config/arena_live.yaml`'ı yazar (Pi bağlı değilse yalnız PC dosyası). Kayıt sürerken kilitlidir; çalışan IMU/füzyon deneyi kaydedince durur (çerçeve değişti). Kaydedilmiş oturumların `arena.yaml` kopyası hiç değişmez. Değerler dosyadan okunur; sahada kontrol edilmiş sayılmaz.
- **Başlangıç Konumu:** elle (x0, y0, yaw0) ya da UWB'den (x0, y0 UWB ortalaması, yaw0 elle); "Başlangıcı Uygula / Yeni Deney" 5 s kalibrasyon başlatır. Alanlar boş gelir; uydurma 0 yazılmaz.
- **Gelişmiş** (kapalı gelir): HDOP, residual, NIS, σ, gyro bias, kabul/red sayıları, örnek hızları, veri yaşları, zamanlama, düzeltmesiz/düzeltmeli IMU, toplam dönüş, işaret koyma, ölçülen bitiş referansı, parametreler, bağlantı ayrıntısı. Kritik hatalar ve veri kesilmeleri Gelişmiş kapalıyken de haritanın üstünde kısa uyarı olarak görünür.

## Komutlar (bu klasörden: `MehmetAliAkinci/fusion`)

| Ne | Nerede | Komut |
|---|---|---|
| **Gerçek sistem (normal kullanım)** | PC, PowerShell | `.\fusion_live.ps1` → `http://127.0.0.1:8090/` |
| Gerçek sistem, IMU okuyucusu olmadan | PC | `.\fusion_live.ps1 -NoImu` |
| Pi'deki programı durdur / oturumları kopyala | PC | `.\fusion_live.ps1 -Stop` / `.\fusion_live.ps1 -Fetch` |
| **Kayıt inceleme (CANLI DEĞİL)** | PC | `python fusion_cli.py review` → `http://127.0.0.1:8091/`; hiçbir şey kendiliğinden oynamaz, "Kayıt Aç" ile füzyon oturumu ya da `imu_odometry/data` IMU-only kaydı seçilir |
| Demo (yalnız geliştirici; sentetik sensör ve anchor) | PC | `python fusion_cli.py demo` → `http://127.0.0.1:8092/` |
| Kullanılacak parametreleri gör / denetle | PC | `python fusion_cli.py params --set 'mount.tag_offset_m=[0.12,0.0]'` |
| Kayıt (sayfasız, yalnız terminal) | Pi, SSH | `python3 fusion_cli.py record --test static --repeat 1` (Ctrl+C ile biter; yalnız kayıt, tahminciler başlamaz) |
| Kayıt + IMU-only + füzyon, elle başlangıç | Pi, SSH | `python3 fusion_cli.py record --test lturn --repeat 1 --start manual --x0 -1.20 --y0 -0.60 --yaw0 0` (ilk 5 s robot kıpırdamaz) |
| Kayıt + füzyon, x0/y0 UWB'den | Pi, SSH | `python3 fusion_cli.py record --test lturn --repeat 1 --start uwb --yaw0 0` (yaw0 yine elle girilir) |
| Kayıtlı oturumları listele | PC veya Pi | `python fusion_cli.py sessions` |
| Replay ile kaydın birebir tekrarlandığını doğrula | PC | `python fusion_cli.py check data/sessions/<oturum>` |
| Ölçülen bitiş referansını gir | PC veya Pi | `python fusion_cli.py reference data/sessions/<oturum> --x 1.02 --y 0.01 --yaw 0.5 --how "metre"` |
| Ölçülen referanslara göre rapor + kampanya özeti | PC | `python fusion_cli.py report data/sessions` (çıktı `data/analysis/report_<zaman>/`) |
| Testler | PC | `python -m unittest discover -s fusion/tests -t .` (`MehmetAliAkinci` klasöründen) |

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
