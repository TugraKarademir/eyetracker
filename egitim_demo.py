"""Mini eğitim demosu (10.12, kullanıcı isteği): kendi verimizle kendi küçük modelimiz.

Yalnız outputs/egitim/egitim_YYYYMMDD.npz okunur (test_kayitlari/ ve data/ hiç açılmaz, hiçbir şey silinmez/değişmez).
Kişi = eğitim dosyasındaki 38 kişi kaydı (kullanıcı kararı: adlar birleştirilmez; aynı gerçek kişi birden çok kayıtta olabilir,
bu yüzden sonuç iyimser olabilir).

Model: iki göz kesiti (2 × 40×20, 're' içinden) → küçük evrişimli ağ; yüz noktası/katsayı özeti (52) + baş duruşu (7) → küçük ağ;
birleşip ekrandaki noktayı (0-1, pencereye göre) tahmin eder.
Değerlendirme: kişiler 5 gruba ayrılır; her grup için model diğer 4 grupla eğitilir, o gruptaki kişilerde ölçülür (kişi eğitimde yok).
Her test kişisi için:
  (a) kalibrasyonsuz: genel model doğrudan;
  (b) 5 nokta: kişinin 5 bakarak noktasıyla (köşeler + orta) genel modelin çıkışına küçük doğrusal düzeltme;
  (c) yalnız 5 nokta (genel model yok): aynı 5 noktayla sıfırdan ridge — bugünkü kişiye özel yaklaşımın en az veriyle hâli.
Hepsi aynı ölçüm karelerinde (o 5 noktaya ait olmayan bütün kareler) ölçülür. Hata: piksel (testin penceresi) ve ekran genişliğinin %'si.

Çalıştırma: python egitim_demo.py [--npz outputs/egitim/egitim_20261210.npz] [--tur 8]
"""
import argparse
import glob
import json
import os
import time

import numpy as np
import torch
from torch import nn

KOSE5 = np.array([[0.1, 0.1], [0.9, 0.1], [0.5, 0.5], [0.1, 0.9], [0.9, 0.9]])


class Model(nn.Module):
    def __init__(self, n_geo):
        super().__init__()
        self.goz = nn.Sequential(   # girdi: 2 kanal (sol, sağ göz) × 20 × 40
            nn.Conv2d(2, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),     # 10×20
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),    # 5×10
            nn.Conv2d(32, 48, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d((2, 4)), nn.Flatten())   # 384
        self.geo = nn.Sequential(nn.Linear(n_geo, 64), nn.ReLU())
        self.bas = nn.Sequential(nn.Linear(384 + 64, 128), nn.ReLU(), nn.Dropout(0.2), nn.Linear(128, 2))

    def forward(self, g, x):
        return self.bas(torch.cat([self.goz(g), self.geo(x)], 1))


def hazirla(D):
    """Kullanılabilir kareler: göz özniteliği var, gözler açık, hedefe en az 300 ms bakılmış (yerleşme), pencere biliniyor."""
    n = len(D["kisi"])
    re_i = D["re_i"]
    var = np.zeros(n, bool); var[re_i] = True
    yer = np.full(n, -1); yer[re_i] = np.arange(len(re_i))
    yas = D["hedef_yas_ms"]
    ok = var & np.isfinite(D["hedef_n"]).all(1) & ~(np.isfinite(D["ac"]) & (D["ac"] < 0.12)) & (~np.isfinite(yas) | (yas >= 300))
    idx = np.where(ok)[0]
    R = D["re"][yer[idx]].astype(np.float32)
    goz = R[:, 52:].reshape(-1, 2, 20, 40)
    goz = (goz - goz.mean((2, 3), keepdims=True)) / (goz.std((2, 3), keepdims=True) + 1e-3)   # her kesit kendi parlaklığına göre
    p3 = np.nan_to_num(D["p3"][idx].astype(np.float32))
    geo = np.concatenate([R[:, :52], p3], 1)
    return idx, goz.astype(np.float32), geo, D["hedef_n"][idx].astype(np.float32)


