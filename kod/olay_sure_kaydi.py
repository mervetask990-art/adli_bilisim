# -*- coding: utf-8 -*-
"""Ham video süresi ile olay klibi aralığının (PTS) örtüşme kaydı.

Son klip seti (1.216): dokunulmayan 4 sınıfta ilk kural (7c, manifest_chain.jsonl),
düzeltilen 9 sınıfta v2 kuralı (duzeltmeler/<Sınıf>_v2.jsonl).

Her klip için:
  - ham videonun toplam süresi (manifest/videolar.csv),
  - klibin başlangıç/bitiş zamanı ve kare numarası,
  - bu aralığa düşen kanıt karelerinin PTS değerleri (manifest/kareler.csv),
  - test videolarında resmî zaman etiketiyle örtüşme (yalnız sonradan ölçüm; varsa).

Hiçbir dosyayı değiştirmez; yalnız raporlar/ekler/ altına yazar.
Kullanım: python kod/olay_sure_kaydi.py
"""
import csv, glob, json, os, statistics
from collections import defaultdict

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CIKTI = os.path.join(KOK, "raporlar", "ekler")
UZUN_SN = 600  # "uzun video" eşiği: 10 dakika


def oku_csv(yol):
    with open(yol, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def son_klipler():
    v1 = [json.loads(l) for l in open(os.path.join(KOK, "olay_klipleri", "manifest_chain.jsonl"), encoding="utf-8")]
    yollar = sorted(glob.glob(os.path.join(KOK, "olay_klipleri", "duzeltmeler", "*_v2.jsonl")))
    duzeltilen = {os.path.basename(p)[:-len("_v2.jsonl")] for p in yollar}
    v2 = [json.loads(l) for p in yollar for l in open(p, encoding="utf-8")]
    son = []
    for r in v1:
        if r["sinif"] in duzeltilen:
            continue
        r = dict(r)
        r["kural"] = "7c"
        r["video_id"] = os.path.basename(r["orijinal_video"])[:-4]
        son.append(r)
    for r in v2:
        r = dict(r)
        r["kural"] = r.get("kural_surumu", "v2")
        son.append(r)
    return son


def main():
    os.makedirs(CIKTI, exist_ok=True)
    klipler = son_klipler()
    assert len(klipler) == 1216, len(klipler)

    sure = {r["video_id"]: float(r["sure_sn"]) for r in oku_csv(os.path.join(KOK, "manifest", "videolar.csv"))}
    pts = defaultdict(list)
    for r in oku_csv(os.path.join(KOK, "manifest", "kareler.csv")):
        pts[r["video_id"]].append(float(r["pts_sn"]))
    for v in pts.values():
        v.sort()
    resmi = {}
    for ad in ("resmi_karsilastirma.csv", "resmi_karsilastirma_duzeltmeler.csv"):
        yol = os.path.join(KOK, "olay_klipleri", ad)
        if os.path.exists(yol):
            for r in oku_csv(yol):
                resmi[r["kayit_id"]] = r

    satirlar = []
    for k in klipler:
        vid = k["video_id"]
        vs = sure[vid]
        bas, bit = float(k["baslangic_sn"]), float(k["bitis_sn"])
        icerde = [p for p in pts.get(vid, []) if bas <= p <= bit]
        rm = resmi.get(k["kayit_id"], {})
        satirlar.append({
            "kayit_id": k["kayit_id"],
            "kural": k["kural"],
            "sinif": k["sinif"],
            "video_id": vid,
            "video_sha256_ilk16": k["orijinal_video_sha256"][:16],
            "video_sure_sn": f"{vs:.3f}",
            "klip_baslangic_kare": k["baslangic_kare"],
            "klip_bitis_kare": k["bitis_kare"],
            "klip_baslangic_sn": f"{bas:.3f}",
            "klip_bitis_sn": f"{bit:.3f}",
            "klip_sure_sn": f"{bit - bas:.3f}",
            "video_icinde_mi": "evet" if 0 <= bas < bit <= vs + 0.05 else "HAYIR",
            "videonun_yuzdesi": f"{100 * (bit - bas) / vs:.2f}",
            "kanit_kare_sayisi": len(icerde),
            "ilk_kanit_pts_sn": f"{icerde[0]:.3f}" if icerde else "",
            "son_kanit_pts_sn": f"{icerde[-1]:.3f}" if icerde else "",
            "resmi_aralik_sn": rm.get("resmi_araliklar_sn", ""),
            "resmi_ortusme_orani": rm.get("ortusme_orani", ""),
        })

    csv_yol = os.path.join(CIKTI, "olay_klibi_sure_pts_kaydi.csv")
    with open(csv_yol, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(satirlar[0]))
        w.writeheader()
        w.writerows(satirlar)

    # Özet: video başına toplam süre / klip süresi
    vid_klip = defaultdict(float)
    for s in satirlar:
        vid_klip[s["video_id"]] += float(s["klip_sure_sn"])
    def ozet(videolar):
        ham = sum(sure[v] for v in videolar)
        klip = sum(vid_klip[v] for v in videolar)
        return len(videolar), ham, klip
    tum = list(vid_klip)
    uzun = [v for v in tum if sure[v] >= UZUN_SN]
    disari = [s for s in satirlar if s["video_icinde_mi"] != "evet"]
    kanitsiz = [s for s in satirlar if s["kanit_kare_sayisi"] == 0]
    resmili = [float(s["resmi_ortusme_orani"]) for s in satirlar if s["resmi_ortusme_orani"]]
    en_uzun = sorted(tum, key=lambda v: -sure[v])[:5]

    satir = []
    satir.append("OLAY KLİBİ – HAM VİDEO SÜRESİ VE PTS ÖRTÜŞME KAYDI")
    satir.append(f"Kayıt: raporlar/ekler/olay_klibi_sure_pts_kaydi.csv ({len(satirlar)} klip)")
    satir.append("Kaynak: olay_klipleri/manifest_chain.jsonl (7c, 4 sınıf) + olay_klipleri/duzeltmeler/*_v2.jsonl (9 sınıf),")
    satir.append("        manifest/videolar.csv (süre), manifest/kareler.csv (kanıt karesi PTS).")
    satir.append("")
    for ad, vl in (("Tüm klipli suç videoları", tum), (f"Uzun videolar (>= {UZUN_SN // 60} dk)", uzun)):
        n, ham, klip = ozet(vl)
        satir.append(f"{ad}: {n} video, ham süre {ham / 3600:.2f} sa, klip süresi {klip / 3600:.2f} sa "
                     f"-> işlenen pay %{100 * klip / ham:.1f}, atlanan %{100 - 100 * klip / ham:.1f}")
    satir.append("")
    satir.append(f"Video sınırı dışına taşan klip: {len(disari)}")
    satir.append(f"İçinde hiç kanıt karesi (PTS) olmayan klip: {len(kanitsiz)}")
    satir.append(f"Klip süresi medyanı: {statistics.median(float(s['klip_sure_sn']) for s in satirlar):.1f} sn")
    if resmili:
        kesisen = sum(1 for o in resmili if o > 0)
        satir.append(f"Resmî etiketi olan (test) klipler: {len(resmili)}; resmî aralıkla kesişen {kesisen} "
                     f"(%{100 * kesisen / len(resmili):.0f}); örtüşme oranı medyanı {statistics.median(resmili):.3f}"
                     " (resmî etiket yalnız sonradan ölçüm)")
    satir.append("")
    satir.append("En uzun 5 video:")
    for v in en_uzun:
        ks = [s for s in satirlar if s["video_id"] == v]
        satir.append(f"  {v}: {sure[v] / 60:.1f} dk, {len(ks)} klip, toplam {vid_klip[v]:.1f} sn "
                     f"(%{100 * vid_klip[v] / sure[v]:.2f}); aralıklar: "
                     + ", ".join(f"{s['klip_baslangic_sn']}-{s['klip_bitis_sn']}" for s in ks[:4])
                     + (" ..." if len(ks) > 4 else ""))
    txt_yol = os.path.join(CIKTI, "olay_klibi_sure_pts_ozet.txt")
    open(txt_yol, "w", encoding="utf-8").write("\n".join(satir) + "\n")
    print("\n".join(satir))


if __name__ == "__main__":
    main()
