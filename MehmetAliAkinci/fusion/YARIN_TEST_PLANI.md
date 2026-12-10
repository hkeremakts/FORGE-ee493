# 11 Aralık 2026 – IMU + UWB ortak saha testi: adım adım plan

Bu belge yarınki deneyi baştan sona yürütmek içindir. Her komutun **nerede** (PC'de Windows PowerShell mı, Pi'de SSH mi), **hangi klasörden** çalışacağı ve **ne görmen gerektiği** yazılı. Teknik ayrıntı: [DESIGN.md](DESIGN.md) (İngilizce), komut özeti: [README.md](README.md).

> **Durum notu (10 Aralık akşamı):** Yazılım yalnız PC'de, sentetik veriyle ve sahte sensörlerle (sahte SSH, yerel sahte "Pi") test edildi. **Pi'de, gerçek SSH/scp ile ve gerçek sensörle hiç çalıştırılmadı** (Pi'de Python 3.14 var; PC'de 3.11 ile test edildi). Gürültü değerleri ölçülmemiş **başlangıç varsayımlarıdır**. Sentetik testlerin geçmesi fiziksel doğrulama değildir; yarınki ölçümler bunun yerini alır, tersi değil.

## 0. Bugün (PC'de) prova – donanım gerekmez

PowerShell, klasör `C:\Users\memoa\FORGE-ee493\MehmetAliAkinci\fusion`:

```powershell
.\fusion_live.ps1
```

