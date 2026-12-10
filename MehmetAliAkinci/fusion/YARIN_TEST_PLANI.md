# 11 Aralık 2026 – IMU + UWB ortak saha testi: adım adım plan

Bu belge yarınki deneyi baştan sona yürütmek içindir. Her komutun **nerede** (PC'de Windows PowerShell mı, Pi'de SSH mi), **hangi klasörden** çalışacağı ve **ne görmen gerektiği** yazılı. Teknik ayrıntı: [DESIGN.md](DESIGN.md) (İngilizce), komut özeti: [README.md](README.md).

> **Durum notu (10 Aralık akşamı):** Yazılım yalnız PC'de, sentetik veriyle ve sahte sensörlerle test edildi. **Pi'de hiç çalıştırılmadı** (Pi'de Python 3.14 var; PC'de 3.11 ile test edildi). Gürültü değerleri ölçülmemiş **başlangıç varsayımlarıdır**. Sentetik testlerin geçmesi fiziksel doğrulama değildir; yarınki ölçümler bunun yerini alır, tersi değil.

## 0. Bugün (PC'de) prova – donanım gerekmez

PowerShell, klasör `C:\Users\memoa\FORGE-ee493\MehmetAliAkinci\fusion`:

```powershell
python fusion_cli.py serve
```

Beklenen: tarayıcıda `http://127.0.0.1:8090/` açılır, üstte **DEMO** ve **SENTETİK VERİ** etiketleri, haritada turuncu (UWB-only), mavi (IMU-only), yeşil (füzyon) ve gri kesikli (sentetik gerçek) izler. Sağdaki "Oynatma" bölümünden başka senaryo seç (UWB kesintisi, aykırı ölçüm, UWB düzeltmesi kapalı…), duraklat, hızı değiştir; "Füzyonda UWB düzeltmesini kullan" kutusunu kapatıp aç; "Yeni başlangıç" ile bir başlangıç dene. Ctrl+C ile kapat.

## Yarın yanına al

Şerit metre (en az 5 m), maskeleme bandı ve kalem, açıölçer ya da gönye, robot üzerindeki IMU ve etiketi sabitlemek için bant/vida, şarjlı laptop, bu belge.

## Koordinatlar – bir kez oku

| | |
|---|---|
| Dünya çerçevesi | Arena dosyasındaki (0, 0) zemin işareti; +x ve +y arena dosyasındaki gibi; yukarıdan bakınca sağ el kuralı |
| Birim | Sayfa, komutlar ve rapor **metre** ve **derece**. Arena dosyası (`arena_live.yaml`) **cm**. Dönüşüm yazılımda tek yerde yapılır; sen cm'yi yalnız arena formuna yazarsın |
| Yaw | 0° = robot arena +x yönüne bakıyor, 90° = +y yönüne. **Sola (yukarıdan bakınca saat yönü tersine) dönüş pozitif.** Yaw sürekli tutulur: tam tur 360 okunur |
| Robot noktası | **IMU**. IMU-only ve füzyon IMU'nun konumunu verir |
| UWB-only | **Etiket anteninin** konumunu verir; yaw'ı yoktur ("yok"). Başka bir yöntemin yaw'ıyla IMU'ya taşınmaz |
| Etiket ofseti | Etiket anteni − IMU, robot ekseninde **[ileri, sol]** metre. Örnek: 12 cm ileride, 3 cm sağda → `[0.12,-0.03]` |

## A. Donanım bağlantı kontrolü

1. Pi'yi ve UWB anchor'larını aç. Etiket (T2) Pi'nin USB'sinde, IMU Pi'nin I2C'sinde olmalı. Laptopta ve Pi'de Tailscale bağlı olmalı.
2. PowerShell, herhangi bir klasör:
   ```powershell
   ssh -i $HOME\.ssh\raptor_logger raptor@100.67.246.121
   ```
