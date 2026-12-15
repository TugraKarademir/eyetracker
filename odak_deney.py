"""ODAK deneyleri (14.12, kullanıcı isteği: "baş hareketi ve ışığın azalıp artmasında sorun oluyor").

Deneyler (odak_egit.py --deney <kod> ile çalışır; her biri yeni sürüm olarak dışa aktarılır):
  temel                 mevcut yöntem (egitim_demo.egit); yalnız ölçüm aynı genişletilmiş ölçümle
  kisi_kodu             kişi kodu (4 boyut) + (dx, dy) sapma (Chen & Shi 2020 sapma ayrıştırma, Lindén 2019 SPAZE fikri).
                        Eğitimde kişi kaydı başına öğrenilir; kullanımda kod 0 (kalibrasyonsuz) ya da birkaç noktadan çözülür
                        (ağ sabit, yalnız kod/sapma: coz()).
  belirsizlik_tiklama   çıktıya varyans (heteroskedastik Gauss NLL, β-NLL β=0.5, ortalamaya smooth-L1 de eklenir) +
                        tıklamalarla çevrim içi sapma düzeltmesi (karenin ağırlığı 1/varyans).
  cogaltma              göz kesitine ışık çoğaltması (parlaklık, kontrast, gama, tek taraflı gölge, gürültü, bulanıklık) +
                        ±2 px kaydırma, küçük döndürme/ölçek; aynı karenin iki çoğaltması arasında tutarlılık kaybı;
                        baş turu karelerine 2 kat ağırlık.
  kisi_kodu+cogaltma    ikisi birlikte.

Ölçüm (olc_deney): kişi dışarıda, odak_egit.olc ile aynı 5 grup (aynı karıştırma tohumu), her grupta 1 model.
  toplam medyan: kişinin bütün karelerinde medyan px, kişilerin medyanı (odak_egit.olc ile aynı; 230 px ile karşılaştırılabilir)
  nokta: kişinin bakarak aşamasındaki 9 hedeften 0/1/3/9'u ile kod/sapma çözülür; bu 9 hedefin kareleri ölçümden çıkarılır
         (her nokta sayısı AYNI karelerde ölçülür).
  baş kovaları: kişinin bakarak aşamasındaki medyan yaw/pitch'ine göre açı farkı hypot(Δyaw, Δpitch): 0-5°, 5-10°, 10°+.
  ışık kovaları: göz kesitinin (re içindeki 2×40×20, 0-1) ham ortalaması; bütün karelerin üçte birlik eşikleriyle
                 düşük/orta/yüksek. Ayrıca ışık değişimi: kişinin bakarak medyanına oranı <0.85 / 0.85-1.15 / >1.15.
  tıklama: kişinin düzeltme/kontrol hedefleri zaman sırasıyla "tıklama"; her tıklamadan sonra kod/sapma yeniden çözülür,
           sonraki kareler o anki kod/sapmayla ölçülür.
  belirsizlik (varyans çıktısı varsa): en belirsiz kareler ayıklanınca medyan hata.
Hiçbir şey data/ ya da test_kayitlari/ içine yazılmaz.
"""
import time

import numpy as np
import torch
from torch import nn

from egitim_demo import Model, egit

DENEYLER = {
    "temel": {"ad": "Temel", "kod": 0, "varyans": False, "cogaltma": False,
              "aciklama": "Mevcut yöntem: göz kesiti + yüz/baş sayılarından tek ağ, kalibrasyonsuz."},
    "kisi_kodu": {"ad": "Kişi kodu", "kod": 4, "varyans": False, "cogaltma": False,
                  "aciklama": "Kişi farkı 4 sayılık kod ve sabit sapmaya ayrılır; kalibrasyonsuz kod 0, tıklamalar kodu çözer."},
    "belirsizlik_tiklama": {"ad": "Belirsizlik + tıklama", "kod": 0, "varyans": True, "cogaltma": False,
                            "aciklama": "Model her tahmine güven (varyans) verir; tıklamalarla sapma çevrim içi düzeltilir."},
    "cogaltma": {"ad": "Işık çoğaltma", "kod": 0, "varyans": False, "cogaltma": True,
                 "aciklama": "Göz kesitleri eğitimde yapay ışık/gölge/kaydırmayla çoğaltılır; baş turu karelerine fazla ağırlık."},
    "kisi_kodu+cogaltma": {"ad": "Kişi kodu + ışık çoğaltma", "kod": 4, "varyans": False, "cogaltma": True,
                           "aciklama": "Kişi kodu ve sapma ayrıştırması ile ışık/kaydırma çoğaltması birlikte."},
}
TIKLAMA_ASAMA = ("duzeltme", "kontrol", "beyaz_kontrol", "koyu_kontrol")
NOKTA_ASAMA = ("bakarak", "duzeltme")
IZGARA9 = np.array([[x, y] for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)])
UCGEN3 = np.array([[0.5, 0.15], [0.15, 0.85], [0.85, 0.85]])
BAS_KOVA = ((0, 5, "0-5"), (5, 10, "5-10"), (10, 1e9, "10+"))
ISIK_DEGISIM = ((0, 0.85, "azalmis"), (0.85, 1.15, "ayni"), (1.15, 1e9, "artmis"))
TIK_KOVA = ((0, 1, "0"), (1, 2, "1"), (2, 4, "2-3"), (4, 10, "4-9"), (10, 10 ** 6, "10+"))


