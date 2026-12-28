# -*- coding: utf-8 -*-
"""
RAPOR ÜRETİCİ — sınıflandırıcının ÖLÇÜLMÜŞ çıktısından Türkçe adli rapor üretir (şablon + kural; dil modeli YOK).

Neden şablon? Raporda yazan her cümle bir sayıya ya da kanıt karesine dayanır; dil modeli gibi olmayan bir olayı
"uyduramaz", aynı video her seferinde aynı raporu verir (tekrarlanabilirlik).

Girdi : Analizci.analiz() sözlüğü + video bilgisi + (varsa) test sonucu.
Çıktı : rapor_html(...) → arayüzde gösterilen HTML ; rapor_pdf(...) → indirilebilir PDF.
"""
import base64
import datetime
import hashlib
import io
import json
import os
import platform
import time

import numpy as np

import adli_cekirdek as C

BASLIK = "ADLİ BİLİŞİM · VİDEO OLAY SINIFLANDIRMA RAPORU"
ALT_BASLIK = "Güvenlik kamerası görüntülerinde suç türü sınıflandırma ve kanıta dayalı raporlama"
MANIFEST_NOT = "SHA-256, incelenen karenin PNG olarak kaydedilmiş hâlinin özetidir. Kareler zaman sırasındadır."
UZMAN = [("Uzman görüşü", "Model sonucuna katılıyorum (  )     Katılmıyorum (  )     Karar verilemedi (  )"),
         ("Açıklama", ""), ("Ad soyad", ""), ("Tarih / imza", "")]
UYARI = "Bu rapor bir karar destek çıktısıdır; adli bilirkişi incelemesinin yerine geçmez."


def yuzde(p, n=0):
    return f"%{100 * p:.{n}f}".replace(".", ",")


def sayi(x, n=2):
    return f"{x:.{n}f}".replace(".", ",")


def yerel_zaman(metin):
    """Colab saati UTC'dir. Makine saatiyle yazılmış zamanı Türkiye saatine çevirir ve saat dilimini yazar."""
    try:
        t = datetime.datetime.strptime(metin, "%Y-%m-%d %H:%M:%S").astimezone(datetime.timezone(datetime.timedelta(hours=3)))
        return t.strftime("%d.%m.%Y %H:%M:%S") + " (Türkiye saati, UTC+3)"
    except (TypeError, ValueError):
        return metin or "-"


def rapor_no(video, zaman):
    """Video özeti, model kimliği ve analiz zamanından türetilir; aynı girdiyle aynı numara çıkar."""
    ham = "|".join(str(video.get(k, "-")) for k in ("ad", "sha256", "model_kimligi")) + "|" + str(zaman)
    return "AVR-" + hashlib.sha256(ham.encode("utf-8")).hexdigest()[:12].upper()


def test_referansi_oku(yol):
    try:
        return json.load(open(yol, encoding="utf-8"))
    except Exception:
        return None


