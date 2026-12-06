# -*- coding: utf-8 -*-
"""
Kat klasörlerini kurar: katlar/katN/{train,val,test}/<Sınıf>/

  train : suç videoları -> yalnızca olay klipleri (olay_klipleri/, o katta train olan videolar)
          Normal        -> tam video
  val   : tam video (suç + Normal)
  test  : tam video (suç + Normal)

Dosyalar KOPYALANMAZ, NTFS hardlink ile bağlanır: ek disk alanı kaplamaz, içerik
kaynakla birebir aynıdır (aynı dosya). Hardlink yapılamazsa betik durur; kopyaya
geri DÖNMEZ. Orijinaller ve klipler salt okunur tutulur.

Klip üretilemeyen train suç videoları (UCA_YOK, KELIME_ESLESMEDI ...) train'e
konmaz; katN_dosyalar.csv'de 'dislandi' olarak listelenir.

Ön koşul: olay_klipleri/ hash zinciri doğrulanmış ve olay_sizinti_testi geçmiş olmalı
(betik ikisini de kendisi çalıştırıp kontrol eder).

Kullanım:
  python kod/katlari_kur.py            # kur
  python kod/katlari_kur.py --sil      # katlar/ klasörünü orijinallerin korumasını bozmadan sil
"""
import argparse
import csv
import hashlib
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
BOLME = KOK / "bolme"
KLIP = Path(os.environ.get("OLAY_KLIP_DIZIN", KOK / "olay_klipleri"))
HEDEF = Path(os.environ.get("KATLAR_DIZIN", KOK / "katlar"))
KATLAR = ["kat1", "kat2", "kat3", "kat4"]
ROLLER = ["train", "val", "test"]


def liste(p):
    return [l.strip() for l in open(p, encoding="utf-8") if l.strip()]


