# Literatür Dayanağı: Yapılanların Kaynaklarla Eşlemesi

**Proje:** YZM365 Adli Bilişim — Güvenlik Kamerası Videolarında Suç Türü Sınıflandırma ve Kanıta Dayalı Türkçe Adli Raporlama
**Tarih:** 06.12.2026
**Amaç:** Bu belge, şimdiye kadar yapılan her adımı dayandığı kaynakla eşler. Her adım için üç soru yanıtlanır:
1. Kaynak ne yaptı (veri setini ya da yöntemi nasıl kullandı)?
2. Biz bunu projemize nasıl uyguladık?
3. Nerede ayrıldık ve neden?

Köşeli parantezli numaralar ([1]–[23]) öneri formundaki kaynak listesine aittir. Formda olmayan, yalnız bu belgede eklenen kaynaklar [E1]–[E4] olarak gösterilmiştir. Projeye ait sayılar ilgili kayıt dosyalarından alınmıştır.

---

## 1. Veri setleri

### 1.1 UCF-Crime — Sultani vd., CVPR 2018 [7]

**Kaynakta nasıl kullanıldı:**
- Veri seti bu çalışmada tanıtıldı. Gerçek güvenlik kameralarından alınmış, kırpılmamış uzun videolardan oluşur ve 13 anomali sınıfı ile Normal sınıfını içerir.
- Eğitim etiketleri yalnız **video düzeyindedir** (zayıf etiket): videoda olayın olup olmadığı bilinir, ne zaman olduğu bilinmez. Ana yöntem bu nedenle çoklu örnek öğrenmeyle (MIL) anomali puanı üretir.
- **Kare düzeyindeki zaman etiketleri yalnız test videoları için** verilmiştir ve sadece ölçüm amacıyla kullanılmıştır.
- Makalede ayrıca bir **aktivite tanıma** deneyi vardır. Bu deney 13 suç sınıfını **resmî 4 katlı bölme** üzerinde sınıflandırır. Formdaki "13 sınıf doğruluğu > %28,4" ölçütünün dayanağı bu deneyin en iyi sonucudur.

**Bizde nasıl uygulandı:**
- Ana veri setimiz budur (950 suç + 50 Normal video). Tek bir kaynaktan indirildi ve SHA-256 ile mühürlendi.
- Makalenin **Action_Recognition 4 katlı bölmesi** değiştirilmeden kullanıldı. Böylece sonuçlarımız %28,4 ile doğrudan karşılaştırılabilir. Test listelerine dokunulmadı; her katta val kümesi yalnız train'den ayrıldı.
- Kaynakta olduğu gibi **resmî test zaman etiketleri yalnız ölçüm için** kullanıldı. Olay kliplerimizin doğruluğu (227 klip) bu etiketlerle sonradan karşılaştırıldı; örtüşme %66'dan %81'e çıktı. Bu etiketler hiçbir zaman eğitim hedefi yapılmadı.

**Nerede ayrıldık:**
- Makale anomali puanı üretir. Biz suç türünü **kanıt karelerine atıf yapan JSON** ile veriyoruz.
- Makale veri setinin kopya içerdiğini bildirmez. Bizim taramamızda 9 kopya grubu çıktı:
  - Assault050 ile Robbery138 aynı videodur ama etiketleri farklıdır.
  - Resmî bölmede iki çift (Arrest009 = Shooting015, Fighting044 = Assault008) farklı katların testine düşüyor.

  Bu yüzden kopyalar train/val'den çıkarıldı, test listeleri korundu.

### 1.2 UCA — Yuan vd., CVPR 2024 [8]

**Kaynakta nasıl kullanıldı:**
- UCF-Crime videolarına **zaman damgalı, cümle düzeyinde İngilizce olay açıklamaları** eklendi (UCF-Crime Annotation).
- Bu açıklamalar dört video-dil görevi için kıyaslama olarak sunuldu:
  - zamansal konumlandırma,
  - altyazı üretimi,
  - yoğun altyazı,
  - çok kipli anomali tespiti.
- Veri seti kendi train/val/test bölmesiyle yayımlandı.

