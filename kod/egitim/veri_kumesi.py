# -*- coding: utf-8 -*-
"""
VERİ KÜMESİ — her kat için eğitim/doğrulama örneklerini hazırlar ve denetler.

Bir "örnek" = bir videonun bir zaman aralığı + o aralıktan seçilmiş SABİT 8 kanıt karesi
              + (varsa) UCA cümlelerinden gözlemler + sınıf etiketi.

İki mod var:
  olay       (ana model) train suç örneği = olay klibi aralığı (UCA zamanlarından, manifest_chain.jsonl)
                         train Normal     = Normal pencere (veri/normal_pencereler.csv, video başına ≤ 3)
  tam_video  (baseline)  train örneği     = videonun tamamı (UCA zamanı KULLANILMAZ)
  Her iki modda val ve test = videonun tamamı (aynı kural, karşılaştırılabilir).

Kareler: manifest/kareler.csv'deki kanıt karesi havuzundan, aralık içinde eşit aralıkla 8 kare.
Havuz etiket ve UCA kullanmadan seçildiği için train/val/test aynı ön işlemden geçer.

SIZINTI KİLİDİ: rol="test" örneği yalnız test_erisimi=True ile üretilir; bunu yalnız test_son.py verir.

Komutlar:
  python kod/egitim/veri_kumesi.py --kat kat1 --mod olay        # kat1 train+val listesini yaz ve denetle
  python kod/egitim/veri_kumesi.py --hepsi                      # 4 kat × 2 mod
  python kod/egitim/veri_kumesi.py --oz-sinama                  # denetimlerin kendisini sına
"""
import argparse
import bisect
import csv
import json
import sys
from collections import Counter, defaultdict

import numpy as np

import ortak
from ortak import KOK, KATLAR

AYAR = ortak.ayarlari_oku()
KARE_SAYISI = AYAR["kare_sayisi"]
SINIFLAR = AYAR["siniflar"]


# --------------------------------------------------------------------------- kaynakları oku
def kaynaklari_yukle():
    """Bütün kaynak dosyaları bir kez okur. Hepsi Adım 1–8'de üretilmiş, SHA-256'lı dosyalar."""
    k = {}
    # bölme tablosu: her videonun her kattaki rolü (train / val / test / dislandi)
    k["bolme"] = {r["video_id"]: r for r in csv.DictReader(open(KOK / "bolme/bolme_tablosu.csv", encoding="utf-8-sig"))}
    k["videolar"] = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    # olay klipleri: suç videolarının UCA'dan kesilmiş olay aralıkları (hash zincirli)
    k["klipler"] = ortak.jsonl_oku(KOK / "olay_klipleri/manifest_chain.jsonl")
    # Sınıf düzeltmeleri (C6 elle kontrolü sonrası, kod/klip_duzeltme.py): bir sınıfın düzeltme dosyası
    # varsa o sınıfın 7c klipleri YERİNE düzeltilmiş klipler kullanılır. Önce hash zinciri ve
    # kat rolleri denetlenir (bozuksa durur).
    duzeltme_dosyalari = sorted((KOK / "olay_klipleri/duzeltmeler").glob("*_v*.jsonl"))
    if duzeltme_dosyalari:
        sys.path.insert(0, str(ortak.KOD))
        import klip_duzeltme
        hatalar = klip_duzeltme.dogrula()
        if hatalar:
            raise SystemExit("Klip düzeltme dosyası denetimi başarısız:\n" + "\n".join(hatalar[:10]))
        k["klip_duzeltmeleri"] = {}
        for p in duzeltme_dosyalari:
            yeni = ortak.jsonl_oku(p)
            siniflar = {z["sinif"] for z in yeni}
            k["klipler"] = [z for z in k["klipler"] if z["sinif"] not in siniflar] + yeni
            k["klip_duzeltmeleri"][p.name] = ortak.sha256_dosya(p)
    # Normal pencereler: video_id → [(bas, bit), ...]
    k["pencereler"] = defaultdict(list)
    for s in csv.DictReader(open(KOK / "veri/normal_pencereler.csv", encoding="utf-8-sig")):
        k["pencereler"][s["video_id"]].append((float(s["bas_sn"]), float(s["bit_sn"])))
    # kanıt karesi havuzu: video_id → PTS'ye göre sıralı kare listesi
    k["havuz"] = defaultdict(list)
    for s in csv.DictReader(open(KOK / "manifest/kareler.csv", encoding="utf-8-sig")):
        k["havuz"][s["video_id"]].append({"pts_sn": float(s["pts_sn"]), "kare_no": int(s["kare_no"]),
                                          "sha256": s["dosya_sha256"], "dosya": s["dosya"]})
    for v in k["havuz"].values():
        v.sort(key=lambda x: x["pts_sn"])
    # UCA: video_id → temizlenmiş cümleler (İngilizce) ve zaman aralıkları
    k["uca"] = json.load(open(KOK / "veri/uca_temiz.json", encoding="utf-8"))
    return k


