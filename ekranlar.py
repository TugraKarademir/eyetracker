"""Ekran (monitör) fiziksel boyu: öğrenciye ölçtürmeden (10.12, kullanıcı isteği; kart yöntemi 21,5" ekranı 20,5" ölçüyordu).

İki kaynak, kayıt data/ekranlar.json (yalnız sunucu bilgisayarında):
1. Laboratuvar betiği (araclar/ekran_kaydet.ps1): bilgisayarda bir kez/açılışta monitörün kendi bildirdiği adı, boyu (EDID, mm) ve
   doğal çözünürlüğü okuyup /api/ekran-kayit'e gönderir. Sunucu bunu gönderenin IP adresiyle saklar; o IP'den açılan testte ekran
   boyu kendiliğinden bulunur. Model adı da tabloya "edid" kaynağıyla girer.
2. Tarayıcı (Chrome/Edge): öğrenci izin verince getScreenDetails() monitörün adını verir; ad tabloda varsa boy oradan gelir.
   Tabloda olmayan ad "bilinmeyen" listesine düşer; yönetici panelden boyunu bir kez yazar.
Boy bulunamazsa None döner (tahmin yazılmaz).
"""
import json
import math
import os
import re
import threading
import time

_KILIT = threading.Lock()
# 14.12: dizüstünün kendi ekranı ("Yerleşik Retina Ekran", "Built-in Retina Display", "Color LCD") model adı değil; boyut söylemez
_GENEL_AD = re.compile(r"generic|pnp|default|varsay[ıi]lan|internal|dahili|built-?in|yerle[şs]ik|retina|color lcd", re.I)


def ad_anahtar(ad):
    """Ad karşılaştırma anahtarı: büyük harf, yalnız harf/rakam. Genel adlar ("Generic PnP Monitor") kimseyi tanıtmaz: None."""
    if not isinstance(ad, str) or _GENEL_AD.search(ad):
        return None
    k = re.sub(r"[^0-9A-Z]", "", ad.upper())
    return k if len(k) >= 4 else None


def inc(mm):
    return round(math.hypot(mm[0], mm[1]) / 25.4, 1)


def _gecerli_mm(mm):
    return (isinstance(mm, list) and len(mm) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in mm)
            and 50 <= mm[0] <= 3000 and 30 <= mm[1] <= 2000)


def _gecerli_px(px):
    return (isinstance(px, list) and len(px) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in px)
            and 100 <= px[0] <= 20000 and 100 <= px[1] <= 20000)