Pi kapalıyken ya da Tailscale bağlı değilken bile tarayıcıda `http://127.0.0.1:8090/` açılır; üstte **GERÇEK SİSTEM · Pi bağlı değil**, yanındaki durum özetinde kırmızı "Raspberry Pi'ye bağlanılamıyor: …" ve **Yeniden dene** (özete tıklayınca ayrıntısı ve çözümü). Üç gösterge (UWB, IMU, Füzyon) **—** ve "Bağlantı yok" yazar. Haritada PC'deki `arena_live.yaml`'daki gerçek alan ve A1 görünür; "A2, A3, A4: ölçülmedi (TODO)" notu doğrudur. Hiçbir nokta çizilmez (veri yok). "Alan ve Anchor Ayarları"nı aç, kapat; Ctrl+C ile kapat. (Pi'ye ulaşırsa programı gerçekten başlatır: bugün denemek istemiyorsan Ctrl+C.)

Kayıt inceleme (canlı değil): `python fusion_cli.py review` → `http://127.0.0.1:8091/`, "Kayıt Aç" → `imu_odometry/data`'daki bir IMU-only kaydı. Geliştirici demosu (sentetik): `python fusion_cli.py demo`; sahada kullanılmaz.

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

3. **Eksen testi** (C'deki arena hazır olunca, F adımında sayfa açıkken yap; kayıt gerekmez): **Başlangıç Konumu** → "Elle", x0, y0 = robotun durduğu yer, yaw0 = 0 (robot +x'e bakıyor) → **Başlangıcı Uygula / Yeni Deney**, 5 s bekle.
   - **Robotu yerinde sola 90° döndür → IMU-only yaw yaklaşık +90 olmalı (artmalı).** Azalıyorsa Z ekseni ters: tabloyu kontrol et.
   - Robotu ileri 0,5 m it → IMU-only nokta robotun baktığı yönde ilerlemeli. Yana ya da geriye gidiyorsa ileri ekseni yanlış.
   - Yanlışsa Ctrl+C (Pi'deki programı da durdurur), doğru değerle yeniden başlat: `.\fusion_live.ps1 -Set 'mount.body_from_sensor=[+y,-x,+z]'`.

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

1. **Şerit metreyle ölç ve not al:** her anchor'un (0, 0) işaretine göre x, y'si ve antenin yerden yüksekliği z (cm); **tag z** (etiket robotun üstündeyken antenin yerden yüksekliği, cm; 0 bırakma); **etiket–IMU ofseti** (robotun ileri ekseni boyunca IMU çipinin merkezinden etiket antenine uzaklık, ileri +, ve yana uzaklık, sol +, metre; örn. 12 cm ileri, 3 cm sağ → `[0.12,-0.03]`).
2. Sistemi F-1'deki komutla başlat (ofset `-Set` ile). Eski UWB canlı haritası (`live_map.ps1`) açıksa program başlamaz ve bunu sayfada yazar: o pencerede Ctrl+C ya da `..\raptor\UWB\live_map.ps1 -Stop`, sonra **Yeniden dene**.
3. Sayfada **Alan ve Anchor Ayarları**. Form, PC'deki `raptor/UWB/config/arena_live.yaml`'dan okunur (birim cm). A2–A4 boşsa "Önceki bir dosyadan doldur" listesinden `map_20261208_003406`'yı seç → **Forma yükle** (7 Aralık değerleri; "sahada kontrol edilmedi" diye işaretlidir). Sonra 1'de ölçtüğün değerleri yaz: x/y en küçük–en büyük (alan; genişlik ve uzunluk metre olarak altında yazar), A1–A4 x, y, z, tag z. Ölçülmemiş anchor'ın üç kutusunu da boş bırak.
4. Yazarken harita **önizleme** gösterir (sarı kesikli alan, içi boş anchor kareleri): anchor'lar gerçekteki yerlerinde mi, (0, 0) doğru köşede mi bak. Hatalı değer (sayı değil, alan dışında anchor, yarım doldurulmuş anchor, en büyük < en küçük) kırmızı kutuda açıklamasıyla görünür ve kaydedilmez.
5. **Uygula ve Kaydet**: Pi'deki UWB konum çözücüsü bu değerleri hemen kullanır ve PC'deki `raptor/UWB/config/arena_live.yaml` güncellenir (bir sonraki başlatmada Pi'ye bu kopyalanır). Kayıt sürerken bu düğme kilitlidir; çalışan bir IMU/füzyon deneyi varsa durur (çerçeve değişti, yeni başlangıç gerekir).
6. Üstteki UWB göstergesinde X, Y ve "güncel" görünmeli; göstergeye (ya da durum özetine) tıklayınca "UWB konumu: Konum var (FIX, 4 anchor)". Haritada turuncu nokta etiketin yerinde. İstersen ayrıca, PowerShell `...\raptor\UWB` klasöründe: `python uwb_cli.py map check --config config/arena_live.yaml` (TODO uyarısı olmamalı).
7. G adımında kayıt formundaki "Anchor yerleri bugün kontrol edildi", "tag z bugün ölçüldü", "Etiket–IMU ofseti bugün ölçüldü" kutularını **yalnız gerçekten yaptıysan** işaretle.

## D. Başlangıç noktası ve yaw hizalaması

1. Zemine bantla bir başlangıç işareti **S0** koy. (0, 0)'a göre x0, y0'ı **metre** cinsinden şerit metreyle ölç (S0, IMU'nun altına gelecek nokta).
2. S0'dan arena +x yönüne paralel 1,5 m'lik düz bir hizalama bandı çek (yaw0 = 0 için). Robotu IMU S0'ın üstünde, robotun ileri ekseni banda paralel olacak şekilde koy.
3. Bitiş işaretlerini önceden bantla: düz test için S0 + (1, 0); L dönüşü için S0 + (1, 1) (1 m +x, sola 90°, 1 m +y).
4. **Bitiş yaw'ını ölçmek için:** robotun önüne ve arkasına (ileri ekseni üzerinde) iki işaret çizgisi çiz. Bitişte bu iki noktanın zemindeki izdüşümünü bantla ve x, y'lerini ölç: `yaw = atan2(y_ön − y_arka, x_ön − x_arka)`. Tam tur testinde yaw referansı = yaw0 + 360 + ölçülen sapma (sola pozitif).

## E. Statik kalibrasyon ve zamanlama kontrolü

Her deneyin ilk **5 s**'si IMU kalibrasyonudur: robot **kesinlikle kıpırdamamalı**. Üstteki durum özetinde "IMU konumu: IMU kalibrasyonu sürüyor; sensörü sabit tutun (… s)" yazarken robota dokunma; "Çalışıyor" olunca 2–3 s daha bekle, sonra hareket et.

**Gelişmiş › Örnek hızları ve veri yaşı** tablosunda beklenen:

| satır | beklenen |
|---|---|
| IMU | ~100 Hz, jitter birkaç ms, "en uzun boşluk" 50 ms'nin altında |
| UWB | ~5 Hz |
| geç / bekleyen | "geç yok" |
| kuyruk / kayıt | atılan 0, yazma hatası 0 |

**Gelişmiş › Uyarılar**'da "IMU hızı düşük", "Geç gelen veri", "kuyruk taştı" görürsen not al; deney yine kaydedilir ama raporda belirt. Kayıt satırı atılması, kuyruk taşması ve yazılım hatası Gelişmiş kapalıyken de üstteki durum özetinde kırmızı çıkar (ayrıntısı Durum panelinde).

## F. Sistemi başlatma ve üç akışı kontrol

1. PowerShell, klasör `...\MehmetAliAkinci\fusion`, ölçtüğün ofset ve montajla:
   ```powershell
   .\fusion_live.ps1 -Set 'mount.tag_offset_m=[0.12,-0.03]','mount.body_from_sensor=[+x,+y,+z]'
   ```
   Tarayıcıda **`http://127.0.0.1:8090/`** açılır (sayfa bu PC'de; Pi'nin adresine gitme). PowerShell'de durum değiştikçe bir satır yazar: "Pi kontrol ediliyor (SSH)…", "Program Pi'ye kopyalanıyor…", "Program Pi'de başlatılıyor…", "Bağlı: 100.67.246.121 …". Bir adım başarısız olursa sayfada ve terminalde **neden** yazar (SSH zaman aşımı, anahtar, eski UWB haritası portu tutuyor, alan dosyasında hata, program hemen durdu + son log satırları). Bağlantı hatasında 2–30 s aralıklarla kendisi yeniden dener; program hemen duruyorsa yeniden denemez, "Yeniden dene"yi bekler.
2. Kontrol listesi:
   - Üstte yeşil **CANLI · Pi 100.67.246.121** ve **kayıt yok**; Pi · UWB · IMU · Füzyon noktaları.
   - UWB göstergesi: X, Y metre, **güncel**; göstergeye tıklayınca "UWB paketleri geliyor (5.0 Hz)", "Konum var (FIX, 4 anchor)". Haritada turuncu nokta etiketin olduğu yerde. IMU hazır olmasa da UWB görünür.
   - IMU ve Füzyon göstergeleri: **—** ve "Veri yok"; durum özeti "IMU konumu: Başlangıç konumu ve yönü girilmedi; IMU konum hesabı başlatılmadı" (doğru: başlangıç verilmeden konum gösterilmez, sahte (0, 0) çizilmez). Durum panelinde "IMU verisi geliyor (≈100 Hz)" olmalı; IMU gelmiyorsa özet bunu yazar ve UWB haritası çalışmaya devam eder.
   - Gelişmiş › Uyarılar: "Etiket–IMU ofseti 0,0" çıkıyorsa ofseti `-Set` ile vermemişsin (Ctrl+C, doğru `-Set` ile yeniden başlat). Program Pi'de başka `-Set` değerleriyle çalışmaya devam ediyorsa durum özeti sarıdır ve bunu yazar (Durum panelinde "Pi bağlantısı" satırı).
3. B-3'teki eksen testini şimdi yap.
4. Bağlantı koparsa: noktalar soluk halkaya döner ("Son geçerli konum · N s"), göstergelerin değerleri soluklaşır ve "Bağlantı yok · son konum N s önce" yazar, durum özeti kırmızı "Bağlantı kesildi …" ve **Yeniden dene**. Pi'deki program ve süren kayıt devam eder; bağlantı gelince sayfa kesik süreyi yazar.

## G. Ortak kaydı başlatma

1. Robotu S0'a, yaw0 yönünde koy.
2. **Başlangıç Konumu**: "Elle", x0, y0 (metre), yaw0 (derece, −180…180). (Alternatif: "UWB'den": x0, y0 kalibrasyondaki UWB ortalamasıdır ve sayfada ve kayıtta `uwb_mean_of_N_fixes` diye etiketlenir; yaw0 yine elle.) Burada "Başlangıcı Uygula" demek zorunda değilsin: kayıt bu değerleri kullanır.
3. **Kaydı Başlat**: Test adı (aşağıdaki tablodan), Tekrar (1, 2, 3); "Başlangıç Konumu'ndaki değerlerle başlat" (ya da `uwb_point` gibi testlerde "Başlatmadan kaydet"); bugün kontrol edilenler kutuları (yalnız gerçekten yaptıysan); Yer, Zemin, Kişi, Montaj notu → **Kaydı Başlat**. Üstte kırmızı "● KAYIT 0:00", düğme "■ Kaydı Durdur…" olur. 5 s kıpırdatma → IMU konumu "Çalışıyor".
4. Hareketi yap. Gerekirse **Gelişmiş › İşaret ve ölçülen bitiş referansı › İşaret koy** (ör. köşede durunca "K1").
5. Robot durunca **en az 3 s** bekle, sonra **■ Kaydı Durdur… → Kaydı Durdur**. Durdurmak canlı haritayı kapatmaz.

Her deneme ayrı bir oturum klasörüdür; aynı test ve tekrar numarasıyla tekrar başlatmak eskisinin üstüne yazmaz (yeni klasör açılır). Bozulan denemeyi silme; raporda gerekçesiyle hariç tut.

## H. Testi bitirme ve ölçülen referansı girme

1. Robota dokunmadan IMU noktasının zemindeki yerini bantla, (0, 0)'a göre x, y'yi şerit metreyle ölç; yaw'ı D-4'teki gibi ölç.
2. **Gelişmiş › İşaret ve ölçülen bitiş referansı**: x, y, yaw, ölçülen nokta (IMU ya da etiket anteni), nasıl ölçüldü → **Kaydet**. Referans, az önce biten oturuma yazılır (adı orada görünür).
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
| 6 | `uwb_outage` | 2 | ~2 m düz: 3 s sonra üstteki **"Füzyonda UWB kullan" anahtarını kapat** (haritadaki Görünüm › UWB kutusu değil: o yalnız çizimi gizler), "İşaret koy: UWB kapandı", ~1,5 m it, kutuyu **aç**, "UWB açıldı" işareti, kalanını it, dur | elle | Bitiş x, y, yaw. Sayfada: kapalıyken durum özeti "Füzyonda UWB kapalı: yalnız IMU ile ilerliyor…", UWB-only noktası ve ham kayıt **devam eder**; açınca kapalıyken gelen ölçümler uygulanmaz |
| 7 | `rectangle` | 2 | Çevresi 4–6 m dikdörtgen (ör. 1,5 m × 1,0 m = 5 m), arenaya sığmalı; köşeleri K1–K4 bantla ve ölç; her köşede dur, "İşaret koy" ile etiket **K1, K2, K3, K4**, ~3 s bekle, sola 90° dön, devam | elle, S0 = bir köşe | Kenar uzunlukları, köşe noktaları (I-2), bitiş x, y, yaw. Köşe referansı yalnız **durma anları** içindir, tüm yolun gerçeği değildir |

Notlar:
- 1 m'lik küçük hareketlerde UWB gürültüsü (birkaç cm) hareketin önemli bir kısmıdır; bu testler daha çok **IMU ağırlıklı karşılaştırma** içindir. UWB'nin katkısını dikdörtgen ve kesinti testleri gösterir.
- IMU'nun "sakin" algısı kesin durma değildir: titreşimsiz, sabit hızlı yumuşak itme de "sakin" görünebilir. Robotu doğal biçimde it; bitişte gerçekten dur.
- IMU göstergesindeki konum durma düzeltmeli (`both`) konumdur; durma onaylanınca küçük bir sıçrama yapabilir. Düzeltmesiz değer IMU göstergesine tıklayınca (ayrıca **Gelişmiş › Konum ayrıntıları**'nda) ve raporda `imu_causal` olarak görünür. Toplam dönüş (sarmalanmamış yaw) da orada; yaw −180…180 olarak yalnız ayrıntılarda gösterilir, üstte yalnız X ve Y vardır.

## I. Replay ve karşılaştırma raporu

1. Bitince sayfada kaydı durdur, sonra PowerShell'de Ctrl+C: Pi'deki program durdurulur ve yeni oturumlar `fusion\data\sessions\` altına kopyalanır ("Kopyalandı: fusion/data/sessions/…"). Bağlantı koptuysa: `.\fusion_live.ps1 -Fetch` (yalnız PC'de olmayanları kopyalar; PC'de girdiğin referansların üstüne yazmaz). Pi'de program açık kaldıysa: `.\fusion_live.ps1 -Stop`.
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
5. Görsel replay: `python fusion_cli.py review` → `http://127.0.0.1:8091/`, **Kayıt Aç** → oturumu seç, **Aç**. Üstte "KAYIT İNCELEME — CANLI DEĞİL"; hiçbir şey kendiliğinden oynamaz.

### Rapor nasıl okunur, sonuç nasıl yazılır

- Hata **yalnız ölçülen referansa** göre hesaplanır: x ve y hatası ayrı, ikisi de ölçüldüyse yatay (Öklid) hata; yaw hatası açı farkı olarak (−180…180]; tam turda ayrıca **toplam dönüş hatası** (sarmalanmamış fark).
- Bitiş tahmini = son 2 s'nin ortalaması. Rapor, o aralıkta IMU sakin değilse ya da füzyon "çalışıyor" değilse not düşer.
- Tüm yol için gerçek konum ölçülmediğinden **yörünge RMSE'si iddia edilmez.** Köşe noktaları yalnız durma anlarıdır.
- Kampanya özeti test başına: n, ortalama, medyan, min–maks (mutlak hatalar). Aykırı denemeler sessizce atılmaz; "Not used" listesinde gerekçesiyle görünür (eksik oturum, sentetik veri, ölçülmüş referans yok, senin hariç tuttukların).
- Sentetik demo sonuçları fiziksel sonuç değildir; rapor sentetik oturumları varsayılan olarak hariç tutar.

## Sorun giderme

| Görülen | Ne yap |
|---|---|
| "Pi'de eski UWB canlı haritası … çalışıyor ve etiketin seri portunu tutuyor" | `..\raptor\UWB\live_map.ps1 -Stop`, sonra sayfada **Yeniden dene** |
| "Eski UWB haritasının sayfasında girilen alan değerleri henüz PC'ye kopyalanmadı" | `..\raptor\UWB\live_map.ps1 -Stop` (değerleri PC'ye kopyalar), sonra **Yeniden dene** |
| "Raspberry Pi'ye bağlanılamıyor: …zaman aşımı / yol yok" | Pi açık mı, Tailscale iki tarafta bağlı mı? Sayfa kendisi yeniden dener |
| "SSH anahtarı kabul edilmedi" / "anahtar dosyası bulunamadı" | `-Key` yolu (`$HOME\.ssh\raptor_logger`) |
| "Program Pi'de başladı ama hemen durdu" + log satırları | Satırlardaki hatayı düzelt (Python 3.14 farkı, eksik paket…), **Yeniden dene** |
| Sayfa açılmıyor (`127.0.0.1:8090`) | PowerShell penceresi açık mı? "cannot serve on 127.0.0.1:8090" yazıyorsa başka bir pencerede zaten açık |
| "UWB bağlantısı yok (down): could not open port…" | Başka okuyucu var mı (A-3)? Etiket USB'de mi (`ls /dev/serial/by-id/`)? |
| "IMU bağlantısı yok … No module named 'smbus'" | Pi'de `sudo apt install python3-smbus` |
| "IMU bağlantısı yok … Remote I/O error" | I2C kablosu; A-3'teki `0x70` testi |
| "Başlatılamadı: only N IMU samples during the calibration" | IMU hızı düşük; zamanlama tablosuna bak, yeniden başlat |
| "Başlatılamadı: UWB start needs 5 FIX records…" | Başlangıcı "elle" yap ya da anchor'ları kontrol et |
| "IMU verisi kesildi; IMU ve füzyon durduruldu" | IMU akışı 0,5 s'den uzun kesildi; IMU-only ve füzyon bilerek durdu (boşluk üzerinden hesaplanmaz). Robot bilinen bir noktadayken **Başlangıç Konumu › Başlangıcı Uygula / Yeni Deney** |
| Füzyon "UWB gelmiyor: füzyon yalnız IMU ile ilerliyor, belirsizlik artıyor" | UWB fix yok (UWB göstergesine ya da Durum panelindeki UWB satırlarına bak). Kısa sürerse normal; σ büyümesi varsayılan gürültü varsayımından gelir |
| Bağlantı koptu | Program Pi'de SSH'tan bağımsız çalışır: kayıt sürer, sayfa yeniden bağlanır. Pencere kapandıysa: `.\fusion_live.ps1` (çalışan programa bağlanır) ya da `.\fusion_live.ps1 -Stop`, sonra `-Fetch` |
| Yazılım Pi'de hiç çalışmıyor (Python 3.14 farkı vb.) | Hata metnini kaydet. Son çare: UWB için `live_map.ps1`, IMU için `imu_odometry/live.py` ayrı ayrı; **ama bu iki kayıt ortak saat tabanında değildir, füzyon deneyi sayılmaz** |