**Bizde nasıl uygulandı:**
- **Olay klipleri:** UCA cümlelerinin zaman aralıklarından kural tabanlı olay klipleri kesildi. Elle yapılan kontrolde doğruluk ilk ölçümde %74'tü. 9 sınıfın kuralı düzeltildi ve doğruluk %95'e çıktı (118/124).
- **Kanıt kapsaması (H1 ölçütü):** Kritik karelerin UCA olaylarını ne oranda kapsadığı ölçüldü: %99,33 (8.480/8.537). Formdaki eşik ≥ %80'di.
- **AGS'deki O bileşeni:** UCA olayları, raporun kapsadığı olay oranının referansıdır.
- **Temizlik:** 7 videoda açıklama yoktu. Robbery105'te zamanlar 11,95 sn, Shooting030'da 2,37 sn kaymıştı. Toplam 453 cümle düzeltildi ve her düzeltme kayıt altına alındı.

**Nerede ayrıldık:**
- UCA'nın kendi bölmesi kullanılmadı. Kendi analizimize göre UCA'nın **eğitim kümesi, UCF-Crime'ın 290 resmî test videosunun 214'ünü içeriyor**.
- UCA metinleri bu nedenle resmî UCF-Crime bölmesine eşlendi. Test videolarına ait UCA metinleri **yalnız puanlamada** kullanılır.

### 1.3 SurveillanceVQA-589K — Liu vd., 2025 [6]

**Kaynakta nasıl kullanıldı:**
- UCA, MSAD, MEVA ve NWPU'dan 589.380 soru-cevap üretildi.
- Yanıtlar bir LLM yargıcı tarafından 0–5 ölçeğinde puanlandı.
- LoRA ince ayarıyla puan 2,60'tan 2,74'e çıktı. Anormal kliplerde "neden" sorularında tüm modeller 5 üzerinden 2'nin altında kaldı.
- Veri **klip düzeyinde 8:2** bölündü.

**Bizde nasıl uygulandı:**
- Formun amaç bölümündeki gerekçe (modeller anomalinin nedenini açıklamakta zayıf) bu çalışmaya dayanır.
- Veri setinin kendisi **kapsam dışı bırakıldı**. Klip düzeyinde bölme, aynı videonun farklı kliplerinin hem eğitimde hem testte yer almasına izin verir; bu bizim "sızıntı 0" ölçütümüzle çelişir. Karar 06.12.2026'da kaydedildi.

### 1.4 Dış test aday veri setleri (henüz kullanılmadı)

| Veri seti | Kaynakta kullanım | Bizde planlanan kullanım |
|---|---|---|
| **XD-Violence** — Wu vd., ECCV 2020 | Ses ve görüntüyle zayıf denetimli şiddet tespiti. 4.754 video; resmî test kümesi 800 video. | H2 sonunda, yalnız resmî test kümesinde ve bir kez. Ortak 5 sınıf + Normal. VadCLIP, LAVAD ve Holmes-VAD de bu seti UCF-Crime ile birlikte kullanır. Bu nedenle sonuçlarımız alan literatürüyle aynı zeminde karşılaştırılabilir. |
| **MSAD** — Zhu vd., NeurIPS 2024 | Çok sahneli anomali kıyaslaması: 14 sahne, farklı ışık, hava ve kamera açıları. | İkinci dış test: ortak 7 sınıfta sahne bazında sağlamlık. |
| **CUVA** — Du vd., CVPR 2024 | Anomalinin ne olduğu, neden olduğu ve nasıl geliştiği için insan açıklamaları. | H3/H4'te modelin gerekçesini insan açıklamasıyla karşılaştırmak. |
| **SCVD** — Aremu vd., 2022 | Akıllı şehir CCTV şiddet sınıflandırması (silahlı şiddet, şiddet, normal). | Yardımcı; yalnız kaba ikili ya da üçlü ölçüm. |
| **UBnormal** — Acsintoae vd., CVPR 2022 | Açık küme anomali tespiti: eğitim ve test anomali türleri ayrık, sentetik videolar. | Sınıflandırmada kullanılmaz. Yalnız tanınmayan olayda "Emin değilim" davranışını sınamak için düşünülebilir. |

Bu setlere ait kullanım kuralları ayrıntılı olarak `raporlar/Dis_Test_Veri_Setleri_Arastirmasi.md` dosyasında. Özetle:
- önce pHash kopya taraması yapılır,
- sınıf eşlemesi test öncesinde sabitlenir,
- her set bir kez kullanılır ve ayar seçimine girmez.

---

## 2. Delil bütünlüğü ve kare çıkarma (Adli Bilişimin Temelleri, Adli Bilişim Araçları)

