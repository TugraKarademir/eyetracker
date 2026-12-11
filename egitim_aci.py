"""Açı hedefli eğitim denemesi (11.12, kullanıcı isteği: "2'yi dene").

Şimdiki ODAK ekranın oranını (0-1) tahmin eder. Burada model bakışın YÖNÜNÜ tahmin eder: hedefin kameraya göre
santimetre cinsinden konumu / kişinin kameraya uzaklığı (= açının tanjantı). Ekrandaki noktaya geri çevirmek için
ekranın inç bilgisi ve uzaklık kullanılır; böylece model ekran boyundan ve uzaklıktan bağımsız bir şey öğrenir.

Varsayımlar (koda yazılı, sonuçla birlikte raporlanır):
  - kamera ekranın üst kenarının ortasında (kamera_konum 41 testin yalnız 16'sında kayıtlı);
  - pencere ekranın sol üstünde: yalnız pencere = ekran (tam ekran) kareleri kullanılır;
  - uzaklık = p3 dist (cm), gaze.js'in yüz modelinden.
Yalnız ekran_inc kayıtlı testler kullanılır (eksik inç tahminle doldurulmaz). İki yöntem AYNI karelerde, AYNI kişi gruplarıyla,
AYNI tur sayısıyla eğitilir; ölçüm kişi dışarıda (o kişiler eğitimde yok), hata ekran pikselinde.

Yalnız outputs/egitim/*.npz okunur. Çıktı: outputs/egitim/<npz adı>_aci.json
Çalıştırma: python egitim_aci.py [--tur 12] [--grup 5]
"""
import argparse
import glob
import json
import os
import time

import numpy as np
import torch

from egitim_demo import egit, hazirla, tahmin


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", default=sorted(glob.glob(os.path.join("outputs", "egitim", "egitim_*[0-9].npz")))[-1])
    ap.add_argument("--tur", type=int, default=12)
    ap.add_argument("--grup", type=int, default=5)
    a = ap.parse_args()
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    t0 = time.time()
    D = dict(np.load(a.npz))
    A = json.load(open(a.npz.replace(".npz", ".json"), encoding="utf-8"))
    ks = A["kosul_sutunlari"]
    idx, goz, geo, y = hazirla(D)
    K = D["kosul"][idx]
    col = lambda ad: K[:, ks.index(ad)]   # noqa: E731
    W, H, pw, ph, inc = col("ekran_w"), col("ekran_h"), col("pencere_w"), col("pencere_h"), col("ekran_inc")
    dist = D["p3"][idx][:, 3].astype(np.float64)
    hp = D["hedef_px"][idx].astype(np.float64)
    ok = np.isfinite(inc) & (pw == W) & (ph == H) & np.isfinite(dist) & (dist > 15) & np.isfinite(hp).all(1)
    print(f"kullanılabilir {ok.sum()} / {len(idx)} kare (inç kayıtlı + tam ekran + uzaklık var)")
    idx, goz, geo, y, W, H, inc, dist, hp = idx[ok], goz[ok], geo[ok], y[ok], W[ok], H[ok], inc[ok], dist[ok], hp[ok]
    cm_px = 2.54 * inc / np.hypot(W, H)                       # 1 CSS pikseli kaç cm
    tan = np.c_[(hp[:, 0] - W / 2) * cm_px / dist, hp[:, 1] * cm_px / dist].astype(np.float32)   # kamera üst orta
    geri = lambda T: np.c_[T[:, 0] * dist / cm_px + W / 2, T[:, 1] * dist / cm_px]                # noqa: E731
    assert np.abs(geri(tan) - hp).max() < 1e-2
    oran_px = lambda T: T * np.c_[W, H]                                                           # noqa: E731

    kisi = D["kisi"][idx]
    kisiler = np.unique(kisi)
    rng = np.random.default_rng(0); grup = {k: g % a.grup for g, k in enumerate(rng.permutation(kisiler))}
    print(f"{len(kisiler)} kişi kaydı, {len(np.unique(D['test'][idx]))} test, {a.grup} grup, {a.tur} tur")
    Po, Pa = np.zeros_like(y), np.zeros_like(tan)
    for g in range(a.grup):
        e = np.array([grup[k] != g for k in kisi]); t = ~e
        t1 = time.time()
        m, ort, ss = egit(goz[e], geo[e], y[e], a.tur, g); Po[t] = tahmin(m, ort, ss, goz[t], geo[t])
        m, ort, ss = egit(goz[e], geo[e], tan[e], a.tur, g); Pa[t] = tahmin(m, ort, ss, goz[t], geo[t])
        print(f"grup {g + 1}/{a.grup}: {t.sum()} ölçüm karesi, {time.time() - t1:.0f} sn", flush=True)
    ho = np.linalg.norm(oran_px(Po) - hp, axis=1)
    ha = np.linalg.norm(geri(Pa) - hp, axis=1)
    kisi_sonuc = []
    for k in kisiler:
        i = kisi == k
        kisi_sonuc.append({"kisi": int(k), "kare": int(i.sum()), "inc": float(np.median(inc[i])),
                           "oran_px": float(np.median(ho[i])), "aci_px": float(np.median(ha[i]))})
    kazanan = sum(r["aci_px"] < r["oran_px"] for r in kisi_sonuc)
    ekranlar = {}
    for v in np.unique(inc):
        i = inc == v
        ekranlar[f"{v:g}"] = {"kare": int(i.sum()), "oran_px": float(np.median(ho[i])), "aci_px": float(np.median(ha[i]))}
    sonuc = {"npz": os.path.basename(a.npz), "tur": a.tur, "grup": a.grup, "kare": int(len(idx)), "kisi_kaydi": int(len(kisiler)),
             "varsayim": "kamera üst orta; tam ekran kareleri; uzaklık p3 dist; yalnız inç kayıtlı testler",
             "medyan_px": {"oran (şimdiki ODAK)": float(np.median(ho)), "aci": float(np.median(ha))},
             "medyan_yuzde_genislik": {"oran": float(100 * np.median(ho / W)), "aci": float(100 * np.median(ha / W))},
             "aci_daha_iyi_kisi": f"{kazanan}/{len(kisi_sonuc)}", "ekran_inc": ekranlar, "kisiler": kisi_sonuc,
             "sure_sn": round(time.time() - t0)}
    yol = a.npz.replace(".npz", "_aci.json")
    json.dump(sonuc, open(yol, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: sonuc[k] for k in ("medyan_px", "medyan_yuzde_genislik", "aci_daha_iyi_kisi", "ekran_inc")}, ensure_ascii=False, indent=1))
    print(f"→ {yol} ({sonuc['sure_sn']} sn)")


if __name__ == "__main__":
    main()
