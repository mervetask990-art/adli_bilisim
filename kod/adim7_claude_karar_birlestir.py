"""Adım 7a-2: Claude'un metne dayalı ön kararlarını birleştirir ve doğrular.

Girdi : veri/claude_karar/karar_*.txt   satır biçimi "VID: 0 1 2 | not" veya "VID: YOK | not"
        veri/olay_onerileri.json        (inceleme = supheli/orneklem olan 250 video)
Çıktı : veri/claude_karar/claude_kararlari.json

YÖNTEM NOTU: Bu kararlar Claude (yapay zekâ) tarafından YALNIZCA UCA cümle metinleri
okunarak verilmiştir; videolar izlenmemiştir. Kullanıcı inceleme sayfasında her videoyu
kontrol edip onaylamadan (İnceledim) bu kararlar nihai sayılmaz.
"""
import json
import re
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
D = KOK / "veri/claude_karar"


def main():
    oneri = json.load(open(KOK / "veri/olay_onerileri.json", encoding="utf-8"))
    hedef = {v for v, s in oneri.items() if s["inceleme"] in ("supheli", "orneklem")}
    kararlar, hatalar = {}, []
    for f in sorted(D.glob("karar_*.txt")):
        for i, satir in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not satir.strip():
                continue
            m = re.match(r"^(\S+):\s*([^|]*?)\s*(?:\|\s*(.*))?$", satir)
            if not m:
                hatalar.append(f"{f.name}:{i} biçim hatası"); continue
            vid, sec, notu = m.group(1), m.group(2).strip(), (m.group(3) or "").strip()
            if vid in kararlar:
                hatalar.append(f"{f.name}:{i} {vid} iki kez var")
            if vid not in oneri:
                hatalar.append(f"{f.name}:{i} {vid} bilinmeyen video"); continue
            gecerli = {c["no"] for c in oneri[vid]["cumleler"]}
            if sec.upper() == "YOK":
                secili, yok = [], True
            else:
                secili, yok = sorted({int(x) for x in sec.split()}), False
                if not secili:
                    hatalar.append(f"{f.name}:{i} {vid} boş seçim")
                fazla = set(secili) - gecerli
                if fazla:
                    hatalar.append(f"{f.name}:{i} {vid} geçersiz cümle no {sorted(fazla)}")
            kararlar[vid] = {"secili": secili, "olay_yok": yok, "not": notu, "uyari": "⚠" in notu,
                             "kaynak": f.name}
    eksik, fazla = hedef - set(kararlar), set(kararlar) - hedef
    if eksik:
        hatalar.append(f"karar verilmemiş: {sorted(eksik)}")
    if fazla:
        hatalar.append(f"sayfada olmayan: {sorted(fazla)}")
    if hatalar:
        print("\n".join(hatalar)); sys.exit(1)

    cikti = {
        "yontem": "Claude'un yalnızca UCA metnine (İngilizce kaynak + Türkçe çeviri) dayanan ön kararı; "
                  "videolar izlenmedi. Kullanıcı kontrolü gereklidir.",
        "olcut": "Etiketli suç eyleminin kendisini (başlangıcından failin uzaklaşmasına kadar) anlatan cümleler "
                 "seçildi; öncesindeki normal hareket, uzun sonrası (polis, itfaiye, konuşma) ve aşırı geniş "
                 "zamanlı cümleler dışarıda bırakıldı. Eylem anlatılmıyorsa YOK; belirsizlik/etiket uyuşmazlığı ⚠.",
        "video_sayisi": len(kararlar),
        "yok_sayisi": sum(k["olay_yok"] for k in kararlar.values()),
        "uyari_sayisi": sum(k["uyari"] for k in kararlar.values()),
        "kararlar": dict(sorted(kararlar.items())),
    }
    json.dump(cikti, open(D / "claude_kararlari.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    degisen = sum(set(k["secili"]) != set(oneri[v]["onerilen_cumleler"]) for v, k in kararlar.items())
    print(f"{len(kararlar)} video | YOK {cikti['yok_sayisi']} | ⚠ {cikti['uyari_sayisi']} | "
          f"otomatik öneriden farklı {degisen}")


if __name__ == "__main__":
    main()
