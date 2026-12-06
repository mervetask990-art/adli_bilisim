# Yapılanlar Raporu — Veri Hazırlama ve Bölme (H1)

**Ders:** YZM365 Adli Bilişim · **Proje:** UCF-Crime suç türü sınıflandırma ve kanıta dayalı Türkçe adli rapor
**Son güncelleme:** 2026-12-05

Bu rapor, projede yapılan işleri sırasıyla kaydeder. Her adım için neyin, neden ve hangi kodla yapıldığı, sonuçlar ve çıktı dosyaları yazılır. Yeni bir adım bittiğinde rapora eklenir.

---

## Özet

| # | Adım | Durum | Ana sonuç |
|---|---|---|---|
| 1 | Envanter ve mühürleme | Tamam | 1000 video (950 suç + 50 normal) SHA-256 ile mühürlendi |
| 2 | Kopya ve benzer video kontrolü | Tamam | 9 kopya grubu, 3'ünde etiket çelişkisi |
| 3 | Sızıntısız 4 katlı bölme | Tamam | Kat başına ~737 train / 84 val / 168 test |
| 4 | Otomatik sızıntı testleri | Tamam | 65/65 test geçti |
| 5 | UCA metin etiketlerinin eşlenmesi | Tamam | 1000 videonun 993'ünde UCA var |
| 6 | Normal videoların eklenmesi | Tamam | 50/50 video doğrulandı |
| 7 | Olay aralıkları, olay klipleri, kat klasörleri | Tamamlandı | 1777 klip (7c) → elle kontrol %74 → 9 sınıf v2 kuralıyla düzeltildi → 1216 klip, elle doğruluk %95; tüm sızıntı testleri geçti |
| 8 | Kanıt kareleri | Tamam | 94.131 kare, hash %100, UCA kapsama %99,33 |
| 9 | H2 eğitim kodu | Yazıldı | Model kurulumu senin onayını bekliyor |
| 10 | H3/H4 modelsiz kısımlar | Tamam | Rapor üreticisi 9/9, AGS 13/13, kalibrasyon/eşik 12/12 |

---

## Adım 1 — Envanter ve mühürleme

**Amaç:** Analiz edilen videoların değişmediğini kanıtlayabilmek.

**Yapılan:** Videoların hepsi salt okunur yapıldı ve her birinin SHA-256 özeti alındı. Her videonun süresi, fps değeri, kare sayısı, çözünürlüğü ve codec'i kaydedildi. `--dogrula` modu hash'leri yeniden hesaplayıp karşılaştırıyor.

**Sonuçlar:**
- 1000 video mühürlendi: 950 suç videosu (13 sınıf) ve 50 normal video. Doğrulamada hepsi sağlam çıktı.
- Videoların hepsi 320×240. 999 video 30 fps, sadece Arrest050 29,97 fps.
- 3 video MJPG codec'li (Arrest050, Assault017, Robbery077), kalanı h264.
- Toplam süre 35,1 saat, ortalama video süresi 126 sn. 30 dakikayı aşan 4 video var. En uzunu Explosion046 (79 dk).
- **Birebir kopya:** Assault050 ile Robbery138 aynı dosya.

**Kod / çıktı:** `kod/adim1_envanter.py` → `manifest/videolar.csv`, `manifest/ortam.json`

---

## Adım 2 — Kopya ve benzer video kontrolü

**Amaç:** Aynı videonun hem eğitimde hem testte bulunmasını (sızıntı) önlemek.

**Yapılan:** Birebir kopyalar SHA-256 ile bulundu. Görsel olarak benzer videolar karelerin algısal özetiyle (pHash) arandı. Çıkan adaylar elle incelendi.

**Sonuçlar:**
- 16 aday çift çıktı. Bunların 9'u gerçekten aynı video. Kalan 7'si siyah kenar boşluklarından kaynaklanan yanlış alarm. Kararları kullanıcı onayladı.
- 9 kopya grubu oluştu. 3'ünde aynı kayıt farklı sınıf etiketi taşıyor:
  - Arrest009 = Shooting015
  - Fighting044 = Assault008
  - Assault050 = Robbery138
- **Önemli bulgu:** İlk iki çift resmî bölmenin içinde ve farklı katların testinde yer alıyor. Yani resmî UCF-Crime protokolünün kendisinde de sızıntı var.

**Kod / çıktı:** `kod/adim2_benzer.py` → `manifest/benzer_adaylar.csv`, `manifest/benzer_gruplar.csv`

---

## Adım 3 — Sızıntısız 4 katlı bölme

**Amaç:** Literatürle karşılaştırılabilir ve sızıntısız bir eğitim / doğrulama / test ayrımı kurmak.

**Temel:** UCF-Crime'ın resmî **Action Recognition** bölmesi kullanıldı: 4 kat, 14 sınıf, sınıf başına 50 video, toplam 700 video. Bu bölmede her katta sınıf başına 38 eğitim ve 12 test videosu var.

**Eklenen kurallar:**

| Kural | İçerik | Gerekçe |
|---|---|---|
| K1 | Test listeleri resmî listeyle birebir aynı kalır | Literatürle karşılaştırılabilirlik |
| K2 | Bir videonun kopyası bir katın testindeyse, kopya o katın train ve val kümelerine giremez | Kopya yoluyla sızıntı |
| K3 | Etiket çelişkili kopyalar hiçbir katta train ya da val'e girmez | Hem sızıntı hem yanlış etiket riski |
| K4 | Train'de her kopya grubundan en fazla bir video bulunur | Aynı video eğitimde iki kat ağırlık almasın |
| K5 | Val: resmî eğitim listesinden sınıf başına 6 video, kopyası olmayanlar arasından, sabit tohumla (2026×10 + kat) | Resmî bölmede val kümesi yok |
| K6 | Resmî bölmede olmayan ek videolar (Burglary, RoadAccidents, Robbery, Stealing) sadece train'e girer | Daha fazla eğitim verisi, test temiz kalır |

**Sonuç (video sayıları):**

| Kat | Train | Val | Test | Dışarıda |
|---|---|---|---|---|
| kat1 | 738 | 84 | 168 | 10 |
| kat2 | 737 | 84 | 168 | 11 |
| kat3 | 736 | 84 | 168 | 12 |
| kat4 | 738 | 84 | 168 | 10 |

- **Suç videoları:** Her katta train 704–706, val 78 (sınıf başına 6), test 156 (sınıf başına 12).
- **Normal videolar:** Her katta 32 train, 6 val, 12 test.
- **"Dışarıda":** K2, K3 ve K4 kuralları yüzünden o katta kullanılmayan videolar. Nedenleri tabloda video bazında yazıyor.
- **Resmî bölmenin bir özelliği:** 700 videonun 28'i (sınıf başına 2) hiçbir katta teste girmiyor.
- **Raporlama:** Sonuçlar 4 katın ortalaması ± standart sapma olarak verilecek.

**Kod / çıktı:** `kod/adim3_bolme.py` → `bolme/kat{1-4}_{train,val,test}.txt`, `bolme/bolme_tablosu.csv`, `bolme/bolme_manifest.json`

---

## Adım 4 — Otomatik sızıntı testleri

**Amaç:** Bölmenin kurallara uyduğunu otomatik olarak kanıtlamak.

**Test edilenler:**
- Liste dosyalarının SHA-256 değerlerinin manifestle aynı olması
- Her katta train ile test, val ile test kümelerinin hiç kesişmemesi
- Test katlarının birbirinden ayrık olması ve 700 videonun tamamını kapsaması
- Kopya gruplarının train ile test arasında bölünmemesi
- Sınıf başına video sayılarının doğru olması

**Sonuç:** **65/65 test geçti.** Testin gerçekten işe yaradığını görmek için bölmeye bilerek bir sızıntı eklendi. Testlerden 3'ü bu sızıntıyı yakaladı.

**Kod / çıktı:** `kod/adim4_sizinti_testi.py` → `bolme/sizinti_raporu.txt`

---

## Adım 5 — UCA metin etiketlerinin eşlenmesi

**Amaç:** Her videoya insan yazımı UCA açıklamalarını (cümle + zaman aralığı) bağlamak ve UCA'nın hangi videoda hangi amaçla kullanılacağını belirlemek.

**Yapılan:** UCA'nın train, val ve test JSON dosyaları okundu. `revised_en_UCFCrime_Train.json` dosyası boş (bozuk) olduğu için atlandı.

**Sonuçlar:**
- 1000 videonun 993'ünde UCA kaydı var. UCA'sı olmayan 7 video: Assault045, Assault046, RoadAccidents063, RoadAccidents144, Robbery139, Vandalism037, Normal_Videos_417.
- Zamanı güvenilmez 2 video var: Robbery105 ve Shooting030. UCA'daki süreleri gerçek video süresinden farklı.
- Temizlik:
  - 3 soru cümlesi ve 4 birebir tekrar atıldı. Cümle sayısı 8562'den 8555'e indi.
  - 453 metin normalleştirildi.
  - Video süresini aşan 71 bitiş zamanı video süresine kırpıldı.
  - Her değişiklik ayrı ayrı kaydedildi.
- **Kural:** UCA'nın kendi train kümesi resmî test videolarının 214'ünü içeriyor. Bu yüzden UCA'nın kendi bölmesi kullanılmıyor. UCA metni eğitim videolarında eğitim verisi olarak, test videolarında ise sadece puanlama referansı olarak kullanılıyor.

**Kod / çıktı:** `kod/adim5_uca_esleme.py` → `manifest/uca_esleme.csv`, `veri/uca_temiz.json`, `veri/uca_temizlik_kaydi.csv`

---

## Adım 6 — Normal videoların eklenmesi

