"""
ADIM 7a — Olay aralığı önerileri + şüpheli işaretleme + inceleme sayfası

Yöntem (yarı otomatik, kararı insan verir):
  Şüpheli: olay cümlesi yok; 60 sn'den uzun videoda %70'ten fazlası seçili; toplam olay < 3 sn;
  UCA zamanı güvenilmez; video > 10 dk; resmî etiketin %30'undan azı kapsanıyor.
  1. Her suç videosunun temizlenmiş UCA cümleleri (Adım 5) sınıfa özgü anahtar kelimelerle
     taranır; suç anını anlatan cümleler "olay cümlesi" olarak önerilir.
  2. Seçilen cümlelerin zaman aralıkları birleştirilir (aralarında <= 2 sn boşluk varsa),
     başa ve sona 1 sn pay eklenir, video süresine kırpılır.
  3. Yöntem, resmî UCF-Crime zaman etiketlerinin bulunduğu 140 videoda ölçülür
     (yalnızca ölçüm; anahtar kelimeler bu etiketlere göre AYARLANMADI).
  4. Şüpheli videolar işaretlenir; şüpheli olmayanlardan tohumlu 50 videoluk rastgele
     örneklem seçilir. İnsan yalnızca bunlara bakar; örneklemden hata oranı ölçülür.
  5. Etkileşimli inceleme sayfası üretilir: her video için cümleler kutucuklu listelenir
     (öneriler işaretli gelir); insan düzeltir ve kararları CSV olarak indirir.

Normal videolarda olay yoktur; aralık üretilmez.

Çıktılar:
  veri/olay_onerileri.json        video başına cümle seçimi, aralıklar, şüphe nedenleri
  veri/olay_inceleme.html         etkileşimli inceleme sayfası
  manifest/olay_yontem_olcumu.json  resmî etiketlere göre ölçüm sonuçları

Çalıştırma:  py kod/adim7_olay_onerileri.py
"""
import csv, html, json, random, re, datetime
from pathlib import Path
import numpy as np

KOK = Path(__file__).resolve().parent.parent
RESMI_ZAMAN = KOK / "resmi_bolme/UCF_Crimes-Train-Test-Split/Temporal_Anomaly_Annotation_for_Testing_Videos.txt"
PAY, BIRLES = 1.0, 2.0
TOHUM, ORNEKLEM = 2026, 50

ANAHTAR = {
    "Abuse": r"\bhit|beat|kick|slap|punch|push|slam|threw|throw|drag|abus|bull(y|ied)|crush|run over|hurt|chok|strangl|knock|pinch|torment",
    "Arrest": r"police|officer|arrest|handcuff|\bcuff|pinned|subdu|detain|chas(e|ed|ing)|restrain|pressed .* (ground|down)|taser|pointed guns?",
    "Arson": r"fire|burn|flame|smoke|ignit|light(ed|s)? |pour|gasoline|lighter",
    "Assault": r"\bhit|beat|kick|punch|slap|push|attack|assault|knock|stab|hurt|struggl|strangl|chok|threw .* (ground|down)|grab",
    "Burglary": r"break|broke|smash|pry|pried|crowbar|climb|steal|stole|\btook|\btake|carr(y|ied)|\bATM|safe\b|crash|rummag|search|forc|tied|drag|unplug|\bentered|got in|open(ed)? the (door|window|gate|cabinet)|push(ed)? the door",
    "Explosion": r"explo|blast|burst|detonat|fire|flame|smoke|bomb",
    "Fighting": r"fight|punch|hit|kick|beat|slap|push|wrestl|attack|struggl|knock",
    "RoadAccidents": r"crash|collid|hit|knock|overturn|run over|rear-end|bump|flip|fell|fall",
    "Robbery": r"rob|gun|pistol|knife|threat|point|grab|snatch|cash|money|loot",
    "Shooting": r"shoot|shot|fir(e|ed|ing) (at|a |two|several|shots)|\bgun|pistol|rifle|weapon|bullet|fell (down|to the ground)|ran away|fled",
    "Shoplifting": r"stuff|hid|conceal|slip|steal|stole|pocket|sleeve|cuff|(put|placed|tucked) .* (bag|cloth|coat|pants|jacket|trousers|skirt|waist|arms)",
    "Stealing": r"steal|stole|\btook|\btake|carr(y|ied)|grab|snatch|pick(ed)? up|drove away|rode away|open(ed)? the (car|door|trunk|fence)|pry|cut the lock|smash|pick(ed)? the lock|remov|got (in|into)|push(ed)? (the|a) (motorcycle|bike|cow)|moving the|hooked",
    "Vandalism": r"smash|break|broke|kick|throw|threw|stone|rock|spray|paint|graffiti|destroy|damag|knock|tear|tore|\bsaw|\bhit|scratch|pour|overturn",
}


