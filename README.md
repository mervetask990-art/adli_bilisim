# Adli Bilişim: Güvenlik Kamerası Videolarında Suç Türü Sınıflandırma ve Kanıta Dayalı Türkçe Adli Raporlama

**Ders:** YZM365 – Adli Bilişim (Samsun Üniversitesi, Yazılım Mühendisliği)
**Öğrenci:** Merve Taşkın (241478082), bireysel proje

## Proje ne yapıyor?

Güvenlik kamerası kayıtlarını elle incelemek uzun sürer. Yapay zekâ bu ön incelemeyi hızlandırabilir. Adli bağlamda ise kaynağı gösterilemeyen tek bir ifade soruşturmayı yanlış yönlendirebilir.

Bu proje, UCF-Crime videolarını **13 suç sınıfı ve Normal** olarak sınıflandıran bir ön inceleme sistemi geliştiriyor. Sistem üç şey yapar:
- **Kanıta bağlar:** Sonucu; kare numarası, zaman bilgisi ve SHA-256 özeti olan kanıt kareleriyle birlikte sunar.
- **Türkçe rapor üretir:** Rapor kural tabanlıdır, cümleler yalnız ölçülen değerlerle doldurulur. ISO 21043-4 ilkeleri esas alınmıştır.
- **Kararı uzmana bırakır:** Güveni düşük olduğunda **"Emin değilim"** der ve kararı uzmana bırakır.

## Sonuç (test kümesi, yalnız bir kez açıldı)

Seçilen model: dondurulmuş **CLIP ViT-B/16 + ViT-L/14 → BiLSTM + dikkat havuzlama** (4 kat × 3 başlangıç = 12 model).

| Ölçüt | Test (4 kat ortalaması) | Hedef |
|---|---|---|
| Makro-F1 (14 sınıf) | **0,469 ± 0,025** | ≥ 0,25 |
| 13 suç sınıfında doğruluk | **%46,5 ± 3,3** | ≥ %28,4 |
| Top-2 doğruluğu | 0,658 | – |
| İkili dengeli doğruluk (suç / Normal) | 0,839 | – |
| Suçu Normal sanma | 19/624 (%3,0) | – |
| Yanlış alarm | 14/48 (%29,2) | – |

Ayrıntı: `sonuclar/TEST_OZETI.md`

Makalelerdeki 3B evrişimli yaklaşımlar da aynı doğrulama bölmelerinde denendi (makro-F1: Maqsood ağ yapısı 0,115; C3D + en yakın komşu 0,183; R3D-18 0,287; seçilen model 0,517). Koşul farkları: `sonuclar/MAKALE_DENEMELERI.md`

## Hedefler ve durum

