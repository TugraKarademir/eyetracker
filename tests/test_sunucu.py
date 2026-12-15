import contextlib
import io
import gzip
import json
import subprocess
import sys
import os
import struct
import shutil
import sqlite3
import tempfile
import threading
import unittest
import unittest.mock
import urllib.request
import zlib
from http.server import ThreadingHTTPServer

import kayit
import server


def basla():
    """Test sunucusu: geçici DATA ve içinde dersler.db (yönetim okumaları dosyayı salt okunur açar).
    Gerçek data/ klasörüne dokunmaz. (base_url, kapat) döner."""
    eski_data = server.DATA
    gecici = tempfile.mkdtemp()
    server.DATA = gecici
    server.KAYIT = kayit.ac(os.path.join(gecici, "dersler.db"))
    eski_ekran, server.EKRANLAR = server.EKRANLAR, server.ekranlar.Ekranlar(os.path.join(gecici, "ekranlar.json"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def kapat():
        httpd.shutdown()
        httpd.server_close()
        server.KAYIT.close()
        server.DATA = eski_data
        server.EKRANLAR = eski_ekran
        shutil.rmtree(gecici, ignore_errors=True)
    return "http://127.0.0.1:%d" % httpd.server_address[1], kapat


ONAY = {"surum": "2026-11-25", "t": 0}   # KVKK onayı: /api/join onaysız 400 döner


def post(base, yol, govde):
    r = urllib.request.Request(base + yol, json.dumps(govde).encode(),
                               {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as f:
            return f.status, json.loads(f.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


class SunucuAdres(unittest.TestCase):
    def test_adres_bicimi(self):
        base, kapat = basla()
        self.addCleanup(kapat)
        with urllib.request.urlopen(base + "/api/adres") as f:
            r = json.loads(f.read())
        self.assertIsInstance(r["ipler"], list)
        for ip in r["ipler"]:
            self.assertRegex(ip, r"^\d+\.\d+\.\d+\.\d+$")
            self.assertFalse(ip.startswith(("127.", "169.254.")))
        self.assertIn("https_port", r)
        self.assertIn("http_port", r)
        self.assertTrue(r["https_port"] is None or isinstance(r["https_port"], int))


class SunucuKayit(unittest.TestCase):
    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)

    def ders(self):
        _, r = post(self.base, "/api/class", {"name": "T"})
        return r["code"], r["key"]

    def test_ders_olusunca_kayda_girer(self):
        kod, _ = self.ders()
        self.assertIsNotNone(server.KAYIT.execute(
            "SELECT 1 FROM lessons WHERE code=?", (kod,)).fetchone())

    def test_join_pcode_saklanir(self):
        kayit.katilimci_ekle(server.KAYIT, "P01")
        kod, _ = self.ders()
        _, r = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "pcode": "p01"})
        self.assertNotIn("kodBilinmiyor", r)
        row = server.KAYIT.execute("SELECT participant_code FROM students WHERE sid=?",
                                   (r["sid"],)).fetchone()
        self.assertEqual(row[0], "P01")

    def test_join_bilinmeyen_kod_uyari(self):
        kod, _ = self.ders()
        _, r = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "pcode": "X9"})
        self.assertTrue(r["kodBilinmiyor"])
        self.assertEqual(server.KAYIT.execute(
            "SELECT COUNT(*) FROM students").fetchone()[0], 1)

    def test_gecersiz_kod_400(self):
        kod, _ = self.ders()
        st, _ = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "pcode": "a b!"})
        self.assertEqual(st, 400)

    def test_yeniden_katilim_tek_satir(self):
        kod, _ = self.ders()
        _, r = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "pcode": "X9"})
        post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "sid": r["sid"], "pcode": "X9"})
        self.assertEqual(server.KAYIT.execute(
            "SELECT COUNT(*) FROM students").fetchone()[0], 1)

    def test_restore_katilimci_kodunu_korur(self):
        kayit.katilimci_ekle(server.KAYIT, "P01")
        kod, _ = self.ders()
        _, r = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "pcode": "P01"})
        joined = server.KAYIT.execute("SELECT joined FROM students WHERE sid=?", (r["sid"],)).fetchone()[0]
        with server.LOCK:
            server.persist(server.CLASSES[kod])
        server.CLASSES.pop(kod)
        self.addCleanup(server.CLASSES.pop, kod, None)
        server.restore_active()
        row = server.KAYIT.execute("SELECT participant_code, joined FROM students WHERE sid=?",
                                   (r["sid"],)).fetchone()
        self.assertEqual(tuple(row), ("P01", joined))

    def test_restore_eski_json_kodu_silmez(self):
        # pcode alanı olmayan (düzeltmeden önceki) JSON: kayıttaki kod korunur
        kod, _ = self.ders()
        _, r = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "pcode": "P02"})
        with server.LOCK:
            del server.CLASSES[kod]["students"][r["sid"]]["pcode"]
            server.persist(server.CLASSES[kod])
        server.CLASSES.pop(kod)
        self.addCleanup(server.CLASSES.pop, kod, None)
        server.restore_active()
        self.assertEqual(server.KAYIT.execute("SELECT participant_code FROM students WHERE sid=?",
                                              (r["sid"],)).fetchone()[0], "P02")

    def test_yeniden_katilim_eksik_kodu_doldurur(self):
        kayit.katilimci_ekle(server.KAYIT, "P05")
        kod, _ = self.ders()
        _, r = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali"})
        joined = server.KAYIT.execute("SELECT joined FROM students WHERE sid=?", (r["sid"],)).fetchone()[0]
        _, r2 = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "sid": r["sid"], "pcode": "p05"})
        self.assertEqual(r2["sid"], r["sid"])
        self.assertNotIn("kodBilinmiyor", r2)
        row = server.KAYIT.execute("SELECT participant_code, joined FROM students WHERE sid=?",
                                   (r["sid"],)).fetchone()
        self.assertEqual(tuple(row), ("P05", joined))
        self.assertEqual(server.CLASSES[kod]["students"][r["sid"]]["pcode"], "P05")
        # kodsuz yeniden katılım kodu silmez; bilinmeyen kod uyarı verir
        post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "sid": r["sid"]})
        self.assertEqual(server.KAYIT.execute("SELECT participant_code FROM students WHERE sid=?",
                                              (r["sid"],)).fetchone()[0], "P05")
        _, r3 = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali", "sid": r["sid"], "pcode": "ZZ9"})
        self.assertTrue(r3["kodBilinmiyor"])

    def test_ders_bitince_ended(self):
        kod, key = self.ders()
        post(self.base, "/api/event", {"code": kod, "key": key, "type": "end"})
        self.assertIsNotNone(server.KAYIT.execute(
            "SELECT ended FROM lessons WHERE code=?", (kod,)).fetchone()[0])


