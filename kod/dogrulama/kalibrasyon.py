# -*- coding: utf-8 -*-
"""
H4 — GÜVEN KALİBRASYONU ve "EMİN DEĞİLİM" EŞİĞİ

Öneri formu H4: "kalibre güvenin [13] altında çekimser kalınır [14]"; ölçütler: ECE ≤ 0,15,
yanıtlama ≥ %80.
  [13] Guo vd. 2017, "On calibration of modern neural networks"
       → ECE (eşit genişlikte 15 kutu) ve sıcaklık ölçekleme (tek parametre T, val NLL'si en küçük)
  [14] Geifman & El-Yaniv 2017, "Selective classification for deep neural networks"
       → risk–kapsama eğrisi ve SGR algoritması (hedef risk için güvenceli eşik)

SIZINTI KURALI (PLAN.md kural 2): Sıcaklık ve eşik YALNIZ val kümesinde seçilir. Bu dosyadaki
"seçen" fonksiyonlar rol="val" ister; başka rol verilirse durur. Seçilen değer sonra test_son.py'de
değiştirilmeden uygulanır. Kat başına ayrı seçilir (katın kendi val'i).

Kullanım:  python kod/dogrulama/kalibrasyon.py --oz-sinama
"""
import argparse
import math
import sys

import numpy as np

for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(encoding="utf-8")
    except Exception:
        pass

KUTU_SAYISI = 15   # Guo vd. 2017'deki değer


def _yalniz_val(rol):
    if rol != "val":
        raise PermissionError(f"Kalibrasyon/eşik yalnız val kümesinde seçilir (verilen rol: {rol!r}).")


# ------------------------------------------------------------------ ECE [13]
def ece(guven, dogru, kutu=KUTU_SAYISI):
    """
    Beklenen kalibrasyon hatası: Σ_b (|B_b|/n)·|doğruluk(B_b) − ort.güven(B_b)|.
    Kutular (0,1] aralığında eşit genişlikte; güven 0 olan örnek ilk kutuya girer.
    """
    g = np.asarray(guven, float); d = np.asarray(dogru, float)
    if g.size == 0 or g.shape != d.shape:
        raise ValueError("guven ve dogru aynı boyutta ve boş olmamalı")
    if ((g < 0) | (g > 1)).any():
        raise ValueError("güven [0,1] dışında")
    sinir = np.linspace(0, 1, kutu + 1)
    idx = np.clip(np.searchsorted(sinir, g, side="left") - 1, 0, kutu - 1)
    toplam = 0.0
    for b in range(kutu):
        m = idx == b
        if m.any():
            toplam += m.mean() * abs(d[m].mean() - g[m].mean())
    return float(toplam)


def guvenilirlik_tablosu(guven, dogru, kutu=KUTU_SAYISI):
    """Güvenilirlik diyagramı için kutu başına (alt, üst, n, ort.güven, doğruluk)."""
    g = np.asarray(guven, float); d = np.asarray(dogru, float)
    sinir = np.linspace(0, 1, kutu + 1)
    idx = np.clip(np.searchsorted(sinir, g, side="left") - 1, 0, kutu - 1)
    return [{"alt": round(float(sinir[b]), 4), "ust": round(float(sinir[b + 1]), 4), "n": int((idx == b).sum()),
             "ort_guven": round(float(g[idx == b].mean()), 4) if (idx == b).any() else None,
             "dogruluk": round(float(d[idx == b].mean()), 4) if (idx == b).any() else None}
            for b in range(kutu)]


# ------------------------------------------------------------------ sıcaklık ölçekleme [13]
def _softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def nll(logitler, etiketler, T):
    p = _softmax(np.asarray(logitler, float) / T)
    return float(-np.log(np.clip(p[np.arange(len(etiketler)), etiketler], 1e-12, 1)).mean())


def sicaklik_bul(logitler, etiketler, rol, alt=0.05, ust=20.0, adim=200):
    """
    Val NLL'sini en küçük yapan T (log-uzayda altın oran araması; NLL T'ye göre tek tepeli).
    logitler: (n, 14) sınıf puanları; etiketler: doğru sınıf indisleri.
    T > 1 → model aşırı emin, güveni yumuşatılır.
    """
    _yalniz_val(rol)
    etiketler = np.asarray(etiketler, int)
    a, b = math.log(alt), math.log(ust)
    phi = (math.sqrt(5) - 1) / 2
    c, d = b - phi * (b - a), a + phi * (b - a)
    fc, fd = nll(logitler, etiketler, math.exp(c)), nll(logitler, etiketler, math.exp(d))
    for _ in range(adim):
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - phi * (b - a); fc = nll(logitler, etiketler, math.exp(c))
        else:
            a, c, fc = c, d, fd
            d = a + phi * (b - a); fd = nll(logitler, etiketler, math.exp(d))
        if b - a < 1e-6:
            break
    return math.exp((a + b) / 2)


