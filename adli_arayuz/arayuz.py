# -*- coding: utf-8 -*-
"""
ARAYÜZ (Gradio) — video yükle → suç türü + güven + kanıt kareleri + Türkçe adli rapor (PDF).
Ayrıca: test sonuçları panosu ve test videolarını tek tek inceleme.

Kullanım (Colab):
  !pip -q install gradio reportlab
  !python arayuz.py --model "/content/drive/MyDrive/adli bilişim/ciktilar/final" --share
Önizleme (model/GPU olmadan, SAHTE sonuç): !python arayuz.py --demo
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adli_cekirdek as C
import rapor_uretici as R

ANALIZCI = None
TEST_SONUC, TEST_TAHMIN, TEST_KLASORU = None, [], None
GECICI = tempfile.mkdtemp(prefix="adli_")
MODEL_KLASORU = None

CSS = """
.gradio-container{max-width:1280px!important}
.baslik{background:linear-gradient(115deg,#1e1b4b 0%,#3730a3 55%,#6d28d9 100%);color:#fff;border-radius:18px;padding:26px 30px;margin-bottom:6px}
.baslik h1{margin:0;font-size:25px;font-weight:700;letter-spacing:.2px;color:#fff}.baslik p{margin:6px 0 0;opacity:.88;font-size:14px;color:#fff}
.baslik .etiket{display:inline-block;background:rgba(255,255,255,.16);border-radius:999px;padding:3px 12px;font-size:12px;margin:12px 6px 0 0;color:#fff}
.kart{background:#fff;color:#0f172a;border:1px solid #e2e8f0;border-radius:16px;padding:20px 22px;box-shadow:0 1px 3px rgba(15,23,42,.06)}
.kart .kucuk{font-size:11.5px;letter-spacing:.09em;color:#64748b;font-weight:600}
.kart .buyuk{font-size:27px;font-weight:700;margin:4px 0 8px;line-height:1.2}
.rozet{display:inline-block;padding:3px 12px;border-radius:999px;font-weight:700;font-size:12px;letter-spacing:.05em}
.SUC{background:#fee2e2;color:#991b1b}.OLAGAN{background:#dcfce7;color:#166534}.BELIRSIZ{background:#fef3c7;color:#92400e}
.metre{margin:12px 0 2px;font-size:12.5px;color:#475569}.metre .yol{position:relative;height:10px;background:#e2e8f0;border-radius:99px;margin-top:5px}
.metre .dolgu{height:100%;border-radius:99px;background:linear-gradient(90deg,#6366f1,#8b5cf6)}
.metre .isaret{position:absolute;top:-4px;width:2px;height:18px;background:#0f172a}
.cipler span{display:inline-block;background:#f1f5f9;border-radius:999px;padding:3px 11px;font-size:12px;color:#334155;margin:10px 6px 0 0}
.metrikler{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:4px 0 12px}
.metrik{background:#fff;color:#0f172a;border:1px solid #e2e8f0;border-radius:14px;padding:14px 16px}
.metrik .d{font-size:26px;font-weight:700;color:#3730a3}.metrik .e{font-size:12px;color:#64748b}.metrik .s{font-size:11px;color:#94a3b8;margin-top:2px}
.f1satir{display:grid;grid-template-columns:150px 1fr 48px;align-items:center;gap:10px;font-size:13px;margin:4px 0;color:#0f172a}
.f1satir .y{height:9px;background:#e2e8f0;border-radius:99px;overflow:hidden}.f1satir .y i{display:block;height:100%;background:linear-gradient(90deg,#6366f1,#8b5cf6)}
.demo{background:#fef3c7;color:#92400e;border:1px solid #fcd34d;border-radius:12px;padding:10px 14px;font-size:13px;margin-bottom:6px}
.not{font-size:12px;color:#64748b}
@media(max-width:800px){.metrikler{grid-template-columns:repeat(2,1fr)}}
"""


# ------------------------------------------------------------------------------------ yükleme
def kaynaklari_yukle(model_klasoru, demo=False, onyukle=True, paket=None):
    global ANALIZCI, TEST_SONUC, TEST_TAHMIN, TEST_KLASORU, MODEL_KLASORU
    MODEL_KLASORU = model_klasoru
    ANALIZCI = C.Analizci(model_klasoru, sahte=demo)
    if onyukle and not demo:
        print("CLIP kodlayıcıları yükleniyor (ilk açılışta indirme sürebilir)…")
        ANALIZCI.kodlayici()
    tk = os.path.join(model_klasoru, "test")
    yol = os.path.join(tk, "TEST_SONUCU.json")
    if os.path.exists(yol):
        TEST_SONUC = json.load(open(yol, encoding="utf-8"))
        TEST_KLASORU = paket or TEST_SONUC.get("paket_klasoru")
        TEST_TAHMIN = [json.loads(s) for s in open(os.path.join(tk, "test_tahminleri.jsonl"), encoding="utf-8") if s.strip()]
    print(f"model: {len(ANALIZCI.modeller)} ağırlık dosyası; test sonucu: {'var' if TEST_SONUC else 'YOK (test henüz çalıştırılmadı)'}")


def demo_modeli_uret(klasor):
    """YALNIZ önizleme: rastgele ağırlıklı küçük bir topluluk (anlamsız sonuç). Gerçek model DEĞİLDİR."""
    import torch
    os.makedirs(os.path.join(klasor, "modeller"), exist_ok=True)
    for kat in C.KATLAR[:2]:
        torch.manual_seed(len(kat) + int(kat[-1]))
        m = C.baslik_kur(C.OZELLIK_BOYUTU)
        torch.save({"state": m.state_dict(), "d": C.OZELLIK_BOYUTU, "kat": kat, "s": 0}, os.path.join(klasor, "modeller", f"{kat}_s0.pt"))
    json.dump({"T": 1.0, "esik": 0.30, "model_kimligi": "DEMO" + "0" * 60, "val_makro_f1": {"ortalama": 0, "std": 0}, "ece_sonra": 0,
               "val_kapsama": 0, "val_kabul_isabet": 0}, open(os.path.join(klasor, "kalibrasyon.json"), "w"))


# ------------------------------------------------------------------------------------ HTML parçaları
def baslik_html(demo):
    d = '<div class="demo">⚠️ DEMO MODU — gerçek model ve öznitelik kullanılmıyor; sonuçlar anlamsızdır, yalnızca arayüz önizlemesidir.</div>' if demo else ""
    return d + """<div class="baslik"><h1>🛡️ Adli Bilişim · Güvenlik Kamerası Olay Analizi</h1>
<p>Videodaki suç türünü sınıflandırır, kararın dayandığı kanıt karelerini gösterir ve Türkçe adli rapor üretir.</p>
<span class="etiket">YZM365 · Adli Bilişim</span><span class="etiket">UCF-Crime · 14 sınıf</span><span class="etiket">CLIP B/16 + L/14 → BiLSTM</span>
<span class="etiket">Samsun Üniversitesi</span></div>"""


def metre(ad, deger, esik=None):
    isaret = f'<div class="isaret" style="left:{100 * esik:.1f}%" title="eşik"></div>' if esik is not None else ""
    return (f'<div class="metre">{ad}: <b>{R.yuzde(deger)}</b>'
            f'<div class="yol"><div class="dolgu" style="width:{100 * deger:.1f}%"></div>{isaret}</div></div>')


def sonuc_karti(an, ic):
    sinif = {"SUÇ OLAYI": "SUC", "OLAĞAN": "OLAGAN", "BELİRSİZ": "BELIRSIZ"}[ic["karar"]]
    (s1, p1) = an["sirali"][0]
    ad = "Emin değilim" if an["emin_degil"] else C.TR[s1]
    alt = f'<div class="not">En olası: {C.TR[s1]} ({R.yuzde(p1)})</div>' if an["emin_degil"] else f'<div class="not">{s1}</div>'
    cipler = (f'<span>Model uyumu {R.yuzde(an["model_oy_orani"])}</span><span>{len(an["kareler"])} kare</span>'
              f'<span>{an["model_sayisi"]} model</span><span>{an["sure_sn"]} sn</span>')
    barlar = "".join(f'<div class="f1satir"><div>{C.TR[s]}</div><div class="y"><i style="width:{100 * p:.1f}%"></i></div><div>{R.yuzde(p)}</div></div>'
                     for s, p in an["sirali"][:5])
    return (f'<div class="kart"><div class="kucuk">ANALİZ SONUCU</div><div class="buyuk">{ad}</div>{alt}'
            f'<div style="margin-top:8px"><span class="rozet {sinif}">{ic["karar"]}</span></div>'
            f'{metre("Güven", an["guven"], an["esik"])}{metre("Alarm skoru (1 − Normal)", an["alarm_skoru"])}'
            f'<div style="margin-top:14px" class="kucuk">EN OLASI 5 SINIF</div>{barlar}<div class="cipler">{cipler}</div></div>')


def galeri(rgb, an, ic):
    oncelik = {k["kare_indeksi"] - 1: k["sira"] for k in ic["kanit"]}
    cikti = []
    for i, (im, kb) in enumerate(zip(rgb, an["kareler"])):
        yildiz = f"★{oncelik[i]} " if i in oncelik else ""
        cikti.append((im, f"{yildiz}t={R.sayi(kb['pts_sn'], 1)} sn · dikkat {R.yuzde(an['dikkat'][i])}"))
    return cikti


def video_bilgi(ad, sha, sure, fps, kaynak):
    return {"ad": ad, "sha256": sha, "sure_sn": sure, "fps": fps, "kaynak": kaynak, "T": ANALIZCI.T,
            "model_kimligi": ANALIZCI.model_kimligi, "zaman": time.strftime("%Y-%m-%d %H:%M:%S")}


# ------------------------------------------------------------------------------------ olaylar
def analiz_et(video_yolu, progress=None):
    import gradio as gr
    if not video_yolu:
        raise gr.Error("Önce bir video yükleyin.")
    p = progress or (lambda *a, **k: None)
    p(0.1, desc="Videodan 8 kare seçiliyor")
    try:
        rgb, kbilgi, sure, fps = C.video_kareleri(video_yolu)
    except Exception as e:
        raise gr.Error(f"Video okunamadı: {e}")
    p(0.35, desc="Öznitelikler çıkarılıyor ve model çalışıyor")
    an = ANALIZCI.analiz(rgb, kbilgi)
    p(0.8, desc="Rapor hazırlanıyor")
    vb = video_bilgi(os.path.basename(video_yolu), C.sha256_dosya(video_yolu), sure, fps, "yüklenen video")
    ref = TEST_SONUC
    ic = R.rapor_icerigi(an, vb, ref)
    html = R.rapor_html(an, vb, rgb, ref)
    pdf = os.path.join(GECICI, f"rapor_{hashlib.sha1((vb['sha256'] + str(time.time())).encode()).hexdigest()[:8]}.pdf")
    R.rapor_pdf(pdf, an, vb, rgb, ref)
    p(1.0, desc="Hazır")
    return sonuc_karti(an, ic), galeri(rgb, an, ic), html, pdf


def _filtre(secim):
    sec = []
    for r in TEST_TAHMIN:
        dogru = r["gercek"] == r["tahmin"]
        if secim == "Yalnız hatalılar" and dogru:
            continue
        if secim == "Yalnız 'Emin değilim'" and not r["emin_degil"]:
            continue
        isaret = "✓" if dogru else "✗"
        sec.append((f"{isaret} {r['video_id']} · gerçek: {r['gercek']} · tahmin: {r['tahmin']} ({R.yuzde(r['guven'])})", r["video_id"]))
    return sec


def filtre_degisti(secim):
    import gradio as gr
    s = _filtre(secim)
    return gr.update(choices=s, value=s[0][1] if s else None)


def test_videosu_goster(video_id):
    import cv2
    import gradio as gr
    kayit = next((r for r in TEST_TAHMIN if r["video_id"] == video_id), None)
    if kayit is None:
        raise gr.Error("Test kaydı bulunamadı.")
    if not TEST_KLASORU or not os.path.isdir(TEST_KLASORU):
        raise gr.Error(f"Test kareleri bulunamadı ({TEST_KLASORU}). Test paketini Colab'a açın (/content/test_paketi).")
    rgb = []
    for kr in kayit["kareler"]:
        im = cv2.imread(os.path.join(TEST_KLASORU, kr["dosya"]), cv2.IMREAD_COLOR)
        rgb.append(im[:, :, ::-1].copy())
    sirali = sorted(kayit["olasiliklar"].items(), key=lambda x: -x[1])
    an = {"tahmin": kayit["tahmin"], "guven": kayit["guven"], "esik": TEST_SONUC["esik"], "emin_degil": kayit["emin_degil"],
          "sirali": sirali, "olasiliklar": kayit["olasiliklar"], "alarm_skoru": kayit["alarm_skoru"], "dikkat": kayit["dikkat"],
          "model_oy_orani": kayit["model_oy_orani"], "model_sayisi": len(C.KATLAR[:0]) or 3, "kareler": kayit["kareler"],
          "sure_sn": 0, "sahte": False}
    vb = {"ad": video_id, "kaynak": f"test kümesi ({kayit['kat']}) — kaydedilmiş tahmin", "T": TEST_SONUC["T"],
          "model_kimligi": TEST_SONUC["model_kimligi"], "zaman": TEST_SONUC["zaman"], "sha256": "-"}
    ic = R.rapor_icerigi(an, vb, TEST_SONUC)
    dogru = kayit["gercek"] == kayit["tahmin"]
    gercek = (f'<div class="kart" style="margin-bottom:10px"><div class="kucuk">GERÇEK ETİKET (TEST)</div>'
              f'<div class="buyuk">{C.TR[kayit["gercek"]]}</div><span class="rozet {"OLAGAN" if dogru else "SUC"}">'
              f'{"TAHMİN DOĞRU" if dogru else "TAHMİN YANLIŞ"}</span></div>')
    html = R.rapor_html(an, vb, rgb, TEST_SONUC)
    pdf = os.path.join(GECICI, f"test_{video_id}.pdf")
    R.rapor_pdf(pdf, an, vb, rgb, TEST_SONUC)
    return gercek + sonuc_karti(an, ic), galeri(rgb, an, ic), html, pdf


def test_panosu():
    if not TEST_SONUC:
        return ('<div class="kart"><div class="kucuk">TEST</div><div class="buyuk">Test henüz çalıştırılmadı</div>'
                '<div class="not">Test, projenin kuralı gereği yalnız bir kez ve en sonda açılır (test_son_clip.py). '
                'Çalıştırıldığında bu sayfa sonuçlarla dolar.</div></div>'), "", None, None
    o = TEST_SONUC["ozet"]
    k = lambda ad, d, e, s="": f'<div class="metrik"><div class="e">{ad}</div><div class="d">{d}</div><div class="s">{e}{s}</div></div>'
    hedef = TEST_SONUC["hedef_gecti"]
    sahte = '<div class="demo">⚠️ SAHTE test (mantık denemesi) — sayılar anlamsız.</div>' if TEST_SONUC.get("sahte") else ""
    val = TEST_SONUC["val_referans"]
    kartlar = (
        k("Makro-F1 (ana ölçüt)", R.sayi(o["makro_f1"][0], 3), f'± {R.sayi(o["makro_f1"][1], 3)} · GA95 {R.sayi(o["makro_f1_ga95"][0], 2)}–{R.sayi(o["makro_f1_ga95"][1], 2)}',
          f' · hedef ≥ 0,25 {"✓" if hedef["makro_f1"] else "✗"}') +
        k("13 sınıf doğruluğu", R.yuzde(o["dogruluk_13"][0], 1), f'± {R.yuzde(o["dogruluk_13"][1], 1)}', f' · hedef ≥ %28,4 {"✓" if hedef["dogruluk_13"] else "✗"}') +
        k("Top-2 doğruluğu", R.yuzde(o["top2"][0], 1), "gerçek sınıf ilk ikide") +
        k("Grup makro-F1", R.sayi(o["grup_makro_f1"][0], 3), "kişiye şiddet / mülk / yangın-patlama") +
        k("Suçu Normal sanma", f'{TEST_SONUC["suc_normal_sanma"][0]}/{TEST_SONUC["suc_normal_sanma"][1]}', "kaçırılan suç videosu") +
        k("Yanlış alarm", f'{TEST_SONUC["yanlis_alarm"][0]}/{TEST_SONUC["yanlis_alarm"][1]}', "Normal videoda suç alarmı") +
        k("İkili dengeli doğruluk", R.yuzde(o["ikili_dengeli_dogruluk"][0], 1), "suç var / yok") +
        k("'Emin değilim' ile", R.yuzde(o["kabul_isabet"][0], 1) if o["kabul_isabet"][0] is not None else "—",
          f'kabul edilenlerde isabet · kapsama {R.yuzde(o["kapsama"][0])}'))
    f1 = np.array(TEST_SONUC["sinif_f1"])
    satir = "".join(f'<div class="f1satir"><div>{C.TR[C.SINIFLAR[i]]}</div><div class="y"><i style="width:{100 * f1[i]:.1f}%"></i></div><div>{R.sayi(f1[i])}</div></div>'
                    for i in np.argsort(-f1))
    notu = (f'<div class="not">Doğrulama (val) makro-F1: {R.sayi(val["ortalama"], 3)} ± {R.sayi(val["std"], 3)}; test değeri bundan '
            f'{"düşük" if o["makro_f1"][0] < val["ortalama"] else "yüksek"}. Test kümesi bir kez ölçüldü; model, sıcaklık ve eşik doğrulama kümesiyle seçildi.</div>')
    f1_html = f'<div class="kart"><div class="kucuk">SINIF BAŞINA F1 (TEST, 4 KAT ORTALAMASI)</div><div style="margin-top:8px">{satir}</div></div>'
    kat_tablo = [[kat, R.sayi(v["makro_f1"], 3), R.sayi(v["dogruluk_13"], 3), R.sayi(v["top2"], 3),
                  f'{v["suc_normal_sanma"][0]}/{v["suc_normal_sanma"][1]}', f'{v["yanlis_alarm"][0]}/{v["yanlis_alarm"][1]}'] for kat, v in TEST_SONUC["katlar"].items()]
    resim = os.path.join(MODEL_KLASORU, "test", "karisiklik_matrisi.png")
    return sahte + f'<div class="metrikler">{kartlar}</div>' + notu, f1_html, kat_tablo, (resim if os.path.exists(resim) else None)


YONTEM = """
### Yöntem
**Veri.** UCF-Crime: 13 suç sınıfı + Normal (14 sınıf). Resmî *Action Recognition* bölmesi (4 kat); her katta 168 test videosu (sınıf başına 12).
Eğitim, doğrulama ve test videoları birbirinden ayrıdır (SHA-256 ile mühürlenmiş, kopya videolar denetlenmiş).

**Girdi.** Videonun tamamından eşit aralıklı **8 kare**.

**Model.** Dondurulmuş CLIP ViT-B/16 (512) ve ViT-L/14 (768) kare öznitelikleri (kare başına L2 normalleştirilmiş, yan yana: 1280) →
doğrusal(256)+GELU+dropout(0,3) → 1 katmanlı çift yönlü LSTM(128) → **dikkat havuzlama** → 14 sınıf. Arayüzdeki sonuç 4 kat × 3 tohum = 12 modelin olasılık ortalamasıdır.

**Eğitim.** AdamW (lr 1e-3, ağırlık azalması 1e-2), batch 32, ≤40 epoch, doğrulama makro-F1 ile erken durma, kosinüs çizelge, sınıf ağırlıklı çapraz entropi.
Model, 19 model/yöntem değişkeninin ön kayıtlı bir kuralla (ortalama makro-F1 farkı ≥ +0,03 ve 4 katın ≥ 3'ünde artış) karşılaştırılmasıyla seçildi.

**Kalibrasyon ve "Emin değilim".** Olasılıklar doğrulama kümesinde sıcaklık ölçekleme ile kalibre edilir. En yüksek olasılık, doğrulamadan seçilen eşiğin altındaysa sonuç "Emin değilim" olarak verilir.

**Kanıt kareleri.** Dikkat ağırlığı en yüksek kareler raporda gösterilir. Bu ağırlık modelin nereye baktığını gösterir, olayın o karede olduğunu *kanıtlamaz*.

**Sınırlılıklar.** Karar destek aracıdır; adli bilirkişi yerine geçmez. Yalnız 8 kare incelenir, UCF-Crime dışındaki görüntülerde başarı düşebilir, benzer olaylar (kavga–saldırı, soygun–hırsızlık) birbirine karışabilir. Kişi tanıma yapılmaz.

**Rapor.** Şablon + kural tabanlıdır (dil modeli yok): her cümle bir ölçüme dayanır, aynı video aynı raporu üretir.
"""


# ------------------------------------------------------------------------------------ arayüz
def arayuzu_kur(demo=False):
    import gradio as gr
    tema = None
    try:
        tema = gr.themes.Soft(primary_hue="indigo", secondary_hue="violet", neutral_hue="slate", radius_size="lg",
                              font=[gr.themes.GoogleFont("Inter"), "system-ui", "sans-serif"])
    except Exception:
        pass
    if int(gr.__version__.split(".")[0]) >= 6:          # Gradio 6+: tema/css launch()'a taşındı
        app = gr.Blocks(title="Adli Bilişim · Olay Analizi")
        kurulum = {"theme": tema, "css": CSS}
    else:
        app = gr.Blocks(title="Adli Bilişim · Olay Analizi", theme=tema, css=CSS)
        kurulum = {}
    with app:
        gr.HTML(baslik_html(demo))
        with gr.Tabs():
            with gr.Tab("🎥 Video analizi"):
                with gr.Row(equal_height=False):
                    with gr.Column(scale=5):
                        video = gr.Video(label="Güvenlik kamerası videosu", sources=["upload"], height=330)
                        dugme = gr.Button("🔍 Analiz et ve rapor üret", variant="primary", size="lg")
                        gr.HTML('<div class="not">Videonun tamamından 8 eşit aralıklı kare incelenir. Yükleme sınırı: Colab oturumunun belleği.</div>')
                    with gr.Column(scale=5):
                        kart = gr.HTML('<div class="kart"><div class="kucuk">ANALİZ SONUCU</div><div class="buyuk" style="color:#94a3b8">Henüz video analiz edilmedi</div>'
                                       '<div class="not">Soldan bir video yükleyip “Analiz et” düğmesine basın.</div></div>')
                kareler = gr.Gallery(label="İncelenen 8 kare (★ = kararı en çok etkileyen kareler)", columns=4, height=300, object_fit="contain", preview=False)
                rapor = gr.HTML(label="Adli rapor")
                pdf = gr.File(label="📄 Raporu indir (PDF)", interactive=False)
                dugme.click(analiz_et, [video], [kart, kareler, rapor, pdf])
            with gr.Tab("📊 Test sonuçları"):
                ust, f1_html, kat_tablo, resim = test_panosu()
                gr.HTML(ust)
                with gr.Row():
                    with gr.Column(scale=5):
                        gr.HTML(f1_html)
                    with gr.Column(scale=5):
                        gr.Image(value=resim, label="Karışıklık matrisi (4 katın toplamı)", interactive=False, visible=resim is not None)
                if kat_tablo:
                    gr.Dataframe(value=kat_tablo, headers=["Kat", "Makro-F1", "13 sınıf doğr.", "Top-2", "Suçu Normal sanma", "Yanlış alarm"],
                                 interactive=False, label="Katlara göre")
                if TEST_TAHMIN:
                    gr.Markdown("#### Test videolarını tek tek incele")
                    with gr.Row():
                        filtre = gr.Radio(["Tümü", "Yalnız hatalılar", "Yalnız 'Emin değilim'"], value="Tümü", label="Göster")
                        sec = gr.Dropdown(choices=_filtre("Tümü"), value=None, label="Test videosu (seçince kareler ve rapor görünür)", scale=3)
                    t_kart = gr.HTML(); t_gal = gr.Gallery(label="Kareler", columns=4, height=300, object_fit="contain", preview=False)
                    t_rapor = gr.HTML(); t_pdf = gr.File(label="📄 Raporu indir (PDF)", interactive=False)
                    filtre.change(filtre_degisti, [filtre], [sec])
                    sec.change(test_videosu_goster, [sec], [t_kart, t_gal, t_rapor, t_pdf])
            with gr.Tab("ℹ️ Yöntem ve sınırlılıklar"):
                gr.Markdown(YONTEM)
    return app, kurulum


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="final_egit.py çıktı klasörü (modeller/, kalibrasyon.json, test/)")
    ap.add_argument("--demo", action="store_true", help="SAHTE önizleme: model/GPU gerekmez")
    ap.add_argument("--share", action="store_true", help="Colab: herkese açık geçici bağlantı")
    ap.add_argument("--paket", default=None, help="test karelerinin klasörü (açılmış test paketi); varsayılan: test sırasında kullanılan")
    ap.add_argument("--port", type=int, default=7860)
    a = ap.parse_args()
    model = a.model
    if a.demo and not model:
        model = os.path.join(GECICI, "demo_model"); demo_modeli_uret(model)
    if not model:
        raise SystemExit("--model verin (ya da --demo)")
    kaynaklari_yukle(model, demo=a.demo, paket=a.paket)
    app, kw = arayuzu_kur(a.demo)
    app.queue().launch(share=a.share, server_name="0.0.0.0", server_port=a.port, **kw)


if __name__ == "__main__":
    main()
