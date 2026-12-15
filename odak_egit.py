"""ODAK (Otomatik, Doğrudan, Anlık Konumlama) eğitim hattı (11.12, kullanıcı isteği: "veriler geldikçe birkaç eğitim yapabilelim").

Tek komut, her yeni veri geldiğinde:
    python odak_egit.py --yeni-veri
      1) test_kayitlari'ndan yeni eğitim dosyası (egitim_seti.py; kaynak kayıtlar yalnız okunur)
      2) kişi dışarıda ölçüm (ölçülen kişiler o turun eğitiminde yok)
      3) bütün veriyle eğitim
      4) yeni sürüm: static/odak/odak<N>.json (eski sürümler hiç silinmez, üzerine yazılmaz)
      5) static/odak/surumler.json ve outputs/egitim/odak_gecmis.json güncellenir, sürümler listelenir
Seçenekler:
    --k 3      topluluk: aynı veriyle (yalnız başlangıcı farklı) 3 model; tarayıcı tahminlerin ortalamasını alır
    --olcme    ölçümü atla (yalnız eğit + dışa aktar; hızlı)
    --tur 12   eğitim turu    --grup 5  ölçümde kişi grubu    --surum N  sürüm numarasını elle ver
    --deney X  deney (odak_deney.py): temel | kisi_kodu | belirsizlik_tiklama | cogaltma | kisi_kodu+cogaltma.
               Verilince genişletilmiş ölçüm yapılır (baş/ışık kovaları, 0/1/3/9 nokta, tıklama benzetimi);
               sonuç outputs/egitim/odak_deney_olcumleri.json'a da eklenir. Deneyler tek modelle (k=1) yapılır.
    --yalniz-olc  yalnız ölçüm (sürüm yazılmaz); ör. temel modeli aynı ölçümle yeniden ölçmek için
Model ve ön işleme egitim_demo.py ile aynıdır (Model, hazirla, egit). Tarayıcı tarafı: static/odak_model.js.
Sayfa (static/odak.html): ?surum= varsa o; yoksa surumler.json "etkin" (yönetim panelinde seçilir); yoksa "son"; o da yoksa 1.
"""
import argparse
import base64
import datetime
import glob
import json
import os
import subprocess
import sys
import time

import numpy as np
import torch

from egitim_demo import egit, hazirla, tahmin
import odak_deney

KOK = os.path.dirname(os.path.abspath(__file__))
ON_ISLEME = "re[52:] → 2×20×40 göz kesiti, her kesit kendi ortalaması/std'siyle (ddof=0, +1e-3); geo = re[:52] + p3 (NaN→0), (geo-ort)/ss"


def katmanlar(m):
    out = []
    for ad, t in m.state_dict().items():
        a = t.detach().cpu().numpy().astype("<f4")
        out.append({"ad": ad, "sekil": list(a.shape), "veri": base64.b64encode(a.tobytes()).decode()})
    return out


def disa_aktar(m, ort, ss, bilgi):
    """Model(ler)i JSON'a çevirir. m: tek model ya da model listesi (topluluk: hepsi aynı veriyle, aynı ort/ss)."""
    ms = m if isinstance(m, (list, tuple)) else [m]
    return {"ad": "ODAK", "acilim": "Otomatik, Doğrudan, Anlık Konumlama", **bilgi, "on_isleme": ON_ISLEME,
            "ort": [float(v) for v in ort], "ss": [float(v) for v in ss], "modeller": [{"katmanlar": katmanlar(x)} for x in ms]}


def topluluk_egit(goz, geo, y, tur, k, tohum0=0):
    """k model; ort/ss yalnız veriye bağlı olduğu için hepsinde aynı."""
    sonuc = [egit(goz, geo, y, tur, tohum=tohum0 + s) for s in range(max(1, k))]
    return [m for m, _, _ in sonuc], sonuc[0][1], sonuc[0][2]


