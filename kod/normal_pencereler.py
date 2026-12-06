"""Normal pencereleme (kullanıcı kararı 2, YAPILACAKLAR D3).

Train'deki suç örnekleri olay klipleridir; Normal videolar tam video olarak kalırsa model
"uzun = Normal" kısayolunu öğrenir. Bu yüzden her Normal video için suç klipleriyle AYNI
uzunluk dağılımından pencereler çekilir:
  * Uzunluklar EĞİTİMDE KULLANILAN suç kliplerinin sürelerinden (ampirik dağılım) örneklenir:
    7c zinciri + sınıf düzeltmeleri (olay_klipleri/duzeltmeler/*_v2.jsonl; kod/klip_duzeltme.py).
    Düzeltmelerle klipler uzadığı için pencereler 2026-12-06'da yeniden üretildi
    (eski hâli: veri/arsiv_normal_pencereler_7c/).
  * Video başına en fazla 3 pencere; pencereler örtüşmez.
  * Uzunluklar havuz düzeyinde dağıtılır (aşağıya bkz.); sabit tohum → deterministik. Pencereler videoya bağlıdır, kata değil;
    bir pencere yalnız videosu o katta train ise kullanılır (val/test tam video kalır).
  * Yalnız en az bir katta train olan Normal videolar işlenir.
Kare seçimi zaten etiketsiz (kanit_kareleri.py); pencerenin kareleri, havuzdaki PTS'si
pencere içinde kalan karelerdir. Suç klipleri için de aynı kural geçerlidir.

Çıktı: veri/normal_pencereler.csv, veri/normal_pencereler_ozet.json
"""
import csv, json, sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
KOK = Path(__file__).resolve().parent.parent
AZAMI = 3
TOHUM = 2026
KATLAR = ["kat1", "kat2", "kat3", "kat4"]


def main():
    sys.path.insert(0, str(KOK / "kod"))
    from klip_duzeltme import gecerli_klipler
    klip = gecerli_klipler()
    uzunluk = np.array([k["bitis_sn"] - k["baslangic_sn"] for k in klip])
    vbilgi = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest" / "videolar.csv", encoding="utf-8-sig"))}
    bolme = [r for r in csv.DictReader(open(KOK / "bolme" / "bolme_tablosu.csv", encoding="utf-8-sig"))
             if r["sinif"].startswith("Normal") and any(r[k] == "train" for k in KATLAR)]
    # Uzunluklar havuz düzeyinde dağıtılır: video başına ayrı çekilirse kısa videolara uzun
    # pencere sığmaz ve pencereler kısalır (yanlılık).
    rng = np.random.default_rng(TOHUM)
    videolar = sorted(bolme, key=lambda x: x["video_id"])
    sure = {r["video_id"]: float(vbilgi[r["video_id"]]["sure_sn"]) for r in videolar}
    yer = {r["video_id"]: [] for r in videolar}
    # "En iyi sığma": kısa uzunluklar önce, sığdıkları EN KISA videoya konur; böylece uzun
    # videolar uzun pencerelere kalır ve dağılım iki yönde de bozulmaz.
    hedef = np.sort(rng.choice(uzunluk, size=AZAMI * len(videolar)))
    sirali = sorted(yer, key=lambda v: (sure[v], v))
    yerlesmeyen = []
    for L in hedef:
        L = float(L)
        konuldu = False
        for v in sirali:
            if len(yer[v]) >= AZAMI or sure[v] < L:
                continue
            for _ in range(100):
                bas = float(rng.uniform(0, sure[v] - L))
                if all(bas + L <= a or bas >= b for a, b in yer[v]):
                    yer[v].append((round(bas, 3), round(bas + L, 3))); konuldu = True; break
            if konuldu:
                break
        if not konuldu:
            yerlesmeyen.append(round(L, 2))
    satir = []
    for r in videolar:
        vid = r["video_id"]
        alinan = yer[vid] or [(0.0, round(sure[vid], 3))]  # hiç sığmadıysa tam video
        for i, (a, b) in enumerate(sorted(alinan), 1):
            satir.append(dict(video_id=vid, sinif="Normal", pencere_no=i, bas_sn=a, bit_sn=b,
                              sure_sn=round(b - a, 3), video_sure_sn=sure[vid],
                              **{f"{k}_rol": r[k] for k in KATLAR}))
    with open(KOK / "veri" / "normal_pencereler.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(satir[0].keys())); w.writeheader(); w.writerows(satir)
    pen = np.array([s["sure_sn"] for s in satir])
    yuzde = [10, 25, 50, 75, 90]
    # iki örneklem Kolmogorov–Smirnov istatistiği (scipy yok; elle)
    x = np.sort(np.concatenate([uzunluk, pen]))
    ks = float(np.max(np.abs(np.searchsorted(np.sort(uzunluk), x, side="right") / len(uzunluk)
                              - np.searchsorted(np.sort(pen), x, side="right") / len(pen))))
    ozet = dict(normal_video=len(bolme), pencere=len(satir), video_basina_azami=AZAMI,
                klip_yuzdelik={p: round(float(v), 2) for p, v in zip(yuzde, np.percentile(uzunluk, yuzde))},
                pencere_yuzdelik={p: round(float(v), 2) for p, v in zip(yuzde, np.percentile(pen, yuzde))},
                ks_istatistigi=round(ks, 4), yerlesmeyen_uzunluk=len(yerlesmeyen),
                yerlesmeyen_ornek=yerlesmeyen[:10],
                kat_train_pencere={k: sum(s[f"{k}_rol"] == "train" for s in satir) for k in KATLAR})
    json.dump(ozet, open(KOK / "veri" / "normal_pencereler_ozet.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(ozet, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
