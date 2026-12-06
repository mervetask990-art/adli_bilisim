# -*- coding: utf-8 -*-
"""
EĞİTİM — Qwen3-VL-2B'yi QLoRA ile bir kat için ince ayarlar (öneri formu H2; [10], [11]).

Akış (her adımın yanında hangi kurala hizmet ettiği yazılı):
  1. Ön koşullar: 3 sızıntı testi geçmeli                        (sızıntı)
  2. Veri: yalnız bu katın train + val listesi okunur            (test kapalı)
  3. Model: 4-bit taban + YENİ LoRA (her kat sıfırdan)           (katlar arası sızıntı yok)
  4. Her epoch:
       train örnekleri tohumlu karıştırılır
       her örneğe artırım (siyah-beyaz / bulanık / JPEG)         (görüntü yanlılığı, yalnız train)
       kayıp yalnız CEVAP kısmından hesaplanır
     epoch sonunda val'de üretim + ölçüm → en iyi makro-F1 saklanır (ayar val ile seçilir)
  5. Erken durma: val makro-F1 'sabır' kadar epoch iyileşmezse dur
  6. En iyi adaptörle train alt kümesinde ölçüm → train–val makro-F1 farkı (ezber göstergesi)
  7. Koşu manifesti: veri/ayar/kod SHA-256, sürümler, GPU, sonuçlar

Kullanım:
  python kod/egitim/egit.py --kat kat1 --mod olay                 # ana model
  python kod/egitim/egit.py --kat kat1 --mod tam_video            # baseline (tam video)
  python kod/egitim/egit.py --kat kat1 --mod olay --normal-havuzu resmi   # ablasyon: 50 Normal
  python kod/egitim/egit.py --kat kat1 --mod olay --deneme 16     # duman testi: 16 örnek, 1 epoch
"""
import argparse
import json
import math
import random
import shutil
import time

import ortak
from ortak import KOK

AYAR = ortak.ayarlari_oku()


