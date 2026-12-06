# Proje Planı — Sızıntısız 4 Katlı Bölme ve Veri Hazırlama (H1)

Ders: YZM365 Adli Bilişim · Öneri formu: `Proje_Oneri_Formu_Merve_Taskin_adli_bilisim.pdf`

## Temel karar

- **Protokol:** UCF-Crime resmî **Action Recognition** bölmesi, 4 kat (fold).
- **Sınıflar:** 13 suç sınıfı + Normal = 14 sınıf. Her sınıftan 50 video (toplam 700).
- **Her kat:** sınıf başına 38 eğitim ve 12 test videosu. Val kümesi eğitimden ayrılır: 32 eğitim + 6 val + 12 test.
- **Not:** 4 × 168 = 672 video test edilir. Resmî bölmedeki 700 videonun 28'i (sınıf başına 2) hiçbir katta teste girmez, hep eğitimde kalır.
- **Ek eğitim verisi:** Burglary, RoadAccidents, Robbery ve Stealing'in bölme dışındaki 300 videosu. Bunlar hiçbir katta teste girmez; yalnızca eğitime eklenir.
- **Raporlama:** 4 katın ortalaması ± standart sapma (makro-F1, doğruluk, AGS).
- **Kaynak dosyalar:** `resmi_bolme/UCF_Crimes-Train-Test-Split/Action_Recognition_splits/`

## Değişmez kurallar (sızıntı önleme)

1. **Bölme video düzeyindedir.** Bir videonun hiçbir parçası (kare, olay anı, UCA cümlesi, SVQA sorusu) aynı katta hem eğitimde hem testte bulunamaz.
2. **Test kümesine dokunulmaz.** Test videoları eğitimde, hiperparametre seçiminde, kalibrasyonda (ECE) ve "Emin değilim" eşiğinin seçiminde kullanılmaz. Bunların hepsi val kümesinde yapılır.
3. **UCA'nın kendi bölmesi kullanılmaz.** UCA'nın train kümesi, resmî test videolarının 214'ünü içeriyor. UCA metni ve zamanları:
   - eğitim videolarında **eğitim verisi** olarak,
   - test videolarında yalnızca **puanlama referansı** (AGS, olay aralığı) olarak kullanılır.
4. **Testte olay zamanı verilmez.** Test videoları tam haliyle işlenir; olay anını sistem kendisi bulur. UCA ile olay anı kesme işi yalnızca eğitim ve val için yapılır.
5. **Kopya ve benzer videolar** (aynı olay, farklı kamera ya da yeniden yükleme) aynı gruba konur. Bir grup katlar arasında eğitim ile test arasında bölünemez.
6. **Her şey kayıt altında.** Sabit tohum (seed), liste dosyalarının SHA-256'ları, araç sürümleri ve parametreler manifeste yazılır. Bölme her çalıştırmada birebir aynı çıkar.
7. **Orijinal videolar değiştirilmez.** Videolar salt okunur tutulur ve SHA-256 ile mühürlenir. Analiz yalnızca orijinal pikseller üzerinde yapılır.

## Adımlar

