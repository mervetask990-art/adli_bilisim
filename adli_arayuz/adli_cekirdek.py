# -*- coding: utf-8 -*-
"""
ADLİ ÇEKİRDEK — eğitim, test, rapor ve arayüzün ORTAK parçası.

Seçilen model (DENEME3, E4): CLIP ViT-B/16 (512) + CLIP ViT-L/14 (768) kare öznitelikleri (kare başına
ayrı L2 normalleştirilip yan yana eklenir = 1280) → doğrusal(256)+GELU+dropout → 1 katmanlı BiLSTM(128)
→ dikkat havuzlama → 14 sınıf. Başlık sınıfı DENEME3'teki `baslik_kur('bilstm')` ile BİREBİR aynıdır.

Burada: sınıf adları, başlık modeli, öznitelik çıkarıcı (CLIP), videodan 8 kare seçme, model topluluğu,
kalibrasyon (sıcaklık) ve "Emin değilim" kararı.
"""
import hashlib
import json
import os
import time

import numpy as np

SINIFLAR = ["Abuse", "Arrest", "Arson", "Assault", "Burglary", "Explosion", "Fighting",
            "Normal", "RoadAccidents", "Robbery", "Shooting", "Shoplifting", "Stealing", "Vandalism"]
S2I = {s: i for i, s in enumerate(SINIFLAR)}
NORMAL = S2I["Normal"]
TR = {"Abuse": "İstismar / kötü muamele", "Arrest": "Gözaltı / tutuklama", "Arson": "Kundaklama",
      "Assault": "Saldırı", "Burglary": "Zorla girerek hırsızlık", "Explosion": "Patlama",
      "Fighting": "Kavga", "Normal": "Olağan görüntü (suç yok)", "RoadAccidents": "Trafik kazası",
      "Robbery": "Soygun", "Shooting": "Silahlı saldırı", "Shoplifting": "Mağaza hırsızlığı",
      "Stealing": "Hırsızlık", "Vandalism": "Vandalizm / tahribat"}
GRUPLAR = {"Fighting": "kisiye_siddet", "Assault": "kisiye_siddet", "Abuse": "kisiye_siddet",
           "Robbery": "mulk_hirsizlik", "Burglary": "mulk_hirsizlik", "Stealing": "mulk_hirsizlik",
           "Shoplifting": "mulk_hirsizlik", "Arson": "yangin_patlama", "Explosion": "yangin_patlama"}   # DENEME9 ön kaydı
GRUP_TR = {"kisiye_siddet": "kişiye şiddet", "mulk_hirsizlik": "mülk hırsızlığı", "yangin_patlama": "yangın / patlama"}
KATLAR = ["kat1", "kat2", "kat3", "kat4"]
KARE_SAYISI = 8
HP = {"gizli": 256, "lstm": 128, "dropout": 0.3}
BACKBONES = [("clip_b16", "openai/clip-vit-base-patch16"), ("clip_l14", "openai/clip-vit-large-patch14")]
OZELLIK_BOYUTU = 512 + 768


def sinif_grubu(s):
    return GRUPLAR.get(s, s)


# ------------------------------------------------------------------------------ yardımcılar
def sha256_dosya(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def sha256_bayt(b):
    return hashlib.sha256(b).hexdigest()


def f1_sinif(y, t, n=14):
    f = np.zeros(n)
    for c in range(n):
        tp = ((t == c) & (y == c)).sum(); fp = ((t == c) & (y != c)).sum(); fn = ((t != c) & (y == c)).sum()
        f[c] = 0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn)
    return f


def makro_f1(y, t, n=14):
    var = [c for c in range(n) if (y == c).any()]
    return float(f1_sinif(y, t, n)[var].mean())


# ------------------------------------------------------------------------------ başlık modeli (DENEME3 ile aynı)
def baslik_kur(d, k=14):
    import torch
    nn = torch.nn
    G, L, DR = HP["gizli"], HP["lstm"], HP["dropout"]

    class BiLSTM(nn.Module):
        def __init__(self):
            super().__init__()
            self.izd = nn.Sequential(nn.Linear(d, G), nn.GELU(), nn.Dropout(DR))
            self.lstm = nn.LSTM(G, L, batch_first=True, bidirectional=True)
            self.dikkat = nn.Linear(2 * L, 1)
            self.cikis = nn.Sequential(nn.Dropout(DR), nn.Linear(2 * L, k))

        def forward(self, x):
            h, _ = self.lstm(self.izd(x))
            a = torch.softmax(self.dikkat(h).squeeze(-1), dim=1)
            return self.cikis((a.unsqueeze(-1) * h).sum(1)), a

    return BiLSTM()


