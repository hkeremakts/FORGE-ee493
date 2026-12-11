# LIS2DW12: bağlantı, ham kayıt ve MPU6500 ile karşılaştırma

LIS2DW12 üç eksenli bir **ivmeölçerdir, jiroskopu yoktur**. Yalnız ham kayıt ve karşılaştırma için hazırlandı; verisi konumlandırmaya ve EKF'ye girmez. **Gerçek kartla henüz çalıştırılmadı.**

Kaynak: ST veri sayfası [DS11811 Rev 9](https://www.st.com/resource/en/datasheet/lis2dw12.pdf) (Eylül 2024) ve uygulama notu [AN5038 Rev 6](https://www.st.com/resource/en/application_note/an5038-lis2dw12-alwayson-3axis-accelerometer-stmicroelectronics.pdf) (Eylül 2023). Yazmaç adresleri ST'nin kendi sürücüsüyle karşılaştırıldı.

## 1. Bağlamadan önce

Elindeki kartın üzerinde yalnız "V1.1" yazıyor. **Bu, pin sırasını ya da besleme gerilimini belirlemez**; aynı çiple farklı dizilimde kartlar satılıyor. Bağlamadan önce kartın iki yüzünün net fotoğrafı ya da satıcı/model bilgisi gerekir.

Çipin kendisi için kesin olanlar (kart için değil):

| Konu | Veri sayfası |
|---|---|
| Besleme Vdd | 1,62–3,6 V; 5 V çipi bozar (mutlak sınır 4,8 V) |
| I²C seçimi | CS pini yüksek (Vdd_IO) olmalı |
| Adres | SA0 düşük: 0x18, SA0 yüksek ya da boşta: 0x19 (içeride pull-up var) |
| Hatlar | SDA ve SCL için Vdd_IO'ya pull-up gerekir |

Kartta regülatör, seviye çevirici ya da pull-up olup olmadığı yalnız fotoğraftan/şemadan anlaşılır. MPU6500 0x68 adresinde olduğu için iki sensör aynı I²C hattında çakışmaz.

Kontrol: `python3 record_sensors.py check`. Çip kimliği yanlışsa hiçbir yazmaç yazılmaz.

## 2. Yerleştirme ve eksen dönüşümü

- İki kartı **aynı rijit parçaya**, olabildiğince yan yana (birkaç cm içinde) vidala. Bant, köpük, kablo üstünde duran kart olmaz. Aradaki mesafe, dönmede gerçek bir ivme farkı yaratır: r = 3 cm ve 90 °/s için ω²r ≈ 7,5 mg.
- Kartların kenarları paralel olsun. Aradaki küçük açı sabit fark olarak görünür: 1° ≈ 17 mg.
- `--lis-axes` MPU'nun x, y, z yönlerinde **hangi LIS ekseninin** durduğunu yazar. Örnek: LIS'in +Y oku MPU'nun +X oku yönünde, LIS'in −X'i MPU +Y yönünde, Z'ler aynı: `--lis-axes=+y,-x,+z`. `=` işaretini unutma; ayna görüntüsü olan yazım reddedilir.
- Bu bir beyandır, ölçüm değildir. Rapor, sabit bölümlerde iki yerçekimi yönü 10°'den fazla ayrıysa ya da hareket uyuşmuyorsa uyarır.

## 3. Ayarlar

| Ayar | Değer | Neden |
|---|---|---|
| Çalışma modu | high-performance, 14 bit, low-noise | en düşük gürültü; enerji önemli değil |
| Örnekleme | 200 Hz | 100 Hz okunan MPU'nun hareketlerini rahat kapsar |
| Filtre | ODR/4 = 50 Hz alçak geçiren | MPU'nun 41 Hz'ine en yakın seçenek |
| Aralık | ±2 g (4, 8, 16 seçilebilir) | MPU ile aynı |
| Ölçek | 0,244 / 0,488 / 0,976 / 1,952 mg/digit | veri sayfası tablo 3, tipik değer |
| Kullanıcı ofseti, yüksek geçiren, self-test | kapalı | ham veri değiştirilmesin |

Her yazmaç yazıldıktan sonra geri okunur; biri tutmazsa sensör açılmış sayılmaz. Açılışta yazılım sıfırlaması yapılır. Her 2 saniyede ayarlar yeniden okunur; besleme kesilip ayar silinirse kayıt "kopma" ile işaretlenir.

**Neden FIFO:** Sensör örnekleri 32'lik kendi belleğinde biriktirir. Program okunmamış örnek sayısını sorup tam o kadar okur: aynı örnek iki kez yazılmaz, geç kalan okuma veri kaybettirmez. Taşma olursa sensör bunu bildirir. Veri-hazır bitini yoklamak, program bir örnekten fazla geciktiğinde sessizce veri kaybederdi.

## 4. Kayıt biçimi

`record_sensors.py` her kayıt için `data/raw/AD_TARİH/` klasörü açar (Git'e girmez):

| Dosya | İçerik |
|---|---|
| `session.json` | sensör etiketleri, yazmaçlar, ölçekler, eksen beyanı, sayaçlar, `synthetic`, `complete` |
| `mpu.csv` | `read_start_ns, read_end_ns`, ivme, sıcaklık, gyro; yazmaç sayıları |
| `lis.csv` | `batch_start_ns, batch_end_ns, unread, index, discontinuity`, ivme; yazmaç sayıları |
| `events.jsonl` | bağlantı geldi/gitti, okuma hatası, sıcaklık, işaretler |

`discontinuity` bir örnekten **önce** veri eksik olduğunu söyler: `start`, `overrun` (FIFO taştı), `fifo_full` (taşma sınırında), `read_error`. Eksik veri doldurulmaz.

**Zaman:** İki sensör de Pi'nin aynı monotonik saatini kullanır, ama yazılan zaman **okuma** anıdır.
- MPU: okunan değer en çok 1 ms eskidir, buna 11,8 ms filtre gecikmesi eklenir.
- LIS: örnek zamanları okunmamış örnek sayılarından sonradan hesaplanır. Filtre gecikmesi veri sayfasında yok, bilinmiyor.

**Neden ayrı bir araç:** Füzyon kaydının olay türleri sabittir, bilinmeyen tür reddedilir; yeni tür eklemek eski kayıtların tekrar hesaplanmasını riske atardı ve LIS verisini EKF'nin girişine yaklaştırırdı. Bedeli: füzyon çalışırken bu kayıt alınamaz (sensörün tek okuyucusu olur).

## 5. Karşılaştırma

`python compare_sensors.py data/raw/KAYIT [--mpu-profile P] [--lis-profile P]` çıktıyı `KAYIT/karsilastirma/` içine yazar: `rapor.md`, `ozet.json`, üç grafik ve tek yeniden örneklenmiş dosya olan `yeniden_orneklenmis.csv`.

Okurken:
- İki sensörün hiçbiri doğru kabul edilmez. Fark, uyuşmadıklarını gösterir; hangisinin hatalı olduğunu değil.
- Tek sabit pozun ortalaması bias değildir; yerçekimi izdüşümü, ölçek hatası ve montaj eğimi içindedir.
- Gürültüyü ham std ile değil, ortak bantlardaki RMS ile kıyasla (bantlar 41 ve 50 Hz).
- Zaman eşleştirme için kayıtta en az 2 s belirgin hareket olmalı.

LIS'i de altı yönle kalibre etmek için: `python3 calibrate_record.py --sensor-id MPU-A --sensors mpu,lis --lis-id LIS-A --lis-axes=...`. LIS kesilse bile MPU pozları kabul edilir.
