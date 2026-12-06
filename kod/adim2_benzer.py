"""
ADIM 2 — Kopya ve görsel olarak benzer video kontrolü (sızıntı önleme)

Neden: Aynı olayın yeniden kodlanmış / kırpılmış / başka adla yüklenmiş kopyası
eğitimde, aslı testte olursa model cevabı önceden görmüş olur. SHA-256 yalnızca
birebir kopyayı yakalar; bu adım görsel benzerleri de yakalar.

Yöntem:
  1. Her videodan 2 saniyede bir kare alınır (en çok 400 kare; videolar sıralı okunur,
     orijinal piksel; video değiştirilmez). Çok karanlık / düz kareler atılır.
  2. Her kareye 64 bitlik algısal hash (pHash: 32x32 gri -> DCT -> 8x8 düşük frekans,
     medyan eşiği) hesaplanır.
  3. Her video çifti için: kısa videonun karelerinin kaçta kaçının diğer videoda
     Hamming mesafesi <= ESIK olan bir eşi var? (alt klip / kopya da yakalanır)
  4. Oran >= ADAY_ORAN olan çiftler aday listesine girer; her çift için yan yana
     kare görüntüleri ve bir inceleme sayfası (HTML) üretilir.
  5. Karar insanındır: manifest/benzer_adaylar.csv içindeki "karar" sütunu doldurulur
     (ayni_video / ayni_sahne / farkli). Gruplar Adım 3'te bu karara göre kurulur.

Çalıştırma (proje klasöründen):
    py kod/adim2_benzer.py               -> tüm videolar
    py kod/adim2_benzer.py --limit 60    -> deneme
"""
import argparse, csv, json, sys, time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parent.parent
MANIFEST = KOK / "manifest"
ADIM_SN = 2.0          # örnekleme aralığı
EN_COK_KARE = 400      # video başına üst sınır (çok uzun videolar için)
MIN_STD = 8.0          # bundan düz kareler (siyah ekran vb.) atılır
ESIK = 8               # 64 bitte en çok 8 bit fark = "aynı kare"
ADAY_ORAN = 0.5        # kısa videonun karelerinin en az yarısı eşleşirse aday


def phash(cv2, gri):
    k = cv2.resize(gri, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(k)[:8, :8].flatten()
    bitler = d[1:] > np.median(d[1:])          # DC bileşeni hariç 63 bit
    return int(np.packbits(np.concatenate([[False], bitler])).view(">u8")[0])


def video_hashleri(yol):
    import cv2
    cap = cv2.VideoCapture(str(KOK / yol))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    adim = max(1, round(fps * ADIM_SN))
    n_top = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if n_top and n_top / adim > EN_COK_KARE:
        adim = int(np.ceil(n_top / EN_COK_KARE))
    hashler, kareler, i = [], [], 0
    while cap.grab():
        if i % adim == 0:
            ok, kare = cap.retrieve()
            if ok:
                gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY)
                if gri.std() >= MIN_STD:
                    hashler.append(phash(cv2, gri))
                    kareler.append(i)
        i += 1
    cap.release()
    return yol, hashler, kareler


def benzerlik_matrisi(H, vid, V):
    """M[a,b] = a videosunun karelerinden b'de eşi olanların oranı."""
    sira = np.argsort(vid, kind="stable")
    H, vid = H[sira], vid[sira]
    baslar = np.searchsorted(vid, np.arange(V))
    bos = np.bincount(vid, minlength=V) == 0
    eslesen = np.zeros((V, V), dtype=np.int64)
    for i in range(0, len(H), 2000):
        d = np.bitwise_count(H[i:i + 2000, None] ^ H[None, :]).astype(np.uint8)
        enaz = np.minimum.reduceat(d, baslar, axis=1)        # her video için en yakın kare
        enaz[:, bos] = 255
        np.add.at(eslesen, vid[i:i + 2000], (enaz <= ESIK).astype(np.int64))
    sayi = np.bincount(vid, minlength=V).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        return eslesen / sayi[:, None], sayi


def yan_yana(cv2, yol_a, kare_a, yol_b, kare_b, hedef):
    """Her videodan 4 kare: üst satır A, alt satır B."""
    def dort(yol, kareler):
        cap = cv2.VideoCapture(str(KOK / yol))
        sec = [kareler[int(j)] for j in np.linspace(0, len(kareler) - 1, 4)] if kareler else []
        out = []
        for f in sec:
            cap.set(cv2.CAP_PROP_POS_FRAMES, f)
            ok, k = cap.read()
            out.append(cv2.resize(k, (320, 240)) if ok else np.zeros((240, 320, 3), np.uint8))
        cap.release()
        return np.hstack(out or [np.zeros((240, 1280, 3), np.uint8)])
    cv2.imwrite(str(hedef), np.vstack([dort(yol_a, kare_a), dort(yol_b, kare_b)]),
                [cv2.IMWRITE_JPEG_QUALITY, 80])


