# -*- coding: utf-8 -*-
"""
SON TEST — test kümesi YALNIZ burada, YALNIZ BİR KEZ açılır.

Neden ayrı betik? Test sonucuna bakıp ayar değiştirmek, testi eğitimin parçası yapar (sızıntı).
Bu yüzden:
  * Bütün modeller (4 kat × istenen modlar) eğitilmiş ve AYNI ayarlarla eğitilmiş olmalı
    (kosu_manifesti.json içindeki ayarlar_sha256 hepsinde aynı ve şu anki ayarlarla aynı).
  * '--onayliyorum' yazılmadan çalışmaz (yanlışlıkla çalıştırma olmasın).
  * Çalışınca egitim/sonuclar/TEST_KILIDI.json yazılır; bu dosya varken betik bir daha ÇALIŞMAZ.
  * Aynı koşuda: ince ayarlı ana model (olay), baseline (tam_video) ve sıfır-atış ölçülür.

Sonuç (form 3.2 ve kullanıcı kararı 4): 4 katın makro-F1 ortalaması ± std, 13 sınıf doğruluğu,
geçerli JSON, atıf doğruluğu Z (ince ayar − sıfır atış ≥ +5 puan), kapsama O.

Kullanım:
  python kod/egitim/test_son.py --onayliyorum
"""
import argparse
import json

import numpy as np

import ortak
from ortak import KOK, KATLAR

KILIT = ortak.CIKTI / "sonuclar" / "TEST_KILIDI.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onayliyorum", action="store_true", help="test kümesinin bir kez açılacağını onaylıyorum")
    ap.add_argument("--modlar", nargs="+", default=["olay", "tam_video"])
    a = ap.parse_args()
    if KILIT.exists():
        raise SystemExit(f"Test zaten çalıştırıldı ({json.load(open(KILIT, encoding='utf-8'))['zaman']}). "
                         "Test yalnız bir kez kullanılır.")
    if not a.onayliyorum:
        raise SystemExit("Test kümesi yalnız bir kez açılır. Emin isen --onayliyorum ekle.")

    # --- Modeller hazır ve aynı ayarlarla mı? ---------------------------------------------
    simdiki = ortak.sha256_dosya(ortak.EGITIM_KOD / "ayarlar.json")
    for mod in a.modlar:
        for kat in KATLAR:
            m = ortak.CIKTI / "modeller" / f"{kat}_{mod}" / "kosu_manifesti.json"
            if not m.exists():
                raise SystemExit(f"Eksik model: {m.parent.name}. Önce 4 katın hepsi eğitilmeli.")
            if json.load(open(m, encoding="utf-8"))["ayarlar_sha256"] != simdiki:
                raise SystemExit(f"{m.parent.name} farklı ayarlarla eğitilmiş. Bütün katlar aynı ayarla olmalı.")
    ortak.on_kosullar()

    import veri_kumesi
    from degerlendir import calistir, kaydet, model_yukle, olc
    kaynak = veri_kumesi.kaynaklari_yukle()
    uca = json.load(open(KOK / "veri/uca_temiz.json", encoding="utf-8"))
    hedef = ortak.CIKTI / "sonuclar" / "test"

    # KİLİT ÖNCE yazılır: çalışma yarıda kesilse bile test "açılmış" sayılır (tekrar denenip
    # en iyi sonuç seçilemesin).
    KILIT.parent.mkdir(parents=True, exist_ok=True)
    with open(KILIT, "w", encoding="utf-8") as f:
        json.dump({"zaman": ortak.zaman(), "ayarlar_sha256": simdiki, "modlar": a.modlar, "durum": "basladi"}, f,
                  ensure_ascii=False, indent=2)

    sonuc = {}
    kosular = [(mod, "ince_ayar") for mod in a.modlar] + [("olay", "sifir_atis")]
    for mod, tur in kosular:
        for kat in KATLAR:
            print(f"{kat} {mod} {tur}")
            # test örnekleri: test_erisimi=True yalnız burada verilir
            ornekler = veri_kumesi.ornekler(kat, "test", mod, kaynak, test_erisimi=True)
            assert not veri_kumesi.denetle(ornekler, kaynak)
            adaptor = None if tur == "sifir_atis" else ortak.CIKTI / "modeller" / f"{kat}_{mod}" / "en_iyi"
            model, islemci, _ = model_yukle(adaptor)
            kayit = calistir(model, islemci, ornekler)
            olcum = olc(kayit, uca)
            kaydet(kayit, olcum, hedef, f"{kat}_test_{mod}_{tur}")
            sonuc.setdefault(f"{mod}_{tur}", {})[kat] = olcum
            del model
            import torch
            torch.cuda.empty_cache()

    alanlar = ["makro_f1", "dogruluk_13", "gecerli_json_orani", "atif_dogrulugu_Z", "kapsama_O", "ikili_dengeli_dogruluk"]
    tablo = {}
    for ad, katlar in sonuc.items():
        tablo[ad] = {a_: [round(float(np.mean([d[a_] for d in katlar.values() if d[a_] is not None])), 4),
                          round(float(np.std([d[a_] for d in katlar.values() if d[a_] is not None])), 4)]
                     for a_ in alanlar}
    ince = tablo.get("olay_ince_ayar", {}).get("atif_dogrulugu_Z", [None])[0]
    sifir = tablo.get("olay_sifir_atis", {}).get("atif_dogrulugu_Z", [None])[0]
    ozet = {"zaman": ortak.zaman(), "ayarlar_sha256": simdiki, "ortalama_std": tablo,
            "Z_farki_puan": round(100 * (ince - sifir), 2) if ince is not None and sifir is not None else None,
            "hedefler": {"makro_f1": 0.25, "dogruluk_13": 0.284, "gecerli_json_orani": 0.95, "Z_farki_puan": 5},
            "not": "Eğitimde UCA zaman bilgisi kullanıldı (olay modu); tam_video baseline bunu kullanmaz."}
    with open(hedef / "TEST_OZETI.json", "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)
    with open(KILIT, "w", encoding="utf-8") as f:
        json.dump({"zaman": ozet["zaman"], "ayarlar_sha256": simdiki, "modlar": a.modlar, "durum": "bitti",
                   "ozet_sha256": ortak.sha256_dosya(hedef / "TEST_OZETI.json")}, f, ensure_ascii=False, indent=2)
    print(json.dumps(tablo, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
