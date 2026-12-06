# Eğitimden sonra dış test için çok sınıflı suç/anomali veri setleri (araştırma notu)

**Tarih:** 06.12.2026 **Hedef:** H2 (genellenebilirlik), H3/H4 (açıklama değerlendirmesi)
**Durum:** Araştırıldı. Hiçbir veri seti indirilmedi; eğitimde kullanılmayacak.

## Neden gerekli?

Model UCF-Crime'ın resmî 4 katlı bölmesiyle eğitilip test ediliyor. Ancak aynı veri setinin test kümesi, kameralar, çekim kalitesi ve kaynak açısından eğitime benziyor. Modelin **başka kaynaktan gelen** videolarda da suç türünü tanıyıp tanımadığını görmek için eğitimden sonra bir **dış test** yapılacak. Bunun için UCF-Crime sınıflarıyla örtüşen çok sınıflı veri setleri araştırıldı.

## Bulunan veri setleri

| Veri seti | Büyüklük | Sınıflar | Bizim sınıflarla örtüşme | Uygunluk |
|---|---|---|---|---|
| **XD-Violence** (ECCV 2020) | 4.754 kırpılmamış video; train 3.954, test 800 (500 şiddet + 300 normal) | Abuse, Car Accident, Explosion, Fighting, Riot, Shooting | 5 sınıf: Abuse, RoadAccidents, Explosion, Fighting, Shooting (+ Normal) | **Birinci aday.** Yalnız resmî test kümesi kullanılır. Riot sınıfı bizde yok, dışarıda bırakılır. |
| **MSAD** (NeurIPS 2024) | 720 video, 14 sahne, çok sayıda kamera açısı, farklı ışık ve hava | 55 anomali türü; örnekler: Assault, Explosion, Fighting, Fire, Robbery, Shooting, Traffic accident, Vandalism | 7 sınıf: Assault, Explosion, Fighting, Robbery, Shooting, RoadAccidents, Vandalism | **İkinci aday.** Sahne çeşitliliği, sağlamlık ölçümü için iyi. |
| **CUVA** (CVPR 2024) | 1.000 gerçek video, 10 ana / 42 alt anomali türü | Ne oldu, neden oldu, nasıl gelişti metin açıklamaları | Sınıf eşlemesi kısmi | **H3/H4 için.** Modelin ürettiği Türkçe gerekçenin insan açıklamasıyla karşılaştırılması. Lisans CC BY-NC-SA 4.0, erişim form ile. |
| **SCVD** (Smart-City CCTV Violence) | Gerçek CCTV klipleri | Violence, Weaponized-Violence, Normal | Kaba eşleme: Shooting/Robbery (silahlı) ve Fighting/Assault | Yardımcı. Yalnız ikili ya da üçlü ölçüm için. |
| **UBnormal** (CVPR 2022) | 543 sentetik video (Cinema4D), 22 anomali türü | Açık küme: eğitim ve test anomali türleri ayrık | Suç sınıfı değil | Sınıflandırma için **uygun değil**. Yalnız "Emin değilim" davranışını (H4) sınamak için düşünülebilir. |
| Kaggle/HF'deki "UCF-Crime" kare setleri | UCF-Crime videolarından çıkarılmış kareler | Aynı 14 sınıf | Aynı videolar | **Kullanılmaz: doğrudan sızıntı.** Bizim train videolarımızın kareleri. |

## Kullanım kuralları (sızıntı olmasın diye)

1. Dış veri setleri **yalnız eğitim ve ayar seçimi bittikten sonra**, ana testle aynı kurallarla ve **bir kez** kullanılır. Ayar seçimine girmez.
2. Kullanmadan önce bütün dış videolar mevcut 1.048 videoyla **pHash kopya taramasından** geçirilir (H1'de kullanılan yöntem: Hamming ≤ 8, oran ≥ 0,5). UCF-Crime ile ortak kaynaklı (YouTube, haber) videolar çıkarılır.
3. Yalnız **örtüşen sınıflar** değerlendirilir. Örtüşmeyen sınıflar (ör. Riot) için doğru davranış "Emin değilim" ya da Normal dışı bir cevaptır; bu ayrıca raporlanır.
4. Sınıf eşlemesi önceden yazılır ve sabitlenir. Örnek: XD-Violence "Car Accident" = RoadAccidents. Eşleme test sonucuna göre değiştirilmez.
5. Lisans koşullarına uyulur (çoğu yalnız akademik ve ticari olmayan kullanım). Videolar paylaşılmaz.

## Önerilen plan

- **H2 sonu:** Ana model, XD-Violence test kümesindeki 5 örtüşen sınıf + Normal üzerinde ölçülür. Raporlanacaklar: makro-F1, sınıf F1, geçerli JSON oranı. Ardından MSAD'nin örtüşen 7 sınıfında sahne bazında ölçüm yapılır.
- **H3/H4:** CUVA'nın neden-sonuç açıklamaları, modelin kanıta dayalı gerekçesiyle karşılaştırılır. UBnormal ile tanımadığı olayda "Emin değilim" oranı ölçülür.

## Kaynaklar

- XD-Violence: Wu vd., "Not only Look, but also Listen", ECCV 2020 — https://arxiv.org/abs/2007.04687 , https://roc-ng.github.io/XD-Violence
- MSAD: Zhu vd., "Advancing Video Anomaly Detection: A Concise Review and a New Dataset", NeurIPS 2024 — https://arxiv.org/abs/2402.04857 , https://msad-dataset.github.io/
- CUVA: Du vd., "Uncovering What, Why and How", CVPR 2024 — https://arxiv.org/abs/2405.00181 , https://github.com/fesvhtr/CUVA
- SCVD: Aremu vd., arXiv 2207.12850 — https://arxiv.org/abs/2207.12850
- UBnormal: Acsintoae vd., CVPR 2022 — https://arxiv.org/abs/2111.08644
- UCF-Crime'dan türetilmiş kare seti örneği: https://huggingface.co/datasets/hibana2077/UCF-Crime-Dataset

*Not: Sayılar yayınlardan alınmıştır. Sürümler arasında farklar olabilir (ör. MSAD'nin ilk sürümü 358 video). İndirmeden önce güncel sürüm ve lisans kontrol edilecek.*
