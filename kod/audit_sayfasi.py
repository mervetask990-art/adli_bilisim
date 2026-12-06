# -*- coding: utf-8 -*-
"""
130 KLİP KONTROL SAYFASI (YAPILACAKLAR C6).

Kural tabanlı olay klipleri (olay_kayitlari.py) gerçekten olayı gösteriyor mu? Bunu ölçmek için
audit_sample.csv'deki 130 klip (13 sınıf × 10) bir insan tarafından kontrol edilir.

Bu betik tek bir HTML sayfası üretir: olay_klipleri/audit_kontrol.html
  * Her klip için: orijinal videonun olay aralığı (oynatıcı #t=baş,bit ile tam aralıkta durur),
    aralıktan 6 kanıt karesi (PTS ile), klibi seçtiren UCA cümlesi (İngilizce + varsa Türkçe çeviri).
  * Kararlar: 1 Doğru / 2 Kısmen / 3 Yanlış / 4 Anlaşılmıyor + not. Tarayıcıda otomatik saklanır
    (localStorage), "CSV indir" ile dışa aktarılır.
  * Sayfa YEREL çalışır, internete hiçbir şey göndermez (videolar lisans gereği paylaşılmaz).
Sonuçları işlemek için: python kod/audit_sonuc.py <indirilen csv>

Kullanım:
  python kod/audit_sayfasi.py          # sayfayı üret
  python kod/audit_sayfasi.py --ac     # sayfayı üret + yerel sunucuda aç (ÖNERİLEN: video klip anına atlar)
  python kod/audit_sayfasi.py --ornek olay_klipleri/duzeltmeler/Shoplifting_v2_audit.csv --ac   # düzeltme kontrolü
Sunucu yalnız 127.0.0.1'de (bu bilgisayar) çalışır; dışarıdan erişilemez. Kapatmak için Ctrl+C.
"""
import csv
import html
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "olay_klipleri" / "audit_kontrol.html"
KARE_SAYISI = 6


def ceviri_sozlugu():
    """veri/ceviri/parca_XX_{en,tr}.txt → İngilizce cümle → Türkçe çeviri."""
    sozluk = {}
    for en in sorted((KOK / "veri/ceviri").glob("parca_*_en.txt")):
        tr = en.with_name(en.name.replace("_en", "_tr"))
        if not tr.exists():
            continue
        def oku(p):
            d = {}
            for s in open(p, encoding="utf-8"):
                if "\t" in s:
                    i, metin = s.rstrip("\n").split("\t", 1)
                    d[i] = metin.strip()
            return d
        e, t = oku(en), oku(tr)
        for i, metin in e.items():
            if i in t:
                sozluk[metin] = t[i]
    return sozluk


