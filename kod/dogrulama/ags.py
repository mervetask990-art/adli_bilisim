# -*- coding: utf-8 -*-
"""
ADLİ GÜVENİLİRLİK SKORU (AGS) — öneri formu 4.2

    AGS = 0,4·(1 − H) + 0,3·Z + 0,3·O
      H : desteklenmeyen ifade oranı  (çekimser ifadeler H'ye GİRMEZ)
      Z : atfın doğru olay aralığına (±1 sn) düşme oranı   (degerlendir.olc → atif_dogrulugu_Z)
      O : kapsanan UCA olayı oranı                          (degerlendir.olc → kapsama_O)
    "Çekimser ifadeler H'ye girmez, aşırı çekimserlik O'yu düşürür."
FActScore [23] gibi ifade (atomik olgu) düzeyinde hesaplanır.

H4 ölçütleri de burada:
  * Halüsinasyonda H2'ye göre ≥ %15 düşüş  → halusinasyon_dususu(H_h2, H_h4) ≥ 0,15 (göreli düşüş)
  * AGS artışı (yanıtlama ≥ %80)          → ags_karsilastir()
  * Doğrulayıcı–insan κ ≥ 0,41 [15], [16]  → cohen_kappa(), landis_koch()

H'nin ifade etiketleri iki kaynaktan gelir:
  * insan   : elle etiketlenmiş ~150 ifadelik doğrulama kümesi (form 3.3) → asıl ölçüt
  * dogrulayici : Qwen3-VL-8B + YOLO11 kararları (H4) → κ ile insana karşı sınanır
Etiketler: "destekleniyor" | "desteklenmiyor" | "cekimser"

Kullanım:  python kod/dogrulama/ags.py --oz-sinama
"""
import argparse
import sys
from collections import Counter

for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(encoding="utf-8")
    except Exception:
        pass

ETIKETLER = ("destekleniyor", "desteklenmiyor", "cekimser")
AGIRLIK = {"H": 0.4, "Z": 0.3, "O": 0.3}   # formdaki sabit ağırlıklar; sonuca göre DEĞİŞTİRİLMEZ


def h_orani(etiketler):
    """
    H = desteklenmeyen / (destekleniyor + desteklenmiyor). Çekimser ifadeler paydaya girmez.
    Hiç yanıtlanmış ifade yoksa None (tanımsız) döner — 0 kabul edilmez, yoksa her şeye çekimser
    kalan sistem mükemmel görünürdü.
    """
    c = Counter(etiketler)
    bilinmeyen = set(c) - set(ETIKETLER)
    if bilinmeyen:
        raise ValueError(f"bilinmeyen etiket: {bilinmeyen}")
    payda = c["destekleniyor"] + c["desteklenmiyor"]
    return None if payda == 0 else c["desteklenmiyor"] / payda


def yanitlama_orani(etiketler):
    """Çekimser kalınmayan ifade oranı (form: yanıtlama ≥ %80)."""
    n = len(etiketler)
    return None if n == 0 else sum(e != "cekimser" for e in etiketler) / n


def ags(H, Z, O):
    """AGS = 0,4·(1−H) + 0,3·Z + 0,3·O. Bileşenlerden biri tanımsızsa AGS de tanımsızdır."""
    if H is None or Z is None or O is None:
        return None
    for ad, v in (("H", H), ("Z", Z), ("O", O)):
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"{ad} [0,1] dışında: {v}")
    return AGIRLIK["H"] * (1 - H) + AGIRLIK["Z"] * Z + AGIRLIK["O"] * O


def ags_olcumden(olcum, etiketler):
    """degerlendir.olc() çıktısı (Z, O) + ifade etiketleri (H) → AGS sözlüğü."""
    H = h_orani(etiketler)
    Z, O = olcum.get("atif_dogrulugu_Z"), olcum.get("kapsama_O")
    a = ags(H, Z, O)
    return {"H": None if H is None else round(H, 4), "Z": Z, "O": O,
            "yanitlama": None if not etiketler else round(yanitlama_orani(etiketler), 4),
            "AGS": None if a is None else round(a, 4), "ifade": len(etiketler)}


def halusinasyon_dususu(H_once, H_sonra):
    """Göreli düşüş: (H_H2 − H_H4) / H_H2. Form ölçütü ≥ 0,15."""
    if H_once is None or H_sonra is None or H_once == 0:
        return None
    return (H_once - H_sonra) / H_once


