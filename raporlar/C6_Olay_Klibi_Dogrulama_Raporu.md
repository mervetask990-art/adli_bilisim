# Olay klibi doğrulama raporu (H1 – C6)

**Proje:** YZM365 Adli Bilişim – Güvenlik kamerası videolarında suç türü sınıflandırma
**Tarih:** 06.12.2026 **Hazırlayan:** Merve Taşkın
**Kapsam:** Eğitimde kullanılan olay kliplerinin (suç anı aralıkları) gerçekten olay anını gösterip göstermediğinin ölçülmesi ve düzeltilmesi.

---

## 1. Neden gerekliydi?

Eğitimde suç videolarının tamamı değil, **olay anını içeren kısa aralıklar (klipler)** kullanılıyor. Bu aralıklar UCA metin açıklamalarındaki zamanlardan, kelime kurallarıyla otomatik seçildi (7c, 1.777 klip). Kural yanlış anı seçerse model yanlış görüntüyü "suç" diye öğrenir. Proje kararı şuydu: elle kontrolde **%90 ve üzeri** doğruluk çıkmazsa zayıf sınıflar düzeltilir.

## 2. Yöntem

| Adım | Ne yapıldı | Araç |
|---|---|---|
| 1. Örneklem | 13 suç sınıfından 10'ar klip, toplam 130 klip (tohumlu seçim) | `olay_klipleri/audit_sample.csv` |
| 2. Elle kontrol | Her klip izlendi: Doğru / Kısmen / Yanlış / Anlaşılmıyor | `kod/audit_sayfasi.py` (yerel sayfa, internete veri gitmez) |
| 3. Bağımsız ölçüm | Klipler UCF-Crime'ın resmî olay zamanlarıyla karşılaştırıldı (140 video, 227 klip) | `kod/klip_resmi_karsilastirma.py` |
| 4. Düzeltme | Zayıf sınıfların kelime kuralı, o suça özgü eylemlere daraltıldı; klibe ±3–4 sn bağlam eklendi | `kod/klip_duzeltme.py` |
| 5. Yeniden kontrol | Düzeltilen her sınıftan, kurallar yazılırken **bakılmamış** videolardan 10 yeni klip elle kontrol edildi | aynı sayfa |

**Ölçüt:**
- Katı doğruluk = Doğru / (Doğru + Kısmen + Yanlış).
- "Anlaşılmıyor" paydaya girmez; bu karar görüntü kalitesiyle ilgilidir, kural hatası değildir.
- Sınıf başına %95 Wilson güven aralığı verilir.

## 3. İlk sonuç (130 klip)

- Genel katı doğruluk **%74** (GA %66–81). Hedef %90'ın altında kaldı.
- Elle kontrol tutarlı: resmî zaman etiketi olan 23 klipte kararlar resmî etiketle %78 uyuştu. "Yanlış" denen 4 klibin 4'ü de resmî olaya uzaktı.
- **Ortak hata:** Kelime kuralları çok genel kelimeler kullanıyordu. Bu kelimeler olayı değil, olay çevresindeki sıradan anları seçiyordu:

| Sınıf | Örnek hata |
|---|---|
| Shoplifting | "put/took/bag/shelf" → normal alışveriş (rafa bakma, ürün gösterme) |
| Burglary | "entered/climbed" → yalnız içeri girip çıkma |
| Arrest | "police" → geçen polis arabası, konuşan polis |
| Vandalism | "kicked" → polisin çöpü tekmelemesi; "took off his hat" |
| RoadAccidents | "accident / the hit vehicle" → kazadan sonra bakmaya gelenler |
| Robbery | "cashier/handed" → sıradan ödeme |
| Shooting | "pointed" → "yan tarafı işaret etti" |
| Stealing | "motorcycle/drove" → yoldan geçen araçlar |
| Arson | "fire/smoke" → itfaiyeciler, yalnız duman |

## 4. Düzeltme

Dokuz sınıf için yeni kural (`<Sınıf>_v2`) yazıldı. Ortak ilkeler:

1. Yalnız **suça özgü eylem** cümleleri seçilir. Örnekler: giysiye ya da çantaya saklama, kelepçeleme, kasa açma, sprey boya, çarpışma anı, silah gösterme, kilit kurcalama, benzin dökme.
2. Olayın başı ve sonu kesilmesin diye seçilen cümlenin iki yanına **±3–4 sn bağlam** eklenir.
3. Yanıltıcı kalıplar çıkarılır. Örnekler: "elini cebine koydu", "kaza yeri", "itfaiye", "yanmış araba".
4. Suça özgü cümlesi olmayan videodan klip **çıkarılmaz**. Bu video olay modunda kullanılmaz, tam video modunda kullanılmaya devam eder.

Abuse, Assault, Explosion ve Fighting zaten %90 ve üzeri olduğu için eski kuralla kaldı.

## 5. Son sonuç

