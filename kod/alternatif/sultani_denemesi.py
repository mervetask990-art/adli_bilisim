# -*- coding: utf-8 -*-
"""
SULTANI vd. (2018) C3D DENEMESİ — yalnız EĞİTİM ve DOĞRULAMA kümesi (test hiç açılmaz)

Makaledeki yöntem: Sports-1M ile önceden eğitilmiş C3D ağının FC6 çıktısı (4096 sayı) alınır, video için ortalanır,
L2 ile normalize edilir ve video, en yakın komşusunun (1-NN) sınıfını alır. Ağ EĞİTİLMEZ.

Makaleden farklar (raporda belirtin):
  - Makale videodaki bütün ardışık 16 karelik parçaları kullanır. Burada projenin 8 kanıt karesi ikişer kez
    tekrarlanıp 16'ya tamamlanır (video Colab'da yok).
  - Eğitim tarafında videonun olay kliplerinin FC6 değerleri video başına ortalanır.
  - Bölme, projedeki diğer yöntemlerle aynıdır; ölçüm doğrulama kümesindedir.
  - Ağırlık ve ön işleme OpenMMLab MMAction2'nin C3D yapılandırmasından alınmıştır.

Çalıştırma (Colab): python sultani_denemesi.py --drive "/content/drive/MyDrive/adli bilişim"
"""
import argparse
import json
import os
import sys
import time

import numpy as np

URL = "https://download.openmmlab.com/mmaction/recognition/c3d/c3d_sports1m_pretrain_20201016-dcc47ddc.pth"
KATMAN = ["conv1a", "conv2a", "conv3a", "conv3b", "conv4a", "conv4b", "conv5a", "conv5b"]
KANAL = [(3, 64), (64, 128), (128, 256), (256, 256), (256, 512), (512, 512), (512, 512), (512, 512)]


def f1ler(y, t, n=14):
    f = np.zeros(n)
    for c in range(n):
        tp = ((t == c) & (y == c)).sum()
        fp, fn = ((t == c) & (y != c)).sum(), ((t != c) & (y == c)).sum()
        f[c] = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
    return f


def c3d():
    import torch
    nn = torch.nn

    class C3D(nn.Module):
        def __init__(s):
            super().__init__()
            for ad, (i, o) in zip(KATMAN, KANAL):
                setattr(s, ad, nn.Conv3d(i, o, 3, padding=1))
            s.fc6 = nn.Linear(8192, 4096)
            s.p1, s.p, s.p5 = nn.MaxPool3d((1, 2, 2)), nn.MaxPool3d(2), nn.MaxPool3d(2, 2, padding=(0, 1, 1))

        def forward(s, x):                                  # (B,3,16,112,112)
            r = torch.relu
            x = s.p1(r(s.conv1a(x)))
            x = s.p(r(s.conv2a(x)))
            x = s.p(r(s.conv3b(r(s.conv3a(x)))))
            x = s.p(r(s.conv4b(r(s.conv4a(x)))))
            x = s.p5(r(s.conv5b(r(s.conv5a(x)))))
            return r(s.fc6(x.flatten(1)))
    return C3D()