def rapor_icerigi(analiz, video, test_ref=None, en_cok_kare=3):
    """Tüm cümleleri ve tabloları üretir (biçimden bağımsız)."""
    sirali = analiz["sirali"]
    (s1, p1), (s2, p2), (s3, p3) = sirali[0], sirali[1], sirali[2]
    esik = analiz["esik"]
    dikkat = np.array(analiz["dikkat"])
    kare_sirasi = list(np.argsort(-dikkat)[:en_cok_kare])
    ozet, ek = [], []

    if analiz["emin_degil"]:
        karar, sonuc = "BELİRSİZ", "Emin değilim (uzman incelemesi gerekli)"
        ozet.append(f"Model bu video için yeterince güvenilir bir sınıf kararı VEREMEMİŞTİR. En olası üç sınıf: "
                    f"{C.TR[s1]} ({yuzde(p1)}), {C.TR[s2]} ({yuzde(p2)}), {C.TR[s3]} ({yuzde(p3)}).")
        ozet.append(f"En yüksek olasılık ({yuzde(p1)}), önceden (doğrulama kümesinden) belirlenen '{yuzde(esik)}' güven eşiğinin altında kaldığı "
                    f"için sonuç \"Emin değilim\" olarak raporlanmıştır; görüntünün insan tarafından incelenmesi gerekir.")
    elif s1 == "Normal":
        karar, sonuc = "OLAĞAN", "Olağan görüntü (belirgin suç olayı saptanmadı)"
        ozet.append(f"Model, videoda belirgin bir suç olayı saptamamıştır (Normal sınıfı olasılığı {yuzde(p1, 1)}).")
        cumle = f"13 olay sınıfının toplam olasılığı (alarm skoru) {yuzde(analiz['alarm_skoru'], 1)} olarak hesaplanmıştır."
        if analiz["alarm_skoru"] >= 0.5:
            cumle += (" Normal, tek başına en olası sınıftır; ancak olay sınıflarının toplamı %50'yi aştığı için bu sonuç "
                      "olay bulunmadığını kesin olarak göstermez ve görüntünün uzman tarafından incelenmesi önerilir.")
        ozet.append(cumle)
    else:
        karar, sonuc = "SUÇ OLAYI", f"Olası olay: {C.TR[s1]}"
        ozet.append(f"Model, videoyu \"{C.TR[s1]}\" ({s1}) olayı olarak sınıflandırmıştır (olasılık {yuzde(p1, 1)}; "
                    f"güven eşiği {yuzde(esik)} aşılmıştır).")
        ozet.append(f"13 olay sınıfının toplam olasılığı (alarm skoru) {yuzde(analiz['alarm_skoru'], 1)} olarak hesaplanmıştır.")

    fark = p1 - p2
    if fark < 0.15 and not (analiz["emin_degil"]):
        ek.append(f"İkinci olasılık \"{C.TR[s2]}\" ({yuzde(p2)}) ile aradaki fark yalnız {sayi(100 * fark, 1)} puandır; "
                  f"model bu iki olay türü arasında kararsızdır.")
    g1, g2 = C.sinif_grubu(s1), C.sinif_grubu(s2)
    if g1 == g2 and g1 in C.GRUP_TR:
        ek.append(f"\"{C.TR[s1]}\" ve \"{C.TR[s2]}\" aynı olay grubunda ({C.GRUP_TR[g1]}) yer alır; bu tür benzer olaylar "
                  f"birbiriyle karışabilir. Alt tür kararı özellikle dikkatle ele alınmalıdır.")
    ek.append(f"{analiz['model_sayisi']} ayrı eğitilmiş modelden {int(round(analiz['model_oy_orani'] * analiz['model_sayisi']))} tanesi "
              f"({yuzde(analiz['model_oy_orani'])}) aynı sınıfı seçmiştir.")

    sinif_f1 = None
    if test_ref and not test_ref.get("sahte"):
        f1s = test_ref["sinif_f1"][C.S2I[s1]]
        sinif_f1 = f1s
        m = test_ref["ozet"]["makro_f1"]
        cumle = (f"Başarı bilgisi (ayrılmış test kümesi, 4 kat ortalaması): \"{C.TR[s1]}\" sınıfı için F1 = {sayi(f1s)}; "
                 f"genel makro-F1 = {sayi(m[0], 3)} ± {sayi(m[1], 3)}.")
        if f1s < 0.40:
            cumle += " Bu sınıfta modelin başarısı düşüktür; tahmin yalnızca yönlendirici olarak kullanılmalıdır."
        ek.append(cumle)
    elif analiz.get("sahte"):
        ek.append("DEMO MODU: gerçek model/öznitelik kullanılmamıştır; bu çıktı anlamsızdır.")

    kanit = []
    for r, i in enumerate(kare_sirasi, 1):
        kb = analiz["kareler"][i]
        kanit.append({"sira": r, "kare_indeksi": int(i) + 1, "kare_no": kb["kare_no"], "pts_sn": kb["pts_sn"],
                      "dikkat": float(dikkat[i]), "sha256": kb["sha256"]})
    kanit_cumle = ("Modelin dikkat ağırlığı en yüksek kareler: " +
                   "; ".join(f"{k['sira']}) {sayi(k['pts_sn'], 1)}. sn (kare {k['kare_no']}, ağırlık {yuzde(k['dikkat'])})" for k in kanit) + ".")

    manifest = [(i + 1, k["kare_no"], sayi(k["pts_sn"], 2), k["sha256"]) for i, k in enumerate(analiz["kareler"])]
    tablo = [(C.TR[s], s, p) for s, p in sirali[:5]]
    sinirlar = [
        UYARI,
        "Yalnızca videonun tamamından eşit aralıklı seçilen 8 kare incelenir; kısa süreli olaylar bu karelerde yer almayabilir.",
        "Model UCF-Crime veri kümesindeki 14 sınıfla (13 suç türü + Normal) eğitilmiştir; farklı kamera, ışık ve sahnelerde başarı düşebilir.",
        "Dikkat ağırlıkları, modelin hangi kareye baktığını gösterir; olayın o karede gerçekleştiğinin kanıtı değildir.",
        "Olasılıklar doğrulama kümesinde sıcaklık ölçekleme ile kalibre edilmiştir; kesin gerçekleşme olasılığı olarak yorumlanmamalıdır.",
        "Sistem kişi tanıma veya kimlik belirleme yapmaz.",
        "İncelenen video modelin eğitiminde kullanılmışsa olasılıklar olduğundan yüksek çıkabilir.",
    ]
    if test_ref and not test_ref.get("sahte"):
        sinirlar.append(f"Genel test başarısı orta düzeydedir (makro-F1 {sayi(test_ref['ozet']['makro_f1'][0], 3)}); "
                        f"tek bir tahmin hukuki delil olarak kullanılmamalıdır.")
    zaman = video.get("zaman") or time.strftime("%Y-%m-%d %H:%M:%S")
    kunye = [
        ("Rapor no", rapor_no(video, zaman)),
        ("Video", video.get("ad", "-")), ("Kaynak", video.get("kaynak", "yüklenen video")),
        ("Video SHA-256", video.get("sha256", "-")),
        ("Süre / kare hızı", f"{sayi(video['sure_sn'], 1)} sn / {sayi(video['fps'], 1)} kare/sn" if video.get("sure_sn") else "-"),
        ("İncelenen kare sayısı", f"{len(analiz['kareler'])} (eşit aralıklı, videonun tamamından)"),
        ("Model", f"CLIP ViT-B/16 + ViT-L/14 → BiLSTM + dikkat; {analiz['model_sayisi']} modelli topluluk"),
        ("Model kimliği", analiz_model_kimligi(analiz, video)),
        ("Kalibrasyon / eşik", f"T = {sayi(video.get('T', float('nan')))} / eşik = {yuzde(esik)}" if video.get("T") else f"eşik = {yuzde(esik)}"),
        ("Analiz zamanı", yerel_zaman(zaman)),
        ("Yazılım", f"Python {platform.python_version()}"),
    ]
    return {"karar": karar, "sonuc": sonuc, "manifest": manifest, "rapor_no": rapor_no(video, zaman), "ozet": ozet, "ek": ek, "kanit": kanit, "kanit_cumle": kanit_cumle, "tablo": tablo,
            "sinirlar": sinirlar, "kunye": kunye, "sinif_f1": sinif_f1, "kare_sirasi": [int(i) for i in kare_sirasi]}


