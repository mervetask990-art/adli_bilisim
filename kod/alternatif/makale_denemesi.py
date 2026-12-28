# -*- coding: utf-8 -*-
"""
MAKALE MODELİ DENEMESİ — yalnız EĞİTİM ve DOĞRULAMA kümesi (test hiç açılmaz)

  maqsood : Maqsood vd. (2021) Tablo 1'deki 3B evrişimli ağ, sıfırdan eğitilir (SGD, momentum 0,9, dropout 0,6).
  r3d18   : Hazır eğitilmiş 3B ağ (R3D-18, Kinetics-400) + ince ayar. MAKALEDEKİ MODEL DEĞİLDİR;
            "3B ağ önceden eğitilmiş olsaydı ne olurdu?" sorusu içindir.

Makaleden farklar (raporda belirtin):
  - Makale ardışık 16 kare kullanır. Burada projenin 8 kanıt karesi kullanılır (video Colab'da yok).
    maqsood için 8 kare ikişer kez tekrarlanıp 16'ya tamamlanır.
  - Bölme, eğitim klipleri ve en iyi epoch seçimi projedeki diğer 19 yöntemle aynıdır.
  - Tek rastgele başlangıç (--tohum ile değiştirilebilir).

Çalıştırma (Colab, Hücre 0'dan sonra):
  python makale_denemesi.py --model maqsood --drive "/content/drive/MyDrive/adli bilişim"
Kesilirse aynı komut kaldığı kattan devam eder. Hızlı deneme: --deneme
"""
import argparse
import json
import os
import sys
import time

import numpy as np

HP = {
    "maqsood": {"T": 16, "boyut": 170, "batch": 16, "epoch": 40, "sabir": 8, "lr": 1e-3},
    "r3d18": {"T": 8, "boyut": 112, "batch": 16, "epoch": 20, "sabir": 6, "lr": 1e-4},
}
E4_KAT = "E4_b16_l14_birlesik.json"


def f1ler(y, t, n=14):
    f = np.zeros(n)
    for c in range(n):
        tp = ((t == c) & (y == c)).sum()
        fp, fn = ((t == c) & (y != c)).sum(), ((t != c) & (y == c)).sum()
        f[c] = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
    return f


def maqsood_agi():
    import torch
    nn = torch.nn

    def c(i, o):
        return [nn.Conv3d(i, o, 3, padding=1), nn.ReLU(inplace=True)]
    kat = (c(3, 64) + [nn.BatchNorm3d(64), nn.MaxPool3d((1, 2, 2))] + c(64, 128) + [nn.MaxPool3d(2)]
           + c(128, 256) + c(256, 256) + [nn.MaxPool3d(2)] + c(256, 512) + c(512, 512) + [nn.MaxPool3d(2)]
           + c(512, 512) + c(512, 512) + [nn.MaxPool3d(2, ceil_mode=True), nn.BatchNorm3d(512)])
    return nn.Sequential(*kat, nn.Flatten(), nn.LazyLinear(4096), nn.ReLU(inplace=True), nn.BatchNorm1d(4096),
                         nn.Dropout(0.6), nn.Linear(4096, 4096), nn.ReLU(inplace=True), nn.Dropout(0.6), nn.Linear(4096, 14))


def r3d18_agi(agirliksiz=False):
    import torch
    from torchvision.models.video import R3D_18_Weights, r3d_18
    m = r3d_18(weights=None if agirliksiz else R3D_18_Weights.KINETICS400_V1)
    m.fc = torch.nn.Sequential(torch.nn.Dropout(0.5), torch.nn.Linear(m.fc.in_features, 14))
    return m


def kare_yukle(kok, ornekler, boyut):
    """(N, 8, H, W, 3) uint8. Kareler bir kez okunup bellekte tutulur."""
    import cv2
    from concurrent.futures import ThreadPoolExecutor
    X = np.zeros((len(ornekler), 8, boyut, boyut, 3), np.uint8)

    def oku(i):
        k = ornekler[i]["kareler"]
        assert len(k) == 8, f"{ornekler[i]['ornek_id']}: {len(k)} kare"
        for j, kr in enumerate(k):
            im = cv2.imread(os.path.join(kok, kr["dosya"]))
            if im is None:
                raise FileNotFoundError(kr["dosya"])
            X[i, j] = cv2.resize(im, (boyut, boyut), interpolation=cv2.INTER_AREA)[:, :, ::-1]
    with ThreadPoolExecutor(4) as h:
        list(h.map(oku, range(len(ornekler))))
    return X


