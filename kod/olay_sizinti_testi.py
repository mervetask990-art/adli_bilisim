# -*- coding: utf-8 -*-
"""
Olay klipleri sızıntı testi (Adım 7c denetimi)

olay_klipleri/ çıktısının bölme kurallarına uyduğunu kanıtlar:
  T1  Her kaydın kat_rolleri, bolme/bolme_tablosu.csv ile birebir aynı.
  T2  katN_train_klipler.txt'deki her klip, bolme/katN_train.txt'deki bir videodan.
  T3  Hiçbir katta, o katın TEST videosundan klip yok.
  T4  Hiçbir katta, o katın VAL videosundan klip yok.
  T5  Hiçbir katta, o katın test videolarıyla aynı kopya grubundan klip yok.
  T6  Hiçbir katta, train klibinin orijinal SHA-256'sı o katın bir test/val videosuyla aynı değil.
  T7  Normal videolardan klip yok.
  T8  Hiçbir katta train olmayan videolardan klip yok.
  T9  Kat listeleri tam ve tekrarsız: video bir katta train ise tüm klipleri o listede, değilse hiçbiri.
  T10 Orijinal video SHA-256'ları manifest/videolar.csv (Adım 1 mühürleri) ile aynı.
  T11 Kare/zaman tutarlılığı: başlangıç < bitiş, kare aralığı videonun içinde.
  T12 Klasör yapısı: diskteki klip dosyaları = kayıtlar (yetim dosya/kayıt yok),
      her klip clips/<kendi sınıfı>/ altında ve sınıfı bölme tablosuyla aynı.

Kullanım:
  python kod/olay_sizinti_testi.py                     # raporu olay_klipleri/sizinti_raporu.txt'ye yazar
  python kod/olay_sizinti_testi.py --kasitli-sizinti   # testin sızıntıyı yakaladığını gösterir (rapor yazmaz)
"""
import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
BOLME = KOK / "bolme"
KATLAR = ["kat1", "kat2", "kat3", "kat4"]


