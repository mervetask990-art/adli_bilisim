# -*- coding: utf-8 -*-
"""
ORTAK YARDIMCILAR — bütün eğitim/değerlendirme betikleri bunları kullanır.

Burada ne var?
  * Proje yolları (veri nereden okunur, sonuç nereye yazılır)
  * ayarlar.json'u okuma
  * Tohum (rastgelelik) ayarı  → aynı komut = aynı sonuç
  * SHA-256 hesaplama          → hangi veriyle eğitildiğinin kanıtı
  * Ön koşullar                → sızıntı testleri geçmeden eğitim BAŞLAMAZ
  * Koşu manifesti             → her eğitimin "kimlik kartı" (sürümler, hash'ler, GPU)
"""
import datetime
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
from pathlib import Path

import numpy as np

# --- Yollar -----------------------------------------------------------------------------
# KOK = proje klasörü (kod/egitim/ortak.py → iki üst klasör)
KOK = Path(__file__).resolve().parents[2]
KOD = KOK / "kod"
EGITIM_KOD = KOK / "kod" / "egitim"
# Bütün eğitim çıktıları buraya yazılır. Orijinal videolara / karelere ASLA yazılmaz.
CIKTI = KOK / "egitim"
KATLAR = ["kat1", "kat2", "kat3", "kat4"]

# artirim.py bir üst klasörde (kod/); oradan içe aktarabilmek için yolu ekliyoruz.
if str(KOD) not in sys.path:
    sys.path.insert(0, str(KOD))

# Windows konsolu Türkçe karakterde hata vermesin
for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(encoding="utf-8")
    except Exception:
        pass


def ayarlari_oku():
    """ayarlar.json'u sözlük olarak döndürür (tek ayar kaynağı)."""
    with open(EGITIM_KOD / "ayarlar.json", encoding="utf-8") as f:
        return json.load(f)


def sha256_dosya(yol):
    """Dosyanın SHA-256 özeti (parça parça okur; büyük dosyada bellek dolmaz)."""
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


def sha256_metin(metin):
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def tohum_ayarla(tohum):
    """Python, numpy ve (varsa) PyTorch rastgeleliğini aynı tohuma bağlar."""
    random.seed(tohum)
    np.random.seed(tohum % (2 ** 32))
    os.environ["PYTHONHASHSEED"] = str(tohum)
    try:
        import torch
        torch.manual_seed(tohum)
        torch.cuda.manual_seed_all(tohum)
    except ImportError:
        pass


def turet_tohum(*parcalar):
    """Ana tohumdan kat/epoch'a özel tohum üretir. Örn. turet_tohum(2026, 'kat1', 0)."""
    return int(sha256_metin(":".join(map(str, parcalar)))[:8], 16)


def zaman():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def on_kosullar():
    """
    Eğitimden ÖNCE çalışır. Üç sızıntı testinden biri bile geçmezse program durur.
      1) Bölme testi       (kod/adim4_sizinti_testi.py)   → train/val/test ayrık mı?
      2) Klip testi        (kod/olay_sizinti_testi.py)    → klipler yalnız train videolarından mı?
      3) Kat klasör testi  (kod/katlar_sizinti_testi.py)  → katlar/ klasörü bölmeyle aynı mı?
    """
    testler = [("bölme sızıntı testi", ["kod/adim4_sizinti_testi.py"]),
               ("klip sızıntı testi", ["kod/olay_sizinti_testi.py"]),
               ("kat klasör testi", ["kod/katlar_sizinti_testi.py"])]
    for ad, komut in testler:
        sonuc = subprocess.run([sys.executable] + komut, cwd=KOK, capture_output=True, text=True,
                               encoding="utf-8", errors="replace",
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if sonuc.returncode != 0:
            print(sonuc.stdout[-2000:], sonuc.stderr[-2000:])
            raise SystemExit(f"DURDURULDU: {ad} geçmedi. Sızıntı varken eğitim yapılmaz.")
        print(f"  ön koşul GEÇTİ: {ad}")


def kutuphane_surumleri():
    """Koşu manifestine yazılacak sürümler (tekrar üretim için)."""
    s = {"python": sys.version.split()[0], "platform": platform.platform(), "numpy": np.__version__}
    for ad in ["torch", "transformers", "peft", "bitsandbytes", "accelerate", "cv2", "PIL"]:
        try:
            m = __import__(ad)
            s[ad] = getattr(m, "__version__", "?")
        except ImportError:
            s[ad] = None
    try:
        import torch
        s["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        s["cuda"] = torch.version.cuda
    except ImportError:
        pass
    return s


def kosu_manifesti(klasor, **bilgi):
    """
    Koşunun kimlik kartını yazar: ayarların ve veri dosyalarının SHA-256'sı, sürümler, zaman.
    Aynı manifest + aynı kod = aynı sonuç; manifest olmadan sonuç rapora girmez.
    """
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    m = {"zaman": zaman(), "ayarlar_sha256": sha256_dosya(EGITIM_KOD / "ayarlar.json"),
         "kod_sha256": {p.name: sha256_dosya(p) for p in sorted(EGITIM_KOD.glob("*.py"))},
         "surumler": kutuphane_surumleri(), **bilgi}
    with open(klasor / "kosu_manifesti.json", "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return m


def jsonl_oku(yol):
    with open(yol, encoding="utf-8") as f:
        return [json.loads(s) for s in f if s.strip()]


def jsonl_yaz(yol, kayitlar):
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        for k in kayitlar:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