def calistir(limit):
    import cv2
    satirlar = list(csv.DictReader(open(MANIFEST / "videolar.csv", encoding="utf-8")))
    if limit:
        satirlar = satirlar[:limit]
    yollar = [s["yol"] for s in satirlar]
    sinif = {s["yol"]: s["sinif"] for s in satirlar}
    t = time.time()
    print(f"{len(yollar)} videodan kare hash'leri çıkarılıyor...", flush=True)
    sonuc = {}
    with Pool() as havuz:
        for j, (yol, h, k) in enumerate(havuz.imap_unordered(video_hashleri, yollar, chunksize=4), 1):
            sonuc[yol] = (h, k)
            if j % 100 == 0:
                print(f"  [{j}/{len(yollar)}] {time.time() - t:.0f} sn", flush=True)
    H = np.array([x for y in yollar for x in sonuc[y][0]], dtype=np.uint64)
    vid = np.array([i for i, y in enumerate(yollar) for _ in sonuc[y][0]], dtype=np.int64)
    print(f"{len(H)} kare hash'i; çiftler karşılaştırılıyor...", flush=True)
    M, sayi = benzerlik_matrisi(H, vid, len(yollar))

    adaylar = []
    for a in range(len(yollar)):
        for b in range(a + 1, len(yollar)):
            if not sayi[a] or not sayi[b]:
                continue
            kisa, uzun = (a, b) if sayi[a] <= sayi[b] else (b, a)
            oran = M[kisa, uzun]
            if oran >= ADAY_ORAN:
                adaylar.append((oran, M[uzun, kisa], yollar[kisa], yollar[uzun]))
    adaylar.sort(reverse=True)

    hedef_klasor = KOK / ("manifest_deneme" if limit else "manifest")
    gorsel = hedef_klasor / "benzer_inceleme"
    gorsel.mkdir(parents=True, exist_ok=True)
    kayit = []
    for n, (oran, ters, ka, ub) in enumerate(adaylar, 1):
        ad = f"cift_{n:03d}.jpg"
        yan_yana(cv2, ka, sonuc[ka][1], ub, sonuc[ub][1], gorsel / ad)
        kayit.append({"cift_no": n, "video_kisa": Path(ka).stem, "sinif_kisa": sinif[ka],
                      "video_uzun": Path(ub).stem, "sinif_uzun": sinif[ub],
                      "kisa_eslesme_orani": round(oran, 3), "uzun_eslesme_orani": round(ters, 3),
                      "kare_sayisi_kisa": int(sayi[yollar.index(ka)]),
                      "kare_sayisi_uzun": int(sayi[yollar.index(ub)]),
                      "gorsel": f"benzer_inceleme/{ad}", "karar": "", "not": ""})

    with open(hedef_klasor / "benzer_adaylar.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(kayit[0]) if kayit else ["cift_no"])
        w.writeheader(); w.writerows(kayit)
    html_yaz(hedef_klasor / "benzer_inceleme.html", kayit)
    json.dump({"adim": "2 - benzer video kontrolü", "yontem": "pHash 64 bit, DCT 32x32",
               "ornekleme_sn": ADIM_SN, "en_cok_kare": EN_COK_KARE, "min_std": MIN_STD,
               "hamming_esik": ESIK, "aday_oran": ADAY_ORAN, "video_sayisi": len(yollar),
               "kare_hash_sayisi": int(len(H)), "aday_cift_sayisi": len(kayit),
               "hash_alinamayan": [y for y in yollar if not sonuc[y][0]],
               "opencv": cv2.__version__, "numpy": np.__version__},
              open(hedef_klasor / "benzer_ayarlar.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\nBitti ({time.time() - t:.0f} sn): {len(kayit)} aday çift")
    for k in kayit[:40]:
        print(f"  #{k['cift_no']:3d} {k['video_kisa']:28s} {k['video_uzun']:28s} "
              f"oran {k['kisa_eslesme_orani']:.2f} / {k['uzun_eslesme_orani']:.2f}")


def html_yaz(yol, kayit):
    satir = "".join(
        f"<section><h3>Çift {k['cift_no']}: {k['video_kisa']} ({k['sinif_kisa']}) ↔ "
        f"{k['video_uzun']} ({k['sinif_uzun']})</h3><p>Kısa videonun karelerinin "
        f"<b>%{k['kisa_eslesme_orani'] * 100:.0f}</b>'i uzun videoda, uzun videonun "
        f"%{k['uzun_eslesme_orani'] * 100:.0f}'i kısa videoda bulundu. "
        f"Üst satır: {k['video_kisa']} · Alt satır: {k['video_uzun']}</p>"
        f"<img src='{k['gorsel']}' loading='lazy'></section>" for k in kayit)
    yol.write_text(
        "<!DOCTYPE html><html lang='tr'><meta charset='utf-8'><title>Benzer video incelemesi</title>"
        "<style>body{font:15px system-ui;max-width:1320px;margin:24px auto;padding:0 16px;color:#222}"
        "section{border-top:1px solid #ddd;padding:12px 0}img{width:100%;max-width:1280px}"
        "h3{margin:4px 0}p{margin:4px 0 8px}</style>"
        f"<h1>Benzer video incelemesi ({len(kayit)} aday çift)</h1>"
        "<p>Her çift için karar ver: <b>ayni_video</b> (aynı kayıt / alt klip), <b>ayni_sahne</b> "
        "(aynı kamera ama farklı olay), <b>farkli</b>. Kararları benzer_adaylar.csv dosyasının "
        "'karar' sütununa yaz.</p>" + satir, encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    calistir(ap.parse_args().limit)