def agirlik_yukle(net, dosya):
    import torch
    if dosya:
        sd = torch.load(dosya, map_location="cpu", weights_only=False)
    else:
        try:                                                # dosya adındaki SHA-256 öneki de denetlenir
            sd = torch.hub.load_state_dict_from_url(URL, map_location="cpu", check_hash=True, weights_only=False)
        except Exception as e:
            raise SystemExit(f"C3D ağırlığı indirilemedi: {type(e).__name__}: {e}\nBu mesajı gönderin.")
    sd = sd.get("state_dict", sd)
    sd = {k.replace("backbone.", ""): v for k, v in sd.items()}
    yeni = {}
    for ad in KATMAN + ["fc6"]:
        for p in ("weight", "bias"):
            k = f"{ad}.conv.{p}" if f"{ad}.conv.{p}" in sd else f"{ad}.{p}"
            if k not in sd:
                raise SystemExit(f"Ağırlık dosyasında '{ad}.{p}' yok. İlk anahtarlar: {list(sd)[:6]}")
            yeni[f"{ad}.{p}"] = sd[k]
    net.load_state_dict(yeni, strict=True)
    print("C3D ağırlığı yüklendi (Sports-1M)")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--kok", default="/content/proje")
    p.add_argument("--drive", required=True)
    p.add_argument("--agirlik", default="", help="elle indirilmiş ağırlık dosyası (isteğe bağlı)")
    a = p.parse_args()
    sys.path.insert(0, f"{a.kok}/kod/egitim")
    import cv2
    import ortak
    import torch
    siniflar = ortak.ayarlari_oku()["siniflar"]
    s2i = {s: i for i, s in enumerate(siniflar)}; normal = s2i["Normal"]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"cihaz {dev}; yalnız eğitim ve doğrulama kullanılır, TEST AÇILMAZ")
    net = c3d(); agirlik_yukle(net, a.agirlik); net.to(dev).eval()
    ort = np.array([104, 117, 128], np.float32)

    def kup(ornek):
        k = ornek["kareler"]; assert len(k) == 8
        out = []
        for kr in k:
            im = cv2.imread(os.path.join(a.kok, kr["dosya"]))
            if im is None:
                raise FileNotFoundError(kr["dosya"])
            im = cv2.resize(im, (171, 128))[8:120, 29:141, ::-1]           # 128x171, 112x112 orta kırpma, RGB
            out += [im.astype(np.float32) - ort] * 2                       # 8 kare -> 16
        return np.stack(out).transpose(3, 0, 1, 2)
    onbellek = {}
    anahtar = lambda o: tuple(k["dosya"] for k in o["kareler"])

    def ozellik(L):
        eksik = list({anahtar(o): o for o in L if anahtar(o) not in onbellek}.values())
        with torch.no_grad():
            for i in range(0, len(eksik), 16):
                b = eksik[i:i + 16]
                f = net(torch.from_numpy(np.stack([kup(o) for o in b])).to(dev)).cpu().numpy()
                onbellek.update({anahtar(o): v for o, v in zip(b, f)})
        V = {}                                                             # video başına ortala, sonra L2
        for o in L:
            V.setdefault(o["video_id"], (s2i[o["sinif"]], []))[1].append(onbellek[anahtar(o)])
        X = np.stack([np.mean(v[1], 0) for v in V.values()])
        return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-12), np.array([v[0] for v in V.values()]), set(V)

    def komsu(Xt, yt, Xv):
        return yt[(Xv @ Xt.T).argmax(1)]                                   # L2 normalize: kosinüs = Öklid sıralaması
    S = {"model": "sultani_c3d_1nn", "test_kullanildi": False, "kat": {}}
    for kat in ("kat1", "kat2", "kat3", "kat4"):
        t0 = time.time()
        tr, va = (ortak.jsonl_oku(f"{a.kok}/egitim/veri/{kat}_olay_{r}.jsonl") for r in ("train", "val"))
        Xt, yt, vt = ozellik(tr); Xv, yv, vv = ozellik(va)
        assert not vt & vv, "eğitim ve doğrulama kesişiyor"
        t = komsu(Xt, yt, Xv)
        m, n = yt != normal, yv != normal
        d13 = float((komsu(Xt[m], yt[m], Xv[n]) == yv[n]).mean())          # makaledeki gibi Normal hiç yok
        S["kat"][kat] = {"makro_f1": float(f1ler(yv, t).mean()), "dogruluk_14": float((t == yv).mean()), "dogruluk_13_normalsiz": d13,
                         "tahmin": t.tolist(), "yva": yv.tolist()}
        print(f"{kat}: eğitim {len(yt)} video, doğrulama {len(yv)} video | makro-F1 {S['kat'][kat]['makro_f1']:.3f}  "
              f"14 sınıf {S['kat'][kat]['dogruluk_14']:.3f}  13 suç (Normal yok) {d13:.3f}  ({time.time() - t0:.0f} sn)", flush=True)
    print("\n===== SULTANI C3D + EN YAKIN KOMŞU: DOĞRULAMA SONUCU (4 kat) =====")
    for k, ad in (("makro_f1", "Makro-F1 (14 sınıf)"), ("dogruluk_14", "Doğruluk (14 sınıf)"), ("dogruluk_13_normalsiz", "Doğruluk (13 suç, makaledeki düzen)")):
        v = [S["kat"][c][k] for c in S["kat"]]
        print(f"{ad:38s} {np.mean(v):.3f} ± {np.std(v):.3f}")
    print("Makalenin kendi testinde bildirdiği C3D doğruluğu: 0.230")
    print("Seçilen model (CLIP B/16 + L/14 + BiLSTM), doğrulama makro-F1: 0.517 ± 0.038")
    out = f"{a.drive}/ciktilar/makale_denemesi_sultani"; os.makedirs(out, exist_ok=True)
    json.dump(S, open(f"{out}/sonuc.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("yazıldı:", f"{out}/sonuc.json")


if __name__ == "__main__":
    main()
