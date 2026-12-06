# -*- coding: utf-8 -*-
"""
Kat klasörleri sızıntı testi — katlar/katN/{train,val,test}/<Sınıf>/

Her kat için:
  F1  Diskteki dosyalar = katN_dosyalar.csv (fazla/eksik dosya yok); her dosya kendi rol/sınıf klasöründe.
  F2  Her dosya kaynağının hardlink'i (aynı dosya) ve kayıtlı SHA-256 kaynak mühürüyle aynı.
  F3  Video kümeleri bölmeyle aynı: val = katN_val.txt, test = katN_test.txt,
      train + dışlananlar = katN_train.txt.
  F4  train, val, test video kümeleri ikişer ikişer ayrık.
  F5  Kopya grupları kümeler arasında bölünmemiş (train↔val, train↔test, val↔test).
  F6  İçerik ayrıklığı: train dosyalarının kaynak SHA-256'ları val/test'te yok; val ile test arasında da yok.
  F7  Dosya türü: train'de suç = yalnız klip, Normal = tam video; val ve test'te yalnız tam video.
  F8  Her klibin hash zincirindeki kat rolü bu katta 'train'.
  F9  Test: sınıf başına 12 video (168); val: sınıf başına 6 video (84).
Genel:
  F10 Orijinal videolar ve klipler salt okunur.

Kullanım:
  python kod/katlar_sizinti_testi.py                    # rapor: katlar/sizinti_raporu.txt
  python kod/katlar_sizinti_testi.py --tam-hash         # + tüm dosyaların SHA-256'sını yeniden hesapla
  python kod/katlar_sizinti_testi.py --kasitli-sizinti  # testin sızıntıyı yakaladığını göster (rapor yazmaz)
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
BOLME = KOK / "bolme"
KLIP = Path(os.environ.get("OLAY_KLIP_DIZIN", KOK / "olay_klipleri"))
HEDEF = Path(os.environ.get("KATLAR_DIZIN", KOK / "katlar"))
KATLAR = ["kat1", "kat2", "kat3", "kat4"]
ROLLER = ["train", "val", "test"]


def liste(p):
    return {l.strip() for l in open(p, encoding="utf-8") if l.strip()}


def sha256_dosya(p, blok=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(blok), b""):
            h.update(b)
    return h.hexdigest()


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--tam-hash", action="store_true")
    ap.add_argument("--kasitli-sizinti", action="store_true")
    a = ap.parse_args()

    tablo = {r["video_id"]: r for r in csv.DictReader(open(BOLME / "bolme_tablosu.csv", encoding="utf-8-sig"))}
    muhur = {r["video_id"]: r["sha256"] for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    zincir = {r["kayit_id"]: r for r in (json.loads(l) for l in open(KLIP / "manifest_chain.jsonl", encoding="utf-8") if l.strip())}
    siniflar = sorted({r["sinif"] for r in tablo.values()})

    sonuclar = []
    test = lambda ad, h: sonuclar.append((ad, h))
    hash_cache = {}

    for k in KATLAR:
        satirlar = list(csv.DictReader(open(HEDEF / k / f"{k}_dosyalar.csv", encoding="utf-8-sig")))
        if a.kasitli_sizinti and k == "kat1":
            v = sorted(liste(BOLME / "kat1_test.txt"))[0]
            satirlar.append({"rol": "train", "sinif": tablo[v]["sinif"], "video_id": v, "tur": "tam_video",
                             "dosya": "", "kaynak": "", "sha256": muhur[v], "kayit_id": "", "not": "KASITLI"})
            print(f"KASITLI SIZINTI: kat1 test videosu {v} kat1 train'e eklendi (yalnız bellekte).")
        dosyali = [r for r in satirlar if r["dosya"]]
        bolme = {rol: liste(BOLME / f"{k}_{rol}.txt") for rol in ROLLER}
        vids = {rol: {r["video_id"] for r in satirlar if r["rol"] == rol and r["tur"] != "dislandi"} for rol in ROLLER}
        dislandi = {r["video_id"] for r in satirlar if r["tur"] == "dislandi"}

        # F1
        disk = {p.relative_to(HEDEF / k).as_posix() for p in (HEDEF / k).rglob("*")
                if p.is_file() and p.suffix == ".mp4"}
        csvde = {r["dosya"] for r in dosyali}
        h = [f"fazla dosya {p}" for p in sorted(disk - csvde)] + [f"eksik dosya {p}" for p in sorted(csvde - disk)]
        h += [r["dosya"] for r in dosyali if not r["dosya"].startswith(f"{r['rol']}/{r['sinif']}/")
              or tablo[r["video_id"]]["sinif"] != r["sinif"]]
        test(f"F1 {k}: disk = liste ({len(disk)} dosya), doğru rol/sınıf klasörü", h)

        # F2
        h = []
        for r in dosyali:
            p, kaynak = HEDEF / k / r["dosya"], KOK / r["kaynak"]
            if not p.exists() or not kaynak.exists() or not os.path.samefile(p, kaynak):
                h.append(f"hardlink değil {r['dosya']}")
                continue
            beklenen = zincir[r["kayit_id"]]["klip_sha256"] if r["tur"] == "klip" else muhur[r["video_id"]]
            if r["sha256"] != beklenen:
                h.append(f"kayıtlı hash farklı {r['dosya']}")
            if a.tam_hash:
                anahtar = os.stat(p).st_ino or str(kaynak)
                if anahtar not in hash_cache:
                    hash_cache[anahtar] = sha256_dosya(p)
                if hash_cache[anahtar] != beklenen:
                    h.append(f"içerik hash farklı {r['dosya']}")
        test(f"F2 {k}: hardlink + SHA-256 mühürle aynı" + (" (yeniden hesaplandı)" if a.tam_hash else ""), h)

        # F3
        h = []
        if vids["val"] != bolme["val"]:
            h.append(f"val farkı {sorted(vids['val'] ^ bolme['val'])[:5]}")
        if vids["test"] != bolme["test"]:
            h.append(f"test farkı {sorted(vids['test'] ^ bolme['test'])[:5]}")
        if (vids["train"] | dislandi) != bolme["train"] or vids["train"] & dislandi:
            h.append(f"train farkı {sorted((vids['train'] | dislandi) ^ bolme['train'])[:5]}")
        test(f"F3 {k}: video kümeleri bölmeyle aynı (train {len(vids['train'])} + dışlanan {len(dislandi)}, "
             f"val {len(vids['val'])}, test {len(vids['test'])})", h)

        # F4
        test(f"F4 {k}: train/val/test ayrık",
             sorted(vids["train"] & vids["val"]) + sorted(vids["train"] & vids["test"]) + sorted(vids["val"] & vids["test"]))

        # F5
        grup = {rol: {tablo[v]["grup"] for v in vids[rol] if tablo[v]["grup"]} for rol in ROLLER}
        test(f"F5 {k}: kopya grupları kümeler arasında bölünmemiş",
             sorted((grup["train"] & (grup["val"] | grup["test"])) | (grup["val"] & grup["test"])))

        # F6
        kaynak_sha = {rol: {muhur[v] for v in vids[rol]} for rol in ROLLER}
        test(f"F6 {k}: içerik (SHA-256) kümeler arasında ayrık",
             sorted(kaynak_sha["train"] & (kaynak_sha["val"] | kaynak_sha["test"]))[:5] +
             sorted(kaynak_sha["val"] & kaynak_sha["test"])[:5])

        # F7
        h = []
        for r in dosyali:
            normal = r["sinif"] == "Normal"
            beklenen_tur = "klip" if (r["rol"] == "train" and not normal) else "tam_video"
            if r["tur"] != beklenen_tur:
                h.append(f"{r['rol']} {r['dosya']} türü {r['tur']}")
        test(f"F7 {k}: train suç = klip, Normal/val/test = tam video", h)

        # F8
        test(f"F8 {k}: her klibin zincirdeki rolü bu katta train",
             [r["dosya"] for r in dosyali if r["tur"] == "klip" and zincir[r["kayit_id"]]["kat_rolleri"][k] != "train"])

        # F9
        h = []
        for rol, n in (("test", 12), ("val", 6)):
            c = Counter(tablo[v]["sinif"] for v in vids[rol])
            h += [f"{rol} {s}={c[s]}" for s in siniflar if c[s] != n]
        test(f"F9 {k}: test sınıf başına 12, val sınıf başına 6", h)

    acik = [p.relative_to(KOK).as_posix() for d in (KOK / "ucf_crime", KLIP / "clips")
            for p in d.rglob("*.mp4") if os.access(p, os.W_OK)]
    test("F10 orijinaller ve klipler salt okunur", acik[:10])

    gecen = sum(1 for _, h in sonuclar if not h)
    metin = "\n".join([f"Kat klasörleri sızıntı testi — {time.strftime('%Y-%m-%dT%H:%M:%S')}",
                       f"Sonuç: {gecen}/{len(sonuclar)} test GEÇTİ", ""] +
                      [f"[{'GEÇTİ' if not h else 'KALDI'}] {ad}" + (f"  — {len(h)} hata: {h[:5]}" if h else "")
                       for ad, h in sonuclar])
    print(metin)
    if not a.kasitli_sizinti:
        (HEDEF / "sizinti_raporu.txt").write_text(metin + "\n", encoding="utf-8")
    sys.exit(0 if gecen == len(sonuclar) else 1)


if __name__ == "__main__":
    main()