| # | Adım | Ne yapılır | Çıktı | Başarı ölçütü | Gerekenler |
|---|---|---|---|---|---|
| 1 | Envanter ve mühürleme | 950 videoyu salt okunur yap, SHA-256 al, süre/fps/kare sayısını kaydet | `manifest/videolar.csv` | 950/950 video hash'li | Python (var); ffprobe (FFmpeg kurulunca eklenir) |
| 2 | Kopya / benzer video kontrolü | Birebir kopyalar SHA-256 ile; görsel benzerler kare özetleri (algısal hash) ile bulunur | `manifest/benzer_gruplar.csv` | Her benzer çift elle onaylanmış | OpenCV (var) |
| 3 | Bölme listeleri | Resmî 4 kat okunur; val sınıf başına 6 video (seed sabit, gruplar korunur); 300 ek video eğitime eklenir | `bolme/kat{1-4}_{train,val,test}.txt`, `bolme/bolme_manifest.json` | Her katta sınıf başına 32/6/12 | — |
| 4 | Otomatik sızıntı testleri | Her katta train∩test = ∅, val∩test = ∅; test katları ayrık ve 700 videoyu kapsıyor; benzer gruplar bölünmemiş; sınıf sayıları doğru | `bolme/sizinti_raporu.txt` | Tüm testler GEÇTİ | — |
| 5 | UCA eşleme | Her videoya UCA etiketi bağlanır; kullanım rolü yazılır (eğitim verisi / puanlama referansı); UCA'da olmayanlar işaretlenir | `manifest/uca_esleme.csv` | 0 test videosunun UCA metni eğitimde | — |
| 6 | Normal videolar | Resmî bölmenin istediği 50 normal video (`Normal_Videos_for_Event_Recognition`, 1,1 GB) indirilir ve 1–4. adımlara dahil edilir | `ucf_crime/Normal_Videos_event/` | 50/50 video hash'li | **Kullanıcı onayı** (indirme) |
| 7 | Olay aralıkları (eğitim/val) | UCA cümlelerinden olay anı önerilir, insan onayından geçer, ±1–2 sn pay eklenir | `veri/olay_araliklari.csv` | Eğitimdeki UCA olaylarının ≥ %80'i kapsanmış | — |
| 8 | Kanıt kareleri | FFmpeg ile yeniden kodlamadan kareler çözülür; PTS alınır; MOG2 ve eşit aralıklı seçim yapılır; her kare SHA-256 ile mühürlenir | `veri/kareler/`, `manifest/kareler.csv` | Kare hash'leri %100 doğrulanır | **FFmpeg kurulumu** |

Adım 6'ya kadar her şey indirme ve kurulum olmadan yapılabilir. Normal videolar gelince 1–4. adımlar yalnızca o 50 video için yeniden çalıştırılır; bölme değişmez, çünkü resmî listede adları zaten belli.

## Bulgular (2026-12-05)

- **Birebir kopya:** `Assault050` ile `Robbery138` aynı dosya (SHA-256 `4ea6f0a2…2c6`). Assault050, 4. katın test kümesinde; Robbery138 ise bölme dışındaki ek eğitim videolarından biri. Eğitime alınırsa 4. katta test videosu "Robbery" etiketiyle eğitime girer (hem sızıntı hem etiket çelişkisi). **Karar: Robbery138 dışlanır.**
- **Normal videolar:** Bölmenin istediği 50 normal video (`Normal_Videos_for_Event_Recognition`), Anomaly Detection test normallerinin (`Testing_Normal_Videos_Anomaly`) birebir kopyaları. Eğitim normallerinin (800) kendi içinde ve test normalleriyle 15 kopya grubu var. Bu yüzden ileride ek eğitim normali alınırsa önce SHA-256 ile ayıklanmalı.

- **Adım 2 (benzerlik taraması):** pHash ile 16 aday çift bulundu. Claude'un önerisine göre 9'u aynı video, 7'si siyah kenar boşluklarından kaynaklanan yanlış alarm (kesin karar kullanıcıda, `manifest/benzer_adaylar.csv`). Aynı videolardan ikisi **resmî bölmenin içinde, farklı etiketle ve farklı katların testinde**: Arrest009 = Shooting015 (kat 1 / kat 2) ve Fighting044 = Assault008 (kat 4 / kat 1). Yani resmî protokolün kendisinde sızıntı var.
  - **Önerilen kural:** Test listelerine dokunulmaz (karşılaştırılabilirlik korunur). Bir gruptaki bir video bir katın testindeyse, aynı grubun diğer üyeleri o katın eğitim ve val kümelerinden çıkarılır.

## Durum

