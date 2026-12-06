# Yapılacaklar — H1: Veri Hazırlama (öneri formuna göre)

> **NEREDE KALDIK (2026-12-06):** H1'in veri tarafı bitti (kareler, %99,33 kapsama, ek Normaller, pencereler, sızıntı testleri).
> **H1 tamamlandı (C6 dahil, 2026-12-06).** H3/H4'ün modelsiz kısımları yazıldı (F1, F2, G1). Sıradaki: H2 — kurulum (E2, senin onayın).

Referans: Proje Öneri Formu, H1 maddesi ve "Ders konusu" tablosu.
Her adım bitince [x] işaretlenir. Ayrıntılar YAPILANLAR_RAPORU.md dosyasında.

## A. Veriyi edinme ve mühürleme
- [x] A1. 13 suç sınıfından 950 video indirildi.
- [x] A2. 50 Normal video (resmî bölmenin istediği) indirildi.
- [x] A3. Hepsi salt okunur yapıldı ve SHA-256 ile mühürlendi. Doğrulama %100 başarılı. *(Form: "SHA-256 %100 eşleşir")*
- [x] A4. Tek kaynak doğrulandı: 1000 videonun hepsi Hugging Face'teki AllenXeon/ucf_crime deposuyla birebir aynı.
- [x] A5. **Ek Normal videolar (48 video, sadece train'e girecek)** — tamamlandı.
  - [x] Aday havuzu hazır: 745 uygun video. SHA-256 ile 5 birebir kopya elendi.
  - [x] Uzaktan önizleme: 160 aday, 480 kare (video indirilmeden).
  - [x] Sahne etiketleme (160 aday) ve 48 videonun seçimi: mağaza / sokak / otopark / ev girişi × 12, toplam 1,45 GB
  - [x] İndirme, SHA-256 doğrulaması, salt okunur yapma (48/48)
  - [x] pHash kopya taraması: kopya 0, test Normalleriyle örtüşme 0. Sahne: 12/12/12/12.
  - [x] Bölmeye eklendi (B6).

## B. Bölme ve sızıntı önleme
- [x] B1. Kopya ve benzer video taraması (pHash) yapıldı: 9 kopya grubu bulundu.
- [x] B2. Resmî 4 katlı bölme kuruldu, kat başına val ayrıldı (K1–K6 kuralları).
- [x] B3. Bölme sızıntı testi: 65/65 geçti. *(Form: "eğitimde test videosu verisi 0")*
- [x] B4. UCA metinleri resmî bölmeye eşlendi ve temizlendi.
- [x] B5. **SVQA:** Kapsam dışı bırakıldı, gerekçesi raporda (kullanıcı kararı, 2026-12-06).
- [x] B6. Ek Normaller bölmede (yalnız train). Eski 1000 videonun rolleri değişmedi. Testler: bölme 71/71, klip 30/30, kat 37/37.

## C. Metinden olay anları (eğitim için)
- [x] C1. UCA metninden olay aralığı önerisi çıkarıldı (7a–7b, kullanıcı onayı bekliyor).
- [x] C2. Kural tabanlı olay klipleri kesildi: 1777 klip, hash zinciri sağlam. Sızıntı testi 30/30 geçti.
- [x] C3. `katlar/katN/{train,val,test}` klasörleri kuruldu. Kat sızıntı testi 37/37 geçti.
- [x] C4. Kısayol testi (ilk ölçüm) yapıldı: veri şu haliyle eğitime uygun değil.
- [x] C5. **Karar:** 7c kullanılacak. Örneklem doğruluğu %90'ın altında kalan sınıflar 7b ile düzeltilecek.
- [x] C6. **Senin kontrolün (C5 buna bağlı):** `audit_sample.csv` dosyasındaki 130 klip ve 7b inceleme sayfası.
  - [x] Kontrol sayfası hazır: `python kod/audit_sayfasi.py --ac` → kararlar → "CSV indir".
  - [x] Otomatik karşılaştırma (resmî zaman etiketleri, 227 klip): örtüşen %66 → `olay_klipleri/resmi_karsilastirma.txt`.
  - [x] 130 klibin kontrolü: katı %74, esnek %84 (hedef %90'ın altında). Resmî etiketle uyum %78.
  - [x] Sonuç hesaplandı: `olay_klipleri/audit_sonuc.txt`.
  - [x] Shoplifting düzeltildi (`Shoplifting_v2`): resmî etiketle örtüşme %41 → %77.
  - [x] Shoplifting_v2 kontrolü: 10 klipte katı %90 (eskisi %20) → kabul edildi.
  - [x] Arrest, Burglary, Vandalism düzeltildi (v2 kuralları).
  - [x] Tur 2 kontrolü: Arrest %100, Burglary %89, Vandalism %100 (yanlış 0) → kabul. Güncel genel tahmin %90.
  - [x] Sınıra yakın 5 sınıf düzeltildi (v2 kuralları).
  - [x] Tur 3 kontrolü: 5 sınıfın hepsi ≥ %90, yanlış 0 → kabul.
  - [x] **Sonuç: genel katı doğruluk %95 (118/124), hedef %90 ✓.** Resmî etiketle örtüşme %66 → %81. Rapor: `raporlar/C6_Olay_Klibi_Dogrulama_Raporu.md`.
  - [x] Normal pencereler yeni klip uzunluklarına göre yeniden üretildi (KS 0,111); kısayol testi tekrarlandı (yalnız süre 0,537).

## D. Kanıt kareleri (formun istediği yöntem)
- [x] D1. **Kareler FFmpeg ile, orijinal videodan, yeniden kodlanmadan** çözülecek. Zaman bilgisi PTS'den alınacak. Bu adım codec kısayolunu da ortadan kaldırıyor.
- [x] D2. Kritik kareler MOG2 ve eşit aralıklı seçimle belirlenecek. Her kare SHA-256 ile mühürlenecek.
- [x] D3. Normal pencereler: 98 video → 271 pencere (≤ 3/video), uzunluk dağılımı KS 0,097; C6 düzeltmesinden sonra yeniden üretildi: 249 pencere, KS 0,111. Eğitimde örnek başına sabit 8 kare.
- [x] D4. **Ölçüm:** UCA olay kapsama %99,33 (8.480/8.537) → GEÇTİ. *(Formdaki H1 ölçütü ≥ %80)*
- [x] D5. Kısayol testi (son ölçüm): codec ve süre kısayolları kalktı (yalnız süre: ikili 0,529, 14 sınıf 0,073). Kalan: PNG doku yanlılığı (veri setinin kendisinden) → D6.
- [x] D6. Görüntü yanlılığı: sebep siyah-beyaz kamera (%9 / %1) ve sahne dokusu. `kod/artirim.py` yazıldı (yalnız train). İpucu 0,597 → 0,577; kalan kısım raporda kısıt.

## E. H2 — Model eğitimi
- [x] E1. Kod kuralları (`KOD_KURALLARI.md`) ve eğitim kodu (`kod/egitim/`) yazıldı, modelsiz kısımlar sınandı.
- [ ] E2. Kurulum (onay verildi 2026-12-06): PyTorch CUDA kuruldu ama Windows Akıllı Uygulama Denetimi engelliyor → çözüm seçimi bekleniyor (başka derleme / WSL2 / Colab). Qwen3-VL-2B indirildi (sürüm sabit, 06.12.2026). transformers, peft, bitsandbytes, accelerate henüz kurulmadı.
- [ ] E3. Duman testi (16 örnek, 1 epoch).
- [ ] E4. Sıfır-atış ölçümü (val, 4 kat).
- [ ] E5. Ana model (olay) 4 kat + baseline (tam_video) 4 kat.
- [ ] E6. Ablasyon 50 / 98 Normal (val). 98'den sonra artış sürerse sana bildirilecek (140 kararı senin).
- [ ] E7. Sağlamlık (gri / bulanık val) ve train–val farkı.
- [ ] E8. Test: en sonda, bir kez (`test_son.py --onayliyorum`).
- [x] E9a. Dış test veri setleri araştırıldı (`raporlar/Dis_Test_Veri_Setleri_Arastirmasi.md`): XD-Violence, MSAD, CUVA, SCVD, UBnormal.
- [ ] E9b. E8'den sonra dış test: pHash kopya taraması → XD-Violence test (5 ortak sınıf) ve MSAD (7 ortak sınıf), bir kez. İndirme öncesi senin onayın ve lisans kontrolü.

## F. H3 — Türkçe adli rapor
- [x] F1. Rapor üreticisi yazıldı ve modelsiz sınandı (`kod/rapor/adli_rapor.py`, öz sınama 9/9): ISO 21043-4'e göre gözlem–yorum ayrımı, delil manifestosu (her kare diskten yeniden hash'lenir), zorunlu alan denetimi, deterministik rapor, "Emin değilim" dalı. Örnek: `raporlar/ornek_adli_raporlar/` (train örneğinin hedef cevabından, model çıktısı değil).
- [x] F2. AGS hesaplama betiği (`kod/dogrulama/ags.py`, öz sınama 13/13): AGS = 0,4·(1−H) + 0,3·Z + 0,3·O, halüsinasyon düşüşü, Cohen κ + Landis–Koch.
- [ ] F3. Model çıktılarıyla gerçek raporlar (E5'ten sonra) ve 50 raporun elle anlam hatası kontrolü (≤ %10).
- [ ] F4. Sözlükte olmayan cümleler için çevirmen (öneri: aynı Qwen modeli, İngilizce→Türkçe; kanıt alanları çevrilmez).

## G. H4 — Doğrulama ve "Emin değilim"
- [x] G1. Kalibrasyon ve eşik kodu (`kod/dogrulama/kalibrasyon.py`, öz sınama 12/12): ECE (15 kutu) + sıcaklık ölçekleme [13], kapsama ölçütlü eşik (yanıtlama ≥ %80) ve SGR [14]. Seçim yalnız val'de (başka rolde kod durur).
- [ ] G2. **Senin onayın:** Qwen3-VL-8B ve YOLO11 (ultralytics, AGPL-3.0) kurulumu.
- [ ] G3. ~150 ifadelik elle etiketlenmiş doğrulama kümesi (model çıktısı gelince; etiket sayfası hazırlanacak).
- [ ] G4. Doğrulayıcı–insan κ ≥ 0,41, ECE ≤ 0,15, halüsinasyonda ≥ %15 düşüş, AGS artışı ölçümü.
- [ ] G5. Gradio demosu (kurulum onayı gerekir): 1 dk video ≤ 3 dk'da rapor.

## Sonra (H2 ve sonrası)
- [ ] Ablasyon (50 / 98 / 140 Normal video), train–val makro-F1 farkı, tam videoyla eğitilen baseline model, test en sonda bir kez.
