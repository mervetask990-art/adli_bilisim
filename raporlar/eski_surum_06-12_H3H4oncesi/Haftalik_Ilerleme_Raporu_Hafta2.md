# HAFTALIK İLERLEME RAPORU — 2. Hafta

**Tablo 1. Genel bilgiler**

| Alan | Bilgi |
|---|---|
| Ders Kodu ve Adı | YZM365 – Adli Bilişim |
| Proje Başlığı | Güvenlik Kamerası Videolarında Suç Türü Sınıflandırma ve Kanıta Dayalı Türkçe Adli Raporlama |
| Hafta | 2. Hafta (Proje planı: H2 – Kanıt-önce sınıflandırma) |
| Rapor Dönemi | 07.12.2026 – 13.12.2026 |
| Öğrenci No – Ad Soyad | 241478082 – Merve Taşkın (Bireysel proje) |

> Not: 1. Hafta raporu 23.11.2026 – 06.12.2026 dönemini kapsıyor. Bu rapor, 1. Hafta raporu kapandıktan sonra yapılan işleri içeriyor. 1. Hafta raporunda yer alan işler (dış test veri seti araştırması, H2 eğitim kodu, klip doğrulama) burada tekrar "bu hafta" olarak sayılmadı.

---

## 1. Bu Hafta Yapılanlar

| # | Yapılan Çalışma | İlgili Hedef | Sorumlu | Durum |
|---|---|---|---|---|
| 1 | **Türkçe adli rapor üreticisi.** Kanıt-önce JSON'dan ISO 21043-4'e uygun rapor üretiliyor: gözlem ve yorum ayrı bölümlerde, yorum yalnız gözlem numaralarına atıfla yazılıyor. Delil manifestosundaki her kare diskten yeniden hash'leniyor. Zorunlu alanlar denetleniyor, rapor deterministik. Birim testleri 9/9. | H3 | Merve Taşkın | ☒ Tamamlandı (modelsiz kısım) |
| 2 | **AGS hesaplama betiği.** AGS = 0,4·(1−H) + 0,3·Z + 0,3·O. Çekimser ifadeler H'ye girmiyor. Halüsinasyondaki göreli düşüş, Cohen κ ve Landis–Koch yorumu da hesaplanıyor. Birim testleri 13/13. | H3, H4 | Merve Taşkın | ☒ Tamamlandı |
| 3 | **Kalibrasyon ve "Emin değilim" eşiği.** ECE (15 kutu) ve sıcaklık ölçekleme kullanılıyor. Eşik iki yolla seçilebiliyor: yanıtlama ≥ %80 koşuluyla en düşük seçici risk ya da SGR. Seçim yalnız val kümesinde yapılabiliyor. Birim testleri 12/12. | H4 | Merve Taşkın | ☒ Tamamlandı (modelsiz kısım) |

**Kısa açıklama.** Bu hafta, model eğitimi beklenirken H3 ve H4'ün modele ihtiyaç duymayan bileşenleri yazıldı ve bilinen doğru/yanlış örneklerle sınandı. Rapor üreticisi, ISO 21043-4'ün gözlem–yorum ayrımını izliyor ve modelin İngilizce kanıt-önce çıktısını Türkçe rapora dönüştürüyor. Kare numarası, PTS ve SHA-256 modelden değil kare tablosundan geliyor; delil manifestosu her üretimde diskten yeniden doğrulanıyor. Sözlükte bulunmayan cümlelerin çevirisi uydurulmuyor, İngilizce aslı rapora yazılıyor. AGS betiği, öneri formundaki formülü ifade düzeyinde uyguluyor. Kalibrasyon modülü Guo vd. (2017) yöntemiyle ECE ve sıcaklık ölçekleme, Geifman ve El-Yaniv (2017) yöntemiyle seçici tahmin eşiği hesaplıyor. Veri sızıntısını önlemek için eşik ve sıcaklık yalnız val kümesinde seçilebiliyor; başka bir kümeyle çağrıldığında kod duruyor. Birim testlerinin hepsi geçti: 9/9, 13/13 ve 12/12. Bilinen sıcaklık değeri (T = 2,5) 2,512 olarak geri bulundu.

**Kanıtlar / Ekler**

- **Kod dosyaları ve SHA-256 değerleri (ilk 16 karakter):**
  - `kod/rapor/adli_rapor.py`: 3955cb8cb79dad99
  - `kod/dogrulama/ags.py`: dc621d57bed57636
  - `kod/dogrulama/kalibrasyon.py`: ffa65879166b4e72
  - `kod/egitim/ayarlar.json`: c1d0dbac4a203764
