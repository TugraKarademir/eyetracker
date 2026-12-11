"""Derin öğrenme veri seti özeti (09.12.2026, kullanıcı isteği): yönetim ekranının "Derin öğrenme" sayfası.

Kaynaklar (salt okunur; hiçbir dosya değiştirilmez):
- test_kayitlari/<kimlik>_kare.json: bakış testinin kare başına kaydı. Etiketli kare = hedefi (h) olan kare
  (öğrenci bilinen bir noktaya bakıyor / tıklıyor / hareketli noktayı izliyor).
- test_kayitlari/<...>_<kimlik>.json: aynı testin ana kaydı (cihaz özeti, GazeLab doğruluğu, durum).
- test_kayitlari/ders_kare/*.jsonl: ders sırasındaki kareler (etiketsiz).
- test_kayitlari/ders_olcum/*.jsonl: ders içi / ders sonu kontrol noktaları ve tıklamalar (etiketli, az).
- dersler.db: öğrenci adı ve katılımcı kodu (kişiyi derslere göre birleştirmek için).

Büyük dosyalar bir kez okunur; dosya başına özet (ad, boyut, değişme zamanı anahtarıyla) önbellek dosyasında tutulur.
Bütün sayılar kayıtlardan sayılır; değer yoksa None (uydurulmaz).
"""
import glob
import gzip
import json
import os
import re
import threading

ONBELLEK_AD = ".veri_seti_onbellek.json"
ONBELLEK_SURUM = 1
_KILIT = threading.Lock()

# Etiketli aşamalar ve anlamları (bakış testi): yönetim sayfasında açıklama olarak gösterilir
ASAMA_AD = {
    "bakarak": "bakarak kalibrasyon (sabit nokta, yalnız bakış)",
    "duzeltme": "düzeltme tıklamaları",
    "gazelab_dogrulama": "GazeLab doğrulaması (sabit nokta)",
    "kontrol": "kontrol noktaları (tıklama)",
    "izleme": "hareketli nokta (göz takibi)",
    "bas_turu": "baş turu (nokta sabit, baş hareket eder)",
    "beyaz_once": "beyaz ekran, düzeltmeden önce (yalnız 09.12)",
    "beyaz_kontrol": "beyaz ekran, kontrol (yalnız 09.12)",
    "koyu_kontrol": "koyu ekran kontrolü (08.12 koyu-beyaz turu)",
    "beyaz_bakarak": "beyaz ekran, bakarak (08.12 koyu-beyaz turu)",
}
# Kare alanlarının kapsamı (etiketli karelerde) ve ne oldukları
ALAN_AD = {
    "lm": "yüz noktaları (MediaPipe 478 × 3)",
    "reB": "büyük göz kesiti (gri görüntü değerleri)",
    "re": "göz kesiti öznitelikleri",
    "wg": "WebGazer göz yaması",
    "p3": "baş duruşu (yaw/pitch/roll/uzaklık)",
    "ir": "iris konumu",
    "q": "görüntü kalitesi (parlaklık vb.)",
}

# Karşılaştırma için açık veri setleri (araştırma notu: outputs/derin_ogrenme_arastirma.md; kaynaklar orada)
REFERANS = [
    {"ad": "MPIIGaze", "kisi": 15, "kare": 213659, "not": "dizüstü kamerası, günlük yaşam; CC BY-NC-SA 4.0"},
    {"ad": "ETH-XGaze", "kisi": 110, "kare": 1083492, "not": "laboratuvar, yüksek çözünürlük, geniş baş açısı; ticari olmayan"},
    {"ad": "GazeCapture", "kisi": 1474, "kare": 2445504, "not": "telefon/tablet; yalnız araştırma"},
]
# İnce ayar / kişiye uyarlama için kaba kişi eşiği: araştırma ajanının TAHMİNİ (literatürde doğrudan kanıtı yok)
KISI_ESIK = {"alt": 20, "ust": 30, "not": "Ön-eğitimli modeli bizim veriyle uyarlamak için kaba başlangıç; kanıtlanmış eşik değil."}


def _oku(yol):
    ac = gzip.open if yol.endswith(".gz") else open   # 10.12: yeni kare dosyaları gzip (<kimlik>_kare.json.gz)
    with ac(yol, "rt", encoding="utf-8") as f:
        return json.load(f)


