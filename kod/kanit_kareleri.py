"""Kanıt kareleri (Öneri formu H1, PLAN adım 8).

Her video için bir "kanıt karesi havuzu" çıkarır:
  * Kareler FFmpeg ile ORİJİNAL videodan çözülür; arada yeniden kodlama yoktur.
    PNG kayıpsızdır: çözülen piksel değerleri birebir saklanır.
  * Zaman PTS'den alınır (showinfo filtresi). kare_no = çözülen karenin sırası (0'dan).
  * Seçim etiket ve UCA kullanmaz: (a) eşit aralık (her ESIT_ARALIK sn),
    (b) MOG2 hareket tepe noktaları. Bu yüzden train / val / test için aynı ön işleme
    uygulanır; seçimden sızıntı olmaz. Suç ve Normal videolar da aynı işlemden geçer.
  * Her kare iki özetle mühürlenir: PNG dosyasının SHA-256'sı ve çözülmüş piksellerin
    SHA-256'sı (yeniden çözüp karşılaştırarak "yeniden kodlanmadı" kanıtlanır).

Çıktılar:
  veri/kareler/<Sınıf>/<video_id>/f<kare_no>.png
  veri/kareler/<Sınıf>/<video_id>/kareler.csv     (video başına; yarıda kalırsa kaldığı yerden sürer)
  manifest/kareler.csv                            (hepsinin birleşimi, --birlestir)
  manifest/kareler_ayarlar.json                   (FFmpeg sürümü ve parametreler)

Kullanım:
  python kod/kanit_kareleri.py --dene 2            # her sınıftan 2 video
  python kod/kanit_kareleri.py                     # tümü (biteni atlar), sonra birleştirir
  python kod/kanit_kareleri.py --dogrula           # tüm PNG'lerin SHA-256'sını yeniden hesapla
  python kod/kanit_kareleri.py --yeniden-coz 30    # 30 videoyu yeniden çöz, piksel özetlerini karşılaştır
"""
import argparse, csv, hashlib, json, os, re, stat, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
KOK = Path(__file__).resolve().parent.parent
VIDEOLAR = KOK / "manifest" / "videolar.csv"
KARE_DIZIN = KOK / "veri" / "kareler"
MANIFEST = KOK / "manifest" / "kareler.csv"
AYARLAR = KOK / "manifest" / "kareler_ayarlar.json"

ADIM = 3              # MOG2 için her 3. kare çözülür (30 fps → 10 fps); orijinal kare_no korunur
ESIT_ARALIK = 2.0     # sn; UCA olaylarının %95'i ≥ 1,8 sn
MOG2 = dict(history=300, varThreshold=16, detectShadows=False)
MOG2_KUCUK = (160, 120)
ISINMA_SN = 2.0       # MOG2 arka plan öğrenirken ilk saniyeler tepe sayılmaz
TEPE_ESIK = 0.01      # ön plan oranı (kare alanının %1'i)
TEPE_ARALIK = 1.0     # sn; iki MOG2 tepesi arası en az
TEPE_YOGUNLUK = 4.0   # en fazla her 4 sn'ye 1 MOG2 tepesi
ALANLAR = ["video_id", "sinif", "kare_no", "pts", "pts_sn", "time_base", "secim", "mog2_oran",
           "dosya", "dosya_sha256", "piksel_sha256", "video_sha256"]


def sha256_dosya(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ffmpeg_surum():
    return subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0]


