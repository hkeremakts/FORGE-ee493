# Sabah IMU testi rehberi (Adaptive Board, 2026-12-15 gecesi hazırlandı)

Amaç: yeni deneysel **Adaptive Board** profilini tahta üzerinde 15–20 dakikada doğrulamak.
Bu profil yalnızca çevrimdışı (kayıt replay + sentetik) doğrulandı. Gerçek donanımda hiç denenmedi.
Ayrıntılar: [imu_research/OVERNIGHT_IMU_RESEARCH.md](imu_research/OVERNIGHT_IMU_RESEARCH.md).

## 1. Çalıştırma (tek komut)

PowerShell, klasör `MehmetAliAkinci\fusion`:

```powershell
.\fusion_live.ps1 -AccelRangeG 4
```

- ±4 g öneriliyor: ±2 g kayıtlarında ivmeölçer kırpması (clipping) görüldü (Demo1_001718: 10, sondeneme1: 18 örnek). ±4 g kayıtlarında (cp, sdd, sd) görülmedi.
- Bu komut PC'deki güncel kodu Pi'ye kopyalayıp başlatır (mevcut davranış). Önceki bir program açıksa önce `.\fusion_live.ps1 -Stop`.
- Sayfa: `http://127.0.0.1:8090/`

## 2. Algoritma seçimi

**Kaydı Başlat'tan önce**: **IMU › S3 › Adaptive Board (deneysel)**.
Çalışırken değiştirme. Varsayılan (S3 NHC + ZUPT + ZARU) değişmedi.

Kayıt hangi algoritmayla alınırsa alınsın, aynı ham veri sonradan dört algoritmayla da çalıştırılır (bölüm 7).
Yani her testi her algoritma için tekrarlamana gerek yok.

## 3. Kalibrasyon

- Her kayıt başında tahta **35 s hiç kıpırdamaz** (profil B en az 30 s duruş ister; 5 s pay). Masaya/tahtaya dokunma, yaslanma.
- Bu süre gyro biasını ve yerçekimi referansını ölçer. Bu sırada hareket olursa kaydı durdurup yeniden başlat.
- Ek bir altı-yüz kalibrasyonu gerekmez: füzyon varsayılan olarak S0 profil B (`inertial.profile=B`) kullanır. `-ImuProfile` gerekmez (cp ve sdd kayıtlarında da kullanılmadı).

## 4. Hazırlık (3 dk)

1. Zemine başlangıç noktası **S0** ve **+X yönü** bantla (IMU'nun x ekseni +X'e baksın).
2. Şerit metreyle işaretle: +X üzerinde **60 cm** ve **120 cm**; S0'dan sağa (−Y) **100 cm**; ayrıca L rotası için (60 cm, 60 cm) noktası.
3. Sayfada Başlangıç Konumu: Elle, x0 = 0, y0 = 0, yaw0 = 0.

## 5. Testler (toplam ~15 dk)

Her satır ayrı kayıt. Test adı sütunundaki ismi kullan (oturum klasörü `ab_forward_r1_<tarih>` gibi olur).
Her kaydın başında 35 s hareketsiz bekleme, sonunda ≥ 3 s bekleme vardır.

| # | Test adı | Tekrar | Hareket | Bekleme | Ölç |
|---|---|---|---|---|---|
| 1 | `ab_static` | 1 | Hiç kıpırdatma, 60 s | – | – (başlangıç = bitiş) |
| 2 | `ab_forward` | 2 | +X 60 cm, dur; +X 60 cm daha, dur; 120 cm geri S0'a, dur | her durakta 10 s | her duraktaki gerçek konum (60, 120, 0 cm) |
| 3 | `ab_slide` | 2 | Tahtayı **döndürmeden** sağa (−Y) 100 cm kaydır, dur; geri sola 100 cm, dur | her durakta 10 s | bitiş noktaları |
| 4 | `ab_turnstop` | 2 | Yerinde sola 90° dön, dur; yerinde sağa 90° dön, dur | her durakta **20 s** | duruşta konum kayıyor mu |
| 5 | `ab_lroute` | 1 | +X 60 cm, dur 5 s; yerinde sola 90°; +Y 60 cm, dur | sonda 10 s | bitiş (60, 60) cm'ye göre |
| 6 (isteğe bağlı) | `ab_cruise` | 1 | +X yönünde **durmadan, sabit ve yavaş** ~1,5 m it (~8–10 s) | sonda 10 s | bitiş |

Kurallar:
- Duraklarda tahtaya dokunma; elini çek.
- Hareketleri sakin yap; sert vurma/kaldırma yapma (hepsi ayrı bir test konusudur).
- Bitince sayfada **Gelişmiş › İşaret ve ölçülen bitiş referansı** ile ölçtüğün bitişi gir. Yalnız gerçekten ölçtüğünü gir.

## 6. Başarı ölçütleri (IMU-only; önerilen eşikler, henüz donanımda doğrulanmadı)

| Test | Başarılı |
|---|---|
| `ab_static` | 60 s'de konum değişimi < 5 cm |
| `ab_forward` | her durak hatası < 15 cm |
| `ab_slide` | 100 cm kaymanın bitiş hatası < 20 cm; Y metrelerce kaçmaz |
| `ab_turnstop` | durunca hız ~1–2 s içinde < 0,05 m/s; 20 s duruşta konum değişimi < 10 cm |
| `ab_lroute` | bitiş hatası < 20 cm |
| `ab_cruise` | sabit harekette tahmin durmaz (yanlış ZUPT yok); bitiş hatası raporlanır |

`ab_cruise` bilinen bir sınırdır: yalnız IMU ile sabit hız ve duruş ayırt edilemez. Burada başarısızlık beklenebilir.

## 7. Kaydı değerlendirme

1. Sayfada kaydı durdur. PowerShell'de Ctrl+C: oturumlar `fusion\data\sessions\` altına kopyalanır.
2. Klasör `MehmetAliAkinci`:
   ```powershell
   python -m fusion.imu_research compare ab_forward_r1_<tarih>
   ```
   Çıktı: her duruş için S3, S3 Erken ZUPT, Adaptive Board, Adaptive Robot medyan x, y.
   Bunları şerit metre ölçümüyle karşılaştır. Şekil: `fusion\imu_research\results\figures\compare\<oturum>.png`.
3. "Position change summed over all rest segments" satırı duruşlarda kaymayı gösterir. Sıfıra yakın olmalı.

## 8. Hangi durumda eski algoritmaya döneceğim?

- Adaptive Board, aynı kayıtlarda **S3 Erken ZUPT**'tan en az iki testte açıkça kötüyse → **S3 › Erken ZUPT (deneysel)**.
- Herhangi bir testte 1 m'den büyük sıçrama veya duruşta sürekli kayma varsa → Erken ZUPT.
- İkisi de kötüyse → varsayılan **S3 NHC + ZUPT + ZARU**.
- Kararı ve kayıt isimlerini LOG'a yaz. Ham kayıtları silme.

## 9. Gerçek robot için not

**Adaptive Robot** profili gerçek diferansiyel robot içindir; tahtada değil, robot hazır olunca denenecek.