def train_alt_kumesi(train, n, tohum):
    """Train–val farkı için sınıf dengeli train alt kümesi (val ile aynı büyüklük, artırımsız)."""
    rng = random.Random(tohum)
    sinif = {}
    for o in train:
        sinif.setdefault(o["sinif"], []).append(o)
    kisi = max(1, n // len(sinif))
    secilen = []
    for s in sorted(sinif):
        secilen += rng.sample(sinif[s], min(kisi, len(sinif[s])))
    return secilen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kat", required=True, choices=ortak.KATLAR)
    ap.add_argument("--mod", default="olay", choices=["olay", "tam_video"])
    ap.add_argument("--normal-havuzu", default="tumu", choices=["tumu", "resmi"])
    ap.add_argument("--deneme", type=int, help="duman testi: yalnız N train + N val örneği, 1 epoch")
    ap.add_argument("--on-kosulsuz", action="store_true", help="(yalnız duman testi) sızıntı testlerini atla")
    a = ap.parse_args()

    import numpy as np
    import torch
    from PIL import Image
    from transformers import get_linear_schedule_with_warmup
    import artirim                     # kod/artirim.py (yalnız train)
    import veri_kumesi
    from degerlendir import calistir, girdileri_kur, goruntuleri_yukle, kaydet, model_yukle, olc
    from hedef import hedef_metin

    e = AYAR["egitim"]
    ek = "" if a.normal_havuzu == "tumu" else f"_normal-{a.normal_havuzu}"
    ad = f"{a.kat}_{a.mod}{ek}" + ("_deneme" if a.deneme else "")
    klasor = ortak.CIKTI / "modeller" / ad
    if (klasor / "kosu_manifesti.json").exists() and not a.deneme:
        raise SystemExit(f"{klasor} zaten var. Yeniden eğitmek için klasörü elle taşı (eski sonuç silinmesin).")

    # ---- 1. Ön koşullar ------------------------------------------------------------------
    print("1) Ön koşullar")
    if not (a.deneme and a.on_kosulsuz):
        ortak.on_kosullar()
    if not torch.cuda.is_available():
        raise SystemExit("CUDA'lı GPU bulunamadı. (PyTorch'un GPU sürümü kurulu olmalı.)")

    # ---- 2. Veri -------------------------------------------------------------------------
    print("2) Veri listeleri (yalnız train + val)")
    kaynak = veri_kumesi.kaynaklari_yukle()
    yollar, veri_ozeti = veri_kumesi.yaz(a.kat, a.mod, kaynak, a.normal_havuzu)   # yeniden üret + denetle
    train = ortak.jsonl_oku(KOK / yollar["train"]["yol"])
    val = ortak.jsonl_oku(KOK / yollar["val"]["yol"])
    if a.deneme:
        rng = random.Random(0)
        train, val = rng.sample(train, a.deneme), rng.sample(val, min(a.deneme, len(val)))
    print(f"   train {len(train)} örnek, val {len(val)} örnek")

    # ---- 3. Model (her kat SIFIRDAN) -------------------------------------------------------
    print("3) Model yükleniyor:", AYAR["model_adi"])
    ana_tohum = ortak.turet_tohum(AYAR["tohum"], a.kat, a.mod)
    ortak.tohum_ayarla(ana_tohum)
    model, islemci, dtype = model_yukle(egitim_icin=True)
    model.print_trainable_parameters()
    egitilebilir = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(egitilebilir, lr=e["ogrenme_orani"], weight_decay=e["agirlik_azalmasi"])
    epoch_sayisi = 1 if a.deneme else e["epoch"]
    adim_sayisi = math.ceil(len(train) / e["gradyan_biriktirme"]) * epoch_sayisi
    zamanlayici = get_linear_schedule_with_warmup(opt, int(adim_sayisi * e["isinma_orani"]), adim_sayisi)

    # ---- 4. Eğitim döngüsü ---------------------------------------------------------------
    gunluk = []                  # her kayıt adımının kaybı (egitim_gunlugu.jsonl)
    en_iyi = {"makro_f1": -1.0, "epoch": None}
    sabir = 0
    atlanan_uzun = 0
    bas_zaman = time.time()
    for epoch in range(epoch_sayisi):
        print(f"4) Epoch {epoch + 1}/{epoch_sayisi}")
        model.train()
        sira = list(train)
        random.Random(ortak.turet_tohum(ana_tohum, "epoch", epoch)).shuffle(sira)  # tohumlu karıştırma
        opt.zero_grad(set_to_none=True)
        toplam_kayip, sayac, adim = 0.0, 0, 0
        for i, o in enumerate(sira, 1):
            goruntuler = goruntuleri_yukle(o)
            # ARTIRIM: yalnız train; aynı örneğin 8 karesine aynı işlem (tohum = örnek kimliği + epoch)
            bgr = [np.array(g)[:, :, ::-1] for g in goruntuler]
            bgr, _ = artirim.ornek_artir(bgr, o["ornek_id"], epoch)
            goruntuler = [Image.fromarray(np.ascontiguousarray(b[:, :, ::-1])) for b in bgr]

            girdi = girdileri_kur(islemci, o, goruntuler, hedef_metin(o))
            if girdi["input_ids"].shape[1] > e["en_fazla_token"]:
                atlanan_uzun += 1          # sınırı aşan örnek kırpılmaz (cevap yarım kalırdı), atlanır
                continue
            girdi = girdi.to(model.device)
            with torch.autocast("cuda", dtype=dtype):
                kayip = model(**girdi).loss / e["gradyan_biriktirme"]
            kayip.backward()
            toplam_kayip += kayip.item() * e["gradyan_biriktirme"]
            sayac += 1
            if i % e["gradyan_biriktirme"] == 0 or i == len(sira):
                torch.nn.utils.clip_grad_norm_(egitilebilir, e["gradyan_kirpma"])
                opt.step(); zamanlayici.step(); opt.zero_grad(set_to_none=True)
                adim += 1
                if adim % e["kayit_her_adim"] == 0 or i == len(sira):
                    k = {"epoch": epoch + 1, "adim": adim, "ornek": i, "kayip": round(toplam_kayip / max(sayac, 1), 4),
                         "ogrenme_orani": zamanlayici.get_last_lr()[0], "sure_sn": round(time.time() - bas_zaman)}
                    gunluk.append(k)
                    print(f"   adım {adim}: kayıp {k['kayip']}  ({i}/{len(sira)})", flush=True)
                    toplam_kayip, sayac = 0.0, 0

        # ---- epoch sonu: val ölçümü (ayar seçimi YALNIZ val ile) -----------------------
        print("   val ölçümü...")
        model.eval()
        uca = json.load(open(KOK / "veri/uca_temiz.json", encoding="utf-8"))
        val_kayit = calistir(model, islemci, val, ilerleme=False)
        val_olcum = olc(val_kayit, uca)
        print(f"   val makro-F1 {val_olcum['makro_f1']}, geçerli JSON {val_olcum['gecerli_json_orani']}")
        (klasor / f"epoch{epoch + 1}").mkdir(parents=True, exist_ok=True)
        kaydet(val_kayit, val_olcum, klasor / f"epoch{epoch + 1}", "val")
        if val_olcum["makro_f1"] > en_iyi["makro_f1"]:
            en_iyi = {"makro_f1": val_olcum["makro_f1"], "epoch": epoch + 1, "val": val_olcum}
            if (klasor / "en_iyi").exists():
                shutil.rmtree(klasor / "en_iyi")          # yalnız kendi ürettiğimiz adaptör klasörü
            model.save_pretrained(klasor / "en_iyi")
            sabir = 0
        else:
            sabir += 1
            if sabir >= e["erken_durma_sabri"]:
                print("   erken durma: val makro-F1 iyileşmedi")
                break

    # ---- 6. Train–val farkı (ezber göstergesi) ---------------------------------------------
    # Not: 'olay' modunda train örnekleri klip, val örnekleri tam video; fark ezberin yanında bu
    # dağılım farkını da içerir. Raporda iki mod (olay / tam_video) yan yana verilir.
    print("6) Train–val makro-F1 farkı")
    from peft import set_peft_model_state_dict
    from safetensors.torch import load_file
    set_peft_model_state_dict(model, load_file(str(klasor / "en_iyi" / "adapter_model.safetensors")))
    model.eval()
    alt = train_alt_kumesi(train, min(e["train_fark_ornek_sayisi"], len(train)), ana_tohum)
    tr_kayit = calistir(model, islemci, alt, ilerleme=False)
    tr_olcum = olc(tr_kayit, json.load(open(KOK / "veri/uca_temiz.json", encoding="utf-8")))
    kaydet(tr_kayit, tr_olcum, klasor, "train_alt")
    fark = round(tr_olcum["makro_f1"] - en_iyi["makro_f1"], 4)
    print(f"   train {tr_olcum['makro_f1']} − val {en_iyi['makro_f1']} = {fark}")

    # ---- 7. Koşu manifesti ---------------------------------------------------------------
    ortak.jsonl_yaz(klasor / "egitim_gunlugu.jsonl", gunluk)
    shutil.copy(ortak.EGITIM_KOD / "ayarlar.json", klasor / "ayarlar.json")
    ortak.kosu_manifesti(klasor, kat=a.kat, mod=a.mod, normal_havuzu=a.normal_havuzu, deneme=a.deneme,
                         tohum=ana_tohum, hesap_turu=str(dtype), veri=yollar, veri_ozeti=veri_ozeti,
                         en_iyi_epoch=en_iyi["epoch"], val_makro_f1=en_iyi["makro_f1"],
                         train_alt_makro_f1=tr_olcum["makro_f1"], train_val_farki=fark,
                         token_siniri_asan_atlanan=atlanan_uzun, sure_sn=round(time.time() - bas_zaman),
                         uca_zamani_kullanildi=(a.mod == "olay"))
    print(f"Bitti → {klasor.relative_to(KOK)}  (en iyi epoch {en_iyi['epoch']}, val makro-F1 {en_iyi['makro_f1']})")


if __name__ == "__main__":
    main()