def coz(yol, gen, yuk, kareler=None):
    """Orijinal videoyu çözer; (kare_no, pts, pts_sn, time_base, bgr) üretir.
    kareler=None ise her ADIM. kare; aksi halde yalnız verilen kare_no'lar."""
    if kareler is None:
        sec = f"not(mod(n\\,{ADIM}))"
    else:
        sec = "+".join(f"eq(n\\,{k})" for k in sorted(kareler))
    cmd = ["ffmpeg", "-v", "info", "-nostats", "-i", str(yol), "-an", "-sn",
           "-vf", f"select='{sec}',showinfo", "-fps_mode", "passthrough",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    import queue, threading
    kuyruk = queue.Queue()
    tb_kutu = {}

    def oku_stderr():
        # showinfo satırları kareler çözüldükçe gelir; her kare için (pts, pts_sn) kuyruğa konur
        for ham in p.stderr:
            s = ham.decode("utf-8", "replace")
            if "Parsed_showinfo" not in s:
                continue
            if "tb" not in tb_kutu:
                m = re.search(r"time_base:\s*(\d+/\d+)", s)
                if m:
                    tb_kutu["tb"] = m.group(1)
            m = re.search(r"n:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:\s*(-?[\d.]+)", s)
            if m:
                kuyruk.put((int(m.group(2)), float(m.group(3))))
        kuyruk.put(None)
    t = threading.Thread(target=oku_stderr, daemon=True)
    t.start()
    boyut = gen * yuk * 3
    nolar = None if kareler is None else sorted(kareler)
    i = 0
    while True:
        b = p.stdout.read(boyut)
        if len(b) < boyut:
            break
        bilgi = kuyruk.get(timeout=120)
        if bilgi is None:
            raise RuntimeError(f"{yol}: showinfo satırı kareden önce bitti")
        no = i * ADIM if nolar is None else nolar[i]
        yield no, bilgi[0], bilgi[1], tb_kutu.get("tb"), np.frombuffer(b, np.uint8).reshape(yuk, gen, 3)
        i += 1
    p.wait(); t.join()
    artan = []
    while not kuyruk.empty():
        x = kuyruk.get()
        if x is not None:
            artan.append(x)
    if p.returncode != 0 or artan:
        raise RuntimeError(f"{yol}: ffmpeg rc={p.returncode}, eşlenmemiş showinfo={len(artan)}")


def sec(zaman, oran, sure):
    """eşit aralık + MOG2 tepeleri → {indeks: secim}"""
    zaman = np.asarray(zaman); oran = np.asarray(oran)
    secim = {}
    for t in np.arange(0.0, max(sure, 0.0) + 1e-9, ESIT_ARALIK):
        secim[int(np.argmin(np.abs(zaman - t)))] = "esit"
    duz = np.convolve(oran, np.ones(3) / 3, mode="same")
    aday = [i for i in range(1, len(duz) - 1)
            if zaman[i] >= ISINMA_SN and duz[i] >= TEPE_ESIK and duz[i] >= duz[i - 1] and duz[i] >= duz[i + 1]]
    aday.sort(key=lambda i: -duz[i])
    azami = max(1, int(np.ceil(sure / TEPE_YOGUNLUK)))
    alinan = []
    for i in aday:
        if len(alinan) >= azami:
            break
        if all(abs(zaman[i] - zaman[j]) >= TEPE_ARALIK for j in alinan):
            alinan.append(i)
    for i in alinan:
        secim[i] = "ikisi" if i in secim else "mog2"
    return secim


def isle(r):
    vid, sinif = r["video_id"], r["sinif"]
    hedef = KARE_DIZIN / sinif / vid
    bitti = hedef / "kareler.csv"
    if bitti.exists():
        return vid, "atlandi", 0
    hedef.mkdir(parents=True, exist_ok=True)
    gen, yuk = int(r["genislik"]), int(r["yukseklik"])
    yol = KOK / r["yol"]
    # 1. geçiş: yalnız MOG2 oranı ve PTS (görüntü bellekte tutulmaz; uzun videolar RAM'i doldurmasın)
    bg = cv2.createBackgroundSubtractorMOG2(**MOG2)
    zaman, oran = [], []
    for no, pts, pts_sn, tb, img in coz(yol, gen, yuk):
        k = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(img, MOG2_KUCUK, interpolation=cv2.INTER_AREA),
                                          cv2.COLOR_BGR2GRAY), (5, 5), 0)
        fg = bg.apply(k)
        zaman.append(pts_sn); oran.append(float((fg > 0).mean()))
    sure = float(r["sure_sn"])
    secim = sec(zaman, oran, sure)
    # 2. geçiş: aynı çözme yeniden yapılır, yalnız seçilen indeksler yazılır (deterministik)
    satir = []
    for i, (no, pts, pts_sn, tb, img) in enumerate(coz(yol, gen, yuk)):
        if i not in secim:
            continue
        if abs(pts_sn - zaman[i]) > 1e-6:
            raise RuntimeError(f"{vid}: iki geçişte PTS farklı (indeks {i})")
        dosya = hedef / f"f{no:06d}.png"
        if dosya.exists():
            os.chmod(dosya, stat.S_IWRITE)
        cv2.imwrite(str(dosya), img, [cv2.IMWRITE_PNG_COMPRESSION, 3])
        if not np.array_equal(cv2.imread(str(dosya), cv2.IMREAD_COLOR), img):
            raise RuntimeError(f"{dosya}: PNG kayıpsız değil")
        os.chmod(dosya, stat.S_IREAD)
        satir.append(dict(video_id=vid, sinif=sinif, kare_no=no, pts=pts, pts_sn=f"{pts_sn:.6f}", time_base=tb,
                          secim=secim[i], mog2_oran=f"{oran[i]:.5f}",
                          dosya=dosya.relative_to(KOK).as_posix(), dosya_sha256=sha256_dosya(dosya),
                          piksel_sha256=hashlib.sha256(np.ascontiguousarray(img).tobytes()).hexdigest(),
                          video_sha256=r["sha256"]))
    gecici = bitti.with_suffix(".tmp")
    with open(gecici, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ALANLAR); w.writeheader(); w.writerows(satir)
    gecici.replace(bitti)
    return vid, "yapildi", len(satir)