def main(ornek_yolu=KOK / "olay_klipleri/audit_sample.csv", cikti=CIKTI):
    ornek = list(csv.DictReader(open(ornek_yolu, encoding="utf-8-sig")))
    zincir = {json.loads(s)["kayit_id"]: json.loads(s) for s in open(KOK / "olay_klipleri/manifest_chain.jsonl", encoding="utf-8") if s.strip()}
    # sınıf düzeltmelerinin kayıtları da (kod/klip_duzeltme.py) aynı sayfada kontrol edilebilir
    for p in sorted((KOK / "olay_klipleri/duzeltmeler").glob("*_v*.jsonl")):
        for s in open(p, encoding="utf-8"):
            if s.strip():
                z = json.loads(s)
                zincir[z["kayit_id"]] = z
    videolar = {r["video_id"]: r for r in csv.DictReader(open(KOK / "manifest/videolar.csv", encoding="utf-8-sig"))}
    havuz = defaultdict(list)
    for s in csv.DictReader(open(KOK / "manifest/kareler.csv", encoding="utf-8-sig")):
        havuz[s["video_id"]].append((float(s["pts_sn"]), s["dosya"]))
    ceviri = ceviri_sozlugu()

    kartlar = []
    for r in ornek:
        z = zincir[r["kayit_id"]]
        vid = Path(z["orijinal_video"]).stem
        bas, bit = z["baslangic_sn"], z["bitis_sn"]
        # aralıktaki kanıt kareleri, eşit aralıkla 6 tane
        kr = sorted(x for x in havuz[vid] if bas <= x[0] <= bit)
        if len(kr) > KARE_SAYISI:
            kr = [kr[round(i * (len(kr) - 1) / (KARE_SAYISI - 1))] for i in range(KARE_SAYISI)]
        cumleler = [{"zaman": c.get("zaman"), "en": c["cumle"], "tr": ceviri.get(c["cumle"].strip())}
                    for c in z["tetikleyen_cumleler"]]
        kartlar.append({"id": r["kayit_id"], "sinif": r["sinif"], "duzey": r["eslesme_duzeyi"], "video_id": vid,
                        "bas": bas, "bit": bit, "video": "../" + z["orijinal_video"],
                        "codec": videolar[vid]["codec"], "kareler": [{"t": t, "src": "../" + d} for t, d in kr],
                        "cumleler": cumleler})

    veri = json.dumps(kartlar, ensure_ascii=False)
    # her örneklemin kararları tarayıcıda ayrı anahtarla saklanır (130'luk kontrol karışmasın)
    anahtar = "audit_kontrol_v1" if Path(ornek_yolu).name == "audit_sample.csv" else "audit_" + Path(ornek_yolu).stem
    sayfa = (SABLON.replace("__VERI__", veri).replace('"audit_kontrol_v1"', json.dumps(anahtar))
             .replace("13 sınıf × 10 klip", f"{len(kartlar)} klip").replace("130 klip", f"{len(kartlar)} klip")
             .replace('"audit_kararlar.csv"', json.dumps(f"{anahtar}_kararlar.csv")))
    cikti.write_text(sayfa, encoding="utf-8")
    cevrili = sum(all(c["tr"] for c in k["cumleler"]) for k in kartlar)
    print(f"Yazıldı: {cikti.relative_to(KOK)}  ({len(kartlar)} klip; Türkçe çevirisi olan {cevrili})")


def sunucu_ac(port=8765, sayfa="audit_kontrol.html"):
    """Proje klasörünü 127.0.0.1'de sunar. Python'un hazır sunucusu 'Range' isteğini desteklemez;
    tarayıcı videoda ileri atlayamaz (klip 0. saniyeden başlar). Bu küçük ek, Range desteği verir."""
    import functools, os, re, webbrowser
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Isleyici(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass                                            # konsolu doldurmasın

        def send_head(self):
            self._kalan = None                              # her istekte sıfırla
            aralik = self.headers.get("Range")
            yol = self.translate_path(self.path)
            if not aralik or not os.path.isfile(yol):
                return super().send_head()
            m = re.match(r"bytes=(\d*)-(\d*)", aralik)
            boy = os.path.getsize(yol)
            bas = int(m.group(1)) if m and m.group(1) else 0
            bit = min(int(m.group(2)), boy - 1) if m and m.group(2) else boy - 1
            if bas >= boy:
                self.send_error(416); return None
            f = open(yol, "rb"); f.seek(bas)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(yol))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {bas}-{bit}/{boy}")
            self.send_header("Content-Length", str(bit - bas + 1))
            self.end_headers()
            self._kalan = bit - bas + 1
            return f

        def copyfile(self, kaynak, hedef):
            kalan = getattr(self, "_kalan", None)
            if kalan is None:
                return super().copyfile(kaynak, hedef)
            while kalan > 0:
                parca = kaynak.read(min(1 << 16, kalan))
                if not parca:
                    break
                try:
                    hedef.write(parca)
                except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                    break                                   # tarayıcı isteği yarıda bıraktı (normal)
                kalan -= len(parca)

    sunucu = ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Isleyici, directory=str(KOK)))
    adres = f"http://127.0.0.1:{port}/olay_klipleri/{sayfa}"
    print(f"Açık: {adres}\n(Kapatmak için bu pencerede Ctrl+C. Kararlar tarayıcıda saklanır; aynı adresle devam edilir.)")
    webbrowser.open(adres)
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        print("Sunucu kapatıldı.")


