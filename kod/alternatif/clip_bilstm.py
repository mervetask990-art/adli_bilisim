# -*- coding: utf-8 -*-
"""
ALTERNATİF MODEL — CLIP (ViT-B/16, dondurulmuş) kare özellikleri + dikkat havuzlamalı BiLSTM.

Neden bu model?
  * Literatürde UCF-Crime sınıflandırmasında "CNN + (Attn-)BiLSTM" çizgisi güçlü sonuç veriyor
    (Sci. Reports 2023 CNN + Attn-BiLSTM; Ullah 2021 MobileNetV2 + Res-Attn LSTM). Burada CNN yerine
    güncel, önceden eğitilmiş CLIP görüntü kodlayıcısı kullanılıyor.
  * Görüntü kodlayıcı DONDURULMUŞ: yalnız küçük zaman başlığı eğitilir (~1 M parametre). 1.100 örnekte
    aşırı uyum riski düşük, T4'te 4 kat dakikalar içinde biter.
  * Aynı sızıntısız listeler ve aynı 8 kanıt karesi (PTS'li, SHA-256'lı) kullanılır → sonuçlar
    Qwen3-VL ve Sultani 2018 (resmî bölme, 13 sınıf, %28,4) ile karşılaştırılabilir.
  * Ek olarak CLIP SIFIR-ATIŞ (eğitimsiz, metin istemleriyle) sonucu verilir: başlığın katkısını gösterir.

Kurallar (proje ilkeleri):
  * Yalnız train + val listeleri okunur; TEST YOK (test en sonda, bir kez).
  * Erken durma ve model seçimi YALNIZ val makro-F1 ile.
  * Artırım (gri / bulanık / JPEG, kod/artirim.py) YALNIZ train'e; val olduğu gibi.
  * Sağlamlık: val kareleri gri ve bulanık yapılarak yeniden ölçülür (doku kısayolu göstergesi).
  * Her koşu: tohum, sürümler, liste SHA-256'ları, CLIP model commit'i → kosu_manifesti.json

Kullanım (Colab, proje kökünde):
  python kod/alternatif/clip_bilstm.py --kat kat1 --mod olay
  python kod/alternatif/clip_bilstm.py --hepsi                 # 4 kat × 2 mod + özet
  python kod/alternatif/clip_bilstm.py --kat kat1 --deneme     # duman testi (64 örnek, 2 epoch)
"""
import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK / "kod" / "egitim"))
sys.path.insert(0, str(KOK / "kod"))
import ortak  # noqa: E402

AYAR = ortak.ayarlari_oku()
SINIFLAR = AYAR["siniflar"]
S2I = {s: i for i, s in enumerate(SINIFLAR)}
CIKTI = ortak.CIKTI / "alternatif"
OZ_KLASOR = CIKTI / "ozellikler"

CLIP_ADI = "openai/clip-vit-base-patch16"
ARTIRIM_SAYISI = 4          # her train örneği için önceden hesaplanan artırımlı sürüm (dönem 0..3)
H = {"gizli": 256, "lstm": 128, "dropout": 0.3, "lr": 1e-3, "agirlik_azalmasi": 1e-2,
     "epoch": 40, "sabir": 8, "batch": 32}
ISTEM = "a surveillance camera frame showing {}"
ISTEM_AD = {"Abuse": "abuse", "Arrest": "a police arrest", "Arson": "arson, someone setting a fire",
            "Assault": "an assault", "Burglary": "a burglary", "Explosion": "an explosion",
            "Fighting": "people fighting", "Normal": "normal everyday activity",
            "RoadAccidents": "a road accident", "Robbery": "a robbery", "Shooting": "a shooting with a gun",
            "Shoplifting": "shoplifting in a store", "Stealing": "someone stealing", "Vandalism": "vandalism"}


# =========================================================================== veri
def liste_oku(kat, mod, rol):
    assert rol in ("train", "val"), "test bu betikte açılamaz"
    p = ortak.CIKTI / "veri" / f"{kat}_{mod}_{rol}.jsonl"
    return ortak.jsonl_oku(p), {"yol": str(p.relative_to(KOK)), "sha256": ortak.sha256_dosya(p)}


