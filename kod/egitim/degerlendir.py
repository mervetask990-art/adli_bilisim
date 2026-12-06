# -*- coding: utf-8 -*-
"""
DEĞERLENDİRME — modeli bir örnek kümesinde çalıştırır ve öneri formundaki H2 ölçütlerini hesaplar.

Ölçütler (form 3.2, H2):
  gecerli_json_orani   şemaya uyan cevap oranı                          hedef ≥ 0,95
  makro_f1             14 sınıf (13 suç + Normal) makro-F1             hedef ≥ 0,25
  dogruluk_13          yalnız suç videolarında doğru sınıf oranı       hedef > 0,284 [Sultani 2018]
  atif_dogrulugu (Z)   atıf yapılan kare, gözleme en çok benzeyen UCA olayının aralığında (±1 sn) mı?
                       hedef: sıfır-atışa göre ≥ +5 puan
  kapsama (O)          karelerde görünen UCA olaylarının gözlemle karşılanma oranı
Ek: ikili (Normal/suç) dengeli doğruluk, sınıf bazında F1, karışıklık matrisi, geçersizlik nedenleri.

Kullanım (yalnız val ya da train; TEST İÇİN test_son.py):
  python kod/egitim/degerlendir.py --kat kat1 --mod olay --adaptor egitim/modeller/kat1_olay/en_iyi
  python kod/egitim/degerlendir.py --kat kat1 --mod olay --sifir-atis          # ince ayarsız model
  python kod/egitim/degerlendir.py --kat kat1 --mod olay --adaptor ... --bozulma gri   # sağlamlık
  python kod/egitim/degerlendir.py --ozet                                       # 4 katın ortalaması ± std
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

import ortak
from hedef import ayristir, istem_mesaji, kanit_bagla
from ortak import KOK

AYAR = ortak.ayarlari_oku()
SINIFLAR = AYAR["siniflar"]
SONUC = ortak.CIKTI / "sonuclar"


# =========================================================================== görüntü
def goruntuleri_yukle(ornek, bozulma=None):
    """Örneğin 8 karesini diskten (salt okunur PNG) okur, PIL RGB olarak döndürür.
    bozulma: None | 'gri' | 'bulanik' — yalnız sağlamlık ölçümü için (val'de)."""
    import cv2
    from PIL import Image
    sonuc = []
    for kr in ornek["kareler"]:
        img = cv2.imread(str(KOK / kr["dosya"]), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(kr["dosya"])
        if bozulma == "gri":
            img = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        elif bozulma == "bulanik":
            img = cv2.GaussianBlur(img, (0, 0), 1.5)
        sonuc.append(Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)))
    return sonuc


# =========================================================================== model
def model_yukle(adaptor=None, egitim_icin=False):
    """
    Qwen3-VL-2B'yi 4-bit (QLoRA, form [11]) yükler. adaptor verilirse LoRA ağırlıkları eklenir.
    egitim_icin=True ise yeni, eğitilebilir LoRA katmanları kurulur (egit.py kullanır).
    """
    import torch
    from transformers import AutoProcessor, BitsAndBytesConfig, Qwen3VLForConditionalGeneration
    q = AYAR["qlora"]
    # T4 gibi eski GPU'lar bfloat16 desteklemez → float16'ya düşülür (sonuç manifeste yazılır)
    dtype = torch.bfloat16 if (q["hesap_turu"] == "bfloat16" and torch.cuda.is_bf16_supported()) else torch.float16
    nicem = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type=q["nicem_turu"],
                               bnb_4bit_use_double_quant=q["cift_niceleme"], bnb_4bit_compute_dtype=dtype)
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        AYAR["model_adi"], revision=AYAR.get("model_surumu"), quantization_config=nicem,
        device_map={"": 0}, dtype=dtype, attn_implementation="sdpa")
    islemci = AutoProcessor.from_pretrained(AYAR["model_adi"], revision=AYAR.get("model_surumu"))
    goruntu_sinirini_ayarla(islemci)
    if egitim_icin:
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
        # LoRA yalnız DİL modeline eklenir; görüntü kodlayıcı dondurulmuş kalır (bellek ve kararlılık)
        hedef = r".*language_model.*\.(" + "|".join(q["hedef_moduller"]) + r")$"
        model = get_peft_model(model, LoraConfig(r=q["r"], lora_alpha=q["alfa"], lora_dropout=q["dropout"],
                                                 target_modules=hedef, task_type="CAUSAL_LM"))
    elif adaptor:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(adaptor))
    model.eval() if not egitim_icin else model.train()
    return model, islemci, dtype


