# -*- coding: utf-8 -*-
"""
SON TEST (CLIP B/16 + L/14 → BiLSTM) — test kümesi YALNIZ burada, YALNIZ BİR KEZ ölçülür.

Kurallar (projenin test_son.py ile aynı ruh):
  * --onayliyorum olmadan çalışmaz.
  * Önce KİLİT dosyası yazılır (TEST_KILIDI_CLIP.json); varsa betik bir daha ÇALIŞMAZ (yarıda kesilse bile).
  * Model, T ve eşik final_egit.py'den gelir (YALNIZ val ile seçildi); burada hiçbir şey ayarlanmaz.
  * Her katın test videoları YALNIZ o katın modelleriyle (3 tohum ortalaması) tahmin edilir.
  * Kare bütünlüğü: her karenin SHA-256'sı liste/manifest ile aynı olmalı.

Ölçülenler: makro-F1 (kat ort. ± std, %95 bootstrap GA), 14/13 sınıf doğruluğu, top-2, ikili (suç/Normal) dengeli doğruluk,
suçu Normal sanma, yanlış alarm, grup makro-F1 (kişiye şiddet / mülk hırsızlığı / yangın-patlama), ECE, "Emin değilim"
kapsama/isabet (val'de seçilen EŞİKLE), sınıf başına F1, birleşik karışıklık matrisi.
Çıktı: TEST_SONUCU.json, test_tahminleri.jsonl (arayüz bunu okur), TEST_OZETI.md, karisiklik_matrisi.png.

Kullanım (Colab):
  !python test_son_clip.py --onayliyorum --paket /content/test_paketi \
        --model "/content/drive/MyDrive/adli bilişim/ciktilar/final"
"""
import argparse
import json
import os
import sys
import time
import zipfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adli_cekirdek as C

HEDEFLER = {"makro_f1": 0.25, "dogruluk_13": 0.284}          # proje öneri formundaki hedefler


def jsonl_oku(yol):
    return [json.loads(s) for s in open(yol, encoding="utf-8") if s.strip()]


def olc(y, P, Q, esik):
    t = P.argmax(1)
    suc = y != C.NORMAL
    g_ad = sorted({C.sinif_grubu(s) for s in C.SINIFLAR}); gid = {a: i for i, a in enumerate(g_ad)}
    gi = np.array([gid[C.sinif_grubu(s)] for s in C.SINIFLAR])
    yanlis = t != y
    top2 = np.argsort(-P, 1)[:, :2]
    kabul = Q.max(1) >= esik
    return {
        "makro_f1": C.makro_f1(y, t), "dogruluk_14": float((t == y).mean()),
        "dogruluk_13": float((t[suc] == y[suc]).mean()), "top2": float(np.mean([y[i] in top2[i] for i in range(len(y))])),
        "ikili_dengeli_dogruluk": float(((t[suc] != C.NORMAL).mean() + (t[~suc] == C.NORMAL).mean()) / 2),
        "suc_normal_sanma": [int(((t == C.NORMAL) & suc).sum()), int(suc.sum())],
        "yanlis_alarm": [int(((t != C.NORMAL) & ~suc).sum()), int((~suc).sum())],
        "grup_makro_f1": C.makro_f1(gi[y], gi[t], len(g_ad)),
        "yanlislarin_ayni_grupta_orani": float((gi[t][yanlis] == gi[y][yanlis]).mean()) if yanlis.any() else None,
        "ece": C.ece(Q, y), "kapsama": float(kabul.mean()),
        "kabul_isabet": float((t == y)[kabul].mean()) if kabul.any() else None,
        "sinif_f1": C.f1_sinif(y, t).tolist(),
    }