def olc(D, A, idx, goz, geo, y, tur, k, grup_n):
    """Kişi dışarıda ölçüm: kişiler grup_n gruba; her grup için diğerleriyle k model, o gruptaki kişilerde ortalama tahmin.
    Hata: kişinin karelerinde medyan uzaklık (pencere pikseli), sonra kişilerin medyanı (egitim_demo.py ile aynı ölçü)."""
    ks = A["kosul_sutunlari"]
    kisi = D["kisi"][idx]
    pen = D["kosul"][idx][:, [ks.index("pencere_w"), ks.index("pencere_h")]]
    kisiler = np.unique(kisi)
    rng = np.random.default_rng(0); grup = {kk: g % grup_n for g, kk in enumerate(rng.permutation(kisiler))}
    P = np.zeros_like(y)
    for g in range(grup_n):
        e = np.array([grup[kk] != g for kk in kisi]); t = ~e
        t1 = time.time()
        ms, ort, ss = topluluk_egit(goz[e], geo[e], y[e], tur, k, tohum0=g * 100)
        P[t] = np.mean([tahmin(m, ort, ss, goz[t], geo[t]) for m in ms], 0)
        print(f"   ölçüm grubu {g + 1}/{grup_n}: {time.time() - t1:.0f} sn", flush=True)
    px = np.linalg.norm((P - y) * pen, axis=1); oran = np.linalg.norm(P - y, axis=1)
    kisi_px = {int(kk): float(np.median(px[kisi == kk])) for kk in kisiler}
    kisi_yuzde = [float(100 * np.median(oran[kisi == kk])) for kk in kisiler]
    return {"yontem": f"kişi dışarıda, {grup_n} grup, {k} model ortalaması, {tur} tur",
            "medyan_px": float(np.median(list(kisi_px.values()))), "medyan_yuzde_genislik": float(np.median(kisi_yuzde)), "kisi_px": kisi_px}


def json_oku(yol, bos):
    try:
        with open(yol, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return bos


def json_yaz(yol, veri, girinti: int | None = 1):
    gecici = yol + ".tmp"
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=girinti)
    os.replace(gecici, yol)


def deney_alanlari(kod):
    d = odak_deney.DENEYLER[kod]
    return {"deney": kod, "deney_ad": d["ad"], "aciklama": d["aciklama"]}


def surum_kaydet(a, n, ozet, olcum):
    """surumler.json: yeni sürüm eklenir; deney alanı olmayan eski sürümlere yalnız deney/deney_ad/aciklama (temel) eklenir,
    öbür alanlarına dokunulmaz; "son" en büyük sürüm; "etkin" (yönetim panelinde kullanıcı seçer) hiç değişmez."""
    sy = os.path.join(a.cikti, "surumler.json")
    surumler = json_oku(sy, {"son": None, "surumler": []})
    for s in surumler["surumler"]:
        if "deney" not in s:
            s.update(deney_alanlari("temel"))
    surumler["surumler"] = sorted([s for s in surumler["surumler"] if s.get("surum") != n] + [ozet], key=lambda s: s.get("surum", 0))
    surumler["son"] = max(s["surum"] for s in surumler["surumler"])
    json_yaz(sy, surumler)
    gecmis = json_oku(a.gecmis, [])
    gecmis.append({**ozet, "olcum": olcum})
    os.makedirs(os.path.dirname(a.gecmis), exist_ok=True)
    json_yaz(a.gecmis, gecmis)
    return surumler


def temel_olcum_bul(yol, npz, tur, grup):
    """Aynı veri/tur/grup ile yapılmış en son temel ölçüm (odak_deney_olcumleri.json)."""
    for r in reversed(json_oku(yol, [])):
        if r.get("deney") == "temel" and r.get("egitim_dosyasi") == npz and r.get("tur") == tur and r.get("grup") == grup:
            return r["olcum"]
    return None


