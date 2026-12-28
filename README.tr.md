# İstanbul Baraj Doluluk Tahmini

[Canlı sayfa](https://huggingface.co/spaces/ibrahimdmr58/istanbul-reservoir-forecast) · [Modeller](https://huggingface.co/ibrahimdmr58/istanbul-reservoir-forecast) · [Veri kümesi](https://huggingface.co/datasets/ibrahimdmr58/istanbul-reservoir-forecast) · [Kaggle](https://www.kaggle.com/datasets/ibrahimdmr/istanbul-reservoir-levels) · [English](README.md) · [Model kartı](MODEL_CARD.md) · [Veri kaynakları](DATA_SOURCES.md)

25 yıllık açık veriyle İstanbul barajlarının yarınki, önümüzdeki 7 günkü ve 30-90 gün sonraki doluluğunu tahmin eder.
Web sayfası her günün tahminini, sonradan açıklanan ölçümle karşılaştırır.

![İstanbul barajlarının günlük doluluğu, 2000-2026](reports/figures/occupancy_history.png)

![Ertesi gün tahmini ve ölçülen değer](reports/figures/daily_recent.png)

## Sonuçlar

Ortalama mutlak sapma, yüzde puan; düşük değer daha iyidir. Her yıl, yalnızca önceki yılların verileriyle eğitilen bir modelle tahmin edilmiştir.

| Sınama dönemi | Yöntem | 1 gün | 30 gün | 60 gün | 90 gün |
|---|---|---|---|---|---|
| 2019 - Şubat 2024 | **Model** | **0,10** | **3,8** | **6,1** | **9,4** |
| | Mevsim değişimi | – | 4,7 | 8,1 | 10,9 |
| | Referans (değişim yok) | 0,28 | 7,4 | 13,8 | 19,0 |
| Nisan - Aralık 2026 | **Model** | **0,23** | **6,5** | 17,2 | 24,9 |
| | Mevsim değişimi | – | 8,1 | **15,9** | **19,3** |
| | Referans (değişim yok) | 0,43 | 11,0 | 20,4 | 20,5 |

2026'da 60 ve 90 günlük tahminler başarısız olmuştur: sonbahar, 2000 yılından bu yana en yağışlı sonbahardır ve model bu artışı öngörememiştir.

![Uzun vadeli tahminin iki basit yöntemle karşılaştırması](reports/figures/long_range_error.png)

## Demo

[Canlı sayfa](https://huggingface.co/spaces/ibrahimdmr58/istanbul-reservoir-forecast) ya da `demo/index.html` dosyası tarayıcıda açılır. Kurulum, sunucu ya da günlük komut gerekmez; internet bağlantısı yeterlidir.

- Bugünün ölçümü açıklandıysa: bugünün ölçülen değeri, bugün için üretilen tahmin ve yarının beklenen değeri.
- Açıklanmadıysa: son ölçüm, o güne ait tahmin ve bugünün beklenen değeri.
- Ayrıca hava tahminlerine dayanan 7 günlük tahmin, baraj bazında tahminler, 90 günlük tahmin, hava senaryoları ve ilçelere göre su tüketimi.
- Sağ üstteki düğmelerle Türkçe ve İngilizce, açık ve koyu tema arasında geçiş yapılır.

## Pipeline

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
reservoir-forecast run
```

Bu komut veriyi indirir, temizler, denetler, modelleri eğitip sınar ve sayfayı günceller.
Yalnızca kodu ya da girdisi değişen adımlar çalışır; tamamı yaklaşık iki dakika sürer. Bütün komutlar İngilizce README'de.

## Otomatik çalışma

Güncelleme işleri GitHub Actions ile kendiliğinden yürütülür:

- **Her gün** ertesi günün tahmini, ölçüm açıklanmadan önce kaydedilir.
- **Her ayın 28'inde** veriler indirilir, modeller yeni ölçümlerle yeniden eğitilir ve testler çalışır. Yeni model belirgin biçimde kötüyse eskisi kalır.
- **Her değişiklikten sonra** sayfa, modeller ve temiz veri Hugging Face'te yenilenir.

## Docker

```powershell
docker build -t reservoir-forecast .
docker run --rm -p 8080:8080 reservoir-forecast
```

Sayfa http://localhost:8080 adresinde açılır.

Kod [MIT lisanslıdır](LICENSE). Veriler kendi kaynaklarının lisansına bağlıdır: [DATA_SOURCES.md](DATA_SOURCES.md).

İSKİ'nin resmî bir hizmeti değildir.