**Yapılan:** Resmî bölmenin istediği 50 normal video (`Normal_Videos_for_Event_Recognition`, 1,09 GB) indirildi ve Adım 1–4'e dahil edildi.

**Sonuçlar:**
- 50/50 videonun SHA-256 değeri kaynakla eşleşiyor. Videolar resmî listeyle birebir aynı (eksik 0, fazla 0).
- **Bulgu:** Bu 50 video, Anomaly Detection test normallerinin birebir kopyası. İleride ek normal video eklenirse önce SHA-256 ile kopyaları ayıklanmalı.

**Çıktı:** `ucf_crime/Normal_Videos_for_Event_Recognition/`

---

## Adım 7 — Olay aralıkları ve olay klipleri (sürüyor)

**Amaç:** Eğitimde tam video yerine sadece suçun gerçekleştiği kısmı kullanmak. Böylece model gürültüden değil olayın kendisinden öğrenir.

### Hangi videolara uygulanıyor

| Küme | Kullanılan | Gerekçe |
|---|---|---|
| Train | Sadece olay klipleri | Etiket biliniyor, sızıntı yok, gürültü azalıyor |
| Val | Tam video | Eşik ve kalibrasyon seçimi test koşullarında yapılmalı |
| Test | Tam video, kesilmez | Gerçek kullanımda olay anı bilinmiyor. Ayrıca klip seçimi sınıfa özgü kelimelerle yapıldığı için testte kullanılırsa doğrudan etiket sızıntısı olur. |

4 katlı düzende bir video bir katta test, diğer katlarda train olabilir. Bu yüzden klipler **en az bir katta train olan** videolar için üretiliyor. Her klip sadece o videonun train olduğu katlarda kullanılıyor.

### 7a–7b — Olay aralığı önerisi (geçici)
- **Öneri ve ölçüm:** UCA cümlelerinden 944 suç videosu için olay aralığı önerildi. Resmî zaman etiketi olan videolarda ölçüldü: kapsama 0,85, kesinlik 0,45. Yani yöntem olayı genelde yakalıyor ama gerekenden geniş bir aralık seçiyor.
- **Ön kararlar:** 250 şüpheli ya da örneklem videosunun ön kararı metin okunarak verildi. 24 videoda "suç anı yok" kararı çıktı.
- **Durum:** Kullanıcı incelemesi bekleniyor. Bu yüzden 7b sonuçları geçici.
- **Kod / çıktı:** `kod/adim7_olay_onerileri.py`, `kod/adim7b_olay_araliklari.py` → `veri/olay_araliklari.csv`, `manifest/olay_araliklari_ozet.json`

### 7c — Kural tabanlı olay klipleri ve hash zinciri
**Yöntem:** Hiçbir yapay zekâ ya da görüntü işleme modeli kullanılmadı. Kesimler sadece UCA zamanlarına ve kelime kurallarına dayanıyor.
1. UCA cümleleri 3 düzeyde aranıyor ve bir düzeyde eşleşme bulunursa alt düzeye inilmiyor:
   - Düzey 1: sınıfa özgü çekirdek kelimeler (en güvenilir)
   - Düzey 2: sınıfa özgü genişletilmiş kelime listesi
   - Düzey 3: tüm sınıflar için ortak suç fiilleri (en az güvenilir)
2. Seçilen aralıklar arasındaki boşluk 2,0 sn'den kısaysa aralıklar birleştiriliyor. Her olayın başına ve sonuna 1,0 sn pay ekleniyor. 1,0 sn'den kısa olaylar eleniyor.
3. Saniyeler, videonun gerçek fps değeriyle kare numarasına çevriliyor ve klip OpenCV ile kare bazında kesiliyor.
4. Her klip `manifest_chain.jsonl` dosyasına bir kayıt olarak yazılıyor. Kayıtta orijinal videonun ve klibin SHA-256 değerleri, tetikleyen cümleler, eşleşme düzeyi ve 4 kattaki rol yer alıyor. Her kayıt bir önceki kaydın hash'ine bağlı (hash zinciri).

**Kapsam:**
- İşlenen videolar: En az bir katta train olan **937 suç videosu**. Bunların 932'sinde UCA kaydı var, 5'inde yok.
- Dokunulmayan videolar: Hiçbir katta train olmayan 13 suç videosu. Normal, val ve test videoları da kesilmiyor.

**Sonuç (tam çalıştırma, 2026-12-05, süre 42 dk):**

| Sınıf | Video | Klip | Düzey 1 | Düzey 2 | Düzey 3 | Atlanan |
|---|---|---|---|---|---|---|
| Abuse | 50 | 126 | 119 | 6 | 1 | 3 |
| Arrest | 48 | 135 | 132 | 3 | 0 | 0 |
| Arson | 50 | 107 | 104 | 3 | 0 | 1 |
| Assault | 48 | 76 | 65 | 9 | 2 | 3 |
| Burglary | 100 | 220 | 215 | 5 | 0 | 7 |
| Explosion | 50 | 91 | 91 | 0 | 0 | 1 |
| Fighting | 49 | 90 | 82 | 4 | 4 | 2 |
| RoadAccidents | 145 | 169 | 155 | 10 | 4 | 6 |
| Robbery | 148 | 233 | 197 | 21 | 15 | 16 |
| Shooting | 49 | 56 | 50 | 2 | 4 | 9 |
| Shoplifting | 50 | 174 | 173 | 1 | 0 | 3 |
| Stealing | 100 | 231 | 219 | 11 | 1 | 1 |
| Vandalism | 50 | 69 | 60 | 0 | 9 | 9 |
| **Toplam** | **937** | **1777** | **1662 (%93,5)** | **75 (%4,2)** | **40 (%2,3)** | **61** |

- **Klip üretilen videolar:** 876.
- **Atlanan 61 video:** 56'sında hiçbir düzeyde kelime eşleşmedi (KELIME_ESLESMEDI, %6,0). 5'inde UCA kaydı yok (UCA_YOK). Atlanan videoların cümleleri `atlanan_cumleler.txt` dosyasında.
- **En çok atlanan sınıflar:** Robbery (16), Shooting (9) ve Vandalism (9). UCA metinleri bu sınıflarda suçu sık sık anlatmıyor. Bu durum 7a'da yapılan ön incelemeyle uyumlu.
- **Klip süreleri:** En kısa 1,8 sn, medyan 13,7 sn, en uzun 367,6 sn. Toplam 10,6 saat, diskte 2,5 GB.
- **Katlara göre train klip sayısı:** kat1 1299 (655 video), kat2 1330 (657), kat3 1344 (655), kat4 1251 (662).

**Doğrulamalar:**
- **Hash zinciri:** `--verify --orijinal` ile 1777 kaydın hepsi ve orijinal videoların SHA-256 değerleri doğrulandı.
- **Klip sızıntı testi (T1–T12):** 30 testin 30'u geçti. Bilerek eklenen sızıntıyı 3 test yakaladı. Bu testler şunları kontrol ediyor:
  - Her katın train listesinde o katın test ya da val videosundan, bunların kopya gruplarından ya da aynı içerikli bir dosyadan klip olmaması
  - Normal videolardan ve hiçbir katta train olmayan videolardan klip olmaması
  - Orijinal SHA-256 değerlerinin Adım 1 mühürleriyle aynı olması
  - Zaman ve kare değerlerinin tutarlı olması
  - Klasör yapısı: 1777 dosya = 1777 kayıt
- **Açılabilirlik:** Rastgele 60 klip açılıp okundu. Hepsinin kare sayısı kayıtla birebir aynı.
- **Kalan iş:** `audit_sample.csv` dosyasındaki 130 klibin (her sınıftan 10) elle kontrol edilmesi. Bunu kullanıcı yapacak.

**Kod / çıktı:** `kod/olay_kayitlari.py` → `olay_klipleri/` (`manifest_chain.jsonl`, `kat{1-4}_train_klipler.txt`, `summary_report.json`, `etiketsiz.txt`, `atlanan_cumleler.txt`, `audit_sample.csv`, `dokunulmayanlar.txt`)

### 7d — Kat klasörleri (train / val / test)
**Amaç:** Her katın verisini ayrı klasörde toplamak. Böylece eğitim kodu sadece kendi katının klasörünü okur ve katlar karışamaz.

**Yapı:** `katlar/katN/{train,val,test}/<Sınıf>/`
- **train:** Suç videolarından sadece olay klipleri, Normal videolar tam haliyle.
- **val ve test:** Tam videolar.
- **Dışlananlar:** Train'de olup klibi çıkmayan suç videoları (UCA kaydı yok ya da hiçbir kelime eşleşmedi) train'e konmuyor. `katN_dosyalar.csv` dosyasında nedenleriyle listeleniyor.

**Kopya değil, hardlink:** Dosyalar kopyalanmıyor, NTFS hardlink ile bağlanıyor:
- **Ek yer kaplamıyor.** Kopyalansaydı 100 GB'tan fazla yer gerekirdi.
- **İçerik kaynakla birebir aynı,** çünkü diskte tek bir dosya var. SHA-256 değeri değişmiyor.
- **Salt okunur koruması linke de geçiyor.** Link üzerinden orijinal değiştirilemiyor.
- **Güvenli silme:** Bir link silinirken orijinalin koruması da kalkabilir. Bu yüzden silme işlemi `katlari_kur.py --sil` ile yapılıyor, bu komut orijinalleri yeniden korumaya alıyor.

**Kurulumdan önce zorunlu kontroller:** Hash zinciri doğrulanmalı ve klip sızıntı testi geçmeli. İkisinden biri başarısız olursa kurulum yapılmıyor.

