# -*- coding: utf-8 -*-
"""
KLİPLERİN RESMÎ ZAMAN ETİKETLERİYLE OTOMATİK KARŞILAŞTIRILMASI (C6, elle kontrolün tamamlayıcısı).

UCF-Crime [Sultani vd.] 140 suç videosunun olay aralığını kare numarası olarak verir:
  resmi_bolme/UCF_Crimes-Train-Test-Split/Temporal_Anomaly_Annotation_for_Testing_Videos.txt
  satır: <video>.mp4  <sınıf>  <baş1> <bit1> <baş2> <bit2>   (ikinci olay yoksa -1 -1)
Kural tabanlı klipler (7c) bu videolardan geliyorsa, klibin resmî olay aralığına düşüp düşmediği
insan emeği olmadan ölçülebilir.

SIZINTI NOTU: Bu etiketler resmî TEST videolarına aittir. Burada YALNIZ veri kalitesi ölçülür;
modelin eğitimine, ayar seçimine ya da değerlendirmesine hiçbir şekilde girmez. Klip listeleri
değiştirilmez; bu betik yalnız rapor yazar.

Ölçüler (her klip için):
  ortusme_orani : klibin kaçta kaçı resmî olay aralığının içinde (0–1)
  olay_kapsama  : resmî olayın kaçta kaçı klibin içinde (0–1)
  uzaklik_sn    : klip ile en yakın olay aralığı arasındaki boşluk (örtüşüyorsa 0)
  durum         : icinde (örtüşme ≥ %50) / kismen (> 0) / yakin (örtüşme yok, ≤ 5 sn) / uzak (> 5 sn)
Not: Resmî etiketler dar tutulmuş olabilir; UCA cümleleri olayın öncesini/sonrasını da anlatır.
Bu yüzden sonuç tek başına karar değildir; elle kontrolle birlikte raporlanır.

Kullanım:  python kod/klip_resmi_karsilastirma.py
Çıktı   :  olay_klipleri/resmi_karsilastirma.csv / .json / .txt
"""
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
KOK = Path(__file__).resolve().parent.parent
ETIKET = KOK / "resmi_bolme/UCF_Crimes-Train-Test-Split/Temporal_Anomaly_Annotation_for_Testing_Videos.txt"
CIKTI = KOK / "olay_klipleri"
ICINDE, YAKIN_SN = 0.5, 5.0


def etiketleri_oku():
    """video_id → (sınıf, [(baş_kare, bit_kare), ...]); Normal videolar atlanır."""
    d = {}
    for s in open(ETIKET, encoding="utf-8"):
        p = s.split()
        if len(p) < 6 or p[1] == "Normal":
            continue
        a = [int(x) for x in p[2:6]]
        araliklar = [(a[0], a[1])] + ([(a[2], a[3])] if a[2] >= 0 else [])
        d[p[0].removesuffix(".mp4")] = (p[1], araliklar)
    return d


def durum_bul(ortusme, uzaklik):
    if ortusme >= ICINDE:
        return "icinde"
    if ortusme > 0:
        return "kismen"
    return "yakin" if uzaklik <= YAKIN_SN else "uzak"


def olc(klip, etiket, fps):
    """Tek klip için örtüşme ölçüleri (saniye cinsinden; kare no / fps)."""
    araliklar = [(b / fps, e / fps) for b, e in etiket]
    b, e = klip["baslangic_sn"], klip["bitis_sn"]
    ort = sum(max(0.0, min(e, y) - max(b, x)) for x, y in araliklar)
    olay_sure = sum(y - x for x, y in araliklar)
    uzak = min(max(0.0, x - e, b - y) for x, y in araliklar)
    oran = ort / max(e - b, 1e-9)
    return {"ortusme_orani": round(oran, 3), "olay_kapsama": round(ort / max(olay_sure, 1e-9), 3),
            "uzaklik_sn": round(uzak, 2), "durum": durum_bul(oran, uzak),
            "resmi_araliklar_sn": ";".join(f"{x:.1f}-{y:.1f}" for x, y in araliklar)}


def karsilastir():
    """kayit_id → ölçüler (yalnız resmî etiketi olan videolardan gelen klipler). audit_sonuc.py de kullanır."""
    etiket = etiketleri_oku()
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    sonuc = {}
    # 7c zinciri + sınıf düzeltmeleri (kod/klip_duzeltme.py); kayıt kimlikleri ayrıktır (K… / <Sınıf>_v2-…)
    satirlar = list(open(CIKTI / "manifest_chain.jsonl", encoding="utf-8"))
    for p in sorted((CIKTI / "duzeltmeler").glob("*_v*.jsonl")):
        satirlar += list(open(p, encoding="utf-8"))
    for s in satirlar:
        if not s.strip():
            continue
        k = json.loads(s)
        vid = Path(k["orijinal_video"]).stem
        if vid not in etiket:
            continue
        resmi_sinif, araliklar = etiket[vid]
        if resmi_sinif != k["sinif"]:
            raise SystemExit(f"{vid}: sınıf uyuşmuyor (klip {k['sinif']}, resmî {resmi_sinif})")
        sonuc[k["kayit_id"]] = {"kayit_id": k["kayit_id"], "sinif": k["sinif"], "video_id": vid,
                                "kural": k.get("kural_surumu", "7c"),
                                "baslangic_sn": k["baslangic_sn"], "bitis_sn": k["bitis_sn"],
                                **olc(k, araliklar, float(videolar[vid]["fps"]))}
    return sonuc