def olcum_ozet(o):
    """Karşılaştırma için kısa özet (kişi listesi yok)."""
    if o is None:
        return None
    return {k: o[k] for k in ("medyan_px", "nokta_px", "bas_kovalari", "isik_kovalari", "isik_degisim_kovalari") if k in o} | \
        {"tiklama_1_sonrasi": o.get("tiklama", {}).get("en_az_1_tiklama_sonrasi")}


def deney_calistir(a):
    """--deney: genişletilmiş ölçüm (odak_deney.olc_deney) + bütün veriyle eğitim + yeni sürüm (--yalniz-olc yoksa)."""
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    t0 = time.time()
    ay = odak_deney.DENEYLER[a.deney]
    os.makedirs(a.cikti, exist_ok=True)
    n = yol = None
    if not a.yalniz_olc:
        n = a.surum if a.surum is not None else sonraki_surum(a.cikti)
        yol = os.path.join(a.cikti, f"odak{n}.json")
        if os.path.exists(yol):
            sys.exit(f"HATA: {yol} zaten var; eski sürümlerin üzerine yazılmaz (--surum ile başka numara verin)")
    if a.k != 1:
        print("not: deneyler tek modelle yapılır (k=1); --k yok sayıldı", flush=True)
    if a.yeni_veri:
        print("1) eğitim dosyası üretiliyor (egitim_seti.py)…", flush=True)
        subprocess.run([sys.executable, os.path.join(KOK, "egitim_seti.py")], cwd=KOK, check=True)
    npz = a.npz or sorted(glob.glob(os.path.join(KOK, "outputs", "egitim", "egitim_*[0-9].npz")))[-1]
    D = dict(np.load(npz))
    A = json.load(open(npz.replace(".npz", ".json"), encoding="utf-8"))
    idx, ham, goz_n, geo, y = odak_deney.hazirla_ham(D)
    if a.deney != "temel":
        goz_n = None   # bellek: yalnız temel normalize kesit kullanır
    kisi = D["kisi"][idx]
    kisi_n = int(len(np.unique(kisi)))
    print(f"deney {a.deney} ({ay['ad']}); veri: {os.path.basename(npz)}: {len(idx)} kare, {kisi_n} kişi kaydı", flush=True)
    olcum = None
    if not a.olcme:
        print(f"2) kişi dışarıda genişletilmiş ölçüm ({a.grup} grup, {a.tur} tur)…", flush=True)
        veri_adi = f"{os.path.splitext(os.path.basename(npz))[0]}_{os.path.getsize(npz)}"
        olcum = odak_deney.olc_deney(D, A, idx, ham, goz_n, geo, y, a.deney, a.tur, a.grup, onbellek=a.onbellek or None, veri_adi=veri_adi)
        print(f"   medyan {olcum['medyan_px']:.0f} px; nokta {olcum['nokta_px']}", flush=True)
        kayitlar = json_oku(a.olcum_dosyasi, [])
        kayitlar.append({"deney": a.deney, "tarih": datetime.datetime.now().isoformat(timespec="seconds"), "egitim_dosyasi": os.path.basename(npz),
                         "tur": a.tur, "grup": a.grup, "surum": n, "olcum": olcum})
        os.makedirs(os.path.dirname(a.olcum_dosyasi), exist_ok=True)
        json_yaz(a.olcum_dosyasi, kayitlar)
    if a.yalniz_olc:
        print(f"bitti ({time.time() - t0:.0f} sn); ölçüm → {a.olcum_dosyasi}")
        return None
    temel = None if a.deney == "temel" or olcum is None else temel_olcum_bul(a.olcum_dosyasi, os.path.basename(npz), a.tur, a.grup)
    if olcum is not None:
        olcum["temel_ayni_olcum"] = olcum_ozet(temel)

    print("3) bütün veriyle eğitim…", flush=True)
    bas_turu = D["asama"][idx] == (A["asama_kodlari"].index("bas_turu") if "bas_turu" in A.get("asama_kodlari", []) else -99)
    m, ort, ss, kp = odak_deney.deney_egit(a.deney, ham, goz_n, geo, y, kisi, a.tur, 1000, bas_turu)
    parca = odak_deney.ag_parca(m)
    onsel = odak_deney.kisi_onsel(odak_deney.ozellik(m, ort, ss, ham, geo), parca, y.astype(np.float64), kisi, kp)
    olcum_kisa = None if olcum is None else {k: v for k, v in olcum.items() if k != "kisi_px"}
    bilgi = {"surum": n, "egitim_tarihi": datetime.date.today().isoformat(), "egitim_dosyasi": os.path.basename(npz),
             "kare": int(len(idx)), "kisi_kaydi": kisi_n, "tur": a.tur, "k": 1, **deney_alanlari(a.deney),
             "kod_boyut": parca["K"], "varyans": bool(ay["varyans"]), "kisi_onsel": onsel,
             "tiklama_duzeltme": a.deney != "temel" and a.deney != "cogaltma",
             "olcum_kisi_disarida": olcum_kisa,
             "cikti": "pencereye göre 0-1 [x, y]" + (" + log σ² [x, y]" if ay["varyans"] else "")
                      + ("; kişi kodu bas.0 girdisinin son sütunları, kalibrasyonsuz kod 0" if parca["K"] else "")}
    json_yaz(yol, disa_aktar(m, ort, ss, bilgi), girinti=None)
    print(f"4) ODAK-{n} ({ay['ad']}) → {yol} ({os.path.getsize(yol) / 1e3:.0f} KB)", flush=True)
    ozet = {k: bilgi[k] for k in ("surum", "egitim_tarihi", "egitim_dosyasi", "kare", "kisi_kaydi", "tur", "k")}
    ozet["olcum_medyan_px"] = None if olcum is None else round(olcum["medyan_px"], 1)
    ozet.update(deney_alanlari(a.deney))
    surumler = surum_kaydet(a, n, ozet, olcum)
    for s in surumler["surumler"]:
        px = "ölçülmedi" if s.get("olcum_medyan_px") is None else f"{s['olcum_medyan_px']:.0f} px"
        print(f"   ODAK-{s['surum']} [{s.get('deney_ad', '')}]: {s.get('egitim_tarihi')}, {s.get('kare')} kare → {px}")
    print(f"bitti ({time.time() - t0:.0f} sn). Sayfa: /odak.html?surum={n}")
    return yol