| Sınıf | Önce (130 klip) | Sonra | Kural |
|---|---|---|---|
| Abuse | %100 | %100 | 7c |
| Arrest | %50 | **%100** | v2 |
| Arson | %89 | **%90** | v2 |
| Assault | %100 | %100 | 7c |
| Burglary | %40 | **%89** | v2 |
| Explosion | %90 | %90 | 7c |
| Fighting | %90 | %90 | 7c |
| RoadAccidents | %80 | **%100** | v2 |
| Robbery | %80 | **%90** | v2 |
| Shooting | %78 | **%100** | v2 |
| Shoplifting | %20 | **%90** | v2 |
| Stealing | %88 | **%100** | v2 |
| Vandalism | %70 | **%100** | v2 |
| **Genel** | **%74** | **%95 (118/124)** | |

- Düzeltilen 9 sınıftaki 90 yeni klipte **hiç "yanlış" klip yok**. Kalan eksikler yalnız birkaç "kısmen" kararı.
- Burglary bir klip farkla %90'ın altında kaldı (8 doğru, 1 kısmen). Güven aralığı %90'ı içerdiği ve yanlış klip olmadığı için kabul edildi. Tek klibe göre kural ayarlamak aşırı uyum olurdu.
- **Bağımsız ölçüm:** Kliplerin resmî olay aralığıyla örtüşmesi %66'dan **%81**'e çıktı (165 klip).
  - Sınıf bazında: RoadAccidents %96, Shooting %89, Shoplifting %77, Arson %71, Arrest %57, Burglary %56.
  - Arrest ve Burglary'de klip sayısı az (7 ve 16). Resmî etiketler de dar tutulduğu için bu ölçüm kaba kalıyor. Asıl ölçüt elle kontroldür.

## 6. Eğitime etkisi

- Klip sayısı 1.777'den **1.216**'ya indi; kat1'de train klip sayısı 886. Daha az ama daha doğru örnek var.
- Sınıf dağılımı: en az klip Shooting (30), Vandalism (32) ve Shoplifting'de (35); en çok RoadAccidents (131) ve Robbery'de (129). Bu dengesizlik eğitimde dikkate alınacak.
- **Normal pencereler yeniden üretildi.** Yeni klipler daha uzun (medyan 13,7 → 16,8 sn). Normal videolardan alınan pencereler de bu uzunluğa uyduruldu: 249 pencere, KS 0,111. Eski hâli `veri/arsiv_normal_pencereler_7c/` altında.
- **Kısayol testi tekrarlandı.** Yalnız süreye bakan bir sınıflandırıcı 0,537 ikili doğruluk aldı (şans 0,50; önce 0,529). Yani klip uzunluğu modele ipucu vermiyor.

## 7. Sızıntı güvenceleri

- Eski klip zinciri (`manifest_chain.jsonl`) **değiştirilmedi**. Düzeltmeler ayrı ve hash zincirli dosyalarda: `olay_klipleri/duzeltmeler/<Sınıf>_v2.jsonl`.
- Her kaydın kat rolleri bölme tablosundan alındı. Bir klip yalnız videosunun train olduğu katta kullanılır.
- Kurallar resmî zaman etiketlerine (test videolarına ait) **bakılmadan** yazıldı. Etiketler yalnız sonradan ölçüm için kullanıldı.
- Doğrulama klipleri, kurallar yazılırken incelenen videolar dışından seçildi.
- Testler: bölme 71/71, klip 30/30, kat 37/37, düzeltme zinciri GEÇTİ, 8 eğitim listesinin denetimi GEÇTİ, öz sınama GEÇTİ.

## 8. Sınırlılıklar

- Sınıf başına 10 klip kontrol edildi. Sınıf bazında güven aralıkları geniş (yaklaşık ±20 puan); genel oranın aralığı daha dar.
- Kontrolü tek kişi yaptı. Resmî etiketle %78 uyum tutarlılığı destekliyor, ama ikinci bir değerlendirici yok.
- Bazı videolarda UCA metni suç eylemini açıkça yazmıyor. Bu videolardan klip çıkmadı (ör. Stealing 31 / 100, Robbery 26 / 148).

## 9. Dosyalar

| Dosya | İçerik |
|---|---|
| `olay_klipleri/audit_sonuc.txt` | 130 klip kontrolünün sonucu |
| `olay_klipleri/duzeltmeler/*_v2.jsonl` | Düzeltilmiş klipler (hash zincirli) |
| `olay_klipleri/duzeltmeler/*_ozet.json` | Her düzeltmenin kuralı, sayıları, SHA-256 değeri |
| `olay_klipleri/duzeltmeler/*_sonuc.txt` | Yeniden kontrol sonuçları |
| `olay_klipleri/resmi_karsilastirma.txt` | Resmî etiketle bağımsız ölçüm |
| `veri/normal_pencereler_ozet.json` | Yeni Normal pencereler |
| `manifest/kisayol_testi_sonra.txt` | Kısayol testi |
