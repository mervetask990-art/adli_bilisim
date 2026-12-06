# -*- coding: utf-8 -*-
"""
H3 — TÜRKÇE ADLİ RAPOR ÜRETİCİSİ (ISO 21043-4 uyumlu, delil manifestolu)

Öneri formu H3: "JSON ifadelerinden ISO 21043-4'e [4] uygun, delil manifestolu Türkçe rapor üretilir."
Başarı ölçütleri ve bu dosyada karşılandığı yer:
  * Zorunlu alanlar %100 dolu          → zorunlu_alan_denetimi()
  * Manifest %100 doğrulanır           → manifest_dogrula()  (her kare diskten yeniden hash'lenir)
  * Aynı ortamda rapor birebir aynı    → rapor_uret() deterministik; oz_sinama() iki kez üretip karşılaştırır
  * 50 raporda anlam hatası ≤ %10      → model eğitildikten sonra ELLE ölçülür (bu dosyada değil)

ISO 21043-4 (yorumlama) ilkeleri ve rapordaki karşılığı:
  * Gözlem ile yorum ayrı tutulur      → "4. Gözlemler" ve "5. Değerlendirme" ayrı bölüm
  * Yorum yalnız dayandığı gözlemlere atıfla sunulur → olay türü, atıf yaptığı gözlem no'larıyla yazılır
  * Belirsizlik açıkça belirtilir; eşik altı yorum yapılmaz → "Emin değilim — uzman incelemesine"
  * Yöntem, varsayım ve sınırlılıklar şeffaf → "3. Yöntem", "6. Sınırlılıklar"
  * İzlenebilirlik                    → "7. Delil manifestosu" (kare no, PTS, SHA-256, doğrulama sonucu)

GİRDİ: hedef.kanit_bagla() çıktısı (ifadeler listesi) + örnek bilgisi. Model İngilizce yazar;
Türkçe yalnız bu katmanda üretilir. Kare no, PTS ve SHA-256 dilden bağımsızdır, kanıt bağı korunur.

Model kare no / PTS / SHA-256 YAZMAZ; bunlar kare tablosundan gelir (hedef.py). Bu dosya rapora
hiçbir yeni olgu eklemez: yalnız girdideki ifadeleri Türkçe kalıba yerleştirir.

Kullanım:
  python kod/rapor/adli_rapor.py --oz-sinama
  python kod/rapor/adli_rapor.py --ornek-rapor            # train örneğinin HEDEF cevabından örnek rapor
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK / "kod" / "egitim"))

for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(encoding="utf-8")
    except Exception:
        pass

RAPOR_SURUMU = "1.0"
CIKTI = KOK / "raporlar" / "ornek_adli_raporlar"

# Sınıf adlarının Türkçesi (sabit sözlük; model Türkçe sınıf adı üretmez)
SINIF_TR = {
    "Abuse": "İstismar / kötü muamele",
    "Arrest": "Gözaltı / yakalama",
    "Arson": "Kundaklama",
    "Assault": "Saldırı (darp)",
    "Burglary": "Bina içine girerek hırsızlık",
    "Explosion": "Patlama",
    "Fighting": "Kavga",
    "Normal": "Olağan durum (suç olayı görülmedi)",
    "RoadAccidents": "Trafik kazası",
    "Robbery": "Yağma (soygun)",
    "Shooting": "Silahla ateş etme",
    "Shoplifting": "Mağazadan hırsızlık",
    "Stealing": "Hırsızlık",
    "Vandalism": "Mala zarar verme (vandalizm)",
}

# Raporda boş kalmaması gereken alanlar (H3: "zorunlu alanlar %100 dolu")
ZORUNLU_ALANLAR = [
    "rapor_no", "rapor_surumu", "inceleme_sorusu", "video_id", "video_sha256",
    "yontem", "model", "ayar_sha256", "gozlemler", "degerlendirme", "sinirliliklar",
    "manifest", "manifest_dogrulama", "icerik_sha256",
]

SINIRLILIKLAR = [
    "Rapor, videodan seçilen sınırlı sayıda kareye dayanır; kareler arasında kalan olaylar görülmemiş olabilir.",
    "Gözlemler bir görsel-dil modeli tarafından üretilmiştir ve uzman incelemesinin yerini tutmaz.",
    "Görüntüler düşük çözünürlüklüdür (320×240); kişi kimliği tespiti yapılmaz ve yapılamaz.",
    "Olay türü, eğitim verisindeki 13 suç türü ve Normal sınıfıyla sınırlıdır; bu sınıfların dışındaki olaylar doğru adlandırılamaz.",
    "Türkçe metin, İngilizce model çıktısının çevirisidir; kare no, PTS ve SHA-256 değerleri dilden bağımsızdır.",
]


# =========================================================================== yardımcılar
def sha256_dosya(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


def sha256_metin(metin):
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def ceviri_sozlugu():
    """
    veri/ceviri/ altındaki İngilizce→Türkçe cümle çiftleri (UCA cümleleri, daha önce çevrildi).
    Model eğitim hedefi UCA cümleleri olduğu için çıktısı çoğu zaman bunlardan birine birebir uyar.
    Uymayan cümle için çeviri UYDURULMAZ: İngilizce aslı "çevirisi yok" notuyla yazılır.
    (İleride bir çevirmen fonksiyonu 'cevirmen' parametresiyle takılabilir.)
    """
    sozluk = {}
    klasor = KOK / "veri" / "ceviri"
    for en in sorted(klasor.glob("parca_*_en.txt")):
        tr = en.with_name(en.name.replace("_en.txt", "_tr.txt"))
        if not tr.exists():
            continue
        def oku(p):
            d = {}
            for satir in p.read_text(encoding="utf-8").splitlines():
                if "\t" in satir:
                    no, metin = satir.split("\t", 1)
                    d[no.strip()] = metin.strip()
            return d
        e, t = oku(en), oku(tr)
        for no, metin in e.items():
            if no in t and t[no]:
                sozluk[metin] = t[no]
    return sozluk


def cevir(metin, sozluk, cevirmen=None):
    """(türkçe, kaynak) döndürür. kaynak: 'sozluk' | 'cevirmen' | 'yok'."""
    m = metin.strip()
    if m in sozluk:
        return sozluk[m], "sozluk"
    if cevirmen is not None:
        return cevirmen(m), "cevirmen"
    return None, "yok"


def zaman_metni(sn):
    dk, s = divmod(float(sn), 60)
    return f"{int(dk):02d}:{s:06.3f}"


# =========================================================================== manifest
def manifest_kur(ifadeler):
    """Gözlemlerin atıf yaptığı karelerden tekil, sıralı delil listesi."""
    kareler = {}
    for i in ifadeler:
        for k in i.get("kanit", []):
            kareler[k["kare_sirasi"]] = {"kare_sirasi": k["kare_sirasi"], "kare_no": k["kare_no"],
                                         "pts_sn": k["pts_sn"], "sha256": k["sha256"], "dosya": k["dosya"]}
    return [kareler[s] for s in sorted(kareler)]


def manifest_dogrula(manifest, kok=KOK):
    """
    H3 "manifest %100 doğrulanır": her kare dosyası diskten yeniden okunup SHA-256'sı alınır ve
    rapordaki değerle karşılaştırılır. Sonuç her satıra yazılır; biri bile uymazsa rapor işaretlenir.
    """
    sonuc = []
    for k in manifest:
        yol = kok / k["dosya"]
        if not yol.exists():
            durum = "DOSYA_YOK"
        else:
            durum = "UYUMLU" if sha256_dosya(yol) == k["sha256"] else "HASH_FARKLI"
        sonuc.append(durum)
    return {"kare": len(manifest), "uyumlu": sonuc.count("UYUMLU"), "durumlar": sonuc,
            "tamam": bool(manifest) and all(d == "UYUMLU" for d in sonuc)}


# =========================================================================== rapor
def rapor_verisi(ifadeler, ornek, sistem, esik=None, dogrulayici=None, cevirmen=None, sozluk=None):
    """
    Raporun yapısal hâli (JSON). Deterministik: saat/tarih ya da rastgele değer içermez.
      ifadeler   : hedef.kanit_bagla() çıktısı
      ornek      : {"video_id", "video_sha256", ...}
      sistem     : {"model", "adaptor", "ayar_sha256", "kaynak"}  (kaynak: 'model' | 'ornek_hedef')
      esik       : "Emin değilim" güven eşiği (val'de seçilir, kalibrasyon.py); None → eşik uygulanmaz
      dogrulayici: {gozlem_id: {"karar": "destekleniyor|desteklenmiyor|cekimser", "puan": float}} (H4)
    """
    sozluk = ceviri_sozlugu() if sozluk is None else sozluk
    dogrulayici = dogrulayici or {}
    gozlemler, olay = [], None
    for i in ifadeler:
        if i["tur"] == "gozlem":
            tr, kaynak = cevir(i["ifade"], sozluk, cevirmen)
            d = dogrulayici.get(i["id"])
            gozlemler.append({
                "no": i["id"].replace("O", "G"), "id": i["id"], "metin_tr": tr, "ceviri_kaynagi": kaynak,
                "metin_en": i["ifade"],
                "kareler": [{"kare_sirasi": k["kare_sirasi"], "kare_no": k["kare_no"], "pts_sn": k["pts_sn"]}
                            for k in i["kanit"]],
                "dogrulama": d["karar"] if d else "yapilmadi",
                "uzmana": bool(d and d["karar"] != "destekleniyor"),
            })
        elif i["tur"] == "olay_turu":
            olay = i
    if olay is None:
        raise ValueError("ifadelerde olay_turu yok")
    guven = olay.get("guven")
    # Desteklenmeyen/çekimser gözlem yoruma dayanak olamaz (H4); yalnız kalan atıflar sayılır
    gecerli_atif = [a for a in olay["atif"] if not next((g["uzmana"] for g in gozlemler if g["id"] == a), False)]
    emin_degil = (esik is not None and (guven is None or guven < esik)) or \
                 (olay["ifade"] != "Normal" and olay["atif"] and not gecerli_atif)
    if emin_degil:
        sonuc_metni = ("Emin değilim. Sistemin güveni karar eşiğinin altında ya da dayanak gözlemler "
                       "doğrulanamadı; olay türü hakkında yorum yapılmamış, kayıt uzman incelemesine gönderilmiştir.")
    elif olay["ifade"] == "Normal":
        sonuc_metni = "İncelenen karelerde 13 suç türünden herhangi birine işaret eden bir gözlem bulunmamıştır."
    else:
        atif_no = ", ".join(a.replace("O", "G") for a in gecerli_atif)
        sonuc_metni = (f"İncelenen kareler, {atif_no} numaralı gözlemlere dayanarak "
                       f"“{SINIF_TR[olay['ifade']]}” olay türüyle uyumludur.")
    manifest = manifest_kur(ifadeler)
    veri = {
        "rapor_surumu": RAPOR_SURUMU,
        "inceleme_sorusu": ("Bu güvenlik kamerası kaydında, tanımlı 13 suç türünden (ve Normal) hangisine "
                            "ait bir olay görülmektedir? Görülüyorsa hangi karelere dayanmaktadır?"),
        "video_id": ornek["video_id"],
        "video_sha256": ornek.get("video_sha256", ""),
        "kaynak": sistem.get("kaynak", "model"),
        "yontem": [
            "Kareler FFmpeg ile yeniden kodlama yapılmadan çözüldü; her karenin sunum zamanı (PTS) kaydedildi.",
            "Kareler hareket analizi (MOG2) ve eşit aralıklı seçimle belirlendi; her kare SHA-256 ile mühürlendi.",
            "Görsel-dil modeli önce yalnız görünen olguları kare numarasıyla yazdı (gözlem), sonra yalnız bu "
            "gözlemlere atıf yaparak olay türünü seçti (kanıt-önce şema). Atıfsız ifade kabul edilmez.",
            "Kare no, PTS ve SHA-256 değerleri modelden değil, kare tablosundan eklenmiştir.",
        ],
        "model": sistem.get("model", ""),
        "adaptor": sistem.get("adaptor", ""),
        "ayar_sha256": sistem.get("ayar_sha256", ""),
        "gozlemler": gozlemler,
        "degerlendirme": {
            "olay_turu": None if emin_degil else olay["ifade"],
            "olay_turu_tr": None if emin_degil else SINIF_TR[olay["ifade"]],
            "model_onerisi": olay["ifade"],
            "dayanak_gozlemler": [a.replace("O", "G") for a in olay["atif"]],
            "guven": guven,
            "esik": esik,
            "emin_degilim": emin_degil,
            "metin": sonuc_metni,
        },
        "sinirliliklar": SINIRLILIKLAR,
        "manifest": manifest,
    }
    veri["manifest_dogrulama"] = manifest_dogrula(manifest)
    # Rapor no ve içerik hash'i yalnız içerikten türetilir → aynı girdi = aynı rapor
    govde = json.dumps(veri, ensure_ascii=False, sort_keys=True)
    veri["icerik_sha256"] = sha256_metin(govde)
    veri["rapor_no"] = "AR-" + veri["icerik_sha256"][:12].upper()
    return veri


def zorunlu_alan_denetimi(veri):
    """Boş/eksik zorunlu alanların listesi (boş liste = %100 dolu)."""
    eksik = []
    for a in ZORUNLU_ALANLAR:
        v = veri.get(a)
        if v is None or v == "" or v == [] or v == {}:
            # Normal ya da gözlemsiz örnekte gözlem listesi boş olabilir; bu bir eksiklik değildir
            if a == "gozlemler" and isinstance(v, list) and veri.get("degerlendirme", {}).get("model_onerisi") == "Normal":
                continue
            eksik.append(a)
    return eksik


def markdown(veri):
    """Yapısal veriden okunur Türkçe rapor. Yalnız veride olanı yazar."""
    d = veri["degerlendirme"]
    sat = []
    ek = sat.append
    ek(f"# Adli video inceleme raporu — {veri['rapor_no']}")
    ek("")
    if veri["kaynak"] != "model":
        ek("> **ÖRNEK RAPOR.** Bu rapor model çıktısından değil, eğitim verisindeki hedef cevaptan üretilmiştir; "
           "yalnız rapor biçimini göstermek içindir, bir inceleme sonucu değildir.")
        ek("")
    ek("## 1. Rapor kimliği")
    ek("")
    ek("| Alan | Değer |")
    ek("|---|---|")
    ek(f"| Rapor no | {veri['rapor_no']} |")
    ek(f"| Rapor şablonu sürümü | {veri['rapor_surumu']} |")
    ek(f"| İncelenen kayıt | {veri['video_id']} |")
    ek(f"| Kaydın SHA-256 değeri | `{veri['video_sha256']}` |")
    ek(f"| Model | {veri['model']}{' + ' + veri['adaptor'] if veri['adaptor'] else ''} |")
    ek(f"| Ayar dosyası SHA-256 | `{veri['ayar_sha256']}` |")
    ek(f"| Rapor içeriği SHA-256 | `{veri['icerik_sha256']}` |")
    ek("")
    ek("## 2. İnceleme sorusu")
    ek("")
    ek(veri["inceleme_sorusu"])
    ek("")
    ek("## 3. Yöntem")
    ek("")
    for y in veri["yontem"]:
        ek(f"- {y}")
    ek("")
    ek("## 4. Gözlemler (yalnız görülen olgular)")
    ek("")
    if not veri["gozlemler"]:
        ek("Karelerde kayda değer bir olay gözlemi yazılmamıştır.")
    for g in veri["gozlemler"]:
        kareler = "; ".join(f"kare {k['kare_no']} (PTS {zaman_metni(k['pts_sn'])})" for k in g["kareler"])
        metin = g["metin_tr"] if g["metin_tr"] else "*Türkçe çevirisi yok; İngilizce aslı aşağıdadır.*"
        ek(f"**{g['no']}.** {metin}")
        ek(f"- Dayandığı kareler: {kareler}")
        ek(f"- Model çıktısının aslı (İngilizce): “{g['metin_en']}”")
        dog = {"yapilmadi": "yapılmadı", "destekleniyor": "destekleniyor",
               "desteklenmiyor": "DESTEKLENMİYOR — uzman incelemesine", "cekimser": "Emin değilim — uzman incelemesine"}
        ek(f"- Doğrulayıcı sonucu: {dog.get(g['dogrulama'], g['dogrulama'])}")
        ek("")
    ek("## 5. Değerlendirme (yorum)")
    ek("")
    ek(d["metin"])
    ek("")
    ek(f"- Modelin önerdiği tür: {SINIF_TR[d['model_onerisi']]} ({d['model_onerisi']})")
    ek(f"- Dayandığı gözlemler: {', '.join(d['dayanak_gozlemler']) or '—'}")
    guven_metni = d["guven"] if d["guven"] is not None else "hesaplanmadı"
    esik_metni = "" if d["esik"] is None else f" (karar eşiği {d['esik']})"
    ek(f"- Güven: {guven_metni}{esik_metni}")
    ek("")
    ek("## 6. Sınırlılıklar ve varsayımlar")
    ek("")
    for s in veri["sinirliliklar"]:
        ek(f"- {s}")
    ek("")
    ek("## 7. Delil manifestosu")
    ek("")
    md = veri["manifest_dogrulama"]
    ek(f"Doğrulama: {md['uyumlu']}/{md['kare']} kare dosyası diskten yeniden okundu ve SHA-256 değeri "
       f"{'eşleşti' if md['tamam'] else 'EŞLEŞMEDİ — rapor güvenilir değil'}.")
    ek("")
    ek("| Sıra | Kare no | PTS | Dosya | SHA-256 | Durum |")
    ek("|---|---|---|---|---|---|")
    for k, durum in zip(veri["manifest"], md["durumlar"]):
        ek(f"| {k['kare_sirasi']} | {k['kare_no']} | {zaman_metni(k['pts_sn'])} | `{k['dosya']}` | `{k['sha256']}` | {durum} |")
    ek("")
    ek("*Bu rapor bir ön inceleme aracının çıktısıdır; nihai değerlendirme uzmana aittir.*")
    return "\n".join(sat) + "\n"


def rapor_uret(ifadeler, ornek, sistem, **kw):
    veri = rapor_verisi(ifadeler, ornek, sistem, **kw)
    return veri, markdown(veri)


# =========================================================================== sınama
def _ornek_hazirla(kat="kat1", sozluk=None):
    """
    Train listesinden gözlemi olan bir suç örneği (test kümesine dokunulmaz). Sözlük verilirse
    bütün cümlelerinin çevirisi olan ilk örnek seçilir (Türkçe görünümü göstermek için).
    """
    from hedef import hedef_metin, ayristir, kanit_bagla
    import csv
    siniflar = list(SINIF_TR)
    yol = KOK / "egitim" / "veri" / f"{kat}_olay_train.jsonl"
    secilen = None
    with open(yol, encoding="utf-8") as f:
        for satir in f:
            o = json.loads(satir)
            if o["rol"] != "train" or o["sinif"] == "Normal" or len(o["gozlemler"]) < 2:
                continue
            secilen = secilen or o
            if sozluk is None or all(g["metin"].strip() in sozluk for g in o["gozlemler"]):
                secilen = o
                break
    o = secilen
    cevap, hata = ayristir(hedef_metin(o), siniflar, len(o["kareler"]))
    assert hata is None, hata
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    v = videolar.get(o["video_id"], {})
    o["video_sha256"] = v.get("sha256") or v.get("video_sha256") or ""
    return o, kanit_bagla(cevap, o, guven=None)


def oz_sinama():
    sozluk = ceviri_sozlugu()
    o, ifadeler = _ornek_hazirla()
    ayar_sha = sha256_dosya(KOK / "kod" / "egitim" / "ayarlar.json")
    sistem = {"model": "Qwen/Qwen3-VL-2B-Instruct", "ayar_sha256": ayar_sha, "kaynak": "ornek_hedef"}
    n = 0
    # T1: zorunlu alanlar dolu
    v1, m1 = rapor_uret(ifadeler, o, sistem, sozluk=sozluk)
    assert zorunlu_alan_denetimi(v1) == [], zorunlu_alan_denetimi(v1); n += 1
    # T2: manifest %100 doğrulandı
    assert v1["manifest_dogrulama"]["tamam"], v1["manifest_dogrulama"]; n += 1
    # T3: deterministik — iki kez üret, birebir aynı
    v2, m2 = rapor_uret(ifadeler, o, sistem, sozluk=sozluk)
    assert m1 == m2 and v1["icerik_sha256"] == v2["icerik_sha256"]; n += 1
    # T4: bozulmuş hash yakalanır
    bozuk = json.loads(json.dumps(ifadeler))
    bozuk[0]["kanit"][0]["sha256"] = "0" * 64
    vb, _ = rapor_uret(bozuk, o, sistem, sozluk=sozluk)
    assert not vb["manifest_dogrulama"]["tamam"] and "HASH_FARKLI" in vb["manifest_dogrulama"]["durumlar"]; n += 1
    # T5: eşik altı güven → "Emin değilim", olay türü yazılmaz
    ie = json.loads(json.dumps(ifadeler)); ie[-1]["guven"] = 0.30
    ve, me = rapor_uret(ie, o, sistem, esik=0.50, sozluk=sozluk)
    assert ve["degerlendirme"]["emin_degilim"] and ve["degerlendirme"]["olay_turu"] is None and "Emin değilim" in me; n += 1
    # T6: eşik üstü güven → tür yazılır
    ie[-1]["guven"] = 0.90
    vu, _ = rapor_uret(ie, o, sistem, esik=0.50, sozluk=sozluk)
    assert vu["degerlendirme"]["olay_turu"] == o["sinif"]; n += 1
    # T7: bütün dayanak gözlemleri doğrulayıcı reddederse yorum yapılmaz
    red = {i["id"]: {"karar": "desteklenmiyor", "puan": 0.1} for i in ifadeler if i["tur"] == "gozlem"}
    vr, _ = rapor_uret(ifadeler, o, sistem, dogrulayici=red, sozluk=sozluk)
    assert vr["degerlendirme"]["emin_degilim"]; n += 1
    # T8: rapor girdide olmayan olgu eklemez — her gözlemin İngilizce aslı girdiyle aynı
    assert [g["metin_en"] for g in v1["gozlemler"]] == [i["ifade"] for i in ifadeler if i["tur"] == "gozlem"]; n += 1
    # T9: çevirisi olmayan cümle uydurulmaz
    tr, kay = cevir("zzz this sentence is not in the dictionary", sozluk)
    assert tr is None and kay == "yok"; n += 1
    print(f"adli_rapor öz sınama: {n}/{n} GEÇTİ  (çeviri sözlüğü {len(sozluk)} cümle)")
    return n


def ornek_rapor():
    o, ifadeler = _ornek_hazirla(sozluk=ceviri_sozlugu())
    sistem = {"model": "Qwen/Qwen3-VL-2B-Instruct", "kaynak": "ornek_hedef",
              "ayar_sha256": sha256_dosya(KOK / "kod" / "egitim" / "ayarlar.json")}
    veri, md = rapor_uret(ifadeler, o, sistem)
    CIKTI.mkdir(parents=True, exist_ok=True)
    ad = f"ORNEK_{o['video_id']}"
    (CIKTI / f"{ad}.md").write_text(md, encoding="utf-8")
    (CIKTI / f"{ad}.json").write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Örnek rapor: {CIKTI / (ad + '.md')}")
    print(f"Zorunlu alan eksiği: {zorunlu_alan_denetimi(veri) or 'yok'} | manifest: "
          f"{veri['manifest_dogrulama']['uyumlu']}/{veri['manifest_dogrulama']['kare']} | rapor no {veri['rapor_no']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--oz-sinama", action="store_true")
    ap.add_argument("--ornek-rapor", action="store_true")
    a = ap.parse_args()
    if a.oz_sinama:
        oz_sinama()
    if a.ornek_rapor:
        ornek_rapor()