3. Pi'de (SSH içinde):
   ```bash
   python3 --version
   ls /dev/serial/by-id/
   python3 -c "from smbus import SMBus; print(hex(SMBus(1).read_byte_data(0x68, 0x75)))"
   python3 -c "import yaml, serial; print('yaml', yaml.__version__, 'pyserial', serial.VERSION)"
   pgrep -af "uwb_cli.py map live|fusion_cli.py live|live.py" || echo "baska okuyucu yok"
   ```
   Beklenen: `Python 3.14...`; `usb-SEGGER_J-Link_000760231265-if00`; `0x70` (MPU6500); yaml ve pyserial sürümleri; `baska okuyucu yok`.
   - `smbus` yoksa: `sudo apt install python3-smbus` (smbus2 değil).
   - Bir okuyucu çalışıyorsa: UWB canlı haritası için PC'de `..\raptor\UWB\live_map.ps1 -Stop`; IMU `live.py` için onu kendi terminalinde Ctrl+C ile kapat. **Etiketin seri portunu aynı anda tek program okuyabilir.**
4. `exit` ile SSH'tan çık.

## B. IMU'nun rijit montajı ve eksen kontrolü (ilk iş)

1. IMU kartını robota **oynamayacak** şekilde sabitle (bant tek başına yetmeyebilir; elle bastırınca kıpırdamamalı). Kartın hangi ekseninin robotun önüne, hangisinin yukarı baktığını not al (kartın üstünde X/Y okları basılı).
2. Montaja göre `mount.body_from_sensor` (robotun ileri, sol, yukarı eksenleri hangi sensör ekseni):

   | Kart nasıl takılı | değer |
   |---|---|
   | X ileri, Z yukarı (varsayılan; imu_odometry ölçümleri böyleydi) | `+x,+y,+z` |
   | Y ileri, Z yukarı | `+y,-x,+z` |
   | X geri, Z yukarı | `-x,-y,+z` |
   | Y geri, Z yukarı (X sola bakar) | `-y,+x,+z` |
   | Ters (Z aşağı), X ileri | `+x,-y,-z` |

3. **Eksen testi** (C'deki arena hazır olunca, F adımında sayfa açıkken yap; kayıt gerekmez): "Yeni başlangıç" ile elle başlat (x0, y0 = robotun durduğu yer, yaw0 = 0, robot +x'e bakıyor), 5 s bekle.
   - **Robotu yerinde sola 90° döndür → IMU-only yaw yaklaşık +90 olmalı (artmalı).** Azalıyorsa Z ekseni ters: tabloyu kontrol et.
   - Robotu ileri 0,5 m it → IMU-only nokta robotun baktığı yönde ilerlemeli. Yana ya da geriye gidiyorsa ileri ekseni yanlış.
   - Yanlışsa programı durdur, doğru değerle başlat: `.\fusion_live.ps1 -Set 'mount.body_from_sensor=[+y,-x,+z]'`.

## C. Anchor koordinatları, yükseklikler, tag_z ve etiket–IMU ofseti

PC'deki `raptor/UWB/config/arena_live.yaml` dosyasında **yalnız A1 var, A2–A4 hâlâ TODO.** 7 Aralık akşamı dört anchor değerleri canlı harita sayfasına girilmişti; o oturumun yerel kopyasındaki değerler (`raptor/UWB/logs/live_map/map_20261208_003406/arena.yaml`, cm):

| | x | y | z |
|---|---|---|---|
| arena | origin [-446, -240], genişlik 866, yükseklik 420 | | |
| A1 | 420 | 135 | 110 |
| A2 | -443 | 153 | 110 |
| A3 | -443 | -215 | 110 |
| A4 | 420 | -203 | 110 |
| tag_z | 0 (ölçülmemiş) | | |

**Bu değerler yalnız karşılaştırma içindir; yarın için doğrulanmış değildir.** Anchor'lar yerinden oynamış olabilir.

1. PowerShell, klasör `...\MehmetAliAkinci\raptor\UWB`:
   ```powershell
   .\live_map.ps1
   ```
   Tarayıcıda `http://100.67.246.121:8080/` (UWB canlı haritası). Kurulum formunda anchor değerlerini gör.