### 2.1 ISO/IEC 27037 [1] ve FIPS 180-4 / SHA-256 [2]

**Kaynakta:**
- ISO/IEC 27037, dijital delilin tanımlanması, toplanması, edinimi ve korunması için yol gösterir. Temel ilkeleri şunlardır:
  - orijinal delil değiştirilmez,
  - çalışma kopya üzerinde yapılır,
  - her işlem belgelenir,
  - bütünlük doğrulanabilir olmalıdır.
- FIPS 180-4, bu doğrulamada kullanılan SHA-256 özetini tanımlar.

**Bizde:**
- 1.048 video salt okunur yapıldı ve SHA-256 ile mühürlendi. Doğrulama %100 eşleşti.
- Her çıkarılan kanıt karesinin de SHA-256'sı alındı.
- Adli rapor üreticisinin (`kod/rapor/adli_rapor.py`) **delil manifestosu**, rapordaki her kareyi diskten yeniden hash'leyip kayıtla karşılaştırır (örnek raporda 7/7).
- Her adım araç sürümü, parametreler ve çıktı hash'i ile kayıt altına alınır. Bu, delil zinciri (chain of custody) karşılığıdır.

### 2.2 SWGDE FFmpeg teknik notları [3]

**Kaynakta:** Adli video incelemesinde FFmpeg kullanımına dair öneriler. Gereksiz yeniden kodlama yapılmamalı, zaman bilgisi kaynaktan (PTS) okunmalı, komutlar ve sürümler belgelenmelidir.

**Bizde:**
- Kareler **orijinal videodan, yeniden kodlamadan** çözüldü. Zaman damgası PTS'den alındı (94.131 kare).
- FFmpeg sürümü ve komut parametreleri her çıktıyla birlikte kaydedildi.
- Bu adımın ölçülebilir bir yan etkisi de oldu. İlk kare setinde suç ile Normal videolar dosya biçiminden ayırt edilebiliyordu; biçim ipucu ölçümü 1,000'di. Kareler orijinalden çıkarılınca bu ipucu kalktı (bkz. 4.1).

### 2.3 MOG2 — Zivkovic, ICPR 2004 [9]

**Kaynakta:** Her piksel için bileşen sayısı uyarlanabilen Gauss karışım modeli. Arka planı öğrenir ve hareketli ön planı ayırır.

**Bizde:**
- Kritik kare seçiminde hareket analizi için MOG2 kullanıldı (`history=300, varThreshold=16`, gölge tespiti kapalı).
- Hareketin az olduğu bölümlerde olay kaçmasın diye MOG2 seçimi **eşit aralıklı** karelerle birleştirildi.
- Sonuç: UCA olay kapsaması %99,33.

### 2.4 pHash ile kopya tespiti — Zauner, 2010 [E1]

**Kaynakta:** Algısal (perceptual) özetler, yeniden kodlama veya ölçekleme gibi küçük değişikliklere rağmen benzer görüntülere yakın özet üretir. Benzerlik Hamming mesafesiyle ölçülür.

**Bizde:**
- SHA-256 yalnız bit düzeyinde aynı dosyaları yakalar. Bu nedenle pHash ile kare düzeyinde tarama yapıldı (Hamming ≤ 8).
- 9 kopya grubu bulundu. 48 ek Normal videoda kopya 0, test Normalleriyle örtüşme 0 çıktı.
- Aynı yöntem dış test setlerinden önce de uygulanacak.

---

## 3. Model ve eğitim (Görüntü ve Video Analizi)

### 3.1 Qwen3-VL [10]

**Kaynakta:** Görüntü ve video girdisini işleyen açık ağırlıklı görsel-dil modeli ailesi.

**Bizde:**
- H2 için 2B sürümü seçildi. Seçim nedenleri: tek ve ücretsiz bir GPU'da (T4) eğitilebilir olması ve Apache-2.0 lisansı.
- Tekrar üretilebilirlik için Hugging Face commit'i sabitlendi (`89644892…`).
- Video başına sabit 8 kare kullanılır ve kareler küçültülmez (320×240). H4'teki doğrulayıcı için 8B sürümü planlandı.

### 3.2 QLoRA — Dettmers vd., NeurIPS 2023 [11] ve LoRA — Hu vd., ICLR 2022 [E2]