def _anahtar(yol):
    st = os.stat(yol)
    return f"{os.path.basename(yol)}|{st.st_size}|{int(st.st_mtime)}"


def _kare_ozet(yol):
    """Bir bakış testi kare dosyasının özeti."""
    d = _oku(yol)
    K = d.get("kareler") or []
    bas = d.get("baslik") if isinstance(d.get("baslik"), dict) else {}
    asama, alan, eps = {}, {k: 0 for k in ALAN_AD}, []
    boyut = {}
    n_et = 0
    for r in K:
        if not isinstance(r, dict):
            continue
        if r.get("h") is None:
            continue
        n_et += 1
        a = r.get("a") or "?"
        asama[a] = asama.get(a, 0) + 1
        for k in ALAN_AD:
            v = r.get(k)
            if v is not None and v != []:
                alan[k] += 1
                if k not in boyut and isinstance(v, list):
                    boyut[k] = len(v)
        if isinstance(r.get("ep"), (int, float)):
            eps.append(r["ep"])
    hz = None
    if len(eps) > 1:
        eps.sort()
        # aşamalar arasındaki beklemeler hızı düşürmesin: yalnız 1 sn'den kısa ardışık aralıklar
        ara = [b - a for a, b in zip(eps, eps[1:]) if 0 < b - a < 1000]
        if ara:
            ara.sort()
            hz = round(1000 / ara[len(ara) // 2], 1)
    return {
        "dosya": os.path.basename(yol), "bayt": os.path.getsize(yol), "surum": bas.get("surum"),
        "ders": d.get("ders"), "sid": d.get("sid"), "ad": d.get("ad"), "kimlik": d.get("kareKimlik"),
        "n": len(K), "etiketli": n_et, "asama": asama, "alan": alan, "boyut": boyut, "hz": hz,
        "gozluk": bas.get("gozluk"), "ekran": bas.get("ekran"),
    }


def _ana_ozet(yol):
    d = _oku(yol)
    c = d.get("cihazOzet") if isinstance(d.get("cihazOzet"), dict) else {}
    g = d.get("glAcc")
    return {"durum": d.get("durum"), "glAcc": round(g, 1) if isinstance(g, (int, float)) else None,
            "kamera": c.get("kameraCozunurluk"), "tarayici": c.get("tarayici"), "gpu": c.get("gpu"),
            "gozluk": (d.get("katilimci") or {}).get("gozluk") if isinstance(d.get("katilimci"), dict) else None}


def _ders_kare_ozet(yol):
    n = yuzlu = 0
    for satir in open(yol, encoding="utf-8"):
        try:
            o = json.loads(satir)
        except ValueError:
            continue
        for r in o.get("kareler") or []:
            n += 1
            if isinstance(r, dict) and not r.get("yok"):
                yuzlu += 1
    return {"dosya": os.path.basename(yol), "bayt": os.path.getsize(yol), "n": n, "yuzlu": yuzlu}


def _ders_olcum_ozet(yol):
    nokta = tik = 0
    for satir in open(yol, encoding="utf-8"):
        try:
            o = json.loads(satir)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        if o.get("tur") in ("ders_ici", "ders_sonu") and (o.get("gosterilen") or {}).get("dogruluk") is not None:
            nokta += 1
        elif o.get("tur") == "tiklama" and o.get("hataGosterilen") is not None:
            tik += 1
    return {"dosya": os.path.basename(yol), "nokta": nokta, "tiklama": tik}


def _onbellekli(onb, yol, fn, yeni):
    k = _anahtar(yol)
    if k not in onb:
        try:
            onb[k] = fn(yol)
        except (OSError, ValueError, MemoryError) as e:
            onb[k] = {"dosya": os.path.basename(yol), "hata": str(e)[:200]}
    yeni[k] = onb[k]
    return onb[k]


def ozet(con, test_dir):
    """Yönetim sayfası için veri seti özeti. con: dersler.db salt okunur bağlantı (row_factory=sqlite3.Row)."""
    with _KILIT:   # aynı anda iki istek büyük dosyaları iki kez okumasın
        onb_yol = os.path.join(test_dir, ONBELLEK_AD)
        try:
            o = _oku(onb_yol)
            onb = o.get("dosyalar", {}) if o.get("surum") == ONBELLEK_SURUM else {}
        except (OSError, ValueError):
            onb = {}
        yeni = {}
        ana = {}
        for y in glob.glob(os.path.join(test_dir, "*.json")):
            ad = os.path.basename(y)
            if ad.endswith(("_kare.json", "_isi.json")) or ad.startswith("."):
                continue
            m = re.search(r"_([0-9a-f]{6})(?:-\d+)?\.json$", ad)
            if m:
                ana.setdefault(m.group(1), []).append(y)
        testler = []
        for y in sorted(glob.glob(os.path.join(test_dir, "*_kare.json")) + glob.glob(os.path.join(test_dir, "*_kare.json.gz"))):
            k = _onbellekli(onb, y, _kare_ozet, yeni)
            if "hata" in k:
                testler.append(k)
                continue
            kim = (k.get("kimlik") or "")[-6:]
            anaz = None
            for ay in sorted(ana.get(kim, [])):
                anaz = _onbellekli(onb, ay, _ana_ozet, yeni)
            testler.append({**k, "ana": anaz})
        ders_kare = [_onbellekli(onb, y, _ders_kare_ozet, yeni)
                     for y in sorted(glob.glob(os.path.join(test_dir, "ders_kare", "*.jsonl")))]
        ders_olcum = [_onbellekli(onb, y, _ders_olcum_ozet, yeni)
                      for y in sorted(glob.glob(os.path.join(test_dir, "ders_olcum", "*.jsonl")))]
        try:
            with open(onb_yol + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"surum": ONBELLEK_SURUM, "dosyalar": yeni}, f, ensure_ascii=False)
            os.replace(onb_yol + ".tmp", onb_yol)
        except OSError:
            pass
    return _birlestir(con, testler, ders_kare, ders_olcum)


def _ogrenciler(con):
    """(ders, sid) → (ad, katılımcı kodu)."""
    try:
        return {(r["lesson_code"], r["sid"]): (r["name"], r["participant_code"] if "participant_code" in r.keys() else None)
                for r in con.execute("SELECT * FROM students")}
    except Exception:   # eski şema
        return {}


def _kisi(ogr, ders, sid, ad):
    """Kişi anahtarı: katılımcı kodu varsa o; yoksa ders + öğrenci kimliği (aynı ad farklı kişi olabilir: birleştirilmez)."""
    db_ad, pc = ogr.get((ders, sid), (None, None))
    if pc:
        return f"kod:{pc}", db_ad or ad, pc
    if ders and sid:
        return f"{ders}/{sid}", db_ad or ad, None
    return f"ad:{(ad or '?').strip().lower()}", ad, None


# "Katılımcı 3", "1" gibi genel adlar kişiyi tanıtmaz: farklı ad sayımına girmez (10.12)
GENEL_AD = re.compile(r"^\s*(kat[ıi]l[ıi]mc[ıi]\s*\d*|\d+)\s*$", re.I)


def _dersler(con):
    try:
        return {r["code"]: (r["name"], r["created"]) for r in con.execute("SELECT code, name, created FROM lessons")}
    except Exception:
        return {}


def _ad_anahtar(ad):
    return " ".join((ad or "").replace("İ", "i").replace("I", "ı").lower().split())


def _birlestir(con, testler, ders_kare, ders_olcum):
    ogr = _ogrenciler(con)
    dersler, ders_ozet = _dersler(con), {}
    kisiler, asama, alan, tarih = {}, {}, {k: 0 for k in ALAN_AD}, {}
    boyut, hatali = {}, []
    top_et = top_kare = top_bayt = 0
    hzler = []
    for t in testler:
        if "hata" in t:
            hatali.append({"dosya": t["dosya"], "hata": t["hata"]})
            continue
        anahtar, ad, pc = _kisi(ogr, t.get("ders"), t.get("sid"), t.get("ad"))
        gun = t["dosya"][:8]
        dk = t.get("ders") or "?"
        do = ders_ozet.setdefault(dk, {"ders": dk, "ad": dersler.get(dk, (None, None))[0], "kayit": set(), "test": 0, "etiketli": 0})
        do["kayit"].add(anahtar); do["test"] += 1; do["etiketli"] += t["etiketli"]
        k = kisiler.setdefault(anahtar, {"ders": t.get("ders"), "ad": ad, "kod": pc, "test": 0, "biten": 0, "etiketli": 0, "kare": 0,
                                          "gunler": set(), "kamera": set(), "gozluk": set(), "gl": []})
        k["test"] += 1
        k["etiketli"] += t["etiketli"]
        k["kare"] += t["n"]
        k["gunler"].add(gun)
        a = t.get("ana") or {}
        if a.get("durum") == "bitti" and a.get("glAcc") is not None:
            k["biten"] += 1
            k["gl"].append(a["glAcc"])
        if a.get("kamera"):
            k["kamera"].add(a["kamera"])
        gz = a.get("gozluk") or t.get("gozluk")
        if gz:
            k["gozluk"].add(gz)
        for s, n in t["asama"].items():
            asama[s] = asama.get(s, 0) + n
        for s, n in t["alan"].items():
            alan[s] = alan.get(s, 0) + n
        for s, n in (t.get("boyut") or {}).items():
            boyut.setdefault(s, n)
        tarih[gun] = tarih.get(gun, 0) + t["etiketli"]
        top_et += t["etiketli"]
        top_kare += t["n"]
        top_bayt += t["bayt"]
        if t.get("hz") is not None:
            hzler.append(t["hz"])
    kl = []
    for kk, k in kisiler.items():
        gl = sorted(k["gl"])
        kl.append({"kisi": kk, "ders": k["ders"], "ders_ad": dersler.get(k["ders"], (None, None))[0], "ad": k["ad"], "kod": k["kod"], "test": k["test"], "biten": k["biten"],
                   "etiketli": k["etiketli"], "kare": k["kare"], "gun": len(k["gunler"]),
                   "kamera": sorted(k["kamera"]), "gozluk": sorted(k["gozluk"]),
                   "gl_medyan": gl[len(gl) // 2] if gl else None})
    kl.sort(key=lambda x: -x["etiketli"])
    hzler.sort()
    dk_n = sum(x.get("n", 0) for x in ders_kare)
    ozel = [k for k in kl if not k["kod"] and not GENEL_AD.match(k["ad"] or "")]
    farkli_ad = len({_ad_anahtar(k["ad"]) for k in ozel}) + len({k["kod"] for k in kl if k["kod"]})
    return {
        "ozet": {
            "kisi": len(kl), "farkli_ad": farkli_ad, "genel_ad": sum(1 for k in kl if not k["kod"] and GENEL_AD.match(k["ad"] or "")),
            "kisi_biten": sum(1 for x in kl if x["biten"]), "kisi_cok_gun": sum(1 for x in kl if x["gun"] > 1),
            "test": sum(x["test"] for x in kl), "test_biten": sum(x["biten"] for x in kl),
            "etiketli": top_et, "kare": top_kare, "bayt": top_bayt,
            "hz_medyan": hzler[len(hzler) // 2] if hzler else None,
            "ders_kare": dk_n, "ders_kare_yuzlu": sum(x.get("yuzlu", 0) for x in ders_kare),
            "ders_kare_bayt": sum(x.get("bayt", 0) for x in ders_kare),
            "ders_nokta": sum(x.get("nokta", 0) for x in ders_olcum), "ders_tiklama": sum(x.get("tiklama", 0) for x in ders_olcum),
        },
        "asama": [{"asama": s, "ad": ASAMA_AD.get(s, s), "kare": n} for s, n in sorted(asama.items(), key=lambda x: -x[1])],
        "alan": [{"alan": s, "ad": ALAN_AD[s], "kare": alan.get(s, 0), "boyut": boyut.get(s),
                  "pct": round(100 * alan.get(s, 0) / top_et) if top_et else None} for s in ALAN_AD],
        "tarih": [{"gun": g, "etiketli": n} for g, n in sorted(tarih.items())],
        "kisiler": kl,
        "dersler": sorted(({**d, "kayit": len(d["kayit"]), "tarih": dersler.get(d["ders"], (None, None))[1]} for d in ders_ozet.values()),
                          key=lambda d: d["tarih"] or 0),
        "referans": REFERANS, "kisi_esik": KISI_ESIK,
        "hatali": hatali,
    }