def analiz_model_kimligi(analiz, video):
    return video.get("model_kimligi", "-")


# ----------------------------------------------------------------------------------------- HTML
CSS = """
<style>
.rpr{font-family:Inter,system-ui,Segoe UI,Roboto,sans-serif;color:#0f172a;background:#fff;border:1px solid #e2e8f0;border-radius:16px;
 padding:26px 30px;line-height:1.55;box-shadow:0 1px 3px rgba(15,23,42,.06)}
.rpr h1{font-size:15px;letter-spacing:.08em;margin:0;color:#1e3a8a}.rpr .alt{font-size:12.5px;color:#64748b;margin:2px 0 14px}
.rpr h2{font-size:14px;margin:20px 0 8px;color:#1e293b;border-left:4px solid #6366f1;padding-left:9px}
.rpr p{margin:6px 0;font-size:14px}.rpr table{border-collapse:collapse!important;width:100%;font-size:13px;border:none!important;margin:0!important}
.rpr td,.rpr th{border:none!important;border-bottom:1px solid #e2e8f0!important;padding:6px 8px!important;text-align:left;vertical-align:top;background:transparent}
.rpr th{color:#475569;font-weight:600;background:#f8fafc!important}.rpr tr{background:transparent!important}.rpr .mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11.5px;word-break:break-all;color:#334155}
.rpr .rozet{display:inline-block;padding:3px 12px;border-radius:999px;font-weight:700;font-size:12.5px;letter-spacing:.04em}
.rpr .SUC{background:#fee2e2;color:#991b1b}.rpr .OLAGAN{background:#dcfce7;color:#166534}.rpr .BELIRSIZ{background:#fef3c7;color:#92400e}
.rpr .kareler{display:flex;gap:12px;flex-wrap:wrap;margin:8px 0}.rpr .kare{width:31%;min-width:170px}
.rpr .kare img{width:100%;border-radius:10px;border:1px solid #e2e8f0}.rpr .kare div{font-size:12px;color:#475569;margin-top:3px}
.rpr .cubuk{height:8px;border-radius:99px;background:#e2e8f0;overflow:hidden}.rpr .cubuk i{display:block;height:100%;background:linear-gradient(90deg,#6366f1,#8b5cf6)}
.rpr ul{margin:6px 0 0 18px;padding:0;font-size:13px;color:#334155}.rpr .uyari{background:#eef2ff;border:1px solid #c7d2fe;border-radius:10px;padding:9px 12px;font-size:12.5px;color:#3730a3;margin-top:14px}
</style>
"""


