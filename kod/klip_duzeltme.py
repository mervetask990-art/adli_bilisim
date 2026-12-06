# -*- coding: utf-8 -*-
"""
SINIF BAZINDA OLAY KLİBİ DÜZELTMESİ (C6 sonucu: elle kontrolde zayıf çıkan sınıflar).

Neden? 130 klip kontrolünde (2026-12-06) Shoplifting klipleri %20 katı doğrulukla en zayıf sınıf çıktı.
Kullanıcının gözlemi: "olay anı net çekilmemiş, kısa, yarım, eksik". Sebebi metin kurallarında:
  * 7c'nin Shoplifting birinci düzey kelimeleri ("put", "took", "bag", "shelf") NORMAL alışverişi
    yakalıyor ("rafa baktı", "ürünü gösterdi"). Asıl hırsızlık cümleleri ("put it INTO HIS PANTS",
    "RAN AWAY") ikinci düzeyde kalıyor ve kaskad yüzünden hiç seçilmiyor.
  * Klip yalnız tetikleyen cümlenin süresi ±1 sn; hırsızlığın başı (ürünü alma) ve sonu (uzaklaşma)
    dışarıda kalıyor.

Düzeltme (yalnız metin kuralı; model, görüntü işleme ya da resmî test etiketi KULLANILMAZ):
  1. Yalnız HIRSIZLIĞA ÖZGÜ cümleler seçilir: saklama (cebe/pantolona/çantaya koymak, gizlemek),
     doğrudan çalma kelimeleri, ödemeden çıkma/kaçma, gizlice/fark ettirmeden yapma.
  2. Seçilen cümlelerin başına ve sonuna BAGLAM_SN saniye bağlam eklenir (ürünü alma + uzaklaşma).
  3. Aralıklar arası boşluk < 2 sn ise birleştirilir (7c ile aynı).
  4. Hırsızlık cümlesi bulunmayan videodan klip çıkmaz (genel cümleyle yanlış klip üretmektense yok).

Sızıntı güvenceleri:
  * Yalnız EN AZ BİR KATTA train olan videolar (7c ile aynı kapsam); her kaydın kat_rolleri doğrudan
    bolme_tablosu.csv'den. Eğitim kodu kaydı yalnız rolü 'train' olan katta kullanır.
  * Kurallar, resmî zaman etiketlerine (test videoları) BAKILMADAN, yalnız kullanıcının elle kontrolü
    ve UCA metni incelenerek yazıldı. Resmî etiketlerle karşılaştırma yalnız SONRADAN raporlanır.
  * Eski 7c zinciri (manifest_chain.jsonl) DEĞİŞTİRİLMEZ. Düzeltme ayrı, hash zincirli bir dosyadır:
      olay_klipleri/duzeltmeler/<Sınıf>_v2.jsonl
    Eğitim (kod/egitim/veri_kumesi.py) o sınıfın 7c kayıtları yerine bu kayıtları kullanır.
  * Klip .mp4 dosyası kesilmez: eğitim kareleri zaten orijinal videodan çıkarılmış kanıt havuzundan
    (veri/kareler) aralığa göre seçilir.

Doğrulama: yeni kurallar, kuralları yazarken BAKILMAMIŞ videolardan 10 klipte yeniden elle kontrol
edilir (olay_klipleri/duzeltmeler/<Sınıf>_v2_audit.csv → audit_sayfasi.py --ornek ...).

Kullanım:
  python kod/klip_duzeltme.py --sinif Shoplifting
  python kod/klip_duzeltme.py --dogrula            # bütün düzeltme dosyalarının hash zinciri ve rolleri
"""
import argparse
import contextlib
import csv
import hashlib
import io
import json
import random
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
KOD = Path(__file__).resolve().parent
KOK = KOD.parent
sys.path.insert(0, str(KOD))
import olay_kayitlari as ok          # noqa: E402  (UCA okuma ve hash fonksiyonu 7c ile ortak)

DIZIN = KOK / "olay_klipleri" / "duzeltmeler"
KATLAR = ["kat1", "kat2", "kat3", "kat4"]
TOHUM = 2026
ORNEK_SAYISI = 10

