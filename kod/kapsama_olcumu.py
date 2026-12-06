"""UCA olay kapsama ölçümü (Öneri formu H1 ölçütü: UCA olaylarının ≥ %80'inde seçili kare).

Bir UCA olayı (cümle, [bas_sn, bit_sn]) "kapsanmış" sayılır: o aralıkta PTS'si bulunan
en az bir kanıt karesi (manifest/kareler.csv) varsa. Kare seçimi UCA'yı kullanmadığı için
ölçüm yanlı değildir. Sonuç sınıf, kaynak (UCA Train/Val/Test) ve olay süresine göre kırılır.

Çıktı: manifest/kapsama_raporu.json ve ekrana tablo.
"""
import bisect, csv, json, sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
KOK = Path(__file__).resolve().parent.parent
ESIK = 0.80


def main():
    uca = json.load(open(KOK / "veri" / "uca_temiz.json", encoding="utf-8"))
    kare = defaultdict(list)
    for s in csv.DictReader(open(KOK / "manifest" / "kareler.csv", encoding="utf-8-sig")):
        kare[s["video_id"]].append(float(s["pts_sn"]))
    for v in kare.values():
        v.sort()

    def bos():
        return [0, 0]
    sinif, kaynak, sure_k = defaultdict(bos), defaultdict(bos), defaultdict(bos)
    toplam = [0, 0]; karesiz_video = []; guvenilmez = 0
    for vid, v in uca.items():
        if not v.get("zaman_guvenilir", True):
            guvenilmez += 1; continue
        if vid not in kare:
            karesiz_video.append(vid); continue
        ts = kare[vid]
        for c in v["cumleler"]:
            a, b = c["bas_sn"], c["bit_sn"]
            i = bisect.bisect_left(ts, a - 1e-6)
            ok = i < len(ts) and ts[i] <= b + 1e-6
            d = b - a
            kova = "<2 sn" if d < 2 else "2–5 sn" if d < 5 else "5–10 sn" if d < 10 else "≥10 sn"
            for sayac in (toplam, sinif[v["sinif"]], kaynak[v["uca_kaynak"]], sure_k[kova]):
                sayac[0] += ok; sayac[1] += 1

    def oran(x):
        return round(x[0] / x[1], 4) if x[1] else None
    rapor = dict(olcut=f"UCA olaylarının ≥ %{int(ESIK * 100)}'inde seçili kare",
                 kapsanan=toplam[0], olay=toplam[1], oran=oran(toplam), gecti=oran(toplam) >= ESIK,
                 sinif={k: dict(kapsanan=x[0], olay=x[1], oran=oran(x)) for k, x in sorted(sinif.items())},
                 uca_kaynak={k: dict(kapsanan=x[0], olay=x[1], oran=oran(x)) for k, x in sorted(kaynak.items())},
                 olay_suresi={k: dict(kapsanan=x[0], olay=x[1], oran=oran(x)) for k, x in sure_k.items()},
                 zamani_guvenilmez_video=guvenilmez, karesi_olmayan_video=karesiz_video)
    json.dump(rapor, open(KOK / "manifest" / "kapsama_raporu.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"UCA olay kapsama: {toplam[0]}/{toplam[1]} = %{100 * oran(toplam):.2f}  →  "
          f"{'GEÇTİ' if rapor['gecti'] else 'KALDI'} (hedef ≥ %{int(ESIK * 100)})")
    for baslik, d in (("Sınıf", rapor["sinif"]), ("UCA kaynağı", rapor["uca_kaynak"]), ("Olay süresi", rapor["olay_suresi"])):
        print(f"\n{baslik}:")
        for k, x in d.items():
            print(f"  {k:<22} {x['kapsanan']:>5}/{x['olay']:<5} %{100 * x['oran']:.1f}")
    if karesiz_video:
        print(f"\nUYARI: karesi olmayan {len(karesiz_video)} video: {karesiz_video[:10]}")


if __name__ == "__main__":
    main()
