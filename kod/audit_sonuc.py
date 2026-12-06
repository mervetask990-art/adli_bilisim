# -*- coding: utf-8 -*-
"""
130 KLİP KONTROLÜNÜN SONUCU (YAPILACAKLAR C6).

Girdi : kontrol sayfasından indirilen audit_kararlar.csv (kayit_id, ..., karar, not, zaman)
Çıktı : olay_klipleri/audit_sonuc.csv   → audit_sample.csv + karar + dogru_mu (1/0) + not
        olay_klipleri/audit_sonuc.json  → sınıf bazında doğruluk, güven aralığı, karar
        olay_klipleri/audit_sonuc.txt   → okunur özet
Ek: örneklemdeki 23 klip resmî zaman etiketi olan videolardan gelir; bunlarda senin kararın resmî
etiketle karşılaştırılır (klip_resmi_karsilastirma.py) → elle kontrolün tutarlılığı.
audit_sample.csv'nin kendisi DEĞİŞTİRİLMEZ (olay_kayitlari.py'nin ürettiği kayıt olarak kalır).

Ölçüm (kullanıcı kararı 2026-12-06: genel ≥ %90 ise klipler kalır, değilse zayıf sınıflar 7b ile düzeltilir):
  * katı doğruluk   = Doğru / (Doğru + Kısmen + Yanlış)       → dogru_mu = 1 yalnız "Doğru"
  * esnek doğruluk  = (Doğru + Kısmen) / (Doğru + Kısmen + Yanlış)
  * "Anlaşılmıyor" paydaya girmez (görüntü kalitesi, klip kuralının hatası değil); ayrıca sayılır.
  * Sınıf başına 10 klip az olduğu için %95 Wilson güven aralığı da verilir.
  * Sınıf eşiği: katı doğruluk < %90 olan sınıf "zayıf" sayılır → 7b ile düzeltilecekler listesi.

Kullanım:
  python kod/audit_sonuc.py <indirilen audit_kararlar.csv>
  python kod/audit_sonuc.py <csv> --eksik-olabilir     # hepsi bitmeden ara sonuç görmek için
"""
import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
KOK = Path(__file__).resolve().parent.parent
ORNEK = KOK / "olay_klipleri" / "audit_sample.csv"
CIKTI = KOK / "olay_klipleri"
ESIK = 0.90
GECERLI = {"dogru", "kismen", "yanlis", "belirsiz"}


def wilson(basari, n, z=1.96):
    """Küçük örneklemde oran için %95 güven aralığı (Wilson)."""
    if n == 0:
        return None
    p = basari / n
    pay = p + z * z / (2 * n)
    yaricap = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    payda = 1 + z * z / n
    return [round((pay - yaricap) / payda, 3), round((pay + yaricap) / payda, 3)]