def _png():
    def blok(t, d):
        c = zlib.crc32(t + d) & 0xFFFFFFFF
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", c)
    return (b"\x89PNG\r\n\x1a\n" + blok(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + blok(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + blok(b"IEND", b""))


PNG1 = _png()


def ham(base, yol, govde=b"", metod="POST"):
    r = urllib.request.Request(base + yol, govde, method=metod)
    try:
        with urllib.request.urlopen(r) as f:
            return f.status, f.read(), f.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


class SunucuMateryal(unittest.TestCase):
    setUp = SunucuKayit.setUp
    ders = SunucuKayit.ders

    def test_materyal_yukle_png(self):
        kod, key = self.ders()
        st, b, _ = ham(self.base, "/api/material?code=%s&key=%s&name=Slayt&kind=insan" % (kod, key), PNG1)
        self.assertEqual(st, 200)
        mid = json.loads(b)["id"]
        self.assertTrue(os.path.isfile(os.path.join(server.DATA, "materyaller", kod, "%d.png" % mid)))
        st, b, h = ham(self.base, "/api/material/image?code=%s&id=%d&key=%s" % (kod, mid, key), None, "GET")
        self.assertEqual((st, b, h["Content-Type"]), (200, PNG1, "image/png"))
        st, b, _ = ham(self.base, "/api/materials?code=%s&key=%s" % (kod, key), None, "GET")
        r = json.loads(b)
        self.assertEqual(r["materials"][0]["hasImage"], True)
        self.assertIsNone(r["active"])

    def test_materyal_gorseli_lock_disinda_okunur(self):
        kod, key = self.ders()
        _, b, _ = ham(self.base, "/api/material?code=%s&key=%s&name=S&kind=insan" % (kod, key), PNG1)
        mid = json.loads(b)["id"]
        gercek, kilitli = open, []

        def izle(yol, *a, **k):
            if str(yol).endswith("%d.png" % mid):
                kilitli.append(server.LOCK._is_owned())
            return gercek(yol, *a, **k)
        with unittest.mock.patch("builtins.open", izle):
            st, veri, _ = ham(self.base, "/api/material/image?code=%s&id=%d&key=%s" % (kod, mid, key), None, "GET")
        self.assertEqual((st, veri, kilitli), (200, PNG1, [False]))

    def test_materyal_gorselsiz(self):
        kod, key = self.ders()
        st, b, _ = ham(self.base, "/api/material?code=%s&key=%s&name=X&kind=diger" % (kod, key), b"")
        self.assertEqual(st, 200)
        _, b, _ = ham(self.base, "/api/materials?code=%s&key=%s" % (kod, key), None, "GET")
        self.assertFalse(json.loads(b)["materials"][0]["hasImage"])

    def test_materyal_yukle_reddeder(self):
        kod, key = self.ders()
        q = "/api/material?code=" + kod + "&key=%s&name=S&kind=%s"
        self.assertEqual(ham(self.base, q % ("yanlis", "insan"), PNG1)[0], 403)
        self.assertEqual(ham(self.base, q % (key, "foo"), PNG1)[0], 400)
        self.assertEqual(ham(self.base, q % (key, "insan"), b"merhaba")[0], 415)
        self.assertEqual(ham(self.base, "/api/material?code=ZZZZ&key=a&name=S&kind=yz", PNG1)[0], 404)

    def test_materyal_sec_olayi(self):
        kod, key = self.ders()
        _, b, _ = ham(self.base, "/api/material?code=%s&key=%s&name=S&kind=yz" % (kod, key), b"")
        mid = json.loads(b)["id"]
        st, _ = post(self.base, "/api/event", {"code": kod, "key": key, "type": "material", "id": mid})
        self.assertEqual(st, 200)
        self.assertEqual(kayit.aktif_materyal(server.KAYIT, kod), mid)
        _, b, _ = ham(self.base, "/api/materials?code=%s&key=%s" % (kod, key), None, "GET")
        self.assertEqual(json.loads(b)["active"], mid)
        post(self.base, "/api/event", {"code": kod, "key": key, "type": "material", "id": None})
        self.assertIsNone(kayit.aktif_materyal(server.KAYIT, kod))
        st, _ = post(self.base, "/api/event", {"code": kod, "key": key, "type": "material", "id": 9999})
        self.assertEqual(st, 400)

class SunucuOrnek(unittest.TestCase):
    setUp = SunucuKayit.setUp
    ders = SunucuKayit.ders

    def ogrenci(self):
        kod, key = self.ders()
        _, r = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali"})
        return kod, key, r["sid"]

    def metrik(self, kod, sid, **ek):
        b = {"code": kod, "sid": sid, "attention": 80, "energy": 70, "emotion": "notr", "face": True}
        b.update(ek)
        return post(self.base, "/api/metrics", b)

    def test_metrics_ornek_yazar(self):
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, gaze={"cal": True, "share": {"materyal": 1}, "pts": [[.5, .5]],
                                    "scr": [[-100, .4, .6]]})
        rows = server.KAYIT.execute("SELECT * FROM samples").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(json.loads(rows[0]["gaze"]), [[-100, 0.4, 0.6]])
        self.assertEqual(rows[0]["gaze_cal"], 1)
        self.assertEqual(rows[0]["coarse"], 0)

    def test_metrics_yuzsuz_enerji_duygu_bos(self):
        # 09.12 (yalan veri yok): yüz yokken enerji/duygu uydurulmaz; rapor ve sınıf özeti boşları saymaz
        kod, key, sid = self.ogrenci()
        self.metrik(kod, sid, energy=100, emotion="notr", face=False)
        self.metrik(kod, sid, energy=None, emotion=None, face=True)
        self.metrik(kod, sid, energy=60, emotion="mutlu", face=True)
        rows = server.KAYIT.execute("SELECT energy, emotion, face FROM samples ORDER BY t").fetchall()
        self.assertEqual([tuple(r) for r in rows], [(None, None, 0), (None, None, 1), (60.0, "mutlu", 1)])
        cls = server.CLASSES[kod]
        self.assertEqual([x[2] for x in cls["students"][sid]["samples"]], [None, None, 60])
        rap = server.build_report(cls)["students"][0]
        self.assertEqual(rap["avgEnergy"], 60)
        self.assertEqual(rap["dominantEmotion"], "mutlu")
        self.assertEqual(rap["emotions"]["mutlu"], 100)
        self.metrik(kod, sid, energy=50, emotion="mutlu", face=False)
        agg = server.aggregate(cls, server.now())
        self.assertIsNone(agg["energy"])
        self.assertEqual(sum(agg["emotions"].values()), 0)
        self.assertIsNone(server.public_student(cls["students"][sid], server.now())["emotion"])

    def test_metrics_yuzsuz_bakmiyor_bos(self):
        # 10.12: yüz yokken "ekrana bakmıyor" bilinemez: 0 değil boş
        kod, key, sid = self.ogrenci()
        self.metrik(kod, sid, face=False, lookingAway=False)
        self.metrik(kod, sid, face=True, lookingAway=True)
        self.metrik(kod, sid, face=True, lookingAway=False)
        rows = server.KAYIT.execute("SELECT away FROM samples ORDER BY t").fetchall()
        self.assertEqual([r[0] for r in rows], [None, 1, 0])

    def test_metrics_hse_ogretmene_gider(self):
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, hse={"top": "Happiness", "p": 0.62, "valence": 3, "arousal": -0.1})
        s = server.public_student(server.CLASSES[kod]["students"][sid], server.now())
        self.assertEqual(s["hse"], {"top": "Happiness", "p": 0.62, "valence": 1.0, "arousal": -0.1})
        self.metrik(kod, sid, hse={"top": "<script>"})
        self.assertIsNone(server.public_student(server.CLASSES[kod]["students"][sid], server.now())["hse"])

    def test_metrics_hse_kalici_kayda_ham_icinde_girer(self):
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, hse={"top": "Neutral", "p": 0.5, "valence": 0, "arousal": 0}, ham={"n": 3})
        self.metrik(kod, sid, ham={"n": 4})   # hse yoksa ham'a eklenmez
        H = [json.loads(r["ham"]) for r in server.KAYIT.execute("SELECT ham FROM samples ORDER BY t").fetchall()]
        self.assertEqual(H[0]["hse"], {"top": "Neutral", "p": 0.5, "valence": 0, "arousal": 0})
        self.assertNotIn("hse", H[1])

    def test_ogrenci_ayrinti_isi_ve_kalibrasyon(self):
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, gaze={"cal": True, "region": "materyal", "share": {"materyal": 1},
                                    "pts": [[.5, .5]], "scr": [[-100, .25, .5], [-50, 1.1, .5]]},
                    kal={"at": 1, "acc": 57.4, "hit3": 100, "aktarim": {"kod": "karmaH", "ad": "karma + baş turu"}})
        d = server.ogrenci_ayrinti(server.CLASSES[kod]["students"][sid], server.now())
        self.assertEqual(d["kal"]["model"], "karma + baş turu")
        self.assertEqual((d["kal"]["acc"], d["kal"]["hit3"]), (57, 100))
        self.assertEqual(d["scrOutPct"], 50)
        self.assertEqual(max(d["scrHeat"]), 100)
        self.assertEqual(d["scrHeat"][9 * server.SX + 8], 100)
        self.assertEqual(len(d["scrSon"]), 2)
        self.assertEqual(max(d["heat"]), 100)

    def test_ogrenci_ayrinti_olay_gecmisi_gizli_haric(self):
        # 14.12: ayrıntı penceresi açılınca bu dersteki olaylar (en yeni önce) gelir; yardım / uygunsuz / "Gördüm" hiç gelmez
        kod, key, sid = self.ogrenci()
        e = lambda **k: post(self.base, "/api/event", {"code": kod, **k})
        e(sid=sid, type="hand", up=True)
        e(sid=sid, type="reaction", emoji="❓", how="el")
        e(key=key, type="poll", text="Anlaşıldı mı?")
        e(sid=sid, type="poll_answer", id=server.CLASSES[kod]["poll"]["id"], answer="evet", how="bas")
        e(sid=sid, type="dikkat_cevap", cevap=None)
        e(sid=sid, type="yardim")
        e(key=key, type="yardim_goruldu", id=server.yardim_acik(server.CLASSES[kod])[0]["id"])
        e(sid=sid, type="uygunsuz")
        e(sid=sid, type="chat", text="merhaba")
        url = f"{self.base}/api/student?code={kod}&key={urllib.parse.quote(key)}&id={sid}"
        with urllib.request.urlopen(url) as f:
            d = json.loads(f.read())
        kinds = [o["kind"] for o in d["olaylar"]]
        self.assertEqual(kinds, ["chat", "dikkat_cevap", "poll_answer", "reaction", "hand"])   # en yeni önce
        self.assertEqual(d["olaylar"][2]["data"]["soru"], "Anlaşıldı mı?")
        self.assertIsNone(d["olaylar"][1]["data"]["cevap"])   # cevapsız: uydurulmaz
        self.assertNotIn("yardim", json.dumps(d["olaylar"])); self.assertNotIn("uygunsuz", json.dumps(d["olaylar"]))
        with self.assertRaises(urllib.error.HTTPError) as h:   # öğretmen anahtarı olmadan okunmaz
            urllib.request.urlopen(f"{self.base}/api/student?code={kod}&key=yanlis&id={sid}")
        self.assertEqual(h.exception.code, 403)

    def test_ogrenci_ayrinti_kalibrasyon_kayittan(self):
        # Bellekte kalibrasyon özeti yoksa (sunucu yeniden başladı) kalıcı kayıttaki son rapor; o da yoksa None
        kod, _, sid = self.ogrenci()
        s = server.CLASSES[kod]["students"][sid]
        self.assertIsNone(server.ogrenci_ayrinti(s, server.now(), kod)["kal"])
        self.metrik(kod, sid, kal={"at": 5, "acc": 80.2, "hit3": 89})
        s.pop("kal")
        k = server.ogrenci_ayrinti(s, server.now(), kod)["kal"]
        self.assertEqual((k["acc"], k["hit3"], k["model"]), (80, 89, None))

    HAM = {"n": 6, "yuzN": 5, "ms": 1980, "yaw": {"ort": 0.012, "min": -0.03, "max": 0.05},
           "pitch": {"ort": 0.4, "min": 0.38, "max": 0.42}, "ear": {"ort": 0.29, "min": 0.21},
           "mar": {"ort": 0.1, "max": 0.3}, "kirpma": 1,
           "ifade": {"neutral": 0.8, "happy": 0.1, "sad": 0.0, "angry": 0.0, "fearful": 0.0, "disgusted": 0.0, "surprised": 0.1},
           "pose3": {"yaw": 3.2, "pitch": -5.1, "roll": 1.0, "dist": 55.3, "n": 40},
           "islemeFps": 21.4, "isciGecikmeMs": 30, "taban": {"yaw": 0.01, "pitch": 0.4, "ear": 0.3}}

    def test_metrics_ham_saklanir_bellek_degismez(self):
        kod, _, sid = self.ogrenci()
        st, _ = self.metrik(kod, sid, ham=self.HAM)
        self.assertEqual(st, 200)
        r = server.KAYIT.execute("SELECT ham FROM samples").fetchone()
        self.assertEqual(json.loads(r["ham"]), self.HAM)
        smp = server.CLASSES[kod]["students"][sid]["samples"]
        self.assertEqual(len(smp), 1)
        self.assertEqual(len(smp[0]), 5)   # sınıf belleğindeki örnek biçimi aynı (rapor/panel)

    def test_metrics_hamsiz_eski_davranis(self):
        kod, _, sid = self.ogrenci()
        st, _ = self.metrik(kod, sid)
        self.assertEqual(st, 200)
        r = server.KAYIT.execute("SELECT attention, ham FROM samples").fetchone()
        self.assertEqual((r["attention"], r["ham"]), (80, None))

    def test_metrics_bozuk_ham_atilir_olcum_kaydedilir(self):
        kod, _, sid = self.ogrenci()
        for bozuk in ([1, 2, 3], "metin", {"n": 1, "dolgu": {f"k{i}": i for i in range(10)}, "x" * 40: 1,
                                            **{f"a{i}": i for i in range(40)}},
                      {"n": 1, "buyuk": {"k": 1}, **{f"uzun{i}": 123456789.123456 for i in range(30)},
                       "sss": {f"q{i}": 1.123456789 for i in range(15)}, "zz": "y" * 3000}):
            st, _ = self.metrik(kod, sid, ham=bozuk)
            self.assertEqual(st, 200)
        rows = server.KAYIT.execute("SELECT ham FROM samples ORDER BY rowid").fetchall()
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r["ham"] is None for r in rows))

    def test_metrics_devasa_sayili_ham_olcumu_dusurmez(self):
        kod, _, sid = self.ogrenci()
        st, _ = self.metrik(kod, sid, ham={"n": 10 ** 400})
        self.assertEqual(st, 200)
        r = server.KAYIT.execute("SELECT attention, ham FROM samples").fetchone()
        self.assertEqual(r["attention"], 80)
        self.assertIsNone(r["ham"])

    def test_temiz_ham_alan_dogrulama(self):
        h = server.temiz_ham({"n": 3, "yaw": {"ort": 0.1, "kotu": "x", "b": True}, "ad": "<script>", "liste": [1],
                              "derin": {"a": {"b": 1}}, "bayrak": True, "sonsuz": float("inf"), "ifade": None, "k-1": 2})
        self.assertEqual(h, {"n": 3, "yaw": {"ort": 0.1}, "derin": {}, "ifade": None})
        self.assertIsNone(server.temiz_ham({"ad": "x"}))
        self.assertIsNone(server.temiz_ham(None))
        # 09.12: HSE gelmeme nedeni yalnız bilinen değerlerle kalır
        self.assertEqual(server.temiz_ham({"n": 2, "hseDurum": "el_ortuyor"}), {"n": 2, "hseDurum": "el_ortuyor"})
        self.assertEqual(server.temiz_ham({"n": 2, "hseDurum": "<b>"}), {"n": 2})

    def test_metrics_coarse_bakis_saklamaz(self):
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, gaze={"cal": False, "coarse": True, "share": {"disari": .2},
                                    "scr": [[-100, .4, .6]], "pts": [[.1, .1]]})
        r = server.KAYIT.execute("SELECT * FROM samples").fetchone()
        self.assertEqual(r["gaze_cal"], 0)
        self.assertEqual(r["coarse"], 1)
        self.assertIsNone(r["gaze"])
        self.assertIsNone(r["mat_pts"])
        self.assertEqual(json.loads(r["share"]), {"disari": 0.2})

    def test_metrics_kalibresiz_bakis_saklamaz(self):
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, gaze={"cal": False})
        r = server.KAYIT.execute("SELECT * FROM samples").fetchone()
        self.assertEqual((r["gaze_cal"], r["coarse"]), (0, 0))
        self.assertIsNone(r["gaze"])

    def test_scr_dogrulanir(self):
        g = server.parse_gaze({"cal": True, "scr": [[-5, 9, -9]] + [[0, .5, .5]] * 60 + ["x", [1]]})
        self.assertEqual(len(g["scr"]), 40)
        self.assertEqual(g["scr"][0], [-5, 1.2, -0.2])

    def test_metrics_kurulum_ve_kal_tekil(self):
        kod, _, sid = self.ogrenci()
        k = {"kamera": "640x480", "fps": 30, "ekran": "1920x1080", "dpr": 1, "fs": False,
             "tarayici": "Chrome 120", "uzaklikCm": 55, "islemeFps": None}
        for _i in range(2):
            self.metrik(kod, sid, kurulum=k, kal={"at": 123.5, "hit3": 90})
        self.assertEqual(server.KAYIT.execute("SELECT COUNT(*) FROM setups").fetchone()[0], 1)
        self.assertEqual(server.KAYIT.execute("SELECT COUNT(*) FROM calibrations").fetchone()[0], 1)

    def test_kurulum_kirpilir(self):
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, kurulum={"kamera": "x" * 100, "dpr": 999, "ayrik": 1})
        s = json.loads(server.KAYIT.execute("SELECT setup FROM setups").fetchone()[0])
        self.assertEqual(len(s["kamera"]), 40)
        self.assertLessEqual(s["dpr"], 8)
        self.assertNotIn("ayrik", s)

    def test_kurulum_isci_ve_gecikme(self):
        k = server.temiz_kurulum({"isci": True, "gecikmeMs": 99999, "islemeFps": 27.5})
        self.assertEqual((k["isci"], k["gecikmeMs"], k["islemeFps"]), (True, 60000, 27.5))
        k = server.temiz_kurulum({"isci": "evet", "gecikmeMs": True})
        self.assertEqual((k["isci"], k["gecikmeMs"]), (None, None))   # bool değilse / sayı değilse yok
        k = server.temiz_kurulum({"isci": False, "gecikmeMs": -5})
        self.assertEqual((k["isci"], k["gecikmeMs"]), (False, 0))
        self.assertIsNone(server.temiz_kurulum({})["isci"])
        kod, _, sid = self.ogrenci()
        self.metrik(kod, sid, kurulum={"isci": True, "gecikmeMs": 40})
        s = json.loads(server.KAYIT.execute("SELECT setup FROM setups").fetchone()[0])
        self.assertEqual((s["isci"], s["gecikmeMs"]), (True, 40))

    def test_olaylar_kaydedilir(self):
        kod, key, sid = self.ogrenci()
        post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "chat", "text": "merhaba"})
        post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "hand", "up": True})
        post(self.base, "/api/event", {"code": kod, "key": key, "type": "chat", "text": "hoş"})
        post(self.base, "/api/event", {"code": kod, "key": key, "type": "lower_hand", "id": sid})
        post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "reaction", "emoji": "👍"})
        post(self.base, "/api/event", {"code": kod, "key": key, "type": "topic", "topic": "Yeni"})
        post(self.base, "/api/event", {"code": kod, "key": key, "type": "end"})
        rows = server.KAYIT.execute("SELECT kind, sid FROM events ORDER BY rowid").fetchall()
        self.assertEqual([tuple(r) for r in rows], [
            ("chat", sid), ("hand", sid), ("chat", None), ("lower_hand", sid),
            ("reaction", sid), ("topic", None), ("end", None)])

    def test_evet_hayir_sorusu(self):   # 14.12: öğretmen sorar, öğrenci başıyla ya da düğmeyle cevaplar
        kod, key, sid = self.ogrenci()
        e = lambda **k: post(self.base, "/api/event", {"code": kod, **k})
        self.assertEqual(e(sid=sid, type="poll_answer", id="x", answer="evet", how="bas")[0], 409)   # soru yok
        self.assertEqual(e(sid=sid, type="poll", text="Takip?")[0], 403)                           # öğrenci soramaz
        self.assertEqual(e(key=key, type="poll", text="Takip?")[0], 200)
        pid = server.CLASSES[kod]["poll"]["id"]
        self.assertEqual(e(sid=sid, type="poll_answer", id=pid, answer="belki", how="bas")[0], 400)
        self.assertEqual(e(sid=sid, type="poll_answer", id="eski", answer="evet", how="bas")[0], 409)
        self.assertEqual(e(sid=sid, type="poll_answer", id=pid, answer="hayir", how="tik")[0], 200)
        self.assertEqual(e(sid=sid, type="poll_answer", id=pid, answer="evet", how="bas")[0], 200)   # son cevap sayılır
        o = server.poll_ozet(server.CLASSES[kod], server.now())
        self.assertEqual((o["text"], o["evet"], o["hayir"], o["evetBas"], o["cevapsiz"], o["acik"]), ("Takip?", 1, 0, 1, 0, True))
        server.CLASSES[kod]["poll"]["until"] = server.now() - 1   # süre doldu
        self.assertEqual(e(sid=sid, type="poll_answer", id=pid, answer="hayir", how="tik")[0], 409)
        self.assertFalse(server.poll_ozet(server.CLASSES[kod], server.now())["acik"])
        kinds = [r[0] for r in server.KAYIT.execute("SELECT kind FROM events ORDER BY rowid").fetchall()]
        self.assertEqual(kinds.count("poll"), 1); self.assertEqual(kinds.count("poll_answer"), 2)

    def test_tepki_nasil_ve_parmak_kaldirildi(self):   # 14.12: parmakla sayı kaldırıldı (kullanıcı kararı); tepkide "how" kalır
        kod, key, sid = self.ogrenci()
        e = lambda **k: post(self.base, "/api/event", {"code": kod, "sid": sid, **k})
        self.assertEqual(e(type="parmak", n=3)[0], 403)   # artık tanınmayan öğrenci olayı
        self.assertNotIn("parmak", server.snapshot(server.CLASSES[kod], server.now()))
        self.assertEqual(e(type="reaction", emoji="❓", how="el")[0], 200)
        r = server.KAYIT.execute("SELECT data FROM events WHERE kind='reaction'").fetchone()
        self.assertEqual(json.loads(r[0])["how"], "el")

    def test_yardim_isareti(self):   # 14.12: yalnız öğretmene; Gördüm → kayıt + öğrenciye gizli onay
        kod, key, sid = self.ogrenci()
        cls = server.CLASSES[kod]
        giden = []
        with unittest.mock.patch.object(server, "push", lambda c, m, role=None, sid=None: giden.append((m["type"], role, sid))):
            self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "yardim"})[0], 200)
            post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "yardim"})   # tekrar: aynı açık uyarı
            self.assertEqual(len(server.yardim_acik(cls)), 1); self.assertEqual(server.yardim_acik(cls)[0]["n"], 2)
            self.assertTrue(all(r == "teacher" for _, r, _ in giden))   # öğrencilere hiçbir şey gitmez
            yid = server.yardim_acik(cls)[0]["id"]
            self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "yardim_goruldu", "id": yid})[0], 403)  # öğrenci kapatamaz
            self.assertEqual(post(self.base, "/api/event", {"code": kod, "key": key, "type": "yardim_goruldu", "id": "yok"})[0], 404)
            self.assertEqual(post(self.base, "/api/event", {"code": kod, "key": key, "type": "yardim_goruldu", "id": yid})[0], 200)
        self.assertEqual(server.yardim_acik(cls), [])
        self.assertIn(("bildirim", "student", sid), giden)
        self.assertIn("yardim", server.snapshot(cls, server.now()))
        kinds = [r[0] for r in server.KAYIT.execute("SELECT kind FROM events WHERE sid=? ORDER BY rowid", (sid,)).fetchall()]
        self.assertEqual([k for k in kinds if k.startswith("yardim")], ["yardim", "yardim", "yardim_goruldu"])

    def test_uygunsuz_hareket(self):   # 14.12: her seferinde kayda girer; 3'ten fazlaysa (4. ve sonrası) öğretmene gider
        kod, _, sid = self.ogrenci()
        giden = []
        with unittest.mock.patch.object(server, "push", lambda c, m, role=None, sid=None: giden.append((m["type"], role, m.get("n")))):
            for _ in range(server.UYGUNSUZ_ESIK):
                self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "uygunsuz"})[0], 200)
            self.assertFalse([g for g in giden if g[0] == "uygunsuz"])
            post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "uygunsuz"})
            self.assertIn(("uygunsuz", "teacher", 4), giden)
            self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": "yok", "type": "uygunsuz"})[0], 403)
        rows = server.KAYIT.execute("SELECT data FROM events WHERE sid=? AND kind='uygunsuz' ORDER BY rowid", (sid,)).fetchall()
        self.assertEqual([json.loads(r[0])["n"] for r in rows], [1, 2, 3, 4])

    def test_dikkat_yoklamasi_ogretmen_baslatir(self):   # 14.12: kendiliğinden değil, öğretmen gönderir
        kod, key, sid = self.ogrenci()
        giden = []
        with unittest.mock.patch.object(server, "push", lambda c, m, role=None, sid=None: giden.append((m["type"], role))):
            self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "dikkat_soru"})[0], 403)
            self.assertEqual(post(self.base, "/api/event", {"code": kod, "key": key, "type": "dikkat_soru"})[0], 200)
        self.assertEqual(giden, [("dikkat_soru", "student")])

    def test_dikkat_cevap_kayda_yazilir(self):   # 14.12: yönetimde öğrencinin olaylarında görünsün
        kod, key, sid = self.ogrenci()
        self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "dikkat_cevap", "cevap": "evet", "ms": 1830})[0], 200)
        self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "dikkat_cevap", "cevap": None})[0], 200)
        self.assertEqual(post(self.base, "/api/event", {"code": kod, "sid": sid, "type": "dikkat_cevap", "cevap": "belki"})[0], 400)
        r = server.KAYIT.execute("SELECT data FROM events WHERE sid=? AND kind='dikkat_cevap' ORDER BY rowid", (sid,)).fetchall()
        self.assertEqual([json.loads(x[0]) for x in r], [{"cevap": "evet", "ms": 1830}, {"cevap": None, "ms": None}])

    def test_sinif_sayfa_isisi(self):   # 14.12: ana panelde materyal ısısının yanında genel (sayfa) ısısı
        kod, key, sid = self.ogrenci()
        cls = server.CLASSES[kod]
        self.assertIsNone(server.snapshot(cls, server.now())["scrHeat"])   # bakış yoksa boş (uydurma yok)
        g = {"cal": True, "region": "materyal", "share": {"materyal": 1}, "pts": [[0.5, 0.5]], "scr": [[-100, 0.25, 0.5], [-50, 1.3, 0.5]]}
        post(self.base, "/api/metrics", {"code": kod, "sid": sid, "attention": 50, "face": True, "gaze": g})
        sn = server.snapshot(cls, server.now())
        self.assertEqual(sn["scrSize"], [server.SX, server.SY])
        self.assertEqual(sum(1 for v in sn["scrHeat"] if v == 100), 1)   # sayfa dışı nokta ısıya girmez
        self.assertEqual(sn["scrHeatTotal"], sn["scrHeat"]); self.assertIsNotNone(sn["heatTotal"])
        cls["scr_live"] = [0.0] * len(cls["scr_live"])   # anlık söner, birikimli kalır
        sn = server.snapshot(cls, server.now())
        self.assertIsNone(sn["scrHeat"]); self.assertIsNotNone(sn["scrHeatTotal"])

    def test_sinif_birikimli_ortalama(self):   # 14.12: dikkat/enerji/duygu ders boyunca (anlık olanların altında)
        kod, key, sid = self.ogrenci()
        cls = server.CLASSES[kod]
        self.assertIsNone(server.snapshot(cls, server.now())["kum"])
        post(self.base, "/api/metrics", {"code": kod, "sid": sid, "attention": 40, "energy": 80, "emotion": "notr", "face": True})
        post(self.base, "/api/metrics", {"code": kod, "sid": sid, "attention": 60, "energy": None, "emotion": None, "face": False})
        k = server.snapshot(cls, server.now())["kum"]
        self.assertEqual((k["attention"], k["energy"], k["emotions"], k["n"]), (50, 80, {"notr": 100}, 2))

    def test_uyari_gercek_yazilir_demo_yazilmaz(self):
        kod, _, _ = self.ogrenci()
        cls = server.CLASSES[kod]
        server.add_alert(cls, "attention", "A düşük", "k1", 1000, demo=False)
        server.add_alert(cls, "attention", "D düşük", "k2", 1000, demo=True)
        rows = server.KAYIT.execute("SELECT kind, data FROM events").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "alert")
        self.assertEqual(json.loads(rows[0][1]), {"kind": "attention", "text": "A düşük"})

    def test_demo_olaylari_yazilmaz(self):
        kod, key, _ = self.ogrenci()
        cls = server.CLASSES[kod]
        cls["students"]["d1"] = server.make_student("d1", "Demo", demo=True)
        cls["students"]["d1"]["sim"] = server.make_sim()
        cls["students"]["d1"]["hand"] = True
        post(self.base, "/api/event", {"code": kod, "key": key, "type": "lower_hand", "id": "d1"})
        with server.LOCK:
            with unittest.mock.patch.object(server.random, "random", return_value=0.0):
                server.simulate_demo(cls, server.now())
        self.assertEqual(server.KAYIT.execute(
            "SELECT COUNT(*) FROM events WHERE sid='d1'").fetchone()[0], 0)

    def test_restore_ogrenciyi_kayda_yazar(self):
        cls = {"code": "RST1", "name": "R", "topic": "", "created": server.now(), "ended": None,
               "students": {"s_1": server.make_student("s_1", "Ali"),
                            "s_d": server.make_student("s_d", "Demo", demo=True)},
               "timeline": [], "chat": [], "alerts": [], "alert_marks": {}, "announce": None,
               "reaction_counts": {}, "topic_log": []}
        with open(os.path.join(server.DATA, "RST1.json"), "w", encoding="utf-8") as f:
            json.dump(cls, f)
        server.CLASSES.pop("RST1", None)
        server.restore_active()
        self.addCleanup(server.CLASSES.pop, "RST1", None)
        self.assertEqual(server.KAYIT.execute("SELECT COUNT(*) FROM lessons WHERE code='RST1'").fetchone()[0], 1)
        sids = [r[0] for r in server.KAYIT.execute("SELECT sid FROM students WHERE lesson_code='RST1'")]
        self.assertEqual(sids, ["s_1"])