# --------------------------------------------------------------------------- kare seçimi
def kare_sec(havuz_video, bas, bit):
    """
    Aralıktaki havuz karelerinden EŞİT ARALIKLA tam KARE_SAYISI kare seçer.
    Aralıkta 8'den az kare varsa bazı kareler tekrar eder (sayı yine 8 olur → kare sayısı kısayolu yok).
    Aralıkta hiç kare yoksa (çok kısa aralık) aralık ortasına en yakın kare kullanılır ve bu işaretlenir.
    """
    zamanlar = [x["pts_sn"] for x in havuz_video]
    i = bisect.bisect_left(zamanlar, bas - 1e-6)
    j = bisect.bisect_right(zamanlar, bit + 1e-6)
    aralik = havuz_video[i:j]
    yedek = False
    if not aralik:
        orta = (bas + bit) / 2
        aralik = [min(havuz_video, key=lambda x: abs(x["pts_sn"] - orta))]
        yedek = True
    sira = np.linspace(0, len(aralik) - 1, KARE_SAYISI).round().astype(int)
    return [dict(aralik[s]) for s in sira], len(aralik), yedek


# --------------------------------------------------------------------------- gözlemler
def gozlemleri_kur(uca_video, kareler):
    """
    UCA cümlelerini gözleme çevirir. Bir cümle, zamanı cümlenin [başlangıç, bitiş] aralığına düşen
    karelere atıf yapar. Hiçbir kareye düşmeyen cümle ALINMAZ (kanıtsız gözlem olmaz).
    En fazla AYAR['en_fazla_gozlem'] gözlem; fazlaysa zamana yayılacak şekilde eşit aralıkla seçilir.
    """
    if not uca_video or not uca_video.get("zaman_guvenilir", False):
        return []
    sonuc = []
    for c in uca_video["cumleler"]:
        atif = sorted({k for k, kr in enumerate(kareler, 1) if c["bas_sn"] - 1e-6 <= kr["pts_sn"] <= c["bit_sn"] + 1e-6})
        if atif:
            sonuc.append({"kareler": atif, "metin": c["cumle"].strip(), "uca_no": c["no"],
                          "bas_sn": c["bas_sn"], "bit_sn": c["bit_sn"]})
    sinir = AYAR["en_fazla_gozlem"]
    if len(sonuc) > sinir:
        sonuc = [sonuc[s] for s in np.linspace(0, len(sonuc) - 1, sinir).round().astype(int)]
    return sonuc


# --------------------------------------------------------------------------- örnekleri kur
def ornekler(kat, rol, mod, kaynak, test_erisimi=False, normal_havuzu="tumu"):
    """
    kat: kat1..kat4 | rol: train / val / test | mod: olay / tam_video
    normal_havuzu: 'tumu' (98 Normal) ya da 'resmi' (yalnız resmî 50 Normal; ablasyon için)
    """
    assert kat in KATLAR and rol in ("train", "val", "test") and mod in ("olay", "tam_video")
    if rol == "test" and not test_erisimi:
        # SIZINTI KİLİDİ: eğitim ve ayar kodu test örneği göremez.
        raise PermissionError("Test örnekleri yalnız test_son.py ile, en sonda bir kez üretilir.")

    araliklar = []  # (video_id, sinif, bas, bit, kaynak_turu, kayit_id)
    for vid, b in kaynak["bolme"].items():
        if b[kat] != rol:
            continue
        sinif = b["sinif"]
        if sinif == "Normal" and normal_havuzu == "resmi" and b["kaynak"] != "resmi" and rol == "train":
            continue  # ablasyon: ek 48 Normal'i çıkar
        sure = float(kaynak["videolar"][vid]["sure_sn"])
        if rol == "train" and mod == "olay":
            if sinif == "Normal":
                for bas, bit in kaynak["pencereler"].get(vid, []):
                    araliklar.append((vid, sinif, bas, bit, "normal_pencere", None))
            # suç videolarının klipleri aşağıda, zincirden eklenir
        else:
            araliklar.append((vid, sinif, 0.0, sure, "tam_video", None))
    if rol == "train" and mod == "olay":
        for z in kaynak["klipler"]:
            vid = z["video_id"] if "video_id" in z else z["orijinal_video"].split("/")[-1].rsplit(".", 1)[0]
            if z["kat_rolleri"][kat] == "train":
                araliklar.append((vid, z["sinif"], z["baslangic_sn"], z["bitis_sn"], "olay_klibi", z["kayit_id"]))

    sonuc = []
    for vid, sinif, bas, bit, tur, kayit_id in sorted(araliklar, key=lambda x: (x[0], x[2])):
        kareler, havuz_n, yedek = kare_sec(kaynak["havuz"][vid], bas, bit)
        sonuc.append({
            "ornek_id": f"{kat}|{mod}|{rol}|{vid}|{bas:.3f}-{bit:.3f}",
            "kat": kat, "rol": rol, "mod": mod, "video_id": vid, "sinif": sinif,
            "bas_sn": round(bas, 3), "bit_sn": round(bit, 3), "kaynak_turu": tur, "kayit_id": kayit_id,
            "kareler": kareler, "havuzdaki_kare": havuz_n, "yedek_kare": yedek,
            "gozlemler": gozlemleri_kur(kaynak["uca"].get(vid), kareler),
        })
    return sonuc