def sha256_metin(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def goreli(p):
    p = Path(p)
    try:
        return p.relative_to(KOK).as_posix()
    except ValueError:
        return p.as_posix()


def salt_okunur(p):
    os.chmod(p, stat.S_IREAD)


def on_kosul():
    for komut, ad in ([sys.executable, str(KOK / "kod/olay_kayitlari.py"), "--verify", "--cikti", str(KLIP)], "hash zinciri"), \
                     ([sys.executable, str(KOK / "kod/olay_sizinti_testi.py"), "--cikti", str(KLIP)], "klip sızıntı testi"):
        r = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if r.returncode != 0:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise SystemExit(f"HATA: ön koşul başarısız ({ad}). Kat klasörleri kurulmadı.")
        print(f"  ön koşul GEÇTİ: {ad}")


def kur():
    if HEDEF.exists():
        raise SystemExit(f"HATA: {HEDEF} zaten var. Önce 'python kod/katlari_kur.py --sil' çalıştırın.")
    t0 = time.time()
    print("Ön koşullar kontrol ediliyor...")
    on_kosul()

    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    tablo = {r["video_id"]: r for r in csv.DictReader(open(BOLME / "bolme_tablosu.csv", encoding="utf-8-sig"))}
    kayitlar = [json.loads(l) for l in open(KLIP / "manifest_chain.jsonl", encoding="utf-8") if l.strip()]
    klipler = {}
    for r in kayitlar:
        klipler.setdefault(Path(r["orijinal_video"]).stem, []).append(r)
    neden = {}
    for l in open(KLIP / "etiketsiz.txt", encoding="utf-8"):
        p = [x.strip() for x in l.split("|")]
        if len(p) == 3:
            neden[p[1]] = p[2]

    # Klipler de salt okunur olsun (kanıt bütünlüğü)
    for r in kayitlar:
        salt_okunur(KLIP / r["klip_dosyasi"])

    HEDEF.mkdir()
    ozet = {"olusturma_zamani": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "yontem": "NTFS hardlink (kopya yok)",
            "girdi_sha256": {p: sha256_metin(KOK / p) for p in
                             ["bolme/bolme_tablosu.csv", "olay_klipleri/manifest_chain.jsonl"] +
                             [f"bolme/{k}_{r}.txt" for k in KATLAR for r in ROLLER]},
            "katlar": {}}

    for k in KATLAR:
        satirlar, sayim = [], {}
        for rol in ROLLER:
            for vid in liste(BOLME / f"{k}_{rol}.txt"):
                sinif = tablo[vid]["sinif"]
                kaynak_video = KOK / videolar[vid]["yol"]
                if rol == "train" and sinif != "Normal":
                    kl = klipler.get(vid, [])
                    if not kl:
                        satirlar.append({"rol": rol, "sinif": sinif, "video_id": vid, "tur": "dislandi",
                                         "dosya": "", "kaynak": "", "sha256": "", "kayit_id": "",
                                         "not": neden.get(vid, "klip yok")})
                        sayim[f"{rol}_dislandi"] = sayim.get(f"{rol}_dislandi", 0) + 1
                        continue
                    ogeler = [(KLIP / r["klip_dosyasi"], r["klip_sha256"], r["kayit_id"], "klip") for r in kl]
                else:
                    ogeler = [(kaynak_video, videolar[vid]["sha256"], "", "tam_video")]
                for kaynak, sha, kid, tur in ogeler:
                    hedef = HEDEF / k / rol / sinif / kaynak.name
                    hedef.parent.mkdir(parents=True, exist_ok=True)
                    os.link(kaynak, hedef)              # hardlink; olmazsa hata verir, kopyalamaz
                    if not os.path.samefile(kaynak, hedef):
                        raise SystemExit(f"HATA: {hedef} kaynağıyla aynı dosya değil")
                    satirlar.append({"rol": rol, "sinif": sinif, "video_id": vid, "tur": tur,
                                     "dosya": hedef.relative_to(HEDEF / k).as_posix(),
                                     "kaynak": goreli(kaynak),
                                     "sha256": sha, "kayit_id": kid, "not": ""})
                    sayim[f"{rol}_{tur}"] = sayim.get(f"{rol}_{tur}", 0) + 1
        csv_yol = HEDEF / k / f"{k}_dosyalar.csv"
        with open(csv_yol, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(satirlar[0].keys()))
            w.writeheader()
            w.writerows(satirlar)
        ozet["katlar"][k] = {"sayilar": sayim, "dosyalar_csv_sha256": sha256_metin(csv_yol)}
        print(f"  {k}: " + ", ".join(f"{a}={b}" for a, b in sorted(sayim.items())))

    with open(HEDEF / "katlar_manifest.json", "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)
    print(f"Kuruldu: {HEDEF}  ({time.time() - t0:.0f} sn)")


def sil():
    """Hardlink'leri siler; salt okunur özniteliği dosyaya (dolayısıyla orijinale) ait olduğu için
    her silmeden sonra kaynak yeniden salt okunur yapılır."""
    if not HEDEF.exists():
        print("katlar/ yok, silinecek bir şey yok.")
        return
    n = 0
    for k in KATLAR:
        csv_yol = HEDEF / k / f"{k}_dosyalar.csv"
        kaynaklar = {}
        if csv_yol.exists():
            for r in csv.DictReader(open(csv_yol, encoding="utf-8-sig")):
                if r["dosya"]:
                    kaynaklar[(HEDEF / k / r["dosya"]).resolve()] = KOK / r["kaynak"]
        for p in sorted((HEDEF / k).rglob("*"), reverse=True):
            if p.is_file():
                os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
                os.remove(p)
                kaynak = kaynaklar.get(p.resolve())
                if kaynak and kaynak.exists():
                    salt_okunur(kaynak)
                n += 1
    for p in sorted(HEDEF.rglob("*"), reverse=True):
        if p.is_file():
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
            p.unlink()
        else:
            p.rmdir()
    HEDEF.rmdir()
    # Güvenlik: tüm orijinaller ve klipler salt okunur mu?
    acik = [p for d in (KOK / "ucf_crime", KLIP / "clips") for p in d.rglob("*.mp4") if os.access(p, os.W_OK)]
    for p in acik:
        salt_okunur(p)
    print(f"{n} link silindi. Orijinaller korunuyor (yeniden korunan: {len(acik)}).")


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sil", action="store_true")
    a = ap.parse_args()
    if a.sil:
        sil()
        return
    onceden_vardi = HEDEF.exists()
    try:
        kur()
    except BaseException:
        if not onceden_vardi and HEDEF.exists():
            print("HATA oluştu: yarım kalan katlar/ klasörü temizleniyor...")
            sil()
        raise


if __name__ == "__main__":
    main()
