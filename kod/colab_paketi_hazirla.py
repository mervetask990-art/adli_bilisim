# -*- coding: utf-8 -*-
"""
COLAB PAKETİ HAZIRLA — Qwen3-VL-2B + QLoRA eğitimini Colab'da çalıştırmak için tek zip üretir.

Yerelde (veri burada) çalışır:
  1. 3 sızıntı testi (bölme, klip, kat klasörü) → hepsi geçmeli
  2. 4 kat × 2 mod train/val listeleri yeniden üretilir ve denetlenir (veri_kumesi.py --hepsi)
  3. Pakete yalnız gerekenler girer:
       kod/egitim/*, kod/artirim.py, kod/dogrulama/*, kod/rapor/* (öz sınamalar için)
       egitim/veri/*.jsonl + veri_ozeti.json (hazır listeler; TEST LİSTESİ YOK)
       listelerin kullandığı kanıt kareleri (veri/kareler/..., PNG)
       veri/uca_temiz.json (yalnız ölçüm), bolme/bolme_tablosu.csv (rol denetimi)
  4. paket_manifesti.json: her dosyanın SHA-256'sı, yerel test sonuçları, örnek sayıları
  5. colab_paketi.zip (sıkıştırmasız) + colab/BEKLENEN_DEGERLER.md + defterdeki zip SHA-256'sı

Test kümesi pakete GİRMEZ: test yalnız en sonda, bir kez (test_son.py) açılır.
Orijinaller ve kareler değiştirilmez; yalnız okunur.

Kullanım: python kod/colab_paketi_hazirla.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "kod" / "egitim"))
import ortak  # noqa: E402

ZIP = KOK / "colab_paketi.zip"
DEFTER = KOK / "colab" / "COLAB_EGITIM.ipynb"
BEKLENEN = KOK / "colab" / "BEKLENEN_DEGERLER.md"
KATLAR, MODLAR = ortak.KATLAR, ("olay", "tam_video")


def calistir(ad, komut):
    r = subprocess.run([sys.executable] + komut, cwd=KOK, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    son = [s for s in r.stdout.strip().splitlines() if s.strip()][-3:]
    durum = "GECTI" if r.returncode == 0 else "KALDI"
    print(f"  {ad}: {durum}")
    if r.returncode != 0:
        print(r.stdout[-1500:], r.stderr[-1500:])
        raise SystemExit(f"DURDU: {ad} geçmedi; paket hazırlanmaz.")
    return {"ad": ad, "komut": " ".join(komut), "sonuc": durum, "son_satirlar": son, "zaman": ortak.zaman()}


def main():
    print("1) Yerel sızıntı testleri ve liste üretimi")
    testler = [
        calistir("bolme_sizinti_testi", ["kod/adim4_sizinti_testi.py"]),
        calistir("klip_sizinti_testi", ["kod/olay_sizinti_testi.py"]),
        calistir("kat_klasor_testi", ["kod/katlar_sizinti_testi.py"]),
        calistir("liste_uretimi_ve_denetimi", ["kod/egitim/veri_kumesi.py", "--hepsi"]),
        calistir("liste_denetimi_oz_sinama", ["kod/egitim/veri_kumesi.py", "--oz-sinama"]),
    ]

    print("2) Dosyalar toplanıyor")
    dosyalar = []
    for desen in ["kod/egitim/*.py", "kod/egitim/ayarlar.json", "kod/artirim.py",
                  "kod/dogrulama/*.py", "kod/rapor/*.py", "kod/alternatif/*.py", "veri/ceviri/*",
                  "egitim/veri/*.jsonl", "egitim/veri/veri_ozeti.json",
                  "veri/uca_temiz.json", "bolme/bolme_tablosu.csv"]:
        dosyalar += sorted(p for p in KOK.glob(desen) if p.is_file())
    sayilar, kare_sha = {}, {}
    for kat in KATLAR:
        for mod in MODLAR:
            for rol in ("train", "val"):
                liste = ortak.jsonl_oku(ortak.CIKTI / "veri" / f"{kat}_{mod}_{rol}.jsonl")
                sayilar[f"{kat}_{mod}_{rol}"] = len(liste)
                for o in liste:
                    assert o["rol"] in ("train", "val"), o["ornek_id"]   # test örneği pakete giremez
                    for kr in o["kareler"]:
                        kare_sha[kr["dosya"]] = kr["sha256"]
    test_listesi = [p for p in (ortak.CIKTI / "veri").glob("*test*")]
    assert not test_listesi, f"test listesi var, pakete girmemeli: {test_listesi}"

    print(f"   {len(dosyalar)} kod/liste dosyası, {len(kare_sha)} kanıt karesi; SHA-256 hesaplanıyor")
    manifest_dosyalar = {}
    for p in dosyalar:
        manifest_dosyalar[p.relative_to(KOK).as_posix()] = ortak.sha256_dosya(p)
    uyusmayan = 0
    for yol, sha in kare_sha.items():
        gercek = ortak.sha256_dosya(KOK / yol)
        uyusmayan += gercek != sha
        manifest_dosyalar[yol] = gercek
    if uyusmayan:
        raise SystemExit(f"DURDU: {uyusmayan} karenin SHA-256'sı listeyle uyuşmuyor.")

    kimlik = hashlib.sha256("\n".join(f"{k} {v}" for k, v in sorted(manifest_dosyalar.items())).encode()).hexdigest()
    manifest = {"zaman": ortak.zaman(), "paket_kimligi": kimlik, "kare_sayisi": len(kare_sha),
                "yerel_testler": testler, "ornek_sayilari": sayilar,
                "model": {"ad": ortak.ayarlari_oku()["model_adi"], "surum": ortak.ayarlari_oku()["model_surumu"]},
                "not": "Test listesi ve test kareleri bilerek yok. Test yalnız en sonda, bir kez açılır.",
                "dosyalar": dict(sorted(manifest_dosyalar.items()))}
    man_yol = KOK / "egitim" / "paket_manifesti.json"
    with open(man_yol, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print("3) Zip yazılıyor")
    gecici = ZIP.with_suffix(".tmp")
    with zipfile.ZipFile(gecici, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        z.write(man_yol, "proje/paket_manifesti.json")
        for yol in manifest["dosyalar"]:
            z.write(KOK / yol, "proje/" + yol)
    os.replace(gecici, ZIP)
    zip_sha = ortak.sha256_dosya(ZIP)
    boyut = ZIP.stat().st_size / 2**20

    # Zip doğrulama: her girdi manifestle aynı mı?
    hata = 0
    with zipfile.ZipFile(ZIP) as z:
        for yol, sha in manifest["dosyalar"].items():
            hata += hashlib.sha256(z.read("proje/" + yol)).hexdigest() != sha
    if hata:
        raise SystemExit(f"DURDU: zip içinde {hata} dosya manifestle uyuşmuyor.")

    # Defterdeki beklenen zip SHA-256'sını güncelle
    if DEFTER.exists():
        metin = DEFTER.read_text(encoding="utf-8")
        metin = re.sub(r"BEKLENEN_ZIP_SHA256 = '[0-9a-f]*'", f"BEKLENEN_ZIP_SHA256 = '{zip_sha}'", metin)
        metin = re.sub(r"BEKLENEN_PAKET_KIMLIGI = '[0-9a-f]*'", f"BEKLENEN_PAKET_KIMLIGI = '{kimlik}'", metin)
        DEFTER.write_text(metin, encoding="utf-8")

    # BEKLENEN_DEGERLER.md içindeki otomatik bölüm
    if BEKLENEN.exists():
        satirlar = [f"| Zip SHA-256 | `{zip_sha}` |", f"| Paket kimliği | `{kimlik}` |",
                    f"| Zip boyutu | {boyut:.1f} MB |", f"| Dosya sayısı | {len(manifest['dosyalar'])} |",
                    f"| Kanıt karesi | {len(kare_sha)} |"]
        satirlar += [f"| {k} | {v} örnek |" for k, v in sorted(sayilar.items())]
        oto = "| Değer | Beklenen |\n|---|---|\n" + "\n".join(satirlar)
        metin = BEKLENEN.read_text(encoding="utf-8")
        metin = re.sub(r"(<!-- OTOMATIK_BAS -->).*?(<!-- OTOMATIK_SON -->)",
                       lambda m: m.group(1) + "\n" + oto + "\n" + m.group(2),
                       metin, flags=re.S)
        BEKLENEN.write_text(metin, encoding="utf-8")

    print(json.dumps({"zip": ZIP.name, "zip_sha256": zip_sha, "boyut_mb": round(boyut, 1),
                      "dosya": len(manifest["dosyalar"]), "kare": len(kare_sha), "paket_kimligi": kimlik,
                      "ornek_sayilari": sayilar}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