def _png_data_uri(rgb, genislik=360):
    from PIL import Image
    im = Image.fromarray(np.asarray(rgb, np.uint8))
    h = int(im.height * genislik / im.width)
    im = im.resize((genislik, h))
    b = io.BytesIO(); im.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def rapor_html(analiz, video, rgb_kareler, test_ref=None, css=True):
    r = rapor_icerigi(analiz, video, test_ref)
    sinif = {"SUÇ OLAYI": "SUC", "OLAĞAN": "OLAGAN", "BELİRSİZ": "BELIRSIZ"}[r["karar"]]
    h = [CSS if css else "", '<div class="rpr">', f"<h1>{BASLIK}</h1>", f'<div class="alt">{ALT_BASLIK}</div>',
         f'<span class="rozet {sinif}">Model sonucu · {r["sonuc"]}</span>']
    h.append("<h2>1. Sonuç</h2>" + "".join(f"<p>{c}</p>" for c in r["ozet"]))
    if r["ek"]:
        h.append("<h2>2. Değerlendirme</h2>" + "".join(f"<p>{c}</p>" for c in r["ek"]))
    h.append("<h2>3. Sınıf olasılıkları</h2><table><tr><th>Olay türü</th><th>Sınıf</th><th style='width:38%'>Olasılık</th></tr>" +
             "".join(f"<tr><td>{t}</td><td class='mono'>{s}</td><td><div class='cubuk'><i style='width:{100 * p:.1f}%'></i></div>{yuzde(p, 1)}</td></tr>"
                     for t, s, p in r["tablo"]) + "</table>")
    h.append(f"<h2>4. Kanıt kareleri</h2><p>{r['kanit_cumle']}</p><div class='kareler'>")
    for k in r["kanit"]:
        h.append(f"<div class='kare'><img src='{_png_data_uri(rgb_kareler[k['kare_indeksi'] - 1])}'/>"
                 f"<div><b>{k['sira']}.</b> t = {sayi(k['pts_sn'], 1)} sn · kare {k['kare_no']} · ağırlık {yuzde(k['dikkat'])}</div>"
                 f"</div>")
    h.append("</div>")
    h.append(f"<p style='font-size:12.5px;color:#475569'>{MANIFEST_NOT}</p><table><tr><th>Sıra</th><th>Kare no</th><th>Zaman (sn)</th><th>SHA-256</th></tr>" +
             "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td class='mono'>{e}</td></tr>" for a, b, c, e in r["manifest"]) + "</table>")
    h.append("<h2>5. Sınırlılıklar</h2><ul>" + "".join(f"<li>{s}</li>" for s in r["sinirlar"]) + "</ul>")
    h.append("<h2>6. Teknik künye</h2><table>" + "".join(f"<tr><th style='width:28%'>{a}</th><td class='mono'>{b}</td></tr>" for a, b in r["kunye"]) + "</table>")
    h.append("<h2>7. Uzman değerlendirmesi</h2><p>PDF çıktısında uzman tarafından doldurulur.</p>")
    h.append(f"<div class='uyari'>{UYARI}</div></div>")
    return "".join(h)