def videolar():
    return list(csv.DictReader(open(VIDEOLAR, encoding="utf-8-sig")))


def birlestir(vs):
    eksik, toplam = [], 0
    with open(MANIFEST, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ALANLAR); w.writeheader()
        for r in vs:
            p = KARE_DIZIN / r["sinif"] / r["video_id"] / "kareler.csv"
            if not p.exists():
                eksik.append(r["video_id"]); continue
            s = list(csv.DictReader(open(p, encoding="utf-8")))
            w.writerows(s); toplam += len(s)
    print(f"manifest/kareler.csv: {toplam} kare, {len(vs) - len(eksik)} video; eksik video {len(eksik)}")
    return eksik


def dogrula():
    hata = n = 0
    for s in csv.DictReader(open(MANIFEST, encoding="utf-8-sig")):
        n += 1
        p = KOK / s["dosya"]
        if not p.exists() or sha256_dosya(p) != s["dosya_sha256"] or os.access(p, os.W_OK):
            hata += 1; print("  HATA:", s["dosya"])
    print(f"Kare doğrulama: {n - hata}/{n} sağlam ({100 * (n - hata) / max(n, 1):.2f}%)")
    return hata == 0


def yeniden_coz(k):
    """Rastgele k videonun seçili karelerini FFmpeg ile yeniden çözer; piksel SHA-256 aynı mı?"""
    satir = list(csv.DictReader(open(MANIFEST, encoding="utf-8-sig")))
    vbilgi = {r["video_id"]: r for r in videolar()}
    gruplar = {}
    for s in satir:
        gruplar.setdefault(s["video_id"], []).append(s)
    rng = np.random.default_rng(2026)
    secilen = rng.choice(sorted(gruplar), size=min(k, len(gruplar)), replace=False)
    hata = n = 0
    for vid in secilen:
        r = vbilgi[vid]
        bekle = {int(s["kare_no"]): s for s in gruplar[vid]}
        # aynı çözme akışı (her ADIM. kare) kullanılır; uzun select ifadesi FFmpeg belleğini aşıyordu
        for no, pts, pts_sn, tb, img in coz(KOK / r["yol"], int(r["genislik"]), int(r["yukseklik"])):
            if no not in bekle:
                continue
            n += 1
            s = bekle[no]
            ok = (hashlib.sha256(img.tobytes()).hexdigest() == s["piksel_sha256"] and str(pts) == s["pts"])
            hata += not ok
    beklenen = sum(len(gruplar[v]) for v in secilen)
    hata += beklenen - n
    print(f"Yeniden çözme: {len(secilen)} video, {n - (hata - (beklenen - n))}/{beklenen} kare piksel+PTS aynı")
    return hata == 0


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--dene", type=int, help="her sınıftan N video")
    a.add_argument("--is", dest="isci", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a.add_argument("--dogrula", action="store_true")
    a.add_argument("--yeniden-coz", type=int)
    a.add_argument("--birlestir", action="store_true")
    g = a.parse_args()
    if g.dogrula:
        sys.exit(0 if dogrula() else 1)
    if g.yeniden_coz:
        sys.exit(0 if yeniden_coz(g.yeniden_coz) else 1)
    vs = videolar()
    if g.birlestir:
        birlestir(vs); return
    if g.dene:
        say = {}
        sec_vs = []
        for r in vs:
            if say.get(r["sinif"], 0) < g.dene:
                sec_vs.append(r); say[r["sinif"]] = say.get(r["sinif"], 0) + 1
        vs_is = sec_vs
    else:
        vs_is = vs
    json.dump(dict(ffmpeg=ffmpeg_surum(), opencv=cv2.__version__, adim=ADIM, esit_aralik_sn=ESIT_ARALIK,
                   mog2=MOG2, mog2_boyut=MOG2_KUCUK, isinma_sn=ISINMA_SN, tepe_esik=TEPE_ESIK,
                   tepe_aralik_sn=TEPE_ARALIK, tepe_yogunluk_sn=TEPE_YOGUNLUK,
                   png="kayıpsız, sıkıştırma 3", ffmpeg_komutu="ffmpeg -i <video> -an -sn -vf select='not(mod(n,3))',showinfo "
                   "-fps_mode passthrough -f rawvideo -pix_fmt bgr24 -", secim_etiket_kullanir=False),
              open(AYARLAR, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    bas = time.time(); bitti = 0; kare = 0
    with ProcessPoolExecutor(g.isci) as ex:
        isler = {ex.submit(isle, r): r["video_id"] for r in vs_is}
        for f in as_completed(isler):
            vid, durum, n = f.result()
            bitti += 1; kare += n
            if bitti % 25 == 0 or bitti == len(isler):
                print(f"  {bitti}/{len(isler)} video, {kare} yeni kare, {time.time() - bas:.0f} sn", flush=True)
    if not g.dene:
        birlestir(vs)


if __name__ == "__main__":
    main()
