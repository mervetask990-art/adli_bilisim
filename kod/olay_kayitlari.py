# -*- coding: utf-8 -*-
"""
olay_kayitlari.py — UCA zaman aralıkları + 3 düzeyli anahtar kelime kurallarıyla
referans suç klipleri üretir (YALNIZCA EĞİTİM VİDEOLARI).

Kapsam (sızıntı önleme, PLAN.md kural 4):
  * Yalnızca 13 suç sınıfı; Normal videolara dokunulmaz.
  * Yalnızca en az bir katta 'train' rolü olan videolar kesilir
    (bolme/bolme_tablosu.csv). Hiçbir katta train olmayan videolar
    (yalnız test / val / dışarıda) işlenmez, olduğu gibi bırakılır.
  * Her klibin kayıt satırında 4 kattaki rolü yazılır; klip yalnızca
    videonun 'train' olduğu katlarda kullanılır (katN_train_klipler.txt).
  * Val ve test videoları modelde TAM VİDEO olarak kullanılır.

Olay tespiti için hiçbir yapay zekâ / görüntü işleme modeli kullanılmaz.
OpenCV yalnızca FPS okumak ve kareleri kopyalayıp yazmak için kullanılır.

Kullanım:
  python kod/olay_kayitlari.py                 # tam çalıştırma
  python kod/olay_kayitlari.py --verify        # hash zincirini doğrula
  python kod/olay_kayitlari.py --verify --orijinal   # + orijinal videoları yeniden hash'le
  python kod/olay_kayitlari.py --sinif Abuse --max-video 3 --cikti <klasör>   # deneme
"""
import argparse
import collections
import csv
import hashlib
import json
import os
import random
import re
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
UCA_DIZIN = KOK / "Surveillance-Video-Understanding-main" / "Surveillance-Video-Understanding-main" / "UCF Annotation" / "json"
UCA_GECERLI = ["UCFCrime_Train.json", "UCFCrime_Val.json", "UCFCrime_Test.json"]
UCA_BOZUK = "revised_en_UCFCrime_Train.json"
VIDEO_KOK = KOK / "ucf_crime"
BOLME_TABLOSU = KOK / "bolme" / "bolme_tablosu.csv"
VARSAYILAN_CIKTI = KOK / "olay_klipleri"
TOHUM = 2026
KATLAR = ["kat1", "kat2", "kat3", "kat4"]

SINIFLAR = ["Abuse", "Arrest", "Arson", "Assault", "Burglary", "Explosion", "Fighting",
            "RoadAccidents", "Robbery", "Shooting", "Shoplifting", "Stealing", "Vandalism"]
# Görev tanımındaki UCA'lı video sayıları (toplam 944) — kontrol amaçlı
BEKLENEN_UCA = {"Abuse": 50, "Arrest": 50, "Arson": 50, "Assault": 48, "Burglary": 100,
                "Explosion": 50, "Fighting": 50, "RoadAccidents": 148, "Robbery": 149,
                "Shooting": 50, "Shoplifting": 50, "Stealing": 100, "Vandalism": 49}

BIRLESTIRME_BOSLUK = 2.0   # boşluk < 2.0 sn ise birleştir
PAY = 1.0                  # baş/son pay
MIN_SURE = 1.0             # < 1.0 sn klipler elenir