**Kat klasörü sızıntı testi (F1–F10):** Her kat için şunlar kontrol ediliyor:
- Diskteki dosyalar listeyle aynı.
- Her dosya kaynağının hardlink'i ve SHA-256 değeri mühürle aynı.
- Video kümeleri bölme listeleriyle aynı.
- train, val ve test kümeleri birbirinden ayrık, kopya grupları ve içerik (SHA-256) bakımından da ayrık.
- Dosya türleri doğru: train'de suç videoları için klip, val ve test'te tam video.
- Klip kayıtlarındaki rol bölme tablosuyla aynı.
- Sınıf başına test ve val sayıları doğru.
- Orijinaller salt okunur.

**Sonuç (2026-12-05):**

| Kat | Train klip (suç) | Train tam video (Normal) | Train'den dışlanan (klipsiz) | Val | Test | Toplam dosya |
|---|---|---|---|---|---|---|
| kat1 | 1299 | 32 | 51 | 84 | 168 | 1583 |
| kat2 | 1330 | 32 | 48 | 84 | 168 | 1614 |
| kat3 | 1344 | 32 | 49 | 84 | 168 | 1628 |
| kat4 | 1251 | 32 | 44 | 84 | 168 | 1535 |

- **Kat sızıntı testi:** SHA-256 değerleri yeniden hesaplanarak çalıştırıldı (`--tam-hash`) ve **37 testin 37'si geçti.** Bilerek eklenen sızıntıyı (kat1'in test videosunu kat1 train'e koymak) 3 test yakaladı (F3, F4, F6).
- **Disk kullanımı:** Ek disk kullanımı yok. `katlar/` klasörü sadece CSV ve manifest dosyaları kadar yer kaplıyor (3,5 MB).
- **Salt okunur koruma:** Orijinal videolar ve klipler salt okunur.

**Kod / çıktı:** `kod/katlari_kur.py`, `kod/olay_sizinti_testi.py`, `kod/katlar_sizinti_testi.py` → `katlar/`, `katlar/katN/katN_dosyalar.csv`, `katlar/katlar_manifest.json`, `katlar/sizinti_raporu.txt`

---

## Eğitim aşaması kuralları (katlar arası sızıntı önleme)

Bir video bir katta test, başka bir katta train olabilir. Bu çapraz doğrulamanın normal işleyişi ve sızıntı değil, çünkü her kat **bağımsız bir deney.** Hiçbir model eğitimde gördüğü bir videoyla test edilmiyor. Sızıntı ancak katlar arasında model ya da bilgi taşınırsa olur. Bunu önlemek için:

1. **Her kat sıfırdan başlar:** Her katın modeli aynı ön-eğitimli modelden başlar. Bir katın checkpoint'i başka bir katta yüklenmez.
2. **Hiperparametre seçimi:** Sadece val sonuçlarına bakılarak yapılır. Test sonucuna göre ayar değiştirilmez.
3. **Katın kendi verisiyle hesaplananlar:** Eşik, kalibrasyon (ECE), "Emin değilim" eşiği ve normalizasyon istatistikleri her katta kendi train ve val verisinden hesaplanır.
4. **Önbellek dosyaları:** Eğitilen bir modelin çıkardığı özellikler (feature) kat bazında tutulur. Dondurulmuş, hiç eğitilmeyen bir modelin özellikleri katlar arasında paylaşılabilir.
5. **Test bir kez çalıştırılır:** Test en sonda tek seferde çalıştırılır. Sonuç 4 katın ortalaması ± standart sapması olarak raporlanır.

---

## Adım 7e — Kısayol (shortcut) testi: ilk ölçüm

**Amaç:** Modelin suçu görüntüden değil de ilgisiz bir ipucundan (dosya süresi, boyutu, codec'i) tanıyıp tanıyamayacağını ölçmek. Bunun için görüntüye hiç bakmayan, sadece dosya meta verisini kullanan basit sınıflandırıcılar eğitildi:
- **İkili görev** (Normal mi, suç mu): sınıf ağırlıklı lojistik regresyon
- **14 sınıflı görev:** k-NN (k=5)

**İki ölçüm yapıldı:**
- **A, train içi:** Video gruplu 5 katlı çapraz doğrulama. A yüksekse eğitim verisinde kısayol var demektir.
- **B, teste aktarım:** Sınıflandırıcı train'de eğitilip testte ölçüldü.

Değerler 4 katın ortalaması. Şans düzeyi ikili görevde 0,50, 14 sınıflı görevde makro-F1 yaklaşık 0,07.

**Sonuç (2026-12-05, düzeltmelerden önce):**

| Meta veri | A ikili (dengeli doğruluk) | A 14 sınıf makro-F1 | B ikili | B 14 sınıf makro-F1 |
|---|---|---|---|---|
| Tümü (süre, boyut, bit hızı, codec) | **1,000** | 0,164 | 0,500 | 0,010 |
| Codec hariç | **0,941** | 0,150 | 0,502 | 0,022 |
| Sadece süre | 0,729 | 0,091 | **0,397** | 0,053 |

**Bulgular:**
1. **Codec kısayolu:** Train'deki suç örneklerinin hepsi yeniden kodlanmış klip (mp4v), Normal örneklerin hepsi orijinal video (h264). Görüntüye bakmadan **%100** ayrılıyor. Testte her video h264 olduğu için bu kısayol şans düzeyine düşüyor.
2. **Süre ve boyut kısayolu:** Codec çıkarılsa bile süre, boyut ve bit hızı Normal ile suçu %94 oranında ayırıyor.
3. **Süre testte tersine dönüyor:**
   - Train'de suç örnekleri kısa (ortalama 21,8 sn), Normal örnekler uzun (108,7 sn).
   - Testte durum tam tersi: suç videoları 136,9 sn, Normal videolar 72,3 sn.
   - Bu yüzden "kısa = suç" kuralı testte şanstan da kötü sonuç veriyor (0,397).

**Karar:** Eğitim verisi bu haliyle kullanılmayacak. Yapılacak düzeltmeler:
- Eğitim kareleri orijinal h264 videolardan çıkarılacak. Böylece codec farkı ortadan kalkacak.
- Normal videolar, suç klipleriyle aynı uzunluk dağılımında pencerelere bölünecek.
- Train'e kopyası ayıklanmış ek Normal videolar eklenecek.
- Düzeltmelerden sonra test tekrarlanacak. Hedef: A ve B değerlerinin şans düzeyine inmesi.

**Ön kontrol (indirmeden):** Hugging Face'teki 800 eğitim normalinin SHA-256 değerleri mevcut 1000 videonun mühürleriyle karşılaştırıldı. **5'i bizdeki videolarla birebir aynı.** Bu videolar kesinlikle kullanılmayacak.

**Kod / çıktı:** `kod/kisayol_testi.py` → `manifest/kisayol_testi_once.txt`, `manifest/kisayol_testi_once.json`

---

## Adım 7f — Ek Normal videolar (kullanıcı kararı 1, tamamlandı)

**Ne yapıldı (2026-12-05/06):**
- Kaynak: Hugging Face AllenXeon/ucf_crime, yalnız `Training-Normal-Videos-Part-1/2` (orijinal UCF-Crime eğitim Normal havuzu). Mevcut 1000 video bu depoyla SHA-256 düzeyinde birebir aynı olduğu için bütün veri tek kaynaktan geliyor.
- Aday havuzu: 745 uygun video (≤ 300 MB). Bunların **5'i mevcut videolarla SHA-256 düzeyinde birebir aynı** çıktı ve elendi.
- 160 aday indirilmeden uzaktan önizlendi (480 kare). Sahne etiketlendi, **mağaza / sokak / otopark / ev girişi × 12 = 48 video** seçildi.
- İndirme: 48/48 video indirildi. Her biri depodaki LFS SHA-256 ile doğrulandı ve salt okunur yapıldı. Klasör: `ucf_crime/Normal_Videos_Training_ek/`. (İlk indirme bağlantı koptuğu için takıldı; koda 60 sn zaman aşımı ve 8 deneme eklendi.)
- **pHash kopya taraması (görsel benzerlik):** 48 video, mevcut 1000 videoya (test Normalleri dahil) ve birbirine karşı tarandı. Ayarlar Adım 2 ile aynı: 2 sn'de bir kare, Hamming ≤ 8, eşleşen kare oranı ≥ 0,5 ise kopya.
  - **Sonuç: pHash kopyası 0. Reddedilen video 0. Test Normalleriyle örtüşme 0.**
  - 43 videonun hiçbir mevcut videoyla tek kare eşleşmesi yok. En yüksek oran 0,333 (Normal405 ↔ RoadAccidents096) ve 0,167 (Normal522 ↔ RoadAccidents081). Görsel kontrolde ikisi de farklı sahne çıktı; benzerlik gri zemin ve park etmiş arabalardan geliyor. Bu iki suç videosu 4 katta da train'de, yani test tarafına bir etkisi yok. Görsel: `veri/ek_normal/en_benzer_ciftler.jpg`.
- **Sahne dağılımı:** mağaza 12, sokak 12, otopark 12, ev girişi 12.
- **Kopya sayısının özeti:** SHA-256 ile 5 birebir kopya (aday aşamasında elendi). pHash ile 0.

**Kod / çıktı:** `kod/ek_normal.py` → `veri/ek_normal/secim.csv`, `benzerlik_raporu.csv`, `secilen_48_sahneler.jpg`, `en_benzer_ciftler.jpg`

**Bölmeye ekleme:** Adım 7g'ye bakınız.

---

## Adım 8 — Kanıt kareleri (tamamlandı, 2026-12-06)

**Yöntem (`kod/kanit_kareleri.py`):**
- Kareler FFmpeg 9.1 ile **orijinal videodan** çözülür. Arada mp4 veya jpg yeniden kodlaması yoktur; PNG kayıpsızdır. Her kare yazıldıktan sonra geri okunup piksellerin birebir aynı olduğu kontrol edilir.
- Zaman **PTS**'den alınır (FFmpeg `showinfo`). `kare_no` = videodaki çözülme sırası.
- Seçim **etiket ve UCA kullanmaz:** (a) her 2 sn'de bir eşit aralıklı kare, (b) MOG2 hareket tepeleri (ön plan oranı ≥ %1, tepeler arası ≥ 1 sn, en fazla 4 sn'de bir). Bu yüzden train, val, test ve suç/Normal videoları aynı ön işlemeden geçer; seçim yoluyla sızıntı olmaz.
- Her kare iki özetle mühürlenir: PNG dosyasının SHA-256'sı ve çözülmüş piksellerin SHA-256'sı.
- İki geçiş: 1. geçişte MOG2 oranı ve PTS, 2. geçişte yalnız seçilen kareler yazılır. (İlk sürüm bütün kareleri RAM'de tutuyordu; 70–79 dakikalık videolarda 7,7 GB RAM doldu ve işlem takıldı. Düzeltilmiş sürüm aynı kareleri ve aynı hash'leri üretiyor, Abuse001 ile karşılaştırıldı: 62/62.)

