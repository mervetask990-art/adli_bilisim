# Proje durumu — baştan sırayla yapılanlar ve yapılacaklar

**Proje:** YZM365 Adli Bilişim — Güvenlik Kamerası Videolarında Suç Türü Sınıflandırma ve Kanıta Dayalı Türkçe Adli Raporlama
**Öğrenci:** 241478082 – Merve Taşkın **Durum tarihi:** 06.12.2026 **Rapor:** `raporlar/Haftalik_Ilerleme_Raporu_Hafta1.pdf` ile uyumlu
**Genel ilerleme:** %45 (H1 %100, H2 %20, H3 %40, H4 %20; dört hedef eşit ağırlıklı)

Aşağıdaki işler yapıldıkları sırayla yazıldı. Ayrıntılar `YAPILANLAR_RAPORU.md` dosyasında.

---

## YAPILANLAR

### H1 — Veri hazırlama ve kanıt kareleri (%100)

**1. Veriyi edinme ve mühürleme**
- 13 suç sınıfından 950 video ve resmî bölmenin istediği 50 Normal video indirildi.
- Hepsi salt okunur yapıldı ve SHA-256 ile mühürlendi; doğrulama %100.
- 1.000 videonun hepsinin Hugging Face'teki tek kaynakla (AllenXeon/ucf_crime) birebir aynı olduğu doğrulandı.

**2. Kopya ve benzer video taraması**
- SHA-256 ile birebir kopya bulundu: Assault050 = Robbery138. Robbery138 dışlandı.
- pHash ile 16 aday çift incelendi: 9 kopya grubu, 3'ünde aynı video farklı etiketle duruyor.
- Resmî bölmenin kendisinde de sızıntı bulundu: Arrest009 = Shooting015 ve Fighting044 = Assault008, farklı katların testinde.

**3. Sızıntısız 4 katlı bölme**
- UCF-Crime'ın resmî 4 katlı bölmesi kuruldu. Test listeleri birebir korundu; her kattan sınıf başına 6 val videosu ayrıldı.
- Kopya grupları bölünmüyor: bir grubun bir üyesi testteyse diğerleri o katın train ve val kümesinden çıkarılıyor.

**4. Otomatik sızıntı testleri**
- Bölme sızıntı testi 65/65 geçti. Testin işe yaradığı, bilerek eklenen bir sızıntıyı yakalamasıyla da doğrulandı.

**5. UCA metinlerinin eşlenmesi**
- 1.000 videonun 993'ünde UCA açıklaması var; 8.555 cümle temizlendi.
- Test videolarının UCA metni eğitimde kullanılmıyor; yalnız puanlama referansı.
- SVQA kapsam dışı bırakıldı, çünkü kendi bölmesi sızıntıya açık.

**6. Olay klipleri**
- UCA metinlerinden kural tabanlı 1.777 olay klibi kesildi; klipler hash zincirine bağlandı.
- Klip sızıntı testi 30/30 geçti.
- `katlar/` klasörleri kuruldu (kopya değil, hardlink); kat sızıntı testi 37/37 geçti.

**7. İlk kısayol testi**
- Veri o hâliyle dosya biçiminden ve süreden ezberlenebiliyordu. Sonuç: veri bu hâliyle eğitime uygun değildi.

**8. Ek Normal videolar**
- 745 aday arasından mağaza, sokak, otopark ve ev girişi sahnelerinden 12'şer, toplam 48 video seçildi.
- Hepsi mühürlendi; kopya taraması temiz çıktı. Yalnız train'e eklendi; video sayısı 1.048 oldu.
- Testler yeniden çalıştırıldı: bölme 71/71, klip 30/30, kat 37/37.

**9. Kanıt kareleri**
- FFmpeg ile orijinal videodan, yeniden kodlamadan kare çıkarıldı. Zaman PTS'den alındı; kareler MOG2 ve eşit aralıkla seçildi.
- 94.131 kare çıkarıldı; dosya ve piksel SHA-256'sı %100 doğrulandı.
- UCA olay kapsaması %99,33 (8.480/8.537). Formdaki ölçüt ≥ %80.