# ------------------------------------------------------------------------------ CLIP öznitelik çıkarıcı
class CLIPOzellik:
    """Eğitimdeki Kodlayici ile aynı işlem: CLIPProcessor, fp16 (GPU), kare başına L2 normalleştirme,
    iki kodlayıcı yan yana. Çıktı (n, 1280), fp16'ya yuvarlanmış float32 (eğitimde fp16 saklandı)."""

    def __init__(self, dev=None):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.dev = dev or ("cuda" if torch.cuda.is_available() else "cpu")
        self.dtype = torch.float16 if self.dev == "cuda" else torch.float32
        self.parcalar, self.surumler = [], {}
        for ad, hf in BACKBONES:
            m = CLIPModel.from_pretrained(hf).to(self.dev, self.dtype).eval()
            p = CLIPProcessor.from_pretrained(hf)
            self.parcalar.append((ad, m, p))
            self.surumler[ad] = {"hf": hf, "commit": getattr(m.config, "_commit_hash", None)}

    @staticmethod
    def _tensor(f):
        if hasattr(f, "shape"):
            return f
        for ad in ("image_embeds", "pooler_output"):
            if getattr(f, ad, None) is not None:
                return getattr(f, ad)
        raise TypeError(f"Beklenmeyen çıktı: {type(f)}")

    def __call__(self, rgb_listesi, batch=64):
        torch, cikti = self.torch, []
        with torch.no_grad():
            for i in range(0, len(rgb_listesi), batch):
                parca = rgb_listesi[i:i + batch]
                yan = []
                for _, m, p in self.parcalar:
                    x = p(images=parca, return_tensors="pt")["pixel_values"].to(self.dev, self.dtype)
                    f = self._tensor(m.get_image_features(pixel_values=x))
                    yan.append(torch.nn.functional.normalize(f.float(), dim=-1).cpu().numpy().astype(np.float16))
                cikti.append(np.concatenate(yan, axis=-1))
        return np.concatenate(cikti).astype(np.float32)


class SahteOzellik:
    """YALNIZ arayüzü/boru hattını denemek için: kareden sabit (rastgele) 1280 boyutlu vektör. Gerçek bir
    öznitelik DEĞİLDİR; sonuçlar anlamsızdır ve arayüzde DEMO uyarısı gösterilir."""
    surumler = {"sahte": {"hf": "yok", "commit": None}}

    def __call__(self, rgb_listesi, batch=64):
        out = []
        for k in rgb_listesi:
            tohum = int(hashlib.sha256(np.ascontiguousarray(k).tobytes()).hexdigest()[:8], 16)
            v = np.random.default_rng(tohum).normal(size=OZELLIK_BOYUTU).astype(np.float32)
            out.append(v / np.linalg.norm(v))
        return np.stack(out)


# ------------------------------------------------------------------------------ videodan 8 kare
def video_kareleri(yol, n=KARE_SAYISI):
    """Videonun TAMAMINDAN eşit aralıklı n kare (val/test ile aynı kural: tam video, eşit aralık).
    Dönüş: rgb kare listesi, kare bilgileri (kare_no, pts_sn, sha256), video süresi (sn), fps."""
    import cv2
    cap = cv2.VideoCapture(yol)
    if not cap.isOpened():
        raise ValueError("Video açılamadı")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    toplam = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    kareler = []
    if toplam <= 0:                                   # bazı biçimler sayıyı vermez: hepsini oku
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            kareler.append(fr)
        toplam = len(kareler)
        if toplam == 0:
            raise ValueError("Videoda kare bulunamadı")
        sira = np.linspace(0, toplam - 1, n).round().astype(int)
        secilen = [(int(i), kareler[i]) for i in sira]
    else:
        sira = np.linspace(0, toplam - 1, n).round().astype(int)
        secilen = []
        for i in sira:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, fr = cap.read()
            j = int(i)
            while not ok and j > 0:                   # son kare okunamazsa geriye doğru dene
                j -= 1
                cap.set(cv2.CAP_PROP_POS_FRAMES, j)
                ok, fr = cap.read()
            if not ok:
                raise ValueError(f"Kare {i} okunamadı")
            secilen.append((j, fr))
    cap.release()
    rgb, bilgi = [], []
    for no, fr in secilen:
        ok, png = cv2.imencode(".png", fr)
        bilgi.append({"kare_no": no, "pts_sn": round(no / fps, 2), "sha256": sha256_bayt(png.tobytes())})
        rgb.append(fr[:, :, ::-1].copy())
    return rgb, bilgi, round(toplam / fps, 2), round(fps, 2)


# ------------------------------------------------------------------------------ kalibrasyon
def sicaklik_uygula(P, T):
    """Olasılık dizisine sıcaklık: p^(1/T) yeniden normalleştirilir (argmax değişmez)."""
    P = np.clip(np.asarray(P, np.float64), 1e-9, 1.0)
    Q = P ** (1.0 / T)
    return Q / Q.sum(-1, keepdims=True)


def sicaklik_bul(P, y):
    """Val olasılıklarında NLL'yi en aza indiren T (ızgara + inceltme)."""
    def nll(T):
        Q = sicaklik_uygula(P, T)
        return float(-np.log(Q[np.arange(len(y)), y] + 1e-12).mean())
    adaylar = np.linspace(0.5, 4.0, 71)
    T = float(adaylar[int(np.argmin([nll(t) for t in adaylar]))])
    ince = np.linspace(max(0.3, T - 0.05), T + 0.05, 21)
    return float(ince[int(np.argmin([nll(t) for t in ince]))])


