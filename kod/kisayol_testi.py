# -*- coding: utf-8 -*-
"""
Kısayol (shortcut) testi — model girdisinin İÇERİĞİNE bakmadan, yalnızca dosya meta verisiyle
sınıflar ayrılabiliyor mu?

Meta veri özellikleri (piksel YOK):
  sure_sn, log(boyut_bayt), log(bit_hizi = bayt/sn), codec_mp4v (0/1)

Her kat için iki ölçüm:
  A) Train-içi ayrılabilirlik: katN train örnekleri üzerinde video gruplu 5-kat çapraz doğrulama.
     Yüksekse eğitim verisinde kısayol VAR (model içeriğe bakmadan ezberleyebilir).
  B) Teste aktarım: katN train'de eğit, katN test'te (tam video) ölç.
     A yüksek + B düşükse: kısayolu öğrenen model testte çöker.

Görevler ve şans düzeyi:
  ikili (Normal / suç)    -> dengeli doğruluk, şans = 0.50
  14 sınıf                -> makro-F1, şans ≈ 0.07

Sınıflandırıcılar (yalnız numpy): sınıf ağırlıklı lojistik regresyon (ikili), k-NN (k=5, 14 sınıf).
Özellik kümeleri: tumu, codec_haric, yalniz_sure.

Kullanım:
  python kod/kisayol_testi.py --etiket once     # -> manifest/kisayol_testi_once.json/.txt
  python kod/kisayol_testi.py --etiket sonra
  python kod/kisayol_testi.py --girdi <katN_ornekler.csv kalıbı>  (ileride pencere verisi için)
"""
import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parent.parent
KATLAR = ["kat1", "kat2", "kat3", "kat4"]
TOHUM = 2026
OZELLIK_KUMELERI = {"tumu": [0, 1, 2, 3], "codec_haric": [0, 1, 2], "yalniz_sure": [0]}


def fourcc(yol, onbellek={}):
    import cv2
    if yol not in onbellek:
        c = cv2.VideoCapture(str(yol))
        f = int(c.get(cv2.CAP_PROP_FOURCC))
        c.release()
        onbellek[yol] = "".join(chr((f >> 8 * i) & 255) for i in range(4)).lower()
    return onbellek[yol]


def ornekleri_yukle(k):
    """katN_dosyalar.csv -> [(rol, sinif, video_id, ozellikler)]"""
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    zincir = {}
    for l in open(KOK / "olay_klipleri/manifest_chain.jsonl", encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            zincir[r["kayit_id"]] = r
    out = []
    for r in csv.DictReader(open(KOK / "katlar" / k / f"{k}_dosyalar.csv", encoding="utf-8-sig")):
        if r["tur"] == "dislandi":
            continue
        yol = KOK / r["kaynak"]
        boyut = os.path.getsize(yol)
        if r["tur"] == "klip":
            z = zincir[r["kayit_id"]]
            sure = z["bitis_sn"] - z["baslangic_sn"]
            codec = fourcc(yol)
        else:
            v = videolar[r["video_id"]]
            sure = float(v["sure_sn"])
            codec = v["codec"].lower()
        mp4v = 1.0 if codec in ("fmp4", "mp4v", "xvid", "divx") else 0.0
        out.append((r["rol"], r["sinif"], r["video_id"],
                    [sure, np.log(boyut), np.log(boyut / max(sure, 1e-3)), mp4v]))
    return out


# ------------------------------------------------------------------ sınıflandırıcılar
def standart(Xtr, Xte):
    m, s = Xtr.mean(0), Xtr.std(0)
    s[s == 0] = 1
    return (Xtr - m) / s, (Xte - m) / s


def lojistik(Xtr, ytr, Xte, adim=400, lr=0.5, l2=1e-3):
    Xtr, Xte = standart(Xtr, Xte)
    Xtr = np.c_[Xtr, np.ones(len(Xtr))]
    Xte = np.c_[Xte, np.ones(len(Xte))]
    n1, n0 = ytr.sum(), len(ytr) - ytr.sum()
    w_ornek = np.where(ytr == 1, len(ytr) / (2 * max(n1, 1)), len(ytr) / (2 * max(n0, 1)))
    w = np.zeros(Xtr.shape[1])
    for _ in range(adim):
        p = 1 / (1 + np.exp(-Xtr @ w))
        g = Xtr.T @ (w_ornek * (p - ytr)) / len(ytr) + l2 * w
        w -= lr * g
    return (1 / (1 + np.exp(-Xte @ w)) >= 0.5).astype(int)


def knn(Xtr, ytr, Xte, k=5):
    Xtr, Xte = standart(Xtr, Xte)
    d = ((Xte[:, None, :] - Xtr[None, :, :]) ** 2).sum(-1)
    idx = np.argsort(d, axis=1)[:, :k]
    tahmin = []
    for satir in ytr[idx]:
        deg, say = np.unique(satir, return_counts=True)
        tahmin.append(deg[np.argmax(say)])
    return np.array(tahmin)


def dengeli_dogruluk(y, t):
    return float(np.mean([np.mean(t[y == c] == c) for c in np.unique(y)]))


def makro_f1(y, t):
    f = []
    for c in np.unique(y):
        tp = np.sum((t == c) & (y == c))
        fp = np.sum((t == c) & (y != c))
        fn = np.sum((t != c) & (y == c))
        f.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f))


def gruplu_cv(X, y, gruplar, model, n=5):
    rng = np.random.RandomState(TOHUM)
    tekil = np.unique(gruplar)
    rng.shuffle(tekil)
    kat_no = {g: i % n for i, g in enumerate(tekil)}
    kat = np.array([kat_no[g] for g in gruplar])
    tahmin = np.empty_like(y)
    for i in range(n):
        te = kat == i
        tahmin[te] = model(X[~te], y[~te], X[te])
    return tahmin