def main():
    tum = karsilastir()
    duzeltmeli = [r for r in tum.values() if r["kural"] != "7c"]
    satirlar = sorted((r for r in tum.values() if r["kural"] == "7c"), key=lambda r: (r["sinif"], r["kayit_id"]))
    with open(CIKTI / "resmi_karsilastirma.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(satirlar[0].keys()))
        w.writeheader()
        w.writerows(satirlar)

    sinif = defaultdict(Counter)
    for r in satirlar:
        sinif[r["sinif"]][r["durum"]] += 1
        sinif["GENEL"][r["durum"]] += 1

    def ozet(c):
        n = sum(c.values())
        return {"klip": n, **{d: c[d] for d in ("icinde", "kismen", "yakin", "uzak")},
                "icinde_orani": round(c["icinde"] / n, 3),
                "ortusen_orani": round((c["icinde"] + c["kismen"]) / n, 3),
                "yakin_dahil_orani": round((c["icinde"] + c["kismen"] + c["yakin"]) / n, 3)}

    tablo = {s: ozet(c) for s, c in sorted(sinif.items(), key=lambda x: (x[0] == "GENEL", x[0]))}
    toplam_klip = sum(1 for s in open(CIKTI / "manifest_chain.jsonl", encoding="utf-8") if s.strip())
    bilgi = {"zaman": datetime.now().isoformat(timespec="seconds"),
             "etiket_dosyasi": str(ETIKET.relative_to(KOK)),
             "etiket_sha256": hashlib.sha256(ETIKET.read_bytes()).hexdigest(),
             "olculen_klip": len(satirlar), "toplam_klip": toplam_klip,
             "esikler": {"icinde_ortusme": ICINDE, "yakin_sn": YAKIN_SN},
             "siniflar": tablo,
             "not": "Resmî etiketler test videolarına aittir; yalnız veri kalitesi ölçümünde kullanıldı, "
                    "eğitime/ayar seçimine girmez. Az klipli sınıflarda (n<10) oranlar güvenilmezdir."}
    with open(CIKTI / "resmi_karsilastirma.json", "w", encoding="utf-8") as f:
        json.dump(bilgi, f, ensure_ascii=False, indent=2)

    yuzde = lambda x: f"%{100 * x:.0f}"
    metin = [f"KLİPLER × RESMÎ ZAMAN ETİKETLERİ — {bilgi['zaman']}",
             f"Ölçülen klip: {len(satirlar)} / {toplam_klip} (yalnız resmî etiketi olan 140 videodan gelenler)", "",
             f"{'Sınıf':<14}{'n':>4}{'iç':>4}{'kıs':>5}{'yak':>5}{'uzak':>5}   {'içinde':>6} {'örtüşen':>7} {'≤5sn':>5}"]
    for s, d in tablo.items():
        uyari = "  (az klip)" if d["klip"] < 10 and s != "GENEL" else ""
        metin.append(f"{s:<14}{d['klip']:>4}{d['icinde']:>4}{d['kismen']:>5}{d['yakin']:>5}{d['uzak']:>5}   "
                     f"{yuzde(d['icinde_orani']):>6} {yuzde(d['ortusen_orani']):>7} {yuzde(d['yakin_dahil_orani']):>5}{uyari}")
    # Düzeltilmiş sınıflar: kurallar resmî etikete BAKILMADAN yazıldı; bu satır yalnız SONRADAN ölçümdür.
    for kural in sorted({r["kural"] for r in duzeltmeli}):
        c = Counter(r["durum"] for r in duzeltmeli if r["kural"] == kural)
        d = ozet(c)
        bilgi.setdefault("duzeltmeler", {})[kural] = d
        metin.append(f"{'↳ ' + kural:<14}{d['klip']:>4}{d['icinde']:>4}{d['kismen']:>5}{d['yakin']:>5}{d['uzak']:>5}   "
                     f"{yuzde(d['icinde_orani']):>6} {yuzde(d['ortusen_orani']):>7} {yuzde(d['yakin_dahil_orani']):>5}"
                     "  (düzeltme, sonradan ölçüm)")
    if duzeltmeli:
        with open(CIKTI / "resmi_karsilastirma.json", "w", encoding="utf-8") as f:
            json.dump(bilgi, f, ensure_ascii=False, indent=2)
        with open(CIKTI / "resmi_karsilastirma_duzeltmeler.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(duzeltmeli[0].keys()))
            w.writeheader()
            w.writerows(sorted(duzeltmeli, key=lambda r: r["kayit_id"]))
    metin += ["", "içinde: klibin ≥%50'si resmî olay aralığında; kısmen: biraz örtüşüyor; yakın: örtüşmüyor ama ≤5 sn;",
              "uzak: >5 sn. Resmî etiketler dar olabilir; sonuç elle kontrolle birlikte yorumlanır."]
    (CIKTI / "resmi_karsilastirma.txt").write_text("\n".join(metin) + "\n", encoding="utf-8")
    print("\n".join(metin))


if __name__ == "__main__":
    main()
