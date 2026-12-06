"""
ADIM 7b — Nihai olay aralıkları (veri/olay_araliklari.csv)

Her suç videosu için hangi cümlelerin "suç anı" sayılacağı şu öncelikle belirlenir:
  1. insan        : veri/olay_kararlari.csv içinde "incelendi" = true olan satır (kullanıcının onayı)
  2. claude_gecici: veri/claude_karar/claude_kararlari.json (Claude'un yalnızca metne dayalı ön kararı;
                    kullanıcı kontrol edene kadar GEÇİCİ)
  3. otomatik     : Adım 7a anahtar kelime önerisi (şüpheli bulunmayan, incelenmeyen videolar)
Seçilen cümlelerin zamanları 7a ile aynı kuralla aralığa çevrilir (<= 2 sn boşluk birleşir, ±1 sn pay).
"Olay yok" kararı verilen videoda aralık yoktur.

Bu aralıklar yalnızca bir videonun EĞİTİM/VAL rolünde olduğu katlarda kullanılmalıdır. Test videosunun
UCA metni modele girmez; kat rolleri her satırda yazılıdır.

Çıktılar:
  veri/olay_araliklari.csv            video başına aralıklar ve kaynak
  manifest/olay_araliklari_ozet.json  sayılar, durum (GECICI/NIHAI), resmî etiketle ölçüm

Çalıştırma:  py kod/adim7b_olay_araliklari.py
"""
import csv, json, datetime
from collections import Counter
import numpy as np
from adim7_olay_onerileri import KOK, araliklar, maske, resmi_zamanlar


def insan_kararlari():
    f = KOK / "veri/olay_kararlari.csv"
    if not f.exists():
        return {}
    out = {}
    for r in csv.DictReader(open(f, encoding="utf-8-sig")):
        if r["incelendi"].strip().lower() == "true":
            out[r["video_id"]] = {"secili": [int(x) for x in r["secili_cumleler"].split()],
                                  "olay_yok": r["olay_yok"].strip().lower() == "true", "not": r["not"]}
    return out


def main():
    oneri = json.load(open(KOK / "veri/olay_onerileri.json", encoding="utf-8"))
    ck_f = KOK / "veri/claude_karar/claude_kararlari.json"
    CK = json.load(open(ck_f, encoding="utf-8"))["kararlar"] if ck_f.exists() else {}
    INS = insan_kararlari()
    bolme = {r["video_id"]: r for r in csv.DictReader(open(KOK / "bolme/bolme_tablosu.csv", encoding="utf-8-sig"))}
    resmi = resmi_zamanlar()

    satirlar, olcum = [], []
    for vid, s in sorted(oneri.items()):
        T = s["sure"]
        if vid in INS:
            kaynak, k = "insan", INS[vid]
        elif vid in CK:
            kaynak, k = "claude_gecici", CK[vid]
        else:
            kaynak, k = "otomatik", {"secili": s["onerilen_cumleler"], "olay_yok": not s["onerilen_cumleler"], "not": ""}
        secili = [] if k["olay_yok"] else sorted(k["secili"])
        ar = araliklar(s["cumleler"], set(secili), T) if secili else []
        roller = [bolme[vid][f"kat{i}"] for i in range(1, 5)]
        satirlar.append({
            "video_id": vid, "sinif": s["sinif"], "sure_sn": round(T, 2), "kaynak": kaynak,
            "olay_yok": bool(k["olay_yok"]),
            "araliklar": ";".join(f"{a:.2f}-{b:.2f}" for a, b in ar),
            "olay_sn": round(sum(b - a for a, b in ar), 2),
            "olay_orani": round(float(maske(ar, T).mean()), 3) if ar else 0.0,
            "secili_cumleler": " ".join(map(str, secili)),
            "kat1": roller[0], "kat2": roller[1], "kat3": roller[2], "kat4": roller[3],
            "egitimde_kullanilir": any(r in ("train", "val") for r in roller),
            "uyari": "⚠" in k.get("not", ""),
        })
        if vid in resmi and ar:
            mg, mo = maske(resmi[vid], T), maske(ar, T)
            olcum.append(((mg & mo).sum() / max(1, mg.sum()), (mg & mo).sum() / max(1, mo.sum()), mo.mean(), mg.mean()))

    alanlar = list(satirlar[0])
    with open(KOK / "veri/olay_araliklari.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, alanlar); w.writeheader(); w.writerows(satirlar)

    kc = Counter(r["kaynak"] for r in satirlar)
    durum = "GECICI" if kc["claude_gecici"] else "NIHAI"
    egit = [r for r in satirlar if r["egitimde_kullanilir"]]
    o = np.array(olcum) if olcum else np.zeros((1, 4))
    oz = {
        "adim": "7b - olay aralıkları",
        "olusturma_zamani": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "durum": durum,
        "durum_aciklama": ("Claude'un metne dayalı ön kararları kullanıcı onayı olmadan kullanıldı; kullanıcı "
                           "olay_kararlari.csv'yi verince yeniden çalıştırılacak.") if durum == "GECICI" else
                          "Tüm incelenen videolar kullanıcı onaylı.",
        "video_sayisi": len(satirlar), "kaynaklar": dict(kc),
        "olay_yok": sum(r["olay_yok"] for r in satirlar),
        "uyarili": sum(r["uyari"] for r in satirlar),
        "egitim_val_rolunde_video": len(egit),
        "egitim_val_araligi_olan": sum(1 for r in egit if r["araliklar"]),
        "ortalama_olay_orani": round(float(np.mean([r["olay_orani"] for r in satirlar if r["araliklar"]])), 3),
        "toplam_olay_saat": round(sum(r["olay_sn"] for r in satirlar) / 3600, 2),
        "resmi_etiketle_olcum": {"video_sayisi": len(olcum), "ortalama_kapsama": round(float(o[:, 0].mean()), 3),
                                 "ortalama_kesinlik": round(float(o[:, 1].mean()), 3),
                                 "ortalama_secilen_oran": round(float(o[:, 2].mean()), 3),
                                 "ortalama_resmi_oran": round(float(o[:, 3].mean()), 3)},
    }
    json.dump(oz, open(KOK / "manifest/olay_araliklari_ozet.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(oz, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
