# -*- coding: utf-8 -*-
"""
KANIT-ÖNCE ŞEMA — modele ne sorulur, model ne cevap vermeyi öğrenir, cevap nasıl denetlenir?

Öneri formu H2 ve 4.2: "model önce kare gözlemlerini çıkarır, ardından yalnızca bu gözlemlere
atıf yapan ifadeler üretir; {tür, ifade, kare no, PTS, SHA-256, güven} şeması atıfsız ifadeyi
kabul etmez." Model İngilizce eğitilir; Türkçe yalnız rapor katmanında (H3) üretilir.

Modelin cevabı (İngilizce, JSON):
    {"observations": [{"id": "O1", "frames": [2, 3], "text": "A man enters the store."}, ...],
     "event_type": "Robbery",
     "evidence": ["O1", "O2"]}

ÖNEMLİ TASARIM: Model kare numarasını, PTS'yi ve SHA-256'yı YAZMAZ; yalnız kare sırasını (1–8)
söyler. kanit_bagla() bunları koddaki kare tablosundan ekler. Böylece model sahte hash uyduramaz;
kanıt bağı deterministiktir.
"""
import json
import re

ISTEM = (
    "You are a forensic surveillance video analysis assistant. You are given {n} frames from one "
    "surveillance video, in time order, numbered 1 to {n}.\n"
    "Step 1: List only what is clearly visible as observations. Each observation must cite the frame "
    "numbers that show it.\n"
    "Step 2: Choose the event type, citing only observation ids as evidence.\n"
    "Event type must be exactly one of: {siniflar}.\n"
    "Do not guess beyond what is visible. Answer with JSON only, in this format:\n"
    '{{"observations": [{{"id": "O1", "frames": [1, 2], "text": "..."}}], '
    '"event_type": "...", "evidence": ["O1"]}}'
)


def istem_mesaji(ornek, siniflar, goruntuler):
    """
    Modelin göreceği sohbet mesajı. Her karenin önünde yalnız "Frame k" yazar.
    BİLEREK eklenmeyenler: süre, saniye, dosya adı, video adı, sınıf ipucu → kısayol olmasın.
    goruntuler: PIL görüntüleri (aynı sırada).
    """
    icerik = []
    for k, img in enumerate(goruntuler, 1):
        icerik.append({"type": "text", "text": f"Frame {k}:"})
        icerik.append({"type": "image", "image": img})
    icerik.append({"type": "text", "text": ISTEM.format(n=len(goruntuler), siniflar=", ".join(siniflar))})
    return [{"role": "user", "content": icerik}]


def hedef_metin(ornek):
    """
    Eğitimde modelin üretmeyi öğreneceği cevap (veri_kumesi.py'nin hazırladığı gözlemlerden).
    Gözlemler UCA cümleleridir; her biri, zamanı o cümlenin aralığına düşen karelere atıf yapar.
    Olay türü bütün gözlemlere atıf yapar. Normal ve gözlemi olmayan örnekte kanıt listesi boştur
    (olmayan bir olay kareyle gösterilemez).
    """
    gozlemler = [{"id": f"O{i}", "frames": g["kareler"], "text": g["metin"]}
                 for i, g in enumerate(ornek["gozlemler"], 1)]
    cevap = {"observations": gozlemler, "event_type": ornek["sinif"],
             "evidence": [g["id"] for g in gozlemler]}
    return json.dumps(cevap, ensure_ascii=False)