**Sonuçlar:**
| Ölçüm | Sonuç |
|---|---|
| Video | 1048/1048 (1000 + 48 ek Normal) |
| Kare | 94.131 PNG (~7,5 GB) |
| PNG SHA-256 doğrulaması (`--dogrula`) | **94.131/94.131, %100** *(formdaki "SHA-256 %100 eşleşir" ölçütü)* |
| Yeniden çözme (`--yeniden-coz 30`, rastgele 30 video) | **5.393/5.393 kare piksel ve PTS birebir aynı** (yeniden kodlama yok) |

**Kod / çıktı:** `veri/kareler/<Sınıf>/<video>/f<kare_no>.png`, `manifest/kareler.csv`, `manifest/kareler_ayarlar.json` (FFmpeg sürümü ve tüm parametreler)

---

## Adım 8b — UCA olay kapsama ölçümü (formdaki H1 ölçütü)

`kod/kapsama_olcumu.py`: Bir UCA olayı, zaman aralığında en az bir seçili kare varsa "kapsanmış" sayılır. Kare seçimi UCA'yı kullanmadığı için ölçüm yanlı değildir.

- **Sonuç: 8.480 / 8.537 olay = %99,33 → GEÇTİ (hedef ≥ %80).**
- Sınıf bazında en düşük: Burglary %98,0. UCA Train/Val/Test kaynaklarında %99,2–%99,6.
- Olay süresine göre: < 2 sn olaylarda %87,7; 2 sn ve üzeri bütün olaylarda %100.
- Zaman bilgisi güvenilmez 2 video ölçüm dışı.

**Çıktı:** `manifest/kapsama_raporu.json`

---

## Adım 7g — Ek Normallerin bölmeye eklenmesi ve sızıntı testleri (B6)