def kalibre_guven(logitler, T):
    """Sıcaklıkla ölçeklenmiş olasılıktan (tahmin, güven). Sıralama (argmax) değişmez."""
    p = _softmax(np.asarray(logitler, float) / T)
    return p.argmax(1), p.max(1)


# ------------------------------------------------------------------ seçici sınıflandırma [14]
def risk_kapsama(guven, dogru):
    """Güvene göre azalan sırada: her kapsama düzeyinde seçici risk. AURC = eğri altındaki alan."""
    g = np.asarray(guven, float); d = np.asarray(dogru, float)
    sira = np.argsort(-g, kind="stable")
    hata = 1 - d[sira]
    k = np.arange(1, len(g) + 1)
    risk = np.cumsum(hata) / k
    kapsama = k / len(g)
    return kapsama, risk, float(risk.mean())


def esik_sec_kapsama(guven, dogru, rol, en_az_yanitlama=0.80):
    """
    Formdaki ölçüte göre: yanıtlama ≥ en_az_yanitlama koşuluyla seçici riski en düşük yapan eşik.
    Eşik = seçilen son örneğin güveni; güveni ≥ eşik olanlar yanıtlanır, gerisi "Emin değilim".
    Eşitlikte daha yüksek kapsama tercih edilir (gereksiz çekimserlik O'yu düşürür).
    """
    _yalniz_val(rol)
    g = np.asarray(guven, float); d = np.asarray(dogru, float)
    sira = np.argsort(-g, kind="stable")
    gs, hs = g[sira], 1 - d[sira]
    n = len(g)
    en_iyi = None
    for k in range(math.ceil(en_az_yanitlama * n), n + 1):
        if k < n and gs[k] == gs[k - 1]:
            continue   # aynı güvenli örnekler bölünemez; eşik onları birlikte alır
        r = hs[:k].mean()
        if en_iyi is None or r < en_iyi[0] - 1e-12 or (abs(r - en_iyi[0]) <= 1e-12 and k > en_iyi[1]):
            en_iyi = (r, k)
    r, k = en_iyi
    esik = float(gs[k - 1])
    return {"esik": esik, "yanitlama": round(k / n, 4), "secici_risk": round(float(r), 4),
            "secici_dogruluk": round(1 - float(r), 4), "n": n}


def _binom_ust_sinir(hata, m, delta):
    """
    Binom kuyruk tersi: P(Bin(m,b) ≤ hata) = delta eşitliğini sağlayan b (gerçek riskin üst sınırı).
    Geifman & El-Yaniv 2017, Lemma 3.1 / SGR'deki B*. İkiye bölme ile çözülür.
    """
    def cdf(b):
        if b <= 0:
            return 1.0
        if b >= 1:
            return 0.0 if hata < m else 1.0
        s = 0.0
        for j in range(hata + 1):
            s += math.exp(math.lgamma(m + 1) - math.lgamma(j + 1) - math.lgamma(m - j + 1)
                          + j * math.log(b) + (m - j) * math.log1p(-b))
        return s
    a, b = hata / m, 1.0
    for _ in range(60):
        o = (a + b) / 2
        if cdf(o) > delta:
            a = o
        else:
            b = o
    return b


def sgr(guven, dogru, rol, hedef_risk, delta=0.05):
    """
    Selection with Guaranteed Risk (Geifman & El-Yaniv 2017, Algoritma 1).
    1−delta olasılıkla seçici riski hedef_risk'i aşmayan, kapsaması en büyük eşiği arar.
    Bulunamazsa None döner (bu veriyle o risk güvencelenemez).
    """
    _yalniz_val(rol)
    g = np.asarray(guven, float); d = np.asarray(dogru, float)
    m = len(g)
    gs = np.sort(g)                       # artan
    k = math.ceil(math.log2(m))
    zmin, zmax = 1, m
    sonuc = None
    for _ in range(k):
        z = math.ceil((zmin + zmax) / 2)
        esik = gs[z - 1]
        sec = g >= esik
        mi = int(sec.sum())
        hata = int((1 - d[sec]).sum())
        ust = _binom_ust_sinir(hata, mi, delta / k)
        if ust < hedef_risk:
            zmax = z
            sonuc = {"esik": float(esik), "yanitlama": round(mi / m, 4),
                     "ampirik_risk": round(hata / mi, 4), "risk_ust_siniri": round(ust, 4)}
        else:
            zmin = z
    return sonuc