# ----------------------------------------------------------------- CONFIG
DUZEY1 = {
    "Abuse": ["hit", "pushed", "held", "pulled", "kicked", "slapped", "grabbed"],
    "Arrest": ["police", "policeman", "officers", "pressed", "controlled", "handcuffed"],
    "Arson": ["fire", "gasoline", "lit", "burning", "poured", "set fire", "smoke"],
    "Assault": ["beat", "beaten", "beating", "knocked", "punched", "injured", "stick"],
    "Burglary": ["entered", "took", "items", "glass", "cabinet", "cash", "broke", "climbed", "pry"],
    "Explosion": ["smoke", "explosion", "fire", "exploded", "flame", "burst", "sparks"],
    "Fighting": ["knocked", "fight", "beat", "pushed", "punched", "struggled", "fought", "dispute"],
    "RoadAccidents": ["hit", "collided", "knocked", "accident"],
    "Robbery": ["gun", "money", "cashier", "threatened", "pointed", "handed", "knife", "drawer"],
    "Shooting": ["gun", "shot", "fell", "raised", "pointed", "shooting", "pistol"],
    "Shoplifting": ["put", "took", "bag", "shelf", "pocket", "stuffed"],
    "Stealing": ["opened", "drove", "motorcycle", "started", "rode", "tinkering", "pry"],
    "Vandalism": ["threw", "kicked", "smashed", "spray", "liquid", "painting"],
}
DUZEY2 = {
    "Abuse": ["abuse", "abused", "slap", "kick", "kicking", "punch", "punched", "punching", "beat",
              "beating", "hitting", "dragged", "drag", "choked", "strangled", "attack", "attacked",
              "bullied", "hurt", "mistreated", "knocked", "threw", "thrown"],
    "Arrest": ["arrest", "arrested", "cop", "cops", "officer", "handcuff", "handcuffs", "detained",
               "subdued", "pinned", "searched", "escorted", "police car", "patrol car", "caught",
               "chased", "restrained"],
    "Arson": ["burn", "burned", "burnt", "flames", "flame", "ignite", "ignited", "lighter", "blaze",
              "arson", "torch", "fuel", "set on fire", "on fire", "caught fire"],
    "Assault": ["attack", "attacked", "assault", "assaulted", "hit", "punch", "kick", "kicked",
                "stabbed", "slapped", "struck", "pushed", "beat up", "knocked down", "fell"],
    "Burglary": ["break in", "broke into", "broken", "smash", "smashed", "pried", "crowbar", "steal",
                 "stole", "stolen", "rob", "robbed", "sneaked", "sneak", "ransacked", "searched",
                 "carried", "window", "safe"],
    "Explosion": ["explode", "blast", "blew up", "burning", "debris", "flash", "fireball",
                  "detonated", "shock wave", "collapsed", "flames"],
    "Fighting": ["fighting", "fights", "punch", "kick", "kicked", "hit", "hitting", "scuffle",
                 "brawl", "wrestled", "grappled", "beating", "attack", "attacked", "scuffled",
                 "quarrel", "conflict", "slapped"],
    "RoadAccidents": ["crash", "crashed", "collision", "collide", "vehicle", "overturned",
                      "rolled over", "ran over", "bumped", "rear-ended", "skid", "skidded",
                      "pedestrian", "flew", "fell"],
    "Robbery": ["rob", "robbed", "robbery", "robber", "weapon", "pistol", "register", "grabbed",
                "snatched", "steal", "stole", "demanded", "forced", "threaten", "masked", "mask"],
    "Shooting": ["shoot", "shoots", "fired", "firing", "rifle", "weapon", "bullet", "gunshot",
                 "killed", "wounded", "collapsed", "aimed"],
    "Shoplifting": ["steal", "stole", "stealing", "conceal", "concealed", "hide", "hid", "hidden",
                    "pocketed", "slipped", "tucked", "shoplift", "merchandise", "goods",
                    "without paying", "clothes"],
    "Stealing": ["steal", "stole", "stolen", "theft", "thief", "unlock", "unlocked", "rode away",
                 "drove away", "took away", "carried away", "pushed away", "bike", "bicycle",
                 "car", "vehicle", "sneak"],
    "Vandalism": ["smash", "shatter", "shattered", "broke", "break", "destroy", "destroyed",
                  "damage", "damaged", "graffiti", "sprayed", "kick", "knocked over",
                  "overturned", "scratched"],
}
DUZEY3 = ["hit", "punch", "kick", "beat", "attack", "strike",
          "gun", "knife", "weapon", "shoot", "shot",
          "steal", "stole", "take", "took", "grab", "snatch",
          "break", "broke", "smash", "destroy", "damage",
          "fire", "burn", "smoke", "explode"]


def desen(kelimeler):
    parcalar = [r"\s+".join(re.escape(p) for p in k.lower().split()) for k in kelimeler]
    return re.compile(r"\b(?:" + "|".join(parcalar) + r")\b")


DESENLER = {s: [desen(DUZEY1[s]), desen(DUZEY2[s]), desen(DUZEY3)] for s in SINIFLAR}


# ----------------------------------------------------------------- yardımcılar
def sha256_dosya(yol, blok=1 << 20):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(blok), b""):
            h.update(parca)
    return h.hexdigest()


