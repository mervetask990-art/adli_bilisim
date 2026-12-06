"""
ADIM 3 — Sızıntısız 4 katlı bölme (UCF-Crime resmî Action Recognition bölmesi)

Girdiler:
  resmi_bolme/.../Action_Recognition_splits/{train,test}_00{1-4}.txt   resmî 4 kat
  manifest/videolar.csv          Adım 1: 1000 video + SHA-256
  manifest/benzer_adaylar.csv    Adım 2: insan onaylı kararlar (karar sütunu)

Kurallar:
  K1  Test listeleri resmî listeyle BİREBİR aynıdır (karşılaştırılabilirlik).
  K2  Benzer grup: 'ayni_video' kararlı çiftler birleşimle (union-find) gruplanır.
      Bir grubun herhangi bir üyesi bir katın testindeyse, grubun diğer üyeleri
      o katın eğitim ve val kümelerine giremez.
  K3  Etiket çelişkili gruplar (aynı kayıt, farklı sınıf etiketleri) hiçbir katta
      eğitim/val'e girmez; testte resmî etiketleriyle kalır.
  K4  Eğitimde her gruptan en çok bir video bulunur (kopya ağırlığı önlenir).
  K5  Val: her katta, resmî eğitim listesinden sınıf başına 6 video; grupsuz
      videolardan, sabit tohumla seçilir.
  K6  Resmî bölmede yer almayan (ek) videolar yalnızca eğitime girer, asla teste.

Çıktılar (bolme/):
  kat{k}_train.txt, kat{k}_val.txt, kat{k}_test.txt   (her satır bir video_id)
  bolme_tablosu.csv     her video için 4 kattaki rolü ve dışlanma nedeni
  bolme_manifest.json   kurallar, tohum, sayılar, liste dosyalarının SHA-256'ları
  ../manifest/benzer_gruplar.csv

Çalıştırma:  py kod/adim3_bolme.py
"""
import csv, hashlib, json, random, datetime
from collections import Counter, defaultdict
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
AR = KOK / "resmi_bolme/UCF_Crimes-Train-Test-Split/Action_Recognition_splits"
CIKTI = KOK / "bolme"
TOHUM = 2026
VAL_SINIF_BASINA = 6
KATLAR = [1, 2, 3, 4]


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def liste_oku(p):
    return [Path(l.split()[0]).stem for l in open(p, encoding="utf-8") if l.strip()]


def gruplari_kur(videolar):
    ebeveyn = {}
    def bul(x):
        ebeveyn.setdefault(x, x)
        while ebeveyn[x] != x:
            ebeveyn[x] = ebeveyn[ebeveyn[x]]
            x = ebeveyn[x]
        return x
    for r in csv.DictReader(open(KOK / "manifest/benzer_adaylar.csv", encoding="utf-8-sig")):
        if r["karar"].strip() == "ayni_video":
            ebeveyn[bul(r["video_kisa"])] = bul(r["video_uzun"])
    gruplar = defaultdict(set)
    for v in list(ebeveyn):
        gruplar[bul(v)].add(v)
    sonuc = {}
    for i, uyeler in enumerate(sorted((sorted(g) for g in gruplar.values() if len(g) > 1)), 1):
        siniflar = {videolar[v]["sinif"] for v in uyeler}
        sonuc[f"G{i:02d}"] = {"uyeler": uyeler, "etiket_celiskisi": len(siniflar) > 1}
    return sonuc