def emin_degilim(guven, esik):
    """Uygulama: güven eşiğin altındaysa True (çekimser kal, uzmana gönder)."""
    return guven is None or guven < esik


# ------------------------------------------------------------------ öz sınama
def oz_sinama():
    rng = np.random.default_rng(2026)
    n = 0
    # ECE: kusursuz kalibre örnek (doğru olma olasılığı = güven) → ECE ≈ 0
    g = rng.uniform(0.3, 1.0, 200_000); d = rng.uniform(size=g.size) < g
    assert ece(g, d) < 0.01; n += 1
    # ECE bilinen küçük örnek: hepsi 0,9 güven, %60 doğru → ECE = 0,3
    assert abs(ece([0.9] * 10, [1] * 6 + [0] * 4) - 0.3) < 1e-12; n += 1
    # Aşırı emin model: güven 0,95, doğruluk %70 → ECE 0,25 > 0,15 (ölçüt geçmez)
    assert ece([0.95] * 100, [1] * 70 + [0] * 30) > 0.15; n += 1
    # Sıcaklık: bilinen T=2,5 ile üretilmiş veride T geri bulunur ve ECE düşer
    z = rng.normal(0, 3, (20_000, 14)); y = np.array([rng.choice(14, p=p) for p in _softmax(z / 2.5)])
    T = sicaklik_bul(z, y, rol="val")
    assert abs(T - 2.5) < 0.15, T; n += 1
    t0, g0 = kalibre_guven(z, 1.0); t1, g1 = kalibre_guven(z, T)
    assert (t0 == t1).all() and ece(g1, t1 == y) < ece(g0, t0 == y); n += 1
    # Val dışında seçim yasak
    for f, arg, kw in ((sicaklik_bul, (z, y), {}), (esik_sec_kapsama, (g1, t1 == y), {}),
                       (sgr, (g1, t1 == y), {"hedef_risk": 0.3})):
        try:
            f(*arg, rol="test", **kw); raise AssertionError
        except PermissionError:
            pass
    n += 1
    # Kapsama ölçütlü eşik: yanıtlama ≥ %80 sağlanır; risk tüm veriden yüksek olamaz
    s = esik_sec_kapsama(g1, t1 == y, rol="val")
    assert s["yanitlama"] >= 0.80 and s["secici_risk"] <= 1 - float((t1 == y).mean()) + 1e-12; n += 1
    # Elle kontrol edilebilir örnek: 10 örnek, en düşük güvenli 2'si yanlış → eşik 3. düşük güven, risk 0
    gg = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]; dd = [0, 0, 1, 1, 1, 1, 1, 1, 1, 1]
    s = esik_sec_kapsama(gg, dd, rol="val")
    assert s["esik"] == 0.3 and s["yanitlama"] == 0.8 and s["secici_risk"] == 0.0; n += 1
    # Binom üst sınırı: 0 hata / 100 örnek, delta 0,05 → ≈ 1 − 0,05^(1/100) ≈ 0,0295
    assert abs(_binom_ust_sinir(0, 100, 0.05) - (1 - 0.05 ** 0.01)) < 1e-6; n += 1
    # SGR: bulunan eşikte riskin üst sınırı hedefin altında
    r = sgr(g1, t1 == y, rol="val", hedef_risk=0.4)
    assert r is None or r["risk_ust_siniri"] < 0.4; n += 1
    # AURC: kusursuz sıralama (önce doğrular) rastgele sıralamadan küçük
    _, _, a1 = risk_kapsama([1, 0.9, 0.8, 0.2, 0.1], [1, 1, 1, 0, 0])
    _, _, a2 = risk_kapsama([0.1, 0.2, 0.8, 0.9, 1], [1, 1, 1, 0, 0])
    assert a1 < a2; n += 1
    assert emin_degilim(0.2, 0.3) and not emin_degilim(0.5, 0.3) and emin_degilim(None, 0.3); n += 1
    print(f"kalibrasyon öz sınama: {n}/{n} GEÇTİ  (bulunan T={T:.3f}, gerçek 2.5)")
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--oz-sinama", action="store_true")
    if ap.parse_args().oz_sinama:
        oz_sinama()