- Eski sürüm arşivlendi: `veri/arsiv_v1_1000video/` (videolar.csv SHA-256 29655425…cd34, bolme_tablosu.csv e02b5cb8…fe1b).
- Envanter: `kod/adim1_envanter.py --ekle` yeni seçeneği eklendi. Mevcut 1000 kayda **dokunulmadı** (satır satır aynı), yalnız 48 satır eklendi → 1048 video. 48'inin SHA-256'sı seçim listesiyle aynı. 44'ü 30 fps, 4'ü 25 fps (kareler PTS'ye göre seçildiği için fps farkı modele yansımaz; kısayol testinde fps şans düzeyinde).
- Bölme yeniden üretildi (`kod/adim3_bolme.py`):
  - **Eski 1000 videonun hiçbir satırı değişmedi.** 4 katta test ve val listeleri birebir aynı.
  - 48 ek video 4 katta da yalnız **train** (K6). Her katta Normal: train 80, val 6, test 12.
- Sızıntı testleri:
  - Bölme testi: **71/71 GEÇTİ** (önceki 65 + yeni 6: her katta "ek videolar val'de yok", "ek videoların hepsi pHash taramasından geçmiş (300 Adım 2 + 48 ek Normal)", "hiçbir ek video mevcut videolarla, test dahil, görsel kopya değil").
  - Klip zinciri `--verify`: 1777 kayıt sağlam. Klip sızıntı testi: **30/30 GEÇTİ** (roller değişmediği için klipler yeniden kesilmedi).
  - Kat klasörleri `--sil` ile silinip yeniden kuruldu (her katta train Normal 80 tam video). Kat testi `--tam-hash`: **37/37 GEÇTİ**.

---

## Adım 8c — Normal pencereleme (D3)

`kod/normal_pencereler.py`: Train Normal videolardan, suç klipleriyle aynı uzunluk dağılımında pencereler.
- Uzunluklar suç klip dağılımından toplu çekilir. Kısa uzunluklar önce, sığdıkları en kısa videoya yerleştirilir ("en iyi sığma"). Video başına en fazla 3 pencere, örtüşme yok, sabit tohum.
- İlk iki denemede dağılım yanlı çıktı (video başına çekim KS 0,21; uzundan kısaya yerleştirme KS 0,18). En iyi sığma ile **KS 0,097**.
- 98 Normal video → **271 pencere**, her katta train'de 220–222 pencere.
- Uzunluk yüzdelikleri (sn): klip 10/25/50/75/90 = 5,3 / 8,2 / 13,7 / 22,8 / 43,6; pencere = 5,2 / 7,6 / 12,5 / 19,1 / 27,9. En uzun 23 uzunluk (58–84 sn) hiçbir Normal videoya sığmadı.
- Kalan uzunluk farkı modele yansımaz: eğitimde her örnekten **sabit 8 kare** alınacak (karar 3).

**Çıktı:** `veri/normal_pencereler.csv`, `veri/normal_pencereler_ozet.json`

---

## Adım 8d — Kısayol testi: son ölçüm (D5)

`kod/kisayol_testi_kare.py`: Her örnek (train suç klibi, train Normal pencere, test tam video) kare havuzundan eşit aralıkla seçilen **8 kare** ile temsil edildi. Özellikler piksel içermez: örnek süresi, karelerin ortalama PNG boyutu, kaynak fps. A = train içi video gruplu 5 katlı CV, B = train'de eğit → testte ölç. 4 kat ortalaması ± std:

| Özellikler | A ikili | A 14 sınıf F1 | B ikili | B 14 sınıf F1 |
|---|---|---|---|---|
| **Önce:** tümü (codec dahil) | 1,000 ± 0,000 | 0,164 | 0,500 | 0,010 |
| **Önce:** yalnız süre | 0,729 ± 0,036 | 0,091 | 0,397 | 0,053 |
| **Sonra:** tümü | 0,627 ± 0,011 | 0,096 | 0,606 | 0,084 |
| **Sonra:** yalnız süre | **0,529 ± 0,010** | **0,073** | 0,562 | 0,054 |
| **Sonra:** süre hariç (PNG boyutu + fps) | 0,622 ± 0,009 | 0,098 | 0,657 | 0,091 |

Şans düzeyi: ikili 0,50, 14 sınıf ≈ 0,07.

**Yorum:**
- **Codec kısayolu ortadan kalktı.** Train içi ikili ayrım 1,000'den 0,627'ye indi.
- **Süre kısayolu ortadan kalktı:** yalnız süre ile 0,529 (şansa çok yakın), 14 sınıfta 0,073 (= şans).
- **fps** tek başına şans düzeyinde (A 0,52, B 0,50).
- **Kalan sinyal PNG boyutu (görüntü dokusu):** Normal karelerin medyan PNG boyutu ~99 kB, suç karelerininki ~85 kB. Fark resmî test setinde de aynı (98,7'ye karşı 82,1 kB; yalnız PNG boyutuyla B = 0,77). Bu bizim işlememizden değil, **UCF-Crime'ın kendi yapısından** geliyor: Normal videolar farklı (daha ayrıntılı ya da gürültülü) kameralardan. Bir sızıntı değil, veri seti yanlılığı. Ama model "doku = Normal" kısayolunu öğrenebilir ve bu testte de işe yarayacağı için sonucu şişirebilir. Önlem seçenekleri kullanıcıya sunuldu.

**Çıktı:** `manifest/kisayol_testi_sonra.txt`, `manifest/kisayol_testi_sonra.json`

---

## Adım 8e — Görüntü yanlılığı ve eğitim artırımı (D6)

Son kısayol testinde kalan sinyal (PNG boyutu) ayrıştırıldı:
- **Siyah-beyaz kamera:** suç videolarının ~%9'u siyah-beyaz (train %9,3, test %9,1), Normal videolarda %1,2 / %0. Model "gri = suç" kuralını öğrenebilir.
- **Netlik:** Netlik eşitleme (Laplacian varyansı eşiğe inene kadar Gauss bulanıklığı) netlik ipucunu 0,583'ten 0,474'e indirdi, ama PNG boyutu ipucu sürdü (0,611 → 0,599).
- **Siyah-beyaz videolar çıkarılınca** PNG ipucu 0,611 → 0,592 (kat1), 0,610 → 0,585 (kat2). Kalan fark sahne içeriğinden (Normal sahneler daha kalabalık ve ayrıntılı); kısmen meşru bilgi.

**Önlem:** `kod/artirim.py`. Yalnız train karelerine, örnek başına aynı parametreyle (tohumlu): siyah-beyaz %25, Gauss bulanıklığı %50 (sigma 0,3–1,5), JPEG sıkıştırma %50 (kalite 35–90). Val ve test kareleri değişmez.

**Ölçüm (kat1, Normal/suç dengeli doğruluk, A = train içi CV, B = testte):**
| İpucu | Artırımsız A / B | Artırımlı A / B |
|---|---|---|
| PNG boyutu | 0,611 / 0,766 | 0,572 / 0,705 |
| Netlik | 0,583 / 0,638 | 0,543 / 0,606 |
| Renk | 0,527 / 0,583 | 0,528 / 0,654 |
| Üçü birlikte | 0,597 / 0,766 | 0,577 / 0,721 |

**Yorum:** Artırım ipucunu azaltıyor ama tamamen silmiyor; kalan kısım veri setinin sahne içeriğinden. Raporda kısıt olarak yazılacak. Eğitimden sonra ek kontrol: model val'de, siyah-beyaz ve bulanıklaştırılmış karelerle de ölçülecek; sonuç belirgin düşerse doku kısayolu kullanıyor demektir.

**Çıktı:** `manifest/artirim_kisayol.json` (kat2 sonucu ölçüm bitince eklenir)

---

## Adım 9 — H2 eğitim kodu (yazıldı, model kurulumu bekleniyor)

Kurallar: `KOD_KURALLARI.md`. Kod: `kod/egitim/` (her satırın yanında Türkçe açıklama var).

| Dosya | Ne yapar |
|---|---|
| `ayarlar.json` | Tek ayar kaynağı: Qwen3-VL-2B-Instruct [form 10], QLoRA 4-bit NF4 + çift niceleme, LoRA r=16 [form 11], 8 kare, 3 epoch |
| `ortak.py` | Yollar, tohum, SHA-256, ön koşullar (3 sızıntı testi geçmeden eğitim başlamaz), koşu manifesti |
| `hedef.py` | Kanıt-önce şema: istem (yalnız "Frame k" + kare; süre/dosya adı yok), hedef JSON (önce gözlem, sonra yalnız gözleme atıflı olay türü), şema denetleyicisi, kanıt bağlama (kare sırası → kare no, PTS, SHA-256 koddan; model hash uyduramaz) |
| `veri_kumesi.py` | Kat başına örnekler: olay modu (train = klip + Normal pencere) ve tam_video modu (baseline). Sabit 8 kare. Test kilidi. Denetim D1–D5 |
| `degerlendir.py` | Üretim + ölçüm: geçerli JSON, makro-F1, 13 sınıf doğruluğu, ikili, atıf doğruluğu Z, kapsama O, sınıf F1, karışıklık; sıfır-atış ve bozulma (gri/bulanık) seçenekleri; 4 kat özeti |
| `egit.py` | Kat başına sıfırdan QLoRA eğitimi; artırım yalnız train; en iyi epoch val makro-F1 ile; erken durma; train–val farkı; koşu manifesti |
| `test_son.py` | Testi yalnız bir kez açar (`--onayliyorum`, kilit dosyası önce yazılır); ana model + baseline + sıfır-atış; 4 kat ortalaması ± std |

**Veri listeleri (`egitim/veri/`):** 4 kat × 2 mod üretildi, hepsi denetimden geçti. Örnek: kat1 olay train 1.517 örnek / 732 video, val 84. Gözlemi olmayan suç örnekleri train'den çıkarıldı (kat başına 3–4 olay, 5–8 tam_video; sebep: UCA zamanı güvenilmez 2 video Robbery105, Shooting030 ve karelere düşmeyen cümleler). Ek Normal pencerelerinin UCA metni yok; Normal'de kanıt listesi boş olabilir.

**Sınamalar (model olmadan):**
- Öz sınama: bozulmuş örneklerde denetim 5 hata yakaladı, test kilidi çalıştı, JSON denetleyici 9/9 vakada doğru.
- 9.209/9.209 hedef cevap şema denetiminden geçti (modele bozuk format öğretilmiyor).
- Ölçüm kodu: mükemmel tahmin makro-F1 0,987 / Z 0,998; hepsi bozuk 0; hep "Normal" ikili 0,50; yanlış kareye atıf Z 0,024.

**Bekleyen:** PyTorch (CUDA), transformers, peft, bitsandbytes, accelerate kurulumu ve Qwen3-VL-2B indirimi (kullanıcı onayı). Ardından duman testi: `python kod/egitim/egit.py --kat kat1 --mod olay --deneme 16`.

---

## Adım 7h — 130 klip kontrol sayfası (C6 hazırlığı)

Kural tabanlı klipler (7c) olay anını gerçekten gösteriyor mu? Bunu ölçmek için bir kontrol sayfası hazırlandı. Kontrolün kendisi kullanıcıda.

- **`kod/audit_sayfasi.py`**: `olay_klipleri/audit_kontrol.html` dosyasını üretir. Her klip için şunları gösterir:
  - orijinal videonun klip aralığı (oynatıcı klip başında başlar, sonunda durur);
  - aralıktan 6 kanıt karesi ve PTS saniyeleri;
  - klibi seçtiren UCA cümlesi (İngilizce; 41 klipte Türkçe çeviri de var).
- **Kararlar:** Doğru / Kısmen / Yanlış / Anlaşılmıyor ve not. Klavyeden 1–4 tuşlarıyla verilir. Tarayıcıda saklanır ve "CSV indir" ile dışa aktarılır.
- **Yerel sunucu:** `--ac` seçeneği sayfayı yalnız 127.0.0.1'de açar. Python'un hazır sunucusu video atlamayı (Range) desteklemediği için Range destekli küçük bir sunucu eklendi. Sayfa internete hiçbir şey göndermez; videolar lisans gereği paylaşılmaz.
- **Sınama:**
  - 130 kart, kareler ve video yüklendi.
  - Video klip anından başlayıp (49 sn) klip sonunda (≈59 sn) durdu.
  - CSV dışa aktarma doğru çalıştı.
  - Yalnız 1 video (Assault017, MJPG) tarayıcıda oynamıyor; o klip için kareler kullanılır.
- **`kod/audit_sonuc.py`**: indirilen CSV'yi denetler (yabancı kayıt, sınıf/zaman uyumu, eksik karar). Ürettiği dosyalar:
  - `audit_sonuc.csv`: `audit_sample.csv`'ye karar ve dogru_mu eklenir; asıl dosya değişmez.
  - `audit_sonuc.json` ve `audit_sonuc.txt`: sınıf bazında sonuçlar.
- **Ölçütler:**
  - Katı doğruluk = D/(D+K+Y).
  - Esnek doğruluk = (D+K)/(D+K+Y).
  - "Anlaşılmıyor" paydaya girmez.
  - %95 Wilson güven aralığı verilir (sınıf başına 10 klip az).
  - Karar kuralı: genel ≥ %90 ise klipler kalır; < %90 olan sınıflar 7b ile düzeltilir.
- Betik sahte kararlarla sınandı. Deneme çıktıları silindi.

## Adım 7i — Kliplerin resmî zaman etiketleriyle otomatik karşılaştırılması (C6 tamamlayıcısı)

Kullanıcı kararı (2026-12-06): **otomatik karşılaştırma + 130 klibin elle kontrolü** birlikte yapılacak.

- **`kod/klip_resmi_karsilastirma.py`**: UCF-Crime'ın resmî olay aralıklarını (`Temporal_Anomaly_Annotation_for_Testing_Videos.txt`, 140 suç videosu) kliplerle karşılaştırır. Klip listelerine dokunmaz, yalnız rapor yazar.
- **Ölçülen:** 1777 klibin 227'si; yalnız etiketi olan videolardan gelenler ölçülebiliyor.
- **Sonuç (GENEL):**

  | Ölçü | Oran |
  |---|---|
  | Klibin ≥%50'si olay aralığında | %39 |
  | En az kısmen örtüşen | %66 |
  | Olaya ≤5 sn yakın | %71 |

  - Zayıf görünen sınıflar: Shoplifting (örtüşen %41), Stealing (%41), Burglary (%61), Arrest (%62).
  - Güçlü görünen sınıflar: Fighting, Vandalism, Explosion, RoadAccidents.
  - Abuse, Assault, Fighting, Robbery ve Vandalism'de 10'dan az klip var; bu sınıfların oranları güvenilmez.
- **Yorum:** Resmî etiketler dar tutulmuş olabilir; UCA cümleleri olayın öncesini ve sonrasını da anlatıyor. Bu yüzden sonuç tek başına karar değil, elle kontrolle birlikte raporlanacak. Yine de %90 hedefinin bazı sınıflarda tutmayabileceğine işaret ediyor.
- **Sızıntı:** Resmî etiketler test videolarına ait. Yalnız veri kalitesini ölçmek için kullanıldılar; eğitime, ayar seçimine ve değerlendirmeye girmiyorlar.
- **`audit_sonuc.py` eki:** Örneklemdeki 23 klip etiketli videolardan geliyor. Bu kliplerde kullanıcının kararı resmî etiketle karşılaştırılır (uyum oranı ve çapraz tablo).
- **Çıktılar:** `olay_klipleri/resmi_karsilastirma.{csv,json,txt}`.

## Adım 7j — 130 klip kontrolünün sonucu ve Shoplifting düzeltmesi (C6)

**Elle kontrol sonucu (kullanıcı, 2026-12-06; `olay_klipleri/audit_sonuc.txt`):**
- Genel katı doğruluk %74 (GA %66–81), esnek doğruluk %84. Hedef %90'ın altında.
- En zayıf sınıflar: Shoplifting %20, Burglary %40, Arrest %50, Vandalism %70.
- %90 ve üstü: Abuse, Assault, Explosion, Fighting.
- Kullanıcının kararları, resmî zaman etiketi olan 23 klipte resmî etiketle %78 uyumlu. Kullanıcının "yanlış" dediği 4 klibin 4'ü de resmî olaya uzak çıktı; yani elle kontrol tutarlı.

**Shoplifting düzeltmesi (`kod/klip_duzeltme.py`, kullanıcı isteği: "olay anı kısa, yarım, eksik"):**
- **Sebep:** 7c'nin birinci düzey kelimeleri ("put/took/bag/shelf") normal alışverişi yakalıyordu. Asıl hırsızlık cümleleri ikinci düzeyde kaldığı için seçilmiyordu. Klipler de yalnız cümle süresi ±1 sn olduğu için kısaydı.
- **Yeni kural (`Shoplifting_v2`, yalnız metin):** Yalnız hırsızlığa özgü cümleler seçiliyor:
  - giysiye ya da çantaya saklama (iyelik zorunlu; böylece "kırmızı etekli kadın" gibi tanımlar elenir);
  - çalma, gizlice yapma, ödemeden çıkma ve kaçma kelimeleri;
  - "elini cebine koydu" kalıbı hariç tutuluyor.

  Seçilen cümlenin iki yanına **±4 sn bağlam** ekleniyor (ürünü alma ve uzaklaşma anları için). Hırsızlık cümlesi olmayan videodan klip çıkmıyor.
- **Sonuç:** 50 videonun 36'sından 51 klip çıktı (eski 7c'de 174 klip vardı); 14 videoda hırsızlık cümlesi yok.
- **Bağımsız ölçüm (sonradan):** Resmî zaman etiketiyle örtüşme %41'den **%77'ye** çıktı. Kurallar resmî etiketlere bakılmadan yazıldı; etiketler yalnız sonradan ölçüm için kullanıldı.
- **Sızıntı güvencesi:**
  - Eski zincir değişmedi; düzeltme ayrı ve hash zincirli bir dosyada: `olay_klipleri/duzeltmeler/Shoplifting_v2.jsonl`.
  - Kat rolleri bölme tablosundan alınıyor.
  - `veri_kumesi.py` düzeltmeyi denetleyip kullanıyor ve SHA-256'sını veri özetine yazıyor.
  - Testler: 71/71, 30/30 ve 37/37 geçti; düzeltme doğrulaması ve 8/8 veri listesi denetimi de geçti.
- **Doğrulama örneği:** Kuralları yazarken incelenen 9 video hariç tutularak 10 yeni klip seçildi: `duzeltmeler/Shoplifting_v2_audit.csv`. Kullanıcı bu klipleri kontrol edecek:
  - sayfa: `python kod/audit_sayfasi.py --ornek olay_klipleri/duzeltmeler/Shoplifting_v2_audit.csv --ac`
  - sonuç: `python kod/audit_sonuc.py <csv> --ornek olay_klipleri/duzeltmeler/Shoplifting_v2_audit.csv`
- **Doğrulama sonucu (kullanıcı, 10 yeni klip; `duzeltmeler/Shoplifting_v2_audit_sonuc.txt`):**
  - Doğru 9, Kısmen 1, Yanlış 0.
  - Katı doğruluk **%90** (GA %60–98; eskisi %20), esnek doğruluk %100.
  - Resmî etiketi olan 5 klipte uyum %100.
  - **Shoplifting_v2 kabul edildi.**

**Tur 2 — Arrest, Burglary, Vandalism (kullanıcı onayı: "Evet, düzelt"):**
- **Arrest_v2:**
  - Önceki hata: "police" kelimesi tek başına yetiyordu.
  - Yeni kural: yakalama eylemi (kelepçe, yere bastırma, zaptetme) gerekiyor ya da aynı cümlede polis ile zor kullanma/kontrol fiili birlikte geçmeli. Bağlam ±3 sn.
  - Sonuç: 48 videonun 43'ünden 66 klip (7c'de 135).