2. **Anchor'ların hâlâ aynı yerde olduğunu şerit metreyle kontrol et:** her anchor'un (0, 0) işaretine göre x, y'sini ve antenin yerden yüksekliğini (z) ölç. 7 Aralık değerinden birkaç cm'den fazla farklıysa yeni ölçümü yaz.
3. **tag_z'yi ölç:** etiket robotun üstündeyken etiket antenin yerden yüksekliği (cm). 0 bırakma.
4. Formda kaydet; haritada etiket FIX göstermeli (4 anchor). Sonra PowerShell'de Ctrl+C: script değerleri PC'deki `config/arena_live.yaml`'a geri kopyalar ("now holds the values saved on the map page").
5. Kontrol, aynı klasörde:
   ```powershell
   python uwb_cli.py map check --config config/arena_live.yaml
   ```
   Beklenen: TODO uyarısı yok, "can be used". Hâlâ "only 1 can be used" diyorsa değerler kaydedilmemiştir: 1–4'ü tekrarla.
6. **Etiket–IMU ofsetini ölç:** robotun ileri ekseni boyunca IMU çipinin merkezinden etiket antenine uzaklık (ileri +) ve yana uzaklık (sol +), metre. Örn. 12 cm ileri, 3 cm sağ → `[0.12,-0.03]`. Not al; G adımında sayfadaki "Etiket–IMU ofseti bugün ölçüldü" kutusunu işaretle.

## D. Başlangıç noktası ve yaw hizalaması

