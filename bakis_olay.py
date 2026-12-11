"""Ders kare kayıtlarından YAKLAŞIK fiksasyon ve bakış sıçraması (10.12, kullanıcı isteği "sakkad").

Neden "yaklaşık": ders kareleri ~12 kare/sn (kareler arası ~80 ms) gelir; bir sakkad 20-80 ms sürdüğü için tek tek sakkad
ölçülemez. Bakış tahmininin hatası da ~70-120 px'tir. Bu yüzden yalnız şunlar çıkarılır:
- fiksasyon: bakış noktalarının en az FIX_MIN_MS boyunca FIX_DAGILIM_PX'lik bir kutuda kaldığı aralık (I-DT yöntemi,
  Salvucci ve Goldberg 2000); eşik tahmin hatasından büyük seçildi, yoksa gürültü fiksasyonu bölerdi.
- sıçrama: art arda iki fiksasyon arasındaki geçiş (aradaki kayıp ARA_MS'den kısaysa); genliği iki fiksasyon merkezi arası px.
Kaynak: test_kayitlari/ders_kare/<DERS>_<sid>.jsonl, her karede ep (epoch ms) ve g (bakış tahmini px; yoksa yok).
Yüzsüz ya da tahminsiz kare boşluk sayılır. Sonuç dosya adı + boyut + değişme zamanıyla önbelleğe alınır.
"""
import json
import os
import threading

FIX_DAGILIM_PX = 150   # (maks x − min x) + (maks y − min y) eşiği
FIX_MIN_MS = 200
ARA_MS = 300           # iki kare arası bundan uzunsa bölüt kesilir (yüz kaybı, duraklama)
ONBELLEK_AD = ".bakis_olay_onbellek.json"
ONBELLEK_SURUM = 1
_KILIT = threading.Lock()


def _noktalar(yol):
    P = []
    with open(yol, encoding="utf-8") as f:
        for satir in f:
            try:
                o = json.loads(satir)
            except ValueError:
                continue
            for r in (o.get("kareler") or []) if isinstance(o, dict) else []:
                if not isinstance(r, dict):
                    continue
                g, ep = r.get("g"), r.get("ep")
                if r.get("yok") or not isinstance(ep, (int, float)) or not (isinstance(g, list) and len(g) == 2):
                    continue
                if all(isinstance(v, (int, float)) for v in g):
                    P.append((float(ep), float(g[0]), float(g[1])))
    P.sort()
    return P


def _bolutler(P):
    B, cur = [], []
    for p in P:
        if cur and p[0] - cur[-1][0] > ARA_MS:
            B.append(cur)
            cur = []
        if not cur or p[0] > cur[-1][0]:   # aynı zamanlı çift kare atılır
            cur.append(p)
    if cur:
        B.append(cur)
    return B


def _dagilim(W):
    xs, ys = [p[1] for p in W], [p[2] for p in W]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def fiksasyonlar(B):
    """Bir bölütteki fiksasyonlar: [(başlangıç ep, bitiş ep, merkez x, merkez y, kare sayısı)]. I-DT."""
    F, i, n = [], 0, len(B)
    while i < n:
        j = i
        while j < n and B[j][0] - B[i][0] < FIX_MIN_MS:
            j += 1
        if j >= n:
            break
        if _dagilim(B[i:j + 1]) <= FIX_DAGILIM_PX:
            while j + 1 < n and _dagilim(B[i:j + 2]) <= FIX_DAGILIM_PX:
                j += 1
            W = B[i:j + 1]
            F.append((W[0][0], W[-1][0], sum(p[1] for p in W) / len(W), sum(p[2] for p in W) / len(W), len(W)))
            i = j + 1
        else:
            i += 1
    return F


def _medyan(a):
    a = sorted(a)
    return (a[len(a) // 2] if len(a) % 2 else (a[len(a) // 2 - 1] + a[len(a) // 2]) / 2) if a else None


def analiz(yol):
    P = _noktalar(yol)
    if len(P) < 2:
        return {"nokta": len(P), "sure_dk": 0, "fiks": 0, "sicrama": 0, "fiks_dk": None, "fiks_ms": None,
                "fiks_pay": None, "sicrama_px": None, "hz": None}
    B = _bolutler(P)
    sure = sum(b[-1][0] - b[0][0] for b in B)
    F_hep, S, ara = [], [], []
    for b in B:
        F = fiksasyonlar(b)
        F_hep += F
        for a, c in zip(F, F[1:]):
            if c[0] - a[1] <= ARA_MS:
                S.append(((c[2] - a[2]) ** 2 + (c[3] - a[3]) ** 2) ** 0.5)
        ara += [q[0] - p[0] for p, q in zip(b, b[1:])]
    fsure = sum(f[1] - f[0] for f in F_hep)
    m = _medyan(ara)
    return {
        "nokta": len(P), "sure_dk": round(sure / 60000, 1), "fiks": len(F_hep), "sicrama": len(S),
        "fiks_dk": round(len(F_hep) / (sure / 60000), 1) if sure > 0 else None,
        "fiks_ms": round(_medyan([f[1] - f[0] for f in F_hep])) if F_hep else None,
        "fiks_pay": round(100 * fsure / sure) if sure > 0 else None,
        "sicrama_px": round(_medyan(S)) if S else None,
        "hz": round(1000 / m, 1) if m else None,
        "esik": {"dagilim_px": FIX_DAGILIM_PX, "min_ms": FIX_MIN_MS, "ara_ms": ARA_MS},
    }


def ogrenci(test_dir, code, sid):
    """Öğrencinin ders kare dosyasından özet; dosya yoksa None."""
    if not test_dir or not code or not sid or "/" in sid or "\\" in sid or ".." in sid:
        return None
    yol = os.path.join(test_dir, "ders_kare", f"{code}_{sid}.jsonl")
    if not os.path.isfile(yol):
        return None
    st = os.stat(yol)
    anahtar = f"{code}_{sid}|{st.st_size}|{int(st.st_mtime)}|{FIX_DAGILIM_PX}|{FIX_MIN_MS}|{ARA_MS}"
    onb_yol = os.path.join(test_dir, ONBELLEK_AD)
    with _KILIT:
        try:
            with open(onb_yol, encoding="utf-8") as f:
                o = json.load(f)
            onb = o.get("d", {}) if o.get("surum") == ONBELLEK_SURUM else {}
        except (OSError, ValueError):
            onb = {}
        if anahtar in onb:
            return onb[anahtar]
        try:
            r = analiz(yol)
        except (OSError, MemoryError) as e:
            return {"hata": str(e)[:200]}
        onb = {k: v for k, v in onb.items() if not k.startswith(f"{code}_{sid}|")}
        onb[anahtar] = r
        try:
            with open(onb_yol + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"surum": ONBELLEK_SURUM, "d": onb}, f)
            os.replace(onb_yol + ".tmp", onb_yol)
        except OSError:
            pass
        return r