def kayit_hash(kayit):
    govde = {k: v for k, v in kayit.items() if k != "kayit_hash"}
    metin = json.dumps(govde, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def uca_yukle():
    dosyalar = sorted(p.name for p in UCA_DIZIN.glob("*.json"))
    print(f"UCA klasöründe {len(dosyalar)} JSON var: {', '.join(dosyalar)}")
    if UCA_BOZUK in dosyalar:
        print(f"  ATLANDI (bozuk): {UCA_BOZUK}")
    uca, okunan = {}, 0
    for ad in UCA_GECERLI:
        with open(UCA_DIZIN / ad, encoding="utf-8") as f:
            d = json.load(f)
        okunan += 1
        for k, v in d.items():
            if k in uca:
                raise SystemExit(f"HATA: {k} birden fazla UCA dosyasında var")
            uca[k] = v
        print(f"  okundu: {ad} ({len(d)} video)")
    print(f"İşlenen UCA dosyası: {okunan} / {len(UCA_GECERLI)}  — toplam {len(uca)} video kaydı")
    return uca


def bolme_yukle():
    roller = {}
    with open(BOLME_TABLOSU, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            roller[r["video_id"]] = {k: r[k] for k in KATLAR}
    return roller


def videolari_bul():
    v = {}
    for s in SINIFLAR:
        for yol in sorted(VIDEO_KOK.glob(f"Anomaly-Videos-Part-*/{s}/*.mp4")):
            v[yol.stem] = (s, yol)
    return v


def cumle_sec(sinif, kayit):
    """Cascade: ilk eşleşen düzeyin cümle indekslerini döndürür."""
    cumleler = [c.lower() for c in kayit["sentences"]]
    for duzey, d in enumerate(DESENLER[sinif], start=1):
        sec = [i for i, c in enumerate(cumleler) if d.search(c)]
        if sec:
            return duzey, sec
    return 0, []


def araliklari_hesapla(kayit, secili, T):
    """Birleştir (<2.0 sn), ±1.0 sn pay, <1.0 sn ele. [(bas, bit, [cumle_idx...])]"""
    ham = sorted((float(kayit["timestamps"][i][0]), float(kayit["timestamps"][i][1]), i)
                 for i in secili)
    gruplar = []
    for b, e, i in ham:
        if e < b:
            b, e = e, b
        if gruplar and b - gruplar[-1][1] < BIRLESTIRME_BOSLUK:
            g = gruplar[-1]
            g[1] = max(g[1], e)
            g[2].append(i)
        else:
            gruplar.append([b, e, [i]])
    sonuc, elenen = [], 0
    for b, e, idx in gruplar:
        b2 = max(0.0, b - PAY)
        e2 = min(T, e + PAY)
        if e2 - b2 < MIN_SURE:
            elenen += 1
            continue
        sonuc.append((round(b2, 3), round(e2, 3), sorted(idx)))
    return sonuc, elenen


def klipleri_kes(cv2, yol, fps, kare_sayisi, araliklar, hedefler):
    """Videoyu bir kez sırayla okuyup tüm klipleri yazar. Her klip için yazılan kare sayısı."""
    cap = cv2.VideoCapture(str(yol))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    pencereler = []
    for (bk, bitk), hedef in zip(araliklar, hedefler):
        hedef.parent.mkdir(parents=True, exist_ok=True)
        pencereler.append([bk, bitk, cv2.VideoWriter(str(hedef), fourcc, fps, (w, h)), 0])
    son = max(p[1] for p in pencereler)
    i = 0
    while i < son:
        lazim = any(p[0] <= i < p[1] for p in pencereler)
        if lazim:
            ok, kare = cap.read()
            if not ok:
                break
            for p in pencereler:
                if p[0] <= i < p[1]:
                    p[2].write(kare)
                    p[3] += 1
        else:
            if not cap.grab():
                break
        i += 1
    for p in pencereler:
        p[2].release()
    cap.release()
    return [p[3] for p in pencereler]


# ----------------------------------------------------------------- ana akış
def calistir(args):
    import cv2
    cikti = Path(args.cikti).resolve()
    zincir = cikti / "manifest_chain.jsonl"
    if zincir.exists():
        raise SystemExit(f"HATA: {zincir} zaten var. Zinciri bozmamak için eski çıktı "
                         f"klasörünü silip yeniden çalıştırın.")
    cikti.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    uca = uca_yukle()
    roller = bolme_yukle()
    videolar = videolari_bul()
    print(f"Diskte {len(videolar)} suç videosu bulundu (Normal hariç).")

    # UCA'lı video sayıları kontrolü (görev tanımı: 944)
    uca_sayim = collections.Counter(s for vid, (s, _) in videolar.items() if vid in uca)
    print(f"UCA kaydı olan suç videosu: {sum(uca_sayim.values())} (beklenen 944)")
    for s in SINIFLAR:
        if uca_sayim[s] != BEKLENEN_UCA[s]:
            print(f"  UYARI: {s} UCA'lı video {uca_sayim[s]}, beklenen {BEKLENEN_UCA[s]}")

    # Kapsam: en az bir katta train olan videolar
    kapsam, dokunulmayan = [], []
    for vid in sorted(videolar):
        s, yol = videolar[vid]
        r = roller.get(vid)
        if r is None:
            raise SystemExit(f"HATA: {vid} bolme_tablosu.csv içinde yok")
        if "train" in r.values():
            kapsam.append(vid)
        else:
            dokunulmayan.append(vid)
    if args.sinif:
        kapsam = [v for v in kapsam if videolar[v][0] == args.sinif]
    if args.max_video:
        sayac = collections.Counter()
        secilen = []
        for v in kapsam:
            s = videolar[v][0]
            if sayac[s] < args.max_video:
                secilen.append(v)
                sayac[s] += 1
        kapsam = secilen
    print(f"Kapsam: {len(kapsam)} video (en az bir katta train). "
          f"Dokunulmayan (hiçbir katta train değil): {len(dokunulmayan)}")

    istat = {s: collections.Counter() for s in SINIFLAR}
    etiketsiz, atlanan_cumleler, kayitlar = [], collections.defaultdict(list), []
    onceki = "0" * 64
    kat_listeleri = {k: [] for k in KATLAR}

    with open(zincir, "w", encoding="utf-8", newline="\n") as zf:
        for n, vid in enumerate(kapsam, 1):
            s, yol = videolar[vid]
            istat[s]["video"] += 1
            if n % 25 == 0 or n == len(kapsam):
                print(f"  [{n}/{len(kapsam)}] {vid}  ({time.time() - t0:.0f} sn)", flush=True)

            if vid not in uca:
                etiketsiz.append((s, vid, "UCA_YOK"))
                istat[s]["atlanan"] += 1
                continue
            kayit = uca[vid]
            duzey, secili = cumle_sec(s, kayit)
            if duzey == 0:
                etiketsiz.append((s, vid, "KELIME_ESLESMEDI"))
                atlanan_cumleler[s].append((vid, kayit["sentences"]))
                istat[s]["atlanan"] += 1
                continue

            cap = cv2.VideoCapture(str(yol))
            fps = cap.get(cv2.CAP_PROP_FPS) if cap.isOpened() else 0
            kare_sayisi = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap.isOpened() else 0
            cap.release()
            if not fps or fps <= 0 or kare_sayisi <= 0:
                etiketsiz.append((s, vid, "VIDEO_BOZUK"))
                istat[s]["atlanan"] += 1
                continue
            T = kare_sayisi / fps

            araliklar, _ = araliklari_hesapla(kayit, secili, T)
            if not araliklar:
                etiketsiz.append((s, vid, "KISA_ARALIK_ELENDI"))
                istat[s]["atlanan"] += 1
                continue

            kare_ar = []
            for b, e, _ in araliklar:
                bk = int(round(b * fps))
                ek = min(int(round(e * fps)), kare_sayisi)   # bitis_kare: hariç (exclusive)
                kare_ar.append((bk, ek))
            hedefler = [cikti / "clips" / s / f"{vid}_clip_{i:02d}.mp4"
                        for i in range(1, len(araliklar) + 1)]
            yazilan = klipleri_kes(cv2, yol, fps, kare_sayisi, kare_ar, hedefler)

            orj_sha = sha256_dosya(yol)
            uretilen = 0
            for (b, e, idx), (bk, ek), hedef, nk in zip(araliklar, kare_ar, hedefler, yazilan):
                if nk == 0:
                    hedef.unlink(missing_ok=True)
                    continue
                gercek_ek = bk + nk
                r = {
                    "kayit_id": f"K{len(kayitlar) + 1:06d}",
                    "sinif": s,
                    "eslesme_duzeyi": duzey,
                    "orijinal_video": yol.relative_to(KOK).as_posix(),
                    "klip_dosyasi": hedef.relative_to(cikti).as_posix(),
                    "baslangic_sn": b,
                    "bitis_sn": round(min(e, gercek_ek / fps), 3),
                    "baslangic_kare": bk,
                    "bitis_kare": gercek_ek,
                    "fps": round(fps, 6),
                    "tetikleyen_cumleler": [{"idx": i,
                                             "zaman": [float(x) for x in kayit["timestamps"][i]],
                                             "cumle": kayit["sentences"][i]} for i in idx],
                    "kat_rolleri": roller[vid],
                    "orijinal_video_sha256": orj_sha,
                    "klip_sha256": sha256_dosya(hedef),
                    "onceki_kayit_hash": onceki,
                }
                r["kayit_hash"] = kayit_hash(r)
                onceki = r["kayit_hash"]
                zf.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
                kayitlar.append(r)
                uretilen += 1
                istat[s]["klip"] += 1
                istat[s][f"d{duzey}"] += 1
                for k in KATLAR:
                    if roller[vid][k] == "train":
                        kat_listeleri[k].append(r["klip_dosyasi"])
            if uretilen == 0:
                etiketsiz.append((s, vid, "VIDEO_BOZUK"))
                istat[s]["atlanan"] += 1
            else:
                istat[s]["klipli_video"] += 1

    # ---- etiketsiz.txt
    with open(cikti / "etiketsiz.txt", "w", encoding="utf-8") as f:
        for s, vid, neden in etiketsiz:
            f.write(f"{s} | {vid} | {neden}\n")
    # ---- dokunulmayanlar.txt (kapsam dışı)
    with open(cikti / "dokunulmayanlar.txt", "w", encoding="utf-8") as f:
        f.write("# Hiçbir katta train olmayan suç videoları: kesilmedi, tam video olarak kalır.\n")
        f.write("# video_id | sinif | kat1 | kat2 | kat3 | kat4\n")
        for vid in dokunulmayan:
            r = roller[vid]
            f.write(f"{vid} | {videolar[vid][0]} | " + " | ".join(r[k] for k in KATLAR) + "\n")
    # ---- atlanan_cumleler.txt
    with open(cikti / "atlanan_cumleler.txt", "w", encoding="utf-8") as f:
        for s in SINIFLAR:
            if not atlanan_cumleler[s]:
                continue
            f.write(f"===== {s} =====\n")
            for vid, cumleler in atlanan_cumleler[s]:
                f.write(f"--- {vid}\n")
                for c in cumleler:
                    f.write(f"    {c}\n")
            f.write("\n")
    # ---- katN_train_klipler.txt
    for k in KATLAR:
        with open(cikti / f"{k}_train_klipler.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(kat_listeleri[k]) + ("\n" if kat_listeleri[k] else ""))
    # ---- audit_sample.csv
    rnd = random.Random(TOHUM)
    with open(cikti / "audit_sample.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kayit_id", "sinif", "eslesme_duzeyi", "klip_dosyasi", "baslangic_sn",
                    "bitis_sn", "tetikleyen_cumleler", "dogru_mu (1/0)"])
        for s in SINIFLAR:
            havuz = [r for r in kayitlar if r["sinif"] == s]
            for r in sorted(rnd.sample(havuz, min(10, len(havuz))), key=lambda x: x["kayit_id"]):
                w.writerow([r["kayit_id"], s, r["eslesme_duzeyi"], r["klip_dosyasi"],
                            r["baslangic_sn"], r["bitis_sn"],
                            " || ".join(t["cumle"] for t in r["tetikleyen_cumleler"]), ""])

    # ---- özet
    neden_say = collections.Counter(n for _, _, n in etiketsiz)
    tablo = {}
    for s in SINIFLAR:
        c = istat[s]
        tablo[s] = {"toplam_video": c["video"], "klip": c["klip"], "duzey1": c["d1"],
                    "duzey2": c["d2"], "duzey3": c["d3"], "atlanan_video": c["atlanan"]}
    top = {k: sum(t[k] for t in tablo.values()) for k in
           ["toplam_video", "klip", "duzey1", "duzey2", "duzey3", "atlanan_video"]}
    ozet = {
        "zaman": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "sure_sn": round(time.time() - t0, 1),
        "kapsam": "13 suç sınıfı, en az bir katta train olan videolar (Normal hariç)",
        "uca_dosyalari_islenen": UCA_GECERLI,
        "uca_dosyasi_atlanan": UCA_BOZUK,
        "uca_kayitli_suc_videosu": sum(uca_sayim.values()),
        "kapsamdaki_video": len(kapsam),
        "dokunulmayan_video": len(dokunulmayan),
        "parametreler": {"birlestirme_bosluk_sn": BIRLESTIRME_BOSLUK, "pay_sn": PAY,
                         "min_sure_sn": MIN_SURE, "bitis_kare": "hariç (exclusive)",
                         "codec": "mp4v (OpenCV VideoWriter)", "tohum": TOHUM},
        "siniflar": tablo,
        "toplam": top,
        "atlanma_nedenleri": dict(neden_say),
        "kat_train_klip_sayisi": {k: len(v) for k, v in kat_listeleri.items()},
        "zincir_son_hash": onceki,
        "opencv": cv2.__version__,
        "python": sys.version.split()[0],
    }
    with open(cikti / "summary_report.json", "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)

    bas = f"{'Sınıf':<14}{'Video':>7}{'Klip':>7}{'D1':>6}{'D2':>6}{'D3':>6}{'Atlanan':>9}"
    print("\n" + bas + "\n" + "-" * len(bas))
    for s, t in list(tablo.items()) + [("TOPLAM", top)]:
        if s == "TOPLAM":
            print("-" * len(bas))
        print(f"{s:<14}{t['toplam_video']:>7}{t['klip']:>7}{t['duzey1']:>6}{t['duzey2']:>6}"
              f"{t['duzey3']:>6}{t['atlanan_video']:>9}")
    print(f"\nAtlanma nedenleri: {dict(neden_say) or 'yok'}")
    print("Katlara göre train klip sayısı: " +
          ", ".join(f"{k}={len(v)}" for k, v in kat_listeleri.items()))
    print(f"Çıktı: {cikti}   ({time.time() - t0:.0f} sn)")


def dogrula(args):
    cikti = Path(args.cikti).resolve()
    zincir = cikti / "manifest_chain.jsonl"
    if not zincir.exists():
        raise SystemExit(f"HATA: {zincir} yok")
    hatalar, onceki, n = [], "0" * 64, 0
    orj_cache = {}
    with open(zincir, encoding="utf-8") as f:
        for satir_no, satir in enumerate(f, 1):
            if not satir.strip():
                continue
            r = json.loads(satir)
            n += 1
            if r.get("onceki_kayit_hash") != onceki:
                hatalar.append(f"satır {satir_no} {r.get('kayit_id')}: zincir kopuk")
            if kayit_hash(r) != r.get("kayit_hash"):
                hatalar.append(f"satır {satir_no} {r.get('kayit_id')}: kayıt içeriği değişmiş")
            klip = cikti / r["klip_dosyasi"]
            if not klip.exists():
                hatalar.append(f"{r['kayit_id']}: klip yok ({r['klip_dosyasi']})")
            elif sha256_dosya(klip) != r["klip_sha256"]:
                hatalar.append(f"{r['kayit_id']}: klip SHA-256 uyuşmuyor")
            if args.orijinal:
                o = r["orijinal_video"]
                if o not in orj_cache:
                    orj_cache[o] = sha256_dosya(KOK / o)
                if orj_cache[o] != r["orijinal_video_sha256"]:
                    hatalar.append(f"{r['kayit_id']}: orijinal video SHA-256 uyuşmuyor ({o})")
            onceki = r.get("kayit_hash")
    ozet_yol = cikti / "summary_report.json"
    if ozet_yol.exists():
        son = json.load(open(ozet_yol, encoding="utf-8")).get("zincir_son_hash")
        if son != onceki:
            hatalar.append("summary_report.json'daki son hash zincirin sonuyla uyuşmuyor "
                           "(satır silinmiş/eklenmiş olabilir)")
    print(f"Doğrulanan kayıt: {n}" + ("  (+ orijinal videolar)" if args.orijinal else ""))
    if hatalar:
        print(f"DOĞRULAMA BAŞARISIZ — {len(hatalar)} hata:")
        for h in hatalar[:50]:
            print("  " + h)
        sys.exit(1)
    print("DOĞRULAMA BAŞARILI — hash zinciri ve tüm klipler sağlam.")


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cikti", default=str(VARSAYILAN_CIKTI), help="çıktı klasörü")
    p.add_argument("--verify", action="store_true", help="hash zincirini doğrula")
    p.add_argument("--orijinal", action="store_true", help="--verify ile orijinal videoları da hash'le")
    p.add_argument("--sinif", choices=SINIFLAR, help="deneme: yalnız bu sınıf")
    p.add_argument("--max-video", type=int, default=0, help="deneme: sınıf başına en çok N video")
    args = p.parse_args()
    if args.verify:
        dogrula(args)
    else:
        calistir(args)


if __name__ == "__main__":
    main()