def ece(Q, y, kutu=10):
    g = Q.max(1); dogru = (Q.argmax(1) == y).astype(float); e = 0.0
    kenar = np.linspace(0, 1, kutu + 1)
    for a, b in zip(kenar[:-1], kenar[1:]):
        m = (g > a) & (g <= b)
        if m.any():
            e += m.mean() * abs(dogru[m].mean() - g[m].mean())
    return float(e)


def esik_sec(Q, y, hedef_isabet=0.60, en_az_kapsama=0.40):
    """'Emin değilim' eşiği (YALNIZ val'den): kabul edilen tahminlerde isabet ≥ hedef olan en küçük eşik
    (yani en çok kapsama); yoksa kapsama = en_az_kapsama olan eşik."""
    g = Q.max(1); dogru = (Q.argmax(1) == y)
    adaylar = np.unique(np.round(g, 4))
    en_iyi = None
    for e in adaylar:
        m = g >= e
        if m.mean() < en_az_kapsama:
            break
        if dogru[m].mean() >= hedef_isabet:
            en_iyi = float(e); break
    if en_iyi is None:
        en_iyi = float(np.quantile(g, 1 - en_az_kapsama))
    return en_iyi


# ------------------------------------------------------------------------------ model topluluğu
class Analizci:
    """Kayıtlı modelleri (4 kat × 3 tohum) yükler; bir videonun 8 karesini/özniteliğini sınıflandırır."""

    def __init__(self, model_klasoru, dev=None, sahte=False):
        import torch
        self.torch = torch
        self.klasor = model_klasoru
        self.sahte = sahte
        self.dev = dev or ("cuda" if torch.cuda.is_available() else "cpu")
        self.kal = json.load(open(os.path.join(model_klasoru, "kalibrasyon.json"), encoding="utf-8"))
        self.T, self.esik = self.kal["T"], self.kal["esik"]
        self.modeller = []
        mk = os.path.join(model_klasoru, "modeller")
        for ad in sorted(os.listdir(mk)):
            if ad.endswith(".pt"):
                z = torch.load(os.path.join(mk, ad), map_location=self.dev, weights_only=False)
                m = baslik_kur(z["d"]).to(self.dev)
                m.load_state_dict(z["state"]); m.eval()
                self.modeller.append({"ad": ad, "kat": z["kat"], "tohum": z["s"], "model": m})
        if not self.modeller:
            raise FileNotFoundError(f"{mk} içinde .pt model yok")
        self._enc = None
        self.model_kimligi = self.kal.get("model_kimligi", "?")

    def kodlayici(self):
        if self._enc is None:
            self._enc = SahteOzellik() if self.sahte else CLIPOzellik(self.dev)
        return self._enc

    def olasilik(self, X, kat=None):
        """X: (B, 8, D). Dönüş: P (B,14) tohum/kat ortalaması, A (B,8) dikkat ortalaması, oylar (B,14)."""
        torch = self.torch
        sec = [m for m in self.modeller if kat is None or m["kat"] == kat]
        assert sec, f"{kat} için model yok"
        x = torch.tensor(np.asarray(X, np.float32), device=self.dev)
        P, A, oy = [], [], np.zeros((len(x), len(SINIFLAR)))
        with torch.no_grad():
            for m in sec:
                lg, a = m["model"](x)
                p = torch.softmax(lg, 1).cpu().numpy()
                P.append(p); A.append(a.cpu().numpy())
                oy[np.arange(len(x)), p.argmax(1)] += 1
        return np.mean(P, 0), np.mean(A, 0), oy / len(sec)

    def analiz(self, rgb, kare_bilgi, kat=None):
        t0 = time.time()
        X = self.kodlayici()(rgb)[None]
        P, A, oy = self.olasilik(X, kat)
        Q = sicaklik_uygula(P, self.T)[0]
        sira = np.argsort(-Q)
        tahmin = SINIFLAR[sira[0]]
        return {
            "tahmin": tahmin, "guven": float(Q[sira[0]]), "esik": self.esik,
            "emin_degil": bool(Q[sira[0]] < self.esik),
            "olasiliklar": {SINIFLAR[i]: float(Q[i]) for i in range(len(SINIFLAR))},
            "sirali": [(SINIFLAR[i], float(Q[i])) for i in sira],
            "ham_olasilik": {SINIFLAR[i]: float(P[0][i]) for i in range(len(SINIFLAR))},
            "alarm_skoru": float(1.0 - Q[NORMAL]),
            "dikkat": [float(a) for a in A[0]],
            "model_oy_orani": float(oy[0][sira[0]]), "model_sayisi": len(self.modeller) if kat is None else
            len([m for m in self.modeller if m["kat"] == kat]),
            "kareler": kare_bilgi, "sure_sn": round(time.time() - t0, 2),
            "encoder": getattr(self.kodlayici(), "surumler", {}), "sahte": self.sahte,
        }