class Ekranlar:
    def __init__(self, yol):
        self.yol = yol
        self.d = {"modeller": {}, "bilgisayarlar": {}, "bilinmeyen": {}}
        try:
            with open(yol, encoding="utf-8") as f:
                o = json.load(f)
            if isinstance(o, dict):
                for k in self.d:
                    if isinstance(o.get(k), dict):
                        self.d[k] = o[k]
        except (OSError, ValueError):
            pass

    def _yaz(self):
        os.makedirs(os.path.dirname(self.yol) or ".", exist_ok=True)
        with open(self.yol + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False, indent=1)
        os.replace(self.yol + ".tmp", self.yol)

    def model_yaz(self, ad, mm=None, kaynak="yonetici", inc_deger=None):
        """mm [genişlik, yükseklik] ya da yalnız inç (yönetici çoğu zaman yalnız inci bilir; mm sonra ekranın oranından)."""
        k = ad_anahtar(ad)
        mm = mm if _gecerli_mm(mm) else None
        inc_deger = inc_deger if isinstance(inc_deger, (int, float)) and not isinstance(inc_deger, bool) and 5 <= inc_deger <= 120 else None
        if not k or not (mm or inc_deger):
            return False
        with _KILIT:
            eski = self.d["modeller"].get(k)
            if eski and eski.get("kaynak") == "yonetici" and kaynak != "yonetici":
                return True   # yöneticinin yazdığı boy betikle ezilmez
            self.d["modeller"][k] = {"ad": str(ad).strip()[:60], "mm": [round(mm[0], 1), round(mm[1], 1)] if mm else None,
                                     "inc": inc(mm) if mm else round(inc_deger, 1), "kaynak": kaynak, "t": time.time()}
            self.d["bilinmeyen"].pop(k, None)
            self._yaz()
        return True

    def model_sil(self, ad):
        k = ad_anahtar(ad) or str(ad)
        with _KILIT:
            v = self.d["modeller"].pop(k, None)
            self._yaz()
        return v is not None

    def bilgisayar_yaz(self, ip, bilgisayar, monitorler):
        """Betikten gelen: monitorler [{ad, mm, px}]. Geçerli olanlar saklanır; adları model tablosuna girer. Saklanan sayı döner."""
        M = []
        for m in monitorler if isinstance(monitorler, list) else []:
            if not isinstance(m, dict) or not _gecerli_mm(m.get("mm")):
                continue
            ad = m.get("ad") if isinstance(m.get("ad"), str) else None
            M.append({"ad": (ad or "").strip()[:60] or None, "mm": m["mm"], "px": m.get("px") if _gecerli_px(m.get("px")) else None})
        with _KILIT:
            self.d["bilgisayarlar"][ip] = {"bilgisayar": str(bilgisayar or "")[:60] or None, "monitorler": M, "t": time.time()}
            self._yaz()
        for m in M:
            if m["ad"]:
                self.model_yaz(m["ad"], m["mm"], "edid")
        return len(M)

    def bul(self, ip, ad=None, px=None):
        """Önce IP (betik kaydı; birden çok monitör varsa çözünürlüğü tutan), sonra ad (model tablosu). Bulunamazsa None."""
        b = self.d["bilgisayarlar"].get(ip)
        if b and b.get("monitorler"):
            M = b["monitorler"]
            aday = [m for m in M if _gecerli_px(px) and m.get("px") and _yakin_px(m["px"], px)] if len(M) > 1 else M
            if len(aday) == 1:
                m = aday[0]
                return {"ad": m.get("ad"), "mm": m["mm"], "inc": inc(m["mm"]), "kaynak": "bilgisayar"}
        k = ad_anahtar(ad)
        if k:
            m = self.d["modeller"].get(k) or next((v for kk, v in self.d["modeller"].items() if kk in k or k in kk), None)
            if m:
                mm = m.get("mm") or _orandan_mm(m["inc"], px)
                return {"ad": m["ad"], "mm": mm, "inc": m["inc"], "kaynak": "model_" + m.get("kaynak", "?")}
            with _KILIT:
                u = self.d["bilinmeyen"].setdefault(k, {"ad": str(ad).strip()[:60], "n": 0})
                u["n"] += 1
                u["son"] = time.time()
                self._yaz()
        return None

    def ozet(self):
        r = lambda m: {**m, "inc": inc(m["mm"])}   # noqa: E731
        return {"modeller": sorted(self.d["modeller"].values(), key=lambda m: m["ad"]),
                "bilgisayarlar": [{"ip": ip, **v, "monitorler": [r(m) for m in v.get("monitorler", [])]}
                                  for ip, v in sorted(self.d["bilgisayarlar"].items())],
                "bilinmeyen": sorted(self.d["bilinmeyen"].values(), key=lambda u: -u["n"])}


def _yakin_px(a, b):
    """Doğal çözünürlük ile tarayıcının bildirdiği (screen × dpr) aynı ekran mı: %2 içinde (yuvarlama)."""
    return all(abs(x - y) <= 0.02 * x for x, y in zip(a, b))


def _orandan_mm(inc_deger, px):
    """Yalnız inç bilinen model: genişlik/yükseklik ekranın piksel oranından (kare piksel kabulü). Oran yoksa None."""
    if not _gecerli_px(px):
        return None
    k = inc_deger * 25.4 / math.hypot(px[0], px[1])
    return [round(px[0] * k, 1), round(px[1] * k, 1)]