class SunucuYonetim(unittest.TestCase):
    ANAHTAR = "test-anahtar"

    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)
        p = unittest.mock.patch.dict(os.environ, {"DERSNABZI_ADMIN_KEY": self.ANAHTAR})
        p.start()
        self.addCleanup(p.stop)
        server._ADMIN_KEY = None
        self.addCleanup(setattr, server, "_ADMIN_KEY", None)

    def get(self, yol, anahtar=ANAHTAR):
        r = urllib.request.Request(self.base + yol, headers={"X-Admin-Key": anahtar} if anahtar else {})
        try:
            with urllib.request.urlopen(r) as f:
                return f.status, f.read(), f.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_admin_anahtarsiz_403(self):
        self.assertEqual(self.get("/api/admin/dersler", None)[0], 403)
        self.assertEqual(self.get("/api/admin/dersler", "yanlis")[0], 403)
        st, b = post(self.base, "/api/admin/katilimci", {"kod": "P01"})
        self.assertEqual((st, b["error"]), (403, "Yetkisiz"))

    def test_admin_yerel_olmayan_403(self):
        h = object.__new__(server.Handler)
        h.headers = {"X-Admin-Key": self.ANAHTAR}
        h.client_address = ("192.168.1.5", 5555)
        self.assertFalse(h.admin_ok({}))
        h.client_address = ("127.0.0.1", 5555)
        self.assertTrue(h.admin_ok({}))
        h.headers = {"X-Admin-Key": self.ANAHTAR, "X-Forwarded-For": "127.0.0.1"}
        h.client_address = ("192.168.1.5", 5555)
        self.assertFalse(h.admin_ok({}))
        h.client_address = ("::ffff:127.0.0.1", 5555)
        self.assertFalse(h.admin_ok({}))
        h.client_address = ("127.0.0.1", 5555)
        h.headers = {}
        self.assertFalse(h.admin_ok({"admin": "x"}))
        self.assertTrue(h.admin_ok({"admin": self.ANAHTAR}))
        self.assertFalse(h.admin_ok({}))

    def test_admin_dersler_200(self):
        _, r = post(self.base, "/api/class", {"name": "T"})
        st, b, _ = self.get("/api/admin/dersler")
        self.assertEqual(st, 200)
        self.assertEqual([d["code"] for d in json.loads(b)], [r["code"]])

    def test_admin_veri_seti_ve_odak(self):   # 14.12: veri_seti izin listesinde yoktu (404); ODAK eğitimleri yeni uç
        td = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, td, True)
        with unittest.mock.patch.object(server, "TEST_DIR", td):
            self.assertEqual(self.get("/api/admin/veri_seti")[0], 200)
        su, ge = os.path.join(td, "surumler.json"), os.path.join(td, "gecmis.json")
        with unittest.mock.patch.object(server, "ODAK_SURUMLER", su), unittest.mock.patch.object(server, "ODAK_GECMIS", ge):
            st, b, _ = self.get("/api/admin/odak")
            self.assertEqual((st, json.loads(b)), (200, {"son": None, "etkin": None, "surumler": []}))   # dosya yoksa boş, uydurma yok
            json.dump({"son": 2, "surumler": [{"surum": 2, "k": 5, "olcum_medyan_px": 206.1}]}, open(su, "w", encoding="utf-8"))
            json.dump([{"surum": 2, "olcum": {"titreme_px": 29.7}}], open(ge, "w", encoding="utf-8"))
            d = json.loads(self.get("/api/admin/odak")[1])
            self.assertEqual((d["son"], d["surumler"][0]["olcum"]["titreme_px"], d["surumler"][0]["k"]), (2, 29.7, 5))
            self.assertIn("dosya_var", d["surumler"][0])
            self.assertEqual(self.get("/api/admin/odak", None)[0], 403)

    def test_odak_etkin_ayarla(self):   # 14.12: yönetimden ODAK sürüm geçişi; gerçek static/odak/surumler.json'a dokunulmaz
        td = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, td, True)
        su = os.path.join(td, "surumler.json")
        p = unittest.mock.patch.object(server, "ODAK_SURUMLER", su); p.start(); self.addCleanup(p.stop)
        self.assertEqual(self.admin_post("/api/admin/odak_etkin", {"surum": 1})[0], 404)   # surumler.json yok
        ilk = {"son": 3, "ekstra": {"a": [1, 2]}, "surumler": [
            {"surum": 1, "deney": "temel", "olcum_medyan_px": 201.4, "olcum_notu": "ş"},
            {"surum": 2, "deney_ad": "Kişi kodu"}, {"surum": 3}]}
        with open(su, "w", encoding="utf-8") as f:
            json.dump(ilk, f, ensure_ascii=False)
        for n in (1, 3):   # 2'nin model dosyası yok
            open(os.path.join(td, f"odak{n}.json"), "w").close()
        oku = lambda: json.load(open(su, encoding="utf-8"))
        # yetkisiz: anahtarsız ve yanlış anahtar → 403, dosya değişmez
        self.assertEqual(post(self.base, "/api/admin/odak_etkin", {"surum": 1})[0], 403)
        r = urllib.request.Request(self.base + "/api/admin/odak_etkin", json.dumps({"surum": 1}).encode(),
                                   {"Content-Type": "application/json", "X-Admin-Key": "yanlis"})
        with self.assertRaises(urllib.error.HTTPError) as c:
            urllib.request.urlopen(r)
        self.assertEqual(c.exception.code, 403)
        self.assertEqual(oku(), ilk)
        # geçerli
        st, b = self.admin_post("/api/admin/odak_etkin", {"surum": 1})
        self.assertEqual((st, b["etkin"]), (200, 1))
        self.assertEqual(oku(), {**ilk, "etkin": 1})   # yalnız "etkin" eklendi, diğer her şey aynen
        self.assertEqual(json.loads(self.get("/api/admin/odak")[1])["etkin"], 1)
        # geçersiz / olmayan / dosyası olmayan
        self.assertEqual(self.admin_post("/api/admin/odak_etkin", {"surum": "1"})[0], 400)
        self.assertEqual(self.admin_post("/api/admin/odak_etkin", {"surum": True})[0], 400)
        self.assertEqual(self.admin_post("/api/admin/odak_etkin", {"surum": 1.5})[0], 400)
        self.assertEqual(self.admin_post("/api/admin/odak_etkin", {})[0], 400)
        self.assertEqual(self.admin_post("/api/admin/odak_etkin", {"surum": 9})[0], 404)
        self.assertEqual(self.admin_post("/api/admin/odak_etkin", {"surum": 2})[0], 404)
        self.assertEqual(oku()["etkin"], 1)
        # null → "etkin" kaldırılır (son sürüme dön), diğerleri korunur; yedek/geçici dosya kalmaz
        st, b = self.admin_post("/api/admin/odak_etkin", {"surum": None})
        self.assertEqual((st, b["etkin"], b["son"]), (200, None, 3))
        self.assertEqual(oku(), ilk)
        self.assertEqual(sorted(os.listdir(td)), ["odak1.json", "odak3.json", "surumler.json"])
        # yazılamazsa anlaşılır hata (masaüstü paketinde static salt okunur olabilir)
        with unittest.mock.patch.object(server.os, "replace", side_effect=PermissionError(13, "Erişim engellendi")):
            st, b = self.admin_post("/api/admin/odak_etkin", {"surum": 3})
        self.assertEqual(st, 500)
        self.assertIn("yazılamadı", b["error"])
        self.assertEqual(oku(), ilk)
        self.assertEqual(sorted(os.listdir(td)), ["odak1.json", "odak3.json", "surumler.json"])

    def test_admin_404_ve_400(self):
        self.assertEqual(self.get("/api/admin/ders?code=ZZZZ")[0], 404)
        self.assertEqual(self.get("/api/admin/ogrenci?code=ZZZZ&sid=x")[0], 404)
        self.assertEqual(self.get("/api/admin/csv?tur=ham")[0], 400)
        st, b = post(self.base, "/api/admin/katilimci", {"kod": "!!"})
        self.assertEqual(st, 403)

    def test_admin_katilimci_ekle(self):
        r = urllib.request.Request(self.base + "/api/admin/katilimci", json.dumps({"kod": "P07"}).encode(),
                                   {"Content-Type": "application/json", "X-Admin-Key": self.ANAHTAR})
        with urllib.request.urlopen(r) as f:
            self.assertEqual(json.loads(f.read())["kod"], "P07")
        r = urllib.request.Request(self.base + "/api/admin/katilimci", json.dumps({"kod": "!!"}).encode(),
                                   {"Content-Type": "application/json", "X-Admin-Key": self.ANAHTAR})
        with self.assertRaises(urllib.error.HTTPError) as c:
            urllib.request.urlopen(r)
        self.assertEqual(c.exception.code, 400)
        st, b, _ = self.get("/api/admin/katilimcilar")
        self.assertEqual(st, 200)
        self.assertIn("P07", b.decode())

    def admin_post(self, yol, govde):
        r = urllib.request.Request(self.base + yol, json.dumps(govde).encode(),
                                   {"Content-Type": "application/json", "X-Admin-Key": self.ANAHTAR})
        try:
            with urllib.request.urlopen(r) as f:
                return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_ogretmen_ekle_ders_baglanir_pasif_listede_yok(self):
        self.assertEqual(self.admin_post("/api/admin/ogretmen", {"name": " "})[0], 400)
        self.assertEqual(self.admin_post("/api/admin/ogretmen", {"name": "A", "email": "yok"})[0], 400)
        st, r = self.admin_post("/api/admin/ogretmen", {"name": "Ayşe Öğretmen", "email": "a@okul.tr", "kurum": "Okul"})
        self.assertEqual(st, 200)
        tid = r["id"]
        with urllib.request.urlopen(self.base + "/api/teachers") as f:
            self.assertEqual(json.loads(f.read()), [{"id": tid, "name": "Ayşe Öğretmen"}])
        _, d1 = post(self.base, "/api/class", {"name": "Ders 1", "teacher_id": tid})
        _, d2 = post(self.base, "/api/class", {"name": "Ders 2", "teacher_id": "t_sahte"})
        st, b, _ = self.get("/api/admin/dersler?ogretmen=" + tid)
        self.assertEqual([(d["code"], d["teacher_name"]) for d in json.loads(b)], [(d1["code"], "Ayşe Öğretmen")])
        _, b, _ = self.get("/api/admin/dersler?ogretmen=-")
        self.assertEqual([d["code"] for d in json.loads(b)], [d2["code"]])
        _, b, _ = self.get("/api/admin/ogretmenler")
        t = json.loads(b)[0]
        self.assertEqual((t["n_ders"], t["aktif"], t["kurum"]), (1, 1, "Okul"))
        self.assertEqual(self.admin_post("/api/admin/ogretmen", {"id": tid, "aktif": False})[0], 200)
        self.assertEqual(self.admin_post("/api/admin/ogretmen", {"id": "t_yok", "name": "x"})[0], 404)
        with urllib.request.urlopen(self.base + "/api/teachers") as f:
            self.assertEqual(json.loads(f.read()), [])
        _, d3 = post(self.base, "/api/class", {"name": "Ders 3", "teacher_id": tid})   # pasif öğretmen: bağlanmaz
        _, b, _ = self.get("/api/admin/dersler?ogretmen=-")
        self.assertIn(d3["code"], [d["code"] for d in json.loads(b)])

    def test_kalibrasyonlar_ve_veri_paketi(self):
        _, r = self.admin_post("/api/admin/ogretmen", {"name": "Can"})
        _, d = post(self.base, "/api/class", {"name": "D", "teacher_id": r["id"]})
        _, j = post(self.base, "/api/join", {"onay": ONAY, "code": d["code"], "name": "Öğr"})
        post(self.base, "/api/metrics", {"code": d["code"], "sid": j["sid"], "attention": 50, "energy": 50,
                                         "kal": {"at": 5, "acc": 61, "hit3": 100, "gazelab": {"acc": 48.2},
                                                 "aktarim": {"kod": "karmaH", "ad": "karma + baş turu", "gerekce": "g"}}})
        _, b, _ = self.get("/api/admin/kalibrasyonlar?ogretmen=" + r["id"])
        k = json.loads(b)
        self.assertEqual([(x["ogretmen"], x["ogrenci"], x["model_kod"], x["gl_acc"]) for x in k], [("Can", "Öğr", "karmaH", 48.2)])
        gecici = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, gecici, True)
        with open(os.path.join(gecici, "o.json"), "w", encoding="utf-8") as f:
            json.dump({"log": [{"msg": "AKTARIM", "aktarim": {"kod": "reL", "ad": "RE"}}]}, f)
        # 09.12: ders olay günlüğü ve kontrol noktaları pakete girer; ders kareleri (yüzlerce MB) girmez
        for klasor, ad in (("ders_olay", "D1_s1.jsonl"), ("ders_olcum", "D1_s1.jsonl"), ("ders_kare", "D1_s1.jsonl")):
            os.makedirs(os.path.join(gecici, klasor))
            with open(os.path.join(gecici, klasor, ad), "w", encoding="utf-8") as f:
                f.write('{"olaylar": []}\n')
        with unittest.mock.patch.multiple(server, TEST_DIR=gecici, GL_DB=os.path.join(gecici, "gazelab.db")):
            server.gl_kaydet({"session": {"id": "abcdef12", "status": "completed"},
                              "tablolar": {"yontem": [{"Kod": "karmaH", "Yöntem": "karma", "GL doğruluk px": 48}]}}, "o.json")
            st, b, _ = self.get("/api/admin/bakis_testleri")
            s = json.loads(b)[0]
            self.assertEqual((s["en_iyi"]["kod"], s["aktarim"]["kod"], s["dosya"]), ("karmaH", "reL", "o.json"))
            self.assertEqual(self.get("/api/admin/bakis_dosya?ad=..%2Fserver.py")[0], 404)
            st, b, _ = self.get("/api/admin/bakis_dosya?ad=o.json")
            self.assertEqual((st, json.loads(b)["log"][0]["aktarim"]["kod"]), (200, "reL"))
            st, b, h = self.get("/api/admin/veri_paketi")
            self.assertEqual((st, h["Content-Type"]), (200, "application/zip"))
            import zipfile
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                self.assertTrue({"dersler.db", "gazelab.db", "bakis_testi/o.json", "BENIOKU.txt",
                                 "ders_olay/D1_s1.jsonl", "ders_olcum/D1_s1.jsonl"} <= set(z.namelist()))
                self.assertFalse([n for n in z.namelist() if n.startswith("ders_kare/")])
                with tempfile.TemporaryDirectory() as td:
                    z.extract("dersler.db", td)
                    c = sqlite3.connect(os.path.join(td, "dersler.db"))
                    self.assertEqual(c.execute("SELECT name FROM teachers").fetchone()[0], "Can")
                    c.close()
        self.assertEqual(self.get("/api/admin/veri_paketi", None)[0], 403)

    def test_admin_csv_bom(self):
        st, b, h = self.get("/api/admin/csv?tur=uzun")
        self.assertEqual(st, 200)
        self.assertTrue(b.startswith("﻿".encode("utf-8")))
        self.assertEqual(h["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn('filename="dersnabzi_uzun.csv"', h["Content-Disposition"])

    def test_admin_okuma_lock_beklemez(self):
        _, r = post(self.base, "/api/class", {"name": "T"})
        sonuc = {}

        def oku():
            sonuc["st"] = self.get("/api/admin/dersler")[0]
            sonuc["ders"] = self.get("/api/admin/ders?code=" + r["code"])[0]
            sonuc["csv"] = self.get("/api/admin/csv?tur=uzun")[0]
        with server.LOCK:   # canlı ders kilidi başka iş parçacığında tutuluyor
            th = threading.Thread(target=oku)
            th.start()
            th.join(5)
            self.assertFalse(th.is_alive(), "yönetim okuması LOCK'u bekledi")
        self.assertEqual(sonuc, {"st": 200, "ders": 200, "csv": 200})

    def test_admin_okuma_baglantisi_salt_okunur(self):
        con = server.kayit_okuma()
        self.addCleanup(con.close)
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("INSERT INTO participants VALUES('X', 1)")
        self.assertEqual(server.KAYIT.execute("PRAGMA journal_mode").fetchone()[0], "wal")

    def test_admin_kalite_esik(self):
        st, b, _ = self.get("/api/admin/kalite_esik")
        self.assertEqual((st, "iyi" in json.loads(b)), (200, True))

    def test_yonetici_anahtari_uretilir_ve_kalir(self):
        with unittest.mock.patch.dict(os.environ, {"DERSNABZI_ADMIN_KEY": ""}):
            server._ADMIN_KEY = None
            k = server.yonetici_anahtari()
            with open(os.path.join(server.DATA, "yonetici_anahtari.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read().strip(), k)
            server._ADMIN_KEY = None
            self.assertEqual(server.yonetici_anahtari(), k)

    def test_gorsel_yonetici_anahtariyla(self):
        _, r = post(self.base, "/api/class", {"name": "T"})
        kod, key = r["code"], r["key"]
        _, b, _ = ham(self.base, "/api/material?code=%s&key=%s&name=S&kind=insan" % (kod, key), PNG1)
        mid = json.loads(b)["id"]
        yol = "/api/material/image?code=%s&id=%d" % (kod, mid)
        self.assertEqual(ham(self.base, yol, None, "GET")[0], 403)
        self.assertEqual(ham(self.base, yol + "&admin=yanlis", None, "GET")[0], 403)
        st, b, _ = ham(self.base, yol + "&admin=" + self.ANAHTAR, None, "GET")
        self.assertEqual((st, b), (200, PNG1))


class SaglikVeVeriKlasoru(unittest.TestCase):
    def test_saglik_200(self):
        base, kapat = basla()
        self.addCleanup(kapat)
        with urllib.request.urlopen(base + "/api/saglik") as f:
            self.assertEqual(f.status, 200)
            self.assertEqual(json.loads(f.read()), {"ok": True, "surum": 1})

    def test_paketli_sunucu_yollari(self):
        """PyInstaller (frozen): static/ paketin içinden (sys._MEIPASS), veri yalnız DERSNABZI_DATA'dan."""
        kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        paket = tempfile.mkdtemp()
        veri = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, paket, True)
        self.addCleanup(shutil.rmtree, veri, True)
        kod = ("import sys; sys.frozen = True; sys._MEIPASS = %r; import server; "
               "print(server.STATIC); print(server.DATA); server.KAYIT.close()") % paket
        ortam = dict(os.environ, DERSNABZI_DATA=veri, DERSNABZI_ADMIN_KEY="")
        r = subprocess.run([sys.executable, "-c", kod], cwd=kok, env=ortam, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        satir = r.stdout.strip().splitlines()[-2:]
        self.assertEqual(satir, [os.path.join(paket, "static"), os.path.abspath(veri)])
        self.assertFalse(os.path.exists(os.path.join(paket, "data")))
        ortam.pop("DERSNABZI_DATA")
        r = subprocess.run([sys.executable, "-c", kod], cwd=kok, env=ortam, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("DERSNABZI_DATA", r.stderr)
        self.assertEqual(os.listdir(paket), [])

    def test_saglik_oturum_yankisi(self):
        base, kapat = basla()
        self.addCleanup(kapat)
        with unittest.mock.patch.dict(os.environ, {"DERSNABZI_OTURUM": "abc123-oturum"}):
            with urllib.request.urlopen(base + "/api/saglik") as f:
                self.assertEqual(json.loads(f.read()), {"ok": True, "surum": 1, "oturum": "abc123-oturum"})

    def test_data_argumani(self):
        eski = (server.DATA, server.KAYIT, server._ADMIN_KEY)
        gecici = tempfile.mkdtemp()
        yeni = os.path.join(gecici, "alt", "veri")
        def geri():
            server.KAYIT.close()
            server.DATA, server.KAYIT, server._ADMIN_KEY = eski
            shutil.rmtree(gecici, ignore_errors=True)
        self.addCleanup(geri)
        with unittest.mock.patch.dict(os.environ, {"DERSNABZI_ADMIN_KEY": ""}):
            server._ADMIN_KEY = "eski-anahtar"
            eski_td, eski_gl = server.TEST_DIR, server.GL_DB
            self.addCleanup(lambda: (setattr(server, "TEST_DIR", eski_td), setattr(server, "GL_DB", eski_gl)))
            server.veri_klasoru_ayarla(yeni)
            self.assertEqual(server.DATA, os.path.abspath(yeni))
            self.assertTrue(os.path.isdir(yeni))
            kayit.ders_ekle(server.KAYIT, "ABC123", "T", None, 1.0)
            self.assertTrue(os.path.exists(os.path.join(yeni, "dersler.db")))
            with contextlib.redirect_stdout(io.StringIO()) as cikti:
                anahtar = server.yonetici_anahtari()
            self.assertIn(os.path.join(os.path.abspath(yeni), "yonetici_anahtari.txt"), cikti.getvalue())
            self.assertNotEqual(anahtar, "eski-anahtar")
            self.assertEqual(server.TEST_DIR, os.path.join(os.path.abspath(yeni), "test_kayitlari"))
            self.assertEqual(server.GL_DB, os.path.join(server.TEST_DIR, "gazelab.db"))
            with open(os.path.join(yeni, "yonetici_anahtari.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read().strip(), anahtar)


class DersOlcum(unittest.TestCase):
    """/api/olcum: ders sırasındaki bakış ölçümleri öğrenci başına jsonl dosyasına eklenir (ders bitmiş olsa da)."""
    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)
        self.td = tempfile.mkdtemp()
        eski = server.TEST_DIR
        server.TEST_DIR = self.td
        self.addCleanup(lambda: (setattr(server, "TEST_DIR", eski), shutil.rmtree(self.td, ignore_errors=True)))
        _, r = post(self.base, "/api/class", {"name": "T"})
        self.kod, self.key = r["code"], r["key"]
        _, j = post(self.base, "/api/join", {"onay": ONAY, "code": self.kod, "name": "Ali"})
        self.sid = j["sid"]

    def satirlar(self):
        with open(os.path.join(self.td, "ders_olcum", f"{self.kod}_{self.sid}.jsonl"), encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def test_eklenir_ve_sunucu_zamani_yazilir(self):
        kod, r = post(self.base, "/api/olcum", {"code": self.kod, "sid": self.sid, "olcum": [{"tur": "tiklama", "hataAna": 80}]})
        self.assertEqual((kod, r["n"]), (200, 1))
        kod, _ = post(self.base, "/api/olcum", {"code": self.kod, "sid": self.sid, "olcum": [{"tur": "ders_ici"}, {"tur": "ders_sonu"}]})
        self.assertEqual(kod, 200)
        S = self.satirlar()
        self.assertEqual([x["tur"] for x in S], ["tiklama", "ders_ici", "ders_sonu"])
        self.assertTrue(all(isinstance(x["sunucuT"], float) for x in S))

    def test_ders_bittikten_sonra_da_kabul(self):
        kod, _ = post(self.base, "/api/event", {"code": self.kod, "key": self.key, "type": "end"})
        self.assertEqual(kod, 200)
        self.assertTrue(server.CLASSES[self.kod]["ended"])
        kod, _ = post(self.base, "/api/olcum", {"code": self.kod, "sid": self.sid, "olcum": [{"tur": "ders_sonu"}]})
        self.assertEqual(kod, 200)

    def test_gecersiz_ve_kayitsiz_reddedilir(self):
        for g, beklenen in (({"code": self.kod, "sid": "s_ffff", "olcum": [{}]}, 404),
                            ({"code": "../x", "sid": self.sid, "olcum": [{}]}, 400),
                            ({"code": self.kod, "sid": self.sid, "olcum": []}, 400),
                            ({"code": self.kod, "sid": self.sid, "olcum": [1, 2]}, 400)):
            kod, _ = post(self.base, "/api/olcum", g)
            self.assertEqual(kod, beklenen, g)
        with unittest.mock.patch.object(server, "OLCUM_MAX_BYTES", 100):
            kod, _ = post(self.base, "/api/olcum", {"code": self.kod, "sid": self.sid, "olcum": [{"x": "y" * 200}]})
        self.assertEqual(kod, 413)
        self.assertFalse(os.path.exists(os.path.join(self.td, "ders_olcum")))


class DersVeri(unittest.TestCase):
    """/api/ders-veri: ders sırasında kare kare öznitelik ve olay partileri öğrenci başına iki jsonl dosyasına eklenir."""
    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)
        self.td = tempfile.mkdtemp()
        eski = server.TEST_DIR
        server.TEST_DIR = self.td
        self.addCleanup(lambda: (setattr(server, "TEST_DIR", eski), shutil.rmtree(self.td, ignore_errors=True)))
        _, r = post(self.base, "/api/class", {"name": "T"})
        self.kod, self.key = r["code"], r["key"]
        _, j = post(self.base, "/api/join", {"onay": ONAY, "code": self.kod, "name": "Ali"})
        self.sid = j["sid"]

    def satirlar(self, klasor):
        yol = os.path.join(self.td, klasor, f"{self.kod}_{self.sid}.jsonl")
        if not os.path.exists(yol):
            return []
        with open(yol, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def test_kare_ve_olay_ayri_dosyalara_eklenir(self):
        kod, r = post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid, "baslik": {"bsAd": ["a"]},
                                                    "kareler": [{"kt": 1.5, "ep": 1, "p3": [1, 2, 3, 4, 5, 6, 7]}, {"kt": 1.6, "yok": 1}],
                                                    "olaylar": [[1000, "odak", 0], [1001, "tus"]]})
        self.assertEqual((kod, r["kare"], r["olay"]), (200, 2, 2))
        kod, r = post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid, "olaylar": [[1002, "odak", 1]]})
        self.assertEqual((kod, r["kare"], r["olay"]), (200, 0, 1))
        K, O = self.satirlar("ders_kare"), self.satirlar("ders_olay")
        self.assertEqual(len(K), 1)
        self.assertEqual(K[0]["baslik"], {"bsAd": ["a"]})
        self.assertEqual([k["kt"] for k in K[0]["kareler"]], [1.5, 1.6])
        self.assertEqual([len(x["olaylar"]) for x in O], [2, 1])
        self.assertTrue(all(isinstance(x["sunucuT"], float) and "sunucuSurum" in x for x in K + O))

    def test_beden_ayri_dosyaya(self):
        kod, r = post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid,
                                                    "beden": [{"tur": "el", "ep": 1, "eller": []}, {"tur": "govde", "ep": 2, "n": None}]})
        self.assertEqual((kod, r["kare"], r["olay"], r["beden"]), (200, 0, 0, 2))
        B = self.satirlar("ders_beden")
        self.assertEqual([x["tur"] for x in B[0]["beden"]], ["el", "govde"])
        self.assertEqual(self.satirlar("ders_kare") + self.satirlar("ders_olay"), [])
        kod, _ = post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid, "beden": [1]})
        self.assertEqual(kod, 400)

    def test_ders_bittikten_sonra_da_kabul(self):
        post(self.base, "/api/event", {"code": self.kod, "key": self.key, "type": "end"})
        self.assertTrue(server.CLASSES[self.kod]["ended"])
        kod, _ = post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid, "kareler": [{"kt": 1}]})
        self.assertEqual(kod, 200)

    def test_gecersiz_ve_kayitsiz_reddedilir(self):
        for g, beklenen in (({"code": self.kod, "sid": "s_ffff", "kareler": [{}]}, 404),
                            ({"code": "../x", "sid": self.sid, "kareler": [{}]}, 400),
                            ({"code": self.kod, "sid": self.sid}, 400),
                            ({"code": self.kod, "sid": self.sid, "kareler": [1]}, 400),
                            ({"code": self.kod, "sid": self.sid, "olaylar": [[]]}, 400),
                            ({"code": self.kod, "sid": self.sid, "kareler": "x"}, 400)):
            kod, _ = post(self.base, "/api/ders-veri", g)
            self.assertEqual(kod, beklenen, g)
        with unittest.mock.patch.object(server, "DERS_VERI_MAX_BYTES", 100):
            kod, _ = post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid, "kareler": [{"x": "y" * 200}]})
        self.assertEqual(kod, 413)
        self.assertEqual(self.satirlar("ders_kare") + self.satirlar("ders_olay"), [])