def goruntu_sinirini_ayarla(islemci):
    """Kareler 320×240; işlemci onları büyütmesin/küçültmesin (görüntü başına ~75 token).
    transformers sürümlerinde ad farklı olabildiği için ikisi de denenir."""
    ip = islemci.image_processor
    azami = AYAR["goruntu_piksel_en_fazla"]
    if hasattr(ip, "max_pixels"):
        ip.max_pixels = azami
    if isinstance(getattr(ip, "size", None), dict) and "longest_edge" in ip.size:
        ip.size = {**ip.size, "longest_edge": azami}


def girdileri_kur(islemci, ornek, goruntuler, hedef_metni=None):
    """
    Modelin girdisini hazırlar.
    hedef_metni None → üretim için (yalnız istem).
    hedef_metni verilirse → eğitim için: istem + cevap; 'labels' içinde istem kısmı -100 yapılır
    (model yalnız CEVABI öğrenir, istemi ezberlemeye çalışmaz).
    """
    mesaj = istem_mesaji(ornek, SINIFLAR, goruntuler)
    istem = islemci.apply_chat_template(mesaj, tokenize=False, add_generation_prompt=True)
    if hedef_metni is None:
        return islemci(text=[istem], images=goruntuler, return_tensors="pt")
    tam = istem + hedef_metni + "<|im_end|>\n"
    girdi = islemci(text=[tam], images=goruntuler, return_tensors="pt")
    istem_uzunlugu = islemci(text=[istem], images=goruntuler, return_tensors="pt")["input_ids"].shape[1]
    etiket = girdi["input_ids"].clone()
    etiket[:, :istem_uzunlugu] = -100
    girdi["labels"] = etiket
    return girdi


def uret(model, islemci, ornek, goruntuler):
    """
    Açgözlü (deterministik) üretim. Dönen: (ham metin, olay türü güveni).
    Güven = olay türü değerini oluşturan token'ların olasılıklarının çarpımı. Ham bir güvendir;
    kalibrasyon (ECE) H4'te val kümesinde yapılır.
    """
    import torch
    girdi = girdileri_kur(islemci, ornek, goruntuler).to(model.device)
    with torch.no_grad():
        cikti = model.generate(**girdi, max_new_tokens=AYAR["uretim"]["en_fazla_yeni_token"], do_sample=False,
                               output_scores=True, return_dict_in_generate=True)
    yeni = cikti.sequences[0, girdi["input_ids"].shape[1]:]
    metin = islemci.tokenizer.decode(yeni, skip_special_tokens=True)
    olas = [torch.softmax(s[0].float(), -1)[t].item() for s, t in zip(cikti.scores, yeni)]
    return metin, olay_turu_guveni(islemci.tokenizer, yeni.tolist(), olas, metin)


def olay_turu_guveni(tokenizer, idler, olas, metin):
    """'"event_type": "X"' içindeki X'i oluşturan token'ları bulur, olasılıklarını çarpar."""
    m = re.search(r'"event_type"\s*:\s*"([^"]*)"', metin)
    if not m:
        return None
    bas, son = m.span(1)
    guven, konum = 1.0, 0
    for t, p in zip(idler, olas):
        parca = tokenizer.decode([t], skip_special_tokens=True)
        if konum < son and konum + len(parca) > bas:
            guven *= p
        konum += len(parca)
    return round(guven, 6)


# =========================================================================== ölçüm
DURAK = set("a an the and or of to in on at by with from for is are was were be been his her their its "
            "this that then there into out up down over after before while who which as it he she they "
            "them him one two".split())


def kelimeler(metin):
    return {w for w in re.findall(r"[a-z]+", metin.lower()) if len(w) > 2 and w not in DURAK}