def main():
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8"))}
    test = {k: liste_oku(AR / f"test_00{k}.txt") for k in KATLAR}
    train_resmi = {k: liste_oku(AR / f"train_00{k}.txt") for k in KATLAR}
    resmi = set().union(*test.values(), *train_resmi.values())
    eksik = resmi - set(videolar)
    assert not eksik, f"Resmî listede olup elde olmayan video: {sorted(eksik)}"
    ek = sorted(set(videolar) - resmi)

    gruplar = gruplari_kur(videolar)
    grup_of = {v: g for g, d in gruplar.items() for v in d["uyeler"]}
    celiskili = {v for d in gruplar.values() if d["etiket_celiskisi"] for v in d["uyeler"]}

    with open(KOK / "manifest/benzer_gruplar.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["grup", "video_id", "sinif", "sha256", "etiket_celiskisi", "resmi_test_kati"])
        for g, d in gruplar.items():
            for v in d["uyeler"]:
                kat = next((k for k in KATLAR if v in test[k]), "")
                w.writerow([g, v, videolar[v]["sinif"], videolar[v]["sha256"], d["etiket_celiskisi"], kat])

    CIKTI.mkdir(exist_ok=True)
    roller = {v: {} for v in videolar}
    neden = defaultdict(dict)
    sayilar = {}
    for k in KATLAR:
        test_k = set(test[k])
        yasakli_grup = {grup_of[v] for v in test_k if v in grup_of}

        def uygun(v):
            if v in test_k:
                return False
            if v in celiskili:
                neden[v][k] = "etiket çelişkili kopya (K3)"; return False
            if v in grup_of and grup_of[v] in yasakli_grup:
                neden[v][k] = "kopyası bu katın testinde (K2)"; return False
            return True

        # K5: val yalnızca resmî eğitim listesinden, grupsuz videolardan
        rnd = random.Random(TOHUM * 10 + k)
        val_k = []
        aday_sinif = defaultdict(list)
        for v in sorted(train_resmi[k]):
            if uygun(v) and v not in grup_of:
                aday_sinif[videolar[v]["sinif"]].append(v)
        for s in sorted(aday_sinif):
            val_k += sorted(rnd.sample(aday_sinif[s], VAL_SINIF_BASINA))

        # Eğitim: resmî eğitim (val hariç) + ek videolar; K4: grup başına tek temsilci
        train_k, alinan_grup = [], set()
        for v in sorted(set(train_resmi[k]) - set(val_k)) + ek:
            if not uygun(v):
                continue
            if v in grup_of:
                g = grup_of[v]
                if g in alinan_grup:
                    neden[v][k] = "grubun başka üyesi eğitimde (K4)"; continue
                alinan_grup.add(g)
            train_k.append(v)

        for ad, liste in (("train", train_k), ("val", val_k), ("test", test[k])):
            (CIKTI / f"kat{k}_{ad}.txt").write_text("\n".join(sorted(liste)) + "\n", encoding="utf-8")
            for v in liste:
                roller[v][k] = ad
        sayilar[k] = {ad: dict(sorted(Counter(videolar[v]["sinif"] for v in l).items()))
                      for ad, l in (("train", train_k), ("val", val_k), ("test", test[k]))}

    with open(CIKTI / "bolme_tablosu.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["video_id", "sinif", "sha256", "kaynak", "grup"] +
                   [f"kat{k}" for k in KATLAR] + [f"kat{k}_neden" for k in KATLAR])
        for v in sorted(videolar):
            w.writerow([v, videolar[v]["sinif"], videolar[v]["sha256"],
                        "resmi" if v in resmi else "ek", grup_of.get(v, "")] +
                       [roller[v].get(k, "disarida") for k in KATLAR] +
                       [neden[v].get(k, "") for k in KATLAR])

    json.dump({
        "adim": "3 - sızıntısız 4 katlı bölme",
        "olusturma_zamani": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "protokol": "UCF-Crime resmî Action Recognition bölmesi, 4 kat, 14 sınıf x 50 video",
        "kurallar": {"K1": "test = resmî liste", "K2": "grup testteyse kopyası eğitim/val'e girmez",
                     "K3": "etiket çelişkili kopyalar eğitim/val'e girmez",
                     "K4": "eğitimde grup başına tek video", "K5": f"val: sınıf başına {VAL_SINIF_BASINA}, grupsuz, tohumlu",
                     "K6": "ek videolar yalnızca eğitimde"},
        "tohum": TOHUM, "val_tohumu": {k: TOHUM * 10 + k for k in KATLAR},
        "gruplar": {g: {"uyeler": d["uyeler"], "etiket_celiskisi": d["etiket_celiskisi"]} for g, d in gruplar.items()},
        "ek_video_sayisi": len(ek),
        "sayilar": sayilar,
        "kaynak_sha256": {p.name: sha256(p) for p in sorted(AR.glob("*_00*.txt"))},
        "girdi_sha256": {"videolar.csv": sha256(KOK / "manifest/videolar.csv"),
                         "benzer_adaylar.csv": sha256(KOK / "manifest/benzer_adaylar.csv")},
        "cikti_sha256": {p.name: sha256(p) for p in sorted(CIKTI.glob("kat*.txt"))},
    }, open(CIKTI / "bolme_manifest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(f"Gruplar: {len(gruplar)} (etiket çelişkili: {sum(d['etiket_celiskisi'] for d in gruplar.values())})")
    for k in KATLAR:
        t = {a: sum(sayilar[k][a].values()) for a in ("train", "val", "test")}
        print(f"Kat {k}: eğitim {t['train']}, val {t['val']}, test {t['test']}")


if __name__ == "__main__":
    main()