# ---------------------------------------------------------------- sınıf kuralları (sürüm 2)
# Her sınıf için: hırsızlığa/olaya özgü desenler (herhangi biri eşleşirse cümle seçilir) ve bağlam.
_KAP = r"(pocket|pockets|pants|trousers|jeans|clothes|clothing|jacket|coat|sleeve|sleeves|waist|waistband|" \
       r"arms?|armpit|shirt|skirt|dress|underwear|bra|chest|\w*bags?|backpack|purse|stroller|hat|boots?)"
KURALLAR = {
    "Shoplifting": {
        "surum": "Shoplifting_v2",
        "desenler": [
            # saklama: koymak/sokmak/gizlemek + içine/altına + giysi/çanta.
            # "in" yalnız iyelikle kabul edilir ("in HIS pocket"); çünkü UCA kişileri giysiyle tanımlar
            # ("the woman IN THE red skirt") ve bu, saklama değildir.
            rf"\b(put|puts|putting|stuffed|stuffs|stuff|stuffing|slipped|slips|slip|tucked|tucks|tuck|"
            rf"shoved|hid|hide|hides|hiding|hidden|conceal\w*|placed|stashed)\b[^.;]{{0,60}}?"
            rf"(\b(into|inside|under|underneath|in to)\b[^.;,]{{0,25}}"
            rf"|\bin\s+(his|her|their|its)\s+(own\s+)?(\w+\s+){{0,2}}){_KAP}\b",
            # doğrudan çalma / gizleme kelimeleri
            r"\b(pocketed|steal|steals|stealing|stole|stolen|theft|thief|shoplift\w*|conceal\w*|"
            r"secretly|stealthily|sneak\w*|furtive\w*)\b",
            # ödemeden çıkma / kaçma
            r"\b(without paying|did not pay|didn't pay|not paying|ran away|ran out|run away|fled|escaped)\b",
            # dikkat dağınıkken almak
            r"\b(when|while)\b[^.;]{0,40}\b(not looking|not paying attention|wasn't looking|was not looking|"
            r"distracted|turned (his|her|their) back|back was turned|busy)\b",
        ],
        # yanlış pozitif: kişinin kendi elini cebine koyması ("puts his hand in his pocket") hırsızlık değil;
        # bu kalıp eşleşmeden önce cümleden çıkarılır
        "cikar": [r"\b(puts?|putting|stuck|sticks?)\s+(his|her|their|both|one|a)?\s*(of\s+(his|her|their)\s+)?"
                  r"hands?\s+(in|into|inside)\s+"
                  r"(his|her|their)\s+(own\s+)?pockets?\b"],
        "baglam_sn": 4.0,     # hırsızlığın başı (ürünü alma) ve sonu (uzaklaşma) için her iki yana
    },

    # ---- ARREST: 7c'de "police" tek başına yetiyordu → geçen polis arabası, konuşan polis seçiliyordu.
    # Yeni: yakalama EYLEMİ gerekir (kelepçe, yere bastırma, sürükleme...) ya da AYNI cümlede
    # polis + zor kullanma/kontrol fiili.
    "Arrest": {
        "surum": "Arrest_v2",
        "desenler": [
            r"\b(handcuff\w*|cuffed|arrest\w*|subdu\w*|restrain\w*|pinned|pinning|detain\w*|apprehend\w*|"
            r"tackl\w*|wrestled)\b",
            # (?=...) iki koşul: cümlede polis VE kontrol/zor fiili
            r"^(?=.*\b(police\w*|policem[ae]n|officers?|cops?|security guards?|guards?)\b)"
            r"(?=.*\b(pressed|pressing|pushed|pushing|held|holding|grabbed|grabbing|dragged|dragging|pulled|"
            r"controlled|controlling|chased|chasing|caught|searched|searching|frisk\w*|forced|knocked|"
            r"kicked|struggl\w*|resist\w*|surrounded|blocked|threw|took (him|her|them|the \w+) (away|to|into)|"
            r"escort\w*|put (him|her|them) (in|into)|stuffed|fell|fought|fight\w*|beat\w*|hit|shot|shooting|"
            r"pulled over|stopped (the|a) (car|man|woman|vehicle))\b)",
        ],
        "baglam_sn": 3.0,
    },

    # ---- BURGLARY: 7c'de "entered/took/climbed" yalnız girip çıkmayı yakalıyordu.
    # Yeni: içerideki HIRSIZLIK/ZORLAMA eylemi (çalma, eşya/kasa taşıma, kırma, kasa/çekmece açma).
    "Burglary": {
        "surum": "Burglary_v2",
        "desenler": [
            r"\b(stole|steal\w*|stolen|ransack\w*|loot\w*|robbed|burglar\w*)\b",
            r"\b(took|taking|takes|take|grabbed|grabbing|carried|carrying|carries|moved|moving|removed|"
            r"picked up|stuffed|packed|loaded|loading|dragged|pulled out|handed|threw)\b[^.;]{0,50}"
            r"\b(cash|money|registers?|safes?|atms?|machines?|wine|bottles?|liquor|goods|items?|things|tvs?|"
            r"television|computers?|laptops?|phones?|boxes|jewel\w*|drawers?|merchandise|cigarettes?|"
            r"valuables|bags?)\b",
            r"\b(smash\w*|broke|break|breaking|broken|shatter\w*|destroy\w*|hammer\w*|cut|cutting|"
            r"pried|pry|prying|crowbar)\b[^.;]{0,40}"
            r"\b(glass|windows?|safes?|atms?|machines?|registers?|cabinets?|locks?|drawers?|showcase|"
            r"counter|vending)\b",
            r"\b(opened|opens|opening|searched|searching|rummag\w*|flipped|turned over|emptied)\b[^.;]{0,40}"
            r"\b(drawers?|safes?|cabinets?|registers?|atms?|showcase|cash ?box|boxes|cupboards?)\b",
            # içeride arama / söküp alma (nesne adı geçmese de)
            r"\b(rummag\w*|ransack\w*|disassembl\w*|dismantl\w*|looking for something|searching for something|"
            r"looked for something|searched for|searched everywhere|searching everywhere|"
            r"takes? (something|things|items) out|took (something|things|items) out)\b",
            # dışarı taşıma: çıkarıp götürme, araca yükleme
            r"\b(took out|taking out|takes out|carried|carrying|lifted|lifting|delivered|delivering|hauled|"
            r"loaded|loading|pulled (down|out|off)|pulling (down|out|off)|holding a (pile|box|bag|bunch)|"
            r"left (holding|with)|ran (out|away) (holding|with))\b",
            r"\b(pushed|pushing|dragged|dragging|moved|moving)\b[^.;]{0,40}\b(out|away|outside|to the car|"
            r"into the car|onto the|to the truck)\b",
            # zorla giriş (araçla kapıya çarpma dahil); yalnız BAŞARILI zorlama — kapıyı zorlayıp
            # açamamak kullanıcı kontrolünde "yanlış" bulundu
            r"\b(broke (through|into|in|open)|break (through|into|in|open)|broken into|smashed (through|into|open)|"
            r"crashed (into|through)|rammed|knocked open|kicked open|forced open|pried (it |the \w+ )?open|"
            r"hit the (door|gate|shutter|window|glass|store|shop)|backed up[^.;]{0,30}\b(door|gate|shutter|glass|store))\b",
        ],
        # kapıyı zorlamak tek başına (içeride eylem yoksa) kullanıcı kontrolünde "yanlış" bulundu;
        # bu yüzden "door" hedef listesinde YOK.
        "baglam_sn": 4.0,
    },

    # ---- VANDALISM: 7c'de "kicked" (polisin çöpü tekmelemesi) ve 3. düzey genel fiiller
    # ("took off his hat") seçiliyordu. Yeni: MALA ZARAR eylemi.
    "Vandalism": {
        "surum": "Vandalism_v2",
        "desenler": [
            r"\b(smash\w*|shatter\w*|destroy\w*|damag\w*|vandal\w*|graffiti|spray[- ]?paint\w*|sprayed|"
            r"spraying|scratch\w*|overturn\w*|knocked over|knocking over|tore (down|off|up)|ripped|"
            r"broke|break|breaking|broken|wreck\w*|kicked (open|down|in)|set fire|on fire|burn\w*)\b",
            r"\b(threw|throw\w*|hurled|tossed|kicked|kicking|hit|hitting|banged|banging|beat|beating|"
            r"poured|pouring|paint\w*|smeared|pushed|pushing|swept|cut|cutting|sawed|sawing|punched|punching|"
            r"turned (it )?(over|upside)|pulled down|pushed down|knocked down)\b[^.;]{0,60}"
            r"\b(cars?|windows?|glass|doors?|walls?|signs?|cameras?|buildings?|shop|store|vehicles?|"
            r"windshield|mirrors?|lights?|lamps?|fences?|machines?|register|shelf|shelves|bins?|"
            r"boards?|screens?|tvs?|motorcycles?|bikes?|counter|goods|statues?|trees?|poles?|railings?|"
            r"trash ?cans?|garbage cans?|barriers?|plants?|pots?|tables?|chairs?)\b",
        ],
        "baglam_sn": 3.0,
    },

    # ---- ROADACCIDENTS: 7c'de "accident" / "the hit vehicle" kazanın SONRASINI (bakmaya gelenler)
    # yakalıyordu. Yeni: ÇARPIŞMA ANI fiili; sonrası ifadeleri çıkarılır.
    "RoadAccidents": {
        "surum": "RoadAccidents_v2",
        "desenler": [
            r"\b(hit|hits|hitting|collided|collides|colliding|collision|crashed|crashes|crashing|rammed|"
            r"slammed|smashed into|knocked (down|over|off|to the ground)|knocked (a|the|him|her)|ran over|"
            r"run over|rear-ended|rolled over|overturned|flipped|skidded|lost control|flew (out|off|into)|"
            r"was thrown|thrown (off|out)|bumped into|crashed into|rushed (through|into))\b",
        ],
        "cikar": [r"\b(the |a )?(hit|crashed|overturned|damaged|wrecked) (vehicle|car|motorcycle|truck|bus)\b",
                  r"\b(scene|site) of the (accident|crash)\b", r"\baccident (scene|site)\b",
                  r"\b(check|checked|checking|look|looked|looking) (at )?(the )?(situation|accident|crash)\b"],
        "baglam_sn": 3.0,
    },

    # ---- ROBBERY: 7c'de "cashier/handed/money" sıradan alışverişi yakalıyordu.
    # Yeni: TEHDİT / ZOR (silah, gasp, zorla alma).
    "Robbery": {
        "surum": "Robbery_v2",
        "desenler": [
            r"\b(guns?|pistols?|rifles?|shotguns?|knife|knives|weapons?|machete|firearm)\b",
            r"\b(robbed|robbing|robs?|robbery|robbers?|snatch\w*|mugg\w*|held up|hold up|holding up|"
            r"threaten\w*|demand\w*|forced|forcing|stick-?up)\b",
            r"\b(grabbed|grabbing|took|taking|seized|pulled|yanked|ripped)\b[^.;]{0,40}"
            r"\b(money|cash|bag|purse|wallet|phone|handbag|necklace|register|drawer)\b[^.;]{0,30}"
            r"\b(from|out of|away|off)\b",
            # eller havada (soygun anı), zorla götürme, kapışma, tezgâhı parçalayıp alma
            r"\b(hands? (raised|up|in the air)|raised (their|his|her) hands|put (their|his|her) hands up)\b",
            r"\b(took away|taking away|grab\w*|fight(ing)? for|fought for|surrounded the (cashier|clerk|man|woman)|"
            r"put (all )?(the )?(things|items|money|goods) in(to)? (their|his|her|a|the) bags?)\b",
            r"\b(smash\w*|broke|breaking|destroy\w*)\b[^.;]{0,30}\b(counter|showcase|glass|register|display)\b",
        ],
        "cikar": [r"\b(gun|knife) (shop|store|counter|cabinet|display)\b"],
        "baglam_sn": 3.0,
    },

    # ---- SHOOTING: 7c'de "pointed / raised / fell" tek başına yetiyordu ("yan tarafı işaret etti").
    # Yeni: ATEŞLİ SİLAH kelimesi ya da ateş etme fiili; "pointed/raised" yalnız silahla birlikte.
    "Shooting": {
        "surum": "Shooting_v2",
        "desenler": [
            r"\b(shot|shoots?|shooting|fired|fires|firing|gunshots?|gunfire|bullets?|opened fire)\b",
            r"\b(guns?|pistols?|rifles?|shotguns?|firearms?|weapons?|handgun)\b",
        ],
        "cikar": [r"\b(photo|photos|picture|pictures|video|videos) (was |were )?(shot|shooting)\b",
                  r"\bshot (a |the )?(photo|picture|video)\b"],
        "baglam_sn": 3.0,
    },

    # ---- STEALING: 7c'de "motorcycle / drove / started" geçen araçları yakalıyordu.
    # Yeni: ÇALMA EYLEMİ (kilit/araç kurcalama, zorlama, camdan alma, aracı götürme).
    "Stealing": {
        "surum": "Stealing_v2",
        "desenler": [
            r"\b(stole|steal\w*|stolen|theft|thief|thieves)\b",
            r"\b(tinker\w*|fiddl\w*|pry|pried|prying|unlock\w*|hot-?wir\w*|picking the lock|"
            r"cut (the|a|off the)? ?(lock|chain|wire|cable)|cutting (the|a)? ?(lock|chain|wire|cable))\b",
            r"\b(broke|break|breaking|smashed|smash|shattered)\b[^.;]{0,30}\b(window|glass|windshield|lock)\b",
            r"\b(put|stuck|reached|reaching|poked)\b[^.;]{0,25}\b(head|hand|arm|body)\b[^.;]{0,20}"
            r"\b(through|into|in)\b[^.;]{0,15}\b(window|car|door)\b",
            r"\b(took|taking|takes|grabbed|removed|carried)\b[^.;]{0,40}\b(from|out of)\b[^.;]{0,20}"
            r"\b(car|vehicle|truck|trunk|window|motorcycle|bike|bicycle|scooter)\b",
            # "rode/riding" YOK: yoldan geçen motosikletli de "rode away" olur (kullanıcı kontrolünde yanlış)
            r"\b(pushed|pushing|wheeled|carried|carrying|dragged|lifted)\b[^.;]{0,40}"
            r"\b(motorcycle|motorbike|bike|bicycle|scooter|moped)\b[^.;]{0,30}\b(away|off|out)\b",
            r"\b(rode|drove|ran|walked) (away|off) with\b",
            r"\bstarted the (motorcycle|motorbike|bike|scooter|moped|car|engine)\b",
            # araca girme / bagaj, örtüyü kaldırma, kurcalama benzeri; sahibi peşinden koşuyor
            r"\bopened (the|a) ([\w-]+ ){0,2}(car |vehicle |truck )?(door|trunk|hood)\b",
            r"\b(checked|searched|groped|fumbl\w*|played with|messed with|touched)\b[^.;]{0,30}"
            r"\b(trunk|lock|handle|motorcycle|bike|bicycle|scooter|tires?|wheels?)\b",
            r"\b(tore off|lifted|pulled off|removed)\b[^.;]{0,20}\b(cloth|cover|tarp|plate|license|tire|wheel)\b",
            r"\b(ran|chased|running|run) after (it|the car|him|them|the motorcycle)\b",
            r"\bholding (many|several|a lot of|some) (boxes|items|things|cartons|bags)\b",
        ],
        "baglam_sn": 3.0,
    },

    # ---- ARSON: 7c'de "fire" itfaiyecileri, "smoke" yalnız dumanı yakalıyordu.
    # Yeni: ATEŞE VERME eylemi (yakma, benzin dökme, çakmak) ya da yangının başlaması; itfaiye ifadeleri çıkarılır.
    "Arson": {
        "surum": "Arson_v2",
        "desenler": [
            r"\b(lit|lights? (up|a|the)|ignit\w*|set (\w+ )?(on )?fire|setting (\w+ )?(on )?fire|set fire|"
            r"lighter|matches|match|torch\w*|arson\w*|molotov|incendiar\w*)\b",
            r"\b(poured|pouring|pours|sprinkl\w*|splash\w*|spill\w*|spray\w*|threw|throwing)\b[^.;]{0,40}"
            r"\b(gasoline|petrol|fuel|oil|alcohol|liquid|kerosene|diesel|bottle)\b",
            # yangının BAŞLAMASI / sürmesi; "burnt car" gibi sonrası sıfatları sayılmaz
            r"\b(caught fire|catch fire|catches fire|on fire|fire (broke out|started|spread|rose|burned)|"
            r"burst into flames|flames? (rose|spread|appeared|burst|came out|shot)|started (to )?burn\w*|"
            r"began (to )?burn\w*|(was|is|were|are) burning|burned (down|up)|set ablaze|ablaze)\b",
        ],
        "cikar": [r"\bfire ?(fighters?|men|man|trucks?|engines?|extinguishers?|hydrants?|department|station|brigade)\b",
                  r"\bextinguish\w*\b", r"\bput out the (fire|flames?)\b"],
        "baglam_sn": 3.0,
    },
}
BIRLESTIRME_BOSLUK = ok.BIRLESTIRME_BOSLUK   # 2.0 sn, 7c ile aynı


