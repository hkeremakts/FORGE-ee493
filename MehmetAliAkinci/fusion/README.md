# UWB + IMU füzyon çalışma alanı

> **Durum (10 Aralık 2026, aşama 2):** Ortak zaman tabanı, oturum kaydı ve donanımsız replay hazır. Tahminciler (IMU-only, füzyon) ve harita sayfası sonraki aşamalarda eklenecek. Hiçbir parça henüz Pi'de veya gerçek sensörle çalıştırılmadı.

IMU ve UWB etiketi aynı Pi'de, **tek monotonik saatle** okunur; her ölçüm ham hâliyle ve bütün zaman damgalarıyla tek bir oturum klasörüne yazılır. Aynı kayıt PC'de donanımsız tekrar oynatılır ve aynı sonucu verir.

## Komutlar (bu klasörden: `MehmetAliAkinci/fusion`)

| Ne | Nerede | Komut |
|---|---|---|
| Kayıt (sayfasız, yalnız terminal) | Pi, SSH | `python3 fusion_cli.py record --test static --repeat 1` (Ctrl+C ile biter) |
| Kayıtlı oturumları listele | PC veya Pi | `python fusion_cli.py sessions` |
| Replay ile kaydın birebir tekrarlandığını doğrula | PC | `python fusion_cli.py check data/sessions/<oturum>` |
| Ölçülen bitiş referansını gir | PC veya Pi | `python fusion_cli.py reference data/sessions/<oturum> --x 1.02 --y 0.01 --yaw 0.5 --how "metre"` |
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

Mimari, zamanlama politikası ve kayıt biçimi: [DESIGN.md](DESIGN.md) (İngilizce).