def egit(goz, geo, y, tur, tohum=0):
    torch.manual_seed(tohum)
    ort, ss = geo.mean(0), geo.std(0) + 1e-3
    m = Model(geo.shape[1])
    opt = torch.optim.AdamW(m.parameters(), 2e-3, weight_decay=1e-4)
    G, X, Y = torch.from_numpy(goz), torch.from_numpy((geo - ort) / ss), torch.from_numpy(y)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, total_steps=tur * ((len(Y) + 255) // 256))
    for _ in range(tur):
        m.train()
        for b in torch.randperm(len(Y)).split(256):
            opt.zero_grad()
            kayip = nn.functional.smooth_l1_loss(m(G[b], X[b]), Y[b], beta=0.05)
            kayip.backward(); opt.step(); sched.step()
    m.eval()
    return m, ort, ss


def tahmin(m, ort, ss, goz, geo):
    with torch.no_grad():
        return torch.cat([m(torch.from_numpy(goz[b]), torch.from_numpy((geo[b] - ort) / ss)) for b in np.array_split(np.arange(len(geo)), max(1, len(geo) // 2048))]).numpy()


def ridge(X, Y, lam):
    X1 = np.c_[X, np.ones(len(X))]
    A = X1.T @ X1 + lam * np.eye(X1.shape[1]); A[-1, -1] -= lam
    return np.linalg.solve(A, X1.T @ Y)


def bes_nokta(D, idx_kisi, A):
    """Kişinin bakarak (yoksa herhangi) hedeflerinden köşelere + ortaya en yakın 5 farklı hedef: (aşama, hedef no) listesi."""
    asama = D["asama"][idx_kisi]; hn = D["hedef_n"][idx_kisi]; no = D["hedef_no"][idx_kisi]; test = D["test"][idx_kisi]
    bak = A.index("bakarak") if "bakarak" in A else -1
    sec = asama == bak if (asama == bak).sum() > 50 else np.ones(len(asama), bool)
    hedefler = {}
    for t, a, h, xy in zip(test[sec], asama[sec], no[sec], hn[sec]):
        hedefler.setdefault((t, a, h), xy)
    anahtar = list(hedefler); xy = np.array([hedefler[k] for k in anahtar])
    secilen = []
    for k in KOSE5:
        sira = np.argsort(np.linalg.norm(xy - k, axis=1))
        secilen.append(next(anahtar[j] for j in sira if anahtar[j] not in secilen))
    return set(secilen)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", default=sorted(glob.glob(os.path.join("outputs", "egitim", "egitim_*.npz")))[-1])
    ap.add_argument("--tur", type=int, default=8)
    ap.add_argument("--grup", type=int, default=5)
    a = ap.parse_args()
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    t0 = time.time()
    D = dict(np.load(a.npz))
    A = json.load(open(a.npz.replace(".npz", ".json"), encoding="utf-8"))
    ASAMA, kosul_ad = A["asama_kodlari"], A["kosul_sutunlari"]
    idx, goz, geo, y = hazirla(D)
    kisi = D["kisi"][idx]
    pen = D["kosul"][idx][:, [kosul_ad.index("pencere_w"), kosul_ad.index("pencere_h")]]
    kisiler = np.unique(kisi)
    rng = np.random.default_rng(0); grup = {k: g % a.grup for g, k in enumerate(rng.permutation(kisiler))}
    print(f"{len(idx)} kare, {len(kisiler)} kişi kaydı, {a.grup} grup, {a.tur} tur; veri {time.time() - t0:.0f} sn")
    sonuc = []
    for g in range(a.grup):
        egitim = np.array([grup[k] != g for k in kisi])
        t1 = time.time()
        m, ort, ss = egit(goz[egitim], geo[egitim], y[egitim], a.tur, g)
        P = tahmin(m, ort, ss, goz, geo)
        for k in [k for k in kisiler if grup[k] == g]:
            ik = np.where(kisi == k)[0]
            secilen = bes_nokta(D, idx[ik], ASAMA)
            anahtar = list(zip(D["test"][idx[ik]], D["asama"][idx[ik]], D["hedef_no"][idx[ik]]))
            kal = np.array([an in secilen for an in anahtar]); olc = ~kal
            if kal.sum() < 5 or olc.sum() < 20:
                continue
            Y, Pk, w = y[ik], P[ik], pen[ik]
            hata = lambda T: np.median(np.linalg.norm((T[olc] - Y[olc]) * w[olc], axis=1))   # noqa: E731
            yuzde = lambda T: 100 * np.median(np.linalg.norm(T[olc] - Y[olc], axis=1))       # noqa: E731
            W5 = ridge(Pk[kal], Y[kal], 1e-2)                     # (b) genel model + 5 noktayla doğrusal düzeltme
            B = np.c_[Pk, np.ones(len(Pk))] @ W5
            Xk = np.c_[goz[ik].reshape(len(ik), -1), (geo[ik] - ort) / ss]   # (c) yalnız 5 nokta: ham özniteliklerden ridge
            W0 = ridge(Xk[kal], Y[kal], 10.0)
            C = np.c_[Xk, np.ones(len(Xk))] @ W0
            sonuc.append({"kisi": int(k), "ad": A["kisiler"][int(k)]["ad"], "olcum_kare": int(olc.sum()),
                          "kalibrasyonsuz_px": round(float(hata(Pk)), 1), "bes_nokta_px": round(float(hata(B)), 1), "yalniz_5_nokta_px": round(float(hata(C)), 1),
                          "kalibrasyonsuz_yuzde": round(float(yuzde(Pk)), 1), "bes_nokta_yuzde": round(float(yuzde(B)), 1), "yalniz_5_nokta_yuzde": round(float(yuzde(C)), 1)})
        print(f"grup {g + 1}/{a.grup}: {egitim.sum()} karede eğitildi, {time.time() - t1:.0f} sn")
    med = {k: float(np.median([s[k] for s in sonuc])) for k in sonuc[0] if k.endswith(("_px", "_yuzde"))}
    ozet = {"npz": a.npz, "kare": int(len(idx)), "kisi_kaydi": int(len(kisiler)), "grup": a.grup, "tur": a.tur, "sure_sn": round(time.time() - t0),
            "medyan": med, "kisiler": sonuc,
            "not": "Kişi = kişi kaydı (38); aynı gerçek kişi birden çok kayıtta olabileceği için kalibrasyonsuz sonuç iyimser olabilir."}
    cikti = a.npz.replace(".npz", "_demo.json")
    with open(cikti, "w", encoding="utf-8") as f:
        json.dump(ozet, f, ensure_ascii=False, indent=1)
    print(json.dumps(med, ensure_ascii=False))
    print(f"→ {cikti} ({ozet['sure_sn']} sn)")


if __name__ == "__main__":
    main()