**10. Son kısayol testi ve artırım**
- Codec ve süre kısayolu kalktı: yalnız süreye bakan sınıflandırıcı 0,529 aldı (şans 0,50).
- Kalan görüntü yanlılığı (siyah-beyaz kamera: suç videolarında %9, Normal'de %1) için yalnız train'e uygulanan artırım yazıldı (`kod/artirim.py`).

**11. Olay kliplerinin elle doğrulanması (C6)**
- 130 klip elle kontrol edildi; doğruluk %74 çıktı (hedef %90).
- 9 sınıfın kuralı suça özgü eylemlere daraltıldı (`kod/klip_duzeltme.py`).
- Kurallar yazılırken bakılmamış videolardan 90 yeni klip kontrol edildi.
- Sonuç: genel doğruluk **%95** (118/124). Resmî zaman etiketiyle örtüşme %66'dan %81'e çıktı; klip sayısı 1.216.
- Normal pencereler yeni uzunluklara göre yeniden üretildi: 249 pencere, KS 0,111. Kısayol testi tekrarlandı: yalnız süre 0,537.
- Rapor: `raporlar/C6_Olay_Klibi_Dogrulama_Raporu.md`.

### H2 — Kanıt-önce sınıflandırma (%20)

**12. Eğitim kodu**
- Kod kuralları yazıldı (`KOD_KURALLARI.md`): sızıntı, ezber, adli bütünlük, tekrarlanabilirlik.
- Eğitim, değerlendirme ve tek seferlik test kodu yazıldı (`kod/egitim/`); modelsiz kısımlar sınandı.
- Tasarım: model kanıt-önce JSON üretir. Kare no, PTS ve SHA-256 değerlerini model değil kod ekler. Test kümesi kilitli; yalnız bir kez açılabilir.

**13. Dış test veri setleri araştırması**
- XD-Violence, MSAD, CUVA, SCVD ve UBnormal incelendi.
- Öneri: önce XD-Violence (5 ortak sınıf), sonra MSAD (7 ortak sınıf).
- Rapor: `raporlar/Dis_Test_Veri_Setleri_Arastirmasi.md`.

### H3 — Türkçe adli rapor (%40)

**14. Rapor üreticisi** (`kod/rapor/adli_rapor.py`, testler 9/9)
- ISO 21043-4'e uygun: gözlem ve yorum ayrı tutuluyor, yorum yalnız gözlemlere atıfla yazılıyor.
- Delil manifestosu her karenin hash'ini diskten yeniden doğruluyor.
- Zorunlu alanlar denetleniyor; aynı girdi birebir aynı raporu veriyor; "Emin değilim" dalı var.
- Örnek rapor: `raporlar/ornek_adli_raporlar/ORNEK_Abuse014_x264.md`. Model çıktısından değil, hedef cevaptan üretildi.

**15. AGS hesaplama betiği** (`kod/dogrulama/ags.py`, testler 13/13)
- AGS = 0,4·(1−H) + 0,3·Z + 0,3·O.
- Halüsinasyonda göreli düşüş, Cohen κ ve Landis–Koch yorumu da hesaplanıyor.

### H4 — Doğrulama ve "Emin değilim" (%20)

**16. Kalibrasyon ve eşik** (`kod/dogrulama/kalibrasyon.py`, testler 12/12)
- Kalibrasyon: ECE ve sıcaklık ölçekleme.
- Eşik: yanıtlama ≥ %80 koşuluyla seçici risk ya da SGR.
- Seçim yalnız val kümesinde yapılabiliyor.

### Raporlar
- **17.** Haftalık ilerleme raporu (Word + PDF, 2 sayfa; H1–H4 dahil, 23.11–06.12.2026), C6 doğrulama raporu, dış test veri seti araştırması.

---

## BULGULAR

1. **Aynı video farklı etiketle tekrar ediyor.** Assault050 ile Robbery138 birebir aynı dosya. Resmî bölmenin kendisinde de Arrest009 = Shooting015 ve Fighting044 = Assault008 var; bu çiftler farklı katların testinde.
2. **İlk veri dosya biçiminden ezberlenebiliyordu.** Görüntüye bakmayan sınıflandırıcıda biçim ipucu 1,000 çıktı. Kareler orijinal videodan çıkarılınca bu ipucu kalktı; süre ipucu 0,537 (şans 0,50).
3. **Siyah-beyaz kamera yanlılığı.** Suç videolarının %9'u siyah-beyaz, Normal videoların %1'i. Model "gri = suç" kuralını öğrenebilir.
4. **Genel anahtar kelimeler olay yerine sıradan anları seçti.** Örnek: Shoplifting'de "put/took" kelimeleri normal alışverişi seçtiği için doğruluk %20'ydi. Suça özgü kurallarla %90'a çıktı.

## KARARLAR

1. **SVQA kapsam dışı:** kendi bölmesi sızıntıya açık. Öneri formundan bu sapma için danışman onayı bekleniyor.
2. **Test listelerine dokunulmaz:** Bir kopya grubunun üyesi bir katın testindeyse, diğer üyeleri o katın train/val kümesinden çıkarılır. Robbery138 dışlandı.
3. **Test videolarının UCA metni yalnız puanlamada kullanılır;** eğitime girmez.
4. **Kanıt alanlarını kod ekler:** kare no, PTS ve SHA-256'yı model yazmaz, kare tablosundan eklenir.
5. **Eşik ve kalibrasyon yalnız val'de seçilir;** test en sonda bir kez açılır.
6. **Artırım yalnız train'e uygulanır:** siyah-beyaz ve doku yanlılığına karşı.

## KARŞILAŞILAN DURUMLAR VE KANITLARI

| Durum | Ne yapıldı | Kanıt |
|---|---|---|
| Kopya ve etiket çelişkisi: Assault050 = Robbery138 (SHA-256 `4ea6f0a2…2c6`); resmî bölmede 2 çelişkili grup | Robbery138 dışlandı; kopyalar train/val'den çıkarıldı | `manifest/benzer_gruplar.csv`, `bolme/sizinti_raporu.txt` |
| UCA açıklama sorunları: 7 videoda açıklama yok; Robbery105'te zamanlar 11,95 sn kayık | 453 cümle düzeltildi; kayık videolar işaretlendi | `veri/uca_temizlik_kaydi.csv` |
| Bellek taşması: 70–79 dakikalık videolarda kare çıkarma 7,7 GB RAM'i doldurdu | İki geçişli yönteme geçildi; çıkan kareler ve hash'ler eskisiyle aynı (62/62) | `YAPILANLAR_RAPORU.md` Adım 8 |
| İndirme kopması: ek Normal videoların indirmesi takıldı | Zaman aşımı ve yeniden deneme eklendi; 48/48 video SHA-256 ile doğrulandı | `YAPILANLAR_RAPORU.md` Adım 7f |
| Klip doğruluğu düşük çıktı (%74) | 9 sınıfın kuralı düzeltildi; doğruluk %95, resmî etiketle örtüşme %66 → %81 | `olay_klipleri/audit_sonuc.txt`, `olay_klipleri/resmi_karsilastirma.txt` |
| Ezber riski | Kareler orijinalden çıkarıldı; artırım eklendi | `manifest/kisayol_testi_sonra.txt` |

---

## YAPILACAKLAR (sırayla, ders konularıyla)

### H2 — Kanıt-önce sınıflandırma
1. **Adli bilişim araçları:** Eğitim ortamının hazırlanması ve duman testi (16 örnek, 1 epoch). Her eğitim koşusu araç sürümü, tohum ve veri SHA-256'sıyla manifeste yazılacak.
2. **Görüntü ve video analizi:** Sıfır-atış ölçümü (val, 4 kat), ardından 4 katta QLoRA eğitimi. Olay klipleriyle ana model, tam videoyla karşılaştırma modeli; sınıf dengesizliği (30–131 klip) için val'de ağırlık denemesi.
3. **Görüntü iyileştirme:** Gri ve bulanık karelerle sağlamlık ölçümü, train–val farkı. İyileştirme yalnız kopyada uygulanır.
4. **Ablasyon:** 50 / 98 Normal video. Artış 98'de de sürerse 140 kararı senin.
5. **Test:** En sonda ve yalnız bir kez. Ölçütler: geçerli JSON ≥ %95, makro-F1 ≥ 0,25, 13 sınıf doğruluğu > %28,4.
6. **Dış test:** XD-Violence, sonra MSAD; bir kez. Önce kopya taraması ve lisans kontrolü.

### H3 — Türkçe adli rapor
7. **Vaka analizi:** Val vakaları için gözlem–yorum ayrımlı Türkçe adli raporlar; atıf doğruluğu (Z) ve kapsama (O).
8. Sözlükte olmayan cümleler için çevirmen; kanıt alanları çevrilmez.
9. 50 raporun elle anlam hatası kontrolü (≤ %10).

### H4 — Doğrulama ve "Emin değilim"
10. Doğrulayıcı: Qwen3-VL-8B + YOLO11. 6 GB GPU'ya sığmazsa Colab T4 ya da daha hafif bir model.
11. Val kümesinde kalibrasyon ve "Emin değilim" eşiği.
12. ~150 ifadelik elle etiketlenmiş doğrulama kümesi.
13. Ölçümler: doğrulayıcı–insan κ ≥ 0,41, ECE ≤ 0,15, halüsinasyonda ≥ %15 düşüş, AGS artışı.
14. Gradio demosu: 1 dakikalık video ≤ 3 dakikada raporlanmalı.

### Genel
15. **Delil bütünlüğü:** Kod ve sonuçların Git deposunda sürümlenmesi.
16. **Danışman onayları:** SVQA'nın kapsam dışı bırakılması, dış test sırası, 6 GB GPU'da doğrulayıcı seçimi, değerlendirme rubriği.
17. Final raporu ve proje sunumu.