| Hedef | İçerik | Durum |
|---|---|---|
| **H1** | Veri hazırlama, sızıntısız bölme, kanıt kareleri | Tamamlandı: SHA-256 %100, sızıntı 0, olay kapsaması %99,33 |
| **H2** | Suç türü sınıflandırma | İki test hedefi de geçildi; 19 yöntem karşılaştırıldı |
| **H3** | Türkçe adli rapor | PDF rapor sabit şablonla üretiliyor; şablon 2 gerçek rapor üzerinde incelendi ve düzeltildi (planlanan 50 raporluk kontrol yerine) |
| **H4** | Kalibrasyon, "Emin değilim", arayüz | Gradio arayüzü çalışıyor, test ECE 0,104; yanıtlama %66,5 (hedef %80'in altında; isabete öncelik verildi, yanıtlananlarda isabet %58,8) |

**Öneriye göre değişiklik:** Başlangıçta gözlemlerini metin olarak yazan bir görsel-dil modelinin ince ayarı planlanmıştı. Eldeki donanım ve süre nedeniyle CLIP + BiLSTM yapısına geçildi. Yeni model metin yazmadığından AGS, κ ve halüsinasyon ölçüleri uygulanmadı. İlk plana ait kodlar `kod/egitim/` içinde duruyor; sonuçlar bu kodla alınmadı.

**Veri:** Orijinal UCF-Crime 1.900 video ve yaklaşık 96 GB'tır. Bu projede 1.048 video kullanıldı: 950 suç videosunun tamamı ve 98 Normal video.

## Yöntemin ana adımları

1. **Delil edinme ve mühürleme:** 1.048 video salt okunur yapıldı ve SHA-256 ile mühürlendi (ISO/IEC 27037, FIPS 180-4).
2. **Kopya taraması ve sızıntısız bölme:**
   - SHA-256 ve pHash ile 9 kopya grubu bulundu.
   - Sultani vd. (CVPR 2018) resmî 4 katlı bölmesi korundu.
   - Kopyalar train/val'den çıkarıldı.
3. **Kanıt kareleri:**
   - FFmpeg ile, yeniden kodlamadan ve PTS korunarak 94.131 kare çıkarıldı (SWGDE önerisi).
   - Kareler MOG2 hareket analizi ve eşit aralıklı seçimle belirlendi.
4. **Olay klipleri:**
   - UCA (Yuan vd., CVPR 2024) zaman damgalı açıklamalarından kural tabanlı klipler üretildi.
   - Elle kontrolde doğruluk %74'ten %95'e çıkarıldı.
   - Uzun videoların boş kısımları işlenmedi: ham sürenin %71'i atlandı.
5. **Kısayol (ezber) testi:** Dosya biçimi ve süre ipuçları giderildi. Yalnız süreyle tahmin şans düzeyinde: 0,537 (şans 0,50).
6. **Model seçimi:** 19 yöntem aynı 4 bölmede, önceden yazılmış kuralla karşılaştırıldı (makro-F1 en az +0,03 ve 4 katın en az 3'ünde artış).
7. **Kalibrasyon ve "Emin değilim":** T = 1,66 ve eşik = 0,357, yalnız doğrulama kümesinde belirlendi.
8. **Tek seferlik test:** Kilit dosyasıyla korunur, ikinci kez çalışmaz.

Her adımın dayandığı kaynaklar: `raporlar/Literatur_Dayanagi.md`.

## Depo yapısı

```
kod/                 Veri hattı betikleri (adim1_… → olay_sure_kaydi.py)
kod/alternatif/      CLIP + BiLSTM temel modeli; makalelerdeki 3B ağ denemeleri
kod/egitim/          Veri okuma ve bölme denetimi; ilk plandaki görsel-dil modelinin kodları (sonuçlarda kullanılmadı)
kod/rapor/           İlk sürüm rapor üreticisi
kod/dogrulama/       AGS, Cohen κ, ECE, sıcaklık ölçekleme
bolme/               4 katlı bölme tablosu
defterler/           Colab deney defterleri (çıktılarıyla)
adli_arayuz/         Son model eğitimi, tek seferlik test, rapor üretici ve Gradio arayüzü
sonuclar/            Test özeti ve makale denemeleri
raporlar/            Haftalık raporlar, literatür dayanağı, doğrulama raporları
YAPILANLAR_RAPORU.md Adım adım yapılanlar, ölçümler ve kararlar
YAPILACAKLAR.md      Kalan işler
PLAN.md              Proje planı
KOD_KURALLARI.md     Kod yazım ve sızıntı önleme kuralları
```

## Çalıştırma

1. `adli_arayuz/` klasörünü zip yapıp Google Drive'a yükleyin, `adli_arayuz/SON_ADIMLAR.ipynb` defterini Colab'da T4 GPU ile açın.
2. Kurulum hücresini ve Adım 1'i (12 modelin eğitimi) çalıştırın.
3. Adım 4 Gradio arayüzünü açar: video yüklenir; tahmin, kanıt kareleri ve PDF rapor oluşur.

Eğitim için gereken kare paketi depoda yoktur, `kod/colab_paketi_hazirla.py` ile yerelde üretilir. Ayrıntılar: `adli_arayuz/OKU_BENI.md`

Modelsiz öz sınamalar:

```
python kod/rapor/adli_rapor.py --oz-sinama
python kod/dogrulama/ags.py --oz-sinama
python kod/dogrulama/kalibrasyon.py --oz-sinama
```

## Videolar ve görüntüler neden bu depoda yok?

Depoda **yalnız kod, defterler, bölme tablosu ve belgeler** var. Videolar, kanıt kareleri (PNG), olay klipleri, kat klasörleri ve büyük manifest dosyaları bilerek dışarıda bırakıldı (`.gitignore`). Nedenleri:

1. **Lisans ve yeniden dağıtım:**
   - UCF-Crime videoları gerçek güvenlik kamerası kayıtlarıdır ve yalnız akademik amaçla kullanılabilir.
   - Herkese açık bir depoda bu videoları ya da onlardan çıkarılmış kareleri yeniden yayımlamak veri setinin kullanım koşullarına aykırıdır.
   - Videolarda gerçek kişiler görünür; görüntülerin gereksiz yere çoğaltılmaması kişilerin mahremiyetini de korur.
2. **Boyut:** Proje klasörü yaklaşık **38 GB**:
   - 1.048 video
   - 94.131 kanıt karesi
   - 1.216 olay klibi

   GitHub dosya başına 100 MB'ı aşan dosyaları kabul etmez ve büyük depolar için uygun değildir.
3. **Delil bütünlüğü:**
   - Adli bilişim ilkesine göre orijinal delil tek yerde, salt okunur ve mühürlü tutulur.
   - Çalışma kopyaları kontrolsüz biçimde çoğaltılmaz.
   - Her video ve kare, yerelde tutulan manifestlerde SHA-256 ile kayıtlıdır. Böylece aynı veriyle çalışıldığı her zaman doğrulanabilir.

**Veriyi yeniden elde etmek için:**
- **Videolar:** Hugging Face `AllenXeon/ucf_crime` deposundan indirilir. Projede kullanılan videolar bu depodakilerle SHA-256 düzeyinde birebir aynıdır.
- **Olay açıklamaları:** UCA, GitHub'daki *Surveillance-Video-Understanding* deposundan indirilir.
- **Kanıt kareleri, klipler ve katlar:** Bu depodaki betiklerle aynı sürüm ve parametrelerle yeniden üretilir.

> Not: `raporlar/ekler/kural_once_sonra_Shoplifting001.png` dosyası, kural düzeltmesinin etkisini göstermek için veri setinden alınmış **iki örnek kare** içerir. Bilimsel raporlarda yöntemi göstermek için kullanılan sınırlı bir örnektir; video ya da kare seti değildir.

## Sızıntı önleme ilkeleri

- Bölme video düzeyindedir. Bir videonun parçası aynı katta hem eğitimde hem testte bulunmaz.
- Resmî test listeleri değiştirilmez. Test videolarının UCA metni ve resmî zaman etiketleri yalnız sonradan ölçüm için kullanılır.
- Eşik, kalibrasyon ve ayar seçimi yalnız val kümesinde yapılır. Kod başka bir kümede durur.
- Test kümesi en sonda, **bir kez** çalıştırılır.

## Kaynaklar (seçme)

- W. Sultani, C. Chen, M. Shah, "Real-world anomaly detection in surveillance videos," CVPR 2018.
- T. Yuan vd., "Towards surveillance video-and-language understanding," CVPR 2024 (UCA).
- A. Radford vd., "Learning transferable visual models from natural language supervision," ICML 2021 (CLIP).
- C. Guo vd., "On calibration of modern neural networks," ICML 2017.
- Y. Geifman, R. El-Yaniv, "Selective classification for deep neural networks," NeurIPS 2017.
- ISO/IEC 27037:2012; ISO 21043-4:2025; NIST FIPS 180-4; SWGDE FFmpeg teknik notları.

Tam liste ve her kaynağın projede nasıl kullanıldığı: `raporlar/Literatur_Dayanagi.md`.
