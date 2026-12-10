"""veri_seti.py ve yonetim.bas_ozet testleri (09.12)."""
import json
import os
import sqlite3
import tempfile
import unittest

import veri_seti
import yonetim
from kayit import ac, ders_ekle, ogrenci_ekle, katilimci_ekle


class BasOzet(unittest.TestCase):
    def test_bos(self):
        self.assertIsNone(yonetim.bas_ozet([]))
        self.assertIsNone(yonetim.bas_ozet([(1, 0, {"yuzN": 0, "basTasma": 1})]))   # yüz yok: sayılmaz

    def test_tasma_ve_fark(self):
        h = [(1, 0, {"yuzN": 1, "basTasma": 1, "basFark": {"yaw": -4, "pitch": 2, "roll": 1, "dist": 3}}),
             (2, 0, json.dumps({"yuzN": 1, "basTasma": 0, "basFark": {"yaw": 2, "pitch": -6, "roll": 1, "dist": 5}})),
             (3, 1, {"yuzN": 1, "basTasma": 1})]   # gizli sekme: sayılmaz
        r = yonetim.bas_ozet(h)
        self.assertEqual(r["tasma_pct"], 50)
        self.assertEqual(r["tasma_n"], 2)
        self.assertEqual(r["fark"]["yaw"], 3.0)
        self.assertEqual(r["fark_n"], 2)


class VeriSeti(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        kare = {"ders": "D1", "sid": "s1", "ad": "Ali", "kareKimlik": "20261209_100000_abc123", "baslik": {"surum": 2},
                "kareler": [{"a": "bakarak", "h": [10, 20, 1], "ep": 1000, "lm": [0.1] * 6, "p3": [1, 2, 3]},
                            {"a": "bakarak", "h": [10, 20, 1], "ep": 1100, "p3": [1, 2, 3]},
                            {"a": "ayar", "h": None, "ep": 1200}]}
        json.dump(kare, open(os.path.join(self.d, "20261209_100000_abc123_kare.json"), "w"))
        json.dump({"durum": "bitti", "glAcc": 80.4, "cihazOzet": {"kameraCozunurluk": "1280x720"}},
                  open(os.path.join(self.d, "20261209_100000_Ali_abc123.json"), "w"))
        self.con = ac(":memory:")
        ders_ekle(self.con, "D1", "Ders", "Konu", 100)
        katilimci_ekle(self.con, "P01")
        ogrenci_ekle(self.con, "D1", "s1", "Ali", "P01", 101, False)
        self.con.row_factory = sqlite3.Row

    def test_ozet(self):
        r = veri_seti.ozet(self.con, self.d)
        o = r["ozet"]
        self.assertEqual((o["kisi"], o["test"], o["test_biten"], o["etiketli"], o["kare"]), (1, 1, 1, 2, 3))
        self.assertEqual(o["hz_medyan"], 10.0)
        k = r["kisiler"][0]
        self.assertEqual((k["kod"], k["kamera"], k["gl_medyan"]), ("P01", ["1280x720"], 80.4))
        alan = {a["alan"]: a for a in r["alan"]}
        self.assertEqual((alan["lm"]["kare"], alan["lm"]["pct"], alan["p3"]["pct"]), (1, 50, 100))
        self.assertEqual(r["asama"][0]["kare"], 2)
        # ikinci çağrı önbellekten aynı sonucu verir
        self.assertEqual(veri_seti.ozet(self.con, self.d)["ozet"], o)
        self.assertTrue(os.path.exists(os.path.join(self.d, veri_seti.ONBELLEK_AD)))

    def test_bozuk_dosya(self):
        open(os.path.join(self.d, "20261209_110000_dddddd_kare.json"), "w").write("{bozuk")
        r = veri_seti.ozet(self.con, self.d)
        self.assertEqual(len(r["hatali"]), 1)
        self.assertEqual(r["ozet"]["test"], 1)


if __name__ == "__main__":
    unittest.main()