def liste(p):
    return [l.strip() for l in open(p, encoding="utf-8") if l.strip()]


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--cikti", default=str(KOK / "olay_klipleri"))
    ap.add_argument("--kasitli-sizinti", action="store_true",
                    help="kat1 listesine kat1 test videosundan bir klip ekleyerek testi sına")
    a = ap.parse_args()
    cikti = Path(a.cikti)

    tablo = {r["video_id"]: r for r in csv.DictReader(open(BOLME / "bolme_tablosu.csv", encoding="utf-8-sig"))}
    muhur = {r["video_id"]: r["sha256"] for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    roller = {k: {rol: set(liste(BOLME / f"{k}_{rol}.txt")) for rol in ("train", "val", "test")} for k in KATLAR}
    kayitlar = [json.loads(l) for l in open(cikti / "manifest_chain.jsonl", encoding="utf-8") if l.strip()]
    kat_klip = {k: liste(cikti / f"{k}_train_klipler.txt") for k in KATLAR}

    vid = lambda r: Path(r["orijinal_video"]).stem
    klip2kayit = {r["klip_dosyasi"]: r for r in kayitlar}

    if a.kasitli_sizinti:
        sizan = next(r for r in kayitlar if vid(r) in roller["kat1"]["test"])
        kat_klip["kat1"].append(sizan["klip_dosyasi"])
        print(f"KASITLI SIZINTI: kat1 test videosu {vid(sizan)} klibi kat1 train listesine eklendi.")

    sonuclar = []

    def test(ad, hatalar):
        sonuclar.append((ad, hatalar))

    # T1
    test("T1 kat_rolleri bölme tablosuyla aynı",
         [f"{r['kayit_id']} {vid(r)}" for r in kayitlar
          if r["kat_rolleri"] != {k: tablo[vid(r)][k] for k in KATLAR}])

    for k in KATLAR:
        klipler = [klip2kayit.get(p) for p in kat_klip[k]]
        bilinmeyen = [p for p, r in zip(kat_klip[k], klipler) if r is None]
        klipler = [r for r in klipler if r is not None]
        vids = {vid(r) for r in klipler}
        test(f"T2 {k}: train klipleri yalnızca {k}_train.txt videolarından",
             bilinmeyen + sorted(v for v in vids if v not in roller[k]["train"]))
        test(f"T3 {k}: test videosundan klip yok", sorted(vids & roller[k]["test"]))
        test(f"T4 {k}: val videosundan klip yok", sorted(vids & roller[k]["val"]))
        test_gruplari = {tablo[v]["grup"] for v in roller[k]["test"] if tablo[v]["grup"]}
        test(f"T5 {k}: test videolarının kopya gruplarından klip yok",
             sorted(v for v in vids if tablo[v]["grup"] and tablo[v]["grup"] in test_gruplari))
        yasak_sha = {tablo[v]["sha256"] for v in roller[k]["test"] | roller[k]["val"]}
        test(f"T6 {k}: train kliplerinin orijinali test/val videolarıyla aynı dosya değil",
             sorted({vid(r) for r in klipler if r["orijinal_video_sha256"] in yasak_sha}))
        beklenen = sorted(r["klip_dosyasi"] for r in kayitlar if vid(r) in roller[k]["train"])
        eksik = sorted(set(beklenen) - set(kat_klip[k]))
        tekrar = sorted({p for p in kat_klip[k] if kat_klip[k].count(p) > 1})
        test(f"T9 {k}: liste tam ve tekrarsız ({len(beklenen)} klip)",
             [f"eksik {p}" for p in eksik] + [f"tekrar {p}" for p in tekrar])

    test("T7 Normal videolardan klip yok",
         [r["kayit_id"] for r in kayitlar if r["sinif"] == "Normal" or "Normal" in r["orijinal_video"]])
    test("T8 hiçbir katta train olmayan videolardan klip yok",
         sorted({vid(r) for r in kayitlar if "train" not in r["kat_rolleri"].values()}))
    test("T10 orijinal SHA-256 = Adım 1 mühürü",
         sorted({vid(r) for r in kayitlar if muhur.get(vid(r)) != r["orijinal_video_sha256"]}))
    t11 = []
    for r in kayitlar:
        if not (0 <= r["baslangic_sn"] < r["bitis_sn"]) or not (0 <= r["baslangic_kare"] < r["bitis_kare"]):
            t11.append(r["kayit_id"])
        if r["bitis_sn"] - r["baslangic_sn"] < 1.0 - 1e-6 and r["bitis_kare"] - r["baslangic_kare"] < r["fps"] - 1:
            t11.append(f"{r['kayit_id']} (<1 sn)")
    test("T11 zaman/kare tutarlılığı", t11)

    # T12 klasör yapısı: diskteki klipler = kayıtlar; her klip clips/<kendi sınıfı>/<video_id>_clip_NN.mp4
    disk = {p.relative_to(cikti).as_posix() for p in (cikti / "clips").rglob("*") if p.is_file()}
    kayitli = set(klip2kayit)
    t12 = [f"kaydı olmayan dosya {p}" for p in sorted(disk - kayitli)]
    t12 += [f"dosyası olmayan kayıt {p}" for p in sorted(kayitli - disk)]
    for r in kayitlar:
        beklenen_dizin = f"clips/{r['sinif']}/{vid(r)}_clip_"
        if not r["klip_dosyasi"].startswith(beklenen_dizin) or tablo[vid(r)]["sinif"] != r["sinif"]:
            t12.append(f"yanlış klasör/sınıf {r['klip_dosyasi']}")
    test(f"T12 klasör yapısı: {len(disk)} dosya = {len(kayitli)} kayıt, her klip kendi sınıf klasöründe", t12)

    gecen = sum(1 for _, h in sonuclar if not h)
    satirlar = [f"Olay klipleri sızıntı testi — {time.strftime('%Y-%m-%dT%H:%M:%S')}",
                f"Kayıt: {len(kayitlar)} klip, {len({vid(r) for r in kayitlar})} video",
                f"Sonuç: {gecen}/{len(sonuclar)} test GEÇTİ", ""]
    for ad, h in sonuclar:
        satirlar.append(f"[{'GEÇTİ' if not h else 'KALDI'}] {ad}" + (f"  — {len(h)} hata: {h[:5]}" if h else ""))
    satirlar.append("")
    for k in KATLAR:
        satirlar.append(f"{k}: train listesinde {len(kat_klip[k])} klip, "
                        f"{len({vid(klip2kayit[p]) for p in kat_klip[k] if p in klip2kayit})} video")
    metin = "\n".join(satirlar)
    print(metin)
    if not a.kasitli_sizinti:
        (cikti / "sizinti_raporu.txt").write_text(metin + "\n", encoding="utf-8")
    sys.exit(0 if gecen == len(sonuclar) else 1)


if __name__ == "__main__":
    main()