# --------------------------------------------------------------------------- denetim
def denetle(kume, kaynak):
    """
    Örnek listesinin kuralları sağladığını kontrol eder; hata varsa durdurur.
      D1 her örneğin rolü bölme tablosundaki rolle aynı
      D2 aynı video iki farklı rolde yok (train / val / test ayrık)
      D3 her örnekte tam KARE_SAYISI kare, hepsi o videonun karesi, SHA-256 havuzla aynı
      D4 gözlemlerin atıf yaptığı kareler gerçekten UCA cümlesinin aralığında
      D5 14 sınıfın hepsi var
    """
    hatalar = []
    video_rol = defaultdict(set)
    havuz_sha = {}
    for o in kume:
        b = kaynak["bolme"][o["video_id"]]
        if b[o["kat"]] != o["rol"]:
            hatalar.append(f"D1 {o['ornek_id']}: bölmede {b[o['kat']]}")
        video_rol[o["video_id"]].add(o["rol"])
        if len(o["kareler"]) != KARE_SAYISI:
            hatalar.append(f"D3 {o['ornek_id']}: {len(o['kareler'])} kare")
        if o["video_id"] not in havuz_sha:
            havuz_sha[o["video_id"]] = {x["dosya"]: x["sha256"] for x in kaynak["havuz"][o["video_id"]]}
        for kr in o["kareler"]:
            if havuz_sha[o["video_id"]].get(kr["dosya"]) != kr["sha256"]:
                hatalar.append(f"D3 {o['ornek_id']}: {kr['dosya']} havuzda yok ya da SHA farklı")
        for g in o["gozlemler"]:
            for k in g["kareler"]:
                if not 1 <= k <= len(o["kareler"]):
                    hatalar.append(f"D4 {o['ornek_id']}: gözlem olmayan kare {k}'ye atıf yapıyor")
                    continue
                t = o["kareler"][k - 1]["pts_sn"]
                if not (g["bas_sn"] - 1e-6 <= t <= g["bit_sn"] + 1e-6):
                    hatalar.append(f"D4 {o['ornek_id']}: kare {k} gözlem aralığı dışında")
    for vid, roller in video_rol.items():
        if len(roller) > 1:
            hatalar.append(f"D2 {vid}: birden çok rolde {sorted(roller)}")
    for rol in {o["rol"] for o in kume}:
        eksik = set(SINIFLAR) - {o["sinif"] for o in kume if o["rol"] == rol}
        if eksik:
            hatalar.append(f"D5 {rol}: eksik sınıf {sorted(eksik)}")
    return hatalar


def ozet(kume):
    d = {}
    for rol in ("train", "val", "test"):
        r = [o for o in kume if o["rol"] == rol]
        if not r:
            continue
        d[rol] = {"ornek": len(r), "video": len({o["video_id"] for o in r}),
                  "sinif": dict(sorted(Counter(o["sinif"] for o in r).items())),
                  "kaynak_turu": dict(Counter(o["kaynak_turu"] for o in r)),
                  "gozlemsiz_ornek": sum(not o["gozlemler"] for o in r),
                  "yedek_kareli_ornek": sum(o["yedek_kare"] for o in r)}
    return d