def ags_karsilastir(h2, h4, en_az_yanitlama=0.80):
    """
    H2 (doğrulayıcısız) ile H4 (doğrulayıcılı) sonuçlarını formdaki ölçütlere göre karşılaştırır.
    h2, h4: ags_olcumden() çıktıları.
    """
    dusus = halusinasyon_dususu(h2["H"], h4["H"])
    return {
        "halusinasyon_dususu": None if dusus is None else round(dusus, 4),
        "halusinasyon_olcutu_gecti": dusus is not None and dusus >= 0.15,
        "ags_artisi": None if h2["AGS"] is None or h4["AGS"] is None else round(h4["AGS"] - h2["AGS"], 4),
        "ags_olcutu_gecti": (h2["AGS"] is not None and h4["AGS"] is not None and h4["AGS"] > h2["AGS"]
                             and h4["yanitlama"] is not None and h4["yanitlama"] >= en_az_yanitlama),
        "yanitlama_h4": h4["yanitlama"],
    }


# ------------------------------------------------------------------ uyum (κ)
def cohen_kappa(a, b):
    """Cohen [15] κ = (p_o − p_e) / (1 − p_e). a, b aynı ifadelerin iki değerlendiriciden etiketleri."""
    if len(a) != len(b) or not a:
        raise ValueError("iki etiket listesi aynı uzunlukta ve boş olmamalı")
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1:
        return 1.0 if po == 1 else 0.0
    return (po - pe) / (1 - pe)


def landis_koch(k):
    """Landis & Koch [16] yorum ölçeği. Form ölçütü κ ≥ 0,41 (orta ve üstü)."""
    if k < 0:
        return "zayıf (şanstan kötü)"
    for ust, ad in ((0.20, "hafif"), (0.40, "makul"), (0.60, "orta"), (0.80, "önemli")):
        if k <= ust:
            return ad
    return "neredeyse tam"


# ------------------------------------------------------------------ öz sınama
def oz_sinama():
    n = 0
    # AGS bilinen değer: 0,4·0,9 + 0,3·0,5 + 0,3·0,6 = 0,69
    assert abs(ags(0.1, 0.5, 0.6) - 0.69) < 1e-12; n += 1
    assert ags(0.0, 1.0, 1.0) == 1.0 and ags(1.0, 0.0, 0.0) == 0.0; n += 1
    # H: çekimser paydaya girmez
    e = ["destekleniyor"] * 6 + ["desteklenmiyor"] * 2 + ["cekimser"] * 2
    assert h_orani(e) == 0.25 and yanitlama_orani(e) == 0.8; n += 1
    # her şeye çekimser → H tanımsız, AGS tanımsız (mükemmel görünmez)
    assert h_orani(["cekimser"] * 5) is None and ags(None, 0.5, 0.5) is None; n += 1
    # aralık dışı değer reddedilir
    try:
        ags(0.1, 1.5, 0.2); raise AssertionError
    except ValueError:
        pass
    n += 1
    # bilinmeyen etiket reddedilir
    try:
        h_orani(["dogru"]); raise AssertionError
    except ValueError:
        pass
    n += 1
    # halüsinasyon düşüşü: 0,20 → 0,16 = %20 düşüş (≥ %15 geçer); 0,20 → 0,18 = %10 (geçmez)
    assert abs(halusinasyon_dususu(0.20, 0.16) - 0.20) < 1e-12; n += 1
    h2 = {"H": 0.20, "AGS": 0.60, "yanitlama": 1.0}
    assert ags_karsilastir(h2, {"H": 0.16, "AGS": 0.65, "yanitlama": 0.85})["ags_olcutu_gecti"]; n += 1
    # yanıtlama %80 altındaysa AGS artışı sayılmaz
    assert not ags_karsilastir(h2, {"H": 0.10, "AGS": 0.70, "yanitlama": 0.70})["ags_olcutu_gecti"]; n += 1
    assert not ags_karsilastir(h2, {"H": 0.18, "AGS": 0.62, "yanitlama": 0.9})["halusinasyon_olcutu_gecti"]; n += 1
    # κ bilinen değer: 2×2 tablo [[20,5],[10,15]] → p_o=0,70, p_e=0,50, κ=0,40
    a = ["E"] * 25 + ["H"] * 25
    b = ["E"] * 20 + ["H"] * 5 + ["E"] * 10 + ["H"] * 15
    assert abs(cohen_kappa(a, b) - 0.40) < 1e-12 and landis_koch(0.40) == "makul"; n += 1
    assert cohen_kappa(a, a) == 1.0 and landis_koch(0.41) == "orta"; n += 1
    # olcumden birleştirme
    r = ags_olcumden({"atif_dogrulugu_Z": 0.5, "kapsama_O": 0.6}, ["destekleniyor"] * 9 + ["desteklenmiyor"])
    assert r["AGS"] == 0.69 and r["H"] == 0.1; n += 1
    print(f"ags öz sınama: {n}/{n} GEÇTİ")
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--oz-sinama", action="store_true")
    if ap.parse_args().oz_sinama:
        oz_sinama()