def benzerlik(a, b):
    """Jaccard benzerliği (içerik kelimeleri). Basit ve deterministik; H4 doğrulayıcı bunu iyileştirir."""
    ka, kb = kelimeler(a), kelimeler(b)
    return len(ka & kb) / len(ka | kb) if ka and kb else 0.0


def olc(kayitlar, uca):
    """
    kayitlar: [{"ornek": ..., "cevap": sözlük ya da None, "hata": ..., "guven": ...}]
    uca: veri/uca_temiz.json (yalnız ÖLÇÜM için; modelin girdisine girmez)
    """
    tol = AYAR["olcum"]["atif_tolerans_sn"]
    esik = AYAR["olcum"]["benzerlik_esigi"]
    y, t, hatalar = [], [], Counter()
    atif_dogru = atif_toplam = eslesmeyen_gozlem = gozlem_toplam = 0
    kapsanan = gorunen = 0
    for k in kayitlar:
        o, c = k["ornek"], k["cevap"]
        y.append(o["sinif"])
        t.append(c["event_type"] if c else "GECERSIZ")
        if not c:
            hatalar[k["hata"]] += 1
        # --- atıf (Z) ve kapsama (O): videonun UCA cümleleri ölçüt olarak kullanılır
        u = uca.get(o["video_id"])
        if not u or not u.get("zaman_guvenilir"):
            continue
        cumleler = u["cumleler"]
        pts = [kr["pts_sn"] for kr in o["kareler"]]
        gozlemler = c["observations"] if c else []
        eslesen_cumleler = set()
        for g in gozlemler:
            gozlem_toplam += 1
            puan = [(benzerlik(g["text"], cu["cumle"]), i) for i, cu in enumerate(cumleler)]
            enb, i = max(puan) if puan else (0.0, -1)
            if enb < esik:
                eslesmeyen_gozlem += 1  # hiçbir UCA olayına benzemeyen gözlem (desteklenmeyen olabilir)
                continue
            eslesen_cumleler.add(i)
            cu = cumleler[i]
            for kare in g["frames"]:
                atif_toplam += 1
                atif_dogru += cu["bas_sn"] - tol <= pts[kare - 1] <= cu["bit_sn"] + tol
        for i, cu in enumerate(cumleler):
            if any(cu["bas_sn"] <= p <= cu["bit_sn"] for p in pts):  # karelerde görünebilen olay
                gorunen += 1
                kapsanan += i in eslesen_cumleler
    y, t = np.array(y), np.array(t)
    f1 = {}
    for s in SINIFLAR:
        tp = int(((t == s) & (y == s)).sum()); fp = int(((t == s) & (y != s)).sum()); fn = int(((t != s) & (y == s)).sum())
        f1[s] = 0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn)
    suc = y != "Normal"
    ikili_y, ikili_t = (y != "Normal"), np.isin(t, [s for s in SINIFLAR if s != "Normal"])
    dengeli = np.mean([np.mean(ikili_t[ikili_y == v] == v) for v in (True, False) if (ikili_y == v).any()])
    karisiklik = defaultdict(Counter)
    for a, b in zip(y, t):
        karisiklik[a][b] += 1
    n = len(kayitlar)
    return {
        "ornek": n,
        "gecerli_json_orani": round(1 - sum(hatalar.values()) / n, 4) if n else None,
        "gecersizlik_nedenleri": dict(hatalar),
        "makro_f1": round(float(np.mean([f1[s] for s in SINIFLAR if (y == s).any()])), 4),
        "dogruluk_14": round(float((y == t).mean()), 4),
        "dogruluk_13": round(float((y[suc] == t[suc]).mean()), 4) if suc.any() else None,
        "ikili_dengeli_dogruluk": round(float(dengeli), 4),
        "atif_dogrulugu_Z": round(atif_dogru / atif_toplam, 4) if atif_toplam else None,
        "eslesmeyen_gozlem_orani": round(eslesmeyen_gozlem / gozlem_toplam, 4) if gozlem_toplam else None,
        "kapsama_O": round(kapsanan / gorunen, 4) if gorunen else None,
        "sinif_f1": {s: round(v, 4) for s, v in f1.items()},
        "karisiklik": {a: dict(b) for a, b in karisiklik.items()},
    }