def yaz(kat, mod, kaynak, normal_havuzu="tumu"):
    """train + val listelerini egitim/veri/ altına yazar, denetler, SHA-256'larını döndürür."""
    train = ornekler(kat, "train", mod, kaynak, normal_havuzu=normal_havuzu)
    # KURAL: Gözlemi olmayan SUÇ örneği eğitime girmez. Girerse model "kanıt göstermeden suç türü
    # söylemeyi" öğrenir (formdaki "atıfsız ifade kabul edilmez" kuralına aykırı). Sebep çoğunlukla
    # UCA zamanının güvenilmez olması. Atlananlar özete yazılır. (Normal'de kanıt listesi boş olabilir.)
    atlanan = [o["ornek_id"] for o in train if o["sinif"] != "Normal" and not o["gozlemler"]]
    train = [o for o in train if o["ornek_id"] not in set(atlanan)]
    kume = train + ornekler(kat, "val", mod, kaynak)
    hatalar = denetle(kume, kaynak)
    if hatalar:
        raise SystemExit("DENETİM HATASI:\n  " + "\n  ".join(hatalar[:20]))
    ek = "" if normal_havuzu == "tumu" else f"_normal-{normal_havuzu}"
    yollar = {}
    for rol in ("train", "val"):
        yol = ortak.CIKTI / "veri" / f"{kat}_{mod}{ek}_{rol}.jsonl"
        ortak.jsonl_yaz(yol, [o for o in kume if o["rol"] == rol])
        yollar[rol] = {"yol": str(yol.relative_to(KOK)), "sha256": ortak.sha256_dosya(yol)}
    oz = ozet(kume)
    oz["train"]["kanitsiz_suc_atlandi"] = atlanan
    oz["klip_duzeltmeleri"] = kaynak.get("klip_duzeltmeleri", {})   # hangi sınıf düzeltmesi (SHA-256) kullanıldı
    return yollar, oz


# --------------------------------------------------------------------------- öz sınama
def oz_sinama(kaynak):
    """Denetimin gerçekten hata yakaladığını göster: bilerek bozulmuş örnekler."""
    kume = ornekler("kat1", "train", "olay", kaynak) + ornekler("kat1", "val", "olay", kaynak)
    assert not denetle(kume, kaynak), "temiz küme hata verdi"
    import copy
    bozuk = copy.deepcopy(kume)
    bozuk[0]["rol"] = "val"                       # D1: yanlış rol
    bozuk[1]["kareler"] = bozuk[1]["kareler"][:7]  # D3: 7 kare
    bozuk[2]["kareler"][0]["sha256"] = "0" * 64    # D3: değiştirilmiş kare
    h = denetle(bozuk, kaynak)
    assert any(x.startswith("D1") for x in h) and sum(x.startswith("D3") for x in h) >= 2, h
    try:
        ornekler("kat1", "test", "olay", kaynak)
        raise AssertionError("test kilidi çalışmadı")
    except PermissionError:
        pass
    from hedef import oz_sinama as hedef_sinama
    n = hedef_sinama(SINIFLAR)
    print(f"Öz sınama GEÇTİ: temiz küme hatasız; bozuk küme {len(h)} hata verdi; test kilidi çalışıyor; "
          f"JSON denetleyici {n}/{n} vaka doğru.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kat", choices=KATLAR)
    ap.add_argument("--mod", choices=["olay", "tam_video"], default="olay")
    ap.add_argument("--normal-havuzu", choices=["tumu", "resmi"], default="tumu")
    ap.add_argument("--hepsi", action="store_true", help="4 kat × 2 mod")
    ap.add_argument("--oz-sinama", action="store_true")
    a = ap.parse_args()
    kaynak = kaynaklari_yukle()
    if a.oz_sinama:
        oz_sinama(kaynak)
        return
    isler = [(k, m) for k in KATLAR for m in ("olay", "tam_video")] if a.hepsi else [(a.kat, a.mod)]
    rapor = {}
    for kat, mod in isler:
        yollar, oz = yaz(kat, mod, kaynak, a.normal_havuzu)
        rapor[f"{kat}_{mod}"] = {"dosyalar": yollar, "ozet": oz}
        tr, va = oz["train"], oz["val"]
        print(f"{kat} {mod}: train {tr['ornek']} örnek / {tr['video']} video "
              f"(gözlemsiz Normal {tr['gozlemsiz_ornek']}, kanıtsız suç atlandı {len(tr['kanitsiz_suc_atlandi'])}), "
              f"val {va['ornek']} örnek — denetim GEÇTİ")
    with open(ortak.CIKTI / "veri" / "veri_ozeti.json", "w", encoding="utf-8") as f:
        json.dump({"zaman": ortak.zaman(), **rapor}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
