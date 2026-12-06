# Kod Kuralları (eğitim ve değerlendirme kodu için)

Bu kurallar `kod/egitim/` altındaki her betikte uygulanır. Her kuralın yanında, onu koda döken yer yazılıdır.

## 1. Sızıntı
| Kural | Kodda nerede |
|---|---|
| Test seti en sona kadar kapalı. Eğitim/ayar kodu test örneği üretemez. | `veri_kumesi.py`: `rol="test"` yalnız `test_erisimi=True` ile; bunu yalnız `test_son.py` verir |
| Test en sonda, bir kez. | `test_son.py`: `egitim/sonuclar/TEST_KILIDI.json` varsa çalışmaz |
| Her kat sıfırdan, ayarlar val ile seçilir. | `egit.py`: her kat için yeni model; en iyi epoch val makro-F1 ile |
| Bölme listeleri elle değiştirilmez, eğitimden önce sızıntı testleri geçmeli. | `ortak.on_kosullar()`: bölme 71/71, klip ve kat testlerini çalıştırır, biri geçmezse durur |
| Örnek listesinde rol bölme tablosuyla aynı, train/val/test videoları ayrık. | `veri_kumesi.denetle()` |

## 2. Ezber (kısayol)
| Kural | Kodda nerede |
|---|---|
| Her örnekten sabit 8 kare (suç klibi, Normal pencere, val/test videosu). | `veri_kumesi.kare_sec()` |
| Artırım yalnız train'e. | `egit.py` → `artirim.ornek_artir()` yalnız train döngüsünde |
| Modele süre, dosya adı, sınıf ipucu verilmez; yalnız kareler ve kare sırası. | `hedef.istem_mesaji()` |

## 3. Adli bütünlük
| Kural | Kodda nerede |
|---|---|
| Orijinal video ve karelere yazılmaz; çıktılar `egitim/` altına. | `ortak.CIKTI` |
| Model kanıt bağını uyduramaz: yalnız kare sırası (1–8) söyler; kare no, PTS, SHA-256 tablodan eklenir. | `hedef.kanit_bagla()` |
| Her koşu kaydedilir: kat, tohum, ayarlar, veri dosyalarının SHA-256'sı, kütüphane sürümleri, GPU. | `ortak.kosu_manifesti()` |
| Ham model çıktısı da saklanır (denetlenebilirlik). | `degerlendir.py` → `tahminler.jsonl` |

## 4. Tekrarlanabilirlik
- Tek ayar dosyası: `kod/egitim/ayarlar.json`; koşu klasörüne kopyalanır ve SHA-256'sı yazılır.
- Sabit tohum 2026; kat ve epoch'tan türetilir (`ortak.tohum_ayarla()`).
- Uretim açgözlü (sıcaklık 0): aynı model + aynı kare → aynı metin.

## 5. Ölçüm (öneri formu H2)
- Geçerli JSON oranı (≥ %95), makro-F1 14 sınıf (≥ 0,25), 13 suç sınıfı doğruluğu (> %28,4 [Sultani 2018]).
- Atıf doğruluğu Z: atıf yapılan karenin, gözleme en çok benzeyen UCA olayının aralığına (±1 sn) düşmesi; sıfır-atışa göre ≥ +5 puan.
- Kapsama O: karelere düşen UCA olaylarının ne kadarının bir gözlemle karşılandığı.
- 4 katın ortalaması ± std. Train–val makro-F1 farkı. Baseline: tam videoyla eğitilen aynı model.
- Sağlamlık: val siyah-beyaz ve bulanık karelerle de ölçülür.
- Raporda: eğitimde UCA zaman bilgisi kullanıldı.

## 6. Kod düzeni ve dersler
- Her ağ işleminde zaman aşımı; büyük veri parça parça (kareler örnek örnek okunur).
- Uzun işler kaldığı yerden sürer (epoch sonu kayıt).
- Her yeni kontrol önce bilinen doğru/yanlış örnekle sınanır (`veri_kumesi.py --oz-sinama`).
- Kurulum ve silme işlerinden önce kullanıcıya sorulur.