def girdi(x, model, dev):
    """uint8 (B,8,H,W,3) -> float (B,3,T,H,W)"""
    import torch
    x = torch.from_numpy(x).to(dev).permute(0, 4, 1, 2, 3).float() / 255.0
    if model == "maqsood":
        return x.repeat_interleave(2, dim=2) - 0.5
    ort = torch.tensor([0.43216, 0.394666, 0.37645], device=dev).view(1, 3, 1, 1, 1)
    std = torch.tensor([0.22803, 0.22145, 0.216989], device=dev).view(1, 3, 1, 1, 1)
    return (x - ort) / std


def kat_egit(a, hp, kok, kat, siniflar, ortak, dev):
    import torch
    s2i = {s: i for i, s in enumerate(siniflar)}

    def oku(rol):
        assert rol in ("train", "val"), "TEST BU BETİKTE AÇILAMAZ"
        return ortak.jsonl_oku(f"{kok}/egitim/veri/{kat}_olay_{rol}.jsonl")
    tr, va = oku("train"), oku("val")
    assert not {o["video_id"] for o in tr} & {o["video_id"] for o in va}, "eğitim ve doğrulama kesişiyor"
    if a.deneme:
        tr = tr[:: max(1, len(tr) // 32)][:32]
    ytr, yva = (np.array([s2i[o["sinif"]] for o in L]) for L in (tr, va))
    t0 = time.time()
    Xtr, Xva = kare_yukle(kok, tr, hp["boyut"]), kare_yukle(kok, va, hp["boyut"])
    print(f"{kat}: eğitim {len(tr)}, doğrulama {len(va)} örnek yüklendi ({time.time() - t0:.0f} sn)", flush=True)

    tohum = ortak.turet_tohum("makale_denemesi", a.model, kat, a.tohum)
    ortak.tohum_ayarla(tohum)
    rng = np.random.default_rng(tohum)
    net = (maqsood_agi() if a.model == "maqsood" else r3d18_agi(a.agirliksiz)).to(dev)
    net.eval()
    with torch.no_grad():
        net(girdi(Xva[:2], a.model, dev))                      # Lazy katmanı başlat
    sayi = np.bincount(ytr, minlength=14).astype(float)
    kayip_f = torch.nn.CrossEntropyLoss(weight=torch.tensor(sayi.sum() / (14 * np.maximum(sayi, 1)), dtype=torch.float32, device=dev))
    if a.model == "maqsood":
        opt = torch.optim.SGD(net.parameters(), lr=hp["lr"], momentum=0.9)
        sch = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.1, patience=3)
    else:
        opt = torch.optim.AdamW(net.parameters(), lr=hp["lr"], weight_decay=1e-2)
        sch = None
    amp = dev == "cuda"
    olcek = torch.amp.GradScaler("cuda", enabled=amp)

    def olasilik(X):
        net.eval(); out = []
        with torch.no_grad(), torch.autocast(dev, dtype=torch.float16 if amp else torch.bfloat16, enabled=amp):
            for i in range(0, len(X), hp["batch"]):
                out.append(net(girdi(X[i:i + hp["batch"]], a.model, dev)).float().cpu())
        return torch.cat(out)

    en, sabir, kayit = -1.0, 0, None
    epoch = 2 if a.deneme else hp["epoch"]
    B = hp["batch"]
    for e in range(1, epoch + 1):
        net.train(); t0 = time.time(); top = n = 0
        sira = rng.permutation(len(ytr))
        for i in range(0, len(sira) - B + 1, B):               # eksik son batch atılır (BatchNorm)
            b = sira[i:i + B]
            x = Xtr[b].copy()
            for j, r in enumerate(rng.integers(0, 3 if a.model == "maqsood" else 2, len(b))):
                if r == 1:
                    x[j] = x[j, :, :, ::-1].copy()              # yatay çevirme
                elif r == 2:
                    x[j] = x[j, :, ::-1].copy()                 # dikey çevirme (makaledeki gibi)
            opt.zero_grad(set_to_none=True)
            with torch.autocast(dev, dtype=torch.float16 if amp else torch.bfloat16, enabled=amp):
                logit = net(girdi(x, a.model, dev))
            k = kayip_f(logit.float(), torch.tensor(ytr[b], device=dev))
            olcek.scale(k).backward(); olcek.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            olcek.step(opt); olcek.update()
            top += k.item() * len(b); n += len(b)
        L = olasilik(Xva)
        vk = float(torch.nn.functional.cross_entropy(L, torch.tensor(yva)))
        P = torch.softmax(L, 1).numpy(); t = P.argmax(1); f = float(f1ler(yva, t).mean())
        if sch:
            sch.step(vk)
        print(f"  epoch {e:2d}: kayıp {top / max(n, 1):.3f}  val kayıp {vk:.3f}  val makro-F1 {f:.3f}  ({time.time() - t0:.0f} sn)", flush=True)
        if f > en:
            suc = yva != s2i["Normal"]
            en, sabir = f, 0
            kayit = {"makro_f1": f, "dogruluk_14": float((t == yva).mean()), "dogruluk_13": float((t[suc] == yva[suc]).mean()),
                     "sinif_f1": f1ler(yva, t).tolist(), "en_iyi_epoch": e, "val_olas": P.tolist(), "yva": yva.tolist()}
        else:
            sabir += 1
            if sabir >= hp["sabir"]:
                print("  erken durma"); break
    kayit["durdugu_epoch"] = e
    return kayit


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", choices=list(HP), required=True)
    p.add_argument("--kok", default="/content/proje")
    p.add_argument("--drive", required=True)
    p.add_argument("--tohum", type=int, default=0)
    p.add_argument("--deneme", action="store_true", help="kat1, 32 örnek, 2 epoch; sonuç kaydedilmez")
    p.add_argument("--agirliksiz", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    sys.path.insert(0, f"{a.kok}/kod/egitim")
    import torch
    import ortak
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if dev == "cpu" and not a.deneme:
        raise SystemExit("GPU yok. Çalışma zamanı türünden T4 GPU seçin.")
    os.chdir(a.kok)
    hp, siniflar = HP[a.model], ortak.ayarlari_oku()["siniflar"]
    out = f"{a.drive}/ciktilar/makale_denemesi"; os.makedirs(out, exist_ok=True)
    yol = f"{out}/{a.model}_t{a.tohum}.json"
    S = json.load(open(yol, encoding="utf-8")) if os.path.exists(yol) and not a.deneme else \
        {"model": a.model, "hp": hp, "tohum": a.tohum, "test_kullanildi": False, "kat": {}}
    assert S["hp"] == hp, "ayarlar değişmiş; eski sonuç dosyasını yeniden adlandırın"
    print(f"model {a.model}, cihaz {dev}; yalnız eğitim ve doğrulama kullanılır, TEST AÇILMAZ")
    for kat in (["kat1"] if a.deneme else ["kat1", "kat2", "kat3", "kat4"]):
        if kat in S["kat"]:
            print(f"{kat}: kayıtlı, atlandı"); continue
        S["kat"][kat] = kat_egit(a, hp, a.kok, kat, siniflar, ortak, dev)
        if not a.deneme:
            json.dump(S, open(yol, "w", encoding="utf-8"), ensure_ascii=False)
    if a.deneme:
        print("DENEME TAMAM: kod çalışıyor (puan anlamsızdır, kaydedilmedi)"); return

    v = lambda k: (float(np.mean([S["kat"][c][k] for c in S["kat"]])), float(np.std([S["kat"][c][k] for c in S["kat"]])))
    print("\n===== DOĞRULAMA SONUCU (4 kat ortalaması ± std) =====")
    for k in ("makro_f1", "dogruluk_14", "dogruluk_13"):
        print(f"{k:12s} {v(k)[0]:.3f} ± {v(k)[1]:.3f}")
    print("en iyi epoch:", {c: S["kat"][c]["en_iyi_epoch"] for c in S["kat"]})
    print("katlar      :", {c: round(S["kat"][c]["makro_f1"], 3) for c in S["kat"]})
    e4 = f"{a.drive}/ciktilar/deney3/sonuc/{E4_KAT}"
    if os.path.exists(e4):
        z = json.load(open(e4, encoding="utf-8"))
        fark = [S["kat"][c]["makro_f1"] - z["kat"][c]["makro_f1"] for c in S["kat"]]
        print(f"Seçilen model (CLIP B/16 + L/14): {z['ozet']['makro_f1'][0]:.3f}  → fark {np.mean(fark):+.3f}, daha iyi olduğu kat {sum(x > 0 for x in fark)}/4")
    else:
        print("Seçilen model (CLIP B/16 + L/14) doğrulama makro-F1: 0,517")
    print("yazıldı:", yol)


if __name__ == "__main__":
    main()