def sonraki_surum(klasor):
    var = {int(os.path.basename(p)[4:-5]) for p in glob.glob(os.path.join(klasor, "odak*.json")) if os.path.basename(p)[4:-5].isdigit()}
    return max(var | {0}) + 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--yeni-veri", action="store_true", help="önce egitim_seti.py ile yeni eğitim dosyası üret")
    ap.add_argument("--npz", default=None)
    ap.add_argument("--k", type=int, default=1)
    ap.add_argument("--tur", type=int, default=12)
    ap.add_argument("--grup", type=int, default=5)
    ap.add_argument("--olcme", action="store_true", help="kişi dışarıda ölçümü atla")
    ap.add_argument("--surum", type=int, default=None)
    ap.add_argument("--cikti", default=os.path.join(KOK, "static", "odak"))
    ap.add_argument("--gecmis", default=os.path.join(KOK, "outputs", "egitim", "odak_gecmis.json"))
    ap.add_argument("--deney", default=None, choices=list(odak_deney.DENEYLER))
    ap.add_argument("--yalniz-olc", action="store_true", help="yalnız ölçüm; sürüm yazılmaz (--deney ile)")
    ap.add_argument("--onbellek", default=os.path.join(KOK, "outputs", "egitim", "odak_onbellek"),
                    help="ölçüm grubu modellerinin önbelleği (aynı deney/veri/tur/grup yeniden eğitilmez); boş: kapalı")
    ap.add_argument("--olcum-dosyasi", default=os.path.join(KOK, "outputs", "egitim", "odak_deney_olcumleri.json"))
    a = ap.parse_args(argv)
    if a.deney is not None:
        return deney_calistir(a)
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    t0 = time.time()
    os.makedirs(a.cikti, exist_ok=True)
    n = a.surum if a.surum is not None else sonraki_surum(a.cikti)
    yol = os.path.join(a.cikti, f"odak{n}.json")
    if os.path.exists(yol):   # en başta: saatlerce eğitip sonunda yazamamak olmasın
        sys.exit(f"HATA: {yol} zaten var; eski sürümlerin üzerine yazılmaz (--surum ile başka numara verin)")
    if a.yeni_veri:
        print("1) eğitim dosyası üretiliyor (egitim_seti.py)…", flush=True)
        subprocess.run([sys.executable, os.path.join(KOK, "egitim_seti.py")], cwd=KOK, check=True)
    npz = a.npz or sorted(glob.glob(os.path.join(KOK, "outputs", "egitim", "egitim_*[0-9].npz")))[-1]
    D = dict(np.load(npz))
    A = json.load(open(npz.replace(".npz", ".json"), encoding="utf-8"))
    idx, goz, geo, y = hazirla(D)
    kisi_n = int(len(np.unique(D["kisi"][idx])))
    print(f"veri: {os.path.basename(npz)}: {len(idx)} kare, {kisi_n} kişi kaydı", flush=True)

    olcum = None
    if not a.olcme:
        print(f"2) kişi dışarıda ölçüm ({a.grup} grup × {a.k} model)…", flush=True)
        olcum = olc(D, A, idx, goz, geo, y, a.tur, a.k, a.grup)
        print(f"   medyan hata {olcum['medyan_px']:.0f} px (ekran genişliğinin %{olcum['medyan_yuzde_genislik']:.1f})", flush=True)

    print(f"3) bütün veriyle eğitim ({a.k} model)…", flush=True)
    ms, ort, ss = topluluk_egit(goz, geo, y, a.tur, a.k, tohum0=1000)
    bilgi = {"surum": n, "egitim_tarihi": datetime.date.today().isoformat(), "egitim_dosyasi": os.path.basename(npz),
             "kare": int(len(idx)), "kisi_kaydi": kisi_n, "tur": a.tur, "k": a.k,
             "olcum_kisi_disarida": None if olcum is None else {k: v for k, v in olcum.items() if k != "kisi_px"},
             "cikti": "pencereye göre 0-1 [x, y] (eğitimde hedef pencere pikseli / pencere boyu; testler çoğunlukla tam ekran)"}
    json_yaz(yol, disa_aktar(ms, ort, ss, bilgi), girinti=None)
    print(f"4) ODAK-{n} → {yol} ({os.path.getsize(yol) / 1e3:.0f} KB)", flush=True)

    ozet = {k: bilgi[k] for k in ("surum", "egitim_tarihi", "egitim_dosyasi", "kare", "kisi_kaydi", "tur", "k")}
    ozet["olcum_medyan_px"] = None if olcum is None else round(olcum["medyan_px"], 1)
    ozet.update(deney_alanlari("temel"))
    surumler = surum_kaydet(a, n, ozet, olcum)

    print("5) sürümler (her sürüm kendi verisiyle ölçülür; veri büyüdükçe kişiler değiştiği için birebir karşılaştırma değildir):")
    for s in surumler["surumler"]:
        px = "ölçülmedi" if s.get("olcum_medyan_px") is None else f"{s['olcum_medyan_px']:.0f} px"
        print(f"   ODAK-{s['surum']}: {s['egitim_tarihi']}, {s['kare']} kare, {s['kisi_kaydi']} kişi, {s.get('k', 1)} model → {px}")
    print(f"bitti ({time.time() - t0:.0f} sn). Sayfa: /odak.html (son sürüm) ya da /odak.html?surum={n}")
    return yol


if __name__ == "__main__":
    main()