# ---------------------------------------------------------------- model
class OdakAg(nn.Module):
    """egitim_demo.Model ile aynı katman adları (goz.*, geo.*, bas.*): kod > 0 ise kod bas.0 girdisine eklenir,
    varyans ise bas.3 dört çıktı verir [x, y, log σ²x, log σ²y]. kod=0, varyans=False iken Model'in aynısı."""

    def __init__(self, n_geo, kod=0, varyans=False):
        super().__init__()
        self.kod_n, self.varyans = kod, varyans
        self.goz = nn.Sequential(
            nn.Conv2d(2, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 48, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d((2, 4)), nn.Flatten())
        self.geo = nn.Sequential(nn.Linear(n_geo, 64), nn.ReLU())
        self.bas = nn.Sequential(nn.Linear(384 + 64 + kod, 128), nn.ReLU(), nn.Dropout(0.2), nn.Linear(128, 4 if varyans else 2))

    def forward(self, g, x, kod=None):
        z = torch.cat([self.goz(g), self.geo(x)], 1)
        if self.kod_n:
            z = torch.cat([z, kod if kod is not None else z.new_zeros(len(z), self.kod_n)], 1)
        return self.bas(z)


def kesit_norm(g):
    """Her göz kesiti kendi ortalaması/std'siyle (ddof=0, +1e-3): egitim_demo.hazirla ve odak_model.js ile aynı."""
    m = g.mean((2, 3), keepdim=True)
    return (g - m) / (g.std((2, 3), unbiased=False, keepdim=True) + 1e-3)


def cogalt(g):
    """Ham göz kesitleri (B×2×20×40, 0-1) için ışık + geometri çoğaltması; her kesit ayrı rastgele."""
    B = g.shape[0]
    x = g.reshape(B * 2, 1, 20, 40)
    n = x.shape[0]
    u = lambda a, b: torch.empty(n, device=x.device).uniform_(a, b)   # noqa: E731
    aci, olcek = u(-5, 5) * np.pi / 180, u(0.95, 1.05)
    th = torch.zeros(n, 2, 3)
    th[:, 0, 0] = torch.cos(aci) / olcek; th[:, 0, 1] = -torch.sin(aci) / olcek
    th[:, 1, 0] = torch.sin(aci) / olcek; th[:, 1, 1] = torch.cos(aci) / olcek
    th[:, 0, 2] = u(-2, 2) * 2 / 40; th[:, 1, 2] = u(-1.5, 1.5) * 2 / 20
    x = nn.functional.grid_sample(x, nn.functional.affine_grid(th, x.shape, align_corners=False), padding_mode="border", align_corners=False)
    v = lambda t: t.view(n, 1, 1, 1)   # noqa: E731
    x = x.clamp(1e-4, 1) ** v(torch.exp(u(-0.5, 0.5)))                  # gama
    ort = x.mean((2, 3), keepdim=True)
    x = (x - ort) * v(u(0.6, 1.4)) + ort + v(u(-0.15, 0.15))            # kontrast, parlaklık
    yon = torch.randint(0, 4, (n,))                                       # tek taraflı gölge (yatay/dikey, iki yön)
    rx = torch.linspace(0, 1, 40).view(1, 1, 1, 40).expand(n, 1, 20, 40)
    ry = torch.linspace(0, 1, 20).view(1, 1, 20, 1).expand(n, 1, 20, 40)
    rampa = torch.where(v(yon == 0), rx, torch.where(v(yon == 1), 1 - rx, torch.where(v(yon == 2), ry, 1 - ry)))
    golge = v(u(0, 0.6) * (torch.rand(n) < 0.6).float())
    x = x * (1 - golge * rampa)
    bul = torch.rand(n) < 0.3                                             # hafif bulanıklık
    if bul.any():
        k = torch.tensor([1.0, 2.0, 1.0]); k = (k[:, None] * k[None, :]) / 16
        xb = nn.functional.conv2d(nn.functional.pad(x[bul], (1, 1, 1, 1), mode="replicate"), k.view(1, 1, 3, 3))
        x = x.clone(); x[bul] = xb
    x = x + torch.randn_like(x) * v(u(0, 0.03))                           # gürültü
    return x.clamp(0, 1).reshape(B, 2, 20, 40)


def _kayip(out, mu, Y, w, varyans):
    l = nn.functional.smooth_l1_loss(mu, Y, beta=0.05, reduction="none").mean(1)
    if varyans:   # β-NLL (Seitzer vd. 2022), β = 0.5
        lv = out[:, 2:4].clamp(-10, 1)
        var = lv.exp()
        nll = 0.5 * (lv + (Y - mu) ** 2 / var) * var.detach() ** 0.5
        l = l + nll.mean(1)
    return (l * w).sum() / w.sum()


def egit_deney(ham, geo, y, kisi_no, tur, tohum=0, kod=0, varyans=False, cogaltma=False, agirlik=None, kayit=None):
    """ham: N×2×20×40 ham göz kesiti (0-1, float32); kisi_no: 0..K-1 (kişi kodu için).
    Dönüş: model, ort, ss, {"kod": K×kod, "sapma": K×2} (kod yoksa boş)."""
    torch.manual_seed(tohum)
    ort, ss = geo.mean(0), geo.std(0) + 1e-3
    m = OdakAg(geo.shape[1], kod, varyans)
    n_kisi = int(kisi_no.max()) + 1 if len(kisi_no) else 1
    E_kod = nn.Embedding(n_kisi, max(kod, 1)); nn.init.normal_(E_kod.weight, 0, 0.1)
    E_sap = nn.Embedding(n_kisi, 2); nn.init.zeros_(E_sap.weight)
    gruplar = [{"params": m.parameters(), "weight_decay": 1e-4}]
    if kod:
        gruplar.append({"params": list(E_kod.parameters()) + list(E_sap.parameters()), "weight_decay": 0.0})
    opt = torch.optim.AdamW(gruplar, 2e-3)
    G, X, Y = torch.from_numpy(ham), torch.from_numpy((geo - ort) / ss), torch.from_numpy(y)
    Kn = torch.from_numpy(kisi_no.astype(np.int64))
    W = torch.from_numpy((agirlik if agirlik is not None else np.ones(len(y))).astype(np.float32))
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, total_steps=tur * ((len(Y) + 255) // 256))
    for t in range(tur):
        m.train(); t1 = time.time()
        for b in torch.randperm(len(Y)).split(256):
            opt.zero_grad()
            ceza, kv, dv = 0.0, None, 0.0
            if kod:
                tut = (torch.rand(len(b)) >= 0.25).float()[:, None]   # %25 kod düşürme: kod 0 (kalibrasyonsuz) da öğrenilir
                kv, dv = E_kod(Kn[b]) * tut, E_sap(Kn[b]) * tut
                ceza = 0.01 * ((kv ** 2).sum(1).mean() + (dv ** 2).sum(1).mean())
            if cogaltma:
                o1 = m(kesit_norm(cogalt(G[b])), X[b], kv); o2 = m(kesit_norm(cogalt(G[b])), X[b], kv)
                mu1, mu2 = o1[:, :2] + dv, o2[:, :2] + dv
                kayip = 0.5 * (_kayip(o1, mu1, Y[b], W[b], varyans) + _kayip(o2, mu2, Y[b], W[b], varyans)) \
                    + 10.0 * ((mu1 - mu2) ** 2).sum(1).mean()
            else:
                o1 = m(kesit_norm(G[b]), X[b], kv)
                kayip = _kayip(o1, o1[:, :2] + dv, Y[b], W[b], varyans)
            (kayip + ceza).backward(); opt.step(); sched.step()
        if kayit:
            kayit(f"      tur {t + 1}/{tur}: {time.time() - t1:.0f} sn")
    m.eval()
    kisi_param = {"kod": E_kod.weight.detach().numpy()[:, :kod].astype(np.float64),
                  "sapma": E_sap.weight.detach().numpy().astype(np.float64)} if kod else {}
    return m, ort, ss, kisi_param


# ---------------------------------------------------------------- tahmin ve kişi çözümü
def ag_parca(m):
    """Çözücünün ihtiyacı: bas.0'ın kod sütunları (128×K), bas.3 (çıktı×128) ve sapması."""
    W0 = m.bas[0].weight.detach().numpy().astype(np.float64)
    K = W0.shape[1] - 448
    return {"Wc": W0[:, 448:], "W3": m.bas[3].weight.detach().numpy().astype(np.float64),
            "b3": m.bas[3].bias.detach().numpy().astype(np.float64), "K": K}


def ozellik(m, ort, ss, ham, geo):
    """Her kare için bas.0 ön aktivasyonu (kod katkısı hariç, 128). ham: ham kesit (normalize edilmemiş)."""
    W0, b0 = m.bas[0].weight.detach(), m.bas[0].bias.detach()
    out = []
    with torch.no_grad():
        for b in np.array_split(np.arange(len(geo)), max(1, len(geo) // 2048)):
            g = kesit_norm(torch.from_numpy(np.ascontiguousarray(ham[b])))
            z = torch.cat([m.goz(g), m.geo(torch.from_numpy((geo[b] - ort) / ss))], 1)
            out.append(z @ W0[:, :448].T + b0)
    return torch.cat(out).numpy().astype(np.float64)


def cikis(pre, parca, kod=None, sapma=None):
    """Ön aktivasyon → [μx, μy] (+ sapma) ve varsa σ² (N×2)."""
    h = pre if not parca["K"] or kod is None else pre + kod @ parca["Wc"].T
    o = np.maximum(h, 0) @ parca["W3"].T + parca["b3"]
    mu = o[:, :2] + (0 if sapma is None else sapma)
    var = np.exp(np.clip(o[:, 2:4], -10, 1)) if o.shape[1] == 4 else None
    return mu, var


SAPMA_VAR_EN_AZ = 0.01   # kişi sapması önsel varyansının alt sınırı (σ ≈ pencerenin %10'u); bkz. kisi_onsel


def kisi_onsel(pre, parca, y, kisi, kisi_param):
    """Kişi çözümü önseli eğitim kişilerinden: s2 = kişi içi kalıntı (|r - kişi ortalaması|²), sapma_var = kişi ortalama
    kalıntısının varyansı (kod 0'da), kod_var = öğrenilen kodların varyansı.
    14.12: eğitim kişilerinde ağ kişileri ezberlediği için örnek içi sapma varyansı çok küçük çıkıyor ve çözümü sıfıra
    bastırıyordu (temel, 9 nokta: 223,6 → 223,4 px). Bu yüzden sapma_var en az SAPMA_VAR_EN_AZ (sabit, deneye göre ayarlanmadı)."""
    mu, _ = cikis(pre, parca)
    r = mu - y
    ks = np.unique(kisi)
    ortr = np.array([r[kisi == k].mean(0) for k in ks])
    ic = np.concatenate([r[kisi == k] - r[kisi == k].mean(0) for k in ks])
    o = {"s2": float((ic ** 2).sum(1).mean()), "sapma_var": [float(v) for v in np.maximum(ortr.var(0), SAPMA_VAR_EN_AZ)]}
    o["kod_var"] = [float(v) for v in np.maximum(kisi_param["kod"].var(0), 1e-4)] if kisi_param else []
    return o


def coz(pre, parca, T, onsel, m_hedef, w=None, adim=300, lr=0.03):
    """Ağ sabit; yalnız kişi kodu (K) ve sapma (2) çözülür (MAP, Adam). static/odak_model.js Odak.coz ile aynı algoritma.
    Kayıp: Σ w|μ+d-T|²/Σw + Σ s2/(m·kod_var)·c² + Σ s2/(m·sapma_var)·d²  (m = farklı hedef/tıklama sayısı)."""
    K = parca["K"]
    w = np.ones(len(T)) if w is None else np.asarray(w, np.float64)
    w = w / w.sum()
    m_hedef = max(1, m_hedef)
    ac = np.array([onsel["s2"] / (m_hedef * v) for v in onsel["kod_var"][:K]]) if K else np.zeros(0)
    ad = np.array([onsel["s2"] / (m_hedef * v) for v in onsel["sapma_var"]])
    c, d = np.zeros(K), np.zeros(2)
    m1c, v1c, m1d, v1d = np.zeros(K), np.zeros(K), np.zeros(2), np.zeros(2)
    W3 = parca["W3"][:2]; b3 = parca["b3"][:2]; Wc = parca["Wc"]
    for t in range(1, adim + 1):
        h = pre + c @ Wc.T if K else pre
        a = np.maximum(h, 0)
        r = a @ W3.T + b3 + d - T
        go = 2 * w[:, None] * r
        gd = go.sum(0) + 2 * ad * d
        m1d = 0.9 * m1d + 0.1 * gd; v1d = 0.999 * v1d + 0.001 * gd ** 2
        d = d - lr * (m1d / (1 - 0.9 ** t)) / (np.sqrt(v1d / (1 - 0.999 ** t)) + 1e-8)
        if K:
            gh = (go @ W3) * (h > 0)
            gc = gh.sum(0) @ Wc + 2 * ac * c
            m1c = 0.9 * m1c + 0.1 * gc; v1c = 0.999 * v1c + 0.001 * gc ** 2
            c = c - lr * (m1c / (1 - 0.9 ** t)) / (np.sqrt(v1c / (1 - 0.999 ** t)) + 1e-8)
    return c, d


# ---------------------------------------------------------------- ölçüm yardımcıları
def kova_medyan(hata, etiket, kisi, kovalar, en_az=10):
    """Her kovada: kişi başına medyan (en az en_az kare), kişilerin medyanı."""
    out = {}
    for ad in kovalar:
        s = (etiket == ad) & np.isfinite(hata)
        km = [float(np.median(hata[s & (kisi == k)])) for k in np.unique(kisi[s]) if (s & (kisi == k)).sum() >= en_az]
        out[ad] = {"medyan_px": round(float(np.median(km)), 1) if km else None, "kisi": len(km), "kare": int(s.sum())}
    return out


def kova_etiket(deger, sinirlar):
    e = np.full(len(deger), "", dtype=object)
    for a, b, ad in sinirlar:
        e[(deger >= a) & (deger < b)] = ad
    return e


def zaman_anahtari(D, idx, A):
    """Kişi içi zaman sırası: (test, ep - testin ilk ep'i). ep yoksa (eski testler) aşama sırası × 1e7 + t_ms; aşama sırası
    ep'i olan testlerden (aşamanın ilk karesine göre) çıkarılır."""
    test, asama, ep, tms = D["test"][idx], D["asama"][idx], D["ep"][idx], D["t_ms"][idx]
    bas = {}
    for t in np.unique(test[np.isfinite(ep)]):
        s = (test == t) & np.isfinite(ep)
        sira = sorted(np.unique(asama[s]), key=lambda a: ep[s & (asama == a)].min())
        for r, a in enumerate(sira):
            bas.setdefault(int(a), []).append(r)
    rank = {a: float(np.median(v)) for a, v in bas.items()}
    z = np.empty(len(idx))
    for t in np.unique(test):
        s = test == t
        if np.isfinite(ep[s]).all():
            z[s] = ep[s] - ep[s].min()
        else:
            z[s] = np.array([rank.get(int(a), 99.0) for a in asama[s]]) * 1e7 + np.nan_to_num(tms[s])
    return test.astype(np.float64) * 1e13 + z


def nokta_hedefleri(anahtar, hn, asama, A):
    """Kişinin bakarak (yoksa düzeltme) hedeflerinden ızgaraya en yakın 9; 1 ve 3 nokta bu 9'un alt kümesi."""
    hed = {}
    for ad in NOKTA_ASAMA:
        if ad not in A:
            continue
        s = asama == A.index(ad)
        for i in np.where(s)[0]:
            hed.setdefault(anahtar[i], []).append(i)
        if len([k for k, v in hed.items() if len(v) >= 3]) >= 9:
            break
    hed = {k: v for k, v in hed.items() if len(v) >= 3}
    if len(hed) < 9:
        return None
    ad = list(hed); xy = np.array([hn[hed[k]].mean(0) for k in ad])
    dokuz = []
    for p in IZGARA9:
        dokuz.append(next(ad[j] for j in np.argsort(np.linalg.norm(xy - p, axis=1)) if ad[j] not in dokuz))
    xy9 = np.array([hn[hed[k]].mean(0) for k in dokuz])
    bir = [dokuz[int(np.argmin(np.linalg.norm(xy9 - [0.5, 0.5], axis=1)))]]
    uc = []
    for p in UCGEN3:
        uc.append(next(dokuz[j] for j in np.argsort(np.linalg.norm(xy9 - p, axis=1)) if dokuz[j] not in uc))
    return {"1": bir, "3": uc, "9": dokuz}, hed


def _med(v):
    v = [x for x in v if x is not None and np.isfinite(x)]
    return round(float(np.median(v)), 1) if v else None


# ---------------------------------------------------------------- ölçüm
def deney_egit(deney, ham, goz_n, geo, y, kisi, tur, tohum, bas_turu, kayit=None):
    """Deney koduna göre eğitir. Dönüş: model, ort, ss, kişi parametreleri."""
    ay = DENEYLER[deney]
    if deney == "temel":
        m, ort, ss = egit(goz_n, geo, y, tur, tohum=tohum)
        return m, ort, ss, {}
    _, kisi_no = np.unique(kisi, return_inverse=True)
    w = np.where(bas_turu, 2.0, 1.0) if ay["cogaltma"] else None
    return egit_deney(ham, geo, y, kisi_no, tur, tohum, ay["kod"], ay["varyans"], ay["cogaltma"], w, kayit)


def hazirla_ham(D):
    """egitim_demo.hazirla ile aynı kareler; ek olarak ham göz kesiti (normalize edilmemiş, 0-1)."""
    from egitim_demo import hazirla
    idx, goz_n, geo, y = hazirla(D)
    yer = np.full(len(D["kisi"]), -1); yer[D["re_i"]] = np.arange(len(D["re_i"]))
    ham = D["re"][yer[idx]][:, 52:].astype(np.float32).reshape(-1, 2, 20, 40)
    return idx, ham, goz_n, geo, y


def _yaz(s):
    print(s, flush=True)


def grup_modeli(onbellek, anahtar, egit_fn):
    """Ölçüm grubunun modeli: önbellekte varsa yüklenir (aynı deney/veri/tur/grup), yoksa eğitilip kaydedilir."""
    import os
    yol = os.path.join(onbellek, anahtar + ".pt") if onbellek else None
    if yol and os.path.exists(yol):
        v = torch.load(yol, weights_only=False)
        m = Model(len(v["ort"])) if v["temel"] else OdakAg(len(v["ort"]), v["kod"], v["varyans"])
        m.load_state_dict(v["durum"]); m.eval()
        return m, v["ort"], v["ss"], v["kp"]
    m, ort, ss, kp = egit_fn()
    if yol:
        os.makedirs(onbellek, exist_ok=True)
        torch.save({"durum": m.state_dict(), "ort": ort, "ss": ss, "kp": kp, "temel": not isinstance(m, OdakAg),
                    "kod": getattr(m, "kod_n", 0), "varyans": getattr(m, "varyans", False)}, yol + ".tmp")
        os.replace(yol + ".tmp", yol)
    return m, ort, ss, kp


def olc_deney(D, A, idx, ham, goz_n, geo, y, deney, tur, grup_n, kayit=_yaz, onbellek=None, veri_adi="veri"):
    t0 = time.time()
    AS, ks = A["asama_kodlari"], A["kosul_sutunlari"]
    kisi = D["kisi"][idx]; asama = D["asama"][idx]
    kos = D["kosul"][idx]
    pen = kos[:, [ks.index("pencere_w"), ks.index("pencere_h")]].astype(np.float64)
    anahtar = list(zip(D["test"][idx].tolist(), asama.tolist(), D["hedef_no"][idx].tolist()))
    hn = y.astype(np.float64)
    zaman = zaman_anahtari(D, idx, A)
    bas_turu = asama == (AS.index("bas_turu") if "bas_turu" in AS else -99)
    # cm: yalnız ekran_inc bilinen testler (ekran ve pencere CSS pikseli varsayımı)
    cm_px = np.full(len(idx), np.nan)
    if "ekran_inc" in ks and "ekran_w" in ks:
        inc = kos[:, ks.index("ekran_inc")]; ew, eh = kos[:, ks.index("ekran_w")], kos[:, ks.index("ekran_h")]
        cm_px = inc * 2.54 / np.hypot(ew, eh)
    # baş: kişinin bakarak medyanına göre
    p3 = D["p3"][idx].astype(np.float64)
    bak = asama == (AS.index("bakarak") if "bakarak" in AS else -99)
    bas_sap = np.full(len(idx), np.nan)
    isik = ham.reshape(len(idx), -1).mean(1).astype(np.float64)
    isik_oran = np.full(len(idx), np.nan)
    for k in np.unique(kisi):
        s = kisi == k; r = s & bak if (s & bak).sum() >= 10 else s
        ref = np.median(p3[r, :2], 0)
        bas_sap[s] = np.hypot(p3[s, 0] - ref[0], p3[s, 1] - ref[1])
        isik_oran[s] = isik[s] / max(np.median(isik[r]), 1e-6)
    esik = np.percentile(isik, [100 / 3, 200 / 3])
    isik_et = np.where(isik < esik[0], "dusuk", np.where(isik < esik[1], "orta", "yuksek")).astype(object)
    bas_et = kova_etiket(bas_sap, BAS_KOVA)
    deg_et = kova_etiket(isik_oran, ISIK_DEGISIM)

    kisiler = np.unique(kisi)
    rng = np.random.default_rng(0); grup = {kk: g % grup_n for g, kk in enumerate(rng.permutation(kisiler))}
    H0 = np.full(len(idx), np.nan)          # 0 nokta, bütün kareler
    H3 = np.full(len(idx), np.nan)          # 3 nokta, 9 kalibrasyon hedefi dışındaki kareler
    nokta = {n: {} for n in ("0", "1", "3", "9")}
    nokta_cm = {n: {} for n in ("0", "1", "3", "9")}
    Ht_g, Ht_0, Ht_n = np.full(len(idx), np.nan), np.full(len(idx), np.nan), np.full(len(idx), -1)
    belirsiz = {"100": [], "80": [], "50": [], "sira_iliski": []}
    varyans = DENEYLER[deney]["varyans"]
    for g in range(grup_n):
        e = np.array([grup[kk] != g for kk in kisi]); t = ~e
        t1 = time.time()
        m, ort, ss, kp = grup_modeli(onbellek, f"{veri_adi}_{deney}_t{tur}_g{g + 1}v{grup_n}", lambda: deney_egit(
            deney, ham[e], goz_n[e] if goz_n is not None else None, geo[e], y[e], kisi[e], tur, g * 100, bas_turu[e]))
        parca = ag_parca(m)
        onsel = kisi_onsel(ozellik(m, ort, ss, ham[e], geo[e]), parca, hn[e], kisi[e], kp)
        ti = np.where(t)[0]
        pre = ozellik(m, ort, ss, ham[ti], geo[ti])
        mu0, var0 = cikis(pre, parca)
        H0[ti] = np.linalg.norm((mu0 - hn[ti]) * pen[ti], axis=1)
        for k in np.unique(kisi[ti]):
            j = np.where(kisi[ti] == k)[0]; ik = ti[j]
            Pk, Tk, wk = pre[j], hn[ik], pen[ik]
            # --- nokta
            sec = nokta_hedefleri([anahtar[i] for i in ik], Tk, asama[ik], AS)
            if sec is not None:
                setler, hed = sec
                kal9 = np.zeros(len(ik), bool)
                for an in setler["9"]:
                    kal9[hed[an]] = True
                olc_i = ~kal9
                if olc_i.sum() >= 20:
                    for n in ("0", "1", "3", "9"):
                        if n == "0":
                            c, d = np.zeros(parca["K"]), np.zeros(2)
                        else:
                            kal = np.concatenate([hed[an] for an in setler[n]])
                            c, d = coz(Pk[kal], parca, Tk[kal], onsel, len(setler[n]))
                        mu, _ = cikis(Pk, parca, c, d)
                        hp = np.linalg.norm((mu - Tk) * wk, axis=1)
                        nokta[n][int(k)] = float(np.median(hp[olc_i]))
                        cmk = cm_px[ik][olc_i]
                        if np.isfinite(cmk).all():
                            nokta_cm[n][int(k)] = (float(np.median(hp[olc_i] * cmk)), float(np.median(hp[olc_i])))
                        if n == "3":
                            H3[ik[olc_i]] = hp[olc_i]
            # --- tıklama benzetimi
            tik_s = np.isin(asama[ik], [AS.index(a) for a in TIKLAMA_ASAMA if a in AS])
            tiklar = {}
            for i in np.where(tik_s)[0]:
                tiklar.setdefault(anahtar[ik[i]], []).append(i)
            sira = sorted(tiklar.values(), key=lambda v: zaman[ik[v]].max())
            tz = [zaman[ik[v]].max() for v in sira]
            kac = np.searchsorted(np.array(tz), zaman[ik], side="left")   # bu kareden ÖNCE biten tıklama sayısı
            ww = None if var0 is None else 1.0 / var0[j].sum(1)
            Ht_0[ik] = H0[ik]; Ht_n[ik] = kac
            for s_n in range(len(sira) + 1):
                f = kac == s_n
                if not f.any():
                    continue
                if s_n == 0:
                    Ht_g[ik[f]] = H0[ik[f]]
                    continue
                kal = np.concatenate(sira[:s_n])
                c, d = coz(Pk[kal], parca, Tk[kal], onsel, s_n, None if ww is None else ww[kal])
                mu, _ = cikis(Pk[f], parca, c, d)
                Ht_g[ik[f]] = np.linalg.norm((mu - Tk[f]) * wk[f], axis=1)
            # --- belirsizlik
            if varyans:
                sd = np.hypot(np.sqrt(var0[j, 0]) * wk[:, 0], np.sqrt(var0[j, 1]) * wk[:, 1])
                h = H0[ik]; o = np.argsort(sd)
                for p in ("100", "80", "50"):
                    belirsiz[p].append(float(np.median(h[o[: max(1, int(len(o) * int(p) / 100))]])))
                belirsiz["sira_iliski"].append(float(np.corrcoef(np.argsort(np.argsort(sd)), np.argsort(np.argsort(h)))[0, 1]))
        kayit(f"   ölçüm grubu {g + 1}/{grup_n}: {time.time() - t1:.0f} sn")

    kisi_px = {int(k): float(np.median(H0[kisi == k])) for k in kisiler}
    oran = {int(k): float(100 * np.median((H0 / pen[:, 0])[kisi == k])) for k in kisiler}
    sonuc = {
        "yontem": f"kişi dışarıda, {grup_n} grup (odak_egit.olc ile aynı gruplar), 1 model, {tur} tur",
        "deney": deney,
        "medyan_px": float(np.median(list(kisi_px.values()))),
        "medyan_yuzde_genislik": float(np.median(list(oran.values()))),
        "kisi_px": kisi_px,
        "nokta_px": {n: _med(list(v.values())) for n, v in nokta.items()},
        "nokta_kisi": len(nokta["0"]),
        "nokta_notu": "bakarak aşamasının 9 hedefinden 1/3/9'u ile kod/sapma çözülür; bu 9 hedefin kareleri ölçülmez, her nokta sayısı aynı karelerde",
        "nokta_cm": {n: _med([a for a, _ in v.values()]) for n, v in nokta_cm.items()},
        "nokta_cm_ayni_kisiler_px": {n: _med([b for _, b in v.values()]) for n, v in nokta_cm.items()},
        "nokta_cm_kisi": len(nokta_cm["0"]),
        "bas_kovalari": kova_medyan(H0, bas_et, kisi, [b[2] for b in BAS_KOVA]),
        "bas_kovalari_3nokta": kova_medyan(H3, bas_et, kisi, [b[2] for b in BAS_KOVA]),
        "isik_kovalari": kova_medyan(H0, isik_et, kisi, ["dusuk", "orta", "yuksek"]),
        "isik_kovalari_3nokta": kova_medyan(H3, isik_et, kisi, ["dusuk", "orta", "yuksek"]),
        "isik_degisim_kovalari": kova_medyan(H0, deg_et, kisi, [b[2] for b in ISIK_DEGISIM]),
        "kova_notu": ("baş: kişinin bakarak medyan yaw/pitch'ine göre hypot(Δyaw, Δpitch) derece; ışık: göz kesitinin (re, 2×40×20) ham "
                      f"ortalaması, bütün karelerin üçte birlik eşikleri {esik[0]:.3f} / {esik[1]:.3f}; ışık değişimi: kişinin bakarak "
                      "medyanına oran. Her kovada kişi başına medyan (en az 10 kare), kişilerin medyanı."),
        "tiklama": {
            "kova": {ad: {"guncel_px": kova_medyan(Ht_g, kova_etiket(Ht_n, [(a, b, ad)]), kisi, [ad])[ad]["medyan_px"],
                          "guncellemesiz_px": kova_medyan(Ht_0, kova_etiket(Ht_n, [(a, b, ad)]), kisi, [ad])[ad]["medyan_px"],
                          "kisi": kova_medyan(Ht_g, kova_etiket(Ht_n, [(a, b, ad)]), kisi, [ad])[ad]["kisi"]}
                     for a, b, ad in TIK_KOVA},
            "en_az_1_tiklama_sonrasi": {"guncel_px": kova_medyan(Ht_g, np.where(Ht_n >= 1, "s", ""), kisi, ["s"])["s"]["medyan_px"],
                                        "guncellemesiz_px": kova_medyan(Ht_0, np.where(Ht_n >= 1, "s", ""), kisi, ["s"])["s"]["medyan_px"]},
            "notu": "düzeltme/kontrol hedefleri zaman sırasıyla tıklama; her tıklamadan sonra kod/sapma o ana kadarki tıklama kareleriyle "
                    "yeniden çözülür (varyans varsa ağırlık 1/σ²); kova = kareden önce biten tıklama sayısı",
        },
        "sure_sn": round(time.time() - t0),
    }
    if varyans:
        sonuc["belirsizlik"] = {"en_guvenli_yuzde_medyan_px": {p: _med(belirsiz[p]) for p in ("100", "80", "50")},
                                "sd_hata_sira_iliskisi_medyan": round(float(np.nanmedian(belirsiz["sira_iliski"])), 3) if belirsiz["sira_iliski"] else None,
                                "notu": "kişi başına en düşük σ'lı %100/%80/%50 kare tutulur (kalibrasyonsuz)"}
    return sonuc