def uca_sessiz():
    with contextlib.redirect_stdout(io.StringIO()):
        return ok.uca_yukle()


def sha256_metin(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def eslesir(cumle, desenler, cikar):
    c = cumle.lower()
    for d in cikar:
        c = d.sub(" ", c)
    return any(d.search(c) for d in desenler)


def araliklar(kayit, desenler, baglam, T, cikar=()):
    """Eşleşen cümleler → ±bağlam → birleştir. [(bas, bit, [idx...])]"""
    secili = [i for i, c in enumerate(kayit["sentences"]) if eslesir(c, desenler, cikar)]
    ham = []
    for i in secili:
        b, e = (float(x) for x in kayit["timestamps"][i])
        b, e = min(b, e), max(b, e)
        ham.append((max(0.0, b - baglam), min(T, e + baglam), i))
    ham.sort()
    gruplar = []
    for b, e, i in ham:
        if gruplar and b - gruplar[-1][1] < BIRLESTIRME_BOSLUK:
            gruplar[-1][1] = max(gruplar[-1][1], e)
            gruplar[-1][2].append(i)
        else:
            gruplar.append([b, e, [i]])
    return [(round(b, 3), round(e, 3), sorted(idx)) for b, e, idx in gruplar if e - b >= ok.MIN_SURE]


def uret(sinif):
    kural = KURALLAR[sinif]
    desenler = [re.compile(d) for d in kural["desenler"]]
    cikar = [re.compile(d) for d in kural.get("cikar", [])]
    uca = uca_sessiz()
    bolme = {r["video_id"]: r for r in csv.DictReader(open(KOK / "bolme/bolme_tablosu.csv", encoding="utf-8-sig"))}
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    eski = [json.loads(s) for s in open(KOK / "olay_klipleri/manifest_chain.jsonl", encoding="utf-8") if s.strip()]
    eski = [z for z in eski if z["sinif"] == sinif]
    eski_vid = {}
    for z in eski:
        eski_vid.setdefault(Path(z["orijinal_video"]).stem, []).append(z["kayit_id"])

    # kapsam: bu sınıfın, en az bir katta train olan videoları (7c ile aynı kural)
    kapsam = sorted(v for v, r in videolar.items()
                    if r["sinif"] == sinif and v in bolme and "train" in [bolme[v][k] for k in KATLAR])
    DIZIN.mkdir(parents=True, exist_ok=True)
    yol = DIZIN / f"{kural['surum']}.jsonl"
    kayitlar, durum = [], Counter()
    onceki = "0" * 64
    for vid in kapsam:
        if vid not in uca:
            durum["UCA_YOK"] += 1
            continue
        u = uca[vid]
        fps = float(videolar[vid]["fps"])
        T = float(videolar[vid]["sure_sn"])
        ar = araliklar(u, desenler, kural["baglam_sn"], T, cikar)
        if not ar:
            durum["HIRSIZLIK_CUMLESI_YOK"] += 1
            continue
        durum["klipli_video"] += 1
        for no, (b, e, idx) in enumerate(ar, 1):
            r = {
                "kayit_id": f"{kural['surum']}-{len(kayitlar) + 1:04d}",
                "kural_surumu": kural["surum"],
                "sinif": sinif,
                "video_id": vid,
                "orijinal_video": Path(videolar[vid]["yol"]).as_posix() if "yol" in videolar[vid] else "",
                "orijinal_video_sha256": videolar[vid]["sha256"],
                "baslangic_sn": b,
                "bitis_sn": e,
                "baslangic_kare": int(round(b * fps)),
                "bitis_kare": int(round(e * fps)),
                "fps": round(fps, 6),
                "eslesme_duzeyi": 1,
                "tetikleyen_cumleler": [{"idx": i, "zaman": [float(x) for x in u["timestamps"][i]],
                                         "cumle": u["sentences"][i]} for i in idx],
                "kat_rolleri": {k: bolme[vid][k] for k in KATLAR},
                "yerine_gectigi_7c": eski_vid.get(vid, []),
                "onceki_kayit_hash": onceki,
            }
            r["kayit_hash"] = ok.kayit_hash(r)
            onceki = r["kayit_hash"]
            kayitlar.append(r)
    with open(yol, "w", encoding="utf-8", newline="\n") as f:
        for r in kayitlar:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")

    # ---- doğrulama örneklemi: kuralları yazarken incelenen videolar HARİÇ, tohumlu 10 klip ----
    ornek_id = {r["kayit_id"] for r in csv.DictReader(open(KOK / "olay_klipleri/audit_sample.csv", encoding="utf-8-sig"))}
    incelenen = {Path(z["orijinal_video"]).stem for z in eski if z["kayit_id"] in ornek_id}
    aday = [r for r in kayitlar if r["video_id"] not in incelenen]
    rng = random.Random(TOHUM)
    # video başına en çok 1 klip (çeşitlilik), sonra tohumlu seçim
    tek = {}
    for r in rng.sample(aday, len(aday)):
        tek.setdefault(r["video_id"], r)
    secilen = sorted(rng.sample(list(tek.values()), min(ORNEK_SAYISI, len(tek))), key=lambda r: r["kayit_id"])
    with open(DIZIN / f"{kural['surum']}_audit.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kayit_id", "sinif", "eslesme_duzeyi", "klip_dosyasi", "baslangic_sn", "bitis_sn",
                    "tetikleyen_cumleler", "dogru_mu (1/0)"])
        for r in secilen:
            w.writerow([r["kayit_id"], sinif, 1, "", r["baslangic_sn"], r["bitis_sn"],
                        " | ".join(c["cumle"] for c in r["tetikleyen_cumleler"]), ""])

    sure = [r["bitis_sn"] - r["baslangic_sn"] for r in kayitlar]
    eski_sure = [z["bitis_sn"] - z["baslangic_sn"] for z in eski]
    ozet = {"zaman": datetime.now().isoformat(timespec="seconds"), "surum": kural["surum"], "sinif": sinif,
            "kural": {"desenler": kural["desenler"], "cikar": kural.get("cikar", []), "baglam_sn": kural["baglam_sn"],
                      "birlestirme_bosluk_sn": BIRLESTIRME_BOSLUK, "min_sure_sn": ok.MIN_SURE},
            "kapsam_video": len(kapsam), "durum": dict(durum),
            "yeni_klip": len(kayitlar), "eski_7c_klip": len(eski),
            "yeni_sure_ort_sn": round(sum(sure) / len(sure), 1) if sure else None,
            "eski_sure_ort_sn": round(sum(eski_sure) / len(eski_sure), 1) if eski_sure else None,
            "train_klip_kat": {k: sum(r["kat_rolleri"][k] == "train" for r in kayitlar) for k in KATLAR},
            "dogrulama_ornegi": [r["kayit_id"] for r in secilen],
            "dogrulama_ornegi_haric_tutulan_videolar": sorted(incelenen),
            "dosya_sha256": hashlib.sha256(yol.read_bytes()).hexdigest(),
            "son_kayit_hash": onceki}
    with open(DIZIN / f"{kural['surum']}_ozet.json", "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=2)
    return ozet


def gecerli_klipler():
    """Eğitimde kullanılan klip listesi: 7c zinciri, düzeltilen sınıflarda <Sınıf>_v2 kayıtlarıyla
    değiştirilmiş hâli (veri_kumesi.py ile aynı kural). Önce düzeltme dosyaları denetlenir."""
    h = dogrula()
    if h:
        raise SystemExit("Düzeltme denetimi başarısız: " + " | ".join(h[:10]))
    klip = [json.loads(s) for s in open(KOK / "olay_klipleri/manifest_chain.jsonl", encoding="utf-8") if s.strip()]
    for yol in sorted(DIZIN.glob("*_v*.jsonl")):
        yeni = [json.loads(s) for s in open(yol, encoding="utf-8") if s.strip()]
        siniflar = {z["sinif"] for z in yeni}
        klip = [z for z in klip if z["sinif"] not in siniflar] + yeni
    return klip


def dogrula():
    """Bütün düzeltme dosyaları: hash zinciri sağlam, roller bölmeyle aynı, test rolündeki kat yok sayılır."""
    bolme = {r["video_id"]: r for r in csv.DictReader(open(KOK / "bolme/bolme_tablosu.csv", encoding="utf-8-sig"))}
    hata = []
    for yol in sorted(DIZIN.glob("*_v*.jsonl")):
        onceki = "0" * 64
        for s in open(yol, encoding="utf-8"):
            r = json.loads(s)
            if r["onceki_kayit_hash"] != onceki or ok.kayit_hash(r) != r["kayit_hash"]:
                hata.append(f"{yol.name} {r['kayit_id']}: hash zinciri bozuk")
            onceki = r["kayit_hash"]
            if {k: bolme[r["video_id"]][k] for k in KATLAR} != r["kat_rolleri"]:
                hata.append(f"{yol.name} {r['kayit_id']}: kat rolleri bölmeyle uyuşmuyor")
            if "train" not in r["kat_rolleri"].values():
                hata.append(f"{yol.name} {r['kayit_id']}: hiçbir katta train olmayan video")
    return hata


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sinif", nargs="+", choices=sorted(KURALLAR))
    ap.add_argument("--dogrula", action="store_true")
    a = ap.parse_args()
    for sinif in a.sinif or []:
        o = uret(sinif)
        print(json.dumps({k: o[k] for k in ("surum", "kapsam_video", "durum", "yeni_klip", "eski_7c_klip",
                                            "yeni_sure_ort_sn", "eski_sure_ort_sn", "train_klip_kat")},
                         ensure_ascii=False))
    if a.sinif and len(a.sinif) > 1:
        # birden çok sınıf → tek kontrol sayfası için birleşik örneklem
        hedef = DIZIN / ("kontrol_" + "_".join(a.sinif) + ".csv")
        satirlar = []
        for sinif in a.sinif:
            r = list(csv.reader(open(DIZIN / f"{KURALLAR[sinif]['surum']}_audit.csv", encoding="utf-8-sig")))
            satirlar += r if not satirlar else r[1:]
        with open(hedef, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(satirlar)
        print(f"Birleşik kontrol örneklemi: {hedef.relative_to(KOK)} ({len(satirlar) - 1} klip)")
    h = dogrula()
    print("Doğrulama:", "GEÇTİ" if not h else f"{len(h)} HATA\n" + "\n".join(h[:20]))
    if h:
        sys.exit(1)


if __name__ == "__main__":
    main()