class VeriDurumuVeCikis(DersVeri):
    """Öğretmen paneli veri durumu (/api/ders-veri sayaçları, katılımcı bilgisi) ve sunucunun gördüğü çıkış/dönüş (nabız kesilmesi)."""
    def ogrenci(self):
        return server.CLASSES[self.kod]["students"][self.sid]

    def test_veri_sayaclari_ve_katilimci(self):
        bas = {"gozluk": "gozluk", "ekranBoyu": {"yontem": "kart", "kartInc": 15.6, "pxMm": 3.9, "inc": None, "kaynak": "bu_oturum"}}
        post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid, "baslik": bas,
                                           "kareler": [{"kt": 1, "lm": [0.1], "re": [1]}, {"kt": 2, "yok": 1}], "olaylar": [[1, "tik"]]})
        kod, _ = post(self.base, "/api/ders-veri", {"code": self.kod, "sid": self.sid, "yedekten": True, "kareler": [{"kt": 3, "lm": [0.2]}]})
        self.assertEqual(kod, 200)
        v = self.ogrenci()["veri"]
        self.assertEqual((v["kare"], v["lm"], v["re"], v["yuzsuz"], v["olay"], v["parti"], v["yedekten"]), (3, 2, 1, 1, 1, 2, 1))
        self.assertTrue(self.satirlar("ders_kare")[1]["yedekten"])
        self.assertNotIn("yedekten", self.satirlar("ders_kare")[0])
        p = server.public_student(self.ogrenci(), server.now())
        self.assertEqual(p["veri"]["kare"], 3)
        self.assertLessEqual(p["veri"]["kareYas"], 2)
        self.assertEqual(p["katilimci"], {"gozluk": "gozluk", "ekranBoyu": {"yontem": "kart", "inc": None, "kartInc": 15.6, "pxMm": 3.9, "kaynak": "bu_oturum"}})

    def test_gecersiz_katilimci_degeri_yazilmaz(self):
        self.assertIsNone(server.temiz_ekran_boyu({"yontem": "tahmin", "inc": 15}))
        self.assertEqual(server.temiz_ekran_boyu({"yontem": "inc", "inc": 500})["inc"], None)
        st = {}
        server.katilimci_guncelle(st, "x", None)
        self.assertEqual(st["katilimci"], {})
        p = server.public_student(server.make_student("s_abcd", "Yeni"), server.now())
        self.assertIsNone(p["veri"])   # hiç gelmediyse None ("veri yok"), 0 değil

    def test_sekme_gizli_ve_odak_yok_ayrilma_suresi(self):
        s = self.ogrenci()
        cls = server.CLASSES[self.kod]
        t0 = server.now()
        with server.LOCK:
            server.record_metrics(cls, s, {"attention": 50, "energy": 50, "emotion": "notr", "odakYok": True}, t0)
            server.record_metrics(cls, s, {"attention": 50, "energy": 50, "emotion": "notr", "tabHidden": True}, t0 + 4)
            p = server.public_student(s, t0 + 5)
            self.assertEqual(p["ayriSn"], 5)            # ilk ayrılmadan bu yana (odak → sekme gizli kesintisiz)
            self.assertEqual((p["tabHidden"], p["odakYok"]), (True, False))
            server.record_metrics(cls, s, {"attention": 50, "energy": 50, "emotion": "notr"}, t0 + 6)
            self.assertIsNone(server.public_student(s, t0 + 6)["ayriSn"])   # döndü

    def test_nabiz_kesilince_cikis_donunce_donus(self):
        s = self.ogrenci()
        cls = server.CLASSES[self.kod]
        t0 = server.now()
        with server.LOCK:
            server.record_metrics(cls, s, {"attention": 50, "energy": 50, "emotion": "notr"}, t0)
            server.cikis_tespit(cls, t0 + 3)                       # eşik altında: çıkış yok
            server.cikis_tespit(cls, t0 + server.OFFLINE_AFTER + 1)
            server.cikis_tespit(cls, t0 + server.OFFLINE_AFTER + 5)  # bir kez yazılır
        server.sunucu_olay_yaz()
        O = self.satirlar("ders_olay")
        self.assertEqual(len(O), 1)
        self.assertEqual(O[0]["kaynak"], "sunucu")
        ep, tur, veri = O[0]["olaylar"][0]
        self.assertEqual((tur, ep), ("cikis_sunucu", int(t0 * 1000)))
        self.assertEqual(veri["esikSn"], server.OFFLINE_AFTER)
        self.assertEqual(s["cikis_n"], 1)
        with server.LOCK:
            server.record_metrics(cls, s, {"attention": 50, "energy": 50, "emotion": "notr"}, t0 + 30)
        server.sunucu_olay_yaz()
        O = self.satirlar("ders_olay")
        self.assertEqual(O[1]["olaylar"][0][1], "donus")
        self.assertEqual(O[1]["olaylar"][0][2]["boslukSn"], 30.0)
        self.assertIsNone(s["cikti"])

    def test_nabiz_hic_gelmediyse_cikis_yazilmaz(self):
        cls = server.CLASSES[self.kod]
        with server.LOCK:
            server.cikis_tespit(cls, server.now() + 100)
        server.sunucu_olay_yaz()
        self.assertEqual(self.satirlar("ders_olay"), [])


