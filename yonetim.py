"""Yönetim ekranı sorguları (yalnız okur). Yalnız standart kütüphane."""
import bakis_olay
import csv
import io
import json
import math
import re
import os
import sqlite3

KALITE_ESIK = {"iyi": {"kamerada": 90, "kalibreli": 80, "hz": 8, "hata": 200},
               "orta": {"kamerada": 70, "kalibreli": 50}}
_SATIR, _SUTUN, _KUTU = 18, 32, 10


def _j(v, bos=None):
    if v is None:
        return bos
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return bos


def _ort(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def _yuv(v, n=1):
    return None if v is None else round(v, n)


def _sn(v):
    return None if v is None else round(v)


def _pct(sayi, toplam):
    return round(100 * sayi / toplam) if toplam else None


def _baskin(emos):
    sayac = {}
    for e in emos:
        if e is not None:
            sayac[e] = sayac.get(e, 0) + 1
    return _en_cok(sayac)


def _en_cok(sayac):
    """En sık değer; eşitlikte alfabetik ilk (sıra/ekleme düzenine bağlı değil)."""
    return min(sayac, key=lambda k: (-round(sayac[k], 9), k)) if sayac else None


def _isi(rows):
    g = [[0] * _SUTUN for _ in range(_SATIR)]
    for r in rows:
        for p in _j(r["mat_pts"], []) or []:
            try:
                u, v = float(p[0]), float(p[1])
                y = min(max(int(v * _SATIR), 0), _SATIR - 1)
                x = min(max(int(u * _SUTUN), 0), _SUTUN - 1)
            except (TypeError, ValueError, IndexError, OverflowError):
                continue
            g[y][x] += 1
    m = max(max(s) for s in g)
    return [[c / m if m else 0.0 for c in s] for s in g]


def _ozet(rows):
    """Örnek satırlarından ortak özet alanları."""
    kal = [r for r in rows if r["gaze_cal"] == 1]
    # share boş/None: pencerede bakış sayılmamış, ölçüm değil; atlanır.
    # Dolu share'de "materyal" yoksa o bölgeye bakılmamıştır (0).
    bak, bak_sid = [], set()
    for r in kal:
        sh = _j(r["share"], {})
        if isinstance(sh, dict) and sh:
            bak.append(sh.get("materyal") or 0)
            bak_sid.add(r["sid"])
    return {
        "bakma_pct": round(100 * sum(bak) / len(bak)) if bak else None,
        "ort_dikkat": _yuv(_ort(r["attention"] for r in rows)),
        "ort_enerji": _yuv(_ort(r["energy"] for r in rows)),
        "baskin_duygu": _baskin(r["emotion"] for r in rows),
        "n_ornek": len(rows),
        "n_kalibreli": len({r["sid"] for r in kal}),
        "n_bakma": len(bak_sid),   # bakma_pct ortalamasına en az bir örnekle katılan öğrenci
        "n_bakma_ornek": len(bak),   # bakma_pct'ye katkı veren örnek (kalibreli + dolu share)
        "n_kalibreli_ornek": len(kal),
    }


def kalite(kamerada_pct, kalibreli_pct, hz, kal_hata):
    if all(v is None for v in (kamerada_pct, kalibreli_pct, hz, kal_hata)):
        return "veri yok"
    i, o = KALITE_ESIK["iyi"], KALITE_ESIK["orta"]

    def ge(v, e):
        return v is not None and v >= e
    if (ge(kamerada_pct, i["kamerada"]) and ge(kalibreli_pct, i["kalibreli"])
            and ge(hz, i["hz"]) and (kal_hata is None or kal_hata <= i["hata"])):
        return "iyi"
    if ge(kamerada_pct, o["kamerada"]) and ge(kalibreli_pct, o["kalibreli"]):
        return "orta"
    return "düşük"


def _sorgu(con, sql, *a):
    return con.execute(sql, a).fetchall()


def _bitis(con, code, ended):
    if ended is not None:
        return ended
    return _sorgu(con, "SELECT MAX(t) FROM samples WHERE lesson_code=?", code)[0][0]


def kalibrasyonlar(con, ogretmen=None):
    """Ders sayfasından gelen bütün kalibrasyon raporları (öğretmen, ders, öğrenci ve o anki kurulumla)."""
    sql = ("SELECT c.*, l.name AS ders, l.teacher_id, t.name AS ogretmen, s.name AS ogrenci, s.participant_code AS pcode"
           " FROM calibrations c JOIN lessons l ON l.code=c.lesson_code LEFT JOIN teachers t ON t.id=l.teacher_id"
           " LEFT JOIN students s ON s.lesson_code=c.lesson_code AND s.sid=c.sid")
    a = []
    if ogretmen:
        sql += " WHERE l.teacher_id=?"
        a.append(ogretmen)
    out = []
    for r in _sorgu(con, sql + " ORDER BY c.t DESC", *a):
        k = _j(r["report"], {}) or {}
        ak = k.get("aktarim") if isinstance(k.get("aktarim"), dict) else {}
        gl = k.get("gazelab") if isinstance(k.get("gazelab"), dict) else {}
        kur = _sorgu(con, "SELECT setup FROM setups WHERE lesson_code=? AND sid=? AND t<=? ORDER BY t DESC LIMIT 1",
                     r["lesson_code"], r["sid"], r["t"] + 5)
        kur = _j(kur[0]["setup"], {}) if kur else {}
        out.append({"t": r["t"], "at": r["at"], "code": r["lesson_code"], "ders": r["ders"], "sid": r["sid"],
                    "ogrenci": r["ogrenci"], "pcode": r["pcode"], "teacher_id": r["teacher_id"], "ogretmen": r["ogretmen"],
                    "acc": k.get("acc"), "hit3": k.get("hit3"), "gl_acc": gl.get("acc"), "gl_prec": gl.get("prec"),
                    "model": ak.get("ad") or "bizim (ana model)", "model_kod": ak.get("kod") or "biz", "gerekce": ak.get("gerekce"),
                    "kaynak": k.get("kaynak"), "n": k.get("n"), "zoom": k.get("zoom"), "kamera": k.get("kamera") or kur.get("kamera"),
                    "ekran": kur.get("ekran"), "pencere": kur.get("pencere"), "uzaklik": kur.get("uzaklikCm"),
                    "tarayici": kur.get("tarayici"), "kameraKonumu": (k.get("kameraKonumu") or {}).get("metin")})
    return out


def dersler(con, ara=None, bas=None, bit=None, ogretmen=None):
    sql, a = ("SELECT l.*, t.name AS teacher_name FROM lessons l LEFT JOIN teachers t ON t.id=l.teacher_id"
              " WHERE 1=1"), []
    if ogretmen == "-":
        sql += " AND l.teacher_id IS NULL"
    elif ogretmen:
        sql += " AND l.teacher_id=?"
        a.append(ogretmen)
    if ara:
        sql += " AND (l.name LIKE ? OR l.topic LIKE ? OR l.code LIKE ? OR t.name LIKE ?)"
        a += [f"%{ara}%"] * 4
    if bas is not None:
        sql += " AND l.created>=?"
        a.append(bas)
    if bit is not None:
        sql += " AND l.created<=?"
        a.append(bit)
    out = []
    for d in _sorgu(con, sql + " ORDER BY l.created DESC", *a):
        c = d["code"]
        son = _bitis(con, c, d["ended"])
        ok = son is not None and d["created"] is not None
        ornek = _sorgu(con, "SELECT attention, gaze_cal FROM samples"
                            " WHERE lesson_code=?", c)
        kal = sum(1 for r in ornek if r["gaze_cal"] == 1)
        tur = {r[0]: r[1] for r in _sorgu(
            con, "SELECT kind, COUNT(*) FROM materials WHERE lesson_code=?"
                 " GROUP BY kind", c)}
        row = {"code": c, "name": d["name"], "topic": d["topic"],
               "teacher_id": d["teacher_id"], "teacher_name": d["teacher_name"],
               "created": d["created"], "ended": d["ended"],
               "sure_dk": round(max(0, son - d["created"]) / 60, 1) if ok else None,
               "n_ogrenci": _sorgu(
                   con, "SELECT COUNT(*) FROM students WHERE lesson_code=?", c)[0][0],
               "n_materyal": sum(tur.values()),
               "n_insan": tur.get("insan", 0), "n_yz": tur.get("yz", 0),
               "ort_dikkat": _yuv(_ort(r["attention"] for r in ornek)),
               "kalibreli_pct": _pct(kal, len(ornek)),
               # 09.12: kamerayı açan (kurulum kaydı olan) ve bakış testini bitiren öğrenci sayısı
               "n_kamerali": _sorgu(con, "SELECT COUNT(DISTINCT sid) FROM setups WHERE lesson_code=?", c)[0][0],
               "n_bakis_bitti": _bakis_bitti_say(con, c)}
        if d["ended"] is None:
            row["bitmedi"] = True
        out.append(row)
    return out


def _bakis_bitti_say(con, code):
    try:
        return _sorgu(con, "SELECT COUNT(DISTINCT sid) FROM bakis_testleri WHERE lesson_code=? AND durum='bitti'", code)[0][0]
    except sqlite3.OperationalError:   # eski veritabanı: tablo yok
        return 0


def _span_sure(con, code, ended):
    son = _bitis(con, code, ended)
    top = {}
    for s in _sorgu(con, "SELECT * FROM material_spans WHERE lesson_code=?", code):
        bit = s["t_end"] if s["t_end"] is not None else son
        if bit is not None and s["t_start"] is not None:
            top[s["material_id"]] = (top.get(s["material_id"], 0)
                                     + max(0, bit - s["t_start"]))
    return top


def _olaylar(con, sql, *a):
    return [{"sid": r["sid"], "t": r["t"], "kind": r["kind"], "data": _j(r["data"])}
            for r in _sorgu(con, sql, *a)]


def _son_hata(con, code, sid):
    r = _sorgu(con, "SELECT report FROM calibrations WHERE lesson_code=? AND sid=?"
                    " ORDER BY rowid DESC LIMIT 1", code, sid)
    rep = _j(r[0][0], {}) if r else {}
    acc = rep.get("acc") if isinstance(rep, dict) else None
    return acc if isinstance(acc, (int, float)) else None


def _kalite_ozet(rs, kal_hata):
    n = len(rs)
    kal = [r for r in rs if r["gaze_cal"] == 1]
    kam = _pct(sum(1 for r in rs if r["face"] == 1), n)
    kp = _pct(len(kal), n)
    nokta = sum(len(_j(r["gaze"], []) or []) for r in kal)
    hz = round(nokta / (len(kal) * 2), 1) if kal else None
    return {"kamerada_pct": kam, "kalibreli_pct": kp, "hz": hz,
            "kal_hata": kal_hata, "not": kalite(kam, kp, hz, kal_hata)}


def _say(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _tar_ayir(s):
    """'Chrome 120.0.1' -> ('Chrome', '120.0.1'); ayrılamıyorsa (s, None)."""
    if not isinstance(s, str) or not s.strip():
        return None, None
    ad, _, sur = s.strip().rpartition(" ")
    return (ad, sur) if ad and sur[:1].isdigit() else (s.strip(), None)


def _d(v):
    return v if isinstance(v, dict) else {}


def _l(v):
    return v if isinstance(v, list) else []


def _os_ua(c2):
    pl = _d(c2.get("uaVeri")).get("platform")
    if isinstance(pl, str) and pl:
        return pl
    ua = c2.get("ua") if isinstance(c2.get("ua"), str) else ""
    for anahtar, ad in (("Windows NT 10.0", "Windows 10/11"), ("Android", "Android"), ("CrOS", "ChromeOS"),
                        ("Mac OS X", "macOS"), ("Linux", "Linux")):
        if anahtar in ua:
            return ad
    return None


CIHAZ_ALAN = ("tarayici", "tarayiciSurum", "isletimSistemi", "cekirdek", "bellekGB", "gpu", "gpuVendor", "kamera",
              "kameraCozunurluk", "kameraFpsAyar", "kameraFpsOlculen", "islemeFps", "delegate", "isci")


def cihaz_ozet(setup):
    """Kurulum JSON'undan düz cihaz özeti. cihazOzet varsa o; eksik alanlar cihazTam, sonra cihaz2 ve kurulumun
    kendi alanlarından (tarayici, kamera, fps, islemeFps, isci) türetilir. Türetilemeyen None. Kurulum yoksa ya da
    istemci JSON'u beklenen biçimde değilse None (hata fırlatmaz)."""
    try:
        return _cihaz_ozet(setup)
    except (TypeError, ValueError, AttributeError, KeyError):
        return None


def _cihaz_ozet(setup):
    if not isinstance(setup, dict):
        return None
    c2, tam = _d(setup.get("cihaz2")), _d(setup.get("cihazTam"))
    g, k = _d(tam.get("gpu")), _d(tam.get("kamera"))
    ay, d = _d(k.get("ayar")), _d(tam.get("diger"))
    tar, sur = _tar_ayir(setup.get("tarayici"))
    cozun = (f"{int(ay['width'])}x{int(ay['height'])}" if _say(ay.get("width")) and _say(ay.get("height")) else None)
    tur = {
        "tarayici": tar, "tarayiciSurum": sur, "isletimSistemi": _os_ua(c2) if c2 else None,
        "cekirdek": _d(tam.get("islemci")).get("mantiksalCekirdek", c2.get("cekirdek")),
        "bellekGB": _d(tam.get("bellek")).get("deviceMemoryGB", c2.get("bellekGB")),
        "gpu": g.get("webglRenderer") or c2.get("gpu") or None, "gpuVendor": g.get("webglVendor") or None,
        "kamera": k.get("label") or None, "kameraCozunurluk": cozun or setup.get("kamera") or None,
        "kameraFpsAyar": ay.get("frameRate") if _say(ay.get("frameRate")) else setup.get("fps"),
        "kameraFpsOlculen": None, "islemeFps": setup.get("islemeFps"),
        "delegate": d.get("mediapipeDelegate"),
        "isci": d["isci"] if isinstance(d.get("isci"), bool) else setup.get("isci"),
    }
    oz = _d(setup.get("cihazOzet"))
    out = {a: (oz[a] if oz.get(a) is not None else tur[a]) for a in CIHAZ_ALAN}
    # istemciden gelen değerler yalnız düz değer olabilir (dict/list özet alanına sızmasın)
    out = {a: (v if v is None or isinstance(v, (str, int, float, bool)) else None) for a, v in out.items()}
    if all(v is None for v in out.values()):
        return None
    return out


# 09.12: cihazlar sayfası ayrıntısı. Kurulumun cihazTam'ından + öğrencinin son biten bakış testi dosyasından
# (ölçülen kamera fps'i, gözlük, ölçülen ekran inç). Ders kurulumu kameranın gerçek hızını ölçmez; o yüzden kaynak yazılır.
CIHAZ_DETAY_ALAN = ("ekran", "ekranKullanilabilir", "dpr", "renkDerinligi", "tamEkran", "pencere", "jsHeapMB",
                    "webgl2", "webgpu", "webgpuMimari", "kameraMaks", "videoGirisSayisi", "agTuru", "agHizMbps",
                    "agGecikmeMs", "dil", "saatDilimi", "dokunmatikNokta", "uzaklikCm", "isciGecikmeMs",
                    "gozluk", "ekranInc", "ekranIncYontem", "kameraFpsOlculen", "kameraFpsKaynak",
                    "kameraKonum", "kameraTur", "izlemeEnIyi")
_TEST_CIHAZ = {}   # yol -> (mtime, sonuç); test dosyası değişmedikçe yeniden okunmaz


def bakis_cihaz(test_dir, dosya):
    """Bakış testi dosyasından cihaz ölçüleri; dosya yok/okunamazsa None."""
    yol = _klasor_dosya(test_dir, os.path.basename(dosya or ""))
    if not yol:
        return None
    try:
        mt = os.path.getmtime(yol)
        if yol in _TEST_CIHAZ and _TEST_CIHAZ[yol][0] == mt:
            return _TEST_CIHAZ[yol][1]
        with open(yol, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    oz, kat = _d(d.get("cihazOzet")), _d(d.get("katilimci"))
    eb = _d(kat.get("ekranBoyu"))
    inc = _say(eb.get("kartInc")) if eb.get("yontem") == "kart" and _say(eb.get("kartInc")) else _say(eb.get("inc"))
    ky = _d(kat.get("kameraYeri"))
    iz = {k: _say(_d(v).get("medyan")) for k, v in _d(_d(d.get("izleme")).get("hata")).items()}
    iz = {k: v for k, v in iz.items() if v is not None}
    out = {"kameraFpsOlculen": _say(oz.get("kameraFpsOlculen")),
           # 09.12: kamera konumu (katılımcı beyanı) ve hareketli noktada en iyi yöntemin medyan hatası
           "kameraKonum": ky.get("konum") if isinstance(ky.get("konum"), str) else None,
           "kameraTur": ky.get("tur") if isinstance(ky.get("tur"), str) else None,
           "izlemeEnIyi": (lambda k: f"{k} {iz[k]:g} px")(min(iz, key=iz.get)) if iz else None,
           "gozluk": kat.get("gozluk") if isinstance(kat.get("gozluk"), str) else None,
           "ekranInc": inc, "ekranIncYontem": eb.get("yontem") if isinstance(eb.get("yontem"), str) else None}
    _TEST_CIHAZ[yol] = (mt, out)
    return out


def cihaz_detay(setup, bakis=None):
    """Düz ayrıntı sözlüğü (CIHAZ_DETAY_ALAN); bilinmeyen alan None."""
    setup, bakis = _d(setup), _d(bakis)
    tam = _d(setup.get("cihazTam"))
    e, k, ag, dg = _d(tam.get("ekran")), _d(tam.get("kamera")), _d(tam.get("ag")), _d(tam.get("diger"))
    g, yt = _d(tam.get("gpu")), _d(_d(tam.get("kamera")).get("yetenek"))
    iki = lambda a, b: f"{int(a)}×{int(b)}" if _say(a) and _say(b) else None
    yazi = lambda v: v if isinstance(v, str) and v else None
    bool_ = lambda v: v if isinstance(v, bool) else None
    kmaks = iki(yt.get("maxWidth"), yt.get("maxHeight"))
    if kmaks and _say(yt.get("maxFrameRate")):
        kmaks += f" @{yt['maxFrameRate']:g}"
    fps = _say(bakis.get("kameraFpsOlculen"))
    out = {
        "ekran": iki(e.get("width"), e.get("height")), "ekranKullanilabilir": iki(e.get("availWidth"), e.get("availHeight")),
        "dpr": _say(e.get("dpr")), "renkDerinligi": _say(e.get("colorDepth")), "tamEkran": bool_(e.get("tamEkran")),
        "pencere": iki(e.get("innerW"), e.get("innerH")), "jsHeapMB": _say(_d(tam.get("bellek")).get("jsHeapLimitMB")),
        "webgl2": bool_(g.get("webgl2")), "webgpu": bool_(g.get("webgpu")),
        "webgpuMimari": yazi(_d(g.get("webgpuAdapter")).get("architecture")),
        "kameraMaks": kmaks, "videoGirisSayisi": _say(k.get("videoGirisSayisi")),
        "agTuru": yazi(ag.get("effectiveType")), "agHizMbps": _say(ag.get("downlinkMbps")), "agGecikmeMs": _say(ag.get("rttMs")),
        "dil": yazi(dg.get("dil")), "saatDilimi": yazi(dg.get("saatDilimi")), "dokunmatikNokta": _say(dg.get("dokunmatikNokta")),
        "uzaklikCm": _say(setup.get("uzaklikCm")), "isciGecikmeMs": _say(setup.get("gecikmeMs")),
        "gozluk": yazi(bakis.get("gozluk")), "ekranInc": _say(bakis.get("ekranInc")), "ekranIncYontem": yazi(bakis.get("ekranIncYontem")),
        "kameraFpsOlculen": fps, "kameraFpsKaynak": "bakış testi" if fps is not None else None,
        "kameraKonum": yazi(bakis.get("kameraKonum")), "kameraTur": yazi(bakis.get("kameraTur")), "izlemeEnIyi": yazi(bakis.get("izlemeEnIyi")),
    }
    return {a: out.get(a) for a in CIHAZ_DETAY_ALAN}


def _medyan(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2)


def _ham_medyan(satirlar):
    """satirlar: (tab_hidden, ham) çiftleri. Yalnız sekme görünürken alınan örnekler (gizli sekmede tarayıcı kare
    işlemez, 0 gerçek cihaz hızı değildir). Değer yoksa None."""
    f, g = [], []
    for gizli, ham in satirlar:
        if gizli:
            continue
        h = _j(ham, {}) if not isinstance(ham, dict) else ham
        h = h if isinstance(h, dict) else {}
        if _say(h.get("islemeFps")) is not None:
            f.append(h["islemeFps"])
        if _say(h.get("isciGecikmeMs")) is not None:
            g.append(h["isciGecikmeMs"])
    if not f and not g:
        return None
    yuv = lambda x: None if x is None else round(x, 1)
    return {"islemeFps": yuv(_medyan(f)), "isciGecikmeMs": yuv(_medyan(g)), "n": len(f)}


def _ham_satirlar(con, code, sid=None):
    """sid → [(t, tab_hidden, ham)] (ham ölçüsü olan örnekler). Eski veritabanında ham sütunu yoksa boş."""
    sql = "SELECT sid, t, tab_hidden, ham FROM samples WHERE lesson_code=? AND ham IS NOT NULL" + (" AND sid=?" if sid else "") + " ORDER BY t"
    try:
        rs = _sorgu(con, sql, *((code, sid) if sid else (code,)))
    except sqlite3.OperationalError:
        return {}
    out = {}
    for r in rs:
        out.setdefault(r["sid"], []).append((r["t"], r["tab_hidden"], r["ham"]))
    return out


def ham_isleme(con, code, sid):
    """09.12: dersin ham ölçümlerinden (≈2 sn'de bir) işlenen kare/sn ve işçi gecikmesi medyanı, sekme görünürken.
    Kurulum satırı ilk gönderimde açıldığı için orada bu iki değer hep boştur; ölçümler ham alanında durur."""
    return _ham_medyan([(g, h) for _, g, h in _ham_satirlar(con, code, sid).get(sid, [])])


HAM_KAYNAK = "dersin ham ölçümleri, sekme görünürken medyan"


def bas_ozet(hsat):
    """09.12: baş uyarıları, dersin ham ölçümlerinden. hsat: [(t, tab_hidden, ham)].
    tasma: yüz görülen örneklerde başın kalibrasyonda öğrenilen ekran alanı dışına taşıdığı örneklerin payı (ham.basTasma,
    09.12'den önceki kayıtlarda yok). fark: kalibrasyondaki baş duruşuna göre mutlak sapmanın medyanı (ham.basFark;
    yaw/pitch/roll derece, uzaklık cm). Ölçüm yoksa None (uydurulmaz)."""
    tas, fk = [], {"yaw": [], "pitch": [], "roll": [], "dist": []}
    for _, gizli, h in hsat:
        h = _j(h) if isinstance(h, str) else h
        if not isinstance(h, dict) or gizli or not h.get("yuzN"):
            continue
        if h.get("basTasma") in (0, 1):
            tas.append(h["basTasma"])
        bf = h.get("basFark")
        if isinstance(bf, dict):
            for k in fk:
                v = bf.get(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    fk[k].append(abs(v))
    if not tas and not any(fk.values()):
        return None
    return {"tasma_pct": round(100 * sum(tas) / len(tas)) if tas else None, "tasma_n": len(tas),
            "fark": {k: (round(_medyan(v), 1) if v else None) for k, v in fk.items()}, "fark_n": len(fk["yaw"])}


def _ogr_cihaz(setup, bakis_satir, test_dir, ham=None):
    """(cihaz özeti, ayrıntı): özetteki ölçülen fps kurulumda yoksa son biten bakış testinden; işlenen kare/sn ve işçi
    gecikmesi kurulumda yoksa dersin ham ölçümlerinin medyanından (ham_isleme) doldurulur."""
    biten = [r for r in bakis_satir if r["durum"] == "bitti"]
    bc = bakis_cihaz(test_dir, biten[-1]["dosya"]) if biten and test_dir else None
    oz, det = cihaz_ozet(setup), cihaz_detay(setup, bc)
    if oz is not None and oz.get("kameraFpsOlculen") is None and det["kameraFpsOlculen"] is not None:
        oz = dict(oz, kameraFpsOlculen=det["kameraFpsOlculen"])
    if ham:
        if oz is not None and oz.get("islemeFps") is None and ham["islemeFps"] is not None:
            oz = dict(oz, islemeFps=ham["islemeFps"])
        if det["isciGecikmeMs"] is None and ham["isciGecikmeMs"] is not None:
            det = dict(det, isciGecikmeMs=ham["isciGecikmeMs"])
    return oz, det


def cihaz_tam(setup):
    """Öğrenci görünümü için ayrıntılı cihaz bilgisi: cihazTam (varsa) ya da cihaz2, kaynağı belirtilir; yoksa None."""
    if not isinstance(setup, dict):
        return None
    if isinstance(setup.get("cihazTam"), dict):
        return {"kaynak": "cihazTam", "veri": setup["cihazTam"]}
    if isinstance(setup.get("cihaz2"), dict):
        return {"kaynak": "cihaz2", "veri": setup["cihaz2"]}
    return None


def _durum(son):
    if son is None:
        return "baslamadi"
    if son["durum"] == "bitti":
        return "bitti" if son["model"] else "bitmedi"   # öğretmen paneliyle aynı kural
    if son["durum"] == "durdu":
        return "durdu"   # 09.12: kalibrasyon durdu (ör. yüz profili alınamadı)
    return "suruyor"


def _bakis_ozet(satirlar):
    """satirlar: bakis_testleri satırları (zaman artan). Durum son denemeden; GL px / model son biten denemeden."""
    if not satirlar:
        return {"durum": "baslamadi", "deneme": 0, "gl_acc": None, "model": None, "t": None}
    son = satirlar[-1]
    biten = [r for r in satirlar if r["durum"] == "bitti"]
    kaynak = biten[-1] if biten else son
    return {"durum": _durum(son), "deneme": len(satirlar), "gl_acc": kaynak["gl_acc"],
            "model": kaynak["model"] if biten else None, "t": son["t"]}


def _bakis_satirlari(con, code, sid=None):
    sql = "SELECT * FROM bakis_testleri WHERE lesson_code=?" + (" AND sid=?" if sid else "") + " ORDER BY t, rowid"
    try:
        return _sorgu(con, sql, *((code, sid) if sid else (code,)))
    except sqlite3.OperationalError:   # eski veritabanı: tablo yok
        return []


def _onay(s):
    kol = s.keys()
    t = s["onay_t"] if "onay_t" in kol else None
    surum = s["onay_surum"] if "onay_surum" in kol else None
    return {"var": t is not None, "t": t, "surum": surum}


def _son_kurulumlar(con, code):
    son = {}
    for r in _sorgu(con, "SELECT sid, setup FROM setups WHERE lesson_code=? ORDER BY rowid", code):
        son[r["sid"]] = _j(r["setup"])
    return son


def cihazlar(con, test_dir=None):
    """Bütün derslerdeki öğrencilerin cihaz özeti, bakış testi durumu ve GazeLab doğruluğu (tek liste)."""
    out = []
    for d in _sorgu(con, "SELECT code, name FROM lessons ORDER BY created DESC, rowid DESC"):
        kur = _son_kurulumlar(con, d["code"])
        hs = _ham_satirlar(con, d["code"])
        bk = {}
        for r in _bakis_satirlari(con, d["code"]):
            bk.setdefault(r["sid"], []).append(r)
        for s in _sorgu(con, "SELECT * FROM students WHERE lesson_code=? ORDER BY joined", d["code"]):
            out.append({"code": d["code"], "ders": d["name"], "sid": s["sid"], "name": s["name"],
                        "participant_code": s["participant_code"],
                        "cihaz": None, "cihazDetay": None, "bakis": _bakis_ozet(bk.get(s["sid"], [])),
                        "onay": _onay(s)})
            out[-1]["cihaz"], out[-1]["cihazDetay"] = _ogr_cihaz(kur.get(s["sid"]), bk.get(s["sid"], []), test_dir,
                                                                 _ham_medyan([(g, h) for _, g, h in hs.get(s["sid"], [])]))
    return out


# ---- 14.12: genel (sayfa) bakış ısısı, HSEmotion, bakışın neden gelmediği, etkileşim özeti. Ölçüm yoksa None / "kayıt yok".
def _hamv(r):
    """Örnek satırının ham alanı (eski veritabanında sütun yoksa None)."""
    return r["ham"] if "ham" in r.keys() else None


def _ham_dict(h):
    h = _j(h) if isinstance(h, str) else h
    return h if isinstance(h, dict) else {}


def sayfa_isi(rows):
    """İyi kalibreli örneklerin sayfa izi (samples.gaze: [[ms, x, y]], x/y sayfa oranı) noktalarından 18×32 ızgara (0–1).
    Sayfa içi: 0≤x<1 ve 0≤y<1; dışındakiler ızgaraya girmez, ayrıca sayılır. Örneğe ait olmayan eski noktalar
    (BAKIS_ESKI_MS) atlanır. Hiç nokta yoksa None."""
    g = [[0] * _SUTUN for _ in range(_SATIR)]
    ic = dis = 0
    sidler = set()
    for r in rows:
        if r["gaze_cal"] != 1:
            continue
        for p in _j(r["gaze"], []) or []:
            try:
                if p[0] < BAKIS_ESKI_MS:
                    continue
                x, y = float(p[1]), float(p[2])
            except (TypeError, ValueError, IndexError):
                continue
            if not (math.isfinite(x) and math.isfinite(y)):
                continue
            sidler.add(r["sid"])
            if 0 <= x < 1 and 0 <= y < 1:
                g[int(y * _SATIR)][int(x * _SUTUN)] += 1
                ic += 1
            else:
                dis += 1
    if not ic + dis:
        return None
    m = max(max(s) for s in g)
    return {"isi": [[c / m for c in s] for s in g] if m else None, "nokta": ic, "disari": dis,
            "disari_pct": _pct(dis, ic + dis), "n_ogr": len(sidler)}


HSE_SINIF = ("Anger", "Contempt", "Disgust", "Fear", "Happiness", "Neutral", "Sadness", "Surprise")


def _hse(h):
    x = _ham_dict(h).get("hse")
    return x if isinstance(x, dict) and x.get("top") in HSE_SINIF else None


def hse_ozet(satirlar):
    """satirlar: (sid, ham) çiftleri. HSEmotion (ham.hse) en olası sınıf dağılımı (% örnek) ve ortalama valence/arousal.
    Ölçüm yoksa None."""
    sayi, v, a, sidler = {}, [], [], set()
    for sid, ham in satirlar:
        x = _hse(ham)
        if not x:
            continue
        sayi[x["top"]] = sayi.get(x["top"], 0) + 1
        sidler.add(sid)
        if _say(x.get("valence")) is not None:
            v.append(x["valence"])
        if _say(x.get("arousal")) is not None:
            a.append(x["arousal"])
    n = sum(sayi.values())
    if not n:
        return None
    return {"n": n, "n_ogr": len(sidler), "sayi": sayi, "yuzde": {k: _pct(c, n) for k, c in sayi.items()},
            "baskin": _en_cok(sayi), "valence": _yuv(_ort(v), 2), "arousal": _yuv(_ort(a), 2), "n_va": min(len(v), len(a))}


def hse_zaman(rows):
    """Öğrencinin örneklerinden [t, valence, arousal] (yalnız HSE ölçümü olan örnekler; eksik değer None)."""
    out = []
    for r in rows:
        x = _hse(r["ham"])
        if x:
            out.append([r["t"], _say(x.get("valence")), _say(x.get("arousal"))])
    return out


BAKIS_DURUM_AD = {"model_yok": "kalibrasyon yok", "ekran_degisti": "ekran değişti", "takip_yok": "bakış takibi başlamadı",
                  "kaba": "kalibrasyon zayıf", "pencere_kucuk": "pencere çok küçük",
                  "yer_olculmedi": "sayfanın ekrandaki yeri ölçülmedi", "aktif": "aktif"}


def bakis_durum_ozet(hamlar):
    """ham.bakisDurum (14.12'den itibaren kaydedilir) dağılımı. kayitsiz: alanı olmayan örnek (eski kayıt; tahmin edilmez).
    en_sik_neden: "aktif" dışındaki en sık durum (yoksa None)."""
    sayi, kayitsiz = {}, 0
    for h in hamlar:
        d = _ham_dict(h).get("bakisDurum")
        if d in BAKIS_DURUM_AD:
            sayi[d] = sayi.get(d, 0) + 1
        else:
            kayitsiz += 1
    n = sum(sayi.values())
    return {"n": n, "kayitsiz": kayitsiz, "sayi": sayi, "yuzde": {k: _pct(c, n) for k, c in sayi.items()},
            "en_sik_neden": _en_cok({k: c for k, c in sayi.items() if k != "aktif"})}


def _dict(v):
    return v if isinstance(v, dict) else {}


def etkilesim_ozet(olaylar):
    """Ders olaylarından (_olaylar) etkileşim özeti: evet/hayır soruları (öğrenci başına son cevap sayılır; öğrenci cevabını
    değiştirebilir), dikkat yoklaması, tepkiler ve öğrenci başına yardım işareti / uygunsuz el hareketi sayıları."""
    sorular, son = {}, {}
    dik = {"gonderim": 0, "kayit": 0, "evet": 0, "hayir": 0, "cevapsiz": 0}
    ms = []
    tepki = {"n": 0, "sayi": {}, "nasil": {}}
    ogr = {}

    def soru(pid):
        if pid not in sorular:
            sorular[pid] = {"id": pid, "t": None, "text": None, "sure": None}
        return sorular[pid]

    def ekle(sid, k):
        if sid is not None:
            o = ogr.setdefault(sid, {"yardim": 0, "yardim_goruldu": 0, "uygunsuz": 0, "poll_answer": 0,
                                     "dikkat_cevap": 0, "reaction": 0})
            o[k] += 1

    for e in olaylar:
        k, d, sid = e["kind"], _dict(e["data"]), e["sid"]
        if k == "poll":
            s = soru(d.get("id"))
            s.update(t=e["t"], text=d.get("text"), sure=d.get("sure"))
        elif k == "poll_answer":
            soru(d.get("id"))
            son[(d.get("id"), sid)] = (d.get("answer"), d.get("how"))
            ekle(sid, k)
        elif k == "dikkat_soru":
            dik["gonderim"] += 1
        elif k == "dikkat_cevap":
            dik["kayit"] += 1
            c = d.get("cevap")
            dik[c if c in ("evet", "hayir") else "cevapsiz"] += 1
            if c in ("evet", "hayir") and _say(d.get("ms")) is not None:
                ms.append(d["ms"])
            ekle(sid, k)
        elif k == "reaction":
            tepki["n"] += 1
            em = str(d.get("emoji")) if d.get("emoji") is not None else "?"
            tepki["sayi"][em] = tepki["sayi"].get(em, 0) + 1
            if d.get("how"):
                h = str(d["how"])
                tepki["nasil"][h] = tepki["nasil"].get(h, 0) + 1
            ekle(sid, k)
        elif k in ("yardim", "yardim_goruldu", "uygunsuz"):
            ekle(sid, k)
    for s in sorular.values():
        s.update({"evet": 0, "hayir": 0, "bas": {"evet": 0, "hayir": 0}, "tik": {"evet": 0, "hayir": 0}, "cevap_olay": 0})
    for (pid, _sid), (c, h) in son.items():
        s = sorular[pid]
        if c in ("evet", "hayir"):
            s[c] += 1
            if h in ("bas", "tik"):
                s[h][c] += 1
    for e in olaylar:
        if e["kind"] == "poll_answer":
            sorular[_dict(e["data"]).get("id")]["cevap_olay"] += 1
    cevapli = dik["evet"] + dik["hayir"]
    dik.update(cevap_pct=_pct(cevapli, dik["kayit"]), evet_pct=_pct(dik["evet"], cevapli),
               ort_ms=round(_ort(ms)) if ms else None)
    sira = sorted(sorular.values(), key=lambda s: (s["t"] is None, s["t"] or 0))
    return {"sorular": sira, "dikkat": dik, "tepki": tepki, "ogrenci": ogr}


def ders(con, code, test_dir=None):
    d = _sorgu(con, "SELECT * FROM lessons WHERE code=?", code)
    if not d:
        return None
    d = dict(d[0])
    d["teacher_meta"] = _j(d.get("teacher_meta"))
    rows = _sorgu(con, "SELECT * FROM samples WHERE lesson_code=? ORDER BY t", code)
    kutu = {}
    for r in rows:
        kutu.setdefault(int(r["t"] // _KUTU * _KUTU), []).append(r)
    zaman = []
    for t, rs in sorted(kutu.items()):
        duy = {}
        for r in rs:
            if r["emotion"] is not None:
                duy[r["emotion"]] = duy.get(r["emotion"], 0) + 1
        zaman.append({"t": t, "dikkat": _yuv(_ort(r["attention"] for r in rs)),
                      "enerji": _yuv(_ort(r["energy"] for r in rs)),
                      "duygular": duy, "n": len(rs)})
    sureler = _span_sure(con, code, d["ended"])
    mats = []
    for m in _sorgu(con, "SELECT * FROM materials WHERE lesson_code=? ORDER BY idx",
                    code):
        rs = [r for r in rows if r["material_id"] == m["id"]]
        o = _ozet(rs)
        mats.append({"id": m["id"], "name": m["name"], "kind": m["kind"],
                     "hasImage": bool(m["image_path"]),
                     # hiç gösterilmediyse (span yok) süre bilinmez: None, 0 değil
                     "sure_sn": _sn(sureler.get(m["id"])),
                     "n_kalibreli": o["n_kalibreli"], "bakma_pct": o["bakma_pct"],
                     "n_bakma": o["n_bakma"],
                     "ort_dikkat": o["ort_dikkat"], "ort_enerji": o["ort_enerji"],
                     "baskin_duygu": o["baskin_duygu"], "isi": _isi(rs),
                     "n_ornek": o["n_ornek"]})
    ogr = []
    kurs = _son_kurulumlar(con, code)
    hs = _ham_satirlar(con, code)
    bks = {}
    for r in _bakis_satirlari(con, code):
        bks.setdefault(r["sid"], []).append(r)
    for s in _sorgu(con, "SELECT * FROM students WHERE lesson_code=? ORDER BY joined",
                    code):
        rs = [r for r in rows if r["sid"] == s["sid"]]
        o = _ozet(rs)
        kl = _kalite_ozet(rs, _son_hata(con, code, s["sid"]))
        ogr.append({"sid": s["sid"], "name": s["name"],
                    "participant_code": s["participant_code"], "joined": s["joined"],
                    "ort_dikkat": o["ort_dikkat"], "ort_enerji": o["ort_enerji"],
                    "baskin_duygu": o["baskin_duygu"], "n_ornek": o["n_ornek"],
                    "kalite": kl, "onay": _onay(s), "bakis": _bakis_ozet(bks.get(s["sid"], [])),
                    "cihaz": None, "cihazDetay": None,
                    # 14.12: sayfa izi noktası (0 = bakış verisi yok) ve bakışın neden gelmediği (ham.bakisDurum)
                    "bakis_nokta": (lambda z: z["nokta"] + z["disari"] if z else 0)(sayfa_isi(rs)),
                    "bakis_durum": bakis_durum_ozet(_hamv(r) for r in rs)})
        ogr[-1]["cihaz"], ogr[-1]["cihazDetay"] = _ogr_cihaz(kurs.get(s["sid"]), bks.get(s["sid"], []), test_dir,
                                                             _ham_medyan([(g, h) for _, g, h in hs.get(s["sid"], [])]))
    spans = [dict(s) for s in _sorgu(
        con, "SELECT * FROM material_spans WHERE lesson_code=? ORDER BY t_start", code)]
    olaylar = _olaylar(con, "SELECT * FROM events WHERE lesson_code=? ORDER BY t", code)
    return {"ders": d, "zaman": zaman, "spans": spans, "materyaller": mats,
            "ogrenciler": ogr,
            "olaylar": olaylar,
            # 14.12: materyalden bağımsız sayfa bakış ısısı, sınıf geneli HSEmotion, etkileşim özeti
            "sayfa_isi": sayfa_isi(rows),
            "hse": hse_ozet((r["sid"], _hamv(r)) for r in rows),
            "etkilesim": etkilesim_ozet(olaylar)}


# ---- 09.12: dosyadaki yeni veriler (koyu-beyaz karşılaştırması, kamera/ışık olayları). Yalnız kayıtta olan gösterilir; yoksa None.
_KB_ALAN = ("surum", "karsilastirma", "parlaklik", "model", "dersModeli", "dersModeliOnce", "noktaKaynagi", "ton", "hata")
_GUVENLI = re.compile(r"^[\w.-]+$")


def _klasor_dosya(test_dir, *parca):
    """test_dir altındaki dosya yolu; parçalar yalnız harf/rakam/._- içerir (klasör dışına çıkılmaz). Yoksa None."""
    if not test_dir or not all(isinstance(x, str) and _GUVENLI.match(x) and x not in (".", "..") for x in parca):
        return None
    yol = os.path.join(test_dir, *parca)
    return yol if os.path.isfile(yol) else None


def koyu_beyaz(test_dir, dosya):
    """Bakış testi kaydındaki koyu-beyaz karşılaştırması (beyazTur). Nokta ayrıntıları dosyada kalır."""
    yol = _klasor_dosya(test_dir, os.path.basename(dosya or ""))
    if not yol:
        return None
    try:
        with open(yol, encoding="utf-8") as f:
            bt = json.load(f).get("beyazTur")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(bt, dict):
        return None
    return {k: bt[k] for k in _KB_ALAN if k in bt}


_KAMERA_ALAN = ("width", "height", "frameRate", "exposureMode", "exposureTime", "whiteBalanceMode", "colorTemperature", "focusMode")
_PTZ = ("pan", "tilt", "zoom")


def kamera_isik(test_dir, code, sid):
    """Ders olay günlüğünden (ders_olay/<DERS>_<sid>.jsonl) kamera açılışları, kilit, ışık uyarıları, kırpma kaymaları,
    yüz bulunamama oranları ve konum düzeltmeleri. Günlük yoksa None."""
    yol = _klasor_dosya(test_dir, "ders_olay", f"{code}_{sid}.jsonl")
    if not yol:
        return None
    E = []
    try:
        with open(yol, encoding="utf-8") as f:
            for satir in f:
                try:
                    b = json.loads(satir)
                except ValueError:
                    continue
                for o in (b.get("olaylar") if isinstance(b, dict) else None) or []:
                    if isinstance(o, list) and len(o) >= 2 and isinstance(o[1], str):
                        E.append(o)
    except OSError:
        return None
    E.sort(key=lambda o: o[0] if isinstance(o[0], (int, float)) else 0)
    r = {"acilislar": [], "kamera": None, "kilit": [], "isikUyari": [], "kirpKay": {}, "yuzsuzYuzde": [], "konumSonuc": [],
         "konumAtlandi": 0, "dikkatSoru": {"sorulan": 0, "evet": 0, "hayir": 0, "cevapsiz": 0}}
    for o in E:
        t, tur, v = o[0], o[1], (o[2] if len(o) > 2 else None)
        v = v if isinstance(v, dict) else {}
        if tur == "kameraMod":
            r["acilislar"].append({"t": t, **{k: v.get(k) for k in ("gelen", "istenen", "enCok", "modSirasi", "uyari")}})
        elif tur == "kamera":   # son açılışın ayarları (getSettings); pan/tilt/zoom yalnız kamera verdiyse
            k = {a: v[a] for a in _KAMERA_ALAN if a in v}
            ptz = {a: v[a] for a in _PTZ if a in v}
            k["ptz"] = ptz or None
            r["kamera"] = k
        elif tur == "kameraKilit":
            r["kilit"].append({"t": t, **v})
        elif tur == "isikUyari":
            r["isikUyari"].append({"t": t, **v})
        elif tur == "kirpKay":
            n = str(v.get("neden"))
            r["kirpKay"][n] = r["kirpKay"].get(n, 0) + 1
        elif tur == "kalite" and isinstance(v.get("yuzsuzYuzde"), (int, float)):
            r["yuzsuzYuzde"].append(v["yuzsuzYuzde"])
        elif tur == "dikkatSoru":   # 10.12: ders içi kısa dikkat sorusu (öğrencinin kendi beyanı)
            d = r["dikkatSoru"]
            d["sorulan"] += 1
            c = v.get("cevap")
            d[c if c in ("evet", "hayir") else "cevapsiz"] += 1
        elif tur == "konumAtlandi":   # 09.12: öğrenci "Başla"ya basmadı (atla / zaman aşımı)
            r["konumAtlandi"] += 1
        elif tur == "konumSonuc":
            r["konumSonuc"].append({"t": t, "once": v.get("once"), "olcek": v.get("olcek")})
    return r


# Örnekteki bakış noktası zamanı gönderim anına göre ms (pencere ≈2 sn). Daha eskisi o örneğe ait değildir: 09.12'ye kadar bakış
# testinden dönünce ilk örneğe ~20 sn önceki noktalar giriyordu (student.js düzeltildi; eski kayıtlar burada ayıklanır).
BAKIS_ESKI_MS = -3000


def ogrenci(con, code, sid, test_dir=None):
    s = _sorgu(con, "SELECT * FROM students WHERE lesson_code=? AND sid=?", code, sid)
    if not s:
        return None
    rs = _sorgu(con, "SELECT * FROM samples WHERE lesson_code=? AND sid=? ORDER BY t",
                code, sid)
    bakis = []
    for r in rs:
        if r["gaze_cal"] != 1:
            continue
        for p in _j(r["gaze"], []) or []:
            try:
                if p[0] < BAKIS_ESKI_MS:   # 09.12: örnek penceresinden (≈2 sn) eski nokta: bakış testinden kalma, örneğe ait değil
                    continue
                bakis.append([round(r["t"] * 1000 + p[0]), p[1], p[2]])
            except (TypeError, IndexError):
                continue
    bakis.sort(key=lambda p: p[0])
    isi = {}
    for mid in sorted({r["material_id"] for r in rs if r["material_id"] is not None}):
        isi[str(mid)] = _isi([r for r in rs if r["material_id"] == mid])
    son_kur = _son_kurulumlar(con, code).get(sid)
    bsat = _bakis_satirlari(con, code, sid)
    hsat = _ham_satirlar(con, code, sid).get(sid, [])
    ham = _ham_medyan([(g, h) for _, g, h in hsat])
    cih, _ = _ogr_cihaz(son_kur, bsat, test_dir, ham)
    # hangi değerin kurulumdan değil başka kaynaktan geldiği (yönetim ekranında not olarak gösterilir)
    kaynak = {}
    if cih and cih.get("islemeFps") is not None and _d(son_kur).get("islemeFps") is None:
        kaynak["islemeFps"] = f"{HAM_KAYNAK} (n={ham['n']})"
    if cih and cih.get("kameraFpsOlculen") is not None and cihaz_ozet(son_kur).get("kameraFpsOlculen") is None:
        kaynak["kameraFpsOlculen"] = "son biten bakış testi"
    kur = _sorgu(con, "SELECT * FROM setups WHERE lesson_code=? AND sid=? ORDER BY rowid", code, sid)
    kur_l = []
    for i, r in enumerate(kur):   # her kurulum satırı için o satırın geçerli olduğu aralıktaki ölçümlerin medyanı
        bit = kur[i + 1]["t"] if i + 1 < len(kur) else float("inf")
        kur_l.append({"t": r["t"], "setup": _j(r["setup"]),
                      "olcum": _ham_medyan([(g, h) for t, g, h in hsat if r["t"] <= t < bit])})
    return {
        "bilgi": dict(s[0]),
        "onay": _onay(s[0]),
        "bakis_denemeleri": [{"t": r["t"], "durum": r["durum"], "gl_acc": r["gl_acc"], "model": r["model"],
                              "dosya": r["dosya"], "koyu_beyaz": koyu_beyaz(test_dir, r["dosya"])}
                             for r in bsat],
        "kamera_isik": kamera_isik(test_dir, code, sid),
        "cihaz": cih, "cihaz_kaynak": kaynak,
        "cihaz_tam": cihaz_tam(son_kur),
        "kalite": _kalite_ozet(rs, _son_hata(con, code, sid)),
        "bas": bas_ozet(hsat),
        "bakis_olay": bakis_olay.ogrenci(test_dir, code, sid),   # 10.12: yaklaşık fiksasyon/sıçrama (ders kareleri)
        "ornekler": [[r["t"], r["attention"], r["energy"], r["emotion"],
                      r["material_id"]] for r in rs],
        "bakis": bakis,
        "kurulumlar": kur_l,
        "kalibrasyonlar": [{"t": r["t"], "at": r["at"], "report": _j(r["report"])}
                           for r in _sorgu(
            con, "SELECT * FROM calibrations WHERE lesson_code=? AND sid=?"
                 " ORDER BY rowid", code, sid)],
        "olaylar": _olaylar(
            con, "SELECT * FROM events WHERE lesson_code=? AND sid=? ORDER BY t",
            code, sid),
        "isi": isi,
        # 14.12: sayfa bakış ısısı, HSEmotion özeti ve zaman serisi, bakış durumu dağılımı
        "sayfa_isi": sayfa_isi(rs),
        "hse": hse_ozet((r["sid"], _hamv(r)) for r in rs),
        "hse_zaman": hse_zaman({"t": r["t"], "ham": _hamv(r)} for r in rs),
        "bakis_durum": bakis_durum_ozet(_hamv(r) for r in rs),
    }


def _secili(con, dersler):
    if dersler is None:
        return [r[0] for r in _sorgu(con, "SELECT code FROM lessons ORDER BY created")]
    return list(dersler)


def _grup_ozet(rs):
    """Grup değeri = ders × öğrenci (lesson_code, sid) başına değerlerin ortalaması (örnek ağırlıklı havuz değil).
    Her ölçünün n'i = o ölçüye değer veren ders × öğrenci sayısı; n_ornek yalnız ikincil bilgi."""
    kisi = {}
    for r in rs:
        kisi.setdefault((r["lesson_code"], r["sid"]), []).append(r)
    bak, dik, ene, duy = [], [], [], []
    for krs in kisi.values():
        b = []
        for r in krs:
            if r["gaze_cal"] == 1:
                sh = _j(r["share"], {})
                if isinstance(sh, dict) and sh:   # _ozet ile aynı tanım
                    b.append(sh.get("materyal") or 0)
        if b:
            bak.append(100 * sum(b) / len(b))
        for hedef, alan in ((dik, "attention"), (ene, "energy")):
            v = _ort(r[alan] for r in krs)
            if v is not None:
                hedef.append(v)
        e = [r["emotion"] for r in krs if r["emotion"] is not None]
        if e:
            duy.append({k: e.count(k) / len(e) for k in sorted(set(e))})
    dag = {}
    for d in duy:   # öğrenci başına duygu payları, öğrenciler üzerinden ortalama
        for k, v in d.items():
            dag[k] = dag.get(k, 0) + v / len(duy)
    return {"bakma_pct": round(_ort(bak)) if bak else None, "n_bakma": len(bak),
            "ort_dikkat": _yuv(_ort(dik)), "n_dikkat": len(dik),
            "ort_enerji": _yuv(_ort(ene)), "n_enerji": len(ene),
            "duygu_pct": {k: round(100 * v) for k, v in sorted(dag.items())},
            "baskin_duygu": _en_cok(dag), "n_duygu": len(duy),
            "n_ogrenci": len(kisi), "n_ornek": len(rs)}


def _materyalli_ornekler(con, codes):
    """Örnek + materyal türü/adı + öğrenci adı/katılımcı kodu."""
    if not codes:
        return []
    q = ",".join("?" * len(codes))
    return _sorgu(
        con, "SELECT s.*, m.kind AS kind, m.name AS mname,"
             " st.participant_code AS pc, st.name AS sname FROM samples s"
             " JOIN materials m ON m.id=s.material_id"
             " LEFT JOIN students st ON st.lesson_code=s.lesson_code AND st.sid=s.sid"
             f" WHERE s.lesson_code IN ({q}) ORDER BY s.lesson_code, s.sid, s.t",
        *codes)


def karsilastirma(con, dersler=None):
    rows = _materyalli_ornekler(con, _secili(con, dersler))
    tur = {k: _grup_ozet([r for r in rows if r["kind"] == k])
           for k in ("insan", "yz", "diger")}
    kisi = {}
    for r in rows:
        if r["pc"] and r["kind"] in ("insan", "yz"):
            kisi.setdefault(r["pc"], {"insan": [], "yz": []})[r["kind"]].append(r)
    esl = [{"katilimci": k, "insan": _grup_ozet(v["insan"]), "yz": _grup_ozet(v["yz"])}
           for k, v in sorted(kisi.items()) if v["insan"] and v["yz"]]
    kodsuz = {(r["lesson_code"], r["sid"]) for r in rows if not r["pc"]}
    return {"tur": tur, "eslesik": esl, "kodsuz_n": len(kodsuz)}


def _hucre(v):
    if v is None:
        return ""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v   # tablo programı formül enjeksiyonuna karşı
    return v


def _csv(satirlar):
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    for s in satirlar:
        w.writerow([_hucre(v) for v in s])
    return b.getvalue()


def csv_uzun(con, dersler=None):
    codes = _secili(con, dersler)
    out = [["ders", "katilimci", "ogrenci", "materyal", "tur", "sure_sn", "bakma_pct",
            "n_bakma_ornek", "n_kalibreli_ornek", "ort_dikkat", "ort_enerji", "baskin_duygu",
            "n_ornek"]]
    sure = {}
    for c in codes:
        e = _sorgu(con, "SELECT ended FROM lessons WHERE code=?", c)
        if e:
            sure.update(_span_sure(con, c, e[0][0]))
    grup = {}
    for r in _materyalli_ornekler(con, codes):
        grup.setdefault((r["lesson_code"], r["sid"], r["material_id"]), []).append(r)
    for (c, sid, mid), rs in grup.items():
        r0, o = rs[0], _ozet(rs)
        out.append([c, r0["pc"], r0["sname"] or sid, r0["mname"], r0["kind"],
                    _sn(sure.get(mid)), o["bakma_pct"], o["n_bakma_ornek"],
                    o["n_kalibreli_ornek"], o["ort_dikkat"], o["ort_enerji"],
                    o["baskin_duygu"], o["n_ornek"]])
    return _csv(out)


# samples.ham (2 sn ham yüz ölçüsü özeti, static/analyzer.js HamToplayici) düzleştirilmiş sütunları: "yaw_ort" → ham["yaw"]["ort"]
HAM_SUTUN = ("n", "yuzN", "ms", "yaw_ort", "yaw_min", "yaw_max", "pitch_ort", "pitch_min", "pitch_max",
             "ear_ort", "ear_min", "mar_ort", "mar_max", "kirpma",
             "ifade_neutral", "ifade_happy", "ifade_sad", "ifade_angry", "ifade_fearful", "ifade_disgusted",
             "ifade_surprised", "pose3_yaw", "pose3_pitch", "pose3_roll", "pose3_dist", "pose3_n",
             "islemeFps", "isciGecikmeMs", "taban_yaw", "taban_pitch", "taban_ear")


def _ham_duz(metin):
    h = _j(metin)
    if not isinstance(h, dict):
        return [None] * len(HAM_SUTUN)
    out = []
    for ad in HAM_SUTUN:
        k, _, alt = ad.partition("_")
        v = h.get(ad) if not alt or ad in h else (h.get(k) or {}).get(alt) if isinstance(h.get(k), dict) else None
        out.append(v)
    return out


def csv_ham(con, code):
    out = [["ders", "ogrenci", "t", "material_id", "attention", "energy", "emotion",
            "face", "away", "eyes_closed", "tab_hidden", "gaze_cal", "coarse",
            "share", "mat_pts", "gaze", "wg_share", "head", "gecis"]
           + ["ham_" + a for a in HAM_SUTUN] + ["ham"]]
    for r in _sorgu(con, "SELECT * FROM samples WHERE lesson_code=? ORDER BY sid, t",
                    code):
        ham = r["ham"] if "ham" in r.keys() else None   # göç görmemiş eski veritabanı
        out.append([code, r["sid"], r["t"], r["material_id"], r["attention"],
                    r["energy"], r["emotion"], r["face"], r["away"],
                    r["eyes_closed"], r["tab_hidden"], r["gaze_cal"], r["coarse"],
                    r["share"], r["mat_pts"], r["gaze"], r["wg_share"], r["head"],
                    r["gecis"]] + _ham_duz(ham) + [ham])
    return _csv(out)
