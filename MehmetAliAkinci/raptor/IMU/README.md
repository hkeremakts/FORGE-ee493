# RAPTOR IMU araştırması: ham MPU veri toplama, karakterizasyon ve kalibrasyon

Bu klasör, yalnızca IMU (ivmeölçer + jiroskop) ile konumlandırma araştırmasının (RINS-W, AI-IMU, hibrit;
yol haritası [RESEARCH.md](RESEARCH.md)) **veri ve kalibrasyon** temelidir. Çalışan kısımlar: tek MPU ile ham
kayıt, kayıt doğrulama, PC'ye aktarma, statik hata karakterizasyonu (Allan sapması, ısınma, gürültü, statik
drift) ve bütün algoritmaların ortak kullanacağı **kalibrasyon modülü** (`calibration/`, profil A/B/C,
açılışta gyro bias kestirimi, eksen/montaj dönüşümü, zaman damgası denetimi). İlk konumlandırma algoritması
olarak **klasik strapdown INS (S1, yardımsız)** `algorithms/baseline_ins/` içinde, ikinci aşama olarak
**ZUPT/ZARU hata-durumlu INS (S2)** `algorithms/zupt_zaru_ins/` içinde var (ikisi de çevrimdışı doğrulandı; canlı
çalıştırıcı donanımda doğrulanmadı). Üçüncü aşama **NHC (S3) tamam (çevrimdışı)**: `algorithms/nhc_ins/`; sentetik senaryolar, Monte Carlo, statik ve elle döndürme kayıtları ve simüle canlı çalıştırma ile doğrulandı. Hareket eden robotta ve Pi'de **doğrulanmadı**. Dördüncü aşama **RINS-W (S4) kısmen uygulandı**: `algorithms/rins_w/` (upstream kod entegre edildi; S4.2'de yalnız sentetik veriyle eğitilen pilot dedektör kabul ölçütünü **geçemedi**, varsayılan olarak etiketli sezgisel yedek çalışır). Beşinci aşama **AI-IMU (S5) tamam (çevrimdışı)**: `algorithms/ai_imu/`; upstream IEKF yeniden kullanıldı, nedensel kovaryans ağı yalnız sentetik verilerle eğitildi (hareket eden robotta ve Pi'de **doğrulanmadı**). Altıncı aşama **hibrit yalnız-IMU INS (S6) deneysel**: `algorithms/hybrid_ins/`; S3 çekirdeği üzerinde ZUPT, ZARU ve NHC ayrı kapılarla çalışır, UWB/VIO füzyonu için `FusionState` arayüzü vardır. Sentetik doğrulamada 10 kabul ölçütünden 9'unu geçti, kovaryans tutarlılığını **geçemedi**; bu yüzden önerilen kestirici S3 olarak kaldı. UWB/VIO füzyonu **henüz yok**. Tercih edilen yalnız-IMU kestirici **S3 NHC+ZUPT+ZARU**; S4 ve S5 birbirinden bağımsız araştırma tabanlarıdır.

Kayıt formatı, birimler, eksenler ve zaman damgası sınırları: [datasets/README.md](datasets/README.md).
Teknik geçmiş: [LOG.md](LOG.md) ve üst klasördeki `MehmetAliAkinci/LOG.md`.

## En önemli üç komut

```bash
# 1) Pi'de 5 saatlik kaydı başlat (SSH ile bağlanıp):
ssh -i ~/.ssh/raptor_logger raptor@100.67.246.121
cd ~/raptor/IMU && ./scripts/record.sh --hours 5

# 2) Durumu gör (istediğin zaman, yeni bir SSH bağlantısıyla):
cd ~/raptor/IMU && ./scripts/status.sh

# Gerekirse erken ve temiz durdur (o ana kadarki veri, özet ve checksum korunur):
cd ~/raptor/IMU && ./scripts/stop.sh
```

```powershell
# 3) Sabah, PC'de FORGE-ee493 klasöründe PowerShell:
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1
```

`record.sh` önce kontrolleri yapar, benzersiz bir deney klasörü açar, sensörü ayarlar, ilk örnekleri görünce
"RECORDING STARTED" yazar ve çıkar. Kayıt Pi üzerinde `raptor-imu` adlı tmux oturumunda kendi başına sürer:
SSH'yi kapatabilir, PC'yi kapatabilirsin. 5 saat dolunca kendisi durur, `summary.json` ve
`checksums.sha256` yazar.

## Karakterizasyon (PC'de, tek komut)

```powershell
python -m pip install -r MehmetAliAkinci\raptor\IMU\requirements-analysis.txt    # yalnız ilk sefer
.\MehmetAliAkinci\raptor\IMU\scripts\characterize.ps1                            # en yeni ALLAN kaydı
.\MehmetAliAkinci\raptor\IMU\scripts\characterize.ps1 -Recording <deney kimliği veya klasör> -Open
```

Aynısı Python ile: `raptor/IMU` içinde `python -m analysis.characterize [<deney kimliği>] [--config ...] [--out ...]
[--no-figures]`. 5 saatlik kayıt yaklaşık 70 s sürer. Pi'ye bağlanmaz, ham klasöre yazmaz; checksum'ları analizden
önce ve sonra doğrular, tutmuyorsa çalışmaz. Bütün ayarlar (pencereler, termal eşik, Allan kuralları, drift
bölmeleri): [configs/characterization.yaml](configs/characterization.yaml).

Çıktı `results/<id>/characterization/`: `report.md` (yöntem, formül, kaynak, sınırlama, grafikler), `statistics.json`,
`allan_parameters.json`, `temperature_analysis.json`, `drift_comparison.csv`, `drift_setup.json`, `noise_model.yaml`,
`figures/`, `analysis_manifest.json` (checksum'lar, ayarlar, sürümler). Bu klasör her çalıştırmada yeniden yazılır; elle
yazılan iki dosya bir üst klasördedir ve rapora eklenir: `operator_notes.yaml` (deneyde ne yapıldı) ve
`interpretation.md` (yorum).

### İlk 5 saatlik kaydın sonucu

Rapor: [ALLAN_MPU6500_5H_20261212_025715](results/ALLAN_MPU6500_5H_20261212_025715/characterization/report.md)

| Büyüklük | X | Y | Z |
|---|---|---|---|
| Gyro bias, ısınmış ortalama (°/s) | +0.989 | −0.050 | −1.099 |
| Açısal rastgele yürüyüş N (°/√h) | 0.37 | 0.31 | 0.36 |
| Gyro bias kararsızlığı B (°/h) | 12.7 | 9.2 | 13.1 (düşük güven) |
| Hız rastgele yürüyüşü N (m/s/√h) | 0.068 | 0.067 | 0.112 |
| İvme bias kararsızlığı B (µg) | 124 | 113 | 123 |
| Bias rastgele yürüyüşü K | belirlenemedi | belirlenemedi | belirlenemedi |

- Isınma: ilk örnekten yaklaşık 16 dk sonra. **Ölçümden önce 20 dk bekle.**
- Duruşta yeniden ölçülen bias, 60 s'lik statik açı hatasını 88.9°'den 0.27°'ye indirdi; eski sabit bias 2.2°'ye.
  **Bias'ı her kullanımdan önce duruşta ölç**, dosyadaki değeri kullanma.
- Gyro için sıcaklık düzeltmesi kalıcı fayda göstermedi; sisteme uygulanmadı.
- `noise_model.yaml` yalnız **aday** filtre parametreleridir. Bu değerler kaynak bilgisiyle ve SI birimleriyle
  `configs/noise/mpu6500_noise_model.yaml` içinde tutulur ve `calibration.NoiseModel` ile okunur; filtre için
  önerilen değerler hâlâ geçicidir (tek sensör, tek statik kayıt).
- Bunlar durağan sensörün sonuçlarıdır; hareket halindeki konum doğruluğu hakkında bir şey söylemez.

## Kalibrasyon (PC'de ve Pi'de)

Kalibrasyon ham veriye hiç yazılmaz; ham kayıt aynen kalır, kalibrasyon üstüne uygulanır. Ayrıntı:
[calibration/README.md](calibration/README.md) (kullanım, profiller, eksenler, zaman damgası, açılış prosedürü)
ve [CALIBRATION.md](CALIBRATION.md) (deneyler, yöntem, sonuçlar, sınırlamalar).

| Profil | Ne yapar | Durum |
|---|---|---|
| A `raw_baseline` | hiçbir düzeltme yok (karşılaştırma için) | taban çizgisi |
| B `validated_default` | ivmeölçer bias + ölçek (köşegen), her oturumda 30 s duruşta gyro bias; gyro ölçeği 1 | **varsayılan, doğrulandı** |
| C `experimental_gyro_scale` | B + elle dönüşlerden gyro ölçek adayı (0.991975, 1.004855, 1.003110) | deneysel; yalnız açıkça seçilince |

Bağımsız doğrulama: ivme normu hatası SET03'te 0.323 → 0.0145 m/s², eğik duruşlarda 0.360 → 0.0276 m/s²,
IMUSTATICV1'de 0.448 → 0.0182 m/s². Açılış bias'ından sonra durağan z açısı 570 s'de +3.41° (ham: −649°).
Gyro ölçek adayı X'i iyileştirdi, Y ve Z'yi kötüleştirdi; bu yüzden varsayılan ölçek 1.

```powershell
# PC, FORGE-ee493 klasöründe:
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 validate                 # profiller, montaj, gürültü modeli
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 startup-check IMUSTATICV1 # 30 s açılış bias'ı ve duruş denetimi
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 replay IMUSTATICV1        # -> datasets\processed\<id>\<profil>\
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 study -Open               # bütün kalibrasyon analizi + rapor
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 test                      # bütün testler
```

```bash
# Pi, ~/raptor/IMU içinde (sensörü açmaz; kayıt çalışırken de güvenli):
./scripts/calibration.sh validate
./scripts/record.sh --seconds 60 --tag STARTUPCHK01 --mounting "<montaj>" --notes "duruşta açılış denetimi"
./scripts/calibration.sh startup-check STARTUPCHK01      # çıkış kodu 2 = açılış penceresi reddedildi
```

Açılış prosedürü: sensörü besle, **20 dk ısınmasını bekle**, robotu **30 s hiç kıpırdatma**; kalibrasyon
modülü bu pencerede üç eksen gyro bias'ını ölçer ve duruş denetimi geçmezse kalibrasyon vermez
(`startup_failed`). Deney kayıtları ve rolleri (fit / doğrulama / tanı / dışlanan):
`configs/calibration/experiments.yaml`. Fiziksel kalibrasyon deneyleri bu verilerle tamamlandı.

## Klasik strapdown INS (S1)

Kalibre IMU akışından 100 Hz konum, hız ve kuaterniyon tutum hesaplar; isteğe bağlı 15 durumlu hata kovaryansı
(numpy) yayar. Hiçbir yardım yok (ZUPT, ZARU, NHC, UWB yok): sürüklenme bastırılmaz, duruşta hız sıfırlanmaz, z
kırpılmaz. Ayrıntı (çerçeveler, denklemler, zaman damgası politikası, kovaryans, sınırlamalar):
[algorithms/baseline_ins/README.md](algorithms/baseline_ins/README.md). Üretilen rapor:
[results/baseline_ins/report.md](results/baseline_ins/report.md).

```powershell
# PC, FORGE-ee493 klasöründe:
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 replay IMUSTATICV1                  # -> datasets\processed\<id>\baseline_ins\<profil>\
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 evaluate -AllowExperimental -Open   # sentetik + IMUSTATICV1 + dönüşler + PC süre ölçümü
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 test
```

```bash
# Pi, ~/raptor/IMU içinde. Canlı çalıştırıcı DONANIMDA DOĞRULANMADI; ham kaydedici çalışırken başlamaz (aynı I2C kilidi):
./scripts/ins.sh live-sim --covariance off            # simüle sensör, donanım yok
./scripts/stop.sh && ./scripts/ins.sh live --duration-s 600 --covariance off   # 20 dk ısınma, 30 s kıpırdatma
./scripts/ins.sh benchmark --no-covariance             # Pi işlem süresi (henüz ölçülmedi)
```

Sonuçlar (2026-12-13):
- Sentetik (benzetim): 20/20 senaryo geçti, ikinci mertebe yakınsama.
- IMUSTATICV1, profil B (ölçüm, çevrimdışı), 570.55 s duruşta:
  - 20.8 km yatay ve 273 m düşey sürüklenme; tamamı tutum değişiminden yatay düzleme sızan yerçekimi;
  - 3B tutum değişimi 4.587688° (bağımsız hesapla 2e-12° fark);
  - kovaryans temkinli: gerçek hata 0.06-0.46 sigma.
- Dönüş kayıtları: 23 kaydın 14'ü seyredildi. Elle verilen referansa göre profil B ortalama %1.04, profil C %0.65.
- PC süre ölçümü (yalnız bu PC, Pi değil): yalnız seyir 28 µs/örnek, kovaryansla 151 µs/örnek.

## ZUPT/ZARU hata-durumlu INS (S2)

S1'in üzerine nedensel (causal) bir durağanlık algılayıcısı ve iki gerçek Kalman ölçüm güncellemesi ekler:

- **ZUPT:** duruşta hız = 0.
- **ZARU:** duruşta açısal hız = 0. Gyro bias'ını gözlemler.

Hata durumlu (error-state) filtre S1'in 15 durumlu kovaryansını kullanır; Joseph formu, kapılama (gating),
enjeksiyon/sıfırlama uygular. Konum hiçbir zaman sıfırlanmaz, yaw zorlanmaz. `--mode baseline` S1'i bit bit
yeniden üretir.

Eşikler yalnız geliştirme kayıtlarından (altı-yüz kalibrasyonu, set 1-2) türetildi. Değerlendirme kayıtları ayrı
tutuldu.

Ayrıntı (denklemler, gözlenebilirlik, algılayıcı, sınırlamalar):
[algorithms/zupt_zaru_ins/README.md](algorithms/zupt_zaru_ins/README.md). Rapor:
[results/zupt_zaru_ins/report.md](results/zupt_zaru_ins/report.md).

```powershell
# PC, FORGE-ee493 klasöründe:
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 replay IMUSTATICV1 -Mode combined   # baseline | zupt | zaru | combined
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 detect GZVALP90R2                   # yalnız algılayıcı
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 evaluate -Open                      # TAM S2 değerlendirmesi (~15 dk; -IncludeLong ile 5 sa kayıt da)
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 test
```

```bash
# Pi (BU AŞAMADA YAPILMADI; donanım erişimi yoktu). numpy gerekir:
./scripts/zupt.sh live-sim                  # simüle sensör
./scripts/stop.sh && ./scripts/zupt.sh live --duration-s 600   # DONANIMDA DOĞRULANMADI
./scripts/zupt.sh benchmark                 # Pi süresi ölçülmeden iddia yok
```

Sonuçlar (2026-12-13):

- **IMUSTATICV1** (ölçüm, çevrimdışı; S1'de kullanıldığı için regresyon verisi, görülmemiş doğrulama değil),
  570.55 s duruş:

  | mod | yatay | yaw |
  |---|---|---|
  | baseline (S1) | 20.8 km | +3.42° |
  | ZUPT | 7 mm | −0.96° (dikey gyro bias gözlenemez) |
  | ZARU | 725 m (eğim gözlenemez) | +0.035° |
  | ZUPT + ZARU | 7 mm | +0.016° |

  Sert hız sıfırlama (yalnız ablasyon) 0.11 m bırakır.
- **Sentetik** (benzetim, 21 senaryo): duruşlar bulunduğunda sürüklenme kalkar (dur-kalk 121 m → 0.027 m).
  Dürüst başarısızlıklar:
  - sabit hız, sürünme ve çok yavaş dönüş duruş sanılır (IMU bunları ayıramaz);
  - açılıştan sonra 0.075 m/s² ivmeölçer bias'ı, sıcaklık benzeri sürüklenme veya titreşim duruşları gizler.
- **Monte Carlo** (25 koşu): oracle algılayıcıyla filtre temkinli (ANEES/dof 0.70). Gerçek algılayıcıyla 7 koşuda
  duruşların çoğu kaçırılır: çekilen düşey ivmeölçer bias'ı 0.042 m/s² norm eşiğine ulaşıyor. Bunlardan 1'i
  19 sigma ile bitiyor.
- **Dönüş kayıtları:** 23 kaydın 14'ü; dönüş açısı S1 ile aynı. Hareketten sonra hız 1-7 mm/s'ye döner (S1:
  2-19 m/s). Konum doğruluğu iddiası yok.
- **5 saatlik ALLAN kaydı** (gürültü modelinin kaynağı; bağımsız kanıt değil): 0.56 m yatay, −0.05° yaw.
- **PC süre ölçümü** (yalnız bu PC, Pi değil): birleşik mod 234 µs/örnek ortalama, p99 674 µs.

## NHC destekli hata-durumlu INS (S3)

`algorithms/nhc_ins/`: S2 ZUPT/ZARU ESKF'ye diferansiyel sürüşlü robot için holonomik olmayan kısıt (NHC) eklendi. Gövde çerçevesi x ileri, y sol, z yukarı; kısıt noktasının gövde hızı `v_c = C^T v_N + w x l` için yanal (y) ve dikey (z) bileşen yaklaşık sıfır kabul edilir, ileri (x) serbesttir. Gerçek Kalman güncellemesi (analitik Jacobian, ki-kare kapısı, düzeltme enjeksiyonu, kovaryans sıfırlama); hız, yükseklik, konum veya yaw doğrudan yazılmaz. Modlar: `nhc`, `nhc_zupt`, `nhc_zaru`, `nhc_zupt_zaru` (varsayılan); NHC kapalıyken çıktı S2 ile birebir aynıdır. Yapılandırma: `configs/ins/nhc_ins.yaml` (durum `candidate`; sigma 0.02 m/s ve eşikler yalnızca sentetik geliştirme tohumlarıyla ayarlandı; montaj ve kol uzunluğu doğrulanmamış varsayım). NHC modlarında ZUPT hız koruması: tahmini hız 0.2 m/s üstündeyse ZUPT atlanır (sabit hız belirsizliği), 10 s duruştan sonra koruma kalkar. Ayrıntılar, sonuçlar ve sınırlamalar: [algorithms/nhc_ins/README.md](algorithms/nhc_ins/README.md); rapor: [results/nhc_ins/report.md](results/nhc_ins/report.md); geçmiş: [HANDOFF.md](algorithms/nhc_ins/HANDOFF.md).

Öne çıkan sonuçlar (simülasyon): kare yol + duruşlar yatay RMSE S2 3.22 m -> NHC+ZUPT+ZARU 0.04 m; sürekli virajlar 3.78 -> 0.09 m. Gerçek yanal kayma (V2) altında S1'den kötü (1.53 vs 0.88 m). Monte Carlo (25 koşu, çalışma zamanı dedektörü) ANEES/dof 0.67 (S2 8.4). PC: ~0.23 ms/örnek (100 Hz bütçesi 10 ms); Pi ölçülmedi.

```bash
python -m unittest tests.test_nhc_ins tests.test_nhc_s32 -v     # 31 odaklı test (~30 s)
python -m algorithms.nhc_ins evaluate                           # tam değerlendirme (~35 dk; 5 saatlik kayıt isteğe bağlı: --include-long)
.\scripts\nhc.ps1 live-sim                                       # simüle sensörle canlı (donanım yok)
```

## RINS-W (S4, kısmen uygulandı)

`algorithms/rins_w/`: Brossard vd. (IROS 2019) RINS-W'nin **orijinal kodu** (commit 35fa92c, MIT lisansı) `upstream/` altına küçük ve işaretli bir yamayla alındı: invaryant EKF (`iekf.py`) ve sıfır-hız CNN dedektörü (`IMUNet`). RAPTOR kodu bunları sarmalar: örnek örnek nedensel filtre (upstream `forward` ile 1e-12 içinde aynı), isteğe bağlı kol uzunluğu, mevcut kalibrasyon (profil B), montaj, zaman damgaları ve boşluk işleme. Gövde çerçevesi x ileri, y sol, z yukarı (upstream ile aynı). Yapılandırma: `configs/ins/rins_w.yaml` (durum `experimental`).

**Önemli:** RAPTOR için eğitilmiş dedektör ağırlığı **yok**. Upstream KAIST ağırlıkları manyetometre girdisi istediği için MPU6500 ile uyumsuz ve reddedilir. Varsayılan `auto` modu S2 kural tabanlı dedektörü **açıkça etiketli sezgisel yedek** olarak kullanır (`zupt_source=heuristic_fallback`, metadata'da uyarı); bu çıktılar RINS-W sonucu değildir. S4.2'de (yalnız **sentetik**) pilot bir 6 eksenli IMUNet eğitildi; test yörüngelerinde F1 0,13 (sezgisel 0,34) ve 16 adlandırılmış senaryonun 14'ünde hiç ZUPT üretmedi, bu yüzden varsayılan değişmedi. Aynı ham girdilerde medyan yatay RMSE: S1 20,5 m, S2 1,37 m, S3 0,32 m, S4 sezgisel 1,45 m, S4 öğrenilmiş 5,4 m, S4 gerçek duruşlarla 0,23 m. Rapor: [results/rins_w/report.md](results/rins_w/report.md); sonraki adımlar: [HANDOFF.md](algorithms/rins_w/HANDOFF.md). Ağırlıklar Git'te değil (model kartı ve SHA-256 `results/rins_w/` altında). Kaynak ve değişiklikler: [PROVENANCE.md](algorithms/rins_w/PROVENANCE.md). torch gerekir (yalnız PC'de denendi).

```bash
python -m unittest tests.test_rins_w -v                          # 29 odaklı test (~80 s)
python -m unittest tests.test_rins_w_evaluation -v               # S4.2 araçları, 5 test
python -m analysis.rins_w_evaluation evaluate                    # S4.2 sentetik değerlendirme (~16 dk, pilot ağırlık gerekir)
python -m algorithms.rins_w live --simulate --fast               # simüle canlı (donanım yok)
python -m algorithms.rins_w replay KAYIT --out CIKTI_KLASORU      # ham kayıt üzerinde
```

## Ortak S1-S5 karşılaştırması

`analysis/comparative_evaluation/`: sekiz varyant aynı ham girdi, kalibrasyon, başlangıç durumu ve aralıklarla
karşılaştırılır (12 yeni sentetik tohum, önceki geliştirme senaryoları ayrı, 4 gerçek kayıt). Sonuç ve S6 önerisi:
[results/comparative_evaluation/report.md](results/comparative_evaluation/report.md),
[review.md](results/comparative_evaluation/review.md). Yeni tohumlarda medyan yatay ATE: S3 yalnız NHC 0.71 m,
S5 öğrenilmiş 0.90 m, S3 birleşik 1.13 m, S4 sezgisel 1.55 m; eşli karşılaştırmada hiçbir öğrenilmiş varyant S3'ten
tutarlı biçimde iyi değil. Yalnız sentetik ve PC kanıtı.

## S6 hibrit yalnız-IMU INS

`algorithms/hybrid_ins/` ([rapor](results/hybrid_ins/report.md), [README](algorithms/hybrid_ins/README.md)):
S3 çekirdeği değişmeden kullanılır; ZUPT bir durma tutarlılık korumasının arkasında, ZARU kendi jiroskop
dedektörüyle, NHC yalnız kabul edilmiş ZUPT'a ertelenerek çalışır. Öğrenilmiş S5 kovaryansı ve S4 durma vetosu
isteğe bağlıdır ve varsayılan olarak kapalıdır. 24 yeni sentetik tohumda medyan yatay ATE: S6 0.255 m, S3 yalnız NHC
0.501 m, S3 birleşik 0.682 m; yanlış ZUPT 277'ye karşı 1274. Kovaryans tutarlılığı ölçütü geçilemedi, önerilen
kestirici S3; UWB füzyonu için çekirdek `configs/ins/hybrid_ins_s3_nhc.yaml` (S6 arayüzü arkasında S3 yalnız NHC).

```bash
python -m algorithms.hybrid_ins validate
python -m algorithms.hybrid_ins replay KAYIT
python -m algorithms.hybrid_ins live --simulate --duration-s 60
python -m algorithms.hybrid_ins benchmark
python -m algorithms.hybrid_ins evaluate all --workers 4
```

```bash
python -m analysis.comparative_evaluation --workers 4           # tam karşılaştırma (~15 dk; S4 ağırlıkları models/rins_w/s42 altında gerekir)
```

## AI-IMU ölü hesaplama (S5)

`algorithms/ai_imu/`: Brossard vd. (IEEE T-IV 2020) AI-IMU. Değiştirilmemiş upstream kaynak
(`third_party/ai-imu-dr`, MIT, sabit commit; Git dışında) IEKF'yi, Lie grubu matematiğini ve kovaryans ağlarını
sağlar; S1 ön ucu (kalibrasyon, montaj, seviyeleme, zaman damgası ve boşluk politikası) aynen kullanılır. Ağın
nedensel (gelecek örnek kullanmayan) sürümü, numpy-only çalışma zamanı, `fixed` / `learned` modları ve SHA-256 ile
doğrulanan model paketleri eklendi. Model ağırlıkları ve sentetik eğitim verisi Git'e girmez
([models/ai_imu/README.md](models/ai_imu/README.md)). Ayrıntılar ve sonuçlar:
[algorithms/ai_imu/README.md](algorithms/ai_imu/README.md), [results/ai_imu/report.md](results/ai_imu/report.md).

- **Ayrılmış 20 sentetik yörüngede yatay ATE (medyan):** S5 öğrenilmiş 0.63 m, S5 sabit 1.36 m, S3 yalnız NHC
  0.45 m, S3 NHC+ZUPT+ZARU 0.15 m, S1 4.63 m. Öğrenilmiş kovaryans sabitten iyi (20'de 12; kayma, yavaş hareket,
  sabit hız), S3'ten kötü.
- **Statik 10 dk kayıt:** ZUPT olmadığı için S5 3.1-3.4 km kayar (S3 0.006 m).
- **PC süre ölçümü** (Pi değil): S5 sabit 814 µs, öğrenilmiş 952 µs ortalama/örnek.

```bash
python -m unittest tests.test_ai_imu -v                         # 22 odaklı test (~30 s; torch testleri torch yoksa atlanır)
python -m algorithms.ai_imu evaluate                            # tam değerlendirme (~12 dk, 8 işçi)
python -m algorithms.ai_imu live --simulate --profile A --duration-s 45   # simüle sensörle canlı (donanım yok)
```

## Donanım

| MPU6050 kartı | Raspberry Pi 4 |
|---|---|
| VCC | 3.3 V, pin 1 |
| SDA | GPIO2, pin 3 |
| SCL | GPIO3, pin 5 |
| GND | GND, pin 6 |
| AD0 | GND (adres 0x68) |

I2C bus 1, 100 kHz (device tree'den okundu). **Not:** forge-pi'deki kart WHO_AM_I = **0x70** veriyor, yani
içindeki yonga MPU6500 tipinde (MPU6050 0x68 verir). Kayıt programı modeli WHO_AM_I'den tanır ve o modelin
sabitlerini kullanır (FIFO 512 B, sıcaklık = raw/333.87 + 21 °C, ivmeölçer süzgeci ACCEL_CONFIG2); deney
kimliğinde ve metadata'da bulunan model yazar (`ALLAN_MPU6500_...`). Gerçek bir MPU6050 (0x68) takılırsa
kod değişmeden onun sabitleriyle çalışır.

## Sensör ayarları (configs/mpu6050.yaml)

| Ayar | Değer | Register |
|---|---|---|
| Örnekleme | 100 Hz nominal = 1 kHz / (1 + 9) | SMPLRT_DIV = 9 |
| Sayısal alçak geçiren süzgeç | DLPF_CFG = 3 (MPU6500: gyro 41 Hz / 5.9 ms; MPU6050: accel 44 Hz, gyro 42 Hz) | CONFIG = 0x03 |
| İvmeölçer süzgeci (yalnız MPU6500) | A_DLPF_CFG = 3: 41 Hz / 11.8 ms | ACCEL_CONFIG2 = 0x03 |
| Aralık | ±2 g (16384 LSB/g), ±250 °/s (131 LSB/(°/s)) | ACCEL_CONFIG = 0, GYRO_CONFIG = 0 |
| Saat | X jiroskop PLL | PWR_MGMT_1 = 0x01 |
| FIFO | ivme xyz + sıcaklık + jiro xyz, 14 baytlık paket | FIFO_EN = 0xF8, USER_CTRL = 0x40 |
| Taşma bildirimi | FIFO_OFLOW | INT_ENABLE = 0x10 |
| Yazılım işlemesi | yok: süzgeç, kalibrasyon, bias, yerçekimi düzeltmesi kapalı | — |

Her başlangıçta sensör DEVICE_RESET ile sıfırlanır (başka programın bıraktığı ofset kalmaz), sonra her
register yazılır ve geri okunur; tek bir uyuşmazlık kaydı durdurur. Okunan değerler, sensörün başlangıçtaki
(hiç yazılmadan önceki) register'ları ve fabrika register parmak izi metadata'ya girer. Kaynaklar:
`drivers/mpu6050.py` başındaki notlar (MPU-6000/6050 register map rev 4.0; MPU6500 için aynı register
setine sahip MPU-9250 register map rev 1.4 ve Linux sürücüsü, çünkü MPU-6500 belgesi indirilemedi).
FIFO'nun 512 bayt olduğu bu sensörde ölçüldü (`scripts/hw_check.sh`).

## Veri toplama mimarisi

```
MPU (FIFO 100 Hz) --I2C--> FifoReader (20 ms'de bir: INT_STATUS, FIFO_COUNT, 2 paketlik blok okuma)
        |  taşma / hizasızlık / I2C hatası -> FIFO reset + boşluk kaydı, sahte örnek yok
        v
 TimestampManager (sample_id, t_nominal_ns, t_host_read_ns, boşluk tahmini, etkin hız)
        |  sınırlı kuyruk (~120 s)
        v
 CsvWriter iş parçacığı (1 s flush, 10 s fsync)  -> imu_raw.csv
 EventLog -> events.log      recorder.log      run/current.json (2 s'de bir durum)
```

- FIFO okuma ile disk yazma ayrı iş parçacıklarında: SD kart takılsa da FIFO okunmaya devam eder.
- Bellek sınırlı: istatistikler akan toplamlarla, kuyruk sabit boyutlu.
- Taşma, I2C hatası, kısmi paket, hizasızlık (bayt sayısı ve sıcaklık sürekliliği), durma, sensörün
  ayarını kaybetmesi (her 60 s register kontrolü), doygunluk (±32767), disk alanı ve FIFO doluluğu izlenir;
  sayılar `summary.json` ve `status.sh` çıktısındadır.
- SIGINT, SIGTERM, SIGHUP: temiz kapanış (kalan FIFO okunur, dosyalar kapanır, özet ve checksum yazılır).
- Aynı sensöre ikinci program erişemez: `/tmp/raptor-i2c-1-0x68.lock` kilidi (imu_odometry ve fusion
  programlarıyla ortak) ve isimle süreç taraması.
- Var olan kayıt hiçbir zaman silinmez veya üzerine yazılmaz (klasör ve CSV "yalnız yeni" kipinde açılır).

## Kurulum

Pi'de kurulum yapıldı (`~/raptor/IMU`, 2026-12-12). Kodu güncellemek için PC'de, repo kökünde:

```powershell
.\MehmetAliAkinci\raptor\IMU\scripts\deploy.ps1          # kod + setup.sh; veri, sonuç ve run/ dosyalarına dokunmaz
.\MehmetAliAkinci\raptor\IMU\scripts\deploy.ps1 -Test    # ayrıca Pi'de yazılım testleri
```

Pi tarafında `scripts/setup.sh`: eksik apt paketlerini kurar (tmux, i2c-tools, python3-smbus, python3-yaml),
`.venv` oluşturur (`--system-site-packages`, çünkü smbus yalnız apt'tan gelir; pip gerekmez), klasörleri
açar. Bağımlılıklar: [requirements.txt](requirements.txt). Deploy, `BUILD_INFO.json` ile commit numarasını
Pi'ye yazar; her kayıt bu commit'i ve kaynak dosyaların SHA-256 özetini metadata'ya koyar.

## Beş saatlik kaydı başlatma

1. Sensörü sabitle (bant/kelepçe), kabloların çekilmediğinden emin ol; masaya dokunulmayacak, titreşimsiz bir
   yer seç. Ortam sıcaklığını not et.
2. Pi'ye bağlan ve kontrol et (sensöre yazmaz): `cd ~/raptor/IMU && ./scripts/preflight.sh`
   Hepsi PASS/INFO, WHO_AM_I satırı WARN (0x70) olabilir. FAIL varsa kayıt başlamaz.
3. Başlat (montajı yazmak önerilir):
   ```bash
   ./scripts/record.sh --hours 5 --mounting "masada düz, z yukarı, x pencereye; bantla sabit"
   ```
4. "RECORDING STARTED" ve bitiş saatini gör. Bağlantıyı kapat; PC'yi kapatabilirsin.

Seçenekler: `--start-condition unknown|warm|cold`, `--sensor-power-on <ISO zaman>|boot`,
`--unpowered-before-min N`, `--notes "..."`, `--sensor-label IMU-A`, `--tag ALLAN` (varsayılan).
Kısa deneme: `./scripts/record.sh --minutes 5 --tag SMOKE`.

## Soğuk başlangıç (cold start) deneyi

Isınma geçişini (warm-up drift) ölçmek için sensör ortam sıcaklığındayken enerjilenmeli ve kayıt hemen
başlamalı. Sensör Pi'nin 3.3 V'undan beslendiği için:

1. Pi'nin güç kablosunu **çek** (yazılımla yeniden başlatma 3.3 V'u kesmeyebilir). En az 30-60 dk enerjisiz
   bekle; ortam sıcaklığını not et.
2. Gücü tak; Pi açılınca (1-2 dk) bağlan ve **başka hiçbir IMU programı çalıştırmadan**:
   ```bash
   cd ~/raptor/IMU && ./scripts/record.sh --hours 5 --start-condition cold --sensor-power-on boot --unpowered-before-min 60
   ```
   `boot`: "sensör Pi ile birlikte enerjilendi" beyanıdır; açılış zamanı `/proc/uptime`'dan alınır. Elle
   takıldıysa saati ver: `--sensor-power-on 2026-12-12T22:05:00`.

Program `cold` etiketini yalnız şu durumda kabul eder: enerjilenme zamanı verilmiş, sensörün register'ları
hâlâ açılış değerlerinde (açılıştan beri hiçbir program sensörü ayarlamamış) ve enerjilenmeden kayda en fazla
300 s geçmiş. Aksi halde başlamayı **reddeder**; ısınmış sensör cold olarak etiketlenemez. Enerjilenme zamanı
verilmezse metadata açıkça "UNKNOWN time between sensor power-on and recording start" yazar ve etiket
`unknown` kalır. `preflight.sh` sensörün açılıştan beri ayarlanıp ayarlanmadığını gösterir. (Bu geceki ön
testlerden sonra sensör ayarlı ve sıcak: bu gece Pi'nin gücü kesilmeden alınan kayıt `unknown`/`warm`dır.)

## Bilgisayar kapalıyken kayıt

`record.sh` kaydı tmux oturumunda başlatır. 2026-12-12'deki 5 dakikalık ön testte kayıt başlatan SSH
bağlantısı kapatıldı ve dakikalarca hiç bağlantı yokken kayıt kesintisiz sürdü ve kendiliğinden bitti
(Ubuntu varsayılanı `KillUserProcesses=no`; tmux sunucusu başlatan oturumun kapsamında yaşamaya devam eder).
Kayıt sırasında canlı izlemek: `tmux attach -t raptor-imu`, ayrılmak: `Ctrl-b` sonra `d`. tmux içinde
`Ctrl+C` kaydı (temiz biçimde) durdurur.

## Kayıt durumunu kontrol etme

`./scripts/status.sh` çalışan kayıt için: geçen/kalan süre, örnek sayısı, son dakikadaki hız, tahmini kayıp,
boşluk, FIFO taşması/reset, I2C hatası, yazıcı kuyruğu, FIFO en yüksek doluluğu, sensör ve CPU sıcaklığı,
boş disk. Kayıt yoksa son kayıtların sonucunu gösterir (`clean`, `complete_with_data_loss`, `incomplete`,
veya "NOT CLOSED"). Durum 15 s'den uzun güncellenmezse uyarır.

## Sabah verileri bilgisayara aktarma

PC'de, `FORGE-ee493` klasöründe PowerShell:

```powershell
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1                                   # en son tamamlanmış ALLAN kaydı
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1 -List                             # Pi'deki bütün kayıtlar
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1 -ExperimentId ALLAN_MPU6500_5H_20261212_221500
```

Betik: anahtarlı SSH (`~/.ssh/raptor_logger`, BatchMode) ile Pi'deki kayıtları listeler, seçilen deney
kimliğini gösterir, hâlâ kaydediliyorsa durur, checksum'ları **Pi'de** doğrular, dosyaları
`datasets/raw/static/<id>.partial/` içine kopyalar, checksum'ları **PC'de** yeniden doğrular, sonra klasörü
`datasets/raw/static/<id>/` olarak adlandırır ve dosyaları salt okunur yapar. Ardından doğrulama raporunu
`results/<id>/validation.json`'a yazar ve `datasets/manifest.json`'u günceller. Var olan bir yerel kopyanın
üzerine yazmaz; Pi'de hiçbir şey silmez. Python bulunamazsa veri yine doğrulanmış olarak kaydedilir,
yalnız rapor ve manifest atlanır.

## Hata durumunda

| Durum | Ne yapmalı |
|---|---|
| `record.sh` "Not started" | FAIL satırını oku. Sensör yanıt vermiyorsa: kablolar, `i2cdetect -y 1` (68 görünmeli). |
| "sensor ... in use by another program" | Başka bir IMU programı (fusion, live.py) açık; onu kapat. |
| "A tmux session 'raptor-imu' already exists" | `./scripts/status.sh`; kayıt bitmişse ama oturum kaldıysa `tmux kill-session -t raptor-imu`. |
| status: "not updated for N s" | Kayıt takılmış olabilir: `tail datasets/raw/static/<id>/recorder.log`; `./scripts/stop.sh`. |
| status: FIFO overflows / gaps > 0 | Kayıt sürer; kayıplar summary'de listelenir. Pi'nin yükünü (başka program) kontrol et. |
| Elektrik kesildi | Klasörde `summary.json` yoktur; kayıt **tamamlanmış sayılmaz**. Pi açılınca: `.venv/bin/python -m analysis.validate_dataset datasets/raw/static/<id> --recover-interrupted` (complete=false, recovered=true özet + checksum ekler, CSV'ye dokunmaz; kesik son satır raporlanır). Sonra `download.ps1 -ExperimentId <id>`. |
| Disk dolmak üzere | 300 MB altında kayıt kendiliğinden temiz durur (`disk_low`). 5 saatlik kayıt yaklaşık 250 MB. |
| download.ps1 "Cannot reach the Pi" | Tailscale iki tarafta açık mı; `ssh -i $HOME\.ssh\raptor_logger raptor@100.67.246.121`. |

## Veri bütünlüğü kontrolü

```bash
cd ~/raptor/IMU   # veya PC'de MehmetAliAkinci/raptor/IMU
python -m analysis.validate_dataset datasets/raw/static/<id> --static-checks
python -m analysis.basic_statistics datasets/raw/static/<id>          # results/<id>/ altına özet ve dakikalık ortalamalar
(cd datasets/raw/static/<id> && sha256sum -c checksums.sha256)        # Linux
```

## Ön test sonuçları (2026-12-12, forge-pi, gerçek sensör)

| Aşama | Sonuç |
|---|---|
| A: yazılım testleri | 69 test; PC (Windows, Python 3.11) 66 geçti + 3 POSIX sinyal testi atlandı; Pi (Python 3.14) 69/69 geçti |
| B: donanım | i2cdetect 0x68; WHO_AM_I 0x70; bütün register'lar geri okundu; FIFO 512 B'de doldu ve taşma bayrağı kuruldu, reset sonrası temizlendi; 10 s canlı veri, taşma 0, I2C hatası 0 |
| C: 60 s kayıt | 6005 örnek, etkin 100.09 Hz, taşma 0, I2C hatası 0, CSV/checksum geçerli; gyro ortalama +0.94/+0.02/−0.93 °/s (std 0.05 °/s); T 29.4-29.5 °C; \|a\| = 10.31 m/s² (uyarı: kalibrasyonsuz) |
| D: 5 dk kayıt (tmux) | 30028 örnek, 100.09 Hz, kayıp/taşma/I2C hatası 0, kendiliğinden durdu, checksum ve doğrulama PASS. Başlatan SSH kapatıldı; kayıt dakikalarca hiç bağlantı yokken sürdü |
| Durdurma ve eşzamanlılık | ikinci `record.sh`, doğrudan ikinci kayıt programı ve `hw_check.sh` reddedildi; çalışan klasörde doğrulama `IN_PROGRESS`, kurtarma reddedildi; `stop.sh` 10 s'de temiz durdurdu (1051 satır, özet + checksum geçerli, `incomplete`) |
| İndirme | `download.ps1 -ExperimentId SMOKE_MPU6500_5M_...`: Pi ve PC checksum OK, manifest güncellendi; ikinci çalıştırmada üzerine yazmadı |

Bir ön test hatası buldu ve düzeltildi (ayrıntı [LOG.md](LOG.md)): reddedilen ikinci başlatma çalışan kaydın
`run/current.json` dosyasını siliyordu. Bu yüzden `--recover-interrupted` canlı bir klasöre özet ve
checksum yazabildi. Pi'deki `SMOKE_MPU6500_10M_20261212_010853` klasörü o testten kaldı: checksum'ları
tutmuyor ve bilerek silinmedi (bir test kaydı, veri değil).

## Bilinen sınırlamalar

- Ham kayıtlar kalibrasyonsuzdur (hareketsiz |a| ≈ 1.051 g, gyro bias ≈ ±1 °/s); kalibrasyon `calibration/` ile
  sonradan uygulanır. Doğrulanmayanlar: tam gyro kalibrasyon matrisi, ivmeölçer eksenler arası duyarlılık,
  robottaki montaj yönü (birim matris varsayıldı), hareket halindeki doğruluk ([CALIBRATION.md](CALIBRATION.md), bölüm 8).
- MPU'nun donanım zaman damgası yok; `t_nominal_ns` örnek sayısıdır, `t_host_read_ns` okuma zamanıdır.
  Boşluk büyüklükleri Pi saatinden tahmindir (±1 örnek).
- MPU6500 register ayrıntıları MPU-9250 belgesinden ve Linux sürücüsünden doğrulandı (MPU-6500 register
  haritası indirilemedi); FIFO boyutu donanımda ölçüldü. Elektriksel değerler için MPU-6500 ürün belgesi
  (rev 1.3) karakterizasyon raporunda kullanıldı.
- İlk 5 saatlik kayıtta sensör önceden soğutulup yeniden enerjilendirildi, ama enerjilenme saati yazılmadı:
  ilk örneğe kadar geçen süre **bilinmiyor**. Sonraki kayıtlarda `--sensor-power-on` kullan.
- Pi'nin gücü kesilirse kayıt eksik kalır; son ~10 s ve kesik son satır kaybolabilir. UPS yok.
- Ham veri Git'te değil; uzun süreli yedek (Drive/LFS) henüz yok: tek kopyalar Pi ve PC'dedir.
- Strapdown INS (S1) yardımsızdır: duruşta bile dakikalar içinde kilometrelerce sürüklenir. Canlı çalıştırıcı
  donanımda doğrulanmadı, Pi'deki işlem süresi ölçülmedi, hareketli robot için yer gerçeği verisi yok (S7).
- ZUPT/ZARU (S2):
  - yalnız duruşlarda yardım eder; konum ve yaw gözlenemez;
  - sabit hızlı hareket duruşla karıştırılabilir;
  - eşikler masa üstü kayıtlardan geldi: robot titreşiminde yeniden türetilmeli;
  - ivmeölçer norm testi kalibrasyon kalitesine bağlıdır (düşey bias > 0.042 m/s² tüm duruşları gizler).

  Canlı ve hareketli doğrulama yapılmadı.
- Gece `unattended-upgrades` çalışabilir (Pi'de etkin; otomatik yeniden başlatma ayarı kapalı); disk/CPU
  yükü FIFO'yu taşırırsa kayıp sayılır ve raporlanır.
