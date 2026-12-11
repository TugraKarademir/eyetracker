"""Toplanan bakış testi kayıtlarından eğitim dosyası üretir (10.12, kullanıcı isteği).

Çalıştırma:  python egitim_seti.py [--cikti outputs/egitim] [--test-dir test_kayitlari] [--db data/dersler.db]
Çıktı:       <cikti>/egitim_<YYYYMMDD>.npz      (sayısal diziler, sıkıştırılmış)
             <cikti>/egitim_<YYYYMMDD>.json     (sütun açıklamaları, kişi ve test tabloları, sayımlar)

Yalnız HEDEFİ BİLİNEN kareler alınır (h dolu, yüz bulunmuş). Hiçbir değer uydurulmaz: bir karede olmayan alan için o dizide satır
yoktur; hangi karenin hangi alana sahip olduğu *_i (kare indeksi) dizileriyle verilir. Kaynak dosyalar yalnız okunur.
Kişi anahtarı: katılımcı kodu varsa o, yoksa ders + öğrenci kimliği (aynı kişi farklı derslerde ayrı kayıt olabilir; json'da ad var).
"""
import argparse
import datetime
import glob
import gzip
import json
import math
import os
import re
import sqlite3

import numpy as np

ASAMA = ["bakarak", "duzeltme", "gazelab_dogrulama", "kontrol", "izleme", "bas_turu",
         "beyaz_once", "beyaz_kontrol", "beyaz_bakarak", "koyu_kontrol"]


# Test koşulları (10.12, kullanıcı isteği): tarayıcı/ekran, kamera, ışık, uzaklık, kamera konumu, yüz-göz yapısı. Test başına bir
# satır; kareye "kosul" dizisi olarak yayılır. Bilinmeyen NaN (uydurma yok). Kategoriler sıra kodu (listede yoksa NaN).
KAMYER = ["ust_orta", "ust_sol", "ust_sag", "alt", "sol", "sag"]
KAMTUR = ["dahili", "harici"]
GOZLUK = ["yok", "gozluk", "lens"]
KOSUL = ["pencere_w", "pencere_h", "ekran_w", "ekran_h", "dpr", "ekran_inc",
         "kamera_w", "kamera_h", "kamera_fps_ayar", "kamera_fps_olculen", "isleme_fps", "kamera_parlaklik_ayar", "kamera_kontrast_ayar",
         "kamera_zoom", "uzaklik_cm_ayar", "kamera_konum", "kamera_tur", "gozluk",
         "goz_arasi_yuz_orani", "goz_en_boy", "goz_acikligi_notr"]
# MediaPipe yüz noktaları: göz köşeleri (sağ 33-133, sol 362-263), göz kapağı üst/alt (sağ 159/145, sol 386/374), yanak (234, 454)
_LM = {"sag_dis": 33, "sag_ic": 133, "sol_ic": 362, "sol_dis": 263, "sag_ust": 159, "sag_alt": 145, "sol_ust": 386, "sol_alt": 374,
       "yanak_sag": 234, "yanak_sol": 454}


def _sayi(v, lo=-1e9, hi=1e9):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and lo <= v <= hi else np.nan


def _kod(liste, v):
    return float(liste.index(v)) if v in liste else np.nan