# ------------------------------------------------------------------ ana akış
def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--etiket", default="once")
    a = ap.parse_args()

    sonuc = {"zaman": time.strftime("%Y-%m-%dT%H:%M:%S"), "etiket": a.etiket,
             "ozellikler": ["sure_sn", "log_boyut", "log_bit_hizi", "codec_mp4v"],
             "sans": {"ikili_dengeli_dogruluk": 0.5, "sinif14_makro_f1": round(1 / 14, 3)},
             "katlar": {}}
    satirlar = []
    for k in KATLAR:
        ornek = ornekleri_yukle(k)
        tr = [o for o in ornek if o[0] == "train"]
        te = [o for o in ornek if o[0] == "test"]
        siniflar = sorted({o[1] for o in ornek})
        Xtr = np.array([o[3] for o in tr]); Xte = np.array([o[3] for o in te])
        ytr_b = np.array([0 if o[1] == "Normal" else 1 for o in tr])
        yte_b = np.array([0 if o[1] == "Normal" else 1 for o in te])
        ytr_m = np.array([siniflar.index(o[1]) for o in tr])
        yte_m = np.array([siniflar.index(o[1]) for o in te])
        g = np.array([o[2] for o in tr])
        sonuc["katlar"][k] = {"train_ornek": len(tr), "test_ornek": len(te),
                              "ortalama_sure_sn": {
                                  "train_suc": round(float(Xtr[ytr_b == 1, 0].mean()), 1),
                                  "train_normal": round(float(Xtr[ytr_b == 0, 0].mean()), 1),
                                  "test_suc": round(float(Xte[yte_b == 1, 0].mean()), 1),
                                  "test_normal": round(float(Xte[yte_b == 0, 0].mean()), 1)},
                              "mp4v_orani": {"train_suc": float(Xtr[ytr_b == 1, 3].mean()),
                                             "train_normal": float(Xtr[ytr_b == 0, 3].mean()),
                                             "test": float(Xte[:, 3].mean())},
                              "olcumler": {}}
        for ad, sut in OZELLIK_KUMELERI.items():
            A_b = dengeli_dogruluk(ytr_b, gruplu_cv(Xtr[:, sut], ytr_b, g, lojistik))
            A_m = makro_f1(ytr_m, gruplu_cv(Xtr[:, sut], ytr_m, g, knn))
            B_b = dengeli_dogruluk(yte_b, lojistik(Xtr[:, sut], ytr_b, Xte[:, sut]))
            B_m = makro_f1(yte_m, knn(Xtr[:, sut], ytr_m, Xte[:, sut]))
            sonuc["katlar"][k]["olcumler"][ad] = {
                "A_train_ici_ikili_dengeli_dogruluk": round(A_b, 3),
                "A_train_ici_14sinif_makro_f1": round(A_m, 3),
                "B_teste_aktarim_ikili_dengeli_dogruluk": round(B_b, 3),
                "B_teste_aktarim_14sinif_makro_f1": round(B_m, 3)}
            satirlar.append((k, ad, A_b, A_m, B_b, B_m))
        print(f"  {k} tamam", flush=True)

    # Kat ortalamaları
    ort = {}
    for ad in OZELLIK_KUMELERI:
        v = np.array([s[2:] for s in satirlar if s[1] == ad])
        ort[ad] = {"A_ikili": [round(float(v[:, 0].mean()), 3), round(float(v[:, 0].std()), 3)],
                   "A_14sinif_f1": [round(float(v[:, 1].mean()), 3), round(float(v[:, 1].std()), 3)],
                   "B_ikili": [round(float(v[:, 2].mean()), 3), round(float(v[:, 2].std()), 3)],
                   "B_14sinif_f1": [round(float(v[:, 3].mean()), 3), round(float(v[:, 3].std()), 3)]}
    sonuc["ortalama_std"] = ort

    bas = f"{'Özellikler':<14}{'A ikili':>14}{'A 14-F1':>14}{'B ikili':>14}{'B 14-F1':>14}"
    metin = [f"Kısayol testi ({a.etiket}) — {sonuc['zaman']}",
             "A = train-içi (video gruplu CV), B = train'de eğit -> test'te ölç. Kat ortalaması ± std.",
             "Şans: ikili dengeli doğruluk 0.50, 14 sınıf makro-F1 ≈ 0.07", "", bas, "-" * len(bas)]
    for ad, o in ort.items():
        f = lambda x: f"{x[0]:.3f}±{x[1]:.3f}"
        metin.append(f"{ad:<14}{f(o['A_ikili']):>14}{f(o['A_14sinif_f1']):>14}{f(o['B_ikili']):>14}{f(o['B_14sinif_f1']):>14}")
    k1 = sonuc["katlar"]["kat1"]
    metin += ["", f"Ortalama süre (kat1): train suç {k1['ortalama_sure_sn']['train_suc']} sn, "
                  f"train Normal {k1['ortalama_sure_sn']['train_normal']} sn, "
                  f"test suç {k1['ortalama_sure_sn']['test_suc']} sn, test Normal {k1['ortalama_sure_sn']['test_normal']} sn",
              f"mp4v oranı (kat1): train suç {k1['mp4v_orani']['train_suc']:.2f}, "
              f"train Normal {k1['mp4v_orani']['train_normal']:.2f}, test {k1['mp4v_orani']['test']:.2f}"]
    metin = "\n".join(metin)
    print(metin)
    (KOK / "manifest" / f"kisayol_testi_{a.etiket}.txt").write_text(metin + "\n", encoding="utf-8")
    with open(KOK / "manifest" / f"kisayol_testi_{a.etiket}.json", "w", encoding="utf-8") as f:
        json.dump(sonuc, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