def kareleri_oku(ornek, artirim_donemi=None, bozulma=None):
    """8 kareyi BGR okur. artirim_donemi verilirse (yalnız train) kod/artirim.py uygulanır."""
    import cv2
    kareler = []
    for kr in ornek["kareler"]:
        img = cv2.imread(str(KOK / kr["dosya"]), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(kr["dosya"])
        if bozulma == "gri":
            img = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        elif bozulma == "bulanik":
            img = cv2.GaussianBlur(img, (0, 0), 1.5)
        kareler.append(img)
    if artirim_donemi is not None:
        import artirim
        kareler, _ = artirim.ornek_artir(kareler, ornek["ornek_id"], artirim_donemi)
    return [k[:, :, ::-1].copy() for k in kareler]          # RGB


# =========================================================================== ölçüm (numpy)
def olc(y, t):
    """y: gerçek sınıf adları, t: tahmin adları. degerlendir.olc ile aynı tanımlar (sınıflandırma kısmı)."""
    y, t = np.array(y), np.array(t)
    f1 = {}
    for s in SINIFLAR:
        tp = int(((t == s) & (y == s)).sum()); fp = int(((t == s) & (y != s)).sum()); fn = int(((t != s) & (y == s)).sum())
        f1[s] = 0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn)
    suc = y != "Normal"
    ikili_y, ikili_t = suc, t != "Normal"
    dengeli = np.mean([np.mean(ikili_t[ikili_y == v] == v) for v in (True, False) if (ikili_y == v).any()])
    kar = defaultdict(Counter)
    for a, b in zip(y, t):
        kar[a][b] += 1
    return {"ornek": int(len(y)),
            "makro_f1": round(float(np.mean([f1[s] for s in SINIFLAR if (y == s).any()])), 4),
            "dogruluk_14": round(float((y == t).mean()), 4),
            "dogruluk_13": round(float((y[suc] == t[suc]).mean()), 4) if suc.any() else None,
            "ikili_dengeli_dogruluk": round(float(dengeli), 4),
            "sinif_f1": {s: round(v, 4) for s, v in f1.items()},
            "karisiklik": {a: dict(b) for a, b in kar.items()}}


# =========================================================================== CLIP
class Clip:
    def __init__(self):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.float16 if self.dev == "cuda" else torch.float32
        self.model = CLIPModel.from_pretrained(CLIP_ADI).to(self.dev, self.dtype).eval()
        self.islemci = CLIPProcessor.from_pretrained(CLIP_ADI)
        self.surum = getattr(self.model.config, "_commit_hash", None)

    def goruntu(self, rgb_listesi, batch=256):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(rgb_listesi), batch):
                x = self.islemci(images=rgb_listesi[i:i + batch], return_tensors="pt")["pixel_values"]
                f = _tensor(self.model.get_image_features(pixel_values=x.to(self.dev, self.dtype)))
                out.append(self.torch.nn.functional.normalize(f.float(), dim=-1).cpu().numpy())
        return np.concatenate(out).astype(np.float16)

    def metin(self):
        with self.torch.no_grad():
            x = self.islemci(text=[ISTEM.format(ISTEM_AD[s]) for s in SINIFLAR], return_tensors="pt", padding=True)
            f = _tensor(self.model.get_text_features(**{k: v.to(self.dev) for k, v in x.items()}))
            return self.torch.nn.functional.normalize(f.float(), dim=-1).cpu().numpy()


def _tensor(f):
    """Yeni transformers sürümleri özellik yerine çıktı nesnesi döndürebilir."""
    if hasattr(f, "shape"):
        return f
    for ad in ("image_embeds", "text_embeds", "pooler_output"):
        if getattr(f, ad, None) is not None:
            return getattr(f, ad)
    raise TypeError(f"Beklenmeyen CLIP çıktısı: {type(f)}")