def bootstrap_ga(kat_y, kat_t, n=1000, tohum=0):
    rng = np.random.default_rng(tohum)
    ort = []
    for _ in range(n):
        f = []
        for y, t in zip(kat_y, kat_t):
            i = rng.integers(0, len(y), len(y))
            f.append(C.makro_f1(y[i], t[i]))
        ort.append(np.mean(f))
    return [float(np.percentile(ort, 2.5)), float(np.percentile(ort, 97.5))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onayliyorum", action="store_true")
    ap.add_argument("--paket", default="/content/test_paketi", help="açılmış test paketi klasörü")
    ap.add_argument("--zip", default=None, help="paketi buradan aç (colab_test_paketi.zip)")
    ap.add_argument("--zip-sha256", default=None, help="zip'in beklenen SHA-256'sı (test_paketi_hazirla.py yazdırdı)")
    ap.add_argument("--model", required=True, help="final_egit.py çıktı klasörü")
    ap.add_argument("--cikti", default=None)
    ap.add_argument("--sahte", action="store_true", help="YALNIZ mantık denemesi: sahte öznitelik; gerçek kilidi tüketmez")
    a = ap.parse_args()

    cikti = a.cikti or os.path.join(a.model, "test")
    os.makedirs(cikti, exist_ok=True)
    kilit_yolu = os.path.join(cikti, "TEST_KILIDI_CLIP_SAHTE.json" if a.sahte else "TEST_KILIDI_CLIP.json")
    if os.path.exists(kilit_yolu):
        k = json.load(open(kilit_yolu, encoding="utf-8"))
        raise SystemExit(f"Test zaten çalıştırıldı ({k['zaman']}, durum: {k['durum']}). Test yalnız bir kez kullanılır.")
    if not a.onayliyorum:
        raise SystemExit("Test kümesi yalnız bir kez ölçülür. Emin isen --onayliyorum ekle.")

    if a.zip:
        if a.zip_sha256:
            assert C.sha256_dosya(a.zip) == a.zip_sha256, "ZIP FARKLI: yükleme bozuk ya da başka sürüm"
        if not os.path.exists(os.path.join(a.paket, "test_paketi_manifesti.json")):
            zipfile.ZipFile(a.zip).extractall(a.paket)
    man = json.load(open(os.path.join(a.paket, "test_paketi_manifesti.json"), encoding="utf-8"))

    # --- model kimliği: ağırlık dosyaları final_egit.py'nin yazdığıyla aynı mı?
    kimlik = json.load(open(os.path.join(a.model, "final_kimlik.json"), encoding="utf-8"))
    for ad, sha in kimlik.items():
        assert C.sha256_dosya(os.path.join(a.model, "modeller", ad)) == sha, f"{ad} değişmiş (SHA farklı)"
    kal = json.load(open(os.path.join(a.model, "kalibrasyon.json"), encoding="utf-8"))
    assert len(kimlik) == 12, f"12 model beklenir (4 kat × 3 tohum), {len(kimlik)} var"

    # KİLİT ÖNCE yazılır
    zaman = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    json.dump({"zaman": zaman, "durum": "basladi", "model_kimligi": kal["model_kimligi"], "T": kal["T"], "esik": kal["esik"],
               "paket_manifest_sha256": C.sha256_dosya(os.path.join(a.paket, "test_paketi_manifesti.json")), "sahte": a.sahte},
              open(kilit_yolu, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    import cv2
    an = C.Analizci(a.model, sahte=a.sahte)
    enc = an.kodlayici()
    onbellek = {}
    kat_y, kat_t, kat_o, kat_pred, katlar = [], [], [], [], {}
    for kat in C.KATLAR:
        liste = jsonl_oku(os.path.join(a.paket, "liste", f"{kat}_test.jsonl"))
        assert C.sha256_dosya(os.path.join(a.paket, "liste", f"{kat}_test.jsonl")) == man["listeler"][f"liste/{kat}_test.jsonl"]
        gerekli = sorted({kr["dosya"] for o in liste for kr in o["kareler"]} - onbellek.keys())
        for i in range(0, len(gerekli), 256):
            parca = gerekli[i:i + 256]
            rgb = []
            for d in parca:
                yol = os.path.join(a.paket, d)
                assert C.sha256_dosya(yol) == man["kareler"][d], f"kare değişmiş: {d}"
                im = cv2.imread(yol, cv2.IMREAD_COLOR)
                rgb.append(im[:, :, ::-1].copy())
            for d, v in zip(parca, enc(rgb)):
                onbellek[d] = v
        X = np.stack([np.stack([onbellek[kr["dosya"]] for kr in o["kareler"]]) for o in liste])
        y = np.array([C.S2I[o["sinif"]] for o in liste])
        P, A, oy = an.olasilik(X, kat=kat)                  # YALNIZ bu katın 3 modeli
        Q = C.sicaklik_uygula(P, kal["T"])
        o = olc(y, P, Q, kal["esik"])
        katlar[kat] = o
        kat_y.append(y); kat_t.append(P.argmax(1)); kat_o.append((y, P.argmax(1)))
        for i, s in enumerate(liste):
            kat_pred.append({"kat": kat, "video_id": s["video_id"], "gercek": s["sinif"], "tahmin": C.SINIFLAR[int(Q[i].argmax())],
                             "guven": float(Q[i].max()), "emin_degil": bool(Q[i].max() < kal["esik"]),
                             "olasiliklar": {C.SINIFLAR[j]: float(Q[i][j]) for j in range(14)},
                             "alarm_skoru": float(1 - Q[i][C.NORMAL]), "dikkat": [float(v) for v in A[i]],
                             "model_oy_orani": float(oy[i][int(Q[i].argmax())]),
                             "kareler": [{"dosya": kr["dosya"], "pts_sn": kr["pts_sn"], "kare_no": kr["kare_no"], "sha256": kr["sha256"]}
                                         for kr in s["kareler"]]})
        print(f"{kat}: {len(liste)} video  makro-F1 {o['makro_f1']:.3f}  doğr13 {o['dogruluk_13']:.3f}  "
              f"suçu Normal sanma {o['suc_normal_sanma'][0]}/{o['suc_normal_sanma'][1]}  yanlış alarm {o['yanlis_alarm'][0]}/{o['yanlis_alarm'][1]}")

    anahtarlar = ["makro_f1", "dogruluk_14", "dogruluk_13", "top2", "ikili_dengeli_dogruluk", "grup_makro_f1", "ece", "kapsama", "kabul_isabet"]
    def _ort(k):
        v = [katlar[c][k] for c in katlar if katlar[c][k] is not None]
        return [float(np.mean(v)), float(np.std(v))] if v else [None, None]      # eşiği geçen tahmin yoksa: değer yok
    ozet = {k: _ort(k) for k in anahtarlar}
    ozet["makro_f1_ga95"] = bootstrap_ga(kat_y, kat_t)
    sinif_f1 = np.mean([katlar[c]["sinif_f1"] for c in katlar], 0)
    kar = np.zeros((14, 14), int)
    for y, t in kat_o:
        for u, v in zip(y, t):
            kar[u, v] += 1
    sonuc = {"zaman": zaman, "sahte": a.sahte, "model_kimligi": kal["model_kimligi"], "T": kal["T"], "esik": kal["esik"],
             "ozet": ozet, "katlar": katlar, "siniflar": C.SINIFLAR, "sinif_f1": sinif_f1.tolist(), "karisiklik": kar.tolist(),
             "val_referans": kal["val_makro_f1"], "hedefler": HEDEFLER,
             "hedef_gecti": {k: bool(ozet[k][0] >= v) for k, v in HEDEFLER.items()},
             "suc_normal_sanma": [sum(katlar[c]["suc_normal_sanma"][0] for c in katlar), sum(katlar[c]["suc_normal_sanma"][1] for c in katlar)],
             "yanlis_alarm": [sum(katlar[c]["yanlis_alarm"][0] for c in katlar), sum(katlar[c]["yanlis_alarm"][1] for c in katlar)],
             "paket_klasoru": os.path.abspath(a.paket),
             "not": "Test kümesi bu koşuda bir kez ölçüldü; model, T ve eşik val ile seçilmişti. Ayar değiştirilip tekrar ölçülmez."}
    json.dump(sonuc, open(os.path.join(cikti, "TEST_SONUCU.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(cikti, "test_tahminleri.jsonl"), "w", encoding="utf-8") as f:
        for r in kat_pred:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    try:
        import matplotlib; matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 7))
        n = kar / np.maximum(kar.sum(1, keepdims=True), 1)
        ax.imshow(n, cmap="Blues", vmin=0, vmax=1)
        ax.set_xticks(range(14)); ax.set_yticks(range(14))
        ax.set_xticklabels(C.SINIFLAR, rotation=60, ha="right", fontsize=8); ax.set_yticklabels(C.SINIFLAR, fontsize=8)
        for i in range(14):
            for j in range(14):
                if kar[i, j]:
                    ax.text(j, i, kar[i, j], ha="center", va="center", fontsize=7, color="white" if n[i, j] > .5 else "black")
        ax.set_xlabel("Tahmin"); ax.set_ylabel("Gerçek"); ax.set_title("Test karışıklık matrisi (4 katın toplamı)")
        fig.tight_layout(); fig.savefig(os.path.join(cikti, "karisiklik_matrisi.png"), dpi=140); plt.close(fig)
    except Exception as e:
        print("karışıklık grafiği çizilemedi:", e)

    f = lambda k: f"{ozet[k][0]:.3f} ± {ozet[k][1]:.3f}" if ozet[k][0] is not None else "—"
    md = [f"# Test sonucu (CLIP B/16 + L/14 → BiLSTM){' — SAHTE (mantık denemesi)' if a.sahte else ''}", "",
          f"Zaman: {zaman} · model kimliği: `{kal['model_kimligi'][:16]}` · T={kal['T']:.2f} · eşik={kal['esik']:.3f}", "",
          "| Ölçüt | Test (4 kat ort. ± std) | Val referansı |", "|---|---|---|",
          f"| Makro-F1 | {f('makro_f1')} (GA95 {ozet['makro_f1_ga95'][0]:.3f}–{ozet['makro_f1_ga95'][1]:.3f}) | {kal['val_makro_f1']['ortalama']:.3f} ± {kal['val_makro_f1']['std']:.3f} |",
          f"| 13 sınıf doğruluğu | {f('dogruluk_13')} | — |", f"| 14 sınıf doğruluğu | {f('dogruluk_14')} | — |",
          f"| Top-2 doğruluğu | {f('top2')} | — |", f"| İkili dengeli doğruluk | {f('ikili_dengeli_dogruluk')} | — |",
          f"| Grup makro-F1 | {f('grup_makro_f1')} | — |", f"| ECE | {f('ece')} | {kal['ece_sonra']:.3f} |",
          f"| Suçu Normal sanma | {sonuc['suc_normal_sanma'][0]}/{sonuc['suc_normal_sanma'][1]} | — |",
          f"| Yanlış alarm | {sonuc['yanlis_alarm'][0]}/{sonuc['yanlis_alarm'][1]} | — |",
          f"| 'Emin değilim' kapsama / kabul isabet | {f('kapsama')} / {f('kabul_isabet')} | {kal['val_kapsama']:.3f} / {kal['val_kabul_isabet']:.3f} |",
          "", f"Hedefler (öneri formu): makro-F1 ≥ {HEDEFLER['makro_f1']} → {'GEÇTİ' if sonuc['hedef_gecti']['makro_f1'] else 'GEÇMEDİ'}; "
          f"13 sınıf doğruluğu ≥ {HEDEFLER['dogruluk_13']} → {'GEÇTİ' if sonuc['hedef_gecti']['dogruluk_13'] else 'GEÇMEDİ'}.", "",
          "| Sınıf | F1 (test, kat ort.) |", "|---|---|"] + [f"| {C.SINIFLAR[i]} | {sinif_f1[i]:.3f} |" for i in np.argsort(sinif_f1)]
    open(os.path.join(cikti, "TEST_OZETI.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")

    json.dump({"zaman": zaman, "durum": "bitti", "model_kimligi": kal["model_kimligi"], "sahte": a.sahte,
               "sonuc_sha256": C.sha256_dosya(os.path.join(cikti, "TEST_SONUCU.json"))},
              open(kilit_yolu, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n" + "\n".join(md[:18]))
    print("\nyazıldı:", cikti)


if __name__ == "__main__":
    main()