- **Birim testleri** (`--oz-sinama`, 06.12.2026'da yeniden çalıştırıldı):
  - `adli_rapor öz sınama: 9/9 GEÇTİ (çeviri sözlüğü 2844 cümle)`
  - `ags öz sınama: 13/13 GEÇTİ`
  - `kalibrasyon öz sınama: 12/12 GEÇTİ (bulunan T=2.512, gerçek 2.5)`
- **Örnek rapor:** `raporlar/ornek_adli_raporlar/ORNEK_Abuse014_x264.md` ve `.json`.
  - Rapor no AR-93AD0F90B2D4; zorunlu alan eksiği yok; manifest 7/7 kare doğrulandı.
  - Bu rapor model çıktısından değil, bir train örneğinin hedef cevabından üretildi; raporun başında bu not yazıyor.
- **Git:** Proje henüz bir Git deposu değil, bu yüzden commit geçmişi yok. Değişikliklerin kanıtı şimdilik yukarıdaki SHA-256 değerleri ve `YAPILANLAR_RAPORU.md` "Adım 10". Depo kurulumu gelecek haftanın planında.
- **Ekran görüntüsü önerileri:**
  - [Ekran Görüntüsü Önerisi: Üç öz sınama komutunun terminal çıktısı (9/9, 13/13, 12/12 GEÇTİ satırları)]
  - [Ekran Görüntüsü Önerisi: `ORNEK_Abuse014_x264.md` raporunun "5. Değerlendirme" ve "7. Delil manifestosu" bölümleri]

---

## 2. Şimdiye Kadar Yapılanlar

| Hedef | Hedef Tanımı | İlerleme (%) | Açıklama |
|---|---|---|---|
| H1 | Veri hazırlama ve kanıt kareleri | %100 | Tamamlandı. Ayrıntılar aşağıda. |
| H2 | Kanıt-önce sınıflandırma: Qwen3-VL-2B + QLoRA | %20 | Hazır: kod kuralları, eğitim/değerlendirme/test kodu (modelsiz sınandı), 5 dış test veri seti incelendi. Kalan: duman testi, sıfır-atış ölçümü, 4 kat eğitim, test. |
| H3 | Türkçe adli rapor (ISO 21043-4) | %40 | Hazır: rapor üreticisi (9/9) ve AGS betiği (13/13). Formdaki ölçütlerden "zorunlu alanlar %100", "manifest %100" ve "rapor birebir aynı" kodda karşılanıyor ve sınandı. Kalan: gerçek model çıktılarıyla raporlar ve 50 raporun elle anlam hatası denetimi (≤ %10). |
| H4 | Doğrulama, "Emin değilim", Gradio demo | %20 | Hazır: kalibrasyon ve eşik modülü (12/12). Kalan: Qwen3-VL-8B + YOLO11 doğrulayıcısı, ~150 ifadelik insan etiketlemesi, κ / ECE / halüsinasyon ölçümleri, Gradio demosu. |

**H1'in ayrıntısı:**
- 1.048 video SHA-256 ile mühürlendi.
- pHash kopya taraması yapıldı: 9 grup bulundu, 3'ünde aynı video farklı etiketle duruyor.
- Resmî 4 katlı bölme kuruldu ve val ayrıldı. Sızıntı testleri: bölme 71/71, klip 30/30, kat 37/37.
- 1.216 olay klibi: elle doğruluk %95, resmî zaman etiketiyle örtüşme %81.
- FFmpeg ile PTS korunarak 94.131 kare çıkarıldı. UCA kapsaması %99,33.
- 249 Normal pencere alındı (KS 0,111). Yalnız train için artırım (`kod/artirim.py`) yazıldı.

**Genel ilerleme: %45.** Dört hedef 1. Hafta raporundaki gibi eşit ağırlıklı: (100 + 20 + 40 + 20) / 4 = %45.

**Plana göre durum.** Öneri formundaki takvimde her hedefe bir hafta ayrılmış (H1 → 1. hafta, H2 → 2. hafta …). Buna göre 2. hafta sonunda beklenen ilerleme %50, gerçekleşen %45.
- **H2 (bu haftanın hedefi) gecikmede:** model eğitimi bu hafta başlatılamadı.
- **H3 ve H4 öne çekildi:** yazılım altyapıları ve testleri planlanan haftalarından önce hazırlandı.
- Eğitim başladığında raporlama, AGS ve kalibrasyon adımları beklemeden çalıştırılabilecek.

---

## 3. Gelecek Hafta Planı

| # | Planlanan Çalışma | İlgili Hedef | Sorumlu | Beklenen Çıktı |
|---|---|---|---|---|
| 1 | Duman testi (16 örnek, 1 epoch) ve GPU bellek ölçümü | H2 | Merve Taşkın | Çalışan eğitim döngüsü, GPU bellek ölçümü |
| 2 | Sıfır-atış ölçümü (val, 4 kat), ardından QLoRA eğitimi: olay modu ve tam video karşılaştırma modeli, 4 kat | H2 | Merve Taşkın | Val makro-F1, 13 sınıf doğruluğu, geçerli JSON oranı (ort. ± std) |
| 3 | Model çıktılarıyla gerçek Türkçe raporlar; Z ve O ölçümleri, H için ifade etiketleme sayfası | H2, H3 | Merve Taşkın | Val raporları, ilk AGS değerleri |
| 4 | Val kümesinde ECE / sıcaklık ve "Emin değilim" eşiği; doğrulayıcının (8B + YOLO11) bellek ve süre ön ölçümü | H4 | Merve Taşkın | Kat başına eşik, ECE, doğrulayıcı yapılandırma kararı |
| 5 | 1. haftadan devreden işler: Git deposu, sınıf dengesizliği (30–131 klip) için val'de ağırlık denemesi, ablasyon (50/98 Normal) | H2 | Merve Taşkın | Depo ve commit geçmişi, ablasyon tablosu |

---

## 4. Karşılaşılan Sorunlar, Danışman Onayına Sunulan Kararlar ve Destek İhtiyacı

**4.1 Teknik sorunlar ve alınan önlemler**
- **H2 eğitimi bu hafta başlatılamadı.** Bunun H3 ve H4'e yayılmaması için raporlama, AGS ve kalibrasyon modülleri ile birim testleri önceden yazılıp doğrulandı. Eğitim başladığında bu adımlar beklemeden çalıştırılabilecek.
- **1. haftanın planından tamamlanamayanlar:** duman testi, eğitim ve Git deposu. Hepsi gelecek haftanın planına alındı.

**4.2 Öğretim üyesine danışılacak / onay istenen başlıklar**
1. **SVQA'nın kapsam dışı bırakılması (H1, 1. haftadan devam).** SVQA kendi 8:2 klip bölmesini kullanıyor; UCF-Crime resmî test videolarıyla örtüştüğü için sızıntıya açık. Proje bu nedenle yalnız UCA + UCF-Crime resmî 4 katlı bölmesiyle sürdürülüyor. Öneri formundan bu sapmanın onaylanması istenmektedir.
2. **Dış (genelleme) test veri seti.** İncelenen beş veri seti arasından öneri: birinci sırada XD-Violence (5 ortak sınıf: Abuse, RoadAccidents, Explosion, Fighting, Shooting; resmî test kümesi), ikinci sırada MSAD (7 ortak sınıf, 14 farklı sahne). CUVA'nın sınıf eşlemesi kısmi; sınıflandırmadan çok H3/H4 açıklama değerlendirmesine uygun. SCVD yalnız kaba (şiddet/silahlı şiddet) ölçüm verir. UBnormal sentetik ve suç sınıfı içermiyor. Dış test yalnız eğitim bittikten sonra ve bir kez yapılacak.
3. **Doğrulayıcı model ve donanım (H4).** Yerel GPU 6 GB. Qwen3-VL-8B'nin 4-bit hâli bile bu belleğe sığmayabilir; "1 dakikalık video ≤ 3 dakikada raporlanır" ölçütünü de zorlayabilir. Gelecek haftaki bellek ölçümüne göre iki seçenek var: (a) 8B doğrulayıcıyı Colab T4'te (16 GB) çalıştırmak, (b) daha hafif bir doğrulayıcıya (ör. Qwen3-VL-4B + YOLO11) geçmek. Hangisinin kabul edilebilir olduğu sorulmaktadır.
4. **İnsan değerlendirme protokolü (H3, H4).** Değerlendirmelerin rubriğinin onaylanması istenmektedir:
   - 50 raporda anlam hatası denetimi (ölçüt ≤ %10).
   - ~150 ifadelik doğrulayıcı–insan uyumu (κ ≥ 0,41). Önerilen etiketler: destekleniyor / desteklenmiyor / çekimser.
   - Etiketlemeyi tek kişi yapacağı için ikinci bir değerlendiricinin gerekip gerekmediği de sorulmaktadır.