class KodSurumu(unittest.TestCase):
    def test_git_yoksa_none(self):
        with unittest.mock.patch("subprocess.run", side_effect=OSError("git yok")):
            self.assertIsNone(server.kod_surumu())

    def test_degisiklik_isareti(self):
        class R:
            def __init__(self, out): self.returncode, self.stdout = 0, out
        with unittest.mock.patch("subprocess.run", side_effect=[R("abc1234\n"), R(" M static/gaze.js\n")]):
            self.assertEqual(server.kod_surumu(), "abc1234+degisik")
        with unittest.mock.patch("subprocess.run", side_effect=[R("abc1234\n"), R("")]):
            self.assertEqual(server.kod_surumu(), "abc1234")


class KareKaydi(unittest.TestCase):
    """/api/testlog-kare: bakış testi kare başına öznitelikleri ayrı dosyaya yazılır (ortak eğitim)."""
    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)
        self.td = tempfile.mkdtemp()
        eski = server.TEST_DIR
        server.TEST_DIR = self.td
        self.addCleanup(lambda: (setattr(server, "TEST_DIR", eski), shutil.rmtree(self.td, ignore_errors=True)))

    def test_gecerli_yazilir_ve_ustune_yazilir(self):
        govde = {"kareKimlik": "20261125_090000_ab12", "baslik": {"surum": 1}, "kareler": [{"a": "bakarak", "t": 5, "h": [100, 200, 1]}]}
        kod, r = post(self.base, "/api/testlog-kare", govde)
        self.assertEqual((kod, r["ok"], r["dosya"], r["kare"]), (200, True, "20261125_090000_ab12_kare.json.gz", 1))
        govde["kareler"].append({"a": "bakarak", "t": 70})
        kod, r = post(self.base, "/api/testlog-kare", govde)
        self.assertEqual((kod, r["kare"]), (200, 2))
        with gzip.open(os.path.join(self.td, r["dosya"]), "rt", encoding="utf-8") as f:
            self.assertEqual(json.load(f), {**govde, "sunucuSurum": server.SURUM})   # sunucu kendi kod sürümünü ekler
        self.assertEqual(sorted(os.listdir(self.td)), ["20261125_090000_ab12_kare.json.gz"])   # .tmp kalmaz

    def test_eski_sikistirilmamis_kopya_silinir(self):
        open(os.path.join(self.td, "20261125_090000_ab12_kare.json"), "w").write("{}")
        kod, r = post(self.base, "/api/testlog-kare", {"kareKimlik": "20261125_090000_ab12", "kareler": []})
        self.assertEqual(sorted(os.listdir(self.td)), ["20261125_090000_ab12_kare.json.gz"])

    def test_gecersiz_reddedilir(self):
        for g in ({"kareKimlik": "20261125_090000_ab12", "kareler": {}}, {"kareKimlik": "../../x", "kareler": []},
                  {"kareKimlik": "20261125_090000_a/b", "kareler": []}, {"kareKimlik": None, "kareler": []}):
            kod, _ = post(self.base, "/api/testlog-kare", g)
            self.assertEqual(kod, 400, g)
        self.assertEqual(os.listdir(self.td), [])

    def _gzip_post(self, ham):
        r = urllib.request.Request(self.base + "/api/testlog-kare", gzip.compress(ham),
                                   {"Content-Type": "application/json", "Content-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(r) as f:
                return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_gzipli_govde_acilir(self):   # 14.12: tarayıcı CompressionStream ile sıkıştırıp gönderir
        govde = {"kareKimlik": "20261214_090000_ab12", "kareler": [{"a": "bakarak", "t": i} for i in range(50)]}
        ham = json.dumps(govde).encode()
        kod, r = self._gzip_post(ham)
        self.assertEqual((kod, r["kare"], r["bayt"]), (200, 50, len(ham)))
        self.assertLess(r["ag_bayt"], len(ham))
        with gzip.open(os.path.join(self.td, r["dosya"]), "rt", encoding="utf-8") as f:
            self.assertEqual(json.load(f)["kareler"], govde["kareler"])

    def test_gzip_acilinca_sinir_asilirsa_reddedilir(self):   # sıkıştırma bombası: açılmış boy da sınıra tabi
        ham = json.dumps({"kareKimlik": "20261214_090000_ab12", "kareler": ["y" * 5000]}).encode()
        with unittest.mock.patch.object(server, "KARE_MAX_BYTES", 1000):
            kod, _ = self._gzip_post(ham)
            kod2, _ = self._gzip_post(b"bozuk")
        self.assertEqual((kod, kod2), (413, 400))
        self.assertEqual(os.listdir(self.td), [])

    def test_fazla_boyut_reddedilir(self):
        with unittest.mock.patch.object(server, "KARE_MAX_BYTES", 200):
            kod, r = post(self.base, "/api/testlog-kare", {"kareKimlik": "20261125_090000_ab12", "kareler": ["y" * 500]})
        self.assertEqual(kod, 413)
        self.assertEqual(os.listdir(self.td), [])


class IsiTestiKaydi(unittest.TestCase):
    """/api/testlog-isi: ısı testi ham verisi ana test kaydından ayrı dosyaya yazılır."""
    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)
        self.td = tempfile.mkdtemp()
        eski = server.TEST_DIR
        server.TEST_DIR = self.td
        self.addCleanup(lambda: (setattr(server, "TEST_DIR", eski), shutil.rmtree(self.td, ignore_errors=True)))

    def test_gecerli_veri_yazilir(self):
        govde = {"isiKimlik": "20261124_101500_ab12", "veri": {"gorseller": [{"ad": "a", "kareler": [{"t": 1}]}]}}
        kod, r = post(self.base, "/api/testlog-isi", govde)
        self.assertEqual((kod, r["ok"], r["dosya"]), (200, True, "20261124_101500_ab12_isi.json"))
        with open(os.path.join(self.td, r["dosya"]), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {**govde, "sunucuSurum": server.SURUM})   # sunucu kod sürümünü ekler

    def test_gecersiz_json_reddedilir(self):
        rq = urllib.request.Request(self.base + "/api/testlog-isi", b"{bozuk", {"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as h:
            urllib.request.urlopen(rq)
        self.assertEqual(h.exception.code, 400)
        kod, _ = post(self.base, "/api/testlog-isi", {"isiKimlik": "abcdefgh12", "veri": []})
        self.assertEqual(kod, 400)
        self.assertEqual(os.listdir(self.td), [])

    def test_fazla_boyut_reddedilir_kirpilmaz(self):
        with unittest.mock.patch.object(server, "ISI_MAX_BYTES", 200):
            kod, r = post(self.base, "/api/testlog-isi", {"isiKimlik": "abcdefgh12", "veri": {"x": "y" * 500}})
        self.assertEqual(kod, 413)
        self.assertIn("çok büyük", r["error"])
        self.assertEqual(os.listdir(self.td), [])
        # ana kaydın 8 MB sınırından büyük ama 64 MB altındaki veri kabul edilir
        kod, _ = post(self.base, "/api/testlog-isi", {"isiKimlik": "abcdefgh12", "veri": {"x": "y" * 9_000_000}})
        self.assertEqual(kod, 200)

    def test_dosya_adi_yol_kacisina_izin_vermez(self):
        for kotu in ("../../evil", "..\evil", "a/b/cccccccc", "abc", "x" * 61, "ab cdefgh1", None, 12345678):
            kod, _ = post(self.base, "/api/testlog-isi", {"isiKimlik": kotu, "veri": {}})
            self.assertEqual(kod, 400, kotu)
        self.assertEqual(os.listdir(self.td), [])
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.td), "evil_isi.json")))


