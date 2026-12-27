# Test sonucu (CLIP B/16 + L/14 → BiLSTM)

Zaman: 2026-12-25T10:30:11+0000 · model kimliği: `b5f2af55d3dbb914` · T=1.66 · eşik=0.357

| Ölçüt | Test (4 kat ort. ± std) | Val referansı |
|---|---|---|
| Makro-F1 | 0.469 ± 0.025 (GA95 0.427–0.494) | 0.507 ± 0.040 |
| 13 sınıf doğruluğu | 0.465 ± 0.033 | — |
| 14 sınıf doğruluğu | 0.482 ± 0.026 | — |
| Top-2 doğruluğu | 0.658 ± 0.009 | — |
| İkili dengeli doğruluk | 0.839 ± 0.029 | — |
| Grup makro-F1 | 0.501 ± 0.019 | — |
| ECE | 0.104 ± 0.022 | 0.063 |
| Suçu Normal sanma | 19/624 | — |
| Yanlış alarm | 14/48 | — |
| 'Emin değilim' kapsama / kabul isabet | 0.665 ± 0.100 / 0.588 ± 0.056 | 0.717 / 0.602 |

Hedefler (öneri formu): makro-F1 ≥ 0.25 → GEÇTİ; 13 sınıf doğruluğu ≥ 0.284 → GEÇTİ.
