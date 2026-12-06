"""
ADIM 5 — UCA eşleme ve metin temizliği

Ne yapar:
  1. UCA (UCF-Crime Annotation) json dosyalarını okur; kaynak dosyaların SHA-256'sını
     kaydeder. Orijinal UCA dosyalarına dokunulmaz.
  2. Her videoya UCA açıklamasını bağlar; UCA süresini gerçek video süresiyle karşılaştırır.
  3. Metni temizler; yapılan HER değişikliği kayda geçirir:
       - Unicode normalleştirme (NFKC) ve tipografik tırnakları düz tırnağa çevirme
       - baş/son ve çift boşlukları silme
       - soru cümlelerini atma (gözlem değil, etiketleme artığı)
       - aynı zaman aralığında birebir tekrarlanan cümleleri atma
       - video süresini aşan bitiş zamanlarını video süresine kırpma
  4. Her kat için UCA metninin ROLÜNÜ yazar:
       egitim_verisi        video o katta eğitim ya da val kümesinde
       puanlama_referansi   video o katta test kümesinde (eğitimde ASLA kullanılmaz)
       kullanilmaz          video o katta dışarıda
  5. UCA süresi gerçek süreden 1 sn'den fazla farklıysa zaman_guvenilir=False işaretler.

Çıktılar:
  veri/uca_temiz.json             temizlenmiş açıklamalar (yalnızca bizim 1000 video)
  veri/uca_temizlik_kaydi.csv     her değişikliğin kaydı
  manifest/uca_esleme.csv         video başına eşleme, süre kontrolü ve kat rolleri
  manifest/uca_ayarlar.json       kaynak hash'leri, kurallar, özet

Çalıştırma:  py kod/adim5_uca_esleme.py
"""
import csv, hashlib, json, unicodedata, re, datetime
from collections import Counter
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
UCA = KOK / "Surveillance-Video-Understanding-main/Surveillance-Video-Understanding-main/UCF Annotation/json"
KAYNAKLAR = ["UCFCrime_Train.json", "UCFCrime_Val.json", "UCFCrime_Test.json"]
SURE_TOLERANS = 1.0
KATLAR = [1, 2, 3, 4]
ROL = {"train": "egitim_verisi", "val": "egitim_verisi", "test": "puanlama_referansi", "disarida": "kullanilmaz"}
DUZ = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "}


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def metin_temizle(c):
    t = unicodedata.normalize("NFKC", c)
    for a, b in DUZ.items():
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def main():
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8"))}
    roller = {r["video_id"]: r for r in csv.DictReader(open(KOK / "bolme/bolme_tablosu.csv", encoding="utf-8-sig"))}

    uca = {}
    for ad in KAYNAKLAR:
        for k, v in json.load(open(UCA / ad, encoding="utf-8")).items():
            uca[Path(k).stem] = (ad, v)

    temiz, kayit, esleme = {}, [], []
    for vid in sorted(videolar):
        sure = float(videolar[vid]["sure_sn"])
        r = roller[vid]
        satir = {"video_id": vid, "sinif": videolar[vid]["sinif"], "uca_var": vid in uca}
        satir.update({f"kat{k}_rol": ROL[r[f"kat{k}"]] for k in KATLAR})
        if vid not in uca:
            satir.update({"uca_kaynak": "", "cumle_ham": 0, "cumle_temiz": 0, "uca_sure": "",
                          "gercek_sure": sure, "sure_farki": "", "zaman_guvenilir": False,
                          "not": "UCA'da açıklama yok"})
            esleme.append(satir)
            continue
        kaynak, d = uca[vid]
        uca_sure = float(d["duration"])
        fark = round(uca_sure - sure, 3)
        cumleler, goruldu = [], set()
        for i, ((s, e), c) in enumerate(zip(d["timestamps"], d["sentences"])):
            s, e = float(s), float(e)
            t = metin_temizle(c)
            log = lambda islem, once, sonra: kayit.append(
                {"video_id": vid, "cumle_no": i, "islem": islem, "once": once, "sonra": sonra})
            if t != c:
                log("metin normalleştirme", c, t)
            if not t:
                log("boş cümle atıldı", c, ""); continue
            if t.endswith("?"):
                log("soru cümlesi atıldı", t, ""); continue
            if (s, e, t) in goruldu:
                log("birebir tekrar atıldı", f"{s}-{e} {t}", ""); continue
            goruldu.add((s, e, t))
            if s >= sure:
                log("video bittikten sonra başlıyor, atıldı", f"{s}-{e}", ""); continue
            if e > sure:
                log("bitiş video süresine kırpıldı", f"{e}", f"{round(sure, 3)}")
                e = round(sure, 3)
            if e < s:
                log("bitiş < başlangıç, atıldı", f"{s}-{e}", ""); continue
            cumleler.append({"no": i, "bas_sn": s, "bit_sn": e, "cumle": t})
        guvenilir = abs(fark) <= SURE_TOLERANS
        temiz[vid] = {"sinif": videolar[vid]["sinif"], "uca_kaynak": kaynak, "uca_sure": uca_sure,
                      "gercek_sure": sure, "zaman_guvenilir": guvenilir, "cumleler": cumleler}
        satir.update({"uca_kaynak": kaynak, "cumle_ham": len(d["sentences"]), "cumle_temiz": len(cumleler),
                      "uca_sure": uca_sure, "gercek_sure": sure, "sure_farki": fark,
                      "zaman_guvenilir": guvenilir,
                      "not": "" if guvenilir else f"UCA süresi gerçek süreden {fark:+.2f} sn farklı; zamanlar kayabilir"})
        esleme.append(satir)

    (KOK / "veri").mkdir(exist_ok=True)
    json.dump(temiz, open(KOK / "veri/uca_temiz.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(KOK / "veri/uca_temizlik_kaydi.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["video_id", "cumle_no", "islem", "once", "sonra"])
        w.writeheader(); w.writerows(kayit)
    alanlar = ["video_id", "sinif", "uca_var", "uca_kaynak", "cumle_ham", "cumle_temiz", "uca_sure",
               "gercek_sure", "sure_farki", "zaman_guvenilir"] + [f"kat{k}_rol" for k in KATLAR] + ["not"]
    with open(KOK / "manifest/uca_esleme.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=alanlar)
        w.writeheader(); w.writerows(esleme)

    # Sızıntı kontrolü: bir katta puanlama referansı olan video, aynı katta eğitim verisi olamaz
    for k in KATLAR:
        for s in esleme:
            assert not (s[f"kat{k}_rol"] == "puanlama_referansi" and roller[s["video_id"]][f"kat{k}"] in ("train", "val"))

    islem = Counter(x["islem"] for x in kayit)
    ozet = {
        "adim": "5 - UCA eşleme ve metin temizliği",
        "olusturma_zamani": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "uca_kaynak_sha256": {ad: sha256(UCA / ad) for ad in KAYNAKLAR},
        "not": "revised_en_UCFCrime_Train.json 0 bayt (boş) olduğu için kullanılmadı",
        "sure_toleransi_sn": SURE_TOLERANS,
        "video_sayisi": len(esleme),
        "uca_olan": sum(s["uca_var"] for s in esleme),
        "uca_olmayan": [s["video_id"] for s in esleme if not s["uca_var"]],
        "zaman_guvenilmez": [s["video_id"] for s in esleme if s["uca_var"] and not s["zaman_guvenilir"]],
        "temizlik_islemleri": dict(islem),
        "cumle_ham": sum(s["cumle_ham"] for s in esleme),
        "cumle_temiz": sum(s["cumle_temiz"] for s in esleme),
        "cikti_sha256": {"uca_temiz.json": sha256(KOK / "veri/uca_temiz.json"),
                         "uca_esleme.csv": sha256(KOK / "manifest/uca_esleme.csv")},
    }
    json.dump(ozet, open(KOK / "manifest/uca_ayarlar.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(f"{ozet['video_sayisi']} video: UCA'da olan {ozet['uca_olan']}, olmayan {len(ozet['uca_olmayan'])}")
    print("UCA'da olmayan:", ozet["uca_olmayan"])
    print("Zamanı güvenilmez:", ozet["zaman_guvenilmez"])
    print(f"Cümle: {ozet['cumle_ham']} ham -> {ozet['cumle_temiz']} temiz")
    print("Temizlik işlemleri:", ozet["temizlik_islemleri"])
    for k in KATLAR:
        c = Counter(s[f"kat{k}_rol"] for s in esleme if s["uca_var"])
        print(f"Kat {k} (UCA olan videolar): {dict(c)}")


if __name__ == "__main__":
    main()
