"""Topluluk (birkaç modelin ortalaması) denemesi (11.12, kullanıcı isteği: "3'ü dene").

Her kişi grubu için aynı veriyle, yalnız başlangıcı (tohum) farklı K model eğitilir; tahminlerin ortalaması alınır.
Tek model, 3 modelin ortalaması ve K modelin ortalaması AYNI karelerde, kişi dışarıda (o kişiler eğitimde yok) ölçülür.
Hata: kişinin karelerindeki medyan uzaklık (pencere pikseli), sonra kişilerin medyanı (egitim_demo.py ile aynı ölçü).
Titreme: ardışık iki karenin tahmini arasındaki medyan uzaklık, yalnız hedef değişmeden (aynı hedefe bakarken).

Yalnız outputs/egitim/*.npz okunur. Çıktı: outputs/egitim/<npz adı>_topluluk.json
Çalıştırma: python egitim_topluluk.py [--k 5] [--tur 12] [--grup 5]
"""
import argparse
import glob
import json
import os
import time

import numpy as np
import torch

from egitim_demo import egit, hazirla, tahmin


def olc(P, y, pen, kisi, test, asama, hedef_no, t_ms):
    """Kişi başına medyan hata (px) ve titreme (px, aynı hedefteki ardışık kareler)."""
    hata = np.linalg.norm((P - y) * pen, axis=1)
    sira = np.lexsort((t_ms, test))
    ayni = (np.diff(test[sira]) == 0) & (np.diff(asama[sira]) == 0) & (np.diff(hedef_no[sira]) == 0)
    adim = np.linalg.norm(np.diff(P[sira], axis=0) * pen[sira][1:], axis=1)
    tit_kisi = kisi[sira][1:]
    sonuc = {}
    for k in np.unique(kisi):
        i = kisi == k; j = ayni & (tit_kisi == k)
        sonuc[int(k)] = (float(np.median(hata[i])), float(np.median(adim[j])) if j.any() else float("nan"))
    return sonuc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", default=sorted(glob.glob(os.path.join("outputs", "egitim", "egitim_*[0-9].npz")))[-1])
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--tur", type=int, default=12)
    ap.add_argument("--grup", type=int, default=5)
    a = ap.parse_args()
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    t0 = time.time()
    D = dict(np.load(a.npz))
    A = json.load(open(a.npz.replace(".npz", ".json"), encoding="utf-8"))
    ks = A["kosul_sutunlari"]
    idx, goz, geo, y = hazirla(D)
    kisi = D["kisi"][idx]
    pen = D["kosul"][idx][:, [ks.index("pencere_w"), ks.index("pencere_h")]]
    ek = (D["test"][idx], D["asama"][idx], D["hedef_no"][idx], D["t_ms"][idx])
    kisiler = np.unique(kisi)
    rng = np.random.default_rng(0); grup = {k: g % a.grup for g, k in enumerate(rng.permutation(kisiler))}
    print(f"{len(idx)} kare, {len(kisiler)} kişi kaydı, {a.grup} grup × {a.k} model, {a.tur} tur", flush=True)
    P = np.zeros((a.k, len(idx), 2), np.float32)
    for g in range(a.grup):
        e = np.array([grup[k] != g for k in kisi]); t = ~e
        for s in range(a.k):
            t1 = time.time()
            m, ort, ss = egit(goz[e], geo[e], y[e], a.tur, tohum=g * 100 + s)
            P[s, t] = tahmin(m, ort, ss, goz[t], geo[t])
            print(f"grup {g + 1}/{a.grup}, model {s + 1}/{a.k}: {time.time() - t1:.0f} sn", flush=True)
    secenek = {"tek": P[0], "ortalama_3": P[:3].mean(0), f"ortalama_{a.k}": P.mean(0)}
    sonuc = {ad: olc(T, y, pen, kisi, *ek) for ad, T in secenek.items()}
    ozet = {ad: {"hata_px": float(np.median([v[0] for v in r.values()])),
                 "titreme_px": float(np.nanmedian([v[1] for v in r.values()]))} for ad, r in sonuc.items()}
    enk = f"ortalama_{a.k}"
    kazanan = sum(sonuc[enk][k][0] < sonuc["tek"][k][0] for k in sonuc["tek"])
    cikti = {"npz": os.path.basename(a.npz), "k": a.k, "tur": a.tur, "grup": a.grup, "kare": int(len(idx)),
             "kisi_kaydi": int(len(kisiler)), "medyan": ozet, f"{enk}_daha_iyi_kisi": f"{kazanan}/{len(kisiler)}",
             "kisiler": {str(k): {ad: sonuc[ad][k] for ad in sonuc} for k in sonuc["tek"]}, "sure_sn": round(time.time() - t0)}
    yol = a.npz.replace(".npz", "_topluluk.json")
    json.dump(cikti, open(yol, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: cikti[k] for k in ("medyan", f"{enk}_daha_iyi_kisi")}, ensure_ascii=False, indent=1))
    print(f"→ {yol} ({cikti['sure_sn']} sn)")


if __name__ == "__main__":
    main()
