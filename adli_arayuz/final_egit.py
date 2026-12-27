# -*- coding: utf-8 -*-
"""
SON MODEL EĞİTİMİ — seçilen yapı (E4: CLIP B/16 + L/14 → BiLSTM) 4 kat × 3 tohum yeniden eğitilir ve AĞIRLIKLAR KAYDEDİLİR.
(DENEME3 yalnız sonuçları kaydetmişti; arayüz ve test için ağırlık dosyası gerekir.)

Aynı öznitelikler (Drive: ciktilar/deney3/ozellik/*.npz), aynı eğitim kodu, aynı tohum türetme → DENEME3'teki E4 sonucu
(makro-F1 0,517 ± 0,038) yeniden üretilmelidir; ±0,03 dışındaysa UYARI verilir.
TEST KÜMESİ BURADA YOK. Kalibrasyon (sıcaklık T) ve "Emin değilim" eşiği YALNIZ val olasılıklarından seçilir.

Kullanım (Colab):
  !python final_egit.py --kok /content/proje --drive "/content/drive/MyDrive/adli bilişim"
Çıktı: <drive>/ciktilar/final/{modeller/*.pt, kalibrasyon.json, final_kimlik.json, val_olasiliklari.json}
"""
import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adli_cekirdek as C

HP = {"lr": 1e-3, "agirlik_azalmasi": 1e-2, "epoch": 40, "sabir": 8, "batch": 32}
BBLER = ["clip_b16", "clip_l14"]
TOHUMLAR = [0, 1, 2]
NART = 4


def ozellik_yukle(oz_klasoru, kat):
    parcalar = []
    for bb in BBLER:
        z = np.load(f"{oz_klasoru}/{bb}_{kat}_a{NART}.npz", allow_pickle=False)
        parcalar.append({k: z[k] for k in z.files if k != "meta"})
    for p in parcalar[1:]:
        assert (p["ytr"] == parcalar[0]["ytr"]).all() and (p["yva"] == parcalar[0]["yva"]).all(), "örnek sırası farklı"
    return {k: (parcalar[0][k] if k in ("ytr", "yva") else np.concatenate([p[k] for p in parcalar], -1)) for k in parcalar[0]}


