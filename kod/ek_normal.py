# -*- coding: utf-8 -*-
"""
EK NORMAL VİDEOLAR — UCF-Crime eğitim Normal havuzundan (Training_Normal_Videos_Anomaly)
48 video seçer, indirir, kopyalarını görsel benzerlikle ayıklar. Videolar YALNIZCA
eğitime girer (adim3 K6 kuralı: resmî listede olmayan video = yalnız train).

Aşamalar (sırayla):
  aday    : HF listesinden aday havuzu; SHA-256 ile birebir kopyalar ve >300 MB dosyalar
            elenir; sabit tohumla sıralanır; ilk N aday için videoyu İNDİRMEDEN uzaktan
            3 kare (%%15, %%50, %%85) çekilir ve temas sayfaları üretilir.
  sec     : veri/ek_normal/sahne_etiketleri.csv (insan/Claude görsel etiketi) okunur;
            hedef sahnelerden (magaza, sokak, otopark, ev_girisi) tohum sırasıyla,
            sahneler arasında dönüşümlü (round-robin) 48 video seçilir. Yedekler sıralı tutulur.
  indir   : seçilenleri indirir, HF LFS SHA-256 ile doğrular, salt okunur yapar.
  benzer  : her yeni videoyu pHash ile mevcut 1000 videoya ve birbirine karşı tarar
            (adim2 ile aynı yöntem/eşikler). Kopya çıkanı siler, aynı sahneden sıradaki
            yedeği indirip tekrar tarar; 48 temiz video olana kadar.

Kullanım: python kod/ek_normal.py {aday|sec|indir|benzer}
"""
import argparse
import csv
import hashlib
import json
import os
import random
import stat
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "kod"))
DEPO = "AllenXeon/ucf_crime"
PARCALAR = ["Training-Normal-Videos-Part-1", "Training-Normal-Videos-Part-2"]
API = "https://huggingface.co/api/datasets/{}/tree/main/{}?recursive=true"
URL = "https://huggingface.co/datasets/{}/resolve/main/{}"
CALISMA = KOK / "veri" / "ek_normal"
HEDEF_DIZIN = KOK / "ucf_crime" / "Normal_Videos_Training_ek"   # adim1: 'Normal' ile başlayan klasör -> sınıf Normal
TOHUM = 2026
HEDEF_SAYI = 48
AZAMI_MB = 300
ADAY_SAYI = 160
HEDEF_SAHNELER = ["magaza", "sokak", "otopark", "ev_girisi"]


def sha256_dosya(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def havuz():
    dosyalar = []
    for p in PARCALAR:
        with urllib.request.urlopen(API.format(DEPO, p)) as r:
            dosyalar += [x for x in json.load(r) if x["type"] == "file" and x["path"].endswith(".mp4")]
    return dosyalar


# ------------------------------------------------------------------ aday
def yeniden_dene(is_, deneme=8):
    """Hugging Face bağlantı sınırı için: başarısızsa artan beklemeyle yeniden dener."""
    for i in range(deneme):
        try:
            return is_()
        except Exception:
            if i == deneme - 1:
                raise
            time.sleep(5 * (i + 1))


def kare_cek(yol_hf, sure, cikti_dizin):
    out = []
    for oran in (0.15, 0.50, 0.85):
        hedef = cikti_dizin / f"{Path(yol_hf).stem}_{int(oran * 100):02d}.jpg"
        if not hedef.exists() or hedef.stat().st_size == 0:
            def bir_kare():
                subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{sure * oran:.2f}", "-i", URL.format(DEPO, yol_hf),
                                "-frames:v", "1", "-y", str(hedef)], timeout=120, capture_output=True)
                if not hedef.exists() or hedef.stat().st_size == 0:
                    raise RuntimeError("kare alınamadı")
            yeniden_dene(bir_kare)
        out.append(hedef)
    return out


def sure_al(yol_hf):
    def bir():
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            URL.format(DEPO, yol_hf)], capture_output=True, text=True, timeout=120)
        return float(r.stdout.strip())
    return yeniden_dene(bir)


