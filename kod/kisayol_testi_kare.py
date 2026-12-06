# -*- coding: utf-8 -*-
"""
Kısayol testi — SON ÖLÇÜM (düzeltmelerden sonra; YAPILACAKLAR D5).

İlk ölçümde (kod/kisayol_testi.py) eğitim klipleri mp4v ile yeniden kodlanmıştı; codec ve
bit hızı sınıfı ele veriyordu. Artık model girdisi kanıt karesi havuzudur (kod/kanit_kareleri.py):
bütün kareler orijinal videodan aynı FFmpeg çözümüyle çıkarılmış kayıpsız PNG'lerdir.

Örnekler (katN):
  train suç    = olay klibi aralığı  (manifest_chain.jsonl + duzeltmeler/*_v2.jsonl)
  train Normal = Normal pencere      (veri/normal_pencereler.csv, ≤ 3 / video)
  test         = tam video
Her örnek, aralıktaki havuz karelerinden eşit aralıkla seçilen SABİT KARE_SAYISI kare ile
temsil edilir (eğitimde kullanılacak kural). Eksikse kareler tekrarlanır.

Meta veri özellikleri (piksel içeriği değil):
  sure_sn            örneğin süresi (model zaman damgası görürse sızabilir)
  log_png_bayt       seçilen karelerin ortalama PNG boyutu (sıkıştırma izi)
  kaynak_fps         kaynak videonun fps'i
Özellik kümeleri: tumu, sure_haric, yalniz_sure.

Hedef: ikili dengeli doğruluk ≈ 0,50, 14 sınıf makro-F1 ≈ 0,07 (şans düzeyi).
Çıktı: manifest/kisayol_testi_sonra.json / .txt
"""
import bisect, csv, json, os, sys, time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kisayol_testi import KATLAR, lojistik, knn, dengeli_dogruluk, makro_f1, gruplu_cv  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
KARE_SAYISI = 8
OZELLIK_KUMELERI = {"tumu": [0, 1, 2], "sure_haric": [1, 2], "yalniz_sure": [0]}
OZELLIKLER = ["sure_sn", "log_png_bayt", "kaynak_fps"]


def havuz_yukle():
    h = defaultdict(list)
    for s in csv.DictReader(open(KOK / "manifest/kareler.csv", encoding="utf-8-sig")):
        h[s["video_id"]].append((float(s["pts_sn"]), s["dosya"]))
    for v in h.values():
        v.sort()
    return h


def kareler(havuz, vid, a, b):
    ts = havuz[vid]
    i = bisect.bisect_left(ts, (a - 1e-6, ""))
    j = bisect.bisect_right(ts, (b + 1e-6, "￿"))
    aralik = ts[i:j] or [min(ts, key=lambda x: abs(x[0] - (a + b) / 2))]
    idx = np.linspace(0, len(aralik) - 1, KARE_SAYISI).round().astype(int)
    return [aralik[k] for k in idx], len(aralik)


def ornekler(k, havuz, videolar, zincir, pencere, boyut_onbellek):
    out = []
    satirlar = []
    for r in csv.DictReader(open(KOK / "katlar" / k / f"{k}_dosyalar.csv", encoding="utf-8-sig")):
        # katlar/ klasöründeki 7c klip satırları ATLANIR; train suç klipleri aşağıda, eğitimde
        # kullanılan güncel listeden (7c + düzeltmeler) eklenir.
        if r["rol"] == "val" or r["tur"] in ("dislandi", "klip"):
            continue
        satirlar.append(r)
    for z in zincir.values():
        if z["kat_rolleri"][k] == "train":
            vid = z.get("video_id") or Path(z["orijinal_video"]).stem
            satirlar.append({"rol": "train", "tur": "klip", "sinif": z["sinif"], "video_id": vid,
                             "_aralik": (z["baslangic_sn"], z["bitis_sn"])})
    for r in satirlar:
        vid = r["video_id"]
        if r["rol"] == "train" and r["tur"] == "klip":
            araliklar = [r["_aralik"]]
        elif r["rol"] == "train" and r["sinif"] == "Normal":
            araliklar = pencere[vid]
        else:
            araliklar = [(0.0, float(videolar[vid]["sure_sn"]))]
        for a, b in araliklar:
            sec, n = kareler(havuz, vid, a, b)
            bayt = []
            for _, d in sec:
                if d not in boyut_onbellek:
                    boyut_onbellek[d] = os.path.getsize(KOK / d)
                bayt.append(boyut_onbellek[d])
            out.append((r["rol"], r["sinif"], vid, [b - a, float(np.log(np.mean(bayt))),
                                                    float(videolar[vid]["fps"])], n))
    return out