- **Burglary_v2:**
  - Yeni kural: içerideki eylem aranıyor: çalma, eşya ya da kasa taşıma, kırma, kasa/çekmece açma, arama, araca yükleme, başarılı zorla giriş.
  - Kapıyı zorlayıp açamamak sayılmıyor; kullanıcı kontrolünde bu tür klip "yanlış" bulunmuştu. Bağlam ±4 sn.
  - Sonuç: 100 videonun 72'sinden 138 klip (7c'de 220).
- **Vandalism_v2:**
  - Yeni kural: mala zarar eylemi aranıyor: kırma, sprey boya, devirme, nesneye fırlatma/tekmeleme, kesme. Bağlam ±3 sn.
  - Sonuç: 50 videonun 39'undan 52 klip (7c'de 69).
- **Kullanıcının "yanlış" bulduğu klipler:**
  - Arrest014, Burglary087, Vandalism021 ve Vandalism041 artık klip üretmiyor.
  - Arrest036'da klip, polisin kadını yakaladığı ana kaydı.
- **Bağımsız ölçüm (resmî etiket, sonradan; klip sayısı az):**

  | Sınıf | Örtüşme (eski → yeni) | Klip sayısı |
  |---|---|---|
  | Arrest | %62 → %57 | 7 |
  | Burglary | %61 → %56 | 16 |
  | Vandalism | %100 → %100 | 6 |

  Bu ölçüt iyileşme göstermiyor. Asıl karar kullanıcı kontrolüyle verilecek. Resmî etiketler kural ayarı için KULLANILMADI (sızıntı).
- **Sızıntı ve denetim:** Testler 71/71, 30/30 ve 37/37 geçti. Düzeltme doğrulaması GEÇTİ. 8 eğitim listesinin denetimi GEÇTİ.
- **Eğitime etkisi:** kat1 olay modunda train örnekleri 1460'tan 1324'e indi. Klip çıkmayan videolar olay modunda yer almıyor; tam_video modunda kullanılıyor.
- **Doğrulama örneği:** 30 klip (sınıf başına 10), kuralları yazarken incelenen videolar hariç.
  - Dosya: `duzeltmeler/kontrol_Arrest_Burglary_Vandalism.csv`.
  - Sayfa: `python kod/audit_sayfasi.py --ornek olay_klipleri/duzeltmeler/kontrol_Arrest_Burglary_Vandalism.csv --ac`
- **Tur 2 doğrulama sonucu (kullanıcı, 30 klip; `duzeltmeler/kontrol_Arrest_Burglary_Vandalism_sonuc.txt`):**

  | Sınıf | Doğru | Kısmen | Yanlış | Anlaşılmıyor | Katı doğruluk |
  |---|---|---|---|---|---|
  | Arrest | 9 | 0 | 0 | 1 | %100 (eskisi %50) |
  | Burglary | 8 | 1 | 0 | 1 | %89 (eskisi %40) |
  | Vandalism | 10 | 0 | 0 | 0 | %100 (eskisi %70) |

  - Üç sınıfta hiç yanlış klip yok. Esnek doğruluk hepsinde %100. Resmî etiketi olan 2 klipte uyum %100.
  - Burglary %90 sınırının bir klip altında kaldı: tek eksik bir "kısmen" kararı, güven aralığı %90'ı içeriyor. Bu yüzden kural yeniden ayarlanmadı; tek klibe göre ayar aşırı uyum olurdu.
  - **Arrest_v2, Burglary_v2 ve Vandalism_v2 kabul edildi.**
- **Güncel genel tahmin:** Düzeltilen 4 sınıfta yeni kontrol, diğer 9 sınıfta 130'luk kontrol kullanıldı. Katı doğruluk 110/122 = **%90**; başlangıçta %74'tü.

**Tur 3 — RoadAccidents, Robbery, Shooting, Stealing, Arson (kullanıcı onayı: "Evet, onları da"):**

| Sınıf | Eski sorun | Yeni kural | Klipli video / klip (7c klip) |
|---|---|---|---|
| RoadAccidents | "accident", "the hit vehicle" kazanın sonrasını seçiyordu | çarpışma anı fiili; sonrası ifadeleri çıkarılır | 134/145, 148 (169) |
| Robbery | "cashier/handed/money" alışverişi seçiyordu | silah, gasp, zorla alma, eller havada, tezgâhı parçalayıp alma | 121/148, 150 (233) |
| Shooting | "pointed/raised/fell" tek başına yetiyordu | ateşli silah ya da ateş etme | 36/49, 45 (56) |
| Stealing | "motorcycle/drove/started" geçen araçları seçiyordu | kurcalama, kilit kırma, camdan alma, aracı itip götürme, araca girme | 69/100, 111 (231) |
| Arson | "fire" itfaiyeyi, "smoke" yalnız dumanı seçiyordu | ateşe verme, benzin dökme, yangının başlaması; itfaiye ve "yanmış" sıfatı çıkarılır | 47/50, 72 (107) |

- Bağlam ±3 sn.
- 130'luk kontrolde yanlış ya da kısmen bulunan kliplerin hepsi ya kalktı ya da olay anına kaydı. Örnekler: RoadAccidents120 artık devrilme anı; Robbery098 artık silahlı giriş; Stealing079'dan klip çıkmıyor.
- **Bağımsız ölçüm** (resmî etiket, sonradan; ayar için kullanılmadı):

  | Sınıf | Örtüşme (eski → yeni) | Not |
  |---|---|---|
  | RoadAccidents | %85 → %96 | |
  | Robbery | %83 → %100 | 6 klip |
  | Shooting | %77 → %89 | |
  | Stealing | %41 → %100 | 4 klip |
  | Arson | %80 → %71 | düştü |
- **Sızıntı ve denetim:** Testler 71/71, 30/30 ve 37/37 geçti. Düzeltme doğrulaması GEÇTİ. 8 eğitim listesinin denetimi GEÇTİ.
- **Eğitime etkisi:** kat1 olay modunda train örnekleri 1517'den 1105'e indi (bütün düzeltmeler birlikte). Bunun sebebi, yanlış ve genel kliplerin çıkarılması. Klipsiz videolar olay modunda yer almıyor, tam_video modunda kullanılıyor.
- **Doğrulama örneği:** 50 klip (sınıf başına 10).
  - Dosya: `duzeltmeler/kontrol_RoadAccidents_Robbery_Shooting_Stealing_Arson.csv`.