1. Zemine bantla bir başlangıç işareti **S0** koy. (0, 0)'a göre x0, y0'ı **metre** cinsinden şerit metreyle ölç (S0, IMU'nun altına gelecek nokta).
2. S0'dan arena +x yönüne paralel 1,5 m'lik düz bir hizalama bandı çek (yaw0 = 0 için). Robotu IMU S0'ın üstünde, robotun ileri ekseni banda paralel olacak şekilde koy.
3. Bitiş işaretlerini önceden bantla: düz test için S0 + (1, 0); L dönüşü için S0 + (1, 1) (1 m +x, sola 90°, 1 m +y).
4. **Bitiş yaw'ını ölçmek için:** robotun önüne ve arkasına (ileri ekseni üzerinde) iki işaret çizgisi çiz. Bitişte bu iki noktanın zemindeki izdüşümünü bantla ve x, y'lerini ölç: `yaw = atan2(y_ön − y_arka, x_ön − x_arka)`. Tam tur testinde yaw referansı = yaw0 + 360 + ölçülen sapma (sola pozitif).

## E. Statik kalibrasyon ve zamanlama kontrolü

Her deneyin ilk **5 s**'si IMU kalibrasyonudur: robot **kesinlikle kıpırdamamalı**. Sayfada "Deney" kutusu sarı ("Kalibrasyon: robotu kıpırdatma") iken robota dokunma; "Çalışıyor" olunca 2–3 s daha bekle, sonra hareket et.

Sayfanın altındaki "Zamanlama ve akış" tablosunda beklenen:

| satır | beklenen |
|---|---|
| IMU | ~100 Hz, jitter birkaç ms, "en uzun boşluk" 50 ms'nin altında |
| UWB | ~5 Hz |
| geç / bekleyen | "geç yok" |
| kuyruk / kayıt | atılan 0, yazma hatası 0 |

Sarı uyarı kutularında "IMU hızı düşük", "Geç gelen veri", "kuyruk taştı" görürsen not al; deney yine kaydedilir ama raporda belirt.

## F. Füzyon sayfasını açma ve üç akışı kontrol

1. UWB canlı haritası kapalı olmalı (C-4'te Ctrl+C yaptın). PowerShell, klasör `...\MehmetAliAkinci\fusion`, ölçtüğün ofset ve montajla:
   ```powershell
   .\fusion_live.ps1 -Set 'mount.tag_offset_m=[0.12,-0.03]','mount.body_from_sensor=[+x,+y,+z]'
   ```
   Beklenen: "Copying to the Pi…", sonra Pi'den `Fusion map: http://100.67.246.121:8090/` satırı ve 5 s'de bir durum satırı (`IMU 100.0 Hz (up…) | UWB 5.0 Hz (up) | …`). Script, UWB haritası açıksa ya da sayfada girilip PC'ye kopyalanmamış arena değeri varsa **başlamayı reddeder** ve ne yapacağını yazar.
2. Tarayıcıda `http://100.67.246.121:8090/` aç. Kontrol listesi:
   - Üstte **CANLI** ve **kayıt yok** etiketi.
   - UWB-only kartı: FIX, anchor 4, yaş < 1 s. Haritada turuncu nokta etiketin olduğu yerde.
   - IMU-only ve füzyon: "Başlatılmadı", konum yok (doğru: başlangıç verilmeden konum gösterilmez, sahte (0, 0) çizilmez).
   - Sarı uyarılar: "Etiket–IMU ofseti 0,0" çıkıyorsa ofseti `-Set` ile vermemişsin.
3. B-3'teki eksen testini şimdi yap.

## G. Ortak kaydı başlatma

1. Robotu S0'a, yaw0 yönünde koy.
2. Sayfada "Deney" bölümünde başlangıç: **elle**, x0, y0 (metre), yaw0 (derece). (Alternatif: "x0, y0 UWB ortalamasından, yaw0 elle": kalibrasyondaki UWB ortalaması kullanılır ve bu, sayfada ve kayıtta `uwb_mean_of_N_fixes` diye etiketlenir.)
3. "Kayıt" formu: Test adı (aşağıdaki tablodan), Tekrar (1, 2, 3), Yer, Zemin, Kişi, Montaj notu; "Anchor'ların yeri bugün kontrol edildi", "tag_z bugün ölçüldü", "Etiket–IMU ofseti bugün ölçüldü" kutuları (yalnız gerçekten yaptıysan).
4. **Kaydı başlat** → üstte kırmızı "● KAYIT <oturum> 0:00". 5 s kıpırdatma → "Çalışıyor".
5. Hareketi yap. Gerekirse "İşaret koy" (ör. köşede durunca "K1").
6. Robot durunca **en az 3 s** bekle, sonra **Durdur**.

Her deneme ayrı bir oturum klasörüdür; aynı test ve tekrar numarasıyla tekrar başlatmak eskisinin üstüne yazmaz (yeni klasör açılır). Bozulan denemeyi silme; raporda gerekçesiyle hariç tut.

## H. Testi bitirme ve ölçülen referansı girme

1. Robota dokunmadan IMU noktasının zemindeki yerini bantla, (0, 0)'a göre x, y'yi şerit metreyle ölç; yaw'ı D-4'teki gibi ölç.
2. Sayfada "Ölçülen bitiş referansı": x, y, yaw, ölçülen nokta (IMU ya da etiket anteni), nasıl ölçüldü → **Kaydet**. Referans, az önce biten oturuma yazılır (sayfada adı görünür).
   - **Yalnız gerçekten ölçtüğün alanı doldur.** Boş alan "ölçülmedi" sayılır ve raporda o hata hesaplanmaz. Planlanan hedef (ör. "1 m") hiçbir zaman ölçüm yerine kullanılmaz.
3. Dikdörtgen köşeleri gibi ara noktalar PC'de girilir (I-2).

## İlk test kampanyası

Sıra önerisi; her biri ayrı oturum. "Başlangıç" sütunu G-2'deki seçim.

| # | Test adı | Tekrar | Ne yapılır | Başlangıç / bitiş koşulu | Ne ölçülür |
|---|---|---|---|---|---|
| 1 | `uwb_point` | 5–6 nokta (Tekrar = nokta no) | UWB-only statik doğruluk: arena içinde 5–6 noktayı bantla ve şerit metreyle ölç; **etiket anteni** işaretin üstünde, her noktada **30 s** kıpırdamadan kayıt | Başlangıç: "başlatma (yalnız kayıt)" | Referans: etiket anteni x, y ("Ölçülen nokta: UWB etiket anteni"). Rapor: sapma (std), ortalamanın hatası, EKF'nin varsaydığı σ ile karşılaştırma |
| 2 | `static` | 3 | S0'da 60 s bekle | elle; robot hiç kıpırdamaz | Bitiş = başlangıç (x0, y0, yaw0) ölçülmüş değer olarak girilir |
| 3 | `straight` | 3 | 1 m düz it, dur | elle, S0, yaw0 = 0; bitişte ≥ 3 s dur | Bitiş x, y, yaw |
| 4 | `lturn` | 3 | 1 m +x, yerinde sola 90°, 1 m +y, dur | elle; köşede kısa dur | Bitiş x, y, yaw (≈ yaw0 + 90) |
| 5 | `rotate360` | 3 | Yerinde sola 360° | elle; dönüş yavaş ve tek yönlü | Bitiş x, y ve yaw = yaw0 + 360 + sapma |
| 6 | `uwb_outage` | 2 | ~2 m düz: 3 s sonra **"Füzyonda UWB düzeltmesini kullan" kutusunu kapat**, "İşaret koy: UWB kapandı", ~1,5 m it, kutuyu **aç**, "UWB açıldı" işareti, kalanını it, dur | elle | Bitiş x, y, yaw. Sayfada: kapalıyken füzyon "UWB düzeltmesi kapalı" (DEGRADED), UWB-only noktası ve ham kayıt **devam eder**; açınca kapalıyken gelen ölçümler uygulanmaz |
| 7 | `rectangle` | 2 | Çevresi 4–6 m dikdörtgen (ör. 1,5 m × 1,0 m = 5 m), arenaya sığmalı; köşeleri K1–K4 bantla ve ölç; her köşede dur, "İşaret koy" ile etiket **K1, K2, K3, K4**, ~3 s bekle, sola 90° dön, devam | elle, S0 = bir köşe | Kenar uzunlukları, köşe noktaları (I-2), bitiş x, y, yaw. Köşe referansı yalnız **durma anları** içindir, tüm yolun gerçeği değildir |

Notlar:
- 1 m'lik küçük hareketlerde UWB gürültüsü (birkaç cm) hareketin önemli bir kısmıdır; bu testler daha çok **IMU ağırlıklı karşılaştırma** içindir. UWB'nin katkısını dikdörtgen ve kesinti testleri gösterir.
- IMU'nun "sakin" algısı kesin durma değildir: titreşimsiz, sabit hızlı yumuşak itme de "sakin" görünebilir. Robotu doğal biçimde it; bitişte gerçekten dur.
- IMU-only kartındaki konum durma düzeltmeli (`both`) konumdur; durma onaylanınca küçük bir sıçrama yapabilir. Düzeltmesiz değer kartın alt satırında ve raporda `imu_causal` olarak ayrıca görünür.

## I. Replay ve karşılaştırma raporu

1. Bitince sayfada kaydı durdur, sonra PowerShell'de Ctrl+C. Script yeni oturumları `fusion\data\sessions\` altına kopyalar ("Copied fusion/data/sessions/…"). Bağlantı koptuysa: `.\fusion_live.ps1 -Fetch` (yalnız PC'de olmayanları kopyalar; PC'de girdiğin referansların üstüne yazmaz). Pi'de program açık kaldıysa: `.\fusion_live.ps1 -Stop`.
2. Köşe noktaları ve gerekirse bitiş referansı (PowerShell, klasör `...\fusion`):
   ```powershell
   python fusion_cli.py reference data\sessions\<oturum> --point K1 0.40 -0.60 --point K2 1.90 -0.60 --point K3 1.90 0.40 --point K4 0.40 0.40 --how "serit metre"
   python fusion_cli.py reference data\sessions\<oturum> --x 1.02 --y -0.58 --yaw 1.5 --how "serit metre"
   ```
3. Her oturumun replay'de birebir tekrarlandığını doğrula:
   ```powershell
   python fusion_cli.py check data\sessions\<oturum>
   ```
   Beklenen: `replay reproduces all N recorded output lines exactly.`
4. Rapor:
   ```powershell
   python fusion_cli.py report data\sessions
   ```
   Çıktı ekranda ve `fusion\data\analysis\report_<zaman>\report.txt` + `report.json` içinde. Bir oturumu hariç tutmak için gerekçeyle: `--exclude <oturum>="etiket düştü"`. Parametre denemek için (ham veri değişmez, yeni analiz klasörü açılır): `--set ekf.zupt=false`.
5. Görsel replay: `python fusion_cli.py serve`, sayfada "Kayıtlı oturum" listesinden seç, **Aç**.

### Rapor nasıl okunur, sonuç nasıl yazılır

- Hata **yalnız ölçülen referansa** göre hesaplanır: x ve y hatası ayrı, ikisi de ölçüldüyse yatay (Öklid) hata; yaw hatası açı farkı olarak (−180…180]; tam turda ayrıca **toplam dönüş hatası** (sarmalanmamış fark).
- Bitiş tahmini = son 2 s'nin ortalaması. Rapor, o aralıkta IMU sakin değilse ya da füzyon "çalışıyor" değilse not düşer.
- Tüm yol için gerçek konum ölçülmediğinden **yörünge RMSE'si iddia edilmez.** Köşe noktaları yalnız durma anlarıdır.
- Kampanya özeti test başına: n, ortalama, medyan, min–maks (mutlak hatalar). Aykırı denemeler sessizce atılmaz; "Not used" listesinde gerekçesiyle görünür (eksik oturum, sentetik veri, ölçülmüş referans yok, senin hariç tuttukların).
- Sentetik demo sonuçları fiziksel sonuç değildir; rapor sentetik oturumları varsayılan olarak hariç tutar.

## Sorun giderme

| Görülen | Ne yap |
|---|---|
| `The UWB live map is running on the Pi…` | `..\raptor\UWB\live_map.ps1 -Stop` |
| `Arena values typed on the live map page are not on the PC yet…` | `..\raptor\UWB\live_map.ps1 -Stop` (değerleri PC'ye kopyalar), sonra C-5 |
| Sayfa açılmıyor | Program çalışıyor mu (PowerShell'de durum satırları)? Tailscale iki tarafta bağlı mı? Adres `http://100.67.246.121:8090/` |
| "UWB bağlantısı yok (down): could not open port…" | Başka okuyucu var mı (A-3)? Etiket USB'de mi (`ls /dev/serial/by-id/`)? |
| "IMU bağlantısı yok … No module named 'smbus'" | Pi'de `sudo apt install python3-smbus` |
| "IMU bağlantısı yok … Remote I/O error" | I2C kablosu; A-3'teki `0x70` testi |
| "Başlatılamadı: only N IMU samples during the calibration" | IMU hızı düşük; zamanlama tablosuna bak, yeniden başlat |
| "Başlatılamadı: UWB start needs 5 FIX records…" | Başlangıcı "elle" yap ya da anchor'ları kontrol et |
| "Kesildi: IMU verisi durdu" | IMU akışı 0,5 s'den uzun kesildi; IMU-only ve füzyon bilerek durdu. "Yeni başlangıç" (robot bilinen bir noktada) |
| Füzyon "UWB gelmiyor: yalnız IMU ile sürüyor", σ hızla büyüyor | UWB fix yok (UWB-only kartına bak). Kısa sürerse normal; σ büyümesi varsayılan gürültü varsayımından gelir |
| SSH koptu | Kayıt Pi'de sürer ya da "incomplete" kapanır; veri kaybolmaz. `.\fusion_live.ps1 -Stop`, sonra `-Fetch` |
| Yazılım Pi'de hiç çalışmıyor (Python 3.14 farkı vb.) | Hata metnini kaydet. Son çare: UWB için `live_map.ps1`, IMU için `imu_odometry/live.py` ayrı ayrı; **ama bu iki kayıt ortak saat tabanında değildir, füzyon deneyi sayılmaz** |