SABLON = r"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<title>Klip kontrolü — 130 klip</title>
<style>
  :root { --zemin:#f6f7f9; --kart:#fff; --cizgi:#d9dde3; --yazi:#1d2433; --soluk:#5b6577;
          --dogru:#15803d; --kismen:#b45309; --yanlis:#b91c1c; --belirsiz:#4b5563; --vurgu:#1d4ed8; }
  * { box-sizing:border-box; }
  body { margin:0; font:15px/1.5 "Segoe UI", system-ui, sans-serif; color:var(--yazi); background:var(--zemin); }
  header { position:sticky; top:0; z-index:5; background:#fff; border-bottom:1px solid var(--cizgi); padding:12px 24px; }
  header h1 { font-size:18px; margin:0 0 6px; }
  .ust { display:flex; gap:16px; align-items:center; flex-wrap:wrap; }
  .ilerleme { flex:1; min-width:220px; height:10px; background:#e5e7eb; border-radius:5px; overflow:hidden; }
  .ilerleme div { height:100%; background:var(--vurgu); width:0; transition:width .2s; }
  button, select { font:inherit; padding:6px 12px; border:1px solid var(--cizgi); border-radius:6px; background:#fff; cursor:pointer; }
  button.ana { background:var(--vurgu); color:#fff; border-color:var(--vurgu); }
  details.yonerge { max-width:1100px; margin:16px auto 0; background:#eef2ff; border:1px solid #c7d2fe; border-radius:8px; padding:10px 16px; }
  main { max-width:1100px; margin:0 auto; padding:16px 24px 80px; }
  .kart { background:var(--kart); border:1px solid var(--cizgi); border-radius:10px; padding:16px; margin:16px 0; scroll-margin-top:110px; }
  .kart.secili { outline:3px solid var(--vurgu); }
  .kart h2 { font-size:16px; margin:0 0 8px; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
  .etiket { font-size:13px; padding:2px 8px; border-radius:10px; background:#eef2ff; color:#3730a3; }
  .soluk { color:var(--soluk); font-size:13px; font-weight:normal; }
  .ikili { display:grid; grid-template-columns: 340px 1fr; gap:16px; }
  video { width:340px; background:#000; border-radius:6px; }
  .kareler { display:grid; grid-template-columns:repeat(6,1fr); gap:6px; margin-top:10px; }
  .kareler figure { margin:0; } .kareler img { width:100%; border-radius:4px; display:block; cursor:zoom-in; }
  .kareler figcaption { font-size:11px; color:var(--soluk); text-align:center; }
  .cumle { margin:0 0 8px; } .cumle .en { color:var(--soluk); font-size:13px; }
  .kararlar { display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; }
  .kararlar button[data-k="dogru"].on { background:var(--dogru); color:#fff; border-color:var(--dogru); }
  .kararlar button[data-k="kismen"].on { background:var(--kismen); color:#fff; border-color:var(--kismen); }
  .kararlar button[data-k="yanlis"].on { background:var(--yanlis); color:#fff; border-color:var(--yanlis); }
  .kararlar button[data-k="belirsiz"].on { background:var(--belirsiz); color:#fff; border-color:var(--belirsiz); }
  input.not { flex:1; min-width:200px; font:inherit; padding:6px 10px; border:1px solid var(--cizgi); border-radius:6px; }
  .uyari { font-size:12px; color:var(--kismen); }
  #buyuk { position:fixed; inset:0; background:rgba(0,0,0,.85); display:none; align-items:center; justify-content:center; z-index:10; }
  #buyuk img { max-width:90vw; max-height:90vh; image-rendering:pixelated; }
  kbd { border:1px solid var(--cizgi); border-bottom-width:2px; border-radius:4px; padding:0 5px; font-size:12px; background:#fff; }
</style></head>
<body>
<header>
  <h1>Olay klibi kontrolü — 13 sınıf × 10 klip</h1>
  <div class="ust">
    <span id="sayac">0 / 130</span>
    <div class="ilerleme"><div id="cubuk"></div></div>
    <select id="filtre"><option value="">Bütün sınıflar</option></select>
    <label><input type="checkbox" id="yalnizBos"> Yalnız kararsızlar</label>
    <button class="ana" id="indir">CSV indir</button>
  </div>
</header>
<details class="yonerge" open>
  <summary><b>Nasıl kontrol edilir?</b> (okuduktan sonra kapatabilirsin)</summary>
  <p>Her kart, metindeki kelime kurallarıyla otomatik kesilmiş bir <b>olay klibidir</b>. Soru şu:
  <b>Bu klip, etiketteki suçun olay anını gösteriyor mu?</b> Videoyu oynat (klip aralığında başlar ve durur) ya da karelere bak.
  Cümle yalnızca klibin neden seçildiğini gösterir; asıl karar görüntüye göre verilir.</p>
  <ul>
    <li><kbd>1</kbd> <b>Doğru</b>: olay (örn. Robbery'de soygun anı) klipte açıkça görünüyor.</li>
    <li><kbd>2</kbd> <b>Kısmen</b>: olayın yalnız başı/sonu var ya da klip olayı ıskalıyor ama yakın.</li>
    <li><kbd>3</kbd> <b>Yanlış</b>: klipte bu suçun olayı yok (olay öncesi boş sahne, başka bir an...).</li>
    <li><kbd>4</kbd> <b>Anlaşılmıyor</b>: görüntü çok karanlık/bozuk, karar verilemiyor.</li>
  </ul>
  <p><kbd>↓</kbd>/<kbd>↑</kbd> sonraki/önceki klip, <kbd>Boşluk</kbd> videoyu oynat. Kararlar bu tarayıcıda otomatik saklanır;
  bitince <b>CSV indir</b>'e bas ve dosyayı proje klasörüne koy. Kareye tıklarsan büyür.</p>
</details>
<main id="liste"></main>
<div id="buyuk"><img alt=""></div>
<script>
const KARTLAR = __VERI__;
const ANAHTAR = "audit_kontrol_v1";
// Tarayıcı depolaması kapalıysa (bazı önizlemeler) sayfa yine çalışır; kararlar yalnız bellekte tutulur.
let DEPO = null;
try { DEPO = window.localStorage; DEPO.getItem(ANAHTAR); } catch (e) { DEPO = null; }
const kararlar = DEPO ? JSON.parse(DEPO.getItem(ANAHTAR) || "{}") : {};
const ADLAR = {dogru:"✔ Doğru", kismen:"◐ Kısmen", yanlis:"✘ Yanlış", belirsiz:"? Anlaşılmıyor"};
const SIRA = ["dogru","kismen","yanlis","belirsiz"];
const kac = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let secili = 0;

function kaydet(){ if (DEPO) DEPO.setItem(ANAHTAR, JSON.stringify(kararlar)); sayaci(); }
function sayaci(){
  const n = KARTLAR.filter(k => kararlar[k.id] && kararlar[k.id].k).length;
  document.getElementById("sayac").textContent = n + " / " + KARTLAR.length + " karar";
  document.getElementById("cubuk").style.width = (100*n/KARTLAR.length) + "%";
}
function ciz(){
  const f = document.getElementById("filtre").value, bos = document.getElementById("yalnizBos").checked;
  const L = document.getElementById("liste"); L.innerHTML = "";
  KARTLAR.forEach((k, i) => {
    if (f && k.sinif !== f) return;
    if (bos && kararlar[k.id] && kararlar[k.id].k) return;
    const d = kararlar[k.id] || {};
    const el = document.createElement("section");
    el.className = "kart"; el.id = "k" + i; el.dataset.i = i;
    const vidUyari = k.codec.toLowerCase() !== "h264" ? '<div class="uyari">Bu videonun biçimi (' + kac(k.codec) + ') tarayıcıda oynamayabilir; karelere bak.</div>' : "";
    el.innerHTML = `
      <h2><span class="etiket">${kac(k.sinif)}</span> ${kac(k.video_id)}
        <span class="soluk">${k.bas.toFixed(1)}–${k.bit.toFixed(1)} sn · ${(k.bit-k.bas).toFixed(1)} sn · ${kac(k.id)} · kural düzeyi ${kac(k.duzey)}</span></h2>
      <div class="ikili">
        <div><video controls preload="none" src="${kac(k.video)}#t=${k.bas},${k.bit}"></video>${vidUyari}</div>
        <div>${k.cumleler.map(c => `<p class="cumle">${c.tr ? kac(c.tr) + "<br>" : ""}<span class="en">${kac(c.en)}</span></p>`).join("")}</div>
      </div>
      <div class="kareler">${k.kareler.map(x => `<figure><img loading="lazy" src="${kac(x.src)}" alt=""><figcaption>${x.t.toFixed(1)} sn</figcaption></figure>`).join("")}</div>
      <div class="kararlar">
        ${SIRA.map((s, j) => `<button data-k="${s}" class="${d.k===s?"on":""}">${j+1} ${ADLAR[s]}</button>`).join("")}
        <input class="not" placeholder="Not (isteğe bağlı)" value="${kac(d.not||"")}">
      </div>`;
    el.querySelectorAll(".kararlar button").forEach(b => b.onclick = () => { karar(i, b.dataset.k); });
    el.querySelector("input.not").oninput = e => { kararlar[k.id] = {...(kararlar[k.id]||{}), not:e.target.value}; kaydet(); };
    el.querySelectorAll("img").forEach(im => im.onclick = () => { const b = document.getElementById("buyuk"); b.querySelector("img").src = im.src; b.style.display = "flex"; });
    // video her oynatılışta klip aralığının başından başlar (aralık bittiyse yeniden başa sarar)
    const v = el.querySelector("video");
    v.onplay = () => { if (v.currentTime < k.bas - 0.5 || v.currentTime >= k.bit - 0.05) v.currentTime = k.bas; };
    el.onclick = () => sec(i, false);
    L.appendChild(el);
  });
  sec(secili, false);
}
function karar(i, k){
  const id = KARTLAR[i].id;
  kararlar[id] = {...(kararlar[id]||{}), k, zaman:new Date().toISOString()};
  kaydet();
  const el = document.getElementById("k" + i);
  if (el) el.querySelectorAll(".kararlar button").forEach(b => b.classList.toggle("on", b.dataset.k === k));
  sonraki(1);
}
function gorunenler(){ return [...document.querySelectorAll(".kart")].map(e => +e.dataset.i); }
function sec(i, kaydir=true){
  document.querySelectorAll(".kart.secili").forEach(e => e.classList.remove("secili"));
  const el = document.getElementById("k" + i); if (!el) return;
  secili = i; el.classList.add("secili"); if (kaydir) el.scrollIntoView({behavior:"smooth", block:"start"});
}
function sonraki(yon){
  const g = gorunenler(); const p = g.indexOf(secili);
  const y = g[Math.min(g.length-1, Math.max(0, p + yon))]; if (y !== undefined) sec(y);
}
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  if (["1","2","3","4"].includes(e.key)) { karar(secili, SIRA[+e.key-1]); e.preventDefault(); }
  else if (e.key === "ArrowDown") { sonraki(1); e.preventDefault(); }
  else if (e.key === "ArrowUp") { sonraki(-1); e.preventDefault(); }
  else if (e.key === " ") { const v = document.querySelector("#k" + secili + " video"); if (v) { v.paused ? v.play() : v.pause(); } e.preventDefault(); }
  else if (e.key === "Escape") document.getElementById("buyuk").style.display = "none";
});
document.getElementById("buyuk").onclick = () => document.getElementById("buyuk").style.display = "none";
document.getElementById("filtre").onchange = ciz;
document.getElementById("yalnizBos").onchange = ciz;
[...new Set(KARTLAR.map(k => k.sinif))].forEach(s => { const o = document.createElement("option"); o.value = o.textContent = s; document.getElementById("filtre").appendChild(o); });
document.getElementById("indir").onclick = () => {
  const satir = [["kayit_id","sinif","video_id","baslangic_sn","bitis_sn","karar","not","zaman"]];
  KARTLAR.forEach(k => { const d = kararlar[k.id] || {}; satir.push([k.id, k.sinif, k.video_id, k.bas, k.bit, d.k||"", d.not||"", d.zaman||""]); });
  const csv = "﻿" + satir.map(r => r.map(x => '"' + String(x).replace(/"/g,'""') + '"').join(",")).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], {type:"text/csv"})); a.download = "audit_kararlar.csv"; a.click();
};
if (!DEPO) document.getElementById("sayac").insertAdjacentHTML("afterend",
  '<b style="color:#b91c1c">Bu tarayıcı kararları saklayamıyor: bitirmeden sayfayı kapatma, sonunda CSV indir.</b>');
ciz(); sayaci();
</script>
</body></html>
"""

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--ornek", help="başka bir örneklem CSV'si (ör. olay_klipleri/duzeltmeler/Shoplifting_v2_audit.csv)")
    ap.add_argument("--ac", action="store_true", help="yerel sunucuyu başlat ve sayfayı aç")
    a = ap.parse_args()
    if a.ornek:
        yol = Path(a.ornek).resolve()
        hedef = KOK / "olay_klipleri" / f"audit_kontrol_{yol.stem}.html"
        main(yol, hedef)
    else:
        hedef = CIKTI
        main()
    if a.ac:
        sunucu_ac(sayfa=hedef.name)