class VeriEnv(unittest.TestCase):
    def test_env_ile_varsayilan_klasor_olusmaz(self):
        kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        veri = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, veri, True)
        yeni = os.path.join(veri, "x")
        env = dict(os.environ, DERSNABZI_DATA=yeni)
        kod = ("import os,server;print(server.DATA);print(server.KAYIT.execute('PRAGMA database_list').fetchone()[2]);"
               "print(server.TEST_DIR);print(server.GL_DB)")
        o = subprocess.run([sys.executable, "-c", kod], cwd=kok, env=env, capture_output=True, text=True, check=True)
        d, db, td, gl = o.stdout.splitlines()[:4]
        self.assertEqual(os.path.normcase(d), os.path.normcase(os.path.abspath(yeni)))
        self.assertEqual(os.path.normcase(db), os.path.normcase(os.path.join(os.path.abspath(yeni), "dersler.db")))
        self.assertEqual(os.path.normcase(td), os.path.normcase(os.path.join(os.path.abspath(yeni), "test_kayitlari")))
        self.assertEqual(os.path.normcase(gl), os.path.normcase(os.path.join(td, "gazelab.db")))
        self.assertTrue(os.path.exists(os.path.join(yeni, "dersler.db")))


class UstSurecIzleme(unittest.TestCase):
    """DERSNABZI_OTURUM varsa stdin kapanınca (Electron öldü) sunucu sonlanır; yoksa etkilenmez."""

    def baslat(self, oturum):
        import socket
        import time
        kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        veri = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, veri, True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = dict(os.environ, DERSNABZI_DATA=veri, PYTHONIOENCODING="utf-8")
        env.pop("DERSNABZI_OTURUM", None)
        if oturum:
            env["DERSNABZI_OTURUM"] = "test-oturum"
        p = subprocess.Popen([sys.executable, os.path.join(kok, "server.py"), "--port", str(port), "--data", veri],
                             cwd=kok, env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def temizle():
            if p.poll() is None:
                p.kill()
                p.wait(10)
        self.addCleanup(temizle)
        son = time.time() + 20
        while time.time() < son:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/api/saglik" % port, timeout=1) as f:
                    if f.status == 200:
                        return p
            except Exception:
                time.sleep(0.2)
        self.fail("sunucu başlamadı")

    def test_oturumla_stdin_kapaninca_cikar(self):
        p = self.baslat(oturum=True)
        p.stdin.close()
        self.assertIsNotNone(p.wait(timeout=5))

    def test_oturumsuz_stdin_kapanmasi_etkilemez(self):
        import time
        p = self.baslat(oturum=False)
        p.stdin.close()
        time.sleep(3)
        self.assertIsNone(p.poll())

    def test_ust_surec_oldugunda_borular_da_kapaninca_cikar(self):
        """Electron ölünce stdin/stdout/stderr boruları birlikte kapanır: bekçinin print'i patlasa da süreç çıkmalı."""
        import socket
        import time
        kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        veri = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, veri, True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        bilgi = os.path.join(veri, "bilgi.txt")
        ust = """
import os, subprocess, sys, time, urllib.request
env = dict(os.environ, DERSNABZI_OTURUM='t', DERSNABZI_DATA=sys.argv[3], PYTHONIOENCODING='utf-8')
p = subprocess.Popen([sys.executable, sys.argv[1], '--port', sys.argv[2], '--data', sys.argv[3]], env=env,
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
son = time.time() + 20
while time.time() < son:
    try:
        urllib.request.urlopen('http://127.0.0.1:%s/api/saglik' % sys.argv[2], timeout=1).read()
        break
    except Exception:
        time.sleep(0.2)
else:
    os._exit(3)
open(sys.argv[4], 'w').write(str(p.pid))
os._exit(0)
"""
        r = subprocess.run([sys.executable, "-c", ust, os.path.join(kok, "server.py"), str(port), veri, bilgi],
                           cwd=kok, timeout=40)
        self.assertEqual(r.returncode, 0)
        pid = int(open(bilgi).read())

        def yasiyor():
            if os.name == "nt":
                out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True).stdout
                return str(pid) in out
            try:
                os.kill(pid, 0)
                return True
            except OSError:
                return False

        def temizle():
            if yasiyor():
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
                else:
                    os.kill(pid, 9)
        self.addCleanup(temizle)
        son = time.time() + 10
        while time.time() < son and yasiyor():
            time.sleep(0.2)
        self.assertFalse(yasiyor(), "sunucu yetim kaldı")
        with socket.socket() as s:
            s.bind(("127.0.0.1", port))   # port serbest