def ana_kayit(test_dir, kimlik):
    """Kare dosyasının ana test kaydı (aynı zaman + rastgele ek). Yoksa {}."""
    m = re.fullmatch(r"(\d{8}_\d{6})_([A-Za-z0-9-]+)", kimlik or "")
    if not m:
        return {}
    for y in glob.glob(os.path.join(test_dir, f"{m.group(1)}_*_{m.group(2)}.json")):
        try:
            with open(y, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except (OSError, ValueError):
            pass
    return {}


def yuz_yapi(lmler, kamera_wh):
    """Nötr bakış karelerinin yüz noktalarından kişiye ait oranlar (ölçekten bağımsız): göz köşeleri arası / yanak genişliği,
    göz genişliği / göz yüksekliği (açık göz). x video genişliğine, y yüksekliğine göre normalize olduğu için en-boy oranıyla düzeltilir."""
    if not lmler:
        return np.nan, np.nan
    oran = kamera_wh[0] / kamera_wh[1] if all(np.isfinite(kamera_wh)) and kamera_wh[1] else 16 / 9
    A, B = [], []
    for lm in lmler:
        P = np.asarray(lm, dtype=np.float64).reshape(-1, 3)[:, :2] * [oran, 1.0]
        u = lambda a, b: float(np.linalg.norm(P[_LM[a]] - P[_LM[b]]))   # noqa: E731
        yuz = u("yanak_sag", "yanak_sol")
        gen = (u("sag_dis", "sag_ic") + u("sol_ic", "sol_dis")) / 2
        yuk = (u("sag_ust", "sag_alt") + u("sol_ust", "sol_alt")) / 2
        if yuz > 0:
            A.append(u("sag_ic", "sol_ic") / yuz)
        if yuk > 0:
            B.append(gen / yuk)
    return (float(np.median(A)) if A else np.nan), (float(np.median(B)) if B else np.nan)


def kosul(d, ana, bas):
    """Bir testin koşul satırı (KOSUL sırasıyla)."""
    oz = ana.get("cihazOzet") if isinstance(ana.get("cihazOzet"), dict) else {}
    ka = (((ana.get("gazelab") or {}).get("session") or {}).get("meta") or {}).get("kameraAyari") or {}
    kam = next((e[2] for e in d.get("olaylar") or [] if isinstance(e, list) and len(e) > 2 and e[1] == "kamera" and isinstance(e[2], dict)), {})
    coz = str(oz.get("kameraCozunurluk") or ka.get("kamera") or "")
    cm = re.fullmatch(r"(\d+)x(\d+)", coz)
    kw, kh = (float(cm.group(1)), float(cm.group(2))) if cm else (_sayi(kam.get("width")), _sayi(kam.get("height")))
    eb = bas.get("ekranBoyu") or (ana.get("katilimci") or {}).get("ekranBoyu") or {}
    inc = _sayi(eb.get("kartInc") if eb.get("yontem") == "kart" else eb.get("inc"), 5, 120)
    ky = bas.get("kameraYeri") or (ana.get("katilimci") or {}).get("kameraYeri") or {}
    pen, ekr = bas.get("pencere") or [None, None], bas.get("ekran") or [None, None]
    notr = [r["lm"] for r in d.get("kareler") or [] if isinstance(r, dict) and r.get("a") == "profil_notr" and isinstance(r.get("lm"), list) and len(r["lm"]) == 1434]
    ac = [r["ac"] for r in d.get("kareler") or [] if isinstance(r, dict) and r.get("a") == "profil_notr" and isinstance(r.get("ac"), (int, float))]
    oran, enboy = yuz_yapi(notr, (kw, kh))
    return [_sayi(pen[0]), _sayi(pen[1]), _sayi(ekr[0]), _sayi(ekr[1]), _sayi(bas.get("dpr"), 0.1, 10), inc,
            kw, kh, _sayi(oz.get("kameraFpsAyar") if oz.get("kameraFpsAyar") is not None else kam.get("frameRate"), 0, 500),
            _sayi(oz.get("kameraFpsOlculen"), 0, 500), _sayi(oz.get("islemeFps"), 0, 500),
            _sayi(kam.get("brightness")), _sayi(kam.get("contrast")), _sayi(ka.get("zoom"), 0.1, 20), _sayi(ka.get("uzaklik"), 5, 300),
            _kod(KAMYER, ky.get("konum")), _kod(KAMTUR, ky.get("tur")), _kod(GOZLUK, bas.get("gozluk") or (ana.get("katilimci") or {}).get("gozluk")),
            oran, enboy, float(np.median(ac)) if ac else np.nan]


def csv_yaz(yol, D, asamalar):
    """Tablo hâli (görüntüsüz): kare başına bir satır; göz kesitleri ve yüz noktaları yalnız npz'de. Boş hücre = bilinmiyor."""
    import csv
    bas = (["kisi", "test", "asama", "hedef_no", "hedef_x_n", "hedef_y_n", "hedef_x_px", "hedef_y_px", "t_ms", "hedef_yas_ms", "ep"]
           + ["yaw", "pitch", "roll", "uzaklik", "tx", "ty", "tz"] + ["iris_sag_x", "iris_sag_y", "iris_sol_x", "iris_sol_y"]
           + [f"q{i}" for i in range(8)] + ["goz_acikligi", "goz_px", "kare_aralik_ms"] + KOSUL)
    f3 = lambda v: "" if not np.isfinite(v) else f"{v:.4g}"   # noqa: E731
    with gzip.open(yol, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(bas)
        for i in range(len(D["kisi"])):
            w.writerow([int(D["kisi"][i]), int(D["test"][i]), asamalar[int(D["asama"][i])], int(D["hedef_no"][i]),
                        *map(f3, D["hedef_n"][i]), *map(f3, D["hedef_px"][i]), f3(D["t_ms"][i]), f3(D["hedef_yas_ms"][i]),
                        "" if not np.isfinite(D["ep"][i]) else int(D["ep"][i]),
                        *map(f3, D["p3"][i]), *map(f3, D["ir"][i]), *map(f3, D["q"][i]),
                        f3(D["ac"][i]), f3(D["goz_px"][i]), f3(D["kare_aralik_ms"][i]), *map(f3, D["kosul"][i])])


def oku(yol):
    ac = gzip.open if yol.endswith(".gz") else open
    with ac(yol, "rt", encoding="utf-8") as f:
        return json.load(f)


def sayi_dizi(v, n):
    return v if isinstance(v, list) and len(v) == n and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v) else None


def ogrenciler(db):
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        o = {(r["lesson_code"], r["sid"]): (r["name"], r["participant_code"]) for r in con.execute("SELECT * FROM students")}
        d = {r["code"]: r["name"] for r in con.execute("SELECT code, name FROM lessons")}
        con.close()
        return o, d
    except sqlite3.Error:
        return {}, {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-dir", default="test_kayitlari")
    ap.add_argument("--db", default=os.path.join("data", "dersler.db"))
    ap.add_argument("--cikti", default=os.path.join("outputs", "egitim"))
    a = ap.parse_args()
    ogr, ders_ad = ogrenciler(a.db)
    dosyalar = sorted(glob.glob(os.path.join(a.test_dir, "*_kare.json")) + glob.glob(os.path.join(a.test_dir, "*_kare.json.gz")))

    K = {k: [] for k in ("kisi", "test", "asama", "hedef_no", "hedef_px", "hedef_n", "t_ms", "hedef_yas_ms", "ep", "p3", "ir", "raw", "q",
                         "ac", "goz_px", "kare_aralik_ms")}
    KOS = []   # test başına koşul satırı
    EK = {k: ([], []) for k in ("lm", "bs", "re", "reB", "reN", "reNp")}   # (kare indeksi, değer)
    BOY = {"lm": 1434, "re": 1652, "reB": 6400, "reN": 4320, "reNp": 8}
    kisiler, testler, kisi_no, hatali = [], [], {}, []
    for yol in dosyalar:
        try:
            d = oku(yol)
        except (OSError, ValueError, EOFError) as e:
            hatali.append({"dosya": os.path.basename(yol), "hata": str(e)[:200]})
            continue
        bas = d.get("baslik") if isinstance(d.get("baslik"), dict) else {}
        ders, sid = d.get("ders"), d.get("sid")
        ad, pc = ogr.get((ders, sid), (d.get("ad"), None))
        anahtar = f"kod:{pc}" if pc else f"{ders}/{sid}"
        if anahtar not in kisi_no:
            kisi_no[anahtar] = len(kisiler)
            kisiler.append({"no": len(kisiler), "anahtar": anahtar, "ad": ad, "kod": pc, "ders": ders, "ders_ad": ders_ad.get(ders)})
        ki, ti = kisi_no[anahtar], len(testler)
        pen = bas.get("pencere") if isinstance(bas.get("pencere"), list) and len(bas.get("pencere")) >= 2 else None
        bsAd = bas.get("bsAd") if isinstance(bas.get("bsAd"), list) else None
        testler.append({"no": ti, "kisi": ki, "dosya": os.path.basename(yol), "kimlik": d.get("kareKimlik"), "surum": bas.get("surum"),
                        "pencere": pen, "ekran": bas.get("ekran"), "dpr": bas.get("dpr"), "ekranBoyu": bas.get("ekranBoyu"),
                        "kameraYeri": bas.get("kameraYeri"), "gozluk": bas.get("gozluk"), "bsAd": bsAd, "kare": 0})
        KOS.append(kosul(d, ana_kayit(a.test_dir, d.get("kareKimlik")), bas))
        testler[-1]["kosul"] = {k: (None if not np.isfinite(v) else round(v, 4)) for k, v in zip(KOSUL, KOS[-1])}
        ilk, onceki_ep = {}, None
        for r in d.get("kareler") or []:
            if not isinstance(r, dict) or r.get("yok"):
                continue
            h = r.get("h")
            if not (isinstance(h, list) and len(h) >= 2 and all(isinstance(x, (int, float)) for x in h[:2])):
                continue
            asama = r.get("a") or "?"
            if asama not in ASAMA:
                ASAMA.append(asama)
            ep = r.get("ep") if isinstance(r.get("ep"), (int, float)) else None
            hno = h[2] if len(h) > 2 and isinstance(h[2], (int, float)) else -1
            anah = (asama, hno)
            if ep is not None and anah not in ilk:
                ilk[anah] = ep
            i = len(K["kisi"])
            K["kisi"].append(ki); K["test"].append(ti); K["asama"].append(ASAMA.index(asama)); K["hedef_no"].append(hno)
            K["hedef_px"].append(h[:2])
            K["hedef_n"].append([h[0] / pen[0], h[1] / pen[1]] if pen and pen[0] and pen[1] else [np.nan, np.nan])
            K["t_ms"].append(r.get("t") if isinstance(r.get("t"), (int, float)) else np.nan)
            K["hedef_yas_ms"].append(ep - ilk[anah] if ep is not None and anah in ilk else np.nan)
            K["ep"].append(ep if ep is not None else np.nan)
            p3 = r.get("p3"); K["p3"].append(p3 + [np.nan] * (7 - len(p3)) if isinstance(p3, list) and len(p3) <= 7 and all(isinstance(x, (int, float)) for x in p3) else [np.nan] * 7)
            ir = r.get("ir"); K["ir"].append([v for q in ir for v in q] if isinstance(ir, list) and len(ir) == 2 and all(isinstance(q, list) and len(q) == 2 for q in ir) else [np.nan] * 4)
            raw = sayi_dizi(r.get("raw"), 8); K["raw"].append(raw or [np.nan] * 8)
            q = sayi_dizi(r.get("q"), 8); K["q"].append(q or [np.nan] * 8)
            K["ac"].append(_sayi(r.get("ac")))
            y2 = r.get("y2"); K["goz_px"].append(_sayi(y2[2]) if isinstance(y2, list) and len(y2) == 3 else np.nan)
            K["kare_aralik_ms"].append(ep - onceki_ep if ep is not None and onceki_ep is not None and 0 < ep - onceki_ep < 2000 else np.nan)
            onceki_ep = ep if ep is not None else onceki_ep
            for k, n in BOY.items():
                v = sayi_dizi(r.get(k), n)
                if v is not None:
                    EK[k][0].append(i); EK[k][1].append(v)
            bs = r.get("bs")
            if isinstance(bs, list) and bs and all(isinstance(x, (int, float)) for x in bs):
                EK["bs"][0].append(i); EK["bs"][1].append((bs + [np.nan] * 52)[:52])
            testler[-1]["kare"] += 1
        print(f"{os.path.basename(yol)}: {testler[-1]['kare']} etiketli kare")

    n = len(K["kisi"])
    tarih = datetime.date.today().strftime("%Y%m%d")
    os.makedirs(a.cikti, exist_ok=True)
    tip = {"kisi": np.int16, "test": np.int16, "asama": np.int8, "hedef_no": np.int16, "hedef_px": np.float32, "hedef_n": np.float32,
           "t_ms": np.float32, "hedef_yas_ms": np.float32, "ep": np.float64, "p3": np.float32, "ir": np.float32, "raw": np.float32, "q": np.float32,
           "ac": np.float32, "goz_px": np.float32, "kare_aralik_ms": np.float32}
    D = {k: np.asarray(v, dtype=tip[k]) for k, v in K.items()}
    D["kosul_test"] = np.asarray(KOS, dtype=np.float32).reshape(-1, len(KOSUL))   # test başına
    D["kosul"] = D["kosul_test"][D["test"]] if n else np.zeros((0, len(KOSUL)), np.float32)   # kareye yayılmış
    etip = {"lm": np.float16, "bs": np.float16, "re": np.float16, "reB": np.uint8, "reN": np.uint8, "reNp": np.float32}
    for k, (idx, val) in EK.items():
        D[k + "_i"] = np.asarray(idx, dtype=np.int32)
        D[k] = np.asarray(val, dtype=etip[k]) if val else np.zeros((0, BOY.get(k, 52)), dtype=etip[k])
    npz = os.path.join(a.cikti, f"egitim_{tarih}.npz")
    np.savez_compressed(npz, **D)
    aciklama = {
        "olusturma": datetime.datetime.now().isoformat(timespec="seconds"), "kaynak": "test_kayitlari/*_kare.json[.gz] (bakış testi)",
        "kare": n, "kisi_kaydi": len(kisiler), "test": len(testler), "hatali": hatali,
        "alan_kare": {k: len(EK[k][0]) for k in EK},
        "asama_kodlari": ASAMA,
        "kosul_sutunlari": KOSUL, "kosul_kodlari": {"kamera_konum": KAMYER, "kamera_tur": KAMTUR, "gozluk": GOZLUK},
        "kosul_dolu": {k: int(np.isfinite(D["kosul_test"][:, i]).sum()) for i, k in enumerate(KOSUL)},
        "sutunlar": {
            "kisi, test": "kisiler / testler tablosundaki sıra no",
            "asama": "asama_kodlari içindeki sıra (bakarak=sabit nokta yalnız bakış, duzeltme/kontrol=tıklama, izleme=hareketli nokta, bas_turu=nokta sabit baş hareketli)",
            "hedef_no": "aşama içindeki hedef numarası (-1: yok)",
            "hedef_px": "hedefin pencere pikseli [x, y] (sayfa ofseti düzeltilmemiş; testler[].pencere ile)",
            "hedef_n": "hedef / pencere boyu (0-1); pencere bilinmiyorsa NaN",
            "t_ms": "aşama içi zaman ms", "hedef_yas_ms": "aynı hedefin ilk karesinden bu yana ms (yaklaşık: kare zamanından)",
            "ep": "kare zamanı epoch ms", "p3": "[yaw, pitch, roll, dist, tx, ty, tz] baş duruşu", "ir": "iris mm [sağ x, sağ y, sol x, sol y]",
            "raw": "ham bakış vektörü (8)", "q": "görüntü kalitesi [yüz parlaklık, kontrast, sol-sağ farkı, netlik, aşırı %, az %, göz şeridi parlaklık, göz şeridi aşırı %]",
            "ac": "göz açıklığı (kare)", "goz_px": "göz köşeleri arası video pikseli (kameraya uzaklık ve çözünürlükle değişir)",
            "kare_aralik_ms": "önceki etiketli kareden bu yana ms (anlık işleme hızı; aşama geçişinde NaN)",
            "kosul / kosul_test": "test koşulları, sütunlar kosul_sutunlari sırasıyla; kosul her kareye yayılmış hâli",
            "lm": "478 yüz noktası × (x, y, z) düz, float16; lm_i = kare indeksi", "bs": "blendshape (testler[].bsAd sırası, 52'ye tamamlanmış)",
            "re": "RealEye öznitelik (1652; içinde 2 × 40×20 göz kesiti 0-1)", "reB": "büyük göz kesiti 2 × 80×40 gri 0-255 (önce sol göz)",
            "reN": "normalize göz kesiti 2 × 60×36 gri 0-255 (10.12'den sonraki testler)", "reNp": "reN parametreleri [cx, cy, köşe arası px, açı] × 2",
        },
        "uyari": "Kişi bazında ayırın: bir kişinin (kisi) bütün kareleri ya eğitimde ya testte. Aynı gerçek kişi farklı derslerde farklı 'kisi' olabilir.",
        "kisiler": kisiler, "testler": testler,
    }
    csv_yaz(os.path.join(a.cikti, f"egitim_{tarih}.csv.gz"), D, ASAMA)
    with open(os.path.join(a.cikti, f"egitim_{tarih}.json"), "w", encoding="utf-8") as f:
        json.dump(aciklama, f, ensure_ascii=False, indent=1)
    print(f"\n{npz}: {n} kare, {len(kisiler)} kişi kaydı, {len(testler)} test, {os.path.getsize(npz) / 1e6:.0f} MB; alanlar {aciklama['alan_kare']}")


if __name__ == "__main__":
    main()
