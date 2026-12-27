# Son adımlar: test → rapor üretici → Gradio arayüzü

## Dosyalar
| Dosya | Nerede çalışır | Ne yapar |
|---|---|---|
| `SON_ADIMLAR.ipynb` | Colab (T4) | Tüm adımları sırayla çalıştıran defter |
| `final_egit.py` | Colab | Seçilen modeli (E4) 4 kat × 3 tohum eğitir, **ağırlıkları kaydeder**, sıcaklık (T) ve "Emin değilim" eşiğini YALNIZ val'den seçer |
| `test_paketi_hazirla.py` | **Yerel** (proje klasörü, PyTorch gerekmez) | 4 katın test listesini ve karelerini tek zip yapar (proje köküne, README.md'nin yanına koyun) |
| `test_son_clip.py` | Colab | Testi **bir kez** ölçer (kilitli); sonuç JSON/MD/PNG + video başına tahminler |
| `rapor_uretici.py` | Her yerde | Ölçülmüş çıktıdan Türkçe adli rapor (HTML + PDF); şablon+kural, dil modeli yok |
| `arayuz.py` | Colab | Gradio: video analizi, test panosu, test videolarını inceleme, yöntem sayfası |
| `adli_cekirdek.py` | — | Ortak parça: model başlığı, CLIP öznitelikleri, 8 kare seçimi, topluluk, kalibrasyon |

## Sıra
1. Bu klasörü Drive'da `adli bilişim/adli_arayuz/` olarak yükleyin; `SON_ADIMLAR.ipynb`'yi Colab'da açın.
2. **Adım 1** `final_egit.py` → val makro-F1 ≈ 0,517 çıkmalı (`TAMAM`). Çıkmazsa durun.
3. **Adım 2** (yerel) `python test_paketi_hazirla.py` (EVET yazın) → `colab_test_paketi.zip` ve `colab_test_paketi.sha256.txt` dosyalarını Drive'a yükleyin.
4. **Adım 3** `ONAYLIYORUM = True` → test bir kez ölçülür.
5. **Adım 4** arayüzü `--share` ile açın.

## Bilmeniz gerekenler (dürüst notlar)
- Projenin `test_son.py`'si Qwen hattına göredir; CLIP+BiLSTM'i ölçmez. Yenisi `test_son_clip.py`'dir. Kendi kilit dosyası var (`TEST_KILIDI_CLIP.json`).
- Resmî protokol ölçümlerini (`a_protokolu.py`, `makale_kollari.py`) çalıştıracaksanız **aynı oturumda** yapın; aynı test videolarını kullanırlar.
- Bu kodlar burada **sahte veriyle** denendi (test betiği + kilit, rapor/PDF, arayüz, son eğitim, kalibrasyon). Gerçek CLIP ağırlıkları, GPU ve gerçek test videoları burada yoktu: ilk gerçek çalıştırma sizde olacak.
- Yüklenen videoda 8 kare, OpenCV ile **eşit aralıklı** seçilir. Eğitim/test karelerini projenin kanıt karesi havuzu belirledi; havuz seçimi farklı olduğundan yüklenen videolarda sonuç test başarısından biraz sapabilir.
- Sonuçlar test başarısı kadar güvenilirdir (val makro-F1 ≈ 0,52; test bundan düşük çıkabilir). Rapor bunu kendisi de yazar: sınıfın test F1'i < 0,40 ise uyarı ekler.
- `T` ve eşik val'den seçilir; model seçiminde de val kullanıldığı için bu değerler hafif iyimser olabilir.
- Arayüzdeki "DEMO" modu yalnız tasarım önizlemesidir (`--demo`).