class SinifTesti(unittest.TestCase):
    """Sınıf testi (25.11): KVKK onayı, bakış testi kaydının derse bağlanması, ara kaydın üzerine yazılması, cihaz bilgisi."""
    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)
        self.td = tempfile.mkdtemp()
        eski_td, eski_gl = server.TEST_DIR, server.GL_DB
        server.TEST_DIR, server.GL_DB = self.td, os.path.join(self.td, "gazelab.db")
        self.addCleanup(lambda: (setattr(server, "TEST_DIR", eski_td), setattr(server, "GL_DB", eski_gl),
                                 shutil.rmtree(self.td, ignore_errors=True)))

    def ogrenci(self):
        _, r = post(self.base, "/api/class", {"name": "T"})
        kod = r["code"]
        _, j = post(self.base, "/api/join", {"onay": ONAY, "code": kod, "name": "Ali"})
        return kod, j["sid"]

    def test_join_onaysiz_400_onayli_200_db(self):
        _, r = post(self.base, "/api/class", {"name": "T"})
        kod = r["code"]
        for onay in (None, {}, {"surum": ""}, "evet", {"t": 5}):
            st, _ = post(self.base, "/api/join", {"code": kod, "name": "Ali", "onay": onay})
            self.assertEqual(st, 400, onay)
        self.assertEqual(server.KAYIT.execute("SELECT COUNT(*) FROM students").fetchone()[0], 0)
        t = server.now() - 5
        st, j = post(self.base, "/api/join", {"code": kod, "name": "Ali", "onay": {"surum": "2026-11-25", "t": t}})
        self.assertEqual(st, 200)
        row = server.KAYIT.execute("SELECT onay_t, onay_surum FROM students WHERE sid=?", (j["sid"],)).fetchone()
        self.assertAlmostEqual(row["onay_t"], t, places=3)
        self.assertEqual(row["onay_surum"], "2026-11-25")
        # saçma istemci saati: sunucu saati yazılır
        st, j2 = post(self.base, "/api/join", {"code": kod, "name": "Veli", "onay": {"surum": "2026-11-25", "t": 12}})
        onay_t = server.KAYIT.execute("SELECT onay_t FROM students WHERE sid=?", (j2["sid"],)).fetchone()[0]
        self.assertLess(abs(onay_t - server.now()), 60)

    def test_testlog_kimlikle_uzerine_yazar(self):
        g = {"kimlik": "20261125_093000_ab12cd", "cihaz": "Windows NT 10.0", "log": [{"msg": "ara"}]}
        _, r1 = post(self.base, "/api/testlog", g)
        _, r2 = post(self.base, "/api/testlog", {**g, "log": [{"msg": "ara"}, {"msg": "son"}], "durum": "bitti"})
        self.assertEqual(r1["dosya"], r2["dosya"])
        self.assertEqual(r1["dosya"], "20261125_093000_Windows-NT-10-0_ab12cd.json")
        dosyalar = [f for f in os.listdir(self.td) if f.endswith(".json")]
        self.assertEqual(dosyalar, [r1["dosya"]])
        with open(os.path.join(self.td, r1["dosya"]), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["log"]), 2)
        for kotu in ("../../x", "abc", "20261125_093000_a/b", 5):
            st, _ = post(self.base, "/api/testlog", {**g, "kimlik": kotu})
            self.assertEqual(st, 400, kotu)

    def test_testlog_ders_sid_ile_bakis_testleri_satiri(self):
        kod, sid = self.ogrenci()
        g = {"kimlik": "20261125_093000_ab12cd", "cihaz": "Win", "log": [], "ders": kod, "sid": sid, "ad": "Ali"}
        _, r = post(self.base, "/api/testlog", g)
        self.assertEqual(r["dosya"], f"20261125_093000_{kod}_{sid[2:8]}_Win_ab12cd.json")
        rows = server.KAYIT.execute("SELECT * FROM bakis_testleri").fetchall()
        self.assertEqual([(x["lesson_code"], x["sid"], x["dosya"], x["durum"]) for x in rows], [(kod, sid, r["dosya"], "ara")])
        s = server.public_student(server.CLASSES[kod]["students"][sid], server.now())
        self.assertEqual(s["bakisTesti"]["durum"], "suruyor")
        post(self.base, "/api/testlog", {**g, "durum": "bitti", "glAcc": 84.26, "model": "karma + baş turu"})
        rows = server.KAYIT.execute("SELECT * FROM bakis_testleri").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["durum"], rows[0]["gl_acc"], rows[0]["model"]), ("bitti", 84.3, "karma + baş turu"))
        s = server.public_student(server.CLASSES[kod]["students"][sid], server.now())
        self.assertEqual((s["bakisTesti"]["durum"], s["bakisTesti"]["glAcc"]), ("bitti", 84.3))
        # bitti ama model aktarılamadı (yetersiz ölçüm): panelde "bitmedi"
        post(self.base, "/api/testlog", {**g, "kimlik": "20261125_094000_ffff01", "durum": "bitti", "model": None})
        s = server.public_student(server.CLASSES[kod]["students"][sid], server.now())
        self.assertEqual(s["bakisTesti"]["durum"], "bitmedi")

    def test_gec_kalan_ara_kayit_son_kaydi_ezmez(self):
        kod, sid = self.ogrenci()
        g = {"kimlik": "20261125_100000_cd34ef", "cihaz": "Win", "ders": kod, "sid": sid, "ad": "Ali"}
        son = {**g, "log": [{"msg": str(i)} for i in range(5)], "durum": "bitti", "glAcc": 90, "model": "karma"}
        _, r = post(self.base, "/api/testlog", son)
        # geç kalan ara kayıt: daha kısa günlük, durum yok
        st, r2 = post(self.base, "/api/testlog", {**g, "log": [{"msg": "0"}]})
        self.assertEqual((st, r2["dosya"], r2.get("atlandi")), (200, r["dosya"], True))
        # daha uzun ama durumsuz (bitti'den ara'ya dönüş) de yazılmaz
        _, r3 = post(self.base, "/api/testlog", {**g, "log": [{"msg": "x"}] * 9})
        self.assertTrue(r3.get("atlandi"))
        with open(os.path.join(self.td, r["dosya"]), encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual((len(d["log"]), d["durum"]), (5, "bitti"))
        row = server.KAYIT.execute("SELECT durum, gl_acc, model FROM bakis_testleri").fetchone()
        self.assertEqual(tuple(row), ("bitti", 90.0, "karma"))
        self.assertEqual(server.CLASSES[kod]["students"][sid]["bakis"]["durum"], "bitti")
        self.assertFalse([f for f in os.listdir(self.td) if f.endswith(".tmp")])
        # sunucu yeniden başladı (bellek boş): diskteki dosyadan anlaşılır
        server.TESTLOG_SON.clear()
        _, r4 = post(self.base, "/api/testlog", {**g, "log": [{"msg": "0"}]})
        self.assertTrue(r4.get("atlandi"))
        # bitti'den sonra daha uzun bitti kaydı yazılır
        _, r5 = post(self.base, "/api/testlog", {**son, "log": son["log"] + [{"msg": "ek"}]})
        self.assertNotIn("atlandi", r5)

    def test_bakis_testi_durdu_kaydedilir(self):
        # 09.12: yüz profilinde duran deneme "bitti" değil "durdu" olarak kaydedilir; ara kayıt onu geri almaz
        con = server.KAYIT
        kayit.bakis_testi_yaz(con, "D", "s_1", 1, "d.json", "durdu")
        kayit.bakis_testi_yaz(con, "D", "s_1", 2, "d.json", "ara")
        self.assertEqual(con.execute("SELECT durum FROM bakis_testleri").fetchone()[0], "durdu")

    def test_bakis_testi_satiri_bittiden_araya_donmez(self):
        con = server.KAYIT
        kayit.bakis_testi_yaz(con, "D", "s_1", 1, "a.json", "bitti", 80.0, "karma")
        kayit.bakis_testi_yaz(con, "D", "s_1", 2, "a.json", "ara", None, None)
        self.assertEqual(tuple(con.execute("SELECT durum, gl_acc, model FROM bakis_testleri").fetchone()), ("bitti", 80.0, "karma"))

    def test_gecersiz_ders_etiketlenmez_ama_kaydedilir(self):
        kod, sid = self.ogrenci()
        for ders, s in (("YOKKOD", sid), (kod, "s_000000000000"), ("../x", sid), (kod, "../../a")):
            st, r = post(self.base, "/api/testlog", {"cihaz": "Win", "log": [], "ders": ders, "sid": s})
            self.assertEqual(st, 200)
            self.assertNotIn(kod, r["dosya"])
            with open(os.path.join(self.td, r["dosya"]), encoding="utf-8") as f:
                self.assertFalse(json.load(f)["dersBagli"])
        self.assertEqual(server.KAYIT.execute("SELECT COUNT(*) FROM bakis_testleri").fetchone()[0], 0)

    def test_test_kaydi_cihaz_tam_ve_ozet(self):
        tam = ornek_cihaz_tam()
        tam["fazla"] = 1
        st, r = post(self.base, "/api/testlog", {"cihaz": "Win", "log": [], "cihazTam": tam, "gazelab": {
            "session": {"id": "kayit123", "device": {"ua": "u", "cihazTam": tam, "cihazOzet": {"sahte": 1}}},
            "tablolar": {"asama": [{"Aşama": "a", "Kamera fps (gerçek)": 30, "İşleme fps": 12}]}}})
        self.assertEqual(st, 200)
        with open(os.path.join(self.td, r["dosya"]), encoding="utf-8") as f:
            j = json.load(f)
        self.assertNotIn("fazla", j["cihazTam"])
        self.assertEqual((j["cihazOzet"]["tarayici"], j["cihazOzet"]["cekirdek"]), ("Chrome", 4))
        self.assertEqual(j["cihazOzet"]["kameraFpsOlculen"], 30)   # ölçülen: aşama tablosundan
        gd = j["gazelab"]["session"]["device"]
        self.assertEqual(gd["ua"], "u")
        self.assertNotIn("fazla", gd["cihazTam"])   # dosyadaki GazeLab kopyası da temiz
        self.assertNotIn("sahte", gd["cihazOzet"])
        self.assertEqual(r["cihazOzet"]["cekirdek"], 4)   # yanıtta özet (yerel yedek CSV'si için)
        # aşama tablosu yoksa ölçülen yok
        st, r = post(self.base, "/api/testlog", {"cihaz": "Win", "log": [], "cihazTam": tam})
        self.assertIsNone(r["cihazOzet"]["kameraFpsOlculen"])

    def test_kurulum_cihaz2_sinirlanir(self):
        k = server.temiz_kurulum({"tarayici": "Chrome 131", "cihaz2": {
            "cekirdek": 99999, "bellekGB": True, "gpu": "G" * 500, "ua": "U" * 900,
            "uaVeri": {"brands": [{"brand": "B" * 99, "version": "1"}] * 20, "platform": "Windows", "mobile": "x"}}})
        c = k["cihaz2"]
        self.assertEqual(c["cekirdek"], 1024)
        self.assertIsNone(c["bellekGB"])
        self.assertEqual((len(c["gpu"]), len(c["ua"])), (120, 300))
        self.assertEqual(len(c["uaVeri"]["brands"]), 6)
        self.assertEqual(len(c["uaVeri"]["brands"][0]["brand"]), 40)
        self.assertIsNone(c["uaVeri"]["mobile"])
        self.assertEqual(server.cihaz_ozet(k), {"tarayici": "Chrome 131", "cekirdek": 1024, "gpu": "G" * 120, "isletimSistemi": None,
                                                "bellekGB": None, "kamera": None, "kameraCozunurluk": None, "kameraFps": None,
                                                "islemeFps": None})
        bos = server.temiz_kurulum({"cihaz2": {"cekirdek": None, "bellekGB": None, "gpu": None, "ua": None, "uaVeri": None}})["cihaz2"]
        self.assertEqual(bos, {"cekirdek": None, "bellekGB": None, "gpu": None, "ua": None, "uaVeri": None})
        self.assertNotIn("cihaz2", server.temiz_kurulum({"tarayici": "x"}))
        # metrics yoluyla da kurulum kaydına girer
        kod, sid = self.ogrenci()
        post(self.base, "/api/metrics", {"code": kod, "sid": sid, "attention": 50, "energy": 50, "face": True,
                                         "kurulum": {"tarayici": "Edge 131", "cihaz2": {"cekirdek": 8, "gpu": "ANGLE (Intel)"}}})
        setup = json.loads(server.KAYIT.execute("SELECT setup FROM setups").fetchone()[0])
        self.assertEqual((setup["cihaz2"]["cekirdek"], setup["cihaz2"]["gpu"]), (8, "ANGLE (Intel)"))



def ornek_cihaz_tam():
    """cihaz.js cihazTamTopla çıktısı biçiminde örnek (Windows 11, Chrome, Intel GPU, USB kamera)."""
    return {
        "surum": 1, "zaman": "2026-11-25T08:00:00.000Z",
        "tarayici": {"ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0",
                     "uaVeri": {"brands": [{"brand": "Google Chrome", "version": "131"}], "mobile": False, "platform": "Windows"},
                     "uaYuksek": {"platformVersion": "15.0.0", "architecture": "x86", "bitness": "64", "model": "", "wow64": False,
                                  "fullVersionList": [{"brand": "Not_A Brand", "version": "24.0.0.0"},
                                                      {"brand": "Google Chrome", "version": "131.0.6778.86"}]},
                     "uaYuksekNeden": None},
        "islemci": {"mantiksalCekirdek": 4, "cpuModel": None, "cpuModelNeden": "tarayıcı vermez"},
        "bellek": {"deviceMemoryGB": 8, "bellekNot": "tarayıcı ≤8 GB'a yuvarlar", "jsHeapLimitMB": 4096},
        "gpu": {"webglVendor": "Google Inc. (Intel)", "webglRenderer": "ANGLE (Intel, Intel(R) UHD Graphics 620)", "webglNeden": None,
                "webgl2": True, "webgpu": False, "webgpuAdapter": None, "webgpuNeden": "WebGPU yok"},
        "ekran": {"width": 1920, "height": 1080, "dpr": 1, "tamEkran": True, "genisletilmis": None},
        "kamera": {"label": "HD Webcam (0c45:6340)", "ayar": {"width": 1280, "height": 720, "frameRate": 30, "deviceIdOz": "a1b2c3d4e5f6"},
                   "yetenek": {"maxWidth": 1920, "maxHeight": 1080, "maxFrameRate": 30}, "videoGirisSayisi": 1,
                   "videoGirisEtiketleri": ["HD Webcam (0c45:6340)"], "neden": None},
        "ag": None,
        "diger": {"dil": "tr-TR", "saatDilimi": "Europe/Istanbul", "platform": "Win32", "dokunmatikNokta": 0,
                  "crossOriginIsolated": False, "mediapipeDelegate": "GPU", "isci": True},
    }


class CihazTam(unittest.TestCase):
    def test_temizleyici_sinirlar_bilinmeyen_null(self):
        c = ornek_cihaz_tam()
        c["bilinmeyen"] = {"x": 1}
        c["gpu"]["webglRenderer"] = "R" * 900
        c["gpu"]["fazla"] = "atılır"
        c["kamera"]["videoGirisEtiketleri"] = ["k"] * 40
        c["tarayici"]["uaYuksek"]["fullVersionList"] = [{"brand": "B", "version": "1", "ek": "x"}] * 30
        c["islemci"]["mantiksalCekirdek"] = True        # yanlış tür -> None
        c["bellek"]["deviceMemoryGB"] = float("nan")     # sonlu değil -> None
        c["ekran"]["width"] = "1920"                     # yanlış tür -> None
        t = server.temiz_cihaz_tam(c)
        self.assertNotIn("bilinmeyen", t)
        self.assertNotIn("fazla", t["gpu"])
        self.assertEqual(len(t["gpu"]["webglRenderer"]), 300)
        self.assertEqual(len(t["kamera"]["videoGirisEtiketleri"]), 16)
        self.assertEqual(len(t["tarayici"]["uaYuksek"]["fullVersionList"]), 16)
        self.assertEqual(t["tarayici"]["uaYuksek"]["fullVersionList"][0], {"brand": "B", "version": "1"})
        self.assertIsNone(t["islemci"]["mantiksalCekirdek"])
        self.assertIsNone(t["bellek"]["deviceMemoryGB"])
        self.assertIsNone(t["ekran"]["width"])
        # null korunur, alınamayan + neden aynen
        self.assertIn("cpuModel", t["islemci"])
        self.assertIsNone(t["islemci"]["cpuModel"])
        self.assertEqual(t["islemci"]["cpuModelNeden"], "tarayıcı vermez")
        self.assertIsNone(t["gpu"]["webgpuAdapter"])
        self.assertIsNone(t["ag"])
        self.assertIsNone(server.temiz_cihaz_tam("x"))
        self.assertIsNone(server.temiz_cihaz_tam(None))
        # derin iç içe veri şema dışında kalır
        derin = server.temiz_cihaz_tam({"kamera": {"ayar": {"width": {"a": {"b": {"c": 1}}}}}})
        self.assertEqual(derin, {"kamera": {"ayar": {"width": None}}})

    def test_ozet_gercek_degerlerden(self):
        t = server.temiz_cihaz_tam(ornek_cihaz_tam())
        asama = [{"Aşama": "a", "Kamera fps (gerçek)": 29.8, "İşleme fps": 14.0},
                 {"Aşama": "b", "Kamera fps (gerçek)": 30.0, "İşleme fps": 10.0},
                 {"Aşama": "c", "Kamera fps (gerçek)": None, "İşleme fps": 12.0}]
        o = server.cihaz_tam_ozet(t, asama)
        self.assertEqual((o["tarayici"], o["tarayiciSurum"]), ("Chrome", "131.0.6778.86"))
        self.assertEqual(o["isletimSistemi"], "Windows 11 (15.0.0)")
        self.assertEqual((o["cekirdek"], o["bellekGB"], o["gpuVendor"]), (4, 8, "Google Inc. (Intel)"))
        self.assertEqual(o["gpu"], "ANGLE (Intel, Intel(R) UHD Graphics 620)")
        self.assertEqual((o["kamera"], o["kameraCozunurluk"], o["kameraFpsAyar"]), ("HD Webcam (0c45:6340)", "1280x720", 30))
        self.assertEqual((o["kameraFpsOlculen"], o["islemeFps"]), (29.9, 12.0))   # ölçülen: aşama medyanı, ayardan ayrı
        self.assertEqual((o["delegate"], o["isci"]), ("GPU", True))
        # veri yoksa None (uydurma yok): UA-CH yok -> UA metni; Windows 10/11 ayırt edilemez
        b = server.cihaz_tam_ozet(server.temiz_cihaz_tam({"tarayici": {"ua": "Mozilla/5.0 (Windows NT 10.0) Firefox/133.0"}}))
        self.assertEqual((b["tarayici"], b["tarayiciSurum"], b["isletimSistemi"]), ("Firefox", "133.0", "Windows 10/11"))
        for a in ("gpu", "cekirdek", "bellekGB", "kamera", "kameraCozunurluk", "kameraFpsAyar", "kameraFpsOlculen", "islemeFps", "delegate", "isci"):
            self.assertIsNone(b[a], a)
        self.assertIsNone(server.cihaz_tam_ozet(None))

    def test_gazelab_oturumu_cihazi_tasir(self):
        gecici = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, gecici, True)
        tam = ornek_cihaz_tam()
        tam["fazla"] = "atılır"
        with unittest.mock.patch.multiple(server, TEST_DIR=gecici, GL_DB=os.path.join(gecici, "gazelab.db")):
            sid = server.gl_kaydet({"session": {"id": "cihaz123", "status": "completed",
                                                "device": {"ua": "x", "browser": "Chrome 131", "screenW": 1920, "cihazTam": tam, "cihazOzet": {"sahte": 1}}},
                                    "tablolar": {"yontem": [{"Kod": "biz", "Yöntem": "bizim", "GL doğruluk px": 120}],
                                                 "asama": [{"Aşama": "bakarak", "Kamera fps (gerçek)": 30, "İşleme fps": 15}]}}, "o.json")
            con = sqlite3.connect(os.path.join(gecici, "gazelab.db"))
            self.addCleanup(con.close)
            d = json.loads(con.execute("SELECT device FROM sessions WHERE id=?", (sid,)).fetchone()[0])
            self.assertEqual((d["ua"], d["browser"], d["screenW"]), ("x", "Chrome 131", 1920))   # eski alanlar aynen
            self.assertNotIn("fazla", d["cihazTam"])
            self.assertEqual(d["cihazTam"]["kamera"]["label"], "HD Webcam (0c45:6340)")
            self.assertNotIn("sahte", d["cihazOzet"])   # istemcinin özeti değil, sunucunun
            self.assertEqual((d["cihazOzet"]["cekirdek"], d["cihazOzet"]["kameraFpsOlculen"], d["cihazOzet"]["islemeFps"]), (4, 30, 15))
            # yöntem satırı cihazla session_id üzerinden birleşir
            r = con.execute("SELECT m.method, json_extract(s.device, '$.cihazOzet.gpu') FROM method_stats m JOIN sessions s ON s.id=m.session_id").fetchone()
            self.assertEqual(r, ("biz", "ANGLE (Intel, Intel(R) UHD Graphics 620)"))
            # cihazTam yoksa özet de yok, eski davranış
            sid2 = server.gl_kaydet({"session": {"id": "cihaz456", "device": {"ua": "y"}}}, "p.json")
            self.assertEqual(json.loads(con.execute("SELECT device FROM sessions WHERE id=?", (sid2,)).fetchone()[0]), {"ua": "y"})

    def test_kurulum_ve_panel_ozeti(self):
        k = server.temiz_kurulum({"tarayici": "Chrome 131", "kamera": "1280x720", "fps": 30, "islemeFps": 15,
                                  "cihaz2": {"cekirdek": 4}, "cihazTam": ornek_cihaz_tam()})
        self.assertEqual(k["cihazTam"]["gpu"]["webglVendor"], "Google Inc. (Intel)")
        o = server.cihaz_ozet(k)
        self.assertEqual(o, {"tarayici": "Chrome 131.0.6778.86", "cekirdek": 4, "gpu": "ANGLE (Intel, Intel(R) UHD Graphics 620)",
                             "isletimSistemi": "Windows 11 (15.0.0)", "bellekGB": 8, "kamera": "HD Webcam (0c45:6340)",
                             "kameraCozunurluk": "1280x720", "kameraFps": 30, "islemeFps": 15})
        self.assertIsNone(server.temiz_kurulum({"cihazTam": "x"})["cihazTam"])


