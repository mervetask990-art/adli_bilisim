# Makalelerdeki 3B evrişimli yaklaşımların denenmesi (yalnız doğrulama)

Tarih: 28.12.2026. Bu denemeler tek seferlik testten **sonra** yapıldı. Test kümesi kullanılmadı, seçilen model değiştirilmedi.

| Yöntem | Ağın başlangıcı | Makro-F1 | 14 sınıf doğruluğu |
|---|---|---|---|
| Maqsood vd. (2021) 3B ağ yapısı | Sıfırdan eğitildi | 0,115 ± 0,018 | %14,0 ± 1,8 |
| Sultani vd. (2018) C3D + en yakın komşu | Sports-1M ile hazır; ağ eğitilmedi | 0,183 ± 0,024 | %19,9 ± 2,7 |
| R3D-18 (bu iki makalede yok) | Kinetics-400 ile hazır; tamamı ince ayarlandı | 0,287 ± 0,032 | %31,2 ± 3,1 |
| **Seçilen: CLIP B/16 + L/14 → BiLSTM** | Hazır CLIP donduruldu; üst katmanlar eğitildi | **0,517 ± 0,038** | – |

Değerler 4 katın ortalaması ± standart sapmadır. Üç yaklaşım da 4 katın hiçbirinde seçilen modeli geçemedi.

C3D + en yakın komşu, makaledeki gibi yalnız 13 suç sınıfıyla %22,4 ± 2,9 doğruluk aldı (makalenin bildirdiği değer %23,0).

**Makalelerin birebir tekrarı değildir:**
- Videoya yayılmış 8 kare kullanıldı. C3D ve Maqsood ağı için kareler ikişer kez tekrarlanıp 16'ya tamamlandı; makaleler ardışık 16 karelik parçalar kullanır.
- Maqsood ağı ve R3D-18 tek rastgele başlangıç ve tek ayarla eğitildi. Maqsood ağı sıfırdan eğitildi; makalede ince ayar yapılmıştır.
- Ölçüm projenin doğrulama bölmelerindedir. Sultani vd.'nin diğer yöntemi TCNN denenmedi.

Kod: `kod/alternatif/makale_denemesi.py`, `kod/alternatif/sultani_denemesi.py`. Çıktılı defter: `defterler/SULTANI_DENEMESI.ipynb`.
