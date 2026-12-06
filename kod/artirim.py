"""Eğitim artırımı — veri setindeki görüntü yanlılıklarına karşı (YAPILACAKLAR D6).

Kısayol testi (kod/kisayol_testi_kare.py) şunu gösterdi: Normal kareler ortalamada daha ayrıntılı
(PNG boyutu ~99 kB, suç ~85 kB) ve suç videolarının ~%9'u siyah-beyaz (Normal ~%1). Bu fark
UCF-Crime'ın kendisinde, resmî testte de var. Model "renkli/ayrıntılı = Normal" diye ezberlemesin diye
YALNIZ TRAIN karelerine rastgele uygulanır; val ve test kareleri olduğu gibi kalır.

  * siyah-beyaz      olasılık 0,25 (Normal kareler de gri görünür → "gri = suç" kuralı bozulur)
  * Gauss bulanıklığı olasılık 0,5, sigma U(0,3; 1,5)
  * JPEG sıkıştırma  olasılık 0,5, kalite U(35; 90)
  * Aynı örneğin 8 karesine AYNI artırım uygulanır (zaman tutarlılığı); tohum = (örnek kimliği, dönem).
Orijinal PNG'ler değişmez; artırım bellekte yapılır.
"""
import hashlib

import cv2
import numpy as np

GRI_P = 0.25
BULANIK_P, BULANIK_SIGMA = 0.5, (0.3, 1.5)
JPEG_P, JPEG_KALITE = 0.5, (35, 90)


def parametre(ornek_kimligi, donem=0):
    t = int(hashlib.sha256(f"{ornek_kimligi}:{donem}".encode()).hexdigest()[:8], 16)
    r = np.random.default_rng(t)
    return dict(gri=bool(r.random() < GRI_P),
                sigma=float(r.uniform(*BULANIK_SIGMA)) if r.random() < BULANIK_P else 0.0,
                kalite=int(r.integers(JPEG_KALITE[0], JPEG_KALITE[1] + 1)) if r.random() < JPEG_P else 0)


def uygula(img, p):
    if p["gri"]:
        img = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    if p["sigma"] > 0:
        img = cv2.GaussianBlur(img, (0, 0), p["sigma"])
    if p["kalite"]:
        img = cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, p["kalite"]])[1], cv2.IMREAD_COLOR)
    return img


def ornek_artir(kareler, ornek_kimligi, donem=0):
    """kareler: aynı örneğin BGR kareleri (liste). Hepsine aynı artırım."""
    p = parametre(ornek_kimligi, donem)
    return [uygula(k, p) for k in kareler], p