if __name__ == "__main__":
    unittest.main()


class SunucuEkran(unittest.TestCase):
    """Ekran boyu (10.12): laboratuvar betiği IP ile kaydeder; test sayfası IP ya da monitör adıyla bulur; uydurma yok."""
    def setUp(self):
        self.base, self.kapat = basla()
        self.addCleanup(self.kapat)

    def ekran(self, sorgu=""):
        with urllib.request.urlopen(self.base + "/api/ekran" + sorgu) as f:
            return json.loads(f.read())["ekran"]

    def test_bilinmiyorsa_bos(self):
        self.assertIsNone(self.ekran("?ad=Generic%20PnP%20Monitor&w=1920&h=1080"))

    def test_betik_kaydi_ip_ile_bulunur(self):
        k, r = post(self.base, "/api/ekran-kayit", {"bilgisayar": "LAB-1", "monitorler": [
            {"ad": "E2240", "mm": [477, 268], "px": [1920, 1080]}, {"ad": "27B2N3500J", "mm": [597, 336], "px": [2560, 1440]}]})
        self.assertEqual((k, r["kaydedilen"]), (200, 2))
        e = self.ekran("?w=1920&h=1080")
        self.assertEqual((e["ad"], e["inc"], e["kaynak"]), ("E2240", 21.5, "bilgisayar"))
        self.assertEqual(self.ekran("?w=2560&h=1440")["inc"], 27.0)
        # çözünürlük ikisini de tutmuyorsa IP yetmez; ad da yoksa bilinmiyor
        self.assertIsNone(self.ekran("?w=1366&h=768"))
        # model tablosuna da girdi: adla bulunur
        self.assertEqual(self.ekran("?ad=LG%20E2240&w=1366&h=768")["kaynak"], "model_edid")

    def test_gecersiz_kayit_reddedilir(self):
        self.assertEqual(post(self.base, "/api/ekran-kayit", {"monitorler": "x"})[0], 400)
        _, r = post(self.base, "/api/ekran-kayit", {"monitorler": [{"ad": "X", "mm": [1, 1]}]})
        self.assertEqual(r["kaydedilen"], 0)

    def test_yonetici_inc_yazar_ve_sinir(self):
        with unittest.mock.patch.dict(os.environ, {"DERSNABZI_ADMIN_KEY": "k"}):
            server._ADMIN_KEY = None
            self.addCleanup(setattr, server, "_ADMIN_KEY", None)
            r = urllib.request.Request(self.base + "/api/admin/ekran", json.dumps({"ad": "DELL P2219H", "inc": "21,5"}).encode(),
                                       {"Content-Type": "application/json", "X-Admin-Key": "k"})
            with urllib.request.urlopen(r) as f:
                self.assertEqual(f.status, 200)
        e = self.ekran("?ad=DELL%20P2219H&w=1920&h=1080")
        self.assertEqual((e["inc"], e["kaynak"]), (21.5, "model_yonetici"))
        self.assertAlmostEqual(e["mm"][0], 476.1, delta=0.5)   # orandan
        self.assertEqual(post(self.base, "/api/admin/ekran", {"ad": "X", "inc": 20})[0], 403)   # anahtarsız


class EkranlarSaf(unittest.TestCase):
    def test_genel_ad_tanitmaz(self):
        self.assertIsNone(server.ekranlar.ad_anahtar("Generic PnP Monitor"))
        self.assertEqual(server.ekranlar.ad_anahtar("lg e-2240"), "LGE2240")
        # 14.12: dizüstünün kendi ekranı model adı değil (Mac'te gelen ad)
        for ad in ("Yerleşik Retina Ekran", "Built-in Retina Display", "Color LCD"):
            self.assertIsNone(server.ekranlar.ad_anahtar(ad), ad)

    def test_yonetici_degeri_betikle_ezilmez(self):
        E = server.ekranlar.Ekranlar(os.path.join(tempfile.mkdtemp(), "e.json"))
        E.model_yaz("ABC123", None, "yonetici", 24)
        E.model_yaz("ABC123", [400, 300], "edid")
        self.assertEqual(E.d["modeller"]["ABC123"]["inc"], 24)


class EkranBoyuTemiz(unittest.TestCase):
    def test_otomatik_kabul(self):
        e = server.temiz_ekran_boyu({"yontem": "otomatik", "inc": 21.5, "pxMm": 4.03, "kaynak": "bilgisayar", "ad": "E2240"})
        self.assertEqual((e["yontem"], e["inc"], e["kaynak"], e["ad"]), ("otomatik", 21.5, "bilgisayar", "E2240"))
        self.assertIsNone(server.temiz_ekran_boyu({"yontem": "tahmin", "inc": 21.5}))
        self.assertNotIn("ad", server.temiz_ekran_boyu({"yontem": "inc", "inc": 21.5, "ad": "X"}))