def main():
    for akis in (sys.stdout, sys.stderr):
        akis.reconfigure(encoding="utf-8")
    havuz = havuz_yukle()
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    # eğitimde kullanılan klipler: 7c + sınıf düzeltmeleri (kod/klip_duzeltme.py; veri_kumesi.py ile aynı)
    sys.path.insert(0, str(KOK / "kod"))
    from klip_duzeltme import gecerli_klipler
    zincir = {r["kayit_id"]: r for r in gecerli_klipler()}
    pencere = defaultdict(list)
    for s in csv.DictReader(open(KOK / "veri/normal_pencereler.csv", encoding="utf-8-sig")):
        pencere[s["video_id"]].append((float(s["bas_sn"]), float(s["bit_sn"])))
    boyut = {}
    sonuc = {"zaman": time.strftime("%Y-%m-%dT%H:%M:%S"), "etiket": "sonra", "kare_sayisi": KARE_SAYISI,
             "ozellikler": OZELLIKLER, "sans": {"ikili_dengeli_dogruluk": 0.5, "sinif14_makro_f1": round(1 / 14, 3)},
             "katlar": {}}
    satirlar = []
    for k in KATLAR:
        o = ornekler(k, havuz, videolar, zincir, pencere, boyut)
        tr = [x for x in o if x[0] == "train"]; te = [x for x in o if x[0] == "test"]
        siniflar = sorted({x[1] for x in o})
        Xtr = np.array([x[3] for x in tr]); Xte = np.array([x[3] for x in te])
        ytr_b = np.array([0 if x[1] == "Normal" else 1 for x in tr]); yte_b = np.array([0 if x[1] == "Normal" else 1 for x in te])
        ytr_m = np.array([siniflar.index(x[1]) for x in tr]); yte_m = np.array([siniflar.index(x[1]) for x in te])
        g = np.array([x[2] for x in tr])
        n_kare = np.array([x[4] for x in tr])
        sonuc["katlar"][k] = {
            "train_ornek": len(tr), "train_normal_pencere": int((ytr_b == 0).sum()), "test_ornek": len(te),
            "ortalama_sure_sn": {"train_suc": round(float(Xtr[ytr_b == 1, 0].mean()), 1),
                                 "train_normal": round(float(Xtr[ytr_b == 0, 0].mean()), 1)},
            "havuzdaki_kare_medyan": {"train_suc": float(np.median(n_kare[ytr_b == 1])),
                                      "train_normal": float(np.median(n_kare[ytr_b == 0]))},
            "olcumler": {}}
        for ad, sut in OZELLIK_KUMELERI.items():
            A_b = dengeli_dogruluk(ytr_b, gruplu_cv(Xtr[:, sut], ytr_b, g, lojistik))
            A_m = makro_f1(ytr_m, gruplu_cv(Xtr[:, sut], ytr_m, g, knn))
            B_b = dengeli_dogruluk(yte_b, lojistik(Xtr[:, sut], ytr_b, Xte[:, sut]))
            B_m = makro_f1(yte_m, knn(Xtr[:, sut], ytr_m, Xte[:, sut]))
            sonuc["katlar"][k]["olcumler"][ad] = {"A_ikili": round(A_b, 3), "A_14sinif_f1": round(A_m, 3),
                                                  "B_ikili": round(B_b, 3), "B_14sinif_f1": round(B_m, 3)}
            satirlar.append((k, ad, A_b, A_m, B_b, B_m))
        print(f"  {k} tamam ({len(tr)} train, {len(te)} test)", flush=True)
    ort = {}
    for ad in OZELLIK_KUMELERI:
        v = np.array([s[2:] for s in satirlar if s[1] == ad])
        ort[ad] = {n: [round(float(v[:, i].mean()), 3), round(float(v[:, i].std()), 3)]
                   for i, n in enumerate(["A_ikili", "A_14sinif_f1", "B_ikili", "B_14sinif_f1"])}
    sonuc["ortalama_std"] = ort
    once = json.load(open(KOK / "manifest/kisayol_testi_once.json", encoding="utf-8")).get("ortalama_std", {})
    sonuc["once_ortalama_std"] = once
    metin = [f"Kısayol testi — SON ÖLÇÜM ({sonuc['zaman']}), örnek başına {KARE_SAYISI} kare",
             "A = train içi video gruplu 5-kat CV, B = train'de eğit → test (tam video)",
             "Şans: ikili 0,50 | 14 sınıf makro-F1 ≈ 0,07", "",
             f"{'Özellikler':<14}{'A ikili':>14}{'A 14-F1':>14}{'B ikili':>14}{'B 14-F1':>14}"]
    for ad, d in ort.items():
        metin.append(f"{ad:<14}" + "".join(f"{d[n][0]:>8.3f}±{d[n][1]:.3f}" for n in ["A_ikili", "A_14sinif_f1", "B_ikili", "B_14sinif_f1"]))
    metin += ["", "Önce (ilk ölçüm, mp4v klipler + tam Normal videolar):"]
    for ad, d in once.items():
        metin.append(f"{ad:<14}" + "".join(f"{d[n][0]:>8.3f}±{d[n][1]:.3f}" for n in ["A_ikili", "A_14sinif_f1", "B_ikili", "B_14sinif_f1"] if n in d))
    open(KOK / "manifest/kisayol_testi_sonra.txt", "w", encoding="utf-8").write("\n".join(metin) + "\n")
    json.dump(sonuc, open(KOK / "manifest/kisayol_testi_sonra.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n".join(metin))
    for k, d in sonuc["katlar"].items():
        print(k, d["ortalama_sure_sn"], d["havuzdaki_kare_medyan"], "Normal pencere:", d["train_normal_pencere"])


if __name__ == "__main__":
    main()