def aday():
    import cv2
    CALISMA.mkdir(parents=True, exist_ok=True)
    kare_dizin = CALISMA / "kareler"
    kare_dizin.mkdir(exist_ok=True)
    mevcut = {r["sha256"]: r["video_id"] for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    tum = havuz()
    satirlar, elenen = [], {"sha256_birebir_kopya": [], "boyut_300mb_ustu": []}
    for x in tum:
        sha = x["lfs"]["oid"]
        if sha in mevcut:
            elenen["sha256_birebir_kopya"].append(f"{Path(x['path']).stem} = {mevcut[sha]}")
        elif x["size"] > AZAMI_MB * 1e6:
            elenen["boyut_300mb_ustu"].append(Path(x["path"]).stem)
        else:
            satirlar.append(x)
    satirlar.sort(key=lambda x: x["path"])
    random.Random(TOHUM).shuffle(satirlar)
    for i, x in enumerate(satirlar, 1):
        x["sira"] = i
    adaylar = satirlar[:ADAY_SAYI]
    print(f"Havuz {len(tum)} | SHA-256 birebir kopya {len(elenen['sha256_birebir_kopya'])} | "
          f">{AZAMI_MB} MB {len(elenen['boyut_300mb_ustu'])} | uygun {len(satirlar)} | kare çekilecek aday {len(adaylar)}")

    def isle(x):
        try:
            s = sure_al(x["path"])
            kare_cek(x["path"], s, kare_dizin)
            return x, s, ""
        except Exception as e:
            return x, 0.0, str(e)[:100]

    sonuc = []
    with ThreadPoolExecutor(2) as ex:
        for n, (x, s, hata) in enumerate(ex.map(isle, adaylar), 1):
            sonuc.append((x, s, hata))
            if n % 20 == 0:
                print(f"  {n}/{len(adaylar)}", flush=True)

    with open(CALISMA / "adaylar.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sira", "video_id", "hf_yol", "boyut_bayt", "sha256", "sure_sn", "hata"])
        for x in satirlar:
            s, h = next(((s, h) for y, s, h in sonuc if y is x), ("", "kare çekilmedi (aday sınırı dışı)"))
            w.writerow([x["sira"], Path(x["path"]).stem, x["path"], x["size"], x["lfs"]["oid"],
                        f"{s:.2f}" if s != "" else "", h])
    json.dump({"zaman": time.strftime("%Y-%m-%dT%H:%M:%S"), "depo": DEPO, "tohum": TOHUM,
               "havuz": len(tum), "uygun": len(satirlar), "elenen": elenen},
              open(CALISMA / "aday_ozet.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # Temas sayfaları: sayfa başına 20 aday (2 sütun x 10 satır), her aday 3 kare
    W, H = 200, 150
    for sayfa in range(0, len(adaylar), 20):
        tuval = np.full((10 * (H + 22), 2 * (3 * W + 20), 3), 255, np.uint8)
        for j, x in enumerate(adaylar[sayfa:sayfa + 20]):
            r, c = j % 10, j // 10
            y0, x0 = r * (H + 22), c * (3 * W + 20)
            cv2.putText(tuval, f"#{x['sira']} {Path(x['path']).stem.replace('Normal_Videos', 'NV')}",
                        (x0 + 2, y0 + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 200), 1)
            for m, oran in enumerate((15, 50, 85)):
                p = kare_dizin / f"{Path(x['path']).stem}_{oran:02d}.jpg"
                img = cv2.imread(str(p))
                if img is not None:
                    tuval[y0 + 20:y0 + 20 + H, x0 + m * W:x0 + (m + 1) * W] = cv2.resize(img, (W, H))
        cv2.imwrite(str(CALISMA / f"temas_{sayfa // 20 + 1:02d}.jpg"), tuval)
    print(f"Temas sayfaları: {CALISMA}")


# ------------------------------------------------------------------ sec
def etiketler():
    return {r["video_id"]: r for r in csv.DictReader(open(CALISMA / "sahne_etiketleri.csv", encoding="utf-8-sig"))}


def sec():
    ad = list(csv.DictReader(open(CALISMA / "adaylar.csv", encoding="utf-8-sig")))
    et = etiketler()
    kuyruk = {s: [r for r in ad if et.get(r["video_id"], {}).get("sahne") == s] for s in HEDEF_SAHNELER}
    secilen = []
    while len(secilen) < HEDEF_SAYI and any(kuyruk.values()):
        for s in HEDEF_SAHNELER:
            if kuyruk[s] and len(secilen) < HEDEF_SAYI:
                secilen.append((s, kuyruk[s].pop(0)))
    if len(secilen) < HEDEF_SAYI:
        raise SystemExit(f"HATA: hedef sahnelerde yalnız {len(secilen)} aday var")
    with open(CALISMA / "secim.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["durum", "sahne", "sira", "video_id", "hf_yol", "boyut_bayt", "sha256", "sure_sn", "not"])
        for s, r in secilen:
            w.writerow(["secildi", s, r["sira"], r["video_id"], r["hf_yol"], r["boyut_bayt"], r["sha256"], r["sure_sn"], ""])
        for s in HEDEF_SAHNELER:
            for r in kuyruk[s]:
                w.writerow(["yedek", s, r["sira"], r["video_id"], r["hf_yol"], r["boyut_bayt"], r["sha256"], r["sure_sn"], ""])
    from collections import Counter
    print("Seçilen sahne dağılımı:", dict(Counter(s for s, _ in secilen)))
    print("Yedek sayısı:", {s: len(kuyruk[s]) for s in HEDEF_SAHNELER},
          "| toplam boyut MB:", round(sum(int(r["boyut_bayt"]) for _, r in secilen) / 1e6, 1))


# ------------------------------------------------------------------ indir
def secim_oku():
    return list(csv.DictReader(open(CALISMA / "secim.csv", encoding="utf-8-sig")))


def secim_yaz(satirlar):
    with open(CALISMA / "secim.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(satirlar[0].keys()))
        w.writeheader()
        w.writerows(satirlar)


def tek_indir(r):
    hedef = HEDEF_DIZIN / f"{r['video_id']}.mp4"
    if hedef.exists() and sha256_dosya(hedef) == r["sha256"]:
        return hedef
    HEDEF_DIZIN.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_suffix(".part")
    yeniden_dene(lambda: urllib.request.urlretrieve(URL.format(DEPO, r["hf_yol"]), gecici))
    if sha256_dosya(gecici) != r["sha256"]:
        gecici.unlink()
        raise RuntimeError(f"{r['video_id']}: SHA-256 kaynakla uyuşmuyor")
    gecici.rename(hedef)
    os.chmod(hedef, stat.S_IREAD)
    print(f"  tamam: {r['video_id']}", flush=True)
    return hedef


def indir():
    import socket
    socket.setdefaulttimeout(60)  # takılan bağlantı sonsuza dek beklemesin; yeniden_dene tekrar dener
    HEDEF_DIZIN.mkdir(parents=True, exist_ok=True)
    sat = secim_oku()
    isler = [r for r in sat if r["durum"] == "secildi"]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(tek_indir, isler))
    print(f"İndirildi ve SHA-256 doğrulandı: {len(isler)} video -> {HEDEF_DIZIN}")


# ------------------------------------------------------------------ benzer
def benzer():
    from adim2_benzer import video_hashleri, ESIK, ADAY_ORAN
    mevcut = list(csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig")))
    onbellek_yol = CALISMA / "phash_mevcut.json"
    if onbellek_yol.exists():
        mevcut_h = json.load(open(onbellek_yol))
    else:
        print(f"Mevcut {len(mevcut)} videonun pHash'leri hesaplanıyor...", flush=True)
        from multiprocessing import Pool
        with Pool(max(1, os.cpu_count() - 1)) as p:
            hs = p.map(video_hashleri, [r["yol"] for r in mevcut])
        mevcut_h = {r["video_id"]: [int(x) for x in h[1]] for r, h in zip(mevcut, hs)}
        json.dump(mevcut_h, open(onbellek_yol, "w"))
    sinif = {r["video_id"]: r["sinif"] for r in mevcut}

    def eslesme(a, b):
        """kısa videonun karelerinin, diğerinde Hamming <= ESIK eşi olan oranı"""
        if not a or not b:
            return 0.0
        kisa, uzun = (a, b) if len(a) <= len(b) else (b, a)
        U = np.array(uzun, dtype=np.uint64)
        say = 0
        for h in kisa:
            x = np.bitwise_xor(U, np.uint64(h))
            bit = np.unpackbits(x.view(np.uint8).reshape(-1, 8), axis=1).sum(1)
            say += int(bit.min() <= ESIK)
        return say / len(kisa)

    kayit = []
    tur = 0
    while True:
        tur += 1
        sat = secim_oku()
        secili = [r for r in sat if r["durum"] == "secildi"]
        for r in secili:
            tek_indir(r)
        yeni_h = {r["video_id"]: [int(x) for x in video_hashleri((HEDEF_DIZIN / f"{r['video_id']}.mp4").relative_to(KOK).as_posix())[1]]
                  for r in secili}
        red = {}
        for r in secili:
            v = r["video_id"]
            en = max(((eslesme(yeni_h[v], h), m) for m, h in mevcut_h.items()), default=(0, ""))
            if en[0] >= ADAY_ORAN:
                red[v] = f"pHash kopya: {en[1]} ({sinif[en[1]]}), oran {en[0]:.2f}"
                continue
            for r2 in secili:
                v2 = r2["video_id"]
                if v2 < v and v2 not in red and eslesme(yeni_h[v], yeni_h[v2]) >= ADAY_ORAN:
                    red[v] = f"pHash kopya: yeni seçilen {v2}"
                    break
            kayit.append({"video_id": v, "en_yakin_mevcut": en[1], "en_yuksek_oran": round(en[0], 3)})
        if not red:
            break
        for r in sat:
            if r["video_id"] in red:
                r["durum"], r["not"] = "reddedildi", red[r["video_id"]]
                p = HEDEF_DIZIN / f"{r['video_id']}.mp4"
                if p.exists():
                    os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
                    p.unlink()
                yedek = next((y for y in sat if y["durum"] == "yedek" and y["sahne"] == r["sahne"]), None)
                if yedek is None:
                    # aynı sahnede yedek yoksa: en çok yedeği kalan hedef sahneden (kayda geçer)
                    kalan = {s: [y for y in sat if y["durum"] == "yedek" and y["sahne"] == s] for s in HEDEF_SAHNELER}
                    s_en = max(kalan, key=lambda s: len(kalan[s]))
                    if not kalan[s_en]:
                        raise SystemExit("HATA: hiç yedek kalmadı")
                    yedek = kalan[s_en][0]
                    yedek["not"] = f"{r['sahne']} sahnesinde yedek kalmadığı için {r['video_id']} yerine"
                yedek["durum"] = "secildi"
        secim_yaz(sat)
        print(f"  tur {tur}: {len(red)} kopya reddedildi, yedekler indiriliyor: {red}", flush=True)
    secim_yaz(sat)
    kayit = {k["video_id"]: k for k in kayit}
    with open(CALISMA / "benzerlik_raporu.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["video_id", "durum", "sahne", "en_yakin_mevcut_video", "en_yuksek_eslesme_orani", "not"])
        for r in sat:
            if r["durum"] in ("secildi", "reddedildi"):
                k = kayit.get(r["video_id"], {})
                w.writerow([r["video_id"], r["durum"], r["sahne"], k.get("en_yakin_mevcut", ""),
                            k.get("en_yuksek_oran", ""), r["not"]])
    disk = sorted(p.stem for p in HEDEF_DIZIN.glob("*.mp4"))
    secili = sorted(r["video_id"] for r in sat if r["durum"] == "secildi")
    assert disk == secili, "diskteki videolar seçimle aynı değil"
    print(f"Temiz: {len(secili)} video | reddedilen: {sum(r['durum'] == 'reddedildi' for r in sat)}")


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("asama", choices=["aday", "sec", "indir", "benzer"])
    a = ap.parse_args()
    {"aday": aday, "sec": sec, "indir": indir, "benzer": benzer}[a.asama]()


if __name__ == "__main__":
    main()