def ayristir(metin, siniflar, kare_sayisi):
    """
    Modelin ham çıktısını denetler. Geçerliyse (sözlük, None), değilse (None, hata nedeni) döner.
    Formdaki "Geçerli JSON ≥ %95" ölçütü bu fonksiyonla sayılır. Kurallar:
      * JSON olarak okunabilmeli (baştaki/sondaki fazlalık metin kırpılır)
      * event_type listedeki 14 sınıftan biri olmalı
      * her gözlemin id'si, metni ve en az bir geçerli kare numarası (1..n) olmalı
      * evidence yalnız VAR OLAN gözlem id'lerini gösterebilir (atıfsız ifade kabul edilmez)
      * Normal dışındaki her olay türü en az bir kanıta dayanmalı
    """
    bas, son = metin.find("{"), metin.rfind("}")
    if bas < 0 or son <= bas:
        return None, "json_yok"
    try:
        d = json.loads(metin[bas:son + 1])
    except json.JSONDecodeError:
        return None, "json_bozuk"
    if not isinstance(d, dict):
        return None, "json_sozluk_degil"
    if d.get("event_type") not in siniflar:
        return None, "gecersiz_sinif"
    gozlemler = d.get("observations")
    if not isinstance(gozlemler, list):
        return None, "gozlem_listesi_yok"
    idler = set()
    for g in gozlemler:
        if not isinstance(g, dict) or not isinstance(g.get("id"), str) or not str(g.get("text", "")).strip():
            return None, "gozlem_eksik"
        kareler = g.get("frames")
        if not isinstance(kareler, list) or not kareler or not all(
                isinstance(k, int) and 1 <= k <= kare_sayisi for k in kareler):
            return None, "gozlem_kare_atfi_gecersiz"
        idler.add(g["id"])
    kanit = d.get("evidence")
    if not isinstance(kanit, list) or not all(k in idler for k in kanit):
        return None, "kanit_var_olmayan_gozleme_atif"
    if d["event_type"] != "Normal" and not kanit:
        return None, "atifsiz_olay_turu"
    return d, None


def kanit_bagla(cevap, ornek, guven=None):
    """
    Geçerli cevaptaki kare sıralarını (1–8) gerçek kanıta çevirir:
    kare sırası → {kare_no, PTS, SHA-256, dosya}. Formdaki {tür, ifade, kare no, PTS, SHA-256, güven}
    şemasının tamamı burada oluşur. 'guven' modelin olay türüne verdiği olasılıktır (degerlendir.py).
    """
    tablo = ornek["kareler"]
    ifadeler = []
    for g in cevap["observations"]:
        ifadeler.append({"tur": "gozlem", "id": g["id"], "ifade": g["text"],
                         "kanit": [{"kare_sirasi": k, "kare_no": tablo[k - 1]["kare_no"],
                                    "pts_sn": tablo[k - 1]["pts_sn"], "sha256": tablo[k - 1]["sha256"],
                                    "dosya": tablo[k - 1]["dosya"]} for k in g["frames"]]})
    ifadeler.append({"tur": "olay_turu", "ifade": cevap["event_type"], "atif": cevap["evidence"],
                     "guven": guven})
    return ifadeler


def oz_sinama(siniflar):
    """Denetleyicinin bilinen doğru/yanlış örneklerle sınanması (KOD_KURALLARI 6)."""
    iyi = '{"observations":[{"id":"O1","frames":[1,2],"text":"A man runs."}],"event_type":"Robbery","evidence":["O1"]}'
    vakalar = [
        (iyi, None),
        ("Sure! " + iyi + " Done.", None),
        ('{"observations":[],"event_type":"Normal","evidence":[]}', None),
        ('{"observations":[],"event_type":"Robbery","evidence":[]}', "atifsiz_olay_turu"),
        (iyi.replace('"Robbery"', '"Theft"'), "gecersiz_sinif"),
        (iyi.replace('"evidence":["O1"]', '"evidence":["O9"]'), "kanit_var_olmayan_gozleme_atif"),
        (iyi.replace("[1,2]", "[0,9]"), "gozlem_kare_atfi_gecersiz"),
        (iyi[:-5], "json_bozuk"),
        ("no json here", "json_yok"),
    ]
    for metin, beklenen in vakalar:
        _, hata = ayristir(metin, siniflar, 8)
        assert hata == beklenen, (metin, hata, beklenen)
    return len(vakalar)
