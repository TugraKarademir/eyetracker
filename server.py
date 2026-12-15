"""DersNabzı — canlı ders dikkat / duygu analitiği sunucusu.

Bağımlılık gerektirmez (yalnızca Python 3.9+ standart kütüphanesi).
Çalıştırma:  python server.py            -> http://localhost:8000
             python server.py --port 9000 --host 0.0.0.0

Mimari:
  * Öğrenci tarayıcısı kamerayı yerelde analiz eder (face-api), sunucuya yalnızca
    sayısal metrikler gönderir (POST /api/metrics). Görüntü cihazdan çıkmaz.
  * Öğretmen paneli ve öğrenciler Server-Sent Events (GET /api/stream) ile canlı
    güncelleme alır.
  * Ders bitince oturum data/<KOD>.json olarak saklanır; /report.html raporu gösterir.
"""
import argparse
import csv
import gzip
import io
import json
import math
import os
import pathlib
import queue
import random
import re
import secrets
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import ekranlar
import kayit
import veri_seti
import yonetim

# PyInstaller paketinde (frozen) dosyalar sys._MEIPASS altında; geliştirmede bu dosyanın klasörü.
ROOT = getattr(sys, "_MEIPASS", None) if getattr(sys, "frozen", False) else None
ROOT = ROOT or os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
# Veri klasörü: DERSNABZI_DATA (masaüstü uygulaması verir) -> yoksa ROOT/data. Her şey (ders kaydı, bakış testi kayıtları) orada durur.
_VERI_ENV = os.environ.get("DERSNABZI_DATA", "").strip()
if getattr(sys, "frozen", False) and not _VERI_ENV:
    # Paket klasörüne asla veri yazılmaz: paketli sunucu veri klasörünü ortamdan almak zorunda.
    sys.exit("DERSNABZI_DATA ortam değişkeni gerekli; paketli sunucuda --data tek başına yetmez "
             "(paketli sunucu kendi klasörüne veri yazmaz).")
DATA = os.path.abspath(_VERI_ENV) if _VERI_ENV else os.path.join(ROOT, "data")
TEST_DIR = os.path.join(DATA, "test_kayitlari") if _VERI_ENV else os.path.join(ROOT, "test_kayitlari")   # bakış testi kayıtları (telefondan da gelir)
os.makedirs(DATA, exist_ok=True)
EKRANLAR = ekranlar.Ekranlar(os.path.join(DATA, "ekranlar.json"))   # monitör boyları (10.12): laboratuvar betiği + model tablosu
KAYIT = kayit.ac(os.path.join(DATA, "dersler.db"))   # kalıcı ders kaydı; yazmalar LOCK altında

# ---- Bakış testi verileri GazeLab biçiminde (gazelab/server.py şeması + yöntem sütunu + yöntem özeti)
GL_DB = os.path.join(TEST_DIR, "gazelab.db")
OLCUM_MAX_BYTES = 256_000   # ders bakış ölçümleri (kontrol noktaları, tıklama hataları) tek istekte
KARE_MAX_BYTES = 160_000_000   # bakış testi kare başına öznitelik dosyası + olay günlüğü (ortak eğitim; ~1500 kare × göz kesiti ≈ 10-15 MB; ara adımlar ve ısı testi de girdi); aşılırsa hata
DERS_VERI_MAX_BYTES = 8_000_000   # ders sırasında kare kare veri + olay günlüğü, tek istekte (~10 sn'lik parti; birikmişse en çok 1500 kare)
DERS_VERI_DOSYA_MAX = 2_000_000_000   # öğrenci başına ders_kare dosyası en çok (sınırsız disk dolmasın; 40 dk ≈ 50-100 MB)
ISI_MAX_BYTES = 64_000_000   # ısı testi ayrı dosyası (10 görsel × 60 sn ≈ 12 MB); aşılırsa hata, kırpma yok
GL_LOCK = threading.Lock()
# Bakış testi kaydı (kimlikli, aynı dosyanın üzerine yazılan): yazma sırası ve geri gitme koruması.
# dosya yolu -> (günlük satır sayısı, durum 'bitti' mi). Daha kısa ya da bitti'den ara'ya dönen kayıt yazılmaz.
TESTLOG_LOCK = threading.Lock()


def kod_surumu():
    """Sunucunun çalıştığı kodun sürümü (kayıtlara eklenir; sonradan hangi kodla alındığı bilinsin): git kısa özeti, çalışma
    ağacında kaydedilmemiş kod değişikliği varsa "+degisik". git yoksa ya da depo değilse None (uydurma yok)."""
    import subprocess
    try:
        kok = os.path.dirname(os.path.abspath(__file__))
        ek = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}   # paketli (konsolsuz) uygulamada pencere açılmasın
        h = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=kok, capture_output=True, text=True, timeout=5, **ek)
        if h.returncode != 0:
            return None
        d = subprocess.run(["git", "status", "--porcelain", "--", "static", "server.py", "kayit.py", "yonetim.py"],
                           cwd=kok, capture_output=True, text=True, timeout=5, **ek)
        return h.stdout.strip() + ("+degisik" if d.returncode == 0 and d.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return None


SURUM = kod_surumu()
TESTLOG_SON = {}
GL_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, study_id TEXT, participant TEXT, status TEXT,
  device TEXT DEFAULT '{}', accuracy_px REAL, precision_px REAL,
  answers TEXT DEFAULT '{}', meta TEXT DEFAULT '{}', created_at REAL, completed_at REAL, log_file TEXT);
CREATE TABLE IF NOT EXISTS recordings(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, stimulus_id TEXT, method TEXT,
  order_idx INTEGER, started_at REAL, rect TEXT, gaze TEXT, mouse TEXT, head TEXT,
  UNIQUE(session_id, stimulus_id, method));
CREATE TABLE IF NOT EXISTS method_stats(
  session_id TEXT, method TEXT, label TEXT, gl_accuracy_px REAL, gl_precision_px REAL, gl_median_px REAL,
  gl_corrected_px REAL, control_median_px REAL, control_hit150_pct REAL, control_cell_pct REAL, sample_hz REAL,
  row TEXT, PRIMARY KEY(session_id, method));
CREATE TABLE IF NOT EXISTS phase_stats(session_id TEXT, idx INTEGER, phase TEXT, row TEXT, PRIMARY KEY(session_id, idx));
CREATE TABLE IF NOT EXISTS session_stats(session_id TEXT, idx INTEGER, section TEXT, name TEXT, value TEXT, PRIMARY KEY(session_id, idx));
"""


def gl_db():
    os.makedirs(TEST_DIR, exist_ok=True)
    con = sqlite3.connect(GL_DB)
    con.row_factory = sqlite3.Row
    con.executescript(GL_SCHEMA)
    return con


def gl_num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def gl_kaydet(g, log_file):
    """bakis_test.html glPaket() → SQLite. Oturum kimliği gazelab gibi 8 karakter."""
    se = g.get("session") if isinstance(g.get("session"), dict) else {}
    # Aynı test birden çok kez gönderilebilir (yüz kaybolunca otomatik gönderim): istemci kimliği varsa eski kayıt silinip yenisi yazılır
    cid = str(se.get("id") or "")
    sid = cid if re.fullmatch(r"[A-Za-z0-9_-]{6,16}", cid) else secrets.token_urlsafe(6)[:8]
    tab = g.get("tablolar") if isinstance(g.get("tablolar"), dict) else {}
    # Cihaz: GazeLab alanları aynen; tam cihaz bilgisi (cihazTam) temizlenir, düz özet (cihazOzet) burada çıkarılır.
    # method_stats satırları session_id ile bu cihaza bağlanır.
    dev = dict(se.get("device")) if isinstance(se.get("device"), dict) else {}
    dev.pop("cihazOzet", None)
    if "cihazTam" in dev:
        dev["cihazTam"] = temiz_cihaz_tam(dev.get("cihazTam"))
        dev["cihazOzet"] = cihaz_tam_ozet(dev["cihazTam"], tab.get("asama") if isinstance(tab.get("asama"), list) else None)
    with GL_LOCK, gl_db() as con:
        for t in ("recordings", "method_stats", "phase_stats", "session_stats"):
            con.execute(f"DELETE FROM {t} WHERE session_id=?", (sid,))
        con.execute("DELETE FROM sessions WHERE id=?", (sid,))
        con.execute("INSERT INTO sessions(id,study_id,participant,status,device,accuracy_px,precision_px,meta,created_at,completed_at,log_file)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (sid, "bakis_testi", None, str(se.get("status") or "started")[:20], json.dumps(dev, ensure_ascii=False),
                     gl_num(se.get("accuracy_px")), gl_num(se.get("precision_px")), json.dumps(se.get("meta") or {}, ensure_ascii=False),
                     gl_num(se.get("created_at")) or time.time(), gl_num(se.get("completed_at")), log_file))
        for r in g.get("recordings") or []:
            if not isinstance(r, dict):
                continue
            gz = r.get("gaze") if isinstance(r.get("gaze"), dict) else {}
            stim = str(r.get("stimulus_id") or "?")[:40]
            for m, pts in (gz or {"-": []}).items():   # yöntem başına bir satır (gazelab: uyaran başına bir satır)
                con.execute("INSERT OR REPLACE INTO recordings(session_id,stimulus_id,method,order_idx,started_at,rect,gaze,mouse,head)"
                            " VALUES(?,?,?,?,?,?,?,?,?)",
                            (sid, stim, str(m)[:20], r.get("order_idx"), gl_num(r.get("started_at")), json.dumps(r.get("rect") or {}),
                             json.dumps(pts if isinstance(pts, list) else []), json.dumps(r.get("mouse") or []), json.dumps(r.get("head") or [])))
        for row in tab.get("yontem") or []:
            if isinstance(row, dict):
                con.execute("INSERT OR REPLACE INTO method_stats VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                            (sid, str(row.get("Kod"))[:20], str(row.get("Yöntem"))[:120], gl_num(row.get("GL doğruluk px")), gl_num(row.get("GL kesinlik px")),
                             gl_num(row.get("GL medyan px")), gl_num(row.get("GL düzeltmeli px")), gl_num(row.get("Kontrol medyan px")),
                             gl_num(row.get("Kontrol ≤150 %")), gl_num(row.get("Kontrol 3×3 %")), gl_num(row.get("Örnekleme Hz")),
                             json.dumps(row, ensure_ascii=False)))
        for i, row in enumerate(tab.get("asama") or []):
            if isinstance(row, dict):
                con.execute("INSERT OR REPLACE INTO phase_stats VALUES(?,?,?,?)", (sid, i, str(row.get("Aşama"))[:60], json.dumps(row, ensure_ascii=False)))
        for i, row in enumerate(tab.get("oturum") or []):
            if isinstance(row, dict):
                con.execute("INSERT OR REPLACE INTO session_stats VALUES(?,?,?,?,?)",
                            (sid, i, str(row.get("Bölüm"))[:40], str(row.get("Ölçü"))[:80], str(row.get("Değer"))[:200]))
    return sid


def gl_csv(kind):
    """gazelab export_csv karşılığı: sessions | gaze | head | mouse | methods | phases | session_stats"""
    buf = io.StringIO()
    w = csv.writer(buf)
    with GL_LOCK, gl_db() as con:
        if kind == "sessions":
            w.writerow(["session_id", "status", "accuracy_px", "precision_px", "created_at", "completed_at", "screen_w", "screen_h",
                        "viewport_w", "viewport_h", "dpr", "screen_res_w", "screen_res_h", "viewport_res_w", "viewport_res_h",
                        "camera_w", "camera_h", "camera_fps", "zoom", "zoom_mode", "model_input", "device_type", "browser", "user_agent", "log_file"])
            for r in con.execute("SELECT * FROM sessions ORDER BY created_at"):
                d, m = json.loads(r["device"] or "{}"), json.loads(r["meta"] or "{}")
                cam, ay = m.get("camera") or {}, m.get("kameraAyari") or {}
                w.writerow([r["id"], r["status"], r["accuracy_px"], r["precision_px"], fmt_ts(r["created_at"]), fmt_ts(r["completed_at"]),
                            d.get("screenW"), d.get("screenH"), d.get("viewportW"), d.get("viewportH"), d.get("dpr"), d.get("screenResW"),
                            d.get("screenResH"), d.get("viewportResW"), d.get("viewportResH"), cam.get("width"), cam.get("height"),
                            cam.get("frameRate"), ay.get("zoom"), ay.get("mod"), ay.get("islenen"), d.get("type"), d.get("browser"), d.get("ua"), r["log_file"]])
        elif kind in ("gaze", "head", "mouse"):
            col = {"gaze": "gaze", "head": "head", "mouse": "mouse"}[kind]
            hdr = {"gaze": ["session_id", "phase", "method", "t_ms", "x_px", "y_px"],
                   "head": ["session_id", "phase", "t_ms", "yaw_deg", "pitch_deg", "roll_deg", "distance_pct", "shift_pct"],
                   "mouse": ["session_id", "phase", "t_ms", "x_px", "y_px", "event"]}[kind]
            w.writerow(hdr)
            q = "SELECT * FROM recordings ORDER BY session_id, order_idx, method"
            if kind != "gaze":   # baş ve fare her yöntem satırında aynı: aşama başına bir kez
                q = "SELECT * FROM recordings WHERE id IN (SELECT MIN(id) FROM recordings GROUP BY session_id, stimulus_id) ORDER BY session_id, order_idx"
            for r in con.execute(q):
                for p in json.loads(r[col] or "[]"):
                    if kind == "gaze":
                        w.writerow([r["session_id"], r["stimulus_id"], r["method"]] + list(p[:3]))
                    else:
                        w.writerow([r["session_id"], r["stimulus_id"]] + list(p))
        elif kind == "methods":
            rows = [(r["session_id"], json.loads(r["row"])) for r in con.execute("SELECT * FROM method_stats ORDER BY session_id")]
            cols = []
            for _, d in rows:
                cols += [k for k in d if k not in cols]
            w.writerow(["session_id"] + cols)
            for sid, d in rows:
                w.writerow([sid] + [d.get(k) for k in cols])
        elif kind == "phases":
            rows = [(r["session_id"], json.loads(r["row"])) for r in con.execute("SELECT * FROM phase_stats ORDER BY session_id, idx")]
            cols = []
            for _, d in rows:
                cols += [k for k in d if k not in cols]
            w.writerow(["session_id"] + cols)
            for sid, d in rows:
                w.writerow([sid] + [d.get(k) for k in cols])
        elif kind == "session_stats":
            w.writerow(["session_id", "section", "name", "value"])
            for r in con.execute("SELECT * FROM session_stats ORDER BY session_id, idx"):
                w.writerow([r["session_id"], r["section"], r["name"], r["value"]])
        else:
            return None
    return buf.getvalue()


_AKTARIM_ONB = {}


def gl_aktarim(log_file):
    """Bakış testi günlüğünden ders sayfasına aktarılan model (AKTARIM satırı). Dosya değişmedikçe önbellekten."""
    yol = os.path.join(TEST_DIR, os.path.basename(str(log_file or "")))
    try:
        mt = os.path.getmtime(yol)
    except OSError:
        return None
    k = _AKTARIM_ONB.get(yol)
    if k and k[0] == mt:
        return k[1]
    ak = None
    try:
        with open(yol, encoding="utf-8") as f:
            d = json.load(f)
        for e in d.get("log") or []:
            if isinstance(e, dict) and isinstance(e.get("aktarim"), dict):
                ak = {x: e["aktarim"].get(x) for x in ("kod", "ad", "gerekce")}
    except (OSError, ValueError, AttributeError):
        pass
    _AKTARIM_ONB[yol] = (mt, ak)
    return ak


def gl_oturumlar():
    """Yönetim: bütün bakış testi oturumları, yöntem başına GazeLab/kontrol ölçüleri ve aktarılan model."""
    with GL_LOCK, gl_db() as con:
        ses = con.execute("SELECT * FROM sessions ORDER BY created_at DESC").fetchall()
        ms = {}
        for r in con.execute("SELECT session_id, method, label, gl_accuracy_px, gl_precision_px, gl_corrected_px,"
                             " control_median_px, control_hit150_pct, control_cell_pct, sample_hz FROM method_stats"):
            ms.setdefault(r["session_id"], []).append({k: r[k] for k in r.keys() if k != "session_id"})
    out = []
    for s in ses:
        try:
            d, m = json.loads(s["device"] or "{}"), json.loads(s["meta"] or "{}")
        except ValueError:
            d, m = {}, {}
        cam, ay = m.get("camera") or {}, m.get("kameraAyari") or {}
        yont = ms.get(s["id"], [])
        gl = [y for y in yont if y["gl_accuracy_px"] is not None]
        en = min(gl, key=lambda y: y["gl_accuracy_px"]) if gl else None
        dosya = s["log_file"] if s["log_file"] and os.path.isfile(os.path.join(TEST_DIR, os.path.basename(s["log_file"]))) else None
        out.append({"id": s["id"], "status": s["status"], "created": s["created_at"], "completed": s["completed_at"],
                    "accuracy_px": s["accuracy_px"], "precision_px": s["precision_px"], "dosya": dosya,
                    "ekran": f"{d.get('screenW')}x{d.get('screenH')}" if d.get("screenW") else None,
                    "tarayici": d.get("browser"), "tur": d.get("type"),
                    "kamera": f"{cam.get('width')}x{cam.get('height')}" if cam.get("width") else None,
                    "zoom": ay.get("zoom"), "uzaklik": ay.get("uzaklik"), "sure": m.get("sure"),
                    "en_iyi": {"kod": en["method"], "ad": en["label"], "gl": en["gl_accuracy_px"]} if en else None,
                    "aktarim": gl_aktarim(dosya) if dosya else None, "yontemler": yont})
    return out


def veri_paketi():
    """Model geliştirme veri paketi (ZIP, bellekte): iki veritabanının tutarlı kopyası, bakış testi ham kayıtları, BENIOKU."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for ad, kaynak in (("dersler.db", KAYIT), ("gazelab.db", None)):
            with tempfile.TemporaryDirectory() as td:
                hedef = sqlite3.connect(os.path.join(td, ad))
                try:
                    if kaynak is None:
                        with GL_LOCK:
                            src = gl_db()
                            try:
                                src.backup(hedef)
                            finally:
                                src.close()
                    else:
                        with LOCK:
                            kaynak.backup(hedef)
                finally:
                    hedef.close()
                z.write(os.path.join(td, ad), ad)
        if os.path.isdir(TEST_DIR):
            for f in sorted(os.listdir(TEST_DIR)):
                if f.endswith(".json"):
                    z.write(os.path.join(TEST_DIR, f), "bakis_testi/" + f)
            # 09.12: ders olay günlüğü ve kontrol noktaları (küçük). Ders kareleri (ders_kare, öğrenci başına yüzlerce MB) paket
            # bellekte kurulduğu için eklenmez; sunucu klasöründen ayrıca alınır.
            for klasor in ("ders_olay", "ders_olcum"):
                k = os.path.join(TEST_DIR, klasor)
                if os.path.isdir(k):
                    for f in sorted(os.listdir(k)):
                        if f.endswith(".jsonl"):
                            z.write(os.path.join(k, f), f"{klasor}/{f}")
        z.writestr("BENIOKU.txt", (
            "DersNabzı model geliştirme veri paketi (" + fmt_ts(time.time()) + ")\n\n"
            "dersler.db   : dersler, öğretmenler (teachers), öğrenciler, 2 sn örnekler (samples: dikkat, bakış payları,\n"
            "               materyal noktaları, tam sayfa bakış izi, ham: yaw/pitch/EAR/MAR/kırpma/ifade/3B baş özeti),\n"
            "               kurulumlar (setups), ders sayfası kalibrasyonları\n"
            "               (calibrations.report: hata, isabet, GazeLab, aktarılan model), olaylar.\n"
            "gazelab.db   : bakış testi oturumları; yöntem başına GazeLab ve kontrol ölçüleri (method_stats),\n"
            "               aşama ve oturum özetleri, ham bakış/baş/fare kayıtları (recordings).\n"
            "bakis_testi/ : bakış testinin ham günlükleri (tıklama başına kareler, öznitelik özetleri, ısı testi, koyu-beyaz turu).\n"
            "ders_olay/   : ders sayfası olay günlüğü (kamera açılışı ve ayarı, kilit, ışık uyarısı, kırpma, konum düzeltmesi).\n"
            "ders_olcum/  : ders içi kontrol noktaları.\n"
            "Ders kareleri (test_kayitlari/ders_kare/) büyük olduğu için pakette yoktur; sunucu klasöründen alınır.\n\n"
            "Kamera görüntüsü hiçbir dosyada yoktur; yalnız sayısal ölçümler.\n").encode("utf-8"))
    return buf.getvalue()