**Kaynakta:**
- LoRA, ana ağırlıkları dondurup yalnız düşük ranklı ek matrisleri eğitir.
- QLoRA bunu **4-bit NF4 niceleme**, **çift niceleme** ve sayfalı optimizasyonla birleştirir. Böylece büyük modeller tek GPU'da ince ayarlanabilir.

**Bizde:** `kod/egitim/ayarlar.json` makaledeki tarifi izler:
- 4-bit NF4, çift niceleme açık, hesaplama bfloat16.
- LoRA r = 16, α = 32, dropout 0,05.
- LoRA tüm dikkat ve MLP projeksiyonlarına uygulanır.

Eğitim kodu modelsiz olarak sınandı. Eğitimin kendisi henüz yapılmadı.

### 3.3 Karşılaştırılan video anomali çalışmaları [17]–[20]

Aşağıdaki çalışmaların hepsi UCF-Crime'ı kullanır. VadCLIP, LAVAD ve Holmes-VAD XD-Violence'ı da kullanır. Başarıyı AUC ya da metin benzerliğiyle ölçerler.

| Çalışma | Kaynakta | Bizim farkımız |
|---|---|---|
| **VadCLIP** [17] | Dondurulmuş CLIP ile zayıf denetimli tespit; UCF-Crime AUC %88,02. Sınıf bazlı mAP düşük (%6,68). | Bizde hedef doğrudan **suç türü**. Ölçüt makro-F1 ve 13 sınıf doğruluğu. |
| **LAVAD** [18] | Eğitimsiz yaklaşım: kare altyazıları + LLM ile anomali puanı. | Altyazının doğruluğu ölçülmez. Biz her ifadeyi kareye bağlayıp doğruluyoruz (H oranı). |
| **Holmes-VAD** [19] | Video-LLaVA + LoRA, açıklamalı anomali tespiti. | Benzer biçimde LoRA kullanıyoruz. Ek olarak ifade düzeyinde doğrulama ve çekimser kalma var. |
| **HAWK** [20] | Açık dünya anomali açıklaması ve soru-cevap, hareket kipi. | Metin benzerliği yerine ifade–kare bağı ölçülüyor. |

---

## 4. Veri kalitesi ve kısayol önlemleri

### 4.1 Kısayol öğrenme — Geirhos vd., Nature Machine Intelligence 2020 [E3]

**Kaynakta:** Derin ağlar hedef kavramı değil, veride onunla rastlantısal olarak ilişkili kolay ipuçlarını (doku, arka plan, biçim) öğrenebilir. Kıyaslamalarda yüksek görünen başarı gerçek dünyada çöker. Önerilen çare, bu ipuçlarını özel olarak test etmektir.

**Bizde:** Modeli eğitmeden önce, görüntü dışındaki ipuçlarıyla suçun ne kadar tahmin edilebildiği basit sınıflandırıcılarla ölçüldü (`manifest/kisayol_testi_sonra.txt`). Kullanılan ipuçları dosya biçimi, süre ve renk/doku oldu.

| İpucu | Bulgu | Önlem | Sonuç |
|---|---|---|---|
| **Dosya biçimi** | Suç ile Normal tam ayrılıyordu (1,000). | Kareler orijinal videodan, tek yolla çıkarıldı. | İpucu kalktı. |
| **Süre** | Suç klipleri ile Normal pencereler farklı uzunluktaydı. | Normal pencere uzunlukları suç kliplerinin dağılımına eşlendi (KS 0,111; 249 pencere). | Yalnız süreyle tahmin 0,537, şansa yakın (0,50). |
| **Renk** | Suç videolarının %9'u siyah-beyaz, Normal'de %1. | Gri / bulanık / JPEG artırımı **yalnız train'e** uygulandı. | Görüntü ipucu 0,597'den 0,577'ye indi. Kalan kısım raporda kısıt olarak yazıldı. |

### 4.2 İki dağılımın karşılaştırılması — Kolmogorov–Smirnov testi

**Kaynakta:** KS istatistiği iki örneklemin birikimli dağılımları arasındaki en büyük farktır. 0'a yakın değer, dağılımların benzer olduğunu gösterir.

**Bizde:** Normal pencerelerin süre dağılımının suç kliplerininkine benzeyip benzemediği bu istatistikle denetlendi. Değer C6 düzeltmesinden önce 0,097, sonra 0,111 oldu.

### 4.3 Oranlar için güven aralığı — Wilson, JASA 1927 [E4]

**Kaynakta:** Küçük örneklemlerde ve %0 ile %100'e yakın oranlarda, normal yaklaşıma göre daha güvenilir bir binom güven aralığı.