# ----------------------------------------------------------------------------------------- PDF
def _yazi_tipleri():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    adaylar = []
    try:
        import matplotlib
        adaylar.append(os.path.join(matplotlib.get_data_path(), "fonts", "ttf"))
    except Exception:
        pass
    adaylar += ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "C:/Windows/Fonts"]
    for d in adaylar:
        for normal, kalin in (("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"), ("arial.ttf", "arialbd.ttf")):
            if os.path.exists(os.path.join(d, normal)) and os.path.exists(os.path.join(d, kalin)):
                pdfmetrics.registerFont(TTFont("RN", os.path.join(d, normal)))
                pdfmetrics.registerFont(TTFont("RB", os.path.join(d, kalin)))
                return "RN", "RB"
    raise RuntimeError("Türkçe karakterli yazı tipi bulunamadı (DejaVuSans)")


def rapor_pdf(yol, analiz, video, rgb_kareler, test_ref=None):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from PIL import Image as PILImage

    N, B = _yazi_tipleri()
    r = rapor_icerigi(analiz, video, test_ref)
    st = lambda ad, **k: ParagraphStyle(ad, fontName=k.pop("font", N), fontSize=k.pop("size", 9.5), leading=k.pop("leading", 13.5), alignment=TA_LEFT, **k)
    s_b, s_a, s_h = st("b", textColor=colors.HexColor("#1e3a8a"), size=12, font=B, leading=16), st("a", textColor=colors.HexColor("#64748b"), size=8.5), st("h", font=B, size=10.5, textColor=colors.HexColor("#1e293b"), spaceBefore=10, spaceAfter=4, keepWithNext=1)
    s_p, s_m = st("p"), st("m", size=7.5, leading=10, textColor=colors.HexColor("#334155"))
    renk = {"SUÇ OLAYI": "#991b1b", "OLAĞAN": "#166534", "BELİRSİZ": "#92400e"}[r["karar"]]
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    ak = [Paragraph(BASLIK, s_b), Paragraph(ALT_BASLIK, s_a), Spacer(1, 6),
          Paragraph(f'<font color="{renk}" name="{B}">MODEL SONUCU: {esc(r["sonuc"])}</font>', st("k", font=B, size=11, leading=15))]
    ak.append(Paragraph("1. Sonuç", s_h)); ak += [Paragraph(esc(c), s_p) for c in r["ozet"]]
    if r["ek"]:
        ak.append(Paragraph("2. Değerlendirme", s_h)); ak += [Paragraph(esc(c), s_p) for c in r["ek"]]
    ak.append(Paragraph("3. Sınıf olasılıkları", s_h))
    t = Table([["Olay türü", "Sınıf", "Olasılık"]] + [[Paragraph(esc(a), s_p), s, yuzde(p, 1)] for a, s, p in r["tablo"]], colWidths=[7.5 * cm, 4.5 * cm, 3.5 * cm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), B, 9), ("FONT", (1, 1), (-1, -1), N, 9), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    ak.append(t)
    ak.append(Paragraph("4. Kanıt kareleri", s_h)); ak.append(Paragraph(esc(r["kanit_cumle"]), s_p))
    hucre = []
    for k in r["kanit"]:
        b = io.BytesIO(); PILImage.fromarray(np.asarray(rgb_kareler[k["kare_indeksi"] - 1], np.uint8)).save(b, "PNG"); b.seek(0)
        im = Image(b, width=5.4 * cm, height=5.4 * cm * rgb_kareler[0].shape[0] / rgb_kareler[0].shape[1])
        hucre.append([im, Paragraph(f"{k['sira']}) t={sayi(k['pts_sn'], 1)} sn · kare {k['kare_no']}<br/>ağırlık {yuzde(k['dikkat'])}", s_m)])
    if hucre:
        tk = Table([[h[0] for h in hucre], [h[1] for h in hucre]], colWidths=[5.7 * cm] * len(hucre))
        tk.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        ak.append(KeepTogether([tk]))
    s_k = st("k2", size=6.8, leading=9, textColor=colors.HexColor("#334155"))
    tm = Table([["Sıra", "Kare no", "Zaman (sn)", "SHA-256"]] + [[str(a), str(b), c, Paragraph(e, s_k)] for a, b, c, e in r["manifest"]],
               colWidths=[1.3 * cm, 2 * cm, 2.3 * cm, 11.2 * cm], repeatRows=1)
    tm.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), B, 8), ("FONT", (0, 1), (2, -1), N, 7.5), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                            ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    ak.append(KeepTogether([Spacer(1, 6), Paragraph(MANIFEST_NOT, s_m), Spacer(1, 3), tm]))
    ak.append(Paragraph("5. Sınırlılıklar", s_h)); ak += [Paragraph("• " + esc(s), s_p) for s in r["sinirlar"]]
    ak.append(Paragraph("6. Teknik künye", s_h))
    tt = Table([[Paragraph(esc(a), s_m), Paragraph(esc(b), s_m)] for a, b in r["kunye"]], colWidths=[4 * cm, 12.8 * cm])
    tt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    ak.append(tt)
    tu = Table([[Paragraph(esc(a), s_m), Paragraph(esc(b).replace("  ", "&nbsp;&nbsp;"), s_m)] for a, b in UZMAN], colWidths=[4 * cm, 12.8 * cm], rowHeights=[20, 58, 22, 30])
    tu.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    ak.append(KeepTogether([Paragraph("7. Uzman değerlendirmesi (elle doldurulur)", s_h), tu]))
    doc = SimpleDocTemplate(yol, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                            title="Adli Bilişim Video Olay Sınıflandırma Raporu", author="YZM365")
    doc.build(ak, onFirstPage=lambda c, d: _alt_bilgi(c, d, N, r["rapor_no"]), onLaterPages=lambda c, d: _alt_bilgi(c, d, N, r["rapor_no"]))
    return yol


def _alt_bilgi(c, d, font, no):
    c.saveState(); c.setFont(font, 7.5); c.setFillGray(0.45)
    c.drawString(2 * 28.35, 1.1 * 28.35, UYARI)
    c.drawRightString(19 * 28.35, 1.1 * 28.35, f"{no} · Sayfa {d.page}")
    c.restoreState()