def egit(Xart, ytr, Xva, yva, tohum, ortak, dev):
    import torch
    nn = torch.nn
    ortak.tohum_ayarla(tohum)
    model = C.baslik_kur(Xva.shape[-1]).to(dev)
    sayi = np.bincount(ytr, minlength=14).astype(float)
    agirlik = torch.tensor(sayi.sum() / (14 * np.maximum(sayi, 1)), dtype=torch.float32, device=dev)
    kayip_f = nn.CrossEntropyLoss(weight=agirlik)
    opt = torch.optim.AdamW(model.parameters(), lr=HP["lr"], weight_decay=HP["agirlik_azalmasi"])
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=HP["epoch"])
    Xg = [torch.tensor(a, device=dev) for a in Xart]
    Y = torch.tensor(ytr, device=dev)
    rng = np.random.default_rng(tohum)
    en_iyi, durum, sabir, en_iyi_ep = -1.0, None, 0, 0

    def olas(X):
        model.eval()
        with torch.no_grad():
            return torch.softmax(model(torch.tensor(X, dtype=torch.float32, device=dev))[0], 1).cpu().numpy()

    for e in range(HP["epoch"]):
        model.train()
        X = Xg[e % len(Xg)]
        sira = rng.permutation(len(ytr))
        for i in range(0, len(sira), HP["batch"]):
            b = torch.tensor(sira[i:i + HP["batch"]], device=dev)
            logit, _ = model(X[b].float())
            kayip = kayip_f(logit, Y[b])
            opt.zero_grad(); kayip.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
        sched.step()
        f1 = C.makro_f1(yva, olas(Xva).argmax(1))
        if f1 > en_iyi:
            en_iyi, sabir, en_iyi_ep = f1, 0, e + 1
            durum = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            sabir += 1
            if sabir >= HP["sabir"]:
                break
    model.load_state_dict(durum); model.eval()
    return model, en_iyi_ep, olas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kok", default="/content/proje")
    ap.add_argument("--drive", default="/content/drive/MyDrive/adli bilişim")
    ap.add_argument("--cikti", default=None)
    a = ap.parse_args()
    import torch
    sys.path[:0] = [f"{a.kok}/kod/egitim", f"{a.kok}/kod"]
    import ortak
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ayar = ortak.ayarlari_oku()
    oz = f"{a.drive}/ciktilar/deney3/ozellik"
    cikti = a.cikti or f"{a.drive}/ciktilar/final"
    os.makedirs(f"{cikti}/modeller", exist_ok=True)
    assert ayar["siniflar"] == C.SINIFLAR, "sınıf sırası ayarlar.json ile aynı olmalı"
    print(f"cihaz: {dev}; çıktı: {cikti}")

    val_olas, yva_kat, katlar_f1, kimlik = {}, {}, {}, {}
    t0 = time.time()
    for kat in C.KATLAR:
        Z = ozellik_yukle(oz, kat)
        yva, ytr = Z["yva"], Z["ytr"]
        yva_kat[kat] = yva
        olaslar = []
        for s in TOHUMLAR:
            yol = f"{cikti}/modeller/{kat}_s{s}.pt"
            tohum = ortak.turet_tohum(ayar["tohum"], "deney3", kat, s)
            if os.path.exists(yol):
                z = torch.load(yol, map_location=dev, weights_only=False)
                m = C.baslik_kur(z["d"]).to(dev); m.load_state_dict(z["state"]); m.eval()
                with torch.no_grad():
                    p = torch.softmax(m(torch.tensor(Z["Xva"], dtype=torch.float32, device=dev))[0], 1).cpu().numpy()
                print(f"  {kat} tohum {s}: kayıtlı model yüklendi")
            else:
                model, ep, olas = egit(Z["Xtr_art"], ytr, Z["Xva"], yva, tohum, ortak, dev)
                p = olas(Z["Xva"])
                torch.save({"state": model.state_dict(), "d": int(Z["Xva"].shape[-1]), "kat": kat, "s": s, "ep": ep,
                            "tohum": int(tohum), "baslik": "bilstm", "bb": BBLER, "hp": {**HP, **C.HP}}, yol)
                print(f"  {kat} tohum {s}: en iyi epoch {ep}, val makro-F1 {C.makro_f1(yva, p.argmax(1)):.3f} "
                      f"({(time.time() - t0) / 60:.1f} dk)")
            olaslar.append(p)
            kimlik[f"{kat}_s{s}.pt"] = C.sha256_dosya(yol)
        val_olas[kat] = np.mean(olaslar, 0)
        katlar_f1[kat] = C.makro_f1(yva, val_olas[kat].argmax(1))
        print(f"{kat}: tohum ortalamalı val makro-F1 {katlar_f1[kat]:.3f}")

    ort, sd = float(np.mean(list(katlar_f1.values()))), float(np.std(list(katlar_f1.values())))
    print(f"\nVAL makro-F1 (4 kat): {ort:.3f} ± {sd:.3f}   [DENEME3 E4: 0,517 ± 0,038]")
    uyari = None
    e4 = f"{a.drive}/ciktilar/deney3/sonuc/E4_b16_l14_birlesik.json"
    if os.path.exists(e4):
        ref = json.load(open(e4, encoding="utf-8"))["ozet"]["makro_f1"][0]
        fark = ort - ref
        print(f"DENEME3 E4 ile fark: {fark:+.3f} → {'TAMAM' if abs(fark) <= 0.03 else 'UYARI: yeniden üretilemedi'}")
        if abs(fark) > 0.03:
            uyari = f"E4 yeniden üretilemedi (fark {fark:+.3f})"

    # --- kalibrasyon ve eşik: YALNIZ val (4 katın tohum ortalamalı olasılıkları birleştirilir)
    P = np.concatenate([val_olas[k] for k in C.KATLAR]); y = np.concatenate([yva_kat[k] for k in C.KATLAR])
    T = C.sicaklik_bul(P, y)
    Q = C.sicaklik_uygula(P, T)
    nll0 = float(-np.log(np.clip(P[np.arange(len(y)), y], 1e-9, 1)).mean())
    nll1 = float(-np.log(Q[np.arange(len(y)), y]).mean())
    esik = C.esik_sec(Q, y)
    kabul = Q.max(1) >= esik
    kal = {"T": T, "esik": esik, "ece_once": C.ece(P, y), "ece_sonra": C.ece(Q, y), "nll_once": nll0, "nll_sonra": nll1,
           "val_kapsama": float(kabul.mean()), "val_kabul_isabet": float((Q.argmax(1) == y)[kabul].mean()),
           "val_isabet_hepsi": float((Q.argmax(1) == y).mean()),
           "val_makro_f1": {"ortalama": ort, "std": sd, "katlar": katlar_f1},
           "secim": "T: val NLL'sini en aza indiren sıcaklık; eşik: kabul edilen val tahminlerinde isabet ≥ 0,60 olan "
                    "en küçük eşik (kapsama ≥ 0,40). Test kullanılmadı.",
           "siniflar": C.SINIFLAR, "uyari": uyari,
           "model_kimligi": C.sha256_bayt(json.dumps(kimlik, sort_keys=True).encode())}
    json.dump(kal, open(f"{cikti}/kalibrasyon.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(kimlik, open(f"{cikti}/final_kimlik.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({k: {"olas": val_olas[k].tolist(), "y": yva_kat[k].tolist()} for k in C.KATLAR},
              open(f"{cikti}/val_olasiliklari.json", "w"))
    print(f"T = {T:.2f}  (ECE {kal['ece_once']:.3f} → {kal['ece_sonra']:.3f}) | 'Emin değilim' eşiği = {esik:.3f} → "
          f"val'de kapsama %{100 * kal['val_kapsama']:.0f}, kabul edilenlerde isabet %{100 * kal['val_kabul_isabet']:.0f}")
    print("model kimliği:", kal["model_kimligi"][:16], "| yazıldı:", cikti)


if __name__ == "__main__":
    main()
