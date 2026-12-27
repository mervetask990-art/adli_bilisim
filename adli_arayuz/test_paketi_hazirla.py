# -*- coding: utf-8 -*-
"""
TEST PAKETİ HAZIRLA — YEREL (proje klasöründe) çalışır, PyTorch GEREKMEZ.

Projedeki test_son.py Qwen hattına bağlı olduğundan (Qwen modeli, atıf/JSON ölçer) CLIP+BiLSTM testi için ayrı yol:
  1) bu betik 4 katın TEST listesini (her katta 168 video, 14 sınıf × 12) üretir ve yalnız o karelerle tek zip yapar,
  2) test_son_clip.py bu zip'i Colab'da BİR kez açar.
Test listesi üretmek test kümesini "açmak" sayılır: kararlarınızı (model, ayar, eşik) bundan ÖNCE dondurun.
Liste üretimi tamamen belirleyicidir (aynı kaynaktan aynı liste); bu betik model çalıştırmaz, puan hesaplamaz.

Kullanım: bu dosyayı proje klasörünün köküne (README.md'nin yanına) koyun ve çalıştırın:
  python test_paketi_hazirla.py
Onay için EVET yazmanız istenir (soru sorulmasın isterseniz: --onayliyorum).
Çıktı: test_paketi/ (liste + manifest), colab_test_paketi.zip ve colab_test_paketi.sha256.txt.
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path


def kok_bul():
    """Proje kökü: bu dosyanın klasöründen (ya da çalışma klasöründen) yukarı doğru kod/egitim/ortak.py içeren ilk klasör."""
    for bas in (Path(__file__).resolve().parent, Path.cwd()):
        for k in (bas, *bas.parents):
            if (k / "kod" / "egitim" / "ortak.py").is_file():
                return k
    raise SystemExit("Proje klasörü bulunamadı (kod/egitim/ortak.py yok). Bu dosyayı README.md'nin yanına koyun.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kok", default=None, help="proje kökü (varsayılan: otomatik bulunur)")
    ap.add_argument("--onayliyorum", action="store_true", help="test listelerinin üretileceğini onaylıyorum")
    a = ap.parse_args()
    kok = Path(a.kok).resolve() if a.kok else kok_bul()
    print("Proje klasörü:", kok)
    if not a.onayliyorum:
        print("UYARI: Test listeleri üretilecek; bu, test kümesini açmak sayılır. Model ve eşik kararları dondurulmuş olmalı.")
        if input("Devam için EVET yazın: ").strip().upper() != "EVET":
            raise SystemExit("İptal edildi. Test açılmadı.")
    sys.path[:0] = [str(kok / "kod" / "egitim"), str(kok / "kod")]
    import ortak
    import veri_kumesi

    kaynak = veri_kumesi.kaynaklari_yukle()
    cikti = kok / "test_paketi"
    (cikti / "liste").mkdir(parents=True, exist_ok=True)
    kareler, ozet, liste_sha = {}, {}, {}
    for kat in ortak.KATLAR:
        liste = veri_kumesi.ornekler(kat, "test", "olay", kaynak, test_erisimi=True)   # test: tam video, 8 eşit aralıklı kare
        hatalar = veri_kumesi.denetle(liste, kaynak)
        if hatalar:
            raise SystemExit("DENETİM HATASI:\n  " + "\n  ".join(hatalar[:20]))
        yol = cikti / "liste" / f"{kat}_test.jsonl"
        ortak.jsonl_yaz(yol, liste)
        liste_sha[f"liste/{kat}_test.jsonl"] = ortak.sha256_dosya(yol)
        for o in liste:
            for kr in o["kareler"]:
                kareler[kr["dosya"]] = kr["sha256"]
        ozet[kat] = {"ornek": len(liste), "video": len({o["video_id"] for o in liste}),
                     "sinif": {s: sum(o["sinif"] == s for o in liste) for s in ortak.ayarlari_oku()["siniflar"]}}
        print(f"{kat}: {len(liste)} test örneği — denetim GEÇTİ")

    for d, beklenen in kareler.items():                         # kare bütünlüğü: dosya SHA-256 = kayıt SHA-256
        p = kok / d
        if not p.exists():
            raise SystemExit(f"Kare yok: {d}")
        if ortak.sha256_dosya(p) != beklenen:
            raise SystemExit(f"Kare değişmiş (SHA farklı): {d}")
    manifest = {"zaman": ortak.zaman(), "listeler": liste_sha, "kare_sayisi": len(kareler), "kareler": kareler,
                "ozet": ozet, "ayarlar_sha256": ortak.sha256_dosya(kok / "kod/egitim/ayarlar.json"),
                "not": "Yalnız test kareleri ve test listeleri. Eğitim/val dosyası içermez."}
    json.dump(manifest, open(cikti / "test_paketi_manifesti.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    zip_yolu = kok / "colab_test_paketi.zip"
    with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_STORED) as z:                 # PNG zaten sıkışık
        z.write(cikti / "test_paketi_manifesti.json", "test_paketi_manifesti.json")
        for ad in liste_sha:
            z.write(cikti / ad, ad)
        for d in sorted(kareler):
            z.write(kok / d, d)
    print(f"\n{len(kareler)} kare, zip: {zip_yolu} ({zip_yolu.stat().st_size / 1e6:.0f} MB)")
    sha = ortak.sha256_dosya(zip_yolu)
    print("zip SHA-256:", sha)
    (kok / "colab_test_paketi.sha256.txt").write_text(sha + "\n", encoding="utf-8")
    print("SHA-256 ayrıca colab_test_paketi.sha256.txt dosyasına yazıldı (zip ile birlikte Drive'a yükleyin).")
    print("Bu zip'i Drive'a (adli bilişim klasörüne) yükleyin. Sonraki adım: Colab'da test_son_clip.py")


if __name__ == "__main__":
    main()
