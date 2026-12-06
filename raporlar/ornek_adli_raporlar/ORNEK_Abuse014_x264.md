# Adli video inceleme raporu — AR-93AD0F90B2D4

> **ÖRNEK RAPOR.** Bu rapor model çıktısından değil, eğitim verisindeki hedef cevaptan üretilmiştir; yalnız rapor biçimini göstermek içindir, bir inceleme sonucu değildir.

## 1. Rapor kimliği

| Alan | Değer |
|---|---|
| Rapor no | AR-93AD0F90B2D4 |
| Rapor şablonu sürümü | 1.0 |
| İncelenen kayıt | Abuse014_x264 |
| Kaydın SHA-256 değeri | `8868a7d2241761f941d921f0590bcc072987aeeae6135b26e3f8bb207bdc6b65` |
| Model | Qwen/Qwen3-VL-2B-Instruct |
| Ayar dosyası SHA-256 | `c1d0dbac4a20376437aad2566d2a66ae8eec610c3ac0cd2ece0dabc4d39c4022` |
| Rapor içeriği SHA-256 | `93ad0f90b2d4eff41c1407b9b331127bc0fa7b25b1c339a0ad03bc7a46e5d17a` |

## 2. İnceleme sorusu

Bu güvenlik kamerası kaydında, tanımlı 13 suç türünden (ve Normal) hangisine ait bir olay görülmektedir? Görülüyorsa hangi karelere dayanmaktadır?

## 3. Yöntem

- Kareler FFmpeg ile yeniden kodlama yapılmadan çözüldü; her karenin sunum zamanı (PTS) kaydedildi.
- Kareler hareket analizi (MOG2) ve eşit aralıklı seçimle belirlendi; her kare SHA-256 ile mühürlendi.
- Görsel-dil modeli önce yalnız görünen olguları kare numarasıyla yazdı (gözlem), sonra yalnız bu gözlemlere atıf yaparak olay türünü seçti (kanıt-önce şema). Atıfsız ifade kabul edilmez.
- Kare no, PTS ve SHA-256 değerleri modelden değil, kare tablosundan eklenmiştir.

## 4. Gözlemler (yalnız görülen olgular)

**G1.** Yaşlı adam yürümeyi bıraktıktan sonra sol elini yeşil çöp kutusunun üzerine koyup sağ eliyle siyah kedi yavrusunu okşadı.
- Dayandığı kareler: kare 1260 (PTS 00:42.000)
- Model çıktısının aslı (İngilizce): “After the old man stopped walking, he placed his left hand on the green trash can and stroked the black kitten with his right hand.”
- Doğrulayıcı sonucu: yapılmadı

**G2.** Siyah bir araba sokaktan yüksek hızla geçti. Siyah kedi yavrusunu okşayan yaşlı adam sol eliyle çöp kutusunu açtı. Sağ eliyle siyah kedi yavrusunu kaldırıp çöp kutusuna attı. Sonra sol kolunu sallayarak ileri yürüdü.
- Dayandığı kareler: kare 1260 (PTS 00:42.000); kare 1305 (PTS 00:43.500); kare 1350 (PTS 00:45.000); kare 1380 (PTS 00:46.000); kare 1428 (PTS 00:47.600); kare 1440 (PTS 00:48.000); kare 1500 (PTS 00:50.000)
- Model çıktısının aslı (İngilizce): “A black car ran past the street at high speed. The old man who was stroking the black kitten opened the trash can with his left hand. He lifted the black kitten with his right hand and threw it into the trash can. Then She swung her left arm and walked forward.”
- Doğrulayıcı sonucu: yapılmadı

## 5. Değerlendirme (yorum)

İncelenen kareler, G1, G2 numaralı gözlemlere dayanarak “İstismar / kötü muamele” olay türüyle uyumludur.

- Modelin önerdiği tür: İstismar / kötü muamele (Abuse)
- Dayandığı gözlemler: G1, G2
- Güven: hesaplanmadı

## 6. Sınırlılıklar ve varsayımlar

- Rapor, videodan seçilen sınırlı sayıda kareye dayanır; kareler arasında kalan olaylar görülmemiş olabilir.
- Gözlemler bir görsel-dil modeli tarafından üretilmiştir ve uzman incelemesinin yerini tutmaz.
- Görüntüler düşük çözünürlüklüdür (320×240); kişi kimliği tespiti yapılmaz ve yapılamaz.
- Olay türü, eğitim verisindeki 13 suç türü ve Normal sınıfıyla sınırlıdır; bu sınıfların dışındaki olaylar doğru adlandırılamaz.
- Türkçe metin, İngilizce model çıktısının çevirisidir; kare no, PTS ve SHA-256 değerleri dilden bağımsızdır.

## 7. Delil manifestosu

Doğrulama: 7/7 kare dosyası diskten yeniden okundu ve SHA-256 değeri eşleşti.

| Sıra | Kare no | PTS | Dosya | SHA-256 | Durum |
|---|---|---|---|---|---|
| 1 | 1260 | 00:42.000 | `veri/kareler/Abuse/Abuse014_x264/f001260.png` | `fe3d3dcb1baec9b4c86e1024917f162e7808c60fb625e765c4e6cdabc8b91dc3` | UYUMLU |
| 2 | 1305 | 00:43.500 | `veri/kareler/Abuse/Abuse014_x264/f001305.png` | `07a74877c883f8ca991ddacc806cabdc88065af1154e132a67444469fc1ef35a` | UYUMLU |
| 3 | 1350 | 00:45.000 | `veri/kareler/Abuse/Abuse014_x264/f001350.png` | `efa97171ed69c4165ec141fecab91d6b15a56c815eb3402068e0c5818ad68380` | UYUMLU |
| 4 | 1380 | 00:46.000 | `veri/kareler/Abuse/Abuse014_x264/f001380.png` | `2ab85bcb7167880866557e17141fd5d186ceeaf6cf8b1fbd640cab3c42938b1d` | UYUMLU |
| 5 | 1428 | 00:47.600 | `veri/kareler/Abuse/Abuse014_x264/f001428.png` | `52619823c97643edecf9f81db31eb372ca4ceba5bf789ebb4dba7b02798d1492` | UYUMLU |
| 6 | 1440 | 00:48.000 | `veri/kareler/Abuse/Abuse014_x264/f001440.png` | `2515e6460ed4a9736841dca5c3d9a48a0723fb77a52abb84fa964fa0947453a6` | UYUMLU |
| 7 | 1500 | 00:50.000 | `veri/kareler/Abuse/Abuse014_x264/f001500.png` | `cbc32e1a60e29fe5c654ab3566b6d70cc3c95ac38409f91625ac16455d29a062` | UYUMLU |

*Bu rapor bir ön inceleme aracının çıktısıdır; nihai değerlendirme uzmana aittir.*