- [x] 1 · [x] 2 · [x] 3 · [x] 4 · [x] 5 · [x] 6 · [~] 7 (7b geçici) · [ ] 8 (FFmpeg 9.1 kuruldu)
- 7a (2026-12-05): `kod/adim7_olay_onerileri.py` 944 suç videosu için olay aralığı önerdi. Resmî UCF-Crime zaman etiketi olan 140 videoda ölçüldü (anahtar kelimeler bu etiketlere göre ayarlanmadı): ortalama kapsama 0,75 (medyan 0,94), kesinlik 0,40; videonun ortalama %36'sı seçiliyor, resmî olay ise videonun ortalama %20'si. Yani yöntem olayı genelde yakalıyor ama geniş seçiyor. İnceleme için 200 şüpheli video ve 50 rastgele örneklem ayrıldı (tohum 2026). İnceleme sayfasındaki 2844 farklı UCA cümlesi Claude tarafından Türkçeye çevrildi (`veri/ceviri/`); sayfada her İngilizce cümlenin altında mavi satır olarak görünür. Çeviri yalnızca okumaya yardımcıdır, kaynak İngilizce metindir; öneriler değişmedi (`olay_onerileri.json` birebir aynı). Kullanıcının isteğiyle 250 videonun ön kararını Claude verdi (`veri/claude_karar/karar_1..7.txt` → `kod/adim7_claude_karar_birlestir.py` → `claude_kararlari.json`). Kararlar **yalnızca metin okunarak** verildi, videolar izlenmedi. Sonuç: 24 video "suç anı yok", 31 video ⚠ (belirsiz ya da etiketle uyuşmuyor; örn. birçok Shooting videosunda ateş etme anlatılmıyor), 192 videoda seçim otomatik öneriden farklı. Sayfa bu kararlar işaretli olarak yeniden üretildi; her videoda 🤖 kutusunda Claude'un notu var. Tarayıcı kayıt anahtarı `olay_inceleme_v2` oldu, yani eski kayıtlar yeni işaretleri ezmez. Bekleyen iş: kullanıcı her videoyu kontrol edip "İnceledim"i işaretleyecek, sonra `veri/olay_kararlari.csv` dosyasını indirecek.
- 7c (2026-12-05): `kod/olay_kayitlari.py` yazıldı. UCA zamanları ve 3 düzeyli kelime kuralıyla (D1 → D2 → D3) **yalnızca en az bir katta train olan** suç videolarından klip kesiyor (UCA'lı 932 video). Hiçbir katta train olmayan 13 videoya dokunulmuyor. Val ve test tam video kalıyor. Çıktılar `olay_klipleri/` altında: hash zincirli `manifest_chain.jsonl` (her klipte `kat_rolleri` var), `katN_train_klipler.txt`, etiketsiz/atlanan raporları, `audit_sample.csv`. Doğrulama `--verify` ile yapılıyor. Sınıf başına 2 videoluk denemede 49 klip çıktı; zincir doğrulandı ve kurcalama testi hatayı yakaladı. Tam çalıştırma yapıldı (2026-12-05): 937 video işlendi, 1777 klip üretildi (D1 1662, D2 75, D3 40). Atlanan 61 video: 56 KELIME_ESLESMEDI, 5 UCA_YOK. --verify --orijinal sonucu sağlam. Klip sızıntı testi 30/30 geçti. `katlar/` kuruldu ve kat sızıntı testi (--tam-hash) 37/37 geçti. Kalan: kullanıcının audit_sample.csv kontrolü.
- 7d (2026-12-05): `kod/katlari_kur.py`, `katlar/katN/{train,val,test}/<Sınıf>/` klasörlerini NTFS hardlink ile kuruyor (kopya yok, ek yer yok). Train'de suç videoları için klip, Normal için tam video var. Val ve test tam video. Kurulumdan önce hash zinciri ve klip sızıntı testi zorunlu. `kod/katlar_sizinti_testi.py` F1–F10 testlerini çalıştırıyor, denemede 37/37 geçti ve bilerek eklenen sızıntıyı yakaladı. Silme sadece `--sil` ile yapılmalı (orijinalleri yeniden salt okunur yapıyor). **Eğitim kuralları:** Her kat sıfırdan başlar, kat checkpoint'i paylaşılmaz. Ayarlar val'de seçilir. Eşik, kalibrasyon ve normalizasyon kat içinde hesaplanır. Test bir kez çalıştırılır.
- 7b (2026-12-05, **GEÇİCİ**): `kod/adim7b_olay_araliklari.py`, `veri/olay_araliklari.csv` dosyasını üretti (944 suç videosu). Kaynak önceliği: insan onayı → Claude ön kararı → otomatik öneri. Şimdilik 250 video Claude kararıyla, 694 video otomatik öneriyle geldi. 24 videoda aralık yok ("suç anı yok" kararı). Eğitim/val rolündeki 933 videonun 909'unda aralık var. Toplam olay süresi 9,4 saat. Olayın kapladığı kısım, aralığı olan videolarda videonun ortalama %43'ü. Resmî etiketli 136 videoda ölçüm: kapsama 0,85, kesinlik 0,45. Özet: `manifest/olay_araliklari_ozet.json`. Kullanıcı `olay_kararlari.csv` dosyasını verince script yeniden çalıştırılacak; durum o zaman NİHAİ olur. Aralıklar yalnızca videonun train/val olduğu katlarda kullanılır.
- 5 (2026-12-05): `kod/adim5_uca_esleme.py` çalıştırıldı. 1000 videonun 993'ünde UCA var. UCA'da olmayan 7 video: Assault045, Assault046, Normal_Videos_417, RoadAccidents063, RoadAccidents144, Robbery139, Vandalism037 (sınıflandırmada kullanılır, AGS'ye girmez). Zamanı güvenilmez 2 video: Robbery105 (UCA süresi 11,95 sn uzun) ve Shooting030 (2,37 sn). Cümle sayısı 8562'den 8555'e indi: 3 soru cümlesi ve 4 birebir tekrar atıldı. Ayrıca 453 metin normalleştirildi ve 71 bitiş zamanı video süresine kırpıldı (çoğu 0,1 sn'nin altında). Her değişiklik `veri/uca_temizlik_kaydi.csv` dosyasında. Kat rolleri `manifest/uca_esleme.csv` dosyasında.
- 2 (2026-12-05): Kullanıcı Claude'un önerilerini onayladı: 9 aynı video, 7 yanlış alarm. Arrest009 = Shooting015 ve Fighting044 = Assault008 (muhtemelen kırpılmış parça) **aynı olayın farklı etiketleri** sayıldı. Sonuç: 9 grup, 3'ü etiket çelişkili (`manifest/benzer_gruplar.csv`).
- 3 (2026-12-05): `kod/adim3_bolme.py` ile K1–K6 kuralları uygulandı; çıktılar `bolme/` altında. Kat başına eğitim / val / test: 738/84/168, 737/84/168, 736/84/168, 738/84/168. Val tohumu: 2026×10 + kat.
- 4 (2026-12-05): `kod/adim4_sizinti_testi.py` ile 65/65 test GEÇTİ (`bolme/sizinti_raporu.txt`). Testin işe yaradığı, kasıtlı bir sızıntı eklenerek de denendi: eklenen sızıntıyı 3 testle yakaladı.
- 1 (2026-12-05): `kod/adim1_envanter.py` ile 1000 video (950 suç + 50 normal) salt okunur yapıldı ve SHA-256 ile mühürlendi; `manifest/videolar.csv` + `manifest/ortam.json` oluştu; `--dogrula` sonucu: hepsi sağlam. Hepsi 320×240; 999'u 30 fps, Arrest050 29,97 fps. 3 video MJPG codec'li (Arrest050, Assault017, Robbery077), kalanı h264. Toplam 35,1 saat, ortalama 126 sn. 30 dakikayı aşan 4 video: Arrest047 (35 dk), Arson019 (70 dk), Explosion046 (79 dk), Shoplifting014 (37 dk). Tek birebir kopya: Assault050 = Robbery138. fps ve kare sayısı OpenCV kapsayıcı bilgisi; FFmpeg kurulunca ffprobe/PTS ile güncellenecek.
- 6 (2026-12-05): 50 normal video `ucf_crime/Normal_Videos_for_Event_Recognition/` klasörüne indirildi (HF `AllenXeon/ucf_crime`, 1,09 GB). 50/50 SHA-256 kaynakla eşleşiyor; bölmenin istediği listeyle birebir aynı (eksik 0, fazla 0).
