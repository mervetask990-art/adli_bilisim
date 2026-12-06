"""
ADIM 4 — Otomatik sızıntı testleri

Adım 3'ün ürettiği bölme listelerini bağımsız olarak denetler. Her test GEÇTİ/KALDI
yazar; biri bile KALDI ise çıkış kodu 1 olur ve sonraki adımlara geçilmez.
Rapor: bolme/sizinti_raporu.txt

Çalıştırma:  py kod/adim4_sizinti_testi.py
"""
import csv, hashlib, json, sys, datetime
from collections import Counter, defaultdict
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
AR = KOK / "resmi_bolme/UCF_Crimes-Train-Test-Split/Action_Recognition_splits"
B = KOK / "bolme"
KATLAR = [1, 2, 3, 4]
sonuclar = []


def test(ad, kosul, ayrinti=""):
    sonuclar.append((ad, bool(kosul), ayrinti))


def oku(p):
    return [Path(l.split()[0]).stem for l in open(p, encoding="utf-8") if l.strip()]


def main():
    vid = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8"))}
    man = json.load(open(B / "bolme_manifest.json", encoding="utf-8"))
    L = {(k, a): oku(B / f"kat{k}_{a}.txt") for k in KATLAR for a in ("train", "val", "test")}
    resmi_test = {k: oku(AR / f"test_00{k}.txt") for k in KATLAR}
    resmi = set().union(*resmi_test.values(), *(oku(AR / f"train_00{k}.txt") for k in KATLAR))
    gruplar = man["gruplar"]
    grup_of = {v: g for g, d in gruplar.items() for v in d["uyeler"]}
    celiskili = {v for d in gruplar.values() if d["etiket_celiskisi"] for v in d["uyeler"]}

    # 0. Dosya bütünlüğü
    for p in sorted(B.glob("kat*.txt")):
        test(f"Mühür: {p.name} SHA-256 manifestle aynı",
             hashlib.sha256(p.read_bytes()).hexdigest() == man["cikti_sha256"].get(p.name))
    test("Tüm listelerdeki videolar envanterde var",
         all(v in vid for l in L.values() for v in l))
    test("Listelerde tekrar eden satır yok", all(len(l) == len(set(l)) for l in L.values()))

    for k in KATLAR:
        tr, va, te = (set(L[k, a]) for a in ("train", "val", "test"))
        # 1. Kümeler ayrık
        test(f"Kat {k}: eğitim ∩ test = ∅", not tr & te, sorted(tr & te))
        test(f"Kat {k}: val ∩ test = ∅", not va & te, sorted(va & te))
        test(f"Kat {k}: eğitim ∩ val = ∅", not tr & va, sorted(tr & va))
        # 2. Test = resmî liste (K1)
        test(f"Kat {k}: test listesi resmî listeyle birebir aynı", te == set(resmi_test[k]))
        # 3. Sınıf dengesi
        ct, cv = Counter(vid[v]["sinif"] for v in te), Counter(vid[v]["sinif"] for v in va)
        test(f"Kat {k}: testte 14 sınıf × 12 video", len(ct) == 14 and set(ct.values()) == {12}, dict(ct))
        test(f"Kat {k}: val'de 14 sınıf × 6 video", len(cv) == 14 and set(cv.values()) == {6}, dict(cv))
        test(f"Kat {k}: val yalnızca resmî eğitim listesinden", va <= resmi - set(resmi_test[k]))
        # 4. İçerik düzeyinde sızıntı (SHA-256)
        sha_te = {vid[v]["sha256"] for v in te}
        test(f"Kat {k}: eğitim/val'de test videosuyla aynı SHA-256 yok",
             not {vid[v]["sha256"] for v in tr | va} & sha_te)
        # 5. Benzer gruplar bölünmemiş (K2)
        bolunen = [g for g in gruplar if set(gruplar[g]["uyeler"]) & te and set(gruplar[g]["uyeler"]) & (tr | va)]
        test(f"Kat {k}: hiçbir benzer grup eğitim/val ile test arasında bölünmemiş", not bolunen, bolunen)
        # 6. Etiket çelişkili kopyalar eğitim/val'de yok (K3)
        test(f"Kat {k}: etiket çelişkili kopyalar eğitim/val'de yok", not celiskili & (tr | va),
             sorted(celiskili & (tr | va)))
        # 7. Eğitimde grup başına tek video (K4)
        c = Counter(grup_of[v] for v in tr if v in grup_of)
        test(f"Kat {k}: eğitimde her gruptan en çok 1 video", all(n == 1 for n in c.values()), dict(c))
        # 8. Ek videolar testte yok (K6)
        test(f"Kat {k}: bölme dışı (ek) videolar testte yok", te <= resmi)
        test(f"Kat {k}: bölme dışı (ek) videolar val'de yok", va <= resmi, sorted(va - resmi))

    # 9. Katlar arası
    tum_test = [v for k in KATLAR for v in L[k, "test"]]
    test("Test katları ayrık (her video en çok bir kez test)", len(tum_test) == len(set(tum_test)))
    # Resmî bölmede 4 × 168 = 672 video test edilir; 28 video (sınıf başına 2) hiçbir katta
    # teste girmez, hep eğitimde kalır. Bu resmî protokolün özelliğidir.
    test("Test katları birlikte resmî bölmenin 672 test videosunu kapsıyor (700 videonun 28'i hiç test edilmez)",
         set(tum_test) <= resmi and len(set(tum_test)) == 672 and len(resmi) == 700)
    test("Her katta eğitim kümesi boş değil ve 14 sınıf içeriyor",
         all(len({vid[v]["sinif"] for v in L[k, "train"]}) == 14 for k in KATLAR))

    # 10. Ek (bölme dışı) videoların görsel kopya taraması (pHash; kod/ek_normal.py benzer)
    ek = sorted(set(vid) - resmi)
    if ek:
        rap_yol = KOK / "veri/ek_normal/benzerlik_raporu.csv"
        rap = {r["video_id"]: r for r in csv.DictReader(open(rap_yol, encoding="utf-8-sig"))} if rap_yol.exists() else {}
        # Adım 2 taraması ilk 1000 videoyu kapsar (pHash önbelleği); sonradan eklenenler ek_normal.py ile taranır
        adim2 = set(json.load(open(KOK / "veri/ek_normal/phash_mevcut.json")))
        taranmamis = [v for v in ek if v not in adim2 and v not in rap]
        test(f"Ek videoların hepsi pHash taramasından geçmiş ({len(ek)} video: {len(ek) - len(rap)} Adım 2, {len(rap)} ek Normal)",
             not taranmamis, taranmamis)
        kirli = [v for v in ek if v in rap and (rap[v]["durum"] != "secildi" or float(rap[v]["en_yuksek_eslesme_orani"] or 0) >= 0.5)]
        test("Ek videoların hiçbiri mevcut videolarla (test dahil) görsel kopya değil (eşleşme < 0,5)", not kirli, kirli)

    gecen = sum(s for _, s, _ in sonuclar)
    satirlar = [f"Sızıntı testi raporu — {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}",
                f"Sonuç: {gecen}/{len(sonuclar)} test GEÇTİ", ""]
    for ad, s, ay in sonuclar:
        satirlar.append(f"[{'GEÇTİ' if s else 'KALDI'}] {ad}" + ("" if s or not ay else f"  -> {ay}"))
    satirlar += ["", "Kat bazında sayılar (eğitim / val / test):"]
    for k in KATLAR:
        satirlar.append(f"  Kat {k}: {len(L[k, 'train'])} / {len(L[k, 'val'])} / {len(L[k, 'test'])}")
        tr = Counter(vid[v]["sinif"] for v in L[k, "train"])
        satirlar.append("    eğitim sınıf sayıları: " + ", ".join(f"{s} {n}" for s, n in sorted(tr.items())))
    (B / "sizinti_raporu.txt").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print("\n".join(satirlar))
    return gecen == len(sonuclar)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