def fmt_ts(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else ""

EMOTIONS = ["mutlu", "notr", "kafa_karisik", "zorlaniyor"]
TIMELINE_EVERY = 5          # saniye
OFFLINE_AFTER = 8           # saniye metrik gelmezse çevrimdışı
LOW_ATT = 40                # dikkat eşiği
LOW_ATT_SECONDS = 20        # bu kadar süre düşükse uyarı
LOW_ENERGY = 35
PERSIST_EVERY = 5           # saniye; aktif dersler bu aralıkla diske yazılır
RESTORE_HOURS = 24          # açılışta bu kadar yeni, bitmemiş dersler geri yüklenir

# Bakış (göz takibi) ilgi alanları — öğrenci ekranındaki bölgeler
AOI_KEYS = ["materyal", "konu", "duyuru", "etkilesim", "sohbet", "kamera", "sayfa", "disari"]
HX, HY = 32, 18             # materyal ısı haritası çözünürlüğü (16:9)
HEAT_DECAY = 0.92           # canlı ısı haritası saniyelik sönüm (~8 sn yarı ömür)

LOCK = threading.RLock()
# Sunucunun kendisinin gördüğü öğrenci olayları (çıkış/dönüş): LOCK altında kuyruğa konur, dosyaya ticker LOCK dışında yazar
# (dosya kilidi TESTLOG_LOCK, LOCK'tan önce alınabildiği için LOCK tutulurken alınmaz)
SUNUCU_OLAY = queue.Queue()

_ADMIN_KEY = None


_ADMIN_LOCK = threading.Lock()


def yonetici_anahtari():
    """Sıra: DERSNABZI_ADMIN_KEY ortam değişkeni, data/yonetici_anahtari.txt, yoksa üretip dosyaya yaz. Tembel, önbellekli, kilitli."""
    global _ADMIN_KEY
    if _ADMIN_KEY:
        return _ADMIN_KEY
    with _ADMIN_LOCK:
        if _ADMIN_KEY:
            return _ADMIN_KEY
        anahtar = os.environ.get("DERSNABZI_ADMIN_KEY", "").strip()
        if not anahtar:
            yol = os.path.join(DATA, "yonetici_anahtari.txt")
            try:
                with open(yol, encoding="utf-8") as f:
                    anahtar = f.read().strip()
            except OSError:
                anahtar = ""
            if not anahtar:
                anahtar = secrets.token_urlsafe(18)
                os.makedirs(DATA, exist_ok=True)
                fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(anahtar)
                print(f"Yönetici anahtarı (yönetim ekranı): {anahtar}  ({yol})")
        _ADMIN_KEY = anahtar
        return anahtar
CLASSES = {}
MATERYAL_MAX = 10 * 1024 * 1024   # yüklenen materyal görseli üst sınırı

DEMO_NAMES = ["Ayşe Y.", "Mehmet K.", "Zeynep A.", "Can D.", "Elif S.", "Burak T.",
              "Selin Ö.", "Emre Ç.", "Deniz B.", "Ece G.", "Kerem Ş.", "Naz U."]


def now():
    return time.time()


def new_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        if code not in CLASSES and not os.path.exists(os.path.join(DATA, code + ".json")):
            return code


def clamp(v, lo=0.0, hi=100.0):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return lo
    if math.isnan(v):
        return lo
    return max(lo, min(hi, v))


# ---------------------------------------------------------------- yayın ----

def push(cls, msg, role=None, sid=None):
    """Sınıftaki istemcilere mesaj gönder. role: 'teacher'|'student'|None(herkes)."""
    for c in list(cls["clients"]):
        if role and c["role"] != role:
            continue
        if sid and c.get("sid") != sid:
            continue
        try:
            c["q"].put_nowait(msg)
        except queue.Full:
            pass


def public_student(s, t):
    m = s["metrics"]
    online = (t - s["last_seen"]) < OFFLINE_AFTER
    return {
        "id": s["id"], "name": s["name"], "demo": s["demo"], "online": online,
        # Ölçüm hiç gelmediyse None (panelde "–"); 0 göstermek ölçülmemiş değeri ölçülmüş gibi gösterirdi
        "attention": round(m["attention"]) if isinstance(m.get("attention"), (int, float)) else None,
        "energy": round(m["energy"]) if isinstance(m.get("energy"), (int, float)) else None,
        "emotion": m.get("emotion"), "face": m.get("face", False),
        "lookingAway": m.get("lookingAway", False), "eyesClosed": m.get("eyesClosed", False),
        "tabHidden": m.get("tabHidden", False), "odakYok": m.get("odakYok", False),
        "ayriSn": round(t - s["ayri_since"]) if s.get("ayri_since") and online else None,   # sekme gizli / odak başka yerde, kaç sn'dir
        "hand": s["hand"],
        "lowFor": round(t - s["low_since"]) if s["low_since"] else 0,
        "gazeCal": m.get("gazeCal", False), "gazeRegion": m.get("gazeRegion"), "bakisDurum": s.get("bakis_durum"),
        "materialPct": material_pct(s["samples"][-30:]),
        "ekran": s.get("ekran"),
        "hse": m.get("hse"),
        "bakisTesti": s.get("bakis"),
        "cihazOz": cihaz_ozet(s.get("kurulum")),
        "veri": veri_ozet(s.get("veri"), t), "katilimci": s.get("katilimci"), "cikisN": s.get("cikis_n", 0),
    }


def veri_ozet(v, t):
    """Öğretmen paneli için ders verisi akışı: gelen kare/olay sayıları ve son partiden bu yana geçen saniye. Hiç gelmediyse None."""
    if not isinstance(v, dict):
        return None
    yas = lambda k: round(t - v[k]) if isinstance(v.get(k), (int, float)) else None
    return {"kare": v.get("kare", 0), "lm": v.get("lm", 0), "re": v.get("re", 0), "yuzsuz": v.get("yuzsuz", 0),
            "olay": v.get("olay", 0), "beden": v.get("beden", 0), "parti": v.get("parti", 0), "yedekten": v.get("yedekten", 0),
            "kareYas": yas("sonKare"), "olayYas": yas("sonOlay"), "bedenYas": yas("sonBeden")}


GOZLUK_DEGER = ("yok", "gozluk", "lens", "belirtmedi")


def temiz_ekran_boyu(e):
    """Bakış testinde fiziksel ekran boyutu (static/ekran_boyu.js). yontem: otomatik (10.12: bilgisayar kaydı ya da monitör adı) |
    kart | inc | bilmiyorum; sayılar aralık dışıysa None."""
    if not isinstance(e, dict) or e.get("yontem") not in ("otomatik", "kart", "inc", "bilmiyorum"):
        return None

    def sayi(v, lo, hi):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and lo <= v <= hi
        return round(float(v), 3) if ok else None
    r = {"yontem": e["yontem"], "inc": sayi(e.get("inc"), 5, 100), "kartInc": sayi(e.get("kartInc"), 5, 100),
         "pxMm": sayi(e.get("pxMm"), 0.5, 50),
         "kaynak": e.get("kaynak") if e.get("kaynak") in ("bu_oturum", "kayitli", "bilgisayar", "model_edid", "model_yonetici") else None}
    if e["yontem"] == "otomatik":
        r["ad"] = e["ad"][:60] if isinstance(e.get("ad"), str) else None
    return r


def katilimci_guncelle(s, gozluk, ekran_boyu):
    """Öğrencinin gözlük cevabı ve ekran boyutu (bakış testi kaydından ya da ders verisi başlığından). Geçersiz değer eskisini silmez."""
    k = s.setdefault("katilimci", {})
    if gozluk in GOZLUK_DEGER:
        k["gozluk"] = gozluk
    e = temiz_ekran_boyu(ekran_boyu)
    if e:
        k["ekranBoyu"] = e


def veri_durum_guncelle(s, t, K, O, Bd, bas, yedekten):
    """/api/ders-veri partisinden sonra öğrencinin veri akışı sayaçları (öğretmen panelinde 'veri geliyor mu')."""
    v = s.setdefault("veri", {})
    for a in ("kare", "lm", "re", "yuzsuz", "olay", "beden", "parti", "yedekten"):
        v.setdefault(a, 0)
    if K:
        v["kare"] += len(K)
        v["lm"] += sum(1 for k in K if k.get("lm"))
        v["re"] += sum(1 for k in K if k.get("re"))
        v["yuzsuz"] += sum(1 for k in K if k.get("yok"))
        v["sonKare"] = t
    if O:
        v["olay"] += len(O)
        v["sonOlay"] = t
    if Bd:
        v["beden"] += len(Bd)
        v["sonBeden"] = t
    v["parti"] += 1
    if yedekten:
        v["yedekten"] += 1
    if isinstance(bas, dict):
        katilimci_guncelle(s, bas.get("gozluk"), bas.get("ekranBoyu"))


def cihaz_ozet(k):
    """Öğretmen paneli için cihaz özeti (kurulumdan): tarayıcı + sürüm, işletim sistemi, çekirdek, RAM, GPU, kamera adı,
    çözünürlük ve fps ayarı. Tam cihaz bilgisi (cihazTam) yoksa eski cihaz2 alanları. Bilinmeyen None."""
    if not isinstance(k, dict):
        return None
    c = k.get("cihaz2") if isinstance(k.get("cihaz2"), dict) else {}
    o = cihaz_tam_ozet(k.get("cihazTam"), None, k.get("islemeFps")) or {}
    tar = " ".join(x for x in (o.get("tarayici"), o.get("tarayiciSurum")) if x) or k.get("tarayici") or None

    def ilk(a, b):
        return a if a is not None else b
    return {"tarayici": tar, "cekirdek": ilk(o.get("cekirdek"), c.get("cekirdek")), "gpu": o.get("gpu") or c.get("gpu"),
            "isletimSistemi": o.get("isletimSistemi"), "bellekGB": ilk(o.get("bellekGB"), c.get("bellekGB")),
            "kamera": o.get("kamera"), "kameraCozunurluk": o.get("kameraCozunurluk") or k.get("kamera") or None,
            "kameraFps": ilk(o.get("kameraFpsAyar"), k.get("fps")),   # ayar (getSettings), ölçüm değil
            "islemeFps": k.get("islemeFps")}                            # ölçülen (öğrenci sayfası, işlenen kare/sn)


HSE_SINIF = ("Anger", "Contempt", "Disgust", "Fear", "Happiness", "Neutral", "Sadness", "Surprise")


def temiz_hse(h):
    """Öğrencinin HSEmotion sonucu (static/hsemotion.js): en olası sınıf, oranı, valence/arousal (-1..1). Geçersizse None."""
    if not isinstance(h, dict) or h.get("top") not in HSE_SINIF:
        return None
    return {"top": h["top"], "p": round(clamp(h.get("p"), 0, 1), 2),
            "valence": round(clamp(h.get("valence"), -1, 1), 2), "arousal": round(clamp(h.get("arousal"), -1, 1), 2)}


HAM_MAX_BAYT = 4096


HSE_DURUM = ("kapali", "sekme_gizli", "el_ortuyor", "yuz_yok", "hata", "olcum_yok", "eski")


BAKIS_DURUM = ("model_yok", "ekran_degisti", "takip_yok", "kaba", "pencere_kucuk", "yer_olculmedi", "aktif")


def temiz_ham(h):
    """Hata durumunda None döner: ham alan hiçbir zaman ölçümün kaydını engellemez."""
    try:
        return _temiz_ham(h)
    except Exception:
        return None


def _temiz_ham(h):
    """Öğrencinin 2 sn ham yüz ölçüsü özeti (static/analyzer.js HamToplayici): yalnız sayı/null değerli, en çok iki düzey
    küçük nesne; JSON'u en çok 4 KB. Geçersiz alan atılır; nesne değilse, çok büyükse ya da geriye bir şey kalmazsa None."""
    if not isinstance(h, dict) or len(h) > 32:
        return None
    try:
        if len(json.dumps(h, ensure_ascii=False)) > HAM_MAX_BAYT:
            return None
    except (TypeError, ValueError):
        return None

    def sayi(v):
        if v is None:
            return True, None
        try:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                return False, None
            return True, max(-1e6, min(1e6, v))
        except OverflowError:   # ör. 10**400 float'a çevrilemez
            return False, None

    def anahtar(k):
        return isinstance(k, str) and 0 < len(k) <= 32 and re.fullmatch(r"[A-Za-z0-9_]+", k)

    out = {}
    for k, v in h.items():
        if not anahtar(k):
            continue
        if k == "bakisDurum":   # 14.12: bakış neden gelmiyor (static/gaze.js durumKodu); yalnız bilinen değerler
            if v in BAKIS_DURUM:
                out[k] = v
            continue
        if k == "hseDurum":   # 09.12: HSE gelmeme nedeni (static/dikkat_karar.js hseNeden); yalnız bilinen değerler
            if v in HSE_DURUM:
                out[k] = v
            continue
        if isinstance(v, dict):
            if len(v) > 16:
                continue
            ic = {}
            for k2, v2 in v.items():
                ok, x = sayi(v2)
                if anahtar(k2) and ok:
                    ic[k2] = x
            out[k] = ic
        else:
            ok, x = sayi(v)
            if ok:
                out[k] = x
    return out or None


def material_pct(samples):
    """Örneklerdeki (5. alan = materyale bakma payı) ortalama, yüzde."""
    v = [x[4] for x in samples if len(x) > 4 and x[4] is not None]
    return round(100 * sum(v) / len(v)) if v else None


def aggregate(cls, t):
    # Demo öğrenciler gerçek verilerle ASLA karışmaz. Sınıfta çevrim içi gerçek öğrenci yoksa
    # (yalnızca tanıtım için) demo öğrencilerden ayrı bir özet üretilir ve "demo": True ile işaretlenir.
    alive = [s for s in cls["students"].values() if (t - s["last_seen"]) < OFFLINE_AFTER]
    real = [s for s in alive if not s["demo"]]
    demo = not real and any(s["demo"] for s in alive)
    online = [s for s in alive if s["demo"]] if demo else real
    pool = [s for s in cls["students"].values() if s["demo"] == demo]
    emo = {e: 0 for e in EMOTIONS}
    for s in online:
        e = s["metrics"].get("emotion")
        if e is not None:   # duygu ölçülmeyen (yüz yok) öğrenci sayılmaz
            emo[e] = emo.get(e, 0) + 1
    n = len(online)
    enl = [s["metrics"]["energy"] for s in online if isinstance(s["metrics"].get("energy"), (int, float))]
    return {
        "demo": demo,
        "present": n,
        "total": len(pool),
        "attention": round(sum(s["metrics"].get("attention", 0) for s in online) / n) if n else None,
        "energy": round(sum(enl) / len(enl)) if enl else None,
        "emotions": emo,
        "hands": sum(1 for s in pool if s["hand"]),
        "gaze": gaze_agg(online),
    }


def gaze_agg(online):
    cal = [s for s in online if s["metrics"].get("gazeCal")]
    regions = {k: 0 for k in AOI_KEYS}
    for s in cal:
        r = s["metrics"].get("gazeRegion")
        if r in regions:
            regions[r] += 1
    n = len(cal)
    return {"calibrated": n, "regions": regions,
            "onMaterial": round(100 * regions["materyal"] / n) if n else None}


ODAK_SURUMLER = os.path.join(STATIC, "odak", "surumler.json")
ODAK_GECMIS = os.path.join(ROOT, "outputs", "egitim", "odak_gecmis.json")


def odak_egitimleri():
    """Yönetim (Derin öğrenme) için ODAK eğitimleri: sürümler (static/odak/surumler.json) ve eğitim geçmişi (ölçüm ayrıntısı).
    Dosya yoksa ya da bozuksa ilgili alan boş/None; hiçbir değer tahminle doldurulmaz."""
    def oku(yol):
        try:
            with open(yol, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None
    s, g = oku(ODAK_SURUMLER), oku(ODAK_GECMIS)
    surumler = s.get("surumler") if isinstance(s, dict) and isinstance(s.get("surumler"), list) else []
    gecmis = {x.get("surum"): x for x in g if isinstance(x, dict)} if isinstance(g, list) else {}
    out = []
    for v in surumler:
        if not isinstance(v, dict):
            continue
        o = (gecmis.get(v.get("surum")) or {}).get("olcum")
        out.append({**v, "olcum": o if isinstance(o, dict) else None, "dosya_var": _odak_dosya_var(v.get("surum"))})
    return {"son": s.get("son") if isinstance(s, dict) else None,
            "etkin": s.get("etkin") if isinstance(s, dict) else None, "surumler": out}


def _odak_dosya_var(surum):
    """Sürümün model dosyası (surumler.json ile aynı klasörde odak<N>.json) var mı."""
    return os.path.isfile(os.path.join(os.path.dirname(ODAK_SURUMLER), f"odak{surum}.json"))


_ODAK_YAZ_LOCK = threading.Lock()


def odak_etkin_ayarla(surum):
    """Yönetici: odak.html'in varsayılan açacağı sürümü (surumler.json "etkin") ayarlar; None → alanı kaldırır (son sürüme dön).
    Yalnız "etkin" alanı değişir, diğer her şey aynen korunur; yazım atomik (geçici dosya + os.replace), yedek dosya yok.
    Dönüş: (durum_kodu, gövde)."""
    if surum is not None and (isinstance(surum, bool) or not isinstance(surum, int)):
        return 400, {"error": "surum tam sayı ya da null olmalı"}
    with _ODAK_YAZ_LOCK:
        try:
            with open(ODAK_SURUMLER, encoding="utf-8") as f:
                s = json.load(f)
        except FileNotFoundError:
            return 404, {"error": "surumler.json bulunamadı (henüz ODAK eğitimi yok)"}
        except (OSError, ValueError):
            return 500, {"error": "surumler.json okunamadı ya da bozuk"}
        if not isinstance(s, dict) or not isinstance(s.get("surumler"), list):
            return 500, {"error": "surumler.json beklenen biçimde değil"}
        if surum is None:
            s.pop("etkin", None)
        else:
            if not any(isinstance(v, dict) and v.get("surum") == surum for v in s["surumler"]):
                return 404, {"error": f"Sürüm {surum} bulunamadı"}
            if not _odak_dosya_var(surum):
                return 404, {"error": f"Sürüm {surum} model dosyası (odak{surum}.json) yok"}
            s["etkin"] = surum
        gecici = ODAK_SURUMLER + ".yaziliyor"
        try:
            with open(gecici, "w", encoding="utf-8") as f:
                json.dump(s, f, ensure_ascii=False, indent=1)   # odak_egit.py ile aynı biçim
                f.write("\n")
            os.replace(gecici, ODAK_SURUMLER)
        except OSError as e:
            try:
                os.remove(gecici)
            except OSError:
                pass
            return 500, {"error": f"surumler.json yazılamadı (klasör salt okunur olabilir, ör. masaüstü paketi): {e.strerror or e}"}
    return 200, {"ok": True, "etkin": s.get("etkin"), "son": s.get("son")}


POLL_SURE = 20   # sn: evet/hayır sorusunun açık kaldığı süre
UYGUNSUZ_ESIK = 3   # 14.12 (kullanıcı kararı): aynı öğrencide bu dersteki uygunsuz el hareketi bu sayıyı AŞARSA (4., 5., ...) öğretmene gider
YARDIM_ONAY_METNI = "✓ Ayarlarınız kaydedildi"   # yardım işaretinin gizli onayı (kullanıcı kararı 14.12); sıradan görünmeli


def yardim_acik(cls):
    """Öğretmenin henüz "Gördüm" demediği yardım uyarıları (yalnız öğretmen anlık görüntüsüne ve öğretmene giden mesaja girer)."""
    return [{k: y[k] for k in ("id", "name", "t", "son", "n")} for y in cls.get("yardim", []) if not y["goruldu"]]


def poll_ozet(cls, t):
    """Öğretmen paneli için son evet/hayır sorusu: sayılar (baş hareketiyle / tıklamayla), cevapsız çevrim içi öğrenci. Soru yoksa None."""
    p = cls.get("poll")
    if not p:
        return None
    A = list(p["answers"].values())
    say = lambda c, h=None: sum(1 for a in A if a["answer"] == c and (h is None or a["how"] == h))
    online = [x for x in cls["students"].values() if not x["demo"] and (t - x["last_seen"]) < OFFLINE_AFTER]   # demo öğrenci cevap vermez
    return {"id": p["id"], "text": p["text"], "acik": t <= p["until"], "kalan": max(0, round(p["until"] - t)),
            "evet": say("evet"), "hayir": say("hayir"), "evetBas": say("evet", "bas"), "hayirBas": say("hayir", "bas"),
            "cevapsiz": sum(1 for x in online if x["id"] not in p["answers"])}


def snapshot(cls, t):
    agg = aggregate(cls, t)
    return {
        "type": "state",
        "cls": {"code": cls["code"], "name": cls["name"], "topic": cls["topic"],
                "created": cls["created"], "ended": cls["ended"], "live": cls.get("live", False)},
        "agg": agg,
        "students": sorted((public_student(s, t) for s in cls["students"].values()),
                           key=lambda x: (not x["online"], x["attention"] is None, x["attention"] or 0)),
        "timeline": cls["timeline"][-120:],
        "reactions": cls["reaction_counts"],
        "poll": poll_ozet(cls, t),
        "yardim": yardim_acik(cls),
        "heat": norm_heat(cls["heat_demo"] if agg["demo"] else cls["heat_live"]),
        "scrHeat": norm_heat(cls.get("scr_live") or []), "scrSize": [SX, SY],
        # 14.12: ders boyunca birikimli ısılar (ek; anlık olanların yanında)
        "kum": kum_ozet(cls),
        "heatTotal": norm_heat(cls.get("heat_total") or []), "scrHeatTotal": norm_heat(cls.get("scr_total") or []),
    }


def kum_ozet(cls):
    """Ders boyu sınıf ortalaması (gerçek öğrencilerin bütün ölçümleri): dikkat, enerji, duygu yüzdeleri. Ölçüm yoksa None."""
    k = cls.get("kum")
    if not k or not k["attN"]:
        return None
    n = sum(k["emo"].values())
    return {"attention": round(k["att"] / k["attN"]), "energy": round(k["en"] / k["enN"]) if k["enN"] else None,
            "emotions": {e: round(100 * v / n) for e, v in k["emo"].items()} if n else {}, "n": k["attN"]}


def norm_heat(grid):
    mx = max(grid) if grid else 0
    return [round(100 * v / mx) for v in grid] if mx > 0.05 else None


def add_heat(cls, pts, demo=False):
    for u, v in pts:
        i = min(HY - 1, int(v * HY)) * HX + min(HX - 1, int(u * HX))
        if demo:
            cls["heat_demo"][i] += 1
        else:
            cls["heat_live"][i] += 1
            cls["heat_total"][i] += 1


SX, SY = 32, 18   # öğrenci sayfası ısı ızgarası (scr: sayfa oranı, ekran dışı dahil)
SON_NOKTA = 60


def ogrenci_isi(s, gaze):
    """Öğrenci başına gerçek bakış ısısı: materyal içi noktalar (pts) ve tüm sayfa izi (scr). Sayfa dışı noktalar ayrı sayılır."""
    mat = s.setdefault("heat", [0.0] * (HX * HY))
    for u, v in gaze["pts"]:
        mat[min(HY - 1, int(v * HY)) * HX + min(HX - 1, int(u * HX))] += 1
    sayfa = s.setdefault("scr_heat", [0.0] * (SX * SY))
    son = s.setdefault("scr_son", [])
    for _, x, y in gaze.get("scr") or []:
        if 0 <= x < 1 and 0 <= y < 1:
            sayfa[int(y * SY) * SX + int(x * SX)] += 1
        else:
            s["scr_disari"] = s.get("scr_disari", 0) + 1
        son.append([x, y])
    del son[:-SON_NOKTA]


# Öğretmen panelindeki öğrenci ayrıntısında gösterilmeyen olaylar (kullanıcı kararı 14.12): yardım işareti yalnız ayrı özel kutuda;
# uygunsuz el hareketi ayrıntıda gösterilmez (öğretmene yalnız UYGUNSUZ_ESIK aşılınca ayrı bildirim gider). "Gördüm" kaydı da yardım işaretini ele vereceği için dışarıda.
AYRINTI_GIZLI_OLAY = ("yardim", "yardim_goruldu", "uygunsuz")


def ogrenci_ayrinti(s, t, code=None):
    """Öğretmen panelindeki öğrenci ayrıntısı (yalnız sayılar; görüntü yok). code verilirse kalıcı kayıttan bu dersteki olayları
    (en yenisi önce; gizli türler hariç) ve bellekte yoksa son kalibrasyon özeti eklenir. Kayıtta olmayan "veri yok" kalır (None / [])."""
    sayfa = s.get("scr_heat") or []
    ici = sum(sayfa)
    disari = s.get("scr_disari", 0)
    return {
        **public_student(s, t),
        "joined": s["joined"], "pcode": s.get("pcode"),
        "samples": s["samples"][-600:],
        "gazeRegions": pct_dist(s.get("gaze_time", {})),
        "heat": norm_heat(s.get("heat") or []), "heatSize": [HX, HY],
        "scrHeat": norm_heat(sayfa), "scrSize": [SX, SY],
        "scrOutPct": round(100 * disari / (ici + disari)) if ici + disari else None,
        "scrSon": s.get("scr_son", []),
        "kurulum": s.get("kurulum"), "kal": s.get("kal"),
        "hands": s["hand_count"], "messages": s["chat_count"], "reactions": s["reactions"],
        "metrics": {k: s["metrics"].get(k) for k in ("face", "lookingAway", "eyesClosed", "tabHidden", "odakYok", "hse")},
        "olaylar": ogrenci_olaylari(code, s) if code else [],
        **({"kal": son_kal_ozet(code, s)} if code and not s.get("kal") else {}),
    }


def ogrenci_olaylari(code, s):
    if s.get("demo"):
        return []   # demo öğrencinin olayı kayda yazılmaz
    return kayit.ogrenci_olaylari(KAYIT, code, s["id"], haric=AYRINTI_GIZLI_OLAY)


def son_kal_ozet(code, s):
    """Bellekte kalibrasyon özeti yoksa (ör. sunucu yeniden başladı) kalıcı kayıttaki son rapordan; o da yoksa None."""
    if s.get("demo"):
        return None
    r = kayit.son_kalibrasyon(KAYIT, code, s["id"])
    return kal_ozet(r[1], r[0]) if r else None


def add_alert(cls, kind, text, key, t, cooldown=60, demo=False):
    last = cls["alert_marks"].get(key, 0)
    if t - last < cooldown:
        return
    cls["alert_marks"][key] = t
    alert = {"t": t, "kind": kind, "text": ("[Demo] " + text) if demo else text}
    if demo:
        alert["demo"] = True
    cls["alerts"].append(alert)
    if not demo:
        kayit.olay_ekle(KAYIT, cls["code"], None, t, "alert", {"kind": kind, "text": text})
    push(cls, {"type": "alert", "alert": alert}, role="teacher")


# ------------------------------------------------------------- demo sim ----

def simulate_demo(cls, t):
    for s in cls["students"].values():
        if not s["demo"]:
            continue
        p = s["sim"]
        # Kişilik: taban dikkat, dağılma eğilimi
        if random.random() < p["drift"]:
            p["away"] = random.randint(4, 25)
        if p["away"] > 0:
            p["away"] -= 1
            target_att = random.uniform(5, 30)
        else:
            target_att = p["base"] + random.uniform(-10, 10)
        p["att"] += (target_att - p["att"]) * 0.35
        p["energy"] += random.uniform(-2.2, 1.6)
        p["energy"] = clamp(p["energy"], 15, 100)
        if random.random() < 0.08:
            p["emotion"] = random.choices(EMOTIONS, weights=[2, 6, 2, 1])[0]
        m = {"attention": clamp(p["att"]), "energy": p["energy"], "emotion": p["emotion"],
             "face": p["away"] == 0 or random.random() < 0.5, "lookingAway": p["away"] > 0,
             "eyesClosed": p["energy"] < 25 and random.random() < 0.3, "tabHidden": False}
        record_metrics(cls, s, m, t, simulate_gaze(cls, p))
        if not s["hand"] and random.random() < 0.004:
            s["hand"] = True
            s["hand_count"] += 1
            kayit.olay_ekle(KAYIT, cls["code"], s["id"], t, "hand", {"up": s["hand"]})
            push(cls, {"type": "hand", "id": s["id"], "name": s["name"], "up": True}, role="teacher")


def simulate_gaze(cls, p):
    """Demo öğrenci bakışı: sınıfın ortak odak noktası (öğretmenin anlattığı yer) etrafında."""
    fx, fy = cls["sim_focus"]
    if p["away"] > 0:
        return {"region": "disari", "share": {"disari": 1.0}, "pts": []}
    if random.random() < 0.07:
        r = random.choice(["sohbet", "konu", "kamera"])
        return {"region": r, "share": {r: 1.0}, "pts": []}
    sd = 0.05 + (100 - p["att"]) / 900
    pts = [(clamp(random.gauss(fx, sd), 0, 0.999), clamp(random.gauss(fy, sd * 1.3), 0, 0.999))
           for _ in range(6)]
    return {"region": "materyal", "share": {"materyal": 1.0}, "pts": pts}


def move_focus(cls):
    """Odak noktası slaytta yavaşça gezinir (okuma sırası: soldan sağa, yukarıdan aşağı)."""
    fx, fy = cls["sim_focus"]
    fx += 0.012
    if fx > 0.85:
        fx, fy = 0.15, (fy + 0.18 if fy < 0.75 else 0.25)
    cls["sim_focus"] = [fx, fy]


def make_sim():
    return {"base": random.uniform(55, 92), "drift": random.uniform(0.005, 0.04),
            "away": 0, "att": random.uniform(60, 90), "energy": random.uniform(70, 95),
            "emotion": "notr"}


def add_demo_students(cls, count):
    t = now()
    used = {s["name"] for s in cls["students"].values()}
    pool = [n for n in DEMO_NAMES if n not in used] or [f"Demo {i}" for i in range(100)]
    for name in pool[:count]:
        sid = "d_" + secrets.token_hex(4)
        s = make_student(sid, name, demo=True)
        s["sim"] = make_sim()
        s["last_seen"] = t
        cls["students"][sid] = s


# ------------------------------------------------------------- mantık ----

def make_student(sid, name, demo=False, pcode=None):
    t = now()
    return {"id": sid, "name": name, "demo": demo, "pcode": pcode, "joined": t, "last_seen": t,
            "metrics": {"attention": 0, "energy": 0, "emotion": "notr"},
            "hand": False, "hand_count": 0, "chat_count": 0, "reactions": 0,
            "samples": [], "low_since": None, "low_alerted": False, "gaze_time": {}}


def record_metrics(cls, s, m, t, gaze=None):
    # Öğrenci bir süre veri göndermediyse (duraklatma, bağlantı kopması) düşük dikkat sayacı
    # aradaki boşluğu "dikkatsizlik" saymasın (önceden 10 dk sonra "600 sn'dir" uyarısı çıkıyordu).
    if t - s["last_seen"] >= OFFLINE_AFTER:
        s["low_since"] = None
        s["low_alerted"] = False
    ayri = bool(m.get("tabHidden") or m.get("odakYok"))
    if not ayri:
        s["ayri_since"] = None
    elif not s.get("ayri_since"):
        s["ayri_since"] = t
    if not s.get("demo"):
        if s.get("cikti") is not None:   # sunucu çıkış yazmıştı: nabız geri geldi
            SUNUCU_OLAY.put((cls["code"], s["id"], [int(t * 1000), "donus", {"boslukSn": round(t - s["cikti"], 1)}]))
            s["cikti"] = None
        s["nabiz"] = True
    m["gazeCal"] = gaze is not None
    m["gazeRegion"] = gaze["region"] if gaze else None
    s["metrics"] = m
    s["last_seen"] = t
    mat = None
    if gaze:
        for k, v in gaze["share"].items():
            s["gaze_time"][k] = s["gaze_time"].get(k, 0) + v
        if gaze.get("wgShare"):
            wg = s.setdefault("gaze_time_wg", {})
            for k, v in gaze["wgShare"].items():
                wg[k] = wg.get(k, 0) + v
        if gaze["share"]:
            mat = round(gaze["share"].get("materyal", 0), 2)
        add_heat(cls, gaze["pts"], demo=s["demo"])
        ogrenci_isi(s, gaze)
        if not s["demo"]:   # 14.12: sınıf geneli sayfa ısısı (ana panelde materyal ısısının yanında; son ~10 sn, aynı sönümle)
            sl = cls.setdefault("scr_live", [0.0] * (SX * SY))
            st = cls.setdefault("scr_total", [0.0] * (SX * SY))   # ders boyunca (sönmez; ders dosyasıyla saklanır)
            for _, x, y in gaze.get("scr") or []:
                if 0 <= x < 1 and 0 <= y < 1:
                    i = int(y * SY) * SX + int(x * SX)
                    sl[i] += 1; st[i] += 1
    en = m.get("energy")
    s["samples"].append([round(t, 1), round(m["attention"]), round(en) if en is not None else None, m.get("emotion"), mat])
    if not s["demo"]:   # 14.12: ders boyu birikimli sınıf değerleri (ölçülmeyen enerji/duygu sayılmaz; ders dosyasıyla saklanır)
        k = cls.setdefault("kum", {"att": 0.0, "attN": 0, "en": 0.0, "enN": 0, "emo": {}})
        k["att"] += m["attention"]; k["attN"] += 1
        if en is not None:
            k["en"] += en; k["enN"] += 1
        if m.get("emotion"):
            k["emo"][m["emotion"]] = k["emo"].get(m["emotion"], 0) + 1
    if m["attention"] < LOW_ATT:
        if not s["low_since"]:
            s["low_since"] = t
        elif t - s["low_since"] >= LOW_ATT_SECONDS and not s["low_alerted"]:
            s["low_alerted"] = True
            reason = "ekrana bakmıyor" if m.get("lookingAway") else (
                "kamerada görünmüyor" if not m.get("face") else "dikkati düşük")
            if m.get("tabHidden"):
                reason = "başka bir sekmede"
            add_alert(cls, "attention", f"{s['name']} {int(t - s['low_since'])} sn'dir {reason}.",
                      "att_" + s["id"], t, cooldown=90, demo=s["demo"])
    else:
        s["low_since"] = None
        s["low_alerted"] = False
    if en is not None and en < LOW_ENERGY:
        add_alert(cls, "energy", f"{s['name']} yorgun görünüyor (enerji %{round(m['energy'])}).",
                  "en_" + s["id"], t, cooldown=180, demo=s["demo"])


def class_alerts(cls, agg, t):
    n, d = agg["present"], agg["demo"]
    if n >= 3:
        confused = agg["emotions"].get("kafa_karisik", 0) + agg["emotions"].get("zorlaniyor", 0)
        if confused / n >= 0.35:
            add_alert(cls, "class", f"Sınıfın %{round(100 * confused / n)}'i zorlanıyor ya da kafası "
                      "karışık görünüyor. Konuyu bir örnekle tekrar açıklamayı düşünün.", "cls_conf", t, 120, demo=d)
        if agg["attention"] is not None and agg["attention"] < 50:
            add_alert(cls, "class", f"Sınıf dikkati %{agg['attention']} seviyesine düştü. "
                      "Kısa bir soru ya da etkinlik iyi gelebilir.", "cls_att", t, 120, demo=d)
        if agg["energy"] is not None and agg["energy"] < 45:
            add_alert(cls, "class", "Sınıfın enerjisi düşük. 2-3 dakikalık bir mola önerilir.",
                      "cls_en", t, 300, demo=d)


def ticker():
    last_tl = last_save = 0
    while True:
        time.sleep(1)
        t = now()
        with LOCK:
            take_tl = t - last_tl >= TIMELINE_EVERY
            if take_tl:
                last_tl = t
            if t - last_save >= PERSIST_EVERY:
                last_save = t
                for cls in list(CLASSES.values()):
                    if not cls["ended"]:
                        try:
                            persist(cls)
                        except OSError as e:
                            print("Kayıt hatası:", cls["code"], e)
            for cls in list(CLASSES.values()):
                if cls["ended"]:
                    continue
                move_focus(cls)
                simulate_demo(cls, t)
                cikis_tespit(cls, t)
                cls["heat_live"] = [v * HEAT_DECAY for v in cls["heat_live"]]
                cls["heat_demo"] = [v * HEAT_DECAY for v in cls["heat_demo"]]
                if cls.get("scr_live"):
                    cls["scr_live"] = [v * HEAT_DECAY for v in cls["scr_live"]]
                agg = aggregate(cls, t)
                if take_tl and agg["present"]:
                    class_alerts(cls, agg, t)
                if take_tl and agg["present"] and not agg["demo"]:   # zaman çizgisine yalnız gerçek veri
                    cls["timeline"].append({"t": round(t), "attention": agg["attention"],
                                            "energy": agg["energy"], "present": agg["present"],
                                            "emotions": agg["emotions"],
                                            "material": agg["gaze"]["onMaterial"]})
                push(cls, snapshot(cls, t), role="teacher")
        sunucu_olay_yaz()


def cikis_tespit(cls, t):
    """Öğrenci tarayıcısı kapanırken çıkışı güvenilir gönderemez; sunucu 2 sn'lik metrik nabzının OFFLINE_AFTER sn kesildiğini görünce
    'cikis_sunucu' olayı yazar (zamanı = son nabız). Bir kez yazılır; nabız dönünce record_metrics 'donus' yazar. Demo hariç. LOCK altında."""
    for s in cls["students"].values():
        if s.get("demo") or not s.get("nabiz") or s.get("cikti") is not None or t - s["last_seen"] < OFFLINE_AFTER:
            continue
        s["cikti"] = s["last_seen"]
        s["cikis_n"] = s.get("cikis_n", 0) + 1
        SUNUCU_OLAY.put((cls["code"], s["id"], [int(s["last_seen"] * 1000), "cikis_sunucu",
                                                {"esikSn": OFFLINE_AFTER, "tespitEp": int(t * 1000)}]))


def sunucu_olay_yaz():
    """Kuyruktaki sunucu olaylarını öğrencinin ders_olay dosyasına ekler (kaynak: sunucu). LOCK tutulmadan çağrılır."""
    grup = {}
    while True:
        try:
            ders, sid, o = SUNUCU_OLAY.get_nowait()
        except queue.Empty:
            break
        grup.setdefault((ders, sid), []).append(o)
    if not grup:
        return
    yol = os.path.join(TEST_DIR, "ders_olay")
    try:
        os.makedirs(yol, exist_ok=True)
        with TESTLOG_LOCK:
            for (ders, sid), O in grup.items():
                if not re.fullmatch(r"s_[0-9a-f]{4,40}", sid or ""):
                    continue
                with open(os.path.join(yol, f"{ders}_{sid}.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"sunucuT": now(), "sunucuSurum": SURUM, "kaynak": "sunucu", "olaylar": O}, ensure_ascii=False) + "\n")
    except OSError as e:
        print("Sunucu olayı yazılamadı:", e)


def persist(cls):
    data = {k: v for k, v in cls.items() if k not in ("clients",)}
    data["students"] = {sid: {k: v for k, v in s.items() if k != "sim"}
                        for sid, s in cls["students"].items()}
    tmp = os.path.join(DATA, cls["code"] + ".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(DATA, cls["code"] + ".json"))


def ensure_gaze_fields(cls):
    cls.setdefault("alert_marks", {})
    cls.setdefault("heat_live", [0.0] * (HX * HY))
    cls.setdefault("heat_total", [0.0] * (HX * HY))
    cls.setdefault("heat_demo", [0.0] * (HX * HY))
    cls.setdefault("sim_focus", [0.15, 0.25])
    for st in cls["students"].values():
        st.setdefault("gaze_time", {})


def restore_active():
    """Sunucu yeniden başlatıldığında bitmemiş dersleri diskten geri yükler."""
    restored = []
    for fn in os.listdir(DATA):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(DATA, fn), encoding="utf-8") as f:
                cls = json.load(f)
        except (OSError, ValueError):
            continue
        if cls.get("ended") or now() - cls.get("created", 0) > RESTORE_HOURS * 3600:
            continue
        cls["clients"] = []
        cls["live"] = False                       # öğretmenin medya akışı sunucu kapanınca kaybolur
        ensure_gaze_fields(cls)
        for st in cls["students"].values():
            if st.get("demo"):
                st["sim"] = make_sim()
        CLASSES[cls["code"]] = cls
        kayit.ders_ekle(KAYIT, cls["code"], cls.get("name"), cls.get("topic"), cls.get("created"))
        for sid, st in cls["students"].items():
            # pcode None ise (eski JSON) kayıttaki kod korunur (ogrenci_ekle COALESCE)
            kayit.ogrenci_ekle(KAYIT, cls["code"], sid, st.get("name"), st.get("pcode"),
                               st.get("joined"), bool(st.get("demo")))
        restored.append(f"{cls['code']} ({cls['name']})")
    if restored:
        print("Geri yüklenen aktif dersler:", ", ".join(restored))


def load_class(code):
    if code in CLASSES:
        return CLASSES[code]
    path = os.path.join(DATA, code + ".json")
    if code.isalnum() and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cls = json.load(f)
        cls["clients"] = []
        ensure_gaze_fields(cls)
        return cls
    return None


def parse_gaze(g):
    """Öğrenciden gelen bakış özetini doğrula. Kalibre değilse None."""
    if not isinstance(g, dict) or not g.get("cal"):
        return None
    share = {}
    if isinstance(g.get("share"), dict):
        share = {k: clamp(v, 0, 1) for k, v in g["share"].items() if k in AOI_KEYS}
    pts = []
    for q in (g.get("pts") or [])[:40]:
        if isinstance(q, (list, tuple)) and len(q) == 2:
            pts.append((clamp(q[0], 0, 0.999), clamp(q[1], 0, 0.999)))
    region = g.get("region") if g.get("region") in AOI_KEYS else None
    scr = []
    for q in (g.get("scr") or [])[:40]:
        if isinstance(q, (list, tuple)) and len(q) == 3:
            scr.append([round(clamp(q[0], -60000, 0)), round(clamp(q[1], -0.2, 1.2), 3), round(clamp(q[2], -0.2, 1.2), 3)])
    wg_share = {}   # WebGazer yöntemi (aynı kalibrasyon, ikinci model): yalnız ders kaydında karşılaştırma için
    if isinstance(g.get("wgShare"), dict):
        wg_share = {k: clamp(v, 0, 1) for k, v in g["wgShare"].items() if k in AOI_KEYS}
    return {"region": region, "share": share, "pts": pts, "wgShare": wg_share, "scr": scr}


# islemeFps: iki gönderim arasında gerçekten işlenen kare / geçen süre; gecikmeMs: işçi yolunda kare → sonuç ortalaması
_KURULUM_SAYI = {"fps": (0, 1000), "dpr": (0.25, 8), "uzaklikCm": (0, 1000), "islemeFps": (0, 1000),
                 "gecikmeMs": (0, 60000)}
_KURULUM_METIN = ("kamera", "ekran", "pencere", "tarayici")


def temiz_kurulum(k):
    """Öğrenci kurulum özetini doğrula: bilinen alanlar, sayılar kırpılı, metinler ≤40 karakter."""
    if not isinstance(k, dict):
        return None
    out = {}
    for a in _KURULUM_METIN:
        if isinstance(k.get(a), str):
            out[a] = k[a][:40]
    for a, (lo, hi) in _KURULUM_SAYI.items():
        v = k.get(a)
        out[a] = None if isinstance(v, bool) or not isinstance(v, (int, float)) else round(clamp(v, lo, hi), 2)
    out["fs"] = bool(k.get("fs"))
    out["isci"] = k["isci"] if isinstance(k.get("isci"), bool) else None   # işleme yeri; bilinmiyorsa None
    if "cihaz2" in k:
        out["cihaz2"] = temiz_cihaz2(k.get("cihaz2"))
    if "cihazTam" in k:
        out["cihazTam"] = temiz_cihaz_tam(k.get("cihazTam"))
    return out


def temiz_onay(o):
    """KVKK onayı: {surum, t}. Geçersizse None; geçerliyse (onay_t, onay_surum).
    t istemcinin saati (sn); bir günden çok sapıyorsa sunucu saati yazılır."""
    if not isinstance(o, dict) or not isinstance(o.get("surum"), str) or not o["surum"].strip():
        return None
    t, simdi = o.get("t"), now()
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) or abs(t - simdi) > 86400:
        t = simdi
    return float(t), o["surum"].strip()[:20]


def _metin(v, n):
    return v[:n] if isinstance(v, str) else None


def temiz_cihaz2(c):
    """Öğrenci cihazı (tarayıcının verdiği kadarı; verilmeyen None): çekirdek, bellek, GPU adı, UA, UA-CH."""
    if not isinstance(c, dict):
        return None

    def sayi(v, lo, hi):
        return None if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) else round(clamp(v, lo, hi), 2)
    u = c.get("uaVeri")
    uv = None
    if isinstance(u, dict):
        br = u.get("brands") if isinstance(u.get("brands"), list) else []
        uv = {"brands": [{"brand": _metin(x.get("brand"), 40), "version": _metin(x.get("version"), 20)}
                         for x in br[:6] if isinstance(x, dict)],
              "platform": _metin(u.get("platform"), 40),
              "mobile": u["mobile"] if isinstance(u.get("mobile"), bool) else None}
    return {"cekirdek": sayi(c.get("cekirdek"), 0, 1024), "bellekGB": sayi(c.get("bellekGB"), 0, 1024),
            "gpu": _metin(c.get("gpu"), 120), "ua": _metin(c.get("ua"), 300), "uaVeri": uv}


# Tam cihaz bilgisi (static/cihaz.js cihazTamTopla). Şemadaki alanlar kabul edilir, bilinmeyen atılır; tür yanlışsa None,
# None korunur. Metin ≤300, dizi ≤16 öğe, derinlik şemayla sınırlı (en çok 6).
_S, _N, _B = "s", "n", "b"
_MARKA = {"brand": _S, "version": _S}
CIHAZ_TAM_SEMA = {
    "surum": _N, "zaman": _S,
    "tarayici": {"ua": _S, "uaVeri": {"brands": [_MARKA], "mobile": _B, "platform": _S},
                 "uaYuksek": {"platformVersion": _S, "architecture": _S, "bitness": _S, "model": _S, "wow64": _B,
                              "fullVersionList": [_MARKA]},
                 "uaYuksekNeden": _S},
    "islemci": {"mantiksalCekirdek": _N, "cpuModel": _S, "cpuModelNeden": _S},
    "bellek": {"deviceMemoryGB": _N, "bellekNot": _S, "jsHeapLimitMB": _N},
    "gpu": {"webglVendor": _S, "webglRenderer": _S, "webglNeden": _S, "webgl2": _B, "webgpu": _B,
            "webgpuAdapter": {"vendor": _S, "architecture": _S, "device": _S, "description": _S}, "webgpuNeden": _S},
    "ekran": {"width": _N, "height": _N, "availWidth": _N, "availHeight": _N, "colorDepth": _N, "dpr": _N,
              "innerW": _N, "innerH": _N, "outerW": _N, "outerH": _N, "tamEkran": _B, "genisletilmis": _B},
    "kamera": {"label": _S, "ayar": {"width": _N, "height": _N, "frameRate": _N, "deviceIdOz": _S, "groupIdOz": _S,
                                     "facingMode": _S, "resizeMode": _S},
               "yetenek": {"maxWidth": _N, "maxHeight": _N, "maxFrameRate": _N},
               "videoGirisSayisi": _N, "videoGirisEtiketleri": [_S], "neden": _S, "olculenKaynak": _S},
    "ag": {"effectiveType": _S, "downlinkMbps": _N, "rttMs": _N, "type": _S},
    "diger": {"dil": _S, "diller": [_S], "saatDilimi": _S, "platform": _S, "dokunmatikNokta": _N,
              "crossOriginIsolated": _B, "mediapipeDelegate": _S, "isci": _B},
}


def _sema_temizle(v, sema, derinlik=0):
    if v is None or derinlik > 6:
        return None
    if sema == _S:
        return v[:300] if isinstance(v, str) else None
    if sema == _N:
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            return None
        return int(clamp(v, -1e9, 1e9)) if isinstance(v, int) else round(clamp(v, -1e9, 1e9), 4)
    if sema == _B:
        return v if isinstance(v, bool) else None
    if isinstance(sema, list):
        return [_sema_temizle(x, sema[0], derinlik + 1) for x in v[:16]] if isinstance(v, list) else None
    if isinstance(sema, dict):
        return {k: _sema_temizle(v[k], alt, derinlik + 1) for k, alt in sema.items() if k in v} if isinstance(v, dict) else None
    return None


def temiz_cihaz_tam(c):
    """cihazTam doğrulama: şema dışı alan atılır, sınırlar uygulanır; sözlük değilse None."""
    return _sema_temizle(c, CIHAZ_TAM_SEMA) if isinstance(c, dict) else None


_TARAYICI_ONCELIK = (("Microsoft Edge", "Edge"), ("Opera", "Opera"), ("Google Chrome", "Chrome"), ("Chromium", "Chromium"))
_UA_TARAYICI = (("Edg", "Edge"), ("OPR", "Opera"), ("Firefox", "Firefox"), ("Chrome", "Chrome"), ("Version", "Safari"))


def _tarayici_coz(t):
    """(ad, sürüm): önce UA-CH tam sürüm listesi, sonra marka listesi (ana sürüm), sonra UA metni. Bilinmiyorsa (None, None)."""
    yuksek = (t.get("uaYuksek") or {}).get("fullVersionList") or []
    markalar = (t.get("uaVeri") or {}).get("brands") or []
    for liste in (yuksek, markalar):
        adlar = {x.get("brand"): x.get("version") for x in liste if isinstance(x, dict)}
        for marka, ad in _TARAYICI_ONCELIK:
            if adlar.get(marka):
                return ad, adlar[marka]
    ua = t.get("ua") or ""
    for anahtar, ad in _UA_TARAYICI:
        m = re.search(anahtar + r"/([\d.]+)", ua)
        if m:
            return ad, m.group(1)
    return None, None


def _isletim_sistemi(t, diger):
    """UA-CH platform + platformVersion (Windows: platformVersion ana sürümü ≥13 → 11, 1–12 → 10; Microsoft'un belgelediği
    eşleme); yoksa UA metninden (Windows 10 ve 11 UA'da ayırt edilemez → "Windows 10/11")."""
    pl = (t.get("uaVeri") or {}).get("platform") or None
    pv = (t.get("uaYuksek") or {}).get("platformVersion") or None
    if pl == "Windows" and pv:
        try:
            ana = int(pv.split(".")[0])
            return ("Windows 11" if ana >= 13 else "Windows 10" if ana >= 1 else "Windows 7/8") + f" ({pv})"
        except ValueError:
            pass
    if pl:
        return f"{pl} {pv}" if pv else pl
    ua = t.get("ua") or ""
    for desen, ad in ((r"Windows NT 10\.0", "Windows 10/11"), (r"Windows NT ([\d.]+)", "Windows NT {}"),
                      (r"Android ([\d.]+)", "Android {}"), (r"CrOS", "ChromeOS"), (r"Mac OS X ([\d_]+)", "macOS {}"), (r"Linux", "Linux")):
        m = re.search(desen, ua)
        if m:
            return ad.format(*(x.replace("_", ".") for x in m.groups()))
    return (diger or {}).get("platform") or None


def _medyan(L):
    L = sorted(v for v in L if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v))
    if not L:
        return None
    n = len(L)
    return round(L[n // 2] if n % 2 else (L[n // 2 - 1] + L[n // 2]) / 2, 1)


def cihaz_tam_ozet(tam, asama=None, isleme_fps=None):
    """Düz cihaz özeti (yöntem sonuçlarını cihazla birleştirmek için). tam: temizlenmiş cihazTam. Ölçülen fps: asama
    verildiyse (GazeLab aşama tablosu) aşamaların medyanı; yoksa isleme_fps (öğrenci kurulumu). Ayar fps getSettings'ten.
    Bilinmeyen None, uydurma yok."""
    if not isinstance(tam, dict):
        return None
    t, g, k = tam.get("tarayici") or {}, tam.get("gpu") or {}, tam.get("kamera") or {}
    ay, d, ad = k.get("ayar") or {}, tam.get("diger") or {}, g.get("webgpuAdapter") or {}
    tar, surum = _tarayici_coz(t)
    rows = [r for r in (asama or []) if isinstance(r, dict)]
    kam_olc = _medyan([r.get("Kamera fps (gerçek)") for r in rows]) if rows else None
    if rows:
        isl = _medyan([r.get("İşleme fps") for r in rows])
    else:
        isl = isleme_fps if isinstance(isleme_fps, (int, float)) and not isinstance(isleme_fps, bool) else None
    return {
        "gpu": g.get("webglRenderer") or ad.get("description") or None,
        "gpuVendor": g.get("webglVendor") or ad.get("vendor") or None,
        "cekirdek": (tam.get("islemci") or {}).get("mantiksalCekirdek"),
        "bellekGB": (tam.get("bellek") or {}).get("deviceMemoryGB"),
        "tarayici": tar, "tarayiciSurum": surum,
        "isletimSistemi": _isletim_sistemi(t, d),
        "kamera": k.get("label") or None,
        "kameraCozunurluk": f"{int(ay['width'])}x{int(ay['height'])}" if ay.get("width") and ay.get("height") else None,
        "kameraFpsAyar": ay.get("frameRate"),
        "kameraFpsOlculen": kam_olc, "islemeFps": isl,
        "olculenKaynak": "GazeLab aşama tablosu, aşamaların medyanı" if rows else ("öğrenci kurulumu (islemeFps)" if isl is not None else None),
        "delegate": d.get("mediapipeDelegate"), "isci": d.get("isci"),
    }


def _testlog_geri_mi(yol, n_log, bitti):
    """Aynı kimlikle gelen kayıt diskteki kayıttan geride mi (daha kısa günlük ya da bitti'den sonra durumsuz)?
    Bellekte yoksa (sunucu yeniden başladı) diskteki dosyadan okunur. TESTLOG_LOCK altında çağrılır."""
    son = TESTLOG_SON.get(yol)
    if son is None and os.path.exists(yol):
        try:
            with open(yol, encoding="utf-8") as f:
                eski = json.load(f)
            son = (len(eski.get("log") or []), eski.get("durum") in ("bitti", "durdu"))
        except (OSError, ValueError, AttributeError):
            son = None
    if son is None:
        return False
    return n_log < son[0] or (son[1] and not bitti)


def kayit_bakis(g, parsed):
    """Ham bakış yükünden ornek_ekle alanları. Kaba/kalibresiz: nokta ve ekran izi saklanmaz."""
    g = g if isinstance(g, dict) else {}
    if parsed is None:
        share = {}
        if g.get("coarse") and isinstance(g.get("share"), dict):
            share = {k: clamp(v, 0, 1) for k, v in g["share"].items() if k in AOI_KEYS}
        return {"gaze_cal": 0, "coarse": 1 if g.get("coarse") else 0, "share": share or None,
                "mat_pts": None, "gaze": None, "wg_share": None}
    if g.get("coarse"):
        return {"gaze_cal": 0, "coarse": 1, "share": parsed["share"] or None,
                "mat_pts": None, "gaze": None, "wg_share": None}
    return {"gaze_cal": 1, "coarse": 0, "share": parsed["share"], "mat_pts": [list(p) for p in parsed["pts"]],
            "gaze": parsed["scr"] or None, "wg_share": parsed["wgShare"] or None}


def kal_ozet(kal, t):
    """Öğretmen paneli için kalibrasyon özeti: hata (px), 3×3 isabet (%), ders sayfasına aktarılan bakış modeli."""
    def sayi(v, lo, hi):
        return None if isinstance(v, bool) or not isinstance(v, (int, float)) else round(clamp(v, lo, hi))
    ak = kal.get("aktarim") if isinstance(kal.get("aktarim"), dict) else {}
    ad = ak.get("ad") if isinstance(ak.get("ad"), str) else None
    return {"acc": sayi(kal.get("acc"), 0, 5000), "hit3": sayi(kal.get("hit3"), 0, 100),
            "model": ad[:60] if ad else None, "t": round(t)}


def build_report(cls):
    end = cls["ended"] or now()
    students = []
    real = [s for s in cls["students"].values() if not s["demo"]]   # rapora demo veri girmez
    for s in real:
        smp = s["samples"]
        emo = {e: 0 for e in EMOTIONS}
        for x in smp:
            if x[3] is not None:
                emo[x[3]] = emo.get(x[3], 0) + 1
        n = len(smp)
        ne = sum(emo.values())   # duygusu ölçülen örnek
        ens = [x[2] for x in smp if x[2] is not None]
        students.append({
            "name": s["name"], "demo": s["demo"],
            "avgAttention": round(sum(x[1] for x in smp) / n) if n else None,
            "avgEnergy": round(sum(ens) / len(ens)) if ens else None,
            "lowAttentionPct": round(100 * sum(1 for x in smp if x[1] < LOW_ATT) / n) if n else None,
            "dominantEmotion": max(emo, key=emo.get) if ne else None,
            "emotions": {k: round(100 * v / ne) if ne else 0 for k, v in emo.items()},
            "minutes": round((smp[-1][0] - smp[0][0]) / 60, 1) if n > 1 else 0,
            "hands": s["hand_count"], "messages": s["chat_count"], "reactions": s["reactions"],
            "materialPct": material_pct(smp),
            "gazeRegions": pct_dist(s.get("gaze_time", {})),
            # WebGazer yöntemi (aynı kalibrasyonla eğitilen ikinci model): karşılaştırma için; yoksa boş
            "gazeRegionsWg": pct_dist(s.get("gaze_time_wg", {})) if s.get("gaze_time_wg") else None,
        })
    students.sort(key=lambda x: -(x["avgAttention"] or 0))
    total_gaze = {}
    for s in real:
        for k, v in s.get("gaze_time", {}).items():
            total_gaze[k] = total_gaze.get(k, 0) + v
    tl = cls["timeline"]
    valid = [p for p in tl if p["attention"] is not None]
    emo_total = {e: 0 for e in EMOTIONS}
    for p in tl:
        for k, v in p["emotions"].items():
            emo_total[k] = emo_total.get(k, 0) + v
    tot = sum(emo_total.values()) or 1
    lowest = min(valid, key=lambda p: p["attention"]) if valid else None
    return {
        "code": cls["code"], "name": cls["name"], "topic": cls["topic"],
        "topics": cls.get("topic_log", []),
        "created": cls["created"], "ended": cls["ended"], "durationMin": round((end - cls["created"]) / 60, 1),
        "avgAttention": round(sum(p["attention"] for p in valid) / len(valid)) if valid else None,
        "avgEnergy": (lambda v: round(sum(v) / len(v)) if v else None)([p["energy"] for p in valid if p.get("energy") is not None]),
        "peakPresent": max((p["present"] for p in tl), default=0),
        "lowestMoment": lowest,
        "emotions": {k: round(100 * v / tot) for k, v in emo_total.items()},
        "timeline": tl, "students": students, "alerts": [a for a in cls["alerts"] if not a.get("demo")],
        "reactions": cls["reaction_counts"], "chat": cls["chat"],
        "gazeRegions": pct_dist(total_gaze),
        "heat": norm_heat(cls.get("heat_total", [])), "heatSize": [HX, HY],
    }


def pct_dist(d):
    tot = sum(d.values())
    return {k: round(100 * v / tot) for k, v in d.items() if v} if tot else {}


# --------------------------------------------------------------- HTTP ----

CTYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
          ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml",
          ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json"}


class Handler(BaseHTTPRequestHandler):
    server_version = "DersNabzi/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if args and "/api/metrics" in str(args[0]):
            return
        # Öğretmen anahtarı URL'de taşınıyor; log dosyasına düz yazılmasın
        args = tuple(re.sub(r"((?:key|admin)=)[^&\s]+", r"\1***", a) if isinstance(a, str) else a for a in args)
        super().log_message(fmt, *args)

    # yardımcılar
    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def err(self, msg, status=400):
        self.send_json({"error": msg}, status)

    def send_dosya(self, veri, tur, ad):
        self.send_response(200)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % re.sub(r'[^\w.-]', "_", ad))
        self.send_header("Content-Length", str(len(veri)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(veri)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > 200_000:          # negatif uzunluk rfile.read(-1) ile sınırsız okumaya yol açıyordu
            raise ValueError("geçersiz uzunluk")
        raw = self.rfile.read(n) if n else b"{}"
        b = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(b, dict):
            raise ValueError("nesne bekleniyor")
        return b

    def test_log(self):
        """Bakış testi kaydını test_kayitlari/ altına yazar. Yalnız bakis_test.html kullanır; en çok 2 MB."""
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 8_000_000:       # her yöntemin kare kare bakış kaydı (gazelab biçimi) da gelir
            return self.err("geçersiz uzunluk")
        try:
            b = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self.err("Geçersiz JSON")
        if not isinstance(b, dict) or not isinstance(b.get("log"), list):
            return self.err("log listesi bekleniyor")
        cihaz = re.sub(r"[^A-Za-z0-9]+", "-", str(b.get("cihaz") or "bilinmiyor"))[:30].strip("-") or "bilinmiyor"
        # kimlik: aynı test oturumunun ara kayıtları ve son kaydı tek dosyanın üzerine yazılır (<zaman>_<rastgele>)
        kimlik = b.get("kimlik")
        if kimlik is not None:
            km = re.fullmatch(r"(\d{8}_\d{6})_([A-Za-z0-9-]{4,40})", kimlik) if isinstance(kimlik, str) else None
            if not km:
                return self.err("geçersiz kimlik")
            zaman, son = km.groups()
        else:
            zaman, son = time.strftime('%Y%m%d_%H%M%S'), secrets.token_hex(2)
        # Ders etiketi (gömülü test): ders kodu + öğrenci kayıtlıysa dosya adına girer ve dersler.db'de öğrenciye bağlanır;
        # değilse kayıt yine yazılır ama etiketlenmez
        ders = str(b.get("ders") or "").strip().upper()
        sid = b.get("sid") if isinstance(b.get("sid"), str) else ""
        etiket = False
        if re.fullmatch(r"[A-Z0-9]{1,20}", ders) and re.fullmatch(r"s_[0-9a-f]{4,40}", sid):
            with LOCK:
                etiket = kayit.ogrenci_var(KAYIT, ders, sid)
        b["dersBagli"] = etiket
        b["sunucuSurum"] = SURUM
        gl = b.get("gazelab") if isinstance(b.get("gazelab"), dict) else {}
        gt = gl.get("tablolar") if isinstance(gl.get("tablolar"), dict) else {}
        asama = gt.get("asama") if isinstance(gt.get("asama"), list) else None
        if "cihazTam" in b:
            b["cihazTam"] = temiz_cihaz_tam(b.get("cihazTam"))
            b["cihazOzet"] = cihaz_tam_ozet(b["cihazTam"], asama)
        gdev = (gl.get("session") or {}).get("device") if isinstance(gl.get("session"), dict) else None
        if isinstance(gdev, dict):   # dosyadaki GazeLab kopyası da temizlenmiş olsun (gazelab.db'deki gibi)
            gdev.pop("cihazOzet", None)
            if "cihazTam" in gdev:
                gdev["cihazTam"] = temiz_cihaz_tam(gdev.get("cihazTam"))
                gdev["cihazOzet"] = cihaz_tam_ozet(gdev["cihazTam"], asama)
        on = f"{ders}_{sid[2:8]}_" if etiket else ""
        os.makedirs(TEST_DIR, exist_ok=True)
        ad = f"{zaman}_{on}{cihaz}_{son}.json"
        yol = os.path.join(TEST_DIR, ad)
        bitti = b.get("durum") in ("bitti", "durdu")   # son durum (sonuç ekranı ya da kalibrasyon durdu): ara kayıt üzerine yazamaz
        with TESTLOG_LOCK:
            if kimlik is not None and _testlog_geri_mi(yol, len(b["log"]), bitti):
                print(f"[testlog] {ad}: eski/kısa kayıt yazılmadı ({len(b['log'])} satır)")
                return self.send_json({"ok": True, "dosya": ad, "oturum": None, "atlandi": True})
            gecici = yol + ".tmp"   # yarım yazılmış dosya kalmasın: önce geçici dosya, sonra yerine taşı
            with open(gecici, "w", encoding="utf-8") as f:
                json.dump(b, f, ensure_ascii=False, indent=1)
            os.replace(gecici, yol)
            if kimlik is not None:
                TESTLOG_SON[yol] = (len(b["log"]), bitti)
            print(f"[testlog] {ad} ({len(b['log'])} satır)")
            if etiket:
                self.bakis_testi_bagla(b, ders, sid, ad)
            oturum = None
            if isinstance(b.get("gazelab"), dict):
                try:
                    oturum = gl_kaydet(b["gazelab"], ad)
                    print(f"[testlog] GazeLab oturumu {oturum} -> {GL_DB}")
                except (sqlite3.Error, TypeError, ValueError) as e:
                    print(f"[testlog] GazeLab kaydı yazılamadı: {e}")
        self.send_json({"ok": True, "dosya": ad, "oturum": oturum, "cihazOzet": b.get("cihazOzet")})

    def bakis_testi_bagla(self, b, ders, sid, ad):
        """Bakış testi kaydını dersler.db'de öğrenciye bağlar; öğretmen paneli için öğrencinin test durumunu günceller.
        durum: 'bitti' (test sonuç ekranına ulaştı), 'durdu' (kalibrasyon durdu, ör. yüz profili alınamadı) ya da 'ara'.
        Bitti ama model aktarılmadıysa panelde 'bitmedi'."""
        durdu = b.get("durum") == "durdu"
        bitti = b.get("durum") == "bitti"
        g = b.get("glAcc")
        gl_acc = None if isinstance(g, bool) or not isinstance(g, (int, float)) or not math.isfinite(g) else round(clamp(g, 0, 100000), 1)
        model = _metin(b.get("model"), 60) if bitti else None
        t = now()
        with LOCK:
            kayit.bakis_testi_yaz(KAYIT, ders, sid, t, ad, "bitti" if bitti else "durdu" if durdu else "ara", gl_acc, model)
            s = CLASSES.get(ders, {}).get("students", {}).get(sid)
            if s is not None and isinstance(b.get("katilimci"), dict):
                katilimci_guncelle(s, b["katilimci"].get("gozluk"), b["katilimci"].get("ekranBoyu"))
            eski = s.get("bakis") if s is not None else None
            if s is not None and not (not bitti and not durdu and eski and eski.get("dosya") == ad and eski.get("durum") in ("bitti", "bitmedi", "durdu")):
                s["bakis"] = {"durum": ("bitti" if model else "bitmedi") if bitti else "durdu" if durdu else "suruyor",
                              "glAcc": gl_acc, "model": model, "t": round(t), "dosya": ad}

    def test_log_isi(self):
        """Isı testi ham verisini ana test kaydından AYRI dosyaya yazar: test_kayitlari/<isiKimlik>_isi.json.
        Boyut sınırı ISI_MAX_BYTES (ana kayıttan bağımsız); aşılırsa kırpılmaz, açık hata döner."""
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return self.err("geçersiz uzunluk")
        if n > ISI_MAX_BYTES:
            return self.err(f"ısı testi verisi çok büyük ({n} bayt, sınır {ISI_MAX_BYTES}); kırpılmadı, yazılmadı", 413)
        try:
            b = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self.err("Geçersiz JSON")
        if not isinstance(b, dict) or not isinstance(b.get("veri"), dict):
            return self.err("veri nesnesi bekleniyor")
        kimlik = b.get("isiKimlik")
        if not isinstance(kimlik, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,60}", kimlik):
            return self.err("geçersiz isiKimlik")
        ad = f"{kimlik}_isi.json"
        b["sunucuSurum"] = SURUM
        os.makedirs(TEST_DIR, exist_ok=True)
        with open(os.path.join(TEST_DIR, ad), "w", encoding="utf-8") as f:
            json.dump(b, f, ensure_ascii=False)
        print(f"[testlog] ısı verisi {ad} ({n} bayt)")
        self.send_json({"ok": True, "dosya": ad, "bayt": n})

    def test_log_kare(self):
        """Bakış testi kare başına öznitelikleri (ortak eğitim için) ana kayıttan AYRI dosyaya yazar: test_kayitlari/<kimlik>_kare.json.gz
        (10.12, kullanıcı kararı: gzip; ~40 MB'lık dosya ~9 MB olur, içerik aynı. Önceki dosyalar sıkıştırılmamış kalır).
        Aynı kimlik ikinci kez gelirse dosya üzerine yazılır (geçici dosya + os.replace). Sınır KARE_MAX_BYTES; aşılırsa kırpılmaz, hata döner."""
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return self.err("geçersiz uzunluk")
        if n > KARE_MAX_BYTES:
            return self.err(f"kare verisi çok büyük ({n} bayt, sınır {KARE_MAX_BYTES}); kırpılmadı, yazılmadı", 413)
        ham = self.rfile.read(n)
        # 14.12: tarayıcı gövdeyi gzip'leyip gönderebilir (Content-Encoding: gzip; Mac'te 148 MB'lık düz gönderim 73 sn sürüyordu).
        # Açılmış hâli de aynı sınıra tabi (sıkıştırma bombasına karşı sınırı aşan okunmaz).
        if (self.headers.get("Content-Encoding") or "").strip().lower() == "gzip":
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(ham)) as g:
                    acik = g.read(KARE_MAX_BYTES + 1)
            except (OSError, EOFError):
                return self.err("gzip açılamadı")
            if len(acik) > KARE_MAX_BYTES:
                return self.err(f"kare verisi açılınca çok büyük (sınır {KARE_MAX_BYTES}); kırpılmadı, yazılmadı", 413)
            ham = acik
        try:
            b = json.loads(ham.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self.err("Geçersiz JSON")
        if not isinstance(b, dict) or not isinstance(b.get("kareler"), list):
            return self.err("kareler dizisi bekleniyor")
        kimlik = b.get("kareKimlik")
        if not isinstance(kimlik, str) or not re.fullmatch(r"\d{8}_\d{6}_[A-Za-z0-9-]{4,40}", kimlik):
            return self.err("geçersiz kareKimlik")
        ad = f"{kimlik}_kare.json.gz"
        b["sunucuSurum"] = SURUM
        os.makedirs(TEST_DIR, exist_ok=True)
        yol = os.path.join(TEST_DIR, ad)
        with TESTLOG_LOCK:
            with gzip.open(yol + ".tmp", "wt", encoding="utf-8", compresslevel=6) as f:
                json.dump(b, f, ensure_ascii=False)
            os.replace(yol + ".tmp", yol)
            eski = yol[:-3]   # aynı kimliğin sıkıştırılmamış eski kopyası (sunucu güncellenmeden önce gelmişse) kalmasın
            if os.path.exists(eski):
                os.remove(eski)
        print(f"[testlog] kare verisi {ad} ({len(b['kareler'])} kare, {len(ham)} bayt, ağdan {n} bayt)")
        self.send_json({"ok": True, "dosya": ad, "bayt": len(ham), "ag_bayt": n, "kare": len(b["kareler"])})

    def ders_olcum(self):
        """Ders sırasındaki bakış hatası ölçümleri (ders içi / ders sonu kontrol noktası, tıklama hatası): her öğe bir satır olarak
        test_kayitlari/ders_olcum/<DERS>_<sid>.jsonl dosyasına EKLENİR. Ders bitmiş olabilir (ders sonu kontrolü); öğrenci kayıtlı olmalı."""
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > OLCUM_MAX_BYTES:
            return self.err(f"geçersiz uzunluk (sınır {OLCUM_MAX_BYTES})", 413 if n > 0 else 400)
        try:
            b = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self.err("Geçersiz JSON")
        if not isinstance(b, dict):
            return self.err("nesne bekleniyor")
        ders, sid, L = b.get("code"), b.get("sid"), b.get("olcum")
        if not (isinstance(ders, str) and re.fullmatch(r"[A-Z0-9]{1,20}", ders) and isinstance(sid, str) and re.fullmatch(r"s_[0-9a-f]{4,40}", sid)):
            return self.err("geçersiz ders/öğrenci")
        if not isinstance(L, list) or not L or len(L) > 300 or not all(isinstance(o, dict) for o in L):
            return self.err("olcum: nesne dizisi bekleniyor (1-300)")
        with LOCK:
            var = kayit.ogrenci_var(KAYIT, ders, sid)
        if not var:
            return self.err("öğrenci bulunamadı", 404)
        klasor = os.path.join(TEST_DIR, "ders_olcum")
        os.makedirs(klasor, exist_ok=True)
        t = now()
        with TESTLOG_LOCK, open(os.path.join(klasor, f"{ders}_{sid}.jsonl"), "a", encoding="utf-8") as f:
            for o in L:
                f.write(json.dumps({"sunucuT": t, "sunucuSurum": SURUM, **o}, ensure_ascii=False) + "\n")
        self.send_json({"ok": True, "n": len(L)})

    def ders_veri(self):
        """Ders sırasında kare kare öznitelikler (static/kare_kayit.js) ve olay günlüğü (static/olay_gunlugu.js), ~10 sn'lik partiler:
        test_kayitlari/ders_kare/<DERS>_<sid>.jsonl ve ders_olay/<DERS>_<sid>.jsonl dosyalarına her parti bir satır olarak EKLENİR
        ({sunucuT, sunucuSurum, baslik, kareler} / {sunucuT, sunucuSurum, olaylar}). Ders bitmiş olabilir (son parti); öğrenci kayıtlı olmalı."""
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > DERS_VERI_MAX_BYTES:
            return self.err(f"geçersiz uzunluk (sınır {DERS_VERI_MAX_BYTES})", 413 if n > 0 else 400)
        try:
            b = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self.err("Geçersiz JSON")
        if not isinstance(b, dict):
            return self.err("nesne bekleniyor")
        ders, sid = b.get("code"), b.get("sid")
        if not (isinstance(ders, str) and re.fullmatch(r"[A-Z0-9]{1,20}", ders) and isinstance(sid, str) and re.fullmatch(r"s_[0-9a-f]{4,40}", sid)):
            return self.err("geçersiz ders/öğrenci")
        K, O, Bd, bas = b.get("kareler") or [], b.get("olaylar") or [], b.get("beden") or [], b.get("baslik")
        if not isinstance(K, list) or len(K) > 3000 or not all(isinstance(k, dict) for k in K):
            return self.err("kareler: nesne dizisi bekleniyor (en çok 3000)")
        if not isinstance(O, list) or len(O) > 10000 or not all(isinstance(o, list) and o for o in O):
            return self.err("olaylar: dizi dizisi bekleniyor (en çok 10000)")
        if not isinstance(Bd, list) or len(Bd) > 5000 or not all(isinstance(x, dict) for x in Bd):
            return self.err("beden: nesne dizisi bekleniyor (en çok 5000)")
        if not K and not O and not Bd:
            return self.err("boş parti")
        yedekten = b.get("yedekten") is True   # sayfa kapanırken tarayıcıda saklanıp sonra gönderilen parti (aynı kare iki kez gelebilir: ep ile ayıklanır)
        with LOCK:
            var = kayit.ogrenci_var(KAYIT, ders, sid)
        if not var:
            return self.err("öğrenci bulunamadı", 404)
        kare_yolu = os.path.join(TEST_DIR, "ders_kare", f"{ders}_{sid}.jsonl")
        if K and os.path.exists(kare_yolu) and os.path.getsize(kare_yolu) > DERS_VERI_DOSYA_MAX:
            return self.err(f"öğrenci kare dosyası sınırı aşıldı ({DERS_VERI_DOSYA_MAX} bayt)", 413)
        t = now()
        with TESTLOG_LOCK:
            for klasor, veri in (("ders_kare", {"baslik": bas if isinstance(bas, dict) else None, "kareler": K} if K else None),
                                 ("ders_olay", {"olaylar": O} if O else None),
                                 ("ders_beden", {"beden": Bd} if Bd else None)):
                if veri is None:
                    continue
                yol = os.path.join(TEST_DIR, klasor)
                os.makedirs(yol, exist_ok=True)
                with open(os.path.join(yol, f"{ders}_{sid}.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"sunucuT": t, "sunucuSurum": SURUM, **({"yedekten": True} if yedekten else {}), **veri},
                                       ensure_ascii=False) + "\n")
        with LOCK:
            s = CLASSES.get(ders, {}).get("students", {}).get(sid)
            if s is not None:
                veri_durum_guncelle(s, t, K, O, Bd, bas, yedekten)
        self.send_json({"ok": True, "kare": len(K), "olay": len(O), "beden": len(Bd)})

    def teacher_ok(self, cls, key):
        return bool(key) and secrets.compare_digest(str(key).encode("utf-8"), cls["teacher_key"].encode("utf-8"))

    def admin_ok(self, q):
        """Yönetici erişimi: yerel istemci VE doğru anahtar (X-Admin-Key başlığı ya da ?admin=)."""
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return False
        anahtar = self.headers.get("X-Admin-Key") or q.get("admin") or ""
        return bool(anahtar) and secrets.compare_digest(anahtar.encode("utf-8"), yonetici_anahtari().encode("utf-8"))

    def gorsel_yetkili(self, cls_code, q):
        """Materyal görseli okuma yetkisi: öğretmen anahtarı ya da yerel yönetici anahtarı (?admin=)."""
        if self.admin_ok(q):
            return True
        cls = load_class(cls_code)
        return bool(cls) and self.teacher_ok(cls, q.get("key"))

    def admin_get(self, yol, q):
        if not self.admin_ok(q):
            return self.err("Yetkisiz", 403)
        if yol == "ekranlar":
            return self.send_json(EKRANLAR.ozet())
        if yol == "kalite_esik":
            return self.send_json(yonetim.KALITE_ESIK)
        if yol == "bakis_testleri":
            return self.send_json(gl_oturumlar())
        if yol == "bakis_dosya":
            ad = os.path.basename(q.get("ad", ""))
            yolu = os.path.join(TEST_DIR, ad)
            if not re.fullmatch(r"[\w.-]{1,120}\.json", ad) or not os.path.isfile(yolu):
                return self.err("Dosya bulunamadı", 404)
            with open(yolu, "rb") as f:
                return self.send_dosya(f.read(), "application/json", ad)
        if yol == "veri_paketi":
            return self.send_dosya(veri_paketi(), "application/zip", time.strftime("dersnabzi_veri_%Y%m%d_%H%M.zip"))
        if yol == "odak":   # 14.12: ODAK modeli eğitim sürümleri (odak_egit.py yazar); yoksa boş liste (uydurma yok)
            return self.send_json(odak_egitimleri())
        # 14.12: "veri_seti" listede yoktu, Derin öğrenme sayfası 404 alıyordu
        if yol not in ("dersler", "ders", "ogrenci", "karsilastirma", "katilimcilar", "csv", "ogretmenler", "kalibrasyonlar", "veri_seti"):
            return self.err("Bulunamadı", 404)
        # Yönetim okumaları LOCK almaz: istek başına salt okunur bağlantı (WAL), canlı dersi dondurmaz
        try:
            con = kayit_okuma()
        except sqlite3.Error:
            return self.err("Kayıt okunamadı", 503)
        try:
            return self._admin_oku(con, yol, q)
        finally:
            con.close()

    def _admin_oku(self, con, yol, q):
        if yol == "dersler":
            return self.send_json(yonetim.dersler(con, q.get("ara") or None, q.get("bas") or None, q.get("bit") or None,
                                                  q.get("ogretmen") or None))
        if yol == "ogretmenler":
            return self.send_json(kayit.ogretmenler(con))
        if yol == "kalibrasyonlar":
            return self.send_json(yonetim.kalibrasyonlar(con, q.get("ogretmen") or None))
        if yol == "ders":
            r = yonetim.ders(con, q.get("code", "").upper(), test_dir=TEST_DIR)
            return self.send_json(r) if r is not None else self.err("Ders bulunamadı", 404)
        if yol == "ogrenci":
            r = yonetim.ogrenci(con, q.get("code", "").upper(), q.get("sid", ""), test_dir=TEST_DIR)
            return self.send_json(r) if r is not None else self.err("Öğrenci bulunamadı", 404)
        if yol == "karsilastirma":
            d = [x.strip().upper() for x in q.get("dersler", "").split(",") if x.strip()]
            return self.send_json(yonetim.karsilastirma(con, d or None))
        if yol == "katilimcilar":
            return self.send_json(kayit.katilimcilar(con))
        if yol == "veri_seti":   # 09.12: derin öğrenme sayfası (ilk çağrı büyük kare dosyalarını tarar; sonra önbellek)
            return self.send_json(veri_seti.ozet(con, TEST_DIR))
        if yol == "csv":
            tur, code = q.get("tur", "uzun"), q.get("code", "").upper()
            if tur == "ham":
                if not code:
                    return self.err("ham CSV için code gerekli")
                metin = yonetim.csv_ham(con, code)
            elif tur == "uzun":
                metin = yonetim.csv_uzun(con, [code] if code else None)
            else:
                return self.err("Geçersiz tur")
            veri = ("﻿" + metin).encode("utf-8")
            ad = "dersnabzi_%s%s.csv" % (tur, "_" + re.sub(r"[^A-Z0-9_-]", "", code) if code else "")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % ad)
            self.send_header("Content-Length", str(len(veri)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return self.wfile.write(veri)
        return self.err("Bulunamadı", 404)

    def admin_ogretmen(self, b):
        """Öğretmen ekle (id yoksa) ya da güncelle (ad, e-posta, kurum, not, aktif)."""
        if not self.admin_ok({}):
            return self.err("Yetkisiz", 403)
        try:
            if b.get("id"):
                kayit.ogretmen_guncelle(KAYIT, str(b["id"]), b)
                return self.send_json({"id": b["id"]})
            return self.send_json({"id": kayit.ogretmen_ekle(KAYIT, b)})
        except KeyError:
            return self.err("Öğretmen bulunamadı", 404)
        except ValueError as e:
            return self.err(str(e), 400)

    def ekran_kayit(self, b):
        """Laboratuvar betiği (araclar/ekran_kaydet.ps1): bu bilgisayarın monitörleri (EDID adı, mm, doğal çözünürlük)."""
        M = b.get("monitorler")
        if not isinstance(M, list) or len(M) > 8:
            return self.err("monitorler listesi bekleniyor")
        return self.send_json({"kaydedilen": EKRANLAR.bilgisayar_yaz(self.client_address[0], b.get("bilgisayar"), M)})

    def admin_ekran(self, b):
        """Yönetici: monitör modelinin boyu (inç) ya da silme."""
        if not self.admin_ok({}):
            return self.err("Yetkisiz", 403)
        if b.get("sil"):
            return self.send_json({"silindi": EKRANLAR.model_sil(b.get("ad"))})
        try:
            inc_deger = float(str(b.get("inc")).replace(",", "."))
        except ValueError:
            return self.err("İnç sayı olmalı")
        if not EKRANLAR.model_yaz(b.get("ad"), None, "yonetici", inc_deger):
            return self.err("Geçersiz ad ya da inç (5-120)")
        return self.send_json({"ok": True})

    def admin_odak_etkin(self, b):
        """Yönetici: ODAK etkin sürümü ({surum: N} ya da {surum: null} → son sürüme dön)."""
        if not self.admin_ok({}):
            return self.err("Yetkisiz", 403)
        if "surum" not in b:
            return self.err("surum alanı gerekli (sayı ya da null)")
        st, govde = odak_etkin_ayarla(b["surum"])
        return self.send_json(govde, st)

    def admin_katilimci(self, b):
        if not self.admin_ok({}):
            return self.err("Yetkisiz", 403)
        try:
            kod = kayit.katilimci_ekle(KAYIT, str(b.get("kod") or ""))
        except ValueError as e:
            return self.err(str(e), 400)
        return self.send_json({"kod": kod})

    def materials_list(self, q):
        with LOCK:
            cls = CLASSES.get(q.get("code", "").upper())
            if not cls or cls["ended"]:
                return self.err("Sınıf bulunamadı", 404)
            if not self.teacher_ok(cls, q.get("key")):
                return self.err("Yetkisiz", 403)
            lst = [{"id": m["id"], "idx": m["idx"], "name": m["name"], "kind": m["kind"],
                    "hasImage": bool(m["image_path"])} for m in kayit.materyaller(KAYIT, cls["code"])]
            return self.send_json({"materials": lst, "active": kayit.aktif_materyal(KAYIT, cls["code"])})

    def material_image(self, q):
        code = q.get("code", "").upper()
        with LOCK:
            if not self.gorsel_yetkili(code, q):
                return self.err("Yetkisiz", 403)
            try:
                mid = int(q.get("id", ""))
            except ValueError:
                return self.err("Geçersiz id")
            m = next((x for x in kayit.materyaller(KAYIT, code) if x["id"] == mid), None)
            full = os.path.normpath(os.path.join(DATA, m["image_path"])) if m and m["image_path"] else None
            base = os.path.normpath(os.path.join(DATA, "materyaller"))
        # Dosya LOCK dışında okunur (büyük görsel canlı dersi bekletmesin)
        try:
            if not full or os.path.commonpath([full, base]) != base or not os.path.isfile(full):
                return self.err("Görsel yok", 404)
            with open(full, "rb") as f:
                data = f.read()
        except (OSError, ValueError):
            return self.err("Görsel yok", 404)
        self.send_response(200)
        self.send_header("Content-Type", "image/png" if full.endswith(".png") else "image/jpeg")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def material_upload(self, q):
        """POST /api/material?code=&key=&name=&kind= ; gövde = PNG/JPEG baytları (boş = görselsiz). En çok 10 MB."""
        q = {k: v[0] for k, v in q.items()}
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > MATERYAL_MAX:
            self.close_connection = True          # gövde okunmadı; bağlantı yeniden kullanılmasın
            return self.err("Görsel en çok 10 MB olabilir", 413)
        raw = self.rfile.read(n) if n else b""
        with LOCK:
            cls = CLASSES.get(q.get("code", "").upper())
            if not cls or cls["ended"]:
                return self.err("Sınıf bulunamadı", 404)
            if not self.teacher_ok(cls, q.get("key")):
                return self.err("Yetkisiz", 403)
            name = (q.get("name") or "").strip()[:80]
            if not name:
                return self.err("Materyal adı gerekli")
            ext = None
            if raw:
                if raw.startswith(b"\x89PNG\r\n\x1a\n"):
                    ext = "png"
                elif raw.startswith(b"\xff\xd8\xff"):
                    ext = "jpg"
                else:
                    return self.err("Yalnız PNG veya JPEG", 415)
            try:
                mid = kayit.materyal_ekle(KAYIT, cls["code"], name, q.get("kind", ""))
            except ValueError as e:
                return self.err(str(e))
            if ext:
                rel = "materyaller/%s/%d.%s" % (cls["code"], mid, ext)
                os.makedirs(os.path.join(DATA, "materyaller", cls["code"]), exist_ok=True)
                with open(os.path.join(DATA, rel), "wb") as f:
                    f.write(raw)
                kayit.materyal_gorsel(KAYIT, mid, rel)
            return self.send_json({"id": mid})

    # GET
    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/saglik":
            yanit = {"ok": True, "surum": 1}
            oturum = os.environ.get("DERSNABZI_OTURUM", "")
            if oturum:
                yanit["oturum"] = oturum   # masaüstü uygulaması kendi başlattığı süreci tanısın diye (yalnız yankı)
            return self.send_json(yanit)
        if u.path == "/api/ekran":
            # bakış testi: bu bilgisayarın (IP) ya da tarayıcının verdiği monitör adının fiziksel boyu; bilinmiyorsa null
            try:
                px = [float(q["w"]), float(q["h"])] if q.get("w") and q.get("h") else None
            except ValueError:
                px = None
            return self.send_json({"ekran": EKRANLAR.bul(self.client_address[0], q.get("ad") or None, px)})
        if u.path == "/api/adres":
            return self.send_json({"ipler": yerel_ipler(), "https_port": _PORTLAR["https"], "http_port": _PORTLAR["http"]})
        if u.path == "/api/stream":
            return self.stream(q)
        if u.path == "/api/report":
            with LOCK:
                cls = load_class(q.get("code", "").upper())
                if not cls:
                    return self.err("Sınıf bulunamadı", 404)
                if not self.teacher_ok(cls, q.get("key")):
                    return self.err("Yetkisiz", 403)
                return self.send_json(build_report(cls))
        if u.path == "/api/student":
            with LOCK:
                cls = load_class(q.get("code", "").upper())
                if not cls:
                    return self.err("Sınıf bulunamadı", 404)
                if not self.teacher_ok(cls, q.get("key")):
                    return self.err("Yetkisiz", 403)
                s = cls["students"].get(q.get("id", ""))
                if not s:
                    return self.err("Öğrenci bulunamadı", 404)
                return self.send_json(ogrenci_ayrinti(s, now(), cls["code"]))
        if u.path.startswith("/api/admin/"):
            return self.admin_get(u.path[len("/api/admin/"):], q)
        if u.path == "/api/testlog/export.csv":
            # Yalnız bu bilgisayardan (test kayıtları cihaz/yüz ölçüleri içerir)
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self.err("Yalnız yerelden", 403)
            kind = q.get("kind", "methods")
            text = gl_csv(kind)
            if text is None:
                return self.err("kind: sessions | gaze | head | mouse | methods | phases | session_stats")
            body = ("\ufeff" + text).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="bakis_testi_{kind}.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/materials":
            return self.materials_list(q)
        if u.path == "/api/material/image":
            return self.material_image(q)
        if u.path == "/api/teachers":
            # Öğretmen girişi henüz yok: ders başlatma formundaki seçim için yalnız aktif öğretmenlerin adı
            with LOCK:
                return self.send_json([{"id": t["id"], "name": t["name"]} for t in kayit.ogretmenler(KAYIT, yalniz_aktif=True)])
        if u.path == "/api/class":
            with LOCK:
                cls = load_class(q.get("code", "").upper())
                if not cls:
                    return self.err("Sınıf bulunamadı", 404)
                return self.send_json({"code": cls["code"], "name": cls["name"], "topic": cls["topic"],
                                       "ended": cls["ended"]})
        return self.static(u.path)

    def do_HEAD(self):
        self.static(urlparse(self.path).path, head=True)

    def static(self, path, head=False):
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
        try:
            inside = os.path.commonpath([full, STATIC]) == STATIC  # "static_x" gibi komşu klasörler dışarıda kalır
        except ValueError:                                          # farklı sürücü (ör. "C:/...") verilirse
            inside = False
        if not inside or not os.path.isfile(full):
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", CTYPES.get(os.path.splitext(full)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        # Model dosyaları (MB'larca, değişmez) tarayıcıda kalıcı önbelleğe alınır; diğerleri her açılışta tazelenir
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if path.startswith("/models/") else "no-cache")
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def stream(self, q):
        code = q.get("code", "").upper()
        role = q.get("role")
        with LOCK:
            cls = CLASSES.get(code)
            if not cls:
                return self.err("Sınıf bulunamadı", 404)
            if role == "teacher":
                if not self.teacher_ok(cls, q.get("key")):
                    return self.err("Yetkisiz", 403)
                sid = None
            elif role == "student":
                sid = q.get("sid")
                if sid not in cls["students"]:
                    return self.err("Öğrenci bulunamadı", 404)
            else:
                return self.err("Geçersiz rol")
            client = {"role": role, "sid": sid, "q": queue.Queue(maxsize=500)}
            cls["clients"].append(client)
            t = now()
            if role == "teacher":
                first = [snapshot(cls, t), {"type": "history", "alerts": cls["alerts"][-30:],
                                            "chat": cls["chat"][-100:]}]
            else:
                s = cls["students"][sid]
                first = [{"type": "welcome", "name": s["name"], "cls": {"name": cls["name"],
                          "topic": cls["topic"], "ended": cls["ended"], "live": cls.get("live", False)},
                          "chat": cls["chat"][-100:],
                          "announce": cls.get("announce"), "hand": s["hand"]}]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True
        try:
            for m in first:
                self.wfile.write(b"data: " + json.dumps(m, ensure_ascii=False).encode() + b"\n\n")
            self.wfile.flush()
            while True:
                try:
                    m = client["q"].get(timeout=15)
                    self.wfile.write(b"data: " + json.dumps(m, ensure_ascii=False).encode() + b"\n\n")
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            with LOCK:
                if client in cls["clients"]:
                    cls["clients"].remove(client)

    # POST
    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/testlog":
            return self.test_log()
        if u.path == "/api/testlog-isi":
            return self.test_log_isi()
        if u.path == "/api/testlog-kare":
            return self.test_log_kare()
        if u.path == "/api/ders-veri":
            return self.ders_veri()
        if u.path == "/api/olcum":
            return self.ders_olcum()
        if u.path == "/api/material":
            return self.material_upload(parse_qs(u.query))
        try:
            b = self.body()
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self.err("Geçersiz JSON")
        routes = {"/api/class": self.create_class, "/api/join": self.join,
                  "/api/metrics": self.metrics, "/api/event": self.event,
                  "/api/admin/katilimci": self.admin_katilimci, "/api/ekran-kayit": self.ekran_kayit, "/api/admin/ekran": self.admin_ekran, "/api/admin/ogretmen": self.admin_ogretmen,
                  "/api/admin/odak_etkin": self.admin_odak_etkin}
        fn = routes.get(u.path)
        if not fn:
            return self.err("Bulunamadı", 404)
        with LOCK:
            try:
                return fn(b)
            except (TypeError, ValueError, KeyError, AttributeError):
                # ör. liste olarak gönderilen sid, sayı olmayan count: işleyici çökmesin
                return self.err("Geçersiz istek")

    def create_class(self, b):
        name = str(b.get("name") or "").strip()[:80] or "Adsız ders"
        topic = str(b.get("topic") or "").strip()[:120]
        tid = str(b.get("teacher_id") or "")[:20]
        tid = tid if kayit.ogretmen_aktif(KAYIT, tid) else None   # öğretmen girişi yok: seçilen öğretmen yalnız etiket
        code = new_code()
        t = now()
        CLASSES[code] = {"code": code, "name": name, "topic": topic, "teacher_key": secrets.token_urlsafe(18), "teacher_id": tid,
                         "created": t, "ended": None, "students": {}, "timeline": [], "chat": [],
                         "alerts": [], "alert_marks": {}, "clients": [], "announce": None,
                         "reaction_counts": {}, "topic_log": [{"t": t, "topic": topic}] if topic else []}
        ensure_gaze_fields(CLASSES[code])
        persist(CLASSES[code])
        kayit.ders_ekle(KAYIT, code, name, topic, t, tid)
        self.send_json({"code": code, "key": CLASSES[code]["teacher_key"]})

    def join(self, b):
        cls = CLASSES.get(str(b.get("code") or "").upper().strip())
        if not cls:
            return self.err("Bu kodla aktif bir ders bulunamadı.", 404)
        if cls["ended"]:
            return self.err("Bu ders sona ermiş.", 410)
        name = str(b.get("name") or "").strip()[:40]
        if not name:
            return self.err("İsim gerekli.")
        onay = temiz_onay(b.get("onay"))
        if not onay:
            return self.err("Katılım için bilgilendirme metnini okuyup onaylamanız gerekir.")
        pcode = str(b.get("pcode") or "").strip().upper() or None
        if pcode and not re.match(r"^[A-Z0-9_-]{1,20}$", pcode):
            return self.err("Katılımcı kodu yalnız harf, rakam, - ve _ içerebilir (en çok 20).")
        sid = b.get("sid")
        if sid in cls["students"] and cls["students"][sid]["name"] == name:
            st = cls["students"][sid]
            out = {"sid": sid, "name": st["name"]}
            if pcode:   # yeniden katılımda verilen kod eksik kodu doldurur (joined değişmez)
                st["pcode"] = pcode
                if not kayit.katilimci_var(KAYIT, pcode):
                    out["kodBilinmiyor"] = True
            kayit.ogrenci_ekle(KAYIT, cls["code"], sid, st["name"], pcode, st.get("joined"),
                               bool(st.get("demo")), *onay)
            return self.send_json(out)
        sid = "s_" + secrets.token_hex(6)
        cls["students"][sid] = make_student(sid, name, pcode=pcode)
        kayit.ogrenci_ekle(KAYIT, cls["code"], sid, name, pcode, cls["students"][sid]["joined"], False, *onay)
        out = {"sid": sid, "name": name}
        if pcode and not kayit.katilimci_var(KAYIT, pcode):
            out["kodBilinmiyor"] = True
        self.send_json(out)

    def metrics(self, b):
        cls = CLASSES.get(str(b.get("code") or "").upper())
        if not cls or cls["ended"]:
            return self.err("Ders aktif değil", 410)
        s = cls["students"].get(b.get("sid"))
        if not s:
            return self.err("Öğrenci bulunamadı", 404)
        # 09.12 (yalan veri yok): yüz yokken ya da değer gelmediyse enerji ve duygu boş (None); 0 ya da "notr" uydurulmaz
        yuz = bool(b.get("face"))
        en = b.get("energy")
        energy = clamp(en) if yuz and isinstance(en, (int, float)) and not isinstance(en, bool) else None
        emotion = b.get("emotion") if yuz and b.get("emotion") in EMOTIONS else None
        m = {"attention": clamp(b.get("attention")), "energy": energy, "emotion": emotion,
             # 10.12 (kullanıcı kararı): yüz yokken "ekrana bakmıyor" bilinemez; 0 (bakıyor) yerine boş (None)
             "face": yuz, "lookingAway": bool(b.get("lookingAway")) if yuz else None,
             "eyesClosed": bool(b.get("eyesClosed")), "tabHidden": bool(b.get("tabHidden")),
             "odakYok": bool(b.get("odakYok"))}   # pencere odakta değil (başka uygulama/pencere; sekme görünür olabilir)
        hse = temiz_hse(b.get("hse"))
        if hse:
            m["hse"] = hse
        e = b.get("ekran")
        if isinstance(e, dict):   # tarayıcı/ekran boyutu (yalnızca sayılar, sınırlı)
            s["ekran"] = {k: int(clamp(e.get(k) or 0, 0, 20000)) for k in ("sw", "sh", "vw", "vh")}
            s["ekran"].update(dpr=round(clamp(e.get("dpr") or 1, 0.25, 8), 2), fs=bool(e.get("fs")), mobil=bool(e.get("mobil")))
        t = now()
        parsed = parse_gaze(b.get("gaze"))
        record_metrics(cls, s, m, t, parsed)
        row = {"attention": m["attention"], "energy": m["energy"], "emotion": emotion, "face": int(m["face"]),
               "away": int(m["lookingAway"]) if m["lookingAway"] is not None else None, "eyes_closed": int(m["eyesClosed"]), "tab_hidden": int(m["tabHidden"])}
        row.update(kayit_bakis(b.get("gaze"), parsed))
        row["ham"] = temiz_ham(b.get("ham"))   # isteğe bağlı; yoksa/bozuksa NULL, ölçüm yine kaydedilir
        s["bakis_durum"] = (row["ham"] or {}).get("bakisDurum")   # 14.12: öğretmen panelinde ısı/bölge boşsa nedeni
        if hse:   # HSEmotion sonucu (temiz_hse doğruladı) kalıcı kayda da girer (önceden yalnız canlı görünümdeydi); ham yoksa tek başına
            row["ham"] = {**(row["ham"] or {}), "hse": hse}
        kayit.ornek_ekle(KAYIT, cls["code"], s["id"], t, row)
        kur = temiz_kurulum(b.get("kurulum"))
        if kur:
            kayit.kurulum_ekle(KAYIT, cls["code"], s["id"], t, kur)
            s["kurulum"] = kur
        kal = b.get("kal")
        if isinstance(kal, dict) and len(json.dumps(kal)) <= 20000 and (
                kal.get("at") is None or (isinstance(kal["at"], (int, float)) and not isinstance(kal["at"], bool))):
            kayit.kalibrasyon_ekle(KAYIT, cls["code"], s["id"], t, kal)
            s["kal"] = kal_ozet(kal, t)
        self.send_json({"ok": True})

    def event(self, b):
        cls = CLASSES.get(str(b.get("code") or "").upper())
        if not cls:
            return self.err("Sınıf bulunamadı", 404)
        typ = b.get("type")
        t = now()
        is_teacher = self.teacher_ok(cls, b.get("key"))
        s = cls["students"].get(b.get("sid")) if b.get("sid") else None
        if not is_teacher and not s:
            return self.err("Yetkisiz", 403)
        if cls["ended"] and typ != "noop":
            return self.err("Ders sona erdi", 410)

        if typ == "chat":
            text = str(b.get("text") or "").strip()[:500]
            if not text:
                return self.err("Boş mesaj")
            msg = {"t": t, "role": "teacher" if is_teacher and not s else "student",
                   "name": "Öğretmen" if is_teacher and not s else s["name"], "text": text}
            cls["chat"].append(msg)
            if s:
                s["chat_count"] += 1
            kayit.olay_ekle(KAYIT, cls["code"], s["id"] if s else None, t, "chat", {"text": text})
            push(cls, {"type": "chat", "msg": msg})
        elif typ == "hand" and s:
            s["hand"] = bool(b.get("up"))
            if s["hand"]:
                s["hand_count"] += 1
            kayit.olay_ekle(KAYIT, cls["code"], s["id"], t, "hand", {"up": s["hand"]})
            push(cls, {"type": "hand", "id": s["id"], "name": s["name"], "up": s["hand"]}, role="teacher")
        elif typ == "reaction" and s:
            r = str(b.get("emoji") or "")[:8]
            if r not in ("👍", "❓", "🐢", "🎉", "💡"):
                return self.err("Geçersiz tepki")
            s["reactions"] += 1
            cls["reaction_counts"][r] = cls["reaction_counts"].get(r, 0) + 1
            el = b.get("how") == "el"   # 14.12: kamerada el işaretiyle mi (👍/👎) düğmeyle mi
            gec = b.get("gecikme") if isinstance(b.get("gecikme"), int) and not isinstance(b.get("gecikme"), bool) else None
            kayit.olay_ekle(KAYIT, cls["code"], s["id"], t, "reaction", {"emoji": r, "how": "el" if el else "tik", "gecikme": gec})
            push(cls, {"type": "reaction", "emoji": r, "name": s["name"], "how": "el" if el else "tik", "gecikme": gec}, role="teacher")
        elif typ == "yardim" and s:
            # 14.12 (kullanıcı kararı): evrensel yardım işareti. YALNIZ öğretmene gider; öğrenciye ve diğer öğrencilere hiçbir şey
            # gönderilmez. Kalıcı kayda yazılır (ders, öğrenci, saat; "Gördüm" saati ayrıca). Aynı öğrencinin açık uyarısı varsa
            # yenisi eklenmez, saati güncellenir.
            Y = cls.setdefault("yardim", [])
            acik = next((y for y in Y if y["sid"] == s["id"] and not y["goruldu"]), None)
            if acik:
                acik["son"] = t; acik["n"] += 1
            else:
                acik = {"id": f"y{int(t * 1000)}", "sid": s["id"], "name": s["name"], "t": t, "son": t, "n": 1, "goruldu": None}
                Y.append(acik)
            kayit.olay_ekle(KAYIT, cls["code"], s["id"], t, "yardim", {"id": acik["id"]})
            push(cls, {"type": "yardim", "yardim": yardim_acik(cls)}, role="teacher")
        elif typ == "dikkat_cevap" and s:
            # 14.12: dikkat yoklaması cevabı (evet/hayir; cevapsız = None, uydurulmaz) yönetimde öğrencinin olaylarında görünsün
            cevap = b.get("cevap")
            if cevap not in ("evet", "hayir", None):
                return self.err("Geçersiz cevap")
            ms = b.get("ms")
            ms = int(ms) if isinstance(ms, (int, float)) and not isinstance(ms, bool) and 0 <= ms <= 600000 else None
            kayit.olay_ekle(KAYIT, cls["code"], s["id"], t, "dikkat_cevap", {"cevap": cevap, "ms": ms})
        elif typ == "uygunsuz" and s:
            # 14.12 (kullanıcı kararı): kamerada orta parmak. Her seferinde kalıcı kayda yazılır; aynı öğrencide bu derste
            # UYGUNSUZ_ESIK'ten fazla olursa (4. ve sonrası) öğretmene kaçıncı olduğuyla gider.
            s["uygunsuz_n"] = s.get("uygunsuz_n", 0) + 1
            kayit.olay_ekle(KAYIT, cls["code"], s["id"], t, "uygunsuz", {"hareket": "orta_parmak", "n": s["uygunsuz_n"]})
            if s["uygunsuz_n"] > UYGUNSUZ_ESIK:
                push(cls, {"type": "uygunsuz", "name": s["name"], "n": s["uygunsuz_n"]}, role="teacher")
        elif typ == "poll_answer" and s:
            # 14.12: evet/hayır sorusuna cevap (baş hareketi ya da düğme). Soru açık değilse ya da süresi dolduysa reddedilir;
            # öğrenci cevabını değiştirebilir (son cevap sayılır).
            p = cls.get("poll")
            if not p or b.get("id") != p["id"] or t > p["until"]:
                return self.err("Açık soru yok", 409)
            cevap, nasil = b.get("answer"), b.get("how")
            if cevap not in ("evet", "hayir") or nasil not in ("bas", "tik"):
                return self.err("Geçersiz cevap")
            p["answers"][s["id"]] = {"answer": cevap, "how": nasil, "t": t}
            kayit.olay_ekle(KAYIT, cls["code"], s["id"], t, "poll_answer", {"id": p["id"], "answer": cevap, "how": nasil})
            push(cls, {"type": "poll", "poll": poll_ozet(cls, t)}, role="teacher")
        elif typ == "signal":
            # WebRTC sinyalleşmesi (offer/answer/ICE/ready). İçerik sunucuda yorumlanmaz.
            data = b.get("data")
            if not isinstance(data, dict):
                return self.err("Geçersiz sinyal")
            if s:          # öğrenci -> öğretmen
                push(cls, {"type": "signal", "from": s["id"], "name": s["name"], "data": data}, role="teacher")
            else:          # öğretmen -> öğrenci
                to = b.get("to")
                if to not in cls["students"]:
                    return self.err("Öğrenci bulunamadı", 404)
                push(cls, {"type": "signal", "data": data}, role="student", sid=to)
        elif not is_teacher:
            return self.err("Yetkisiz", 403)
        elif typ == "live":
            cls["live"] = bool(b.get("on"))
            push(cls, {"type": "live", "on": cls["live"]}, role="student")
        elif typ == "lower_hand":
            st = cls["students"].get(b.get("id"))
            if st:
                st["hand"] = False
                kayit.olay_ekle(KAYIT, cls["code"], st["id"], t, "lower_hand", None)
                push(cls, {"type": "hand_lowered"}, role="student", sid=st["id"])
        elif typ == "topic":
            cls["topic"] = str(b.get("topic") or "").strip()[:120]
            cls.setdefault("topic_log", []).append({"t": t, "topic": cls["topic"]})
            kayit.olay_ekle(KAYIT, cls["code"], None, t, "topic", {"topic": cls["topic"]})
            push(cls, {"type": "topic", "topic": cls["topic"]})
        elif typ == "yardim_goruldu":
            # Öğretmen yardım uyarısını gördü: kayda yazılır; öğrenciye GİZLİ ONAY gider (sıradan görünen bildirim, anlamı ders başında anlatılır)
            y = next((y for y in cls.get("yardim", []) if y["id"] == b.get("id")), None)
            if not y:
                return self.err("Uyarı bulunamadı", 404)
            if not y["goruldu"]:
                y["goruldu"] = t
                kayit.olay_ekle(KAYIT, cls["code"], y["sid"], t, "yardim_goruldu", {"id": y["id"]})
                push(cls, {"type": "bildirim", "text": YARDIM_ONAY_METNI}, role="student", sid=y["sid"])
            push(cls, {"type": "yardim", "yardim": yardim_acik(cls)}, role="teacher")
        elif typ == "poll":
            # 14.12: öğretmenin evet/hayır sorusu; POLL_SURE sn açık kalır
            soru = str(b.get("text") or "").strip()[:200] or "Takip ediyor musunuz?"
            cls["poll"] = {"id": f"p{int(t * 1000)}", "t": t, "until": t + POLL_SURE, "text": soru, "answers": {}}
            kayit.olay_ekle(KAYIT, cls["code"], None, t, "poll", {"id": cls["poll"]["id"], "text": soru, "sure": POLL_SURE})
            push(cls, {"type": "poll", "poll": {"id": cls["poll"]["id"], "text": soru, "sure": POLL_SURE}}, role="student")
            push(cls, {"type": "poll", "poll": poll_ozet(cls, t)}, role="teacher")
        elif typ == "dikkat_soru":
            # 14.12 (kullanıcı kararı): "az önce aklınız dersteydi mi?" yoklamasını öğretmen başlatır (kendiliğinden çıkmaz)
            kayit.olay_ekle(KAYIT, cls["code"], None, t, "dikkat_soru", {})
            push(cls, {"type": "dikkat_soru"}, role="student")
        elif typ == "announce":
            cls["announce"] = {"t": t, "text": str(b.get("text") or "").strip()[:300]}
            push(cls, {"type": "announce", "announce": cls["announce"]}, role="student")
        elif typ == "material":
            mid = b.get("id")
            if mid is not None and (isinstance(mid, bool) or mid not in
                                    [m["id"] for m in kayit.materyaller(KAYIT, cls["code"])]):
                return self.err("Materyal bulunamadı")
            kayit.materyal_sec(KAYIT, cls["code"], mid, t)
            kayit.olay_ekle(KAYIT, cls["code"], None, t, "material", {"id": mid})
            push(cls, {"type": "material", "active": mid}, role="teacher")
        elif typ == "demo":
            add_demo_students(cls, max(1, min(12, int(b.get("count") or 6))))
        elif typ == "end":
            cls["ended"] = t
            push(cls, {"type": "ended"})
            persist(cls)
            kayit.materyal_sec(KAYIT, cls["code"], None, t)   # açık materyal aralığı ders bitişinde kapanır
            kayit.ders_bitir(KAYIT, cls["code"], t)
            kayit.olay_ekle(KAYIT, cls["code"], None, t, "end", None)
        else:
            return self.err("Bilinmeyen olay")
        self.send_json({"ok": True})


def kayit_okuma():
    """DATA/dersler.db'ye salt okunur bağlantı (yönetim okumaları; LOCK gerekmez).
    Yazar bağlantı (KAYIT) WAL kipindedir: okuyucu yazmaları beklemez, yazmalar okuyucuyu beklemez."""
    uri = pathlib.Path(os.path.join(DATA, "dersler.db")).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def veri_klasoru_ayarla(yol):
    """--data: veri klasörünü değiştirir (yalnız başlangıçta çağrılır); KAYIT yeni klasördeki dersler.db ile açılır, yönetici anahtarı oradan okunur."""
    global DATA, KAYIT, TEST_DIR, GL_DB, _ADMIN_KEY
    yol = os.path.abspath(yol)
    os.makedirs(yol, exist_ok=True)
    with _ADMIN_LOCK:
        DATA = yol
        eski = KAYIT
        KAYIT = kayit.ac(os.path.join(yol, "dersler.db"))
        TEST_DIR = os.path.join(yol, "test_kayitlari")
        GL_DB = os.path.join(TEST_DIR, "gazelab.db")
        _ADMIN_KEY = None
        try:
            eski.close()
        except Exception:
            pass


def _ust_surec_izle(kapat=None, bekleme=2.0):
    """Masaüstü uygulaması (DERSNABZI_OTURUM verilir) sunucuyu stdin borusuyla başlatır.
    Electron ana süreci ölürse boru kapanır (EOF): sunucu yetim kalmasın diye süreç sonlanır.
    Önce kısa bir düzenli kapanış denenir (kapat), en geç `bekleme` saniye sonra os._exit.
    Tarayıcı kullanımında (ortam değişkeni yok) hiçbir şey yapmaz."""
    if not os.environ.get("DERSNABZI_OTURUM") or sys.stdin is None:
        return None

    def izle():
        try:
            try:
                kaynak = getattr(sys.stdin, "buffer", sys.stdin)
                while kaynak.read(4096):
                    pass
            except Exception:
                pass
            # Electron ölünce stdout/stderr boruları da kapanır: yazma hatası çıkışı engellememeli.
            try:
                print("Uygulama kapandı (stdin kapandı); sunucu sonlanıyor.")
            except BaseException:
                pass
            if kapat is not None:
                try:
                    t = threading.Thread(target=kapat, daemon=True)
                    t.start()
                    t.join(bekleme)
                except BaseException:
                    pass
        finally:
            os._exit(0)

    t = threading.Thread(target=izle, name="ust-surec-izle", daemon=True)
    t.start()
    return t


def _aktif_dersleri_kaydet():
    with LOCK:
        for cls in CLASSES.values():
            if not cls["ended"]:
                persist(cls)


_PORTLAR = {"http": None, "https": None}   # main() doldurur; /api/adres okur


def yerel_ipler():
    """Bu bilgisayarın IPv4 adresleri (döngü/169.254 hariç). Ağa paket göndermez."""
    adaylar = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))   # UDP connect: yalnız yönlendirme tablosuna bakar
            adaylar.append(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        for bilgi in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            adaylar.append(bilgi[4][0])
    except OSError:
        pass
    sonuc = []
    for ip in adaylar:
        if ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0" or ip in sonuc:
            continue
        sonuc.append(ip)
    return sonuc


def main():
    ap = argparse.ArgumentParser(description="DersNabzı sunucusu")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    # İsteğe bağlı HTTPS dinleyicisi (aynı süreç, aynı ders durumu). Telefon/başka cihaz kamerası için
    # tarayıcı güvenli adres ister. Ör: --https-port 8443 --cert yerel_ssl/sertifika.pem --key yerel_ssl/anahtar.pem
    ap.add_argument("--https-port", type=int, default=0)
    ap.add_argument("--https-host", default="0.0.0.0")
    ap.add_argument("--cert", default="")
    ap.add_argument("--key", default="")
    ap.add_argument("--data", default="", help="veri klasörü (varsayılan: uygulama klasörü/data)")
    a = ap.parse_args()
    if a.data:
        veri_klasoru_ayarla(a.data)
    try:
        sys.stdout.reconfigure(line_buffering=True)   # loglar anında görünsün
    except AttributeError:
        pass
    restore_active()
    yonetici_anahtari()   # başlangıçta üret/yaz; konsolda görünsün
    threading.Thread(target=ticker, daemon=True).start()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    _PORTLAR["http"] = srv.server_address[1]
    _ust_surec_izle(_aktif_dersleri_kaydet)
    print(f"DersNabzı çalışıyor: http://{'localhost' if a.host in ('127.0.0.1', '0.0.0.0') else a.host}:{a.port}")
    if a.https_port:
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(a.cert, a.key)
        hs = ThreadingHTTPServer((a.https_host, a.https_port), Handler)
        hs.daemon_threads = True
        hs.socket = ctx.wrap_socket(hs.socket, server_side=True)
        _PORTLAR["https"] = hs.server_address[1]
        threading.Thread(target=hs.serve_forever, daemon=True).start()
        print(f"HTTPS de açık: https://{a.https_host}:{a.https_port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nKapatılıyor…")
        _aktif_dersleri_kaydet()


if __name__ == "__main__":
    main()