- **Tur 3 doğrulama sonucu (kullanıcı, 50 klip):**

  | Sınıf | Katı doğruluk |
  |---|---|
  | Arson | %90 |
  | RoadAccidents | %100 |
  | Robbery | %90 |
  | Shooting | %100 |
  | Stealing | %100 |

  Hiç yanlış klip yok. **Kabul edildi.**

### C6 kapanışı (2026-12-06)
- **Son doğruluk:** 9 sınıfta yeni kontrol, 4 sınıfta (Abuse, Assault, Explosion, Fighting; 7c kuralı) 130'luk kontrol kullanıldı. Genel katı doğruluk **118/124 = %95** (başlangıç %74). Hedef %90 tuttu.
- **Bağımsız ölçüm:** Son klip setinin resmî olay aralığıyla örtüşmesi %66 → **%81** (165 klip).
- **Klipler:** 1.777 → **1.216** (kat1 train 886). En az: Shooting 30, Vandalism 32, Shoplifting 35. En çok: RoadAccidents 131.
- **Normal pencereler yeniden üretildi** (`normal_pencereler.py` artık düzeltmeli klip listesini kullanıyor):
  - Yeni klipler daha uzun: medyan 13,7 → 16,8 sn.
  - Sonuç: 249 pencere, KS 0,111, 45 uzun pencere sığmadı.
  - Eski hâli: `veri/arsiv_normal_pencereler_7c/`.
- **Kısayol testi tekrarlandı** (`kisayol_testi_kare.py` artık düzeltmeli listeyi kullanıyor):

  | Özellik | Önce | Şimdi |
  |---|---|---|
  | Yalnız süre | 0,529 | 0,537 |
  | Tümü | 0,627 | 0,655 |
  | Süre hariç | 0,622 | 0,649 |

  Şans 0,50. Süre kısayolu yok. Doku yanlılığı biraz arttı; eğitim artırımı devam ediyor. Eski sonuç: `manifest/arsiv_kisayol_7c/`.
- **Testler:** 71/71, 30/30, 37/37. Düzeltme zinciri GEÇTİ. 8 eğitim listesinin denetimi ve öz sınama GEÇTİ.
- **Mühürler (SHA-256, ilk 16 karakter):**
  - `normal_pencereler.csv`: 7f740eaa647de860
  - Shoplifting_v2: fe7310a15fca61e3
  - Arrest_v2: 0152c13a1eab0f7f
  - Burglary_v2: a67be0d9baeabeca
  - Vandalism_v2: 8fcc4c2d1ea14875
  - RoadAccidents_v2: faba73bd996a47b9
  - Robbery_v2: 3c3f89e57748f7d9
  - Shooting_v2: b0e5cb0c1900eb30
  - Stealing_v2: e2b1e1d45c4236c3
  - Arson_v2: 0447c23ad2fb84e3
- **Ayrıntılı rapor:** `raporlar/C6_Olay_Klibi_Dogrulama_Raporu.md`.