def oranlar(sayim):
    n = sayim["dogru"] + sayim["kismen"] + sayim["yanlis"]
    return {"dogru": sayim["dogru"], "kismen": sayim["kismen"], "yanlis": sayim["yanlis"],
            "belirsiz": sayim["belirsiz"], "degerlendirilen": n,
            "kati_dogruluk": round(sayim["dogru"] / n, 3) if n else None,
            "kati_guven_araligi": wilson(sayim["dogru"], n),
            "esnek_dogruluk": round((sayim["dogru"] + sayim["kismen"]) / n, 3) if n else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kararlar", help="kontrol sayfasından indirilen CSV")
    ap.add_argument("--ornek", default=str(ORNEK), help="örneklem CSV'si (varsayılan: 130'luk audit_sample.csv)")
    ap.add_argument("--eksik-olabilir", action="store_true", help="kararı olmayan klip varsa da hesapla (ara sonuç)")
    a = ap.parse_args()
    ornek_yolu = Path(a.ornek).resolve()
    # 130'luk ana örneklem → olay_klipleri/audit_sonuc.*; başka örneklem → aynı klasörde <ad>_sonuc.*
    on_ek = CIKTI / "audit_sonuc" if ornek_yolu == ORNEK.resolve() else ornek_yolu.with_name(ornek_yolu.stem + "_sonuc")

    ornek = list(csv.DictReader(open(ornek_yolu, encoding="utf-8-sig")))
    kararlar = {r["kayit_id"]: r for r in csv.DictReader(open(a.kararlar, encoding="utf-8-sig"))}

    # ---- Denetim: CSV gerçekten bu örnekleme mi ait? ------------------------------------
    ornek_id = {r["kayit_id"] for r in ornek}
    yabanci = set(kararlar) - ornek_id
    if yabanci:
        raise SystemExit(f"Örneklemde olmayan {len(yabanci)} kayıt var (ör. {sorted(yabanci)[:3]}). Yanlış dosya mı?")
    for r in ornek:
        k = kararlar.get(r["kayit_id"])
        if k and (k["sinif"] != r["sinif"] or abs(float(k["baslangic_sn"]) - float(r["baslangic_sn"])) > 0.05):
            raise SystemExit(f"{r['kayit_id']}: sınıf/zaman audit_sample.csv ile uyuşmuyor.")
        if k and k["karar"] and k["karar"] not in GECERLI:
            raise SystemExit(f"{r['kayit_id']}: geçersiz karar '{k['karar']}'.")
    eksik = [r["kayit_id"] for r in ornek if not (kararlar.get(r["kayit_id"]) or {}).get("karar")]
    if eksik and not a.eksik_olabilir:
        raise SystemExit(f"{len(eksik)} klibin kararı yok (ör. {eksik[:5]}). Sayfada 'Yalnız kararsızlar' ile bul; "
                         "ara sonuç için --eksik-olabilir ekle.")

    # ---- Doldurulmuş tablo ---------------------------------------------------------------
    alanlar = [f for f in ornek[0].keys() if not f.startswith("dogru_mu")] + ["karar", "dogru_mu", "not"]
    sinif_sayim = defaultdict(Counter)
    genel = Counter()
    with open(on_ek.with_suffix(".csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=alanlar)
        w.writeheader()
        for r in ornek:
            k = kararlar.get(r["kayit_id"]) or {}
            karar = k.get("karar", "")
            satir = {x: r[x] for x in alanlar if x in r}
            satir["karar"] = karar
            satir["not"] = k.get("not", "")
            satir["dogru_mu"] = {"dogru": 1, "kismen": 0, "yanlis": 0}.get(karar, "")   # belirsiz/boş → boş
            w.writerow(satir)
            if karar:
                sinif_sayim[r["sinif"]][karar] += 1
                genel[karar] += 1

    # ---- Sınıf ve genel sonuç ------------------------------------------------------------
    siniflar = {s: oranlar(sinif_sayim[s]) for s in sorted({r["sinif"] for r in ornek})}
    g = oranlar(genel)
    zayif = [s for s, d in siniflar.items() if d["kati_dogruluk"] is not None and d["kati_dogruluk"] < ESIK]
    if g["kati_dogruluk"] is None:
        karar_metni = "Henüz karar yok."
    elif g["kati_dogruluk"] >= ESIK and not zayif:
        karar_metni = "Genel ≥ %90 ve zayıf sınıf yok → kural tabanlı klipler OLDUĞU GİBİ kalır."
    elif g["kati_dogruluk"] >= ESIK:
        karar_metni = f"Genel ≥ %90 → klipler kalır; ama {len(zayif)} sınıf < %90: {', '.join(zayif)} → bu sınıflar 7b ile düzeltilir."
    else:
        karar_metni = f"Genel < %90 → zayıf sınıflar ({', '.join(zayif)}) 7b ile düzeltilir, sonra yeniden kontrol."

    # ---- Resmî zaman etiketiyle uyum (yalnız etiketli videolardan gelen örneklem klipleri) ----
    # Senin kararın "olay var" (Doğru/Kısmen) ile resmî etiketin "örtüşüyor" (içinde/kısmen) aynı mı?
    # Bu, elle kontrolün tutarlılığını nesnel bir kaynakla sınar (veri kalitesi ölçümü; eğitime girmez).
    from klip_resmi_karsilastirma import karsilastir
    resmi = karsilastir()
    capraz = defaultdict(Counter)
    uyum_n = uyum = 0
    for r in ornek:
        k = (kararlar.get(r["kayit_id"]) or {}).get("karar")
        if r["kayit_id"] not in resmi or not k:
            continue
        d = resmi[r["kayit_id"]]["durum"]
        capraz[k][d] += 1
        if k != "belirsiz":
            uyum_n += 1
            uyum += (k in ("dogru", "kismen")) == (d in ("icinde", "kismen"))
    resmi_uyum = {"klip": uyum_n, "uyum_orani": round(uyum / uyum_n, 3) if uyum_n else None,
                  "capraz_tablo": {k: dict(v) for k, v in capraz.items()},
                  "tanim": "senin 'olay var' (Doğru/Kısmen) kararın ile resmî etiketin örtüşmesi (içinde/kısmen) aynı mı"}

    sonuc = {"zaman": datetime.now().isoformat(timespec="seconds"),
             "kaynak_csv": str(Path(a.kararlar).resolve()),
             "kaynak_csv_sha256": hashlib.sha256(Path(a.kararlar).read_bytes()).hexdigest(),
             "ornek_dosyasi": str(ornek_yolu.relative_to(KOK)),
             "ornek_sha256": hashlib.sha256(ornek_yolu.read_bytes()).hexdigest(),
             "esik": ESIK, "eksik_karar": len(eksik), "genel": g, "siniflar": siniflar,
             "zayif_siniflar": zayif, "karar": karar_metni, "resmi_etiketle_uyum": resmi_uyum,
             "notlar": {"dogru_mu": "1 = Doğru; Kısmen ve Yanlış = 0; Anlaşılmıyor boş (paydaya girmez)",
                        "guven_araligi": "%95 Wilson; sınıf başına ~10 klip olduğundan geniştir"}}
    with open(on_ek.with_suffix(".json"), "w", encoding="utf-8") as f:
        json.dump(sonuc, f, ensure_ascii=False, indent=2)

    yuzde = lambda x: "—" if x is None else f"%{100 * x:.0f}"
    satirlar = [f"{len(ornek)} KLİP KONTROLÜ ({ornek_yolu.name}) — {sonuc['zaman']}", f"Eksik karar: {len(eksik)}", "",
                f"{'Sınıf':<14}{'D':>3}{'K':>3}{'Y':>3}{'?':>3}   {'katı':>5} {'%95 GA':>13}  {'esnek':>5}"]
    for s, d in list(siniflar.items()) + [("GENEL", g)]:
        ga = d["kati_guven_araligi"]
        ga_m = "" if ga is None else f"[{100 * ga[0]:.0f}–{100 * ga[1]:.0f}]"
        isaret = "  ← zayıf" if s in zayif else ""
        satirlar.append(f"{s:<14}{d['dogru']:>3}{d['kismen']:>3}{d['yanlis']:>3}{d['belirsiz']:>3}   "
                        f"{yuzde(d['kati_dogruluk']):>5} {ga_m:>13}  {yuzde(d['esnek_dogruluk']):>5}{isaret}")
    satirlar += ["", "D Doğru, K Kısmen, Y Yanlış, ? Anlaşılmıyor. Katı = D/(D+K+Y), esnek = (D+K)/(D+K+Y).", "",
                 "KARAR: " + karar_metni, "",
                 f"Resmî zaman etiketiyle uyum: {resmi_uyum['klip']} klipte "
                 + ("—" if resmi_uyum["uyum_orani"] is None else yuzde(resmi_uyum["uyum_orani"]))
                 + "  (ayrıntı: audit_sonuc.json, olay_klipleri/resmi_karsilastirma.txt)"]
    on_ek.with_suffix(".txt").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print("\n".join(satirlar))


if __name__ == "__main__":
    main()