def araliklar(cumleler, secili, T):
    s = sorted((c["bas_sn"], c["bit_sn"]) for c in cumleler if c["no"] in secili)
    out = []
    for a, b in s:
        if out and a - out[-1][1] <= BIRLES:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [[round(max(0.0, a - PAY), 2), round(min(T, b + PAY), 2)] for a, b in out]


def maske(ar, T):
    m = np.zeros(int(T * 10) + 1, bool)
    for a, b in ar:
        m[int(a * 10):int(b * 10) + 1] = True
    return m


def resmi_zamanlar():
    g = {}
    for l in open(RESMI_ZAMAN, encoding="utf-8"):
        p = l.split()
        if p and p[1] != "Normal":
            a = [(int(p[2]), int(p[3]))] + ([(int(p[4]), int(p[5]))] if p[4] != "-1" else [])
            g[Path(p[0]).stem] = [[round(s / 30, 2), round(e / 30, 2)] for s, e in a]
    return g


def main():
    uca = json.load(open(KOK / "veri/uca_temiz.json", encoding="utf-8"))
    yollar = {r["video_id"]: r["yol"] for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8"))}
    resmi = resmi_zamanlar()
    sonuc, olcum = {}, []
    for vid, d in sorted(uca.items()):
        if d["sinif"] == "Normal":
            continue
        T = d["gercek_sure"]
        k = re.compile(ANAHTAR[d["sinif"]], re.I)
        secili = sorted(c["no"] for c in d["cumleler"] if k.search(c["cumle"]))
        ar = araliklar(d["cumleler"], set(secili), T)
        kapsam = float(maske(ar, T).mean()) if ar else 0.0
        neden = []
        if not ar:
            neden.append("olay cümlesi bulunamadı")
        if kapsam > 0.7 and T > 60:
            neden.append(f"videonun %{kapsam * 100:.0f}'i seçildi (çok geniş)")
        if ar and sum(b - a for a, b in ar) < 3:
            neden.append("toplam olay süresi 3 sn'den kısa")
        if not d["zaman_guvenilir"]:
            neden.append("UCA zamanları güvenilmez (süre uyuşmuyor)")
        if T > 600:
            neden.append(f"çok uzun video ({T / 60:.0f} dk)")
        rec = None
        if vid in resmi:
            mg, mo = maske(resmi[vid], T), maske(ar, T)
            rec = float((mg & mo).sum() / max(1, mg.sum()))
            kes = float((mg & mo).sum() / mo.sum()) if mo.any() else 0.0
            olcum.append({"video_id": vid, "kapsama": rec, "kesinlik": kes, "secilen_oran": kapsam,
                          "resmi_oran": float(mg.mean())})
            if rec < 0.3:
                neden.append(f"resmî olay anının yalnızca %{rec * 100:.0f}'i kapsanıyor")
        sonuc[vid] = {"sinif": d["sinif"], "sure": T, "yol": yollar[vid], "zaman_guvenilir": d["zaman_guvenilir"],
                      "cumleler": d["cumleler"], "onerilen_cumleler": secili, "onerilen_araliklar": ar,
                      "kapsam": round(kapsam, 3), "resmi_araliklar": resmi.get(vid),
                      "supheli_nedenleri": neden}

    supheli = sorted(v for v, s in sonuc.items() if s["supheli_nedenleri"])
    temiz = sorted(v for v, s in sonuc.items() if not s["supheli_nedenleri"])
    orneklem = sorted(random.Random(TOHUM).sample(temiz, ORNEKLEM))
    for v, s in sonuc.items():
        s["inceleme"] = "supheli" if v in supheli else "orneklem" if v in orneklem else "otomatik"

    json.dump(sonuc, open(KOK / "veri/olay_onerileri.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    oz = {
        "adim": "7a - olay aralığı önerileri",
        "olusturma_zamani": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "pay_sn": PAY, "birlestirme_sn": BIRLES, "tohum": TOHUM, "orneklem": ORNEKLEM,
        "video_sayisi": len(sonuc), "supheli": len(supheli), "orneklem_videolari": orneklem,
        "resmi_etiketle_olcum": {
            "video_sayisi": len(olcum),
            "ortalama_kapsama": round(float(np.mean([o["kapsama"] for o in olcum])), 3),
            "medyan_kapsama": round(float(np.median([o["kapsama"] for o in olcum])), 3),
            "ortalama_kesinlik": round(float(np.mean([o["kesinlik"] for o in olcum])), 3),
            "ortalama_secilen_oran": round(float(np.mean([o["secilen_oran"] for o in olcum])), 3),
            "ortalama_resmi_oran": round(float(np.mean([o["resmi_oran"] for o in olcum])), 3),
            "not": "Anahtar kelimeler bu etiketlere göre ayarlanmadı; yalnızca ölçüm amaçlı.",
        },
    }
    json.dump(oz, open(KOK / "manifest/olay_yontem_olcumu.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    html_yaz([sonuc[v] | {"video_id": v} for v in supheli + orneklem], len(supheli))
    print(f"{len(sonuc)} suç videosu | şüpheli {len(supheli)} | örneklem {len(orneklem)} | "
          f"incelenecek toplam {len(supheli) + len(orneklem)}")
    print("Resmî etiketle ölçüm:", oz["resmi_etiketle_olcum"])
    from collections import Counter
    print("Şüphe nedenleri:", Counter(n.split(" (")[0].split("%")[0] for v in supheli for n in sonuc[v]["supheli_nedenleri"]))


def ceviri_yukle():
    """veri/ceviri/: kaynak_cumleler.json (İngilizce, sıra = id) + parca_*_tr.txt ("id<TAB>Türkçe").
    Çeviri yalnızca okumaya yardımcıdır; kaynak İngilizce UCA metnidir."""
    d = KOK / "veri/ceviri"
    if not (d / "kaynak_cumleler.json").exists():
        return {}
    kaynak = json.load(open(d / "kaynak_cumleler.json", encoding="utf-8"))
    tr = {}
    for f in sorted(d.glob("parca_*_tr.txt")):
        for satir in f.read_text(encoding="utf-8").splitlines():
            if "\t" in satir:
                i, t = satir.split("\t", 1)
                tr[int(i)] = t.strip()
    return {en: tr[i] for i, en in enumerate(kaynak) if i in tr}


def html_yaz(liste, n_supheli):
    CEVIRI = ceviri_yukle()
    kf = KOK / "veri/claude_karar/claude_kararlari.json"
    CK = json.load(open(kf, encoding="utf-8"))["kararlar"] if kf.exists() else {}
    kartlar = []
    for s in liste:
        T = s["sure"]
        ck = CK.get(s["video_id"])
        isaretli = set(ck["secili"]) if ck else set(s["onerilen_cumleler"])
        bar = "".join(f"<i class='o' style='left:{100 * a / T:.2f}%;width:{max(0.4, 100 * (b - a) / T):.2f}%'></i>"
                      for a, b in s["onerilen_araliklar"])
        if s["resmi_araliklar"]:
            bar += "".join(f"<i class='r' style='left:{100 * a / T:.2f}%;width:{max(0.4, 100 * (b - a) / T):.2f}%'></i>"
                           for a, b in s["resmi_araliklar"])
        satir = "".join(
            f"<label><input type='checkbox' data-no='{c['no']}' {'checked' if c['no'] in isaretli else ''}>"
            f"<span class='t'>{c['bas_sn']:.1f}–{c['bit_sn']:.1f} sn</span> {html.escape(c['cumle'])}"
            + (f"<span class='tr'>{html.escape(CEVIRI[c['cumle']])}</span>" if c['cumle'] in CEVIRI else "")
            + "</label>"
            for c in s["cumleler"])
        neden = "; ".join(s["supheli_nedenleri"]) or "rastgele örneklem"
        video_url = (KOK / s["yol"]).as_uri()
        kartlar.append(
            f"<section data-vid='{s['video_id']}' data-tur='{s['inceleme']}'>"
            f"<h3>{s['video_id']} <small>{s['sinif']} · {T:.0f} sn · "
            f"<a href='{video_url}' target='_blank'>videoyu aç</a></small></h3>"
            f"<p class='n'>{'⚠ ' if s['inceleme'] == 'supheli' else '🎲 '}{html.escape(neden)}</p>"
            + (f"<p class='ck'>🤖 Claude: {'SUÇ ANI YOK' if ck['olay_yok'] else 'cümleler ' + ' '.join(map(str, ck['secili']))}"
               f" — {html.escape(ck['not'])}</p>" if ck else "")
            + f"<div class='bar'>{bar}</div>{satir}"
            f"<div class='alt'><label><input type='checkbox' class='olayyok'{' checked' if ck and ck['olay_yok'] else ''}> Bu videoda suç anı yok / anlatılmamış</label>"
            f"<label><input type='checkbox' class='tamam'> İnceledim</label>"
            f"<input class='not' placeholder='not (isteğe bağlı)'></div></section>")
    sayfa = f"""<!DOCTYPE html><html lang="tr"><meta charset="utf-8"><title>Olay aralığı incelemesi</title>
<style>
body{{font:15px/1.45 system-ui,sans-serif;max-width:1000px;margin:0 auto;padding:0 16px 80px;color:#1d1d1f}}
header{{position:sticky;top:0;background:#fff;border-bottom:1px solid #ddd;padding:10px 0;z-index:2}}
section{{border:1px solid #ddd;border-radius:8px;padding:10px 14px;margin:14px 0}}
section.bitti{{border-color:#2e7d32;background:#f4faf4}}
h3{{margin:0 0 4px}} small{{font-weight:400;color:#555}} .n{{margin:2px 0 8px;color:#8a4b00}}
label{{display:block;padding:2px 0;cursor:pointer}} .t{{display:inline-block;width:120px;color:#555;font-variant-numeric:tabular-nums}}
.ck{{margin:2px 0 8px;padding:4px 8px;background:#eef3fb;border-left:3px solid #1565c0;font-size:14px}}
.tr{{display:block;margin-left:144px;color:#0d47a1;font-size:14px}}
.bar{{position:relative;height:14px;background:#eee;border-radius:3px;margin:6px 0 10px}}
.bar i{{position:absolute;top:0;height:7px}} .bar i.o{{background:#c62828}} .bar i.r{{background:#2e7d32;top:7px}}
.alt{{border-top:1px dashed #ccc;margin-top:8px;padding-top:6px;display:flex;gap:18px;flex-wrap:wrap;align-items:center}}
.alt label{{display:inline}} .not{{flex:1;min-width:200px;padding:3px 6px}}
button{{font:inherit;padding:6px 14px;border-radius:6px;border:1px solid #1565c0;background:#1565c0;color:#fff;cursor:pointer}}
</style>
<header><b>Olay aralığı incelemesi</b> — {len(liste)} video ({n_supheli} şüpheli + {len(liste) - n_supheli} rastgele örneklem) ·
<span id="sayac"></span> · <button onclick="indir()">Kararları indir (CSV)</button>
<p style="margin:6px 0 0;font-size:13px;color:#444">Her videoda <b>suç anını anlatan</b> cümleleri işaretli bırak, olmayanların işaretini kaldır.
Çubuk: <span style="color:#c62828">■ önerilen aralık</span> · <span style="color:#2e7d32">■ resmî UCF-Crime etiketi (varsa)</span>.
<span style="color:#0d47a1">Mavi satır</span> = Claude'un Türkçe çevirisi (yalnızca okumaya yardımcı; karar için kaynak İngilizce UCA cümlesidir).
<b>İşaretler Claude'un ön kararıdır</b> (🤖 kutusu): yalnızca metin okunarak verildi, videolar izlenmedi — ⚠ ve “SUÇ ANI YOK” olanlara özellikle bak.
Bitirince “İnceledim”i işaretle. Kararlar bu tarayıcıda otomatik saklanır; en sonda CSV'yi indirip proje klasöründeki <code>veri/</code> içine koy.</p></header>
{''.join(kartlar)}
<script>
const K='olay_inceleme_v2', d=JSON.parse(localStorage.getItem(K)||'{{}}');
document.querySelectorAll('section').forEach(s=>{{const v=s.dataset.vid, x=d[v];
 if(x){{s.querySelectorAll('input[data-no]').forEach(c=>c.checked=x.secili.includes(+c.dataset.no));
  s.querySelector('.olayyok').checked=x.olay_yok; s.querySelector('.tamam').checked=x.tamam; s.querySelector('.not').value=x.not||'';}}
 s.addEventListener('input',()=>kaydet(s)); boya(s);}});
function oku(s){{return {{secili:[...s.querySelectorAll('input[data-no]:checked')].map(c=>+c.dataset.no),
 olay_yok:s.querySelector('.olayyok').checked, tamam:s.querySelector('.tamam').checked, not:s.querySelector('.not').value}}}}
function kaydet(s){{d[s.dataset.vid]=oku(s); localStorage.setItem(K,JSON.stringify(d)); boya(s);}}
function boya(s){{s.classList.toggle('bitti',s.querySelector('.tamam').checked); sayac();}}
function sayac(){{const n=document.querySelectorAll('section.bitti').length;
 document.getElementById('sayac').textContent=n+' / '+document.querySelectorAll('section').length+' incelendi';}}
function indir(){{const r=[['video_id','inceleme_turu','secili_cumleler','olay_yok','incelendi','not']];
 document.querySelectorAll('section').forEach(s=>{{const x=oku(s);
  r.push([s.dataset.vid,s.dataset.tur,x.secili.join(' '),x.olay_yok,x.tamam,'"'+x.not.replace(/"/g,'""')+'"'])}});
 const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob(['\\ufeff'+r.map(x=>x.join(',')).join('\\n')],{{type:'text/csv'}}));
 a.download='olay_kararlari.csv'; a.click();}}
</script></html>"""
    (KOK / "veri/olay_inceleme.html").write_text(sayfa, encoding="utf-8")


if __name__ == "__main__":
    main()