def ornek_ozellikleri(clip, ornekler, artirim_donemi=None, bozulma=None, onbellek=None):
    """(N, 8, D) özellik dizisi. Artırımsız/bozulmasız kareler dosya yoluna göre önbelleklenir."""
    sonuc, bekleyen, yerler = [None] * len(ornekler), [], []
    for i, o in enumerate(ornekler):
        anahtar = [kr["dosya"] for kr in o["kareler"]]
        if artirim_donemi is None and bozulma is None and onbellek is not None and all(a in onbellek for a in anahtar):
            sonuc[i] = np.stack([onbellek[a] for a in anahtar]); continue
        bekleyen += kareleri_oku(o, artirim_donemi, bozulma); yerler.append(i)
        if len(bekleyen) >= 1024:
            _bosalt(clip, bekleyen, yerler, ornekler, sonuc, onbellek, artirim_donemi, bozulma); bekleyen, yerler = [], []
    if bekleyen:
        _bosalt(clip, bekleyen, yerler, ornekler, sonuc, onbellek, artirim_donemi, bozulma)
    return np.stack(sonuc)


def _bosalt(clip, bekleyen, yerler, ornekler, sonuc, onbellek, artirim_donemi, bozulma):
    f = clip.goruntu(bekleyen)
    k = len(ornekler[yerler[0]]["kareler"])
    for j, i in enumerate(yerler):
        sonuc[i] = f[j * k:(j + 1) * k]
        if onbellek is not None and artirim_donemi is None and bozulma is None:
            for kr, v in zip(ornekler[i]["kareler"], sonuc[i]):
                onbellek[kr["dosya"]] = v


# =========================================================================== zaman başlığı
def basligi_kur(d):
    import torch
    nn = torch.nn

    class AttnBiLSTM(nn.Module):
        """kare özellikleri (B, 8, D) → izdüşüm → BiLSTM → dikkat havuzlama → 14 sınıf."""
        def __init__(self):
            super().__init__()
            self.izd = nn.Sequential(nn.Linear(d, H["gizli"]), nn.GELU(), nn.Dropout(H["dropout"]))
            self.lstm = nn.LSTM(H["gizli"], H["lstm"], batch_first=True, bidirectional=True)
            self.dikkat = nn.Linear(2 * H["lstm"], 1)
            self.cikis = nn.Sequential(nn.Dropout(H["dropout"]), nn.Linear(2 * H["lstm"], len(SINIFLAR)))

        def forward(self, x):
            h, _ = self.lstm(self.izd(x))
            a = torch.softmax(self.dikkat(h).squeeze(-1), dim=1)          # kare ağırlıkları
            return self.cikis((a.unsqueeze(-1) * h).sum(1)), a

    return AttnBiLSTM()


def egit_ve_sec(Xtr_surumler, ytr, Xva, yva, tohum, epoch):
    """Train'de eğit; her epoch val makro-F1 ölç; en iyisini sakla (seçim yalnız val)."""
    import torch
    ortak.tohum_ayarla(tohum)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = basligi_kur(Xva.shape[-1]).to(dev)
    sayi = np.bincount(ytr, minlength=len(SINIFLAR)).astype(float)
    agirlik = torch.tensor(sayi.sum() / (len(SINIFLAR) * np.maximum(sayi, 1)), dtype=torch.float32, device=dev)
    kayip_f = torch.nn.CrossEntropyLoss(weight=agirlik)      # sınıf dengesizliği (RoadAccidents 127 – Abuse 32)
    opt = torch.optim.AdamW(model.parameters(), lr=H["lr"], weight_decay=H["agirlik_azalmasi"])
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epoch)
    xva = torch.tensor(Xva, dtype=torch.float32, device=dev)
    rng = np.random.default_rng(tohum)
    en_iyi, durum, sabir, gunluk = -1.0, None, 0, []
    for e in range(epoch):
        model.train()
        X = torch.tensor(Xtr_surumler[e % len(Xtr_surumler)], dtype=torch.float32, device=dev)  # artırımlı sürüm
        Y = torch.tensor(ytr, device=dev)
        sira = rng.permutation(len(ytr))
        toplam = 0.0
        for i in range(0, len(sira), H["batch"]):
            b = sira[i:i + H["batch"]]
            logit, _ = model(X[b])
            kayip = kayip_f(logit, Y[b])
            opt.zero_grad(); kayip.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
            toplam += kayip.item() * len(b)
        sched.step()
        model.eval()
        with torch.no_grad():
            tahmin = model(xva)[0].argmax(1).cpu().numpy()
        f1 = olc([SINIFLAR[i] for i in yva], [SINIFLAR[i] for i in tahmin])["makro_f1"]
        gunluk.append({"epoch": e + 1, "train_kayip": round(toplam / len(ytr), 4), "val_makro_f1": f1})
        print(f"   epoch {e + 1:2d}: kayıp {toplam / len(ytr):.4f}  val makro-F1 {f1:.4f}", flush=True)
        if f1 > en_iyi:
            en_iyi, sabir = f1, 0
            durum = {k: v.detach().clone() for k, v in model.state_dict().items()}
            en_iyi_epoch = e + 1
        else:
            sabir += 1
            if sabir >= H["sabir"]:
                print("   erken durma (val makro-F1 iyileşmedi)")
                break
    model.load_state_dict(durum)
    model.eval()
    return model, en_iyi_epoch, gunluk


