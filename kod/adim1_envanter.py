"""
ADIM 1 — Envanter ve mühürleme (ISO/IEC 27037 · SHA-256, FIPS 180-4)

Ne yapar:
  1. ucf_crime/ altındaki tüm .mp4 videoları bulur (13 suç sınıfı + Normal).
  2. Her videoyu SALT OKUNUR yapar (orijinal hiçbir aşamada değiştirilmez).
  3. SHA-256, boyut ve video bilgilerini (fps, kare sayısı, süre, çözünürlük, codec) çıkarır.
  4. manifest/videolar.csv ve manifest/ortam.json dosyalarını yazar;
     CSV'nin kendi SHA-256'sı ortam.json'a mühürlenir.

Çalıştırma (proje klasöründen):
    py kod/adim1_envanter.py               -> tüm videolar
    py kod/adim1_envanter.py --limit 5     -> deneme (manifest_deneme/ klasörüne yazar)
    py kod/adim1_envanter.py --dogrula     -> videoları manifestle yeniden karşılaştırır

Not: fps / kare sayısı / süre şimdilik OpenCV'nin okuduğu kapsayıcı (container)
bilgisidir. FFmpeg kurulunca ffprobe ile PTS tabanlı kesin değerler eklenecek.
"""
import argparse, csv, datetime, hashlib, json, os, platform, stat, sys
from collections import Counter
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
VIDEO_KOK = KOK / "ucf_crime"
ALANLAR = ["video_id", "sinif", "yol", "boyut_bayt", "sha256", "fps", "kare_sayisi",
           "sure_sn", "genislik", "yukseklik", "codec", "salt_okunur", "zaman"]


def sinif_bul(p):
    return "Normal" if p.parent.name.startswith("Normal") else p.parent.name


def sha256_dosya(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def salt_okunur_yap(p):
    os.chmod(p, stat.S_IREAD)
    return not os.access(p, os.W_OK)


def video_bilgisi(cv2, p):
    cap = cv2.VideoCapture(str(p))
    if not cap.isOpened():
        return {}
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    kod = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
    bilgi = {
        "fps": round(fps, 3),
        "kare_sayisi": n,
        "sure_sn": round(n / fps, 3) if fps else "",
        "genislik": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "yukseklik": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        "codec": "".join(chr((kod >> 8 * i) & 0xFF) for i in range(4)).strip("\x00 "),
    }
    cap.release()
    return bilgi


def zaman():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def calistir(limit, ekle=False):
    import cv2
    videolar = sorted(VIDEO_KOK.rglob("*.mp4"), key=lambda p: (sinif_bul(p), p.name))
    if limit:
        videolar = videolar[:limit]
    cikti = KOK / ("manifest_deneme" if limit else "manifest")
    cikti.mkdir(exist_ok=True)

    satirlar = []
    if ekle:
        # --ekle: mevcut kayıtlara dokunulmaz (mühürler korunur), yalnız yeni videolar eklenir.
        # Önce mevcut manifest doğrulanır; bozuksa ekleme yapılmaz.
        if dogrula(uyar=False):
            raise SystemExit("HATA: mevcut manifest doğrulanamadı, ekleme yapılmadı")
        satirlar = list(csv.DictReader(open(cikti / "videolar.csv", encoding="utf-8")))
        kayitli = {s["yol"] for s in satirlar}
        videolar = [p for p in videolar if p.relative_to(KOK).as_posix() not in kayitli]
    print(f"{len(videolar)} video işlenecek -> {cikti.name}/")

    for i, p in enumerate(videolar, 1):
        s = {"video_id": p.stem, "sinif": sinif_bul(p),
             "yol": p.relative_to(KOK).as_posix(), "boyut_bayt": p.stat().st_size,
             "salt_okunur": salt_okunur_yap(p)}
        s["sha256"] = sha256_dosya(p)
        s.update(video_bilgisi(cv2, p))
        s["zaman"] = zaman()
        satirlar.append(s)
        if i % 50 == 0 or i == len(videolar):
            print(f"[{i}/{len(videolar)}] {p.name}", flush=True)

    csv_yol = cikti / "videolar.csv"
    with open(csv_yol, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ALANLAR)
        w.writeheader()
        w.writerows(satirlar)

    kopya = Counter(s["sha256"] for s in satirlar)
    ortam = {
        "adim": "1 - envanter ve mühürleme",
        "olusturma_zamani": zaman(),
        "hash_algoritmasi": "SHA-256 (FIPS 180-4)",
        "python": sys.version.split()[0],
        "opencv": cv2.__version__,
        "isletim_sistemi": platform.platform(),
        "video_sayisi": len(satirlar),
        "sinif_sayilari": dict(sorted(Counter(s["sinif"] for s in satirlar).items())),
        "birebir_kopya_gruplari": [[s["yol"] for s in satirlar if s["sha256"] == h]
                                   for h, n in kopya.items() if n > 1],
        "okunamayan_videolar": [s["yol"] for s in satirlar if not s.get("fps")],
        "videolar_csv_sha256": sha256_dosya(csv_yol),
    }
    json.dump(ortam, open(cikti / "ortam.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(f"\nBitti: {len(satirlar)} video")
    print("Sınıflar:", ortam["sinif_sayilari"])
    print("Salt okunur:", sum(str(s["salt_okunur"]) == "True" for s in satirlar), "/", len(satirlar))
    print("Okunamayan:", ortam["okunamayan_videolar"] or "yok")
    print("Birebir kopya grupları:", ortam["birebir_kopya_gruplari"] or "yok")


def dogrula(uyar=True):
    cikti = KOK / "manifest"
    ortam = json.load(open(cikti / "ortam.json", encoding="utf-8"))
    hata = 0
    if sha256_dosya(cikti / "videolar.csv") != ortam["videolar_csv_sha256"]:
        print("HATA: videolar.csv değiştirilmiş (mühür tutmuyor)")
        hata += 1
    satirlar = list(csv.DictReader(open(cikti / "videolar.csv", encoding="utf-8")))
    for s in satirlar:
        p = KOK / s["yol"]
        if not p.exists():
            print("HATA: video yok:", s["yol"]); hata += 1
        elif sha256_dosya(p) != s["sha256"]:
            print("HATA: video değiştirilmiş:", s["yol"]); hata += 1
    kayitli = {s["yol"] for s in satirlar}
    yeni = [p.relative_to(KOK).as_posix() for p in VIDEO_KOK.rglob("*.mp4")
            if p.relative_to(KOK).as_posix() not in kayitli]
    for y in yeni if uyar else []:
        print("UYARI: manifestte olmayan video:", y)
    print(f"{len(satirlar)} video kontrol edildi: " + ("hepsi sağlam" if not hata else f"{hata} sorun"))
    return hata


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dogrula", action="store_true")
    ap.add_argument("--ekle", action="store_true", help="mevcut kayıtları koru, yalnız yeni videoları ekle")
    a = ap.parse_args()
    sys.exit(1 if dogrula() else 0) if a.dogrula else calistir(a.limit, a.ekle)