**Bizde:** Elle kontrol edilen klip örneklemlerinde (ör. 118/124) doğruluk oranı bu aralıkla raporlandı. Örneklem küçük olduğu için tek bir yüzde yerine aralık vermek daha dürüsttür.

---

## 5. Türkçe adli rapor (H3 — Vaka Analizleri)

### 5.1 ISO 21043-4:2025 [4]

**Kaynakta:** Adli bilimlerde yorumlama standardı. **Gözlem** (ne görüldü) ile **yorum** (bunun ne anlama geldiği) ayrı tutulmalı; yorum dayandığı gözlemlere bağlanmalı ve belirsizlik açıkça ifade edilmelidir.

**Bizde:** `kod/rapor/adli_rapor.py` (öz sınama 9/9):
- Raporda ayrı **Gözlemler** ve **Yorum** bölümleri vardır.
- Yorum yalnız gözlem numaralarına atıfla yazılabilir.
- Her gözlemde kare no, PTS ve SHA-256 bulunur. Bu alanları model değil, kare tablosu doldurur.
- Zorunlu alan denetimi yapılır ve aynı girdiden aynı rapor üretilir (deterministik).
- Belirsizlik "Emin değilim" dalıyla açıkça yazılır.

### 5.2 Kanıt-önce yaklaşım ile sonradan düzeltme — Woodpecker [22], MURGAT / Wan vd. [21]

**Kaynakta:**
- **Woodpecker**, model metni ürettikten sonra halüsinasyonları ayrı bir doğrulama hattıyla sonradan düzeltir.
- **Wan vd.**, her olgunun hangi kipe ve hangi zamana dayandığını gösteren olgu düzeyinde atfı ölçer. Değerlendiricileri insanla yüksek uyum gösterir (r = 0,86).

**Bizde:**
- Woodpecker'ın tersine, model **önce** kare gözlemlerini çıkarır, sonra yalnız bunlara atıf yapan ifadeler üretir. Atıfsız ifadeyi JSON şeması kabul etmez.
- Wan vd.'nin olgu düzeyinde atıf fikri, gözetim videosuna ve kare/PTS/SHA-256 düzeyine taşındı.

---

## 6. Doğrulama ve "Emin değilim" (H4)

### 6.1 Halüsinasyon ölçümü — VideoHallucer [5] ve FActScore [23]

**Kaynakta:**
- **VideoHallucer**, video modellerinde içsel ve dışsal halüsinasyonu ölçen bir kıyaslamadır. Değerlendirilen 11 modelin çoğunda belirgin halüsinasyon bulmuştur.
- **FActScore**, uzun metni **atomik olgulara** böler ve her olgunun bir bilgi kaynağınca desteklenip desteklenmediğine bakarak kesinlik hesaplar.

**Bizde:**
- FActScore'un atomik olgu fikri videoya uyarlandı. Bilgi kaynağı olarak Vikipedi yerine **kanıt karesi** kullanılır.
- Ölçüt AGS = 0,4·(1−H) + 0,3·Z + 0,3·O (`kod/dogrulama/ags.py`, 13/13):
  - H: desteklenmeyen ifade oranı,
  - Z: atfın doğru olay aralığına (±1 sn) düşme oranı,
  - O: kapsanan UCA olayı oranı.
- Çekimser ifadeler H'ye girmez. Aşırı çekimserlik ise O'yu düşürür; böylece "hep çekimser kal" stratejisi ödüllenmez.

### 6.2 Kalibrasyon — Guo vd., ICML 2017 [13]

**Kaynakta:**
- Modern derin ağların güven skorları gerçek doğruluklarından yüksek çıkar (aşırı güven).
- Bu sapma **ECE** ile ölçülür; makalede 15 kutu kullanılır.
- En basit ve etkili düzeltme **sıcaklık ölçeklemedir**. Tek parametreli T, **doğrulama kümesinde** seçilir.

**Bizde:** `kod/dogrulama/kalibrasyon.py` (12/12):
- ECE 15 kutuyla hesaplanır. Formdaki hedef ECE ≤ 0,15.
- T, altın oran aramasıyla **yalnız val kümesinde** bulunur. Kod başka bir küme verilirse durur, böylece test kümesi sızamaz.
- Öz sınamada bilinen T = 2,5, 2,512 olarak geri bulundu.