def tahmin_et(model, X):
    import torch
    dev = next(model.parameters()).device
    with torch.no_grad():
        logit, dikkat = model(torch.tensor(X, dtype=torch.float32, device=dev))
        olas = torch.softmax(logit, 1).cpu().numpy()
    return [SINIFLAR[i] for i in olas.argmax(1)], olas, dikkat.cpu().numpy()


# =========================================================================== bir kat
def kat_calistir(clip, kat, mod, deneme=False, onbellek=None):
    ad = f"{kat}_{mod}" + ("_deneme" if deneme else "")
    klasor = CIKTI / ad
    bas = time.time()
    train, tr_yol = liste_oku(kat, mod, "train")
    val, va_yol = liste_oku(kat, mod, "val")
    if deneme:
        r = np.random.default_rng(0)
        train = [train[i] for i in sorted(r.choice(len(train), 64, replace=False))]
    print(f"\n== {ad}: train {len(train)} örnek, val {len(val)} örnek")
    ytr = np.array([S2I[o["sinif"]] for o in train]); yva = np.array([S2I[o["sinif"]] for o in val])

    print("   özellikler: val (temiz, gri, bulanık)")
    Xva = ornek_ozellikleri(clip, val, onbellek=onbellek)
    Xva_gri = ornek_ozellikleri(clip, val, bozulma="gri")
    Xva_bul = ornek_ozellikleri(clip, val, bozulma="bulanik")
    n_art = 1 if deneme else ARTIRIM_SAYISI
    print(f"   özellikler: train ({n_art} artırımlı sürüm, yalnız train)")
    Xtr = [ornek_ozellikleri(clip, train, artirim_donemi=d) for d in range(n_art)]

    # Sıfır-atış CLIP (eğitimsiz): karelerin ortalama özelliği ile metin istemlerinin benzerliği
    T = clip.metin()
    sifir = [SINIFLAR[i] for i in (Xva.astype(np.float32).mean(1) @ T.T).argmax(1)]
    sifir_olcum = olc([o["sinif"] for o in val], sifir)

    tohum = ortak.turet_tohum(AYAR["tohum"], "clip_bilstm", kat, mod)
    model, en_iyi_epoch, gunluk = egit_ve_sec(Xtr, ytr, Xva, yva, tohum, 2 if deneme else H["epoch"])
    t_val, olas, dikkat = tahmin_et(model, Xva)
    val_olcum = olc([o["sinif"] for o in val], t_val)
    gri_olcum = olc([o["sinif"] for o in val], tahmin_et(model, Xva_gri)[0])
    bul_olcum = olc([o["sinif"] for o in val], tahmin_et(model, Xva_bul)[0])
    # train–val farkı: artırımsız train özellikleriyle (ezber göstergesi)
    Xtr_temiz = ornek_ozellikleri(clip, train, onbellek=onbellek)
    tr_olcum = olc([o["sinif"] for o in train], tahmin_et(model, Xtr_temiz)[0])

    import torch
    klasor.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), klasor / "baslik.pt")
    ortak.jsonl_yaz(klasor / "val_tahminler.jsonl",
                    [{"ornek_id": o["ornek_id"], "gercek": o["sinif"], "tahmin": t, "guven": round(float(p.max()), 4),
                      "kare_agirliklari": [round(float(x), 3) for x in d],
                      "kanit_kareleri": [{"dosya": kr["dosya"], "pts_sn": kr["pts_sn"], "sha256": kr["sha256"]}
                                         for kr in o["kareler"]]}
                     for o, t, p, d in zip(val, t_val, olas, dikkat)])
    ozet = {"model": "CLIP ViT-B/16 (dondurulmuş) + Attn-BiLSTM", "kat": kat, "mod": mod, "deneme": deneme,
            "en_iyi_epoch": en_iyi_epoch, "val": val_olcum, "val_gri": gri_olcum, "val_bulanik": bul_olcum,
            "sifir_atis_val": sifir_olcum, "train_temiz": {k: tr_olcum[k] for k in ("makro_f1", "dogruluk_14")},
            "train_val_farki": round(tr_olcum["makro_f1"] - val_olcum["makro_f1"], 4),
            "sure_sn": round(time.time() - bas)}
    with open(klasor / "olcum.json", "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)
    ortak.jsonl_yaz(klasor / "egitim_gunlugu.jsonl", gunluk)
    ortak.kosu_manifesti(klasor, model="clip_bilstm", clip_adi=CLIP_ADI, clip_surumu=clip.surum, hiperparametre=H,
                         artirim_surumu=n_art, istem=ISTEM, tohum=tohum, kat=kat, mod=mod, deneme=deneme,
                         veri={"train": tr_yol, "val": va_yol}, en_iyi_epoch=en_iyi_epoch,
                         val_makro_f1=val_olcum["makro_f1"], test_kullanildi=False,
                         betik_sha256=ortak.sha256_dosya(Path(__file__)))
    print(f"   SONUÇ {ad}: val makro-F1 {val_olcum['makro_f1']}, doğruluk(13) {val_olcum['dogruluk_13']}, "
          f"sıfır-atış makro-F1 {sifir_olcum['makro_f1']}, gri {gri_olcum['makro_f1']}, bulanık {bul_olcum['makro_f1']}, "
          f"train–val farkı {ozet['train_val_farki']}")
    return ozet


def ozetle(sonuclar):
    satir = []
    for mod in ("olay", "tam_video"):
        r = [s for s in sonuclar if s["mod"] == mod and not s["deneme"]]
        if not r:
            continue
        satir.append(f"\n{mod} ({len(r)} kat) — ortalama ± std")
        for ad, f in [("val makro-F1", lambda s: s["val"]["makro_f1"]),
                      ("val doğruluk (13 suç)", lambda s: s["val"]["dogruluk_13"]),
                      ("val doğruluk (14)", lambda s: s["val"]["dogruluk_14"]),
                      ("val ikili dengeli", lambda s: s["val"]["ikili_dengeli_dogruluk"]),
                      ("sıfır-atış makro-F1", lambda s: s["sifir_atis_val"]["makro_f1"]),
                      ("gri makro-F1", lambda s: s["val_gri"]["makro_f1"]),
                      ("bulanık makro-F1", lambda s: s["val_bulanik"]["makro_f1"]),
                      ("train–val farkı", lambda s: s["train_val_farki"])]:
            v = [f(s) for s in r]
            satir.append(f"  {ad:<24} {np.mean(v):.3f} ± {np.std(v):.3f}")
    metin = "\n".join(satir)
    print(metin)
    (CIKTI / "ozet.txt").write_text(metin + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kat", choices=ortak.KATLAR)
    ap.add_argument("--mod", choices=["olay", "tam_video"], default="olay")
    ap.add_argument("--hepsi", action="store_true")
    ap.add_argument("--deneme", action="store_true", help="duman testi: 64 train örneği, 2 epoch")
    ap.add_argument("--paket-denetimsiz", action="store_true", help="(yalnız yerel) Colab paket denetimini atla")
    a = ap.parse_args()
    if not a.hepsi and not a.kat:
        raise SystemExit("--kat ya da --hepsi ver")
    if not a.paket_denetimsiz:
        import colab_paket
        colab_paket.on_kosul(tam=not a.deneme)
    clip = Clip()
    print(f"CLIP: {CLIP_ADI} (commit {clip.surum}), cihaz {clip.dev}")
    onbellek = {}
    isler = [(k, m) for m in ("olay", "tam_video") for k in ortak.KATLAR] if a.hepsi else [(a.kat, a.mod)]
    sonuclar = [kat_calistir(clip, k, m, a.deneme, onbellek) for k, m in isler]
    if a.hepsi:
        ozetle(sonuclar)


if __name__ == "__main__":
    main()