## Adım 9b — Eğitim sonrası dış test için veri seti araştırması (H2/H3/H4 hazırlığı)
- **Amaç:** Eğitilen modelin UCF-Crime dışındaki videolarda da suç türünü tanıyıp tanımadığını görmek (genellenebilirlik). Bunun için çok sınıflı suç ve anomali veri setleri araştırıldı.
- **Adaylar:**
  - **XD-Violence** (4.754 video, 6 sınıf; 5'i bizimle ortak): birinci aday, yalnız resmî test kümesi.
  - **MSAD** (720 video, 14 sahne; 7 ortak sınıf): ikinci aday.
  - **CUVA** (1.000 video, neden-sonuç metinleri): H3/H4 açıklama değerlendirmesi için.
  - **SCVD:** silahlı şiddet, yardımcı.
  - **UBnormal:** sentetik; yalnız "Emin değilim" davranışını sınamak için.
  - UCF-Crime'dan türetilmiş Kaggle/HF kare setleri **sızıntı** olduğu için kullanılmayacak.
- **Kurallar:**
  - Dış setler yalnız eğitim bittikten sonra ve bir kez kullanılacak.
  - Önce 1.048 videoyla pHash kopya taraması yapılacak.
  - Sınıf eşlemesi önceden sabitlenecek.
  - Lisans koşullarına uyulacak.
- Hiçbir veri indirilmedi.
- **Rapor:** `raporlar/Dis_Test_Veri_Setleri_Arastirmasi.md`. Haftalık rapora iş satırı olarak eklendi (2 sayfa korundu).

---

## Adım 10 — H3 ve H4'ün modelsiz kısımları (2026-12-06)

Model kurulumu beklenirken, öneri formundaki H3 ve H4 ölçütlerinin **modele ihtiyaç duymayan** parçaları yazıldı ve bilinen doğru/yanlış örneklerle sınandı. Hiçbir kütüphane kurulmadı (yalnız Python + numpy). Test kümesine dokunulmadı.

**1. Türkçe adli rapor üreticisi — `kod/rapor/adli_rapor.py` (H3)**
- Girdi: modelin kanıt-önce JSON'u, `hedef.kanit_bagla()` ile kare no, PTS ve SHA-256'ya bağlanmış hâli.
- ISO 21043-4 ilkeleri: gözlemler ile yorum ayrı bölümde; yorum yalnız atıf yaptığı gözlem numaralarıyla yazılır; yöntem, sınırlılıklar ve belirsizlik açıkça belirtilir.
- Güven eşiğin altındaysa ya da dayanak gözlemleri doğrulayıcı reddederse olay türü **yazılmaz**: "Emin değilim — uzman incelemesine".
- Delil manifestosu: her kare dosyası diskten yeniden okunur, SHA-256 karşılaştırılır, satır satır sonuç yazılır.
- Rapor deterministik: saat ya da rastgele değer yok; rapor no içerikten türetilir.
- Türkçe: sınıf adları sabit sözlükten, gözlem cümleleri daha önce çevrilen 2.844 UCA cümlesinden. Sözlükte olmayan cümle için çeviri **uydurulmaz**; İngilizce aslı "çevirisi yok" notuyla yazılır. Her gözlemin İngilizce aslı raporda durur.
- Öz sınama 9/9 GEÇTİ: zorunlu alanlar %100 dolu, manifest %100 doğrulandı, iki üretim birebir aynı, bozulmuş hash yakalandı, eşik altı → "Emin değilim", eşik üstü → tür yazılıyor, doğrulayıcı reddi → yorum yok, girdide olmayan olgu eklenmiyor, çevirisi olmayan cümle uydurulmuyor.
- Örnek rapor: `raporlar/ornek_adli_raporlar/ORNEK_Abuse014_x264.{md,json}`. Bir train örneğinin **hedef cevabından** üretildi ve raporun başında "ÖRNEK RAPOR, model çıktısı değil" yazıyor.

**2. AGS hesaplama betiği — `kod/dogrulama/ags.py` (H3/H4, form 4.2)**
- AGS = 0,4·(1 − H) + 0,3·Z + 0,3·O. Z ve O zaten `degerlendir.py`'de hesaplanıyor; H ifade etiketlerinden (destekleniyor / desteklenmiyor / çekimser) gelir.
- Çekimser ifadeler H'ye girmez. Her şeye çekimser kalan sistemde H tanımsız sayılır, 0 sayılmaz; böylece sistem mükemmel görünemez.
- H4 karşılaştırması: halüsinasyonda göreli düşüş ≥ %15 ve yanıtlama ≥ %80 iken AGS artışı.
- Doğrulayıcı–insan uyumu: Cohen κ [15] ve Landis–Koch yorumu [16] (ölçüt κ ≥ 0,41).
- Öz sınama 13/13 GEÇTİ (ör. H=0,1, Z=0,5, O=0,6 → AGS 0,69; bilinen 2×2 tablo → κ 0,40).

**3. Kalibrasyon ve "Emin değilim" eşiği — `kod/dogrulama/kalibrasyon.py` (H4)**
- ECE, Guo vd. [13] gibi 15 eşit kutuyla; sıcaklık ölçekleme (val NLL'sini en küçük yapan T).
- Eşik, Geifman & El-Yaniv [14]'e göre: (a) yanıtlama ≥ %80 koşuluyla seçici riski en düşük eşik, (b) SGR ile riski güvenceli eşik; risk–kapsama eğrisi ve AURC.
- **Sızıntı koruması:** sıcaklık ve eşik seçen fonksiyonlar yalnız `rol="val"` ile çalışır; başka rolde kod durur.
- Öz sınama 12/12 GEÇTİ: kusursuz kalibre veride ECE < 0,01; bilinen T=2,5 → 2,512 bulundu ve ECE düştü; elle hesaplanabilen örnekte doğru eşik; test rolünde seçim engellendi.

**Kalanlar (model ya da kurulum gerektirir):** gerçek model çıktılarıyla raporlar ve 50 raporun elle kontrolü, Qwen3-VL-8B + YOLO11 doğrulayıcısı (kurulum onayı), ~150 ifadelik elle etiketleme, κ / ECE / halüsinasyon ölçümleri, Gradio demosu.

---

## Adım 10b — Kurulum denemesi ve 2. Hafta raporu (2026-12-06)

- **Model sürümü sabitlendi:** `ayarlar.json` → `model_surumu` = `89644892e4d85e24eaac8bacfd4f463576704203` (Qwen3-VL-2B-Instruct, Apache-2.0, 4,3 GB). `degerlendir.model_yukle()` bu sürümü yüklüyor. İndirme sürüyor.
- **PyTorch 2.12.1 (CUDA 13.0) kuruldu ama açılamıyor.** Windows Akıllı Uygulama Denetimi (açık) `torch/lib/c10.dll` dosyasını engelledi (CodeIntegrity olayları 3033/3077/3118). Hiçbir güvenlik ayarı değiştirilmedi. Seçenekler: başka CUDA derlemesi, WSL2, Colab T4.
- Ayar dosyası değiştiği için örnek rapor yeniden üretildi (AR-93AD0F90B2D4). Öz sınamalar yeniden çalıştırıldı: 9/9, 13/13, 12/12.
- **2. Hafta raporu:** `raporlar/Haftalik_Ilerleme_Raporu_Hafta2.{md,docx,pdf}` (Word/PDF 1. Hafta şablonuyla, 2 sayfa). Dönem 07.12–13.12.2026 (1. Hafta raporu 06.12'de kapandığı için). Genel ilerleme %45 (H1 100, H2 20, H3 40, H4 20). Git deposu yok, commit kanıtı yerine SHA-256 değerleri verildi. Kullanıcının isteğiyle kurulum çalışmaları bu rapora yazılmadı (kurulum tamamlanmadığı için).
- **2. Hafta raporu 1. Haftaya birleştirildi** (kullanıcı: bütün işler aynı haftada yapıldı). `raporlar/Haftalik_Ilerleme_Raporu_Hafta1.{docx,pdf}` güncellendi: 8 iş satırı (H3/H4 modelsiz modüller eklendi, dış test H2 satırına katıldı), H3 %40, H4 %20, genel %45, 2 sayfa. Eski Hafta 1 ve Hafta 2 dosyaları `raporlar/eski_surum_06-12_H3H4oncesi/` altında.
- **Hafta 1 raporu yeniden yazıldı** (kullanıcı isteği): iş satırları kısa ve açıklayıcı; bulgular 4, kararlar 6 madde; Kanıtlar bölümü gerçekten karşılaşılan durumlarla (Assault050 = Robbery138 kopyası, UCA açıklama sorunları, 7,7 GB bellek taşması, indirme kopması, klip/kısayol ölçümleri); gelecek hafta planı ders konularıyla (adli bilişim araçları, görüntü ve video analizi, vaka analizi, görüntü iyileştirme / delil bütünlüğü). 2 sayfa. Önceki hâli `raporlar/eski_surum_06-12_aciklama_oncesi/`.
- **Sıralı durum belgesi:** `raporlar/Proje_Durumu_Yapilanlar_ve_Yapilacaklar.md` — kullanıcı, işlerin hepsinin tek haftada yapıldığını belirtti; baştan sırayla 17 yapılan ve 19 yapılacak iş tek belgede.
- **Hafta 1 iş satırları tam cümleyle yeniden yazıldı** (kullanıcının örnek verdiği açık anlatım biçiminde). Yazı tipi ve kenar boşluğu değiştirilmedi, metin kısaltılarak 2 sayfa korundu. Önceki hâli `raporlar/eski_surum_06-12_cumle_oncesi/`. Yeni SHA-256: docx `465bcd0d91ffcdf8…`, pdf `57e042503c32a478…`.
- **Hafta 1 durum sütunu düzeltildi** (kullanıcı isteği): H3 ve H4 satırları (7 ve 8) "Devam ediyor" yapıldı. Bu satırlardaki kod yazıldı ve sınandı, ancak model çıktısıyla gerçek rapor ve ölçüm yapılmadı. Bitti sayılanlar yalnız H1'in 5 satırı. Önceki hâli `raporlar/eski_surum_06-12_durum_oncesi/`.
- **Hafta 1 bulguları kaynaklarla yazıldı** (kullanıcı isteği): her bulgu dayandığı öneri formu kaynağıyla birlikte verildi ([7], [2], [8], [3], [9]). Kararlar tek cümleye indirildi ([6], [13], [14]). Sayfa sayısı 2. Önceki hâli `raporlar/eski_surum_06-12_kaynakli_bulgu_oncesi/`.
- **Hafta 1 raporu düzenlendi (kullanıcı isteği):**
  - Açıklama kutusu bölümlere ayrıldı: veri bütünlüğü, 5 bulgu (kaynaklarla), kurallar ve kararlar.
  - Kanıtlar bölümüne kat başına video tablosu eklendi (`bolme/katN_*.txt`'den sayıldı). Train / val / test / dışarıda / toplam: Kat 1 786/84/168/10, Kat 2 785/84/168/11, Kat 3 784/84/168/12, Kat 4 786/84/168/10; her katın toplamı 1.048.
  - Kazanım kutusuna plana göre durum yazıldı: takvimde 1. hafta yalnız H1'i kapsıyordu (beklenen %25), gerçekleşen %45, yani plan önde.
  - Sayfaya sığması için iş satırları ve hedef açıklamaları kısaltıldı; rapor 2 sayfa.
  - Önceki hâli `raporlar/eski_surum_06-12_tablo_oncesi/`.
- **Olay klibi süre ve PTS kaydı (kullanıcı isteği):** yeni betik `kod/olay_sure_kaydi.py` hiçbir veriyi değiştirmeden `raporlar/ekler/` altına yazıyor.
  - **Kayıt:** `olay_klibi_sure_pts_kaydi.csv` (1.216 klip) ve `olay_klibi_sure_pts_ozet.txt`. Son klip seti, dokunulmayan 4 sınıfta 7c kuralından, düzeltilen 9 sınıfta v2 kuralından oluşuyor.
  - **Sonuçlar:**
    - Video süresini aşan klip yok; kanıt karesi (PTS) içermeyen klip yok.
    - 785 videonun 29,06 saatinden 8,49 saati klip olarak işlendi; %70,8'i atlandı. 10 dakikadan uzun 13 videoda atlanan pay %79,5.
    - Örnek: Arson019 70,3 dk; tek klip, 15,7 sn.
    - Resmî etiketli 165 test klibinin 134'ü (%81) resmî aralıkla kesişiyor; bu değer C6 raporundaki oranla aynı.
  - **Öncesi/sonrası görseli:** `kural_once_sonra_Shoplifting001.png`.
    - Kareler mühürlü kanıt karelerinden alındı, SHA-256 değerleri yeniden doğrulandı.
    - Eski klip 106,8–144,8 sn: elle kontrolde yanlış, resmî olaya 40 sn uzak.
    - v2 klibi 53,9–78,0 sn: resmî olayın (51,7–66,7 sn) %85'ini kapsıyor.
  - **Veri kaynakları:** UCA açıklamaları GitHub'dan (`Surveillance-Video-Understanding-main.zip`), videolar Hugging Face'ten (AllenXeon/ucf_crime) indirildi.
  - **Hafta 1 raporu:** Kanıtlar bölümüne bu iki madde eklendi; rapor 2 sayfa (PDF sayfa sayısı ayrıca doğrulandı). Önceki hâli `raporlar/eski_surum_06-12_pts_kaydi_oncesi/`.
- **Qwen3-VL-2B indirildi** (sabit sürüm `89644892…`, Hugging Face önbelleğinde). PyTorch sorunu sürdüğü için eğitim hâlâ bekliyor.
- **Literatür dayanağı belgesi:** `raporlar/Literatur_Dayanagi.md`. Her adım için kaynak ne yaptı, biz nasıl uyguladık ve nerede ayrıldık sorularını yanıtlıyor. Kapsadığı kaynaklar: UCF-Crime [7], UCA [8], SVQA [6], dış test setleri, ISO/IEC 27037 [1], SHA-256 [2], SWGDE [3], MOG2 [9], Qwen3-VL [10], QLoRA [11], [17]–[23], [13]–[16]. Formda olmayan 4 ek kaynak eklendi: pHash (Zauner), LoRA (Hu), kısayol öğrenme (Geirhos) ve Wilson aralığı. Kaynak sayıları formdan, proje sayıları kayıt dosyalarından alındı.

---

## Kararlar (2026-12-06, kullanıcı onayı)

1. **Ek Normal videolar** kanıt kareleri bittikten sonra bölmeye eklenecek. Kare betiği çalışırken video envanteri değiştirilmeyecek.
2. **Olay anı kaynağı: 7c** (kural tabanlı 1777 klip). Kullanıcı `audit_sample.csv` içindeki 130 klibi kontrol edecek. Doğruluk %90 ve üzeriyse 7c kalacak. Altında kalan sınıflar 7b ile elle düzeltilecek. Ölçülen oran raporlanacak.
3. **Normal pencereler:** Uzunluklar suç kliplerinin dağılımından havuz düzeyinde çekilecek. Eğitimde her örnekten (suç klibi, Normal pencere, val ve test videosu) **aynı sayıda kare** alınacak. Uzunluk farkı KS istatistiğiyle ve son kısayol testiyle raporlanacak.
4. **SVQA kapsam dışı.** Gerekçe: SVQA UCA üzerine kurulu, kendi 8:2 bölmesi sızıntıya açık ve modelin sınıflandırma F1'ine katkısı yok. Kapsam dışı bırakılması sızıntı riskini sıfırlıyor. Öneri formundan bu sapma raporda açıkça belirtilecek.

---

## Genel ilkeler

1. **Bölme video düzeyinde:** Bir videonun hiçbir parçası aynı katta hem eğitimde hem testte bulunmaz.
2. **Test kümesine dokunulmaz:** Hiperparametre, kalibrasyon ve eşik seçimi val kümesinde yapılır.
3. **Orijinal videolar değiştirilmez:** Videolar salt okunur tutulur ve SHA-256 ile mühürlenir.
4. **Tekrarlanabilirlik:** Sabit tohum kullanılır. Araç sürümleri, parametreler ve dosya hash'leri manifestlere yazılır.