### 6.3 Seçici tahmin — Geifman ve El-Yaniv, NeurIPS 2017 [14]

**Kaynakta:**
- Sınıflandırıcı, güveni bir eşiğin altında kaldığında yanıt vermez.
- Risk–kapsama eğrisi çizilir.
- **SGR algoritması**, istenen hata oranını belirli bir güven düzeyinde garanti eden eşiği binom üst sınırıyla seçer.

**Bizde:**
- "Emin değilim" mekanizması bu çerçeveye dayanır. Risk–kapsama eğrisi ve SGR eşiği kodlandı.
- Formdaki "yanıtlama oranı ≥ %80" koşulu, eşik seçiminde kapsama alt sınırı olarak uygulanır.
- Eşik yalnız val kümesinde seçilir.

### 6.4 İnsan–doğrulayıcı uyumu — Cohen 1960 [15], Landis ve Koch 1977 [16]

**Kaynakta:**
- Cohen'in κ katsayısı, iki değerlendiricinin rastlantı düzeltilmiş uyumunu ölçer.
- Landis ve Koch bu değerler için yorum aralıkları önerir. Örneğin 0,41–0,60 "orta" uyumdur.

**Bizde:**
- κ ve Landis–Koch yorumu `ags.py` içinde kodlandı.
- Formdaki doğrulayıcı–insan κ ≥ 0,41 ölçütü bu aralığın alt sınırıdır.
- Ölçüm, ~150 ifadelik elle etiketlenmiş küme hazırlandığında yapılacak.

---

## 7. Özet tablo

| Adım | Durum | Dayanak | Uygulamamız |
|---|---|---|---|
| Veri edinme ve mühürleme | Tamamlandı | [1], [2], [7] | 1.048 video, SHA-256 %100 |
| Kopya taraması ve bölme | Tamamlandı | [7], [E1] | Resmî 4 kat; 9 kopya grubu; sızıntı testleri 71/71, 30/30, 37/37 |
| Kanıt kareleri | Tamamlandı | [3], [9] | 94.131 kare, PTS; kapsama %99,33 |
| Olay klipleri | Tamamlandı | [8], [7] (yalnız ölçüm), [E4] | %74 → %95; resmî örtüşme %66 → %81 |
| Kısayol testi ve artırım | Tamamlandı | [E3], KS | Biçim ipucu kalktı; süre 0,537 |
| SVQA kararı | Tamamlandı | [6] | Klip düzeyi bölme yüzünden kapsam dışı |
| Eğitim kodu | Kod hazır | [10], [11], [E2] | NF4, r = 16, α = 32; modelsiz sınandı |
| Türkçe adli rapor | Kod hazır | [4], [21], [22] | Gözlem–yorum ayrımı, manifest 7/7, 9/9 |
| AGS | Kod hazır | [23], [5] | 13/13 |
| Kalibrasyon ve "Emin değilim" | Kod hazır | [13], [14], [15], [16] | 12/12; seçim yalnız val'de |
| Dış test | Araştırıldı | XD-Violence, MSAD, CUVA, SCVD, UBnormal | H2 sonrasında, bir kez |

---

## Ek kaynaklar (formda olmayanlar)

- [E1] C. Zauner, "Implementation and benchmarking of perceptual image hash functions," Yüksek lisans tezi, Upper Austria University of Applied Sciences, 2010.
- [E2] E. J. Hu vd., "LoRA: Low-rank adaptation of large language models," Proc. ICLR, 2022.
- [E3] R. Geirhos vd., "Shortcut learning in deep neural networks," Nature Machine Intelligence, cilt 2, ss. 665–673, 2020.
- [E4] E. B. Wilson, "Probable inference, the law of succession, and statistical inference," J. Amer. Statist. Assoc., cilt 22, ss. 209–212, 1927.
- Dış test veri setlerinin künyeleri: `raporlar/Dis_Test_Veri_Setleri_Arastirmasi.md`.

*Not:*
- *Kaynaklara ait sayılar (ör. VadCLIP AUC %88,02, SVQA 2,60 → 2,74, MURGAT r = 0,86) öneri formundaki benzer çalışmalar tablosundan alınmıştır.*
- *Projeye ait sayılar `YAPILANLAR_RAPORU.md` ve ilgili kayıt dosyalarındaki ölçümlerdir.*
- *Henüz yapılmamış ölçümler (eğitim, ECE, κ, AGS değerleri) için sayı verilmemiştir.*