def calistir(model, islemci, ornekler, bozulma=None, ilerleme=True):
    """Her örnek için üretim + ayrıştırma + kanıt bağlama. Ham metin de saklanır (denetim için)."""
    kayitlar = []
    for i, o in enumerate(ornekler, 1):
        metin, guven = uret(model, islemci, o, goruntuleri_yukle(o, bozulma))
        cevap, hata = ayristir(metin, SINIFLAR, AYAR["kare_sayisi"])
        kayitlar.append({"ornek": o, "ham_metin": metin, "cevap": cevap, "hata": hata, "guven": guven,
                         "kanitli_ifadeler": kanit_bagla(cevap, o, guven) if cevap else None})
        if ilerleme and (i % 10 == 0 or i == len(ornekler)):
            print(f"    {i}/{len(ornekler)}", flush=True)
    return kayitlar


def kaydet(kayitlar, olcum, klasor, ad):
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    ortak.jsonl_yaz(klasor / f"{ad}_tahminler.jsonl",
                    [{"ornek_id": k["ornek"]["ornek_id"], "gercek": k["ornek"]["sinif"], "ham_metin": k["ham_metin"],
                      "hata": k["hata"], "guven": k["guven"], "kanitli_ifadeler": k["kanitli_ifadeler"]} for k in kayitlar])
    with open(klasor / f"{ad}_olcum.json", "w", encoding="utf-8") as f:
        json.dump({"zaman": ortak.zaman(), **olcum}, f, ensure_ascii=False, indent=2)


def ozet():
    """Val sonuçlarını 4 kat üzerinden ortalar (ana ölçüt: makro-F1 ortalaması ± std)."""
    satirlar = defaultdict(dict)
    for p in sorted(SONUC.glob("kat*_val*_olcum.json")):
        kat, ad = p.name.split("_", 1)
        satirlar[ad.replace("_olcum.json", "")][kat] = json.load(open(p, encoding="utf-8"))
    alanlar = ["makro_f1", "dogruluk_13", "gecerli_json_orani", "atif_dogrulugu_Z", "kapsama_O", "ikili_dengeli_dogruluk"]
    for ad, katlar in satirlar.items():
        print(f"\n{ad}  ({len(katlar)} kat)")
        for a in alanlar:
            v = [d[a] for d in katlar.values() if d.get(a) is not None]
            if v:
                print(f"  {a:<24} {np.mean(v):.3f} ± {np.std(v):.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kat", choices=ortak.KATLAR)
    ap.add_argument("--mod", choices=["olay", "tam_video"], default="olay")
    ap.add_argument("--kume", choices=["val", "train"], default="val")
    ap.add_argument("--adaptor", help="LoRA klasörü (egitim/modeller/<kat>_<mod>/en_iyi)")
    ap.add_argument("--sifir-atis", action="store_true", help="ince ayarsız model (karşılaştırma için)")
    ap.add_argument("--bozulma", choices=["gri", "bulanik"])
    ap.add_argument("--en-fazla", type=int, help="yalnız ilk N örnek (hızlı deneme)")
    ap.add_argument("--ozet", action="store_true")
    a = ap.parse_args()
    if a.ozet:
        ozet(); return
    if not a.adaptor and not a.sifir_atis:
        raise SystemExit("--adaptor ya da --sifir-atis vermelisin")
    # Test kümesi bu betikle açılamaz: yalnız val ya da train dosyası okunur.
    ornekler = ortak.jsonl_oku(ortak.CIKTI / "veri" / f"{a.kat}_{a.mod}_{a.kume}.jsonl")
    if a.en_fazla:
        ornekler = ornekler[:a.en_fazla]
    model, islemci, _ = model_yukle(None if a.sifir_atis else a.adaptor)
    kayitlar = calistir(model, islemci, ornekler, a.bozulma)
    uca = json.load(open(KOK / "veri/uca_temiz.json", encoding="utf-8"))
    olcum = olc(kayitlar, uca)
    ad = f"{a.kat}_{a.kume}_{a.mod}_{'sifir_atis' if a.sifir_atis else 'ince_ayar'}" + (f"_{a.bozulma}" if a.bozulma else "")
    kaydet(kayitlar, olcum, SONUC, ad)
    print(json.dumps({k: v for k, v in olcum.items() if k not in ("karisiklik", "sinif_f1")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
