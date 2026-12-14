"""yonetim.py testleri."""
import json
import unittest

from kayit import (ac, ders_ekle, ders_bitir, ogrenci_ekle, materyal_ekle,
                   materyal_sec, ornek_ekle, katilimci_ekle,
                   bakis_testi_yaz, kurulum_ekle)
import yonetim


def satir(**k):
    r = {"attention": 80, "energy": 50, "emotion": "notr", "face": 1, "away": 0,
         "eyes_closed": 0, "tab_hidden": 0, "gaze_cal": 1, "coarse": 0,
         "share": {"materyal": 1.0}, "mat_pts": [[0.1, 0.1]],
         "gaze": [[-1000, .5, .5], [-500, .5, .6]], "wg_share": None, "head": None}
    r.update(k)
    return r


def kur(kalibreli=True):
    con = ac(":memory:")
    ders_ekle(con, "D1", "Ders", "Konu", 100)
    katilimci_ekle(con, "P01")
    ogrenci_ekle(con, "D1", "s1", "Ali", "P01", 101, False)
    ogrenci_ekle(con, "D1", "s2", "Veli", None, 101, False)
    m1 = materyal_ekle(con, "D1", "Insan", "insan")
    m2 = materyal_ekle(con, "D1", "YZ", "yz")
    materyal_sec(con, "D1", m1, 110)
    cal = 1 if kalibreli else 0
    ornek_ekle(con, "D1", "s1", 112, satir(share={"materyal": 1.0}, gaze_cal=cal))
    ornek_ekle(con, "D1", "s1", 114, satir(share={"materyal": 0.5}, gaze_cal=cal,
                                          emotion="mutlu"))
    ornek_ekle(con, "D1", "s2", 114, satir(share={"materyal": 0.2}, gaze_cal=cal))
    materyal_sec(con, "D1", m2, 120)
    ornek_ekle(con, "D1", "s1", 122, satir(share={"materyal": 0.4}, gaze_cal=cal))
    return con, m1, m2


class YonetimTest(unittest.TestCase):
    def test_materyal_bakma_pct(self):
        con, m1, _ = kur()
        ders_bitir(con, "D1", 200)
        mats = yonetim.ders(con, "D1")["materyaller"]
        ins = [m for m in mats if m["id"] == m1][0]
        # yalnız s1'in iki örneği değil, s2 de var: (1+.5+.2)/3 -> 57
        self.assertEqual(ins["bakma_pct"], 57)
        self.assertEqual(ins["n_kalibreli"], 2)
        self.assertEqual(len(ins["isi"]), 18)
        self.assertEqual(len(ins["isi"][0]), 32)
        self.assertEqual(ins["isi"][1][3], 1.0)

    def test_materyal_bakma_pct_iki_ornek(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "D", "K", 1)
        ogrenci_ekle(con, "D1", "s1", "A", None, 1, False)
        m = materyal_ekle(con, "D1", "I", "insan")
        materyal_sec(con, "D1", m, 0)
        ornek_ekle(con, "D1", "s1", 3, satir(share={"materyal": 1.0}))
        ornek_ekle(con, "D1", "s1", 5, satir(share={"materyal": 0.5}))
        r = yonetim.ders(con, "D1")["materyaller"][0]
        self.assertEqual(r["bakma_pct"], 75)
        self.assertEqual(r["baskin_duygu"], "notr")

    def test_bos_share_olcum_sayilmaz_dolu_share_materyalsiz_sifir(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "D", "K", 1)
        ogrenci_ekle(con, "D1", "s1", "A", None, 1, False)
        m = materyal_ekle(con, "D1", "I", "insan")
        materyal_sec(con, "D1", m, 0)
        ornek_ekle(con, "D1", "s1", 3, satir(share=None))
        ornek_ekle(con, "D1", "s1", 5, satir(share={}))
        r = yonetim.ders(con, "D1")["materyaller"][0]
        self.assertIsNone(r["bakma_pct"])
        ornek_ekle(con, "D1", "s1", 7, satir(share={"materyal": 1.0}))
        ornek_ekle(con, "D1", "s1", 9, satir(share={"konu": 1.0}))
        r = yonetim.ders(con, "D1")["materyaller"][0]
        self.assertEqual(r["bakma_pct"], 50)

    def test_n_bakma_yalniz_katkida_bulunan_ogrenciler(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "D", "K", 1)
        ogrenci_ekle(con, "D1", "s1", "A", None, 1, False)
        ogrenci_ekle(con, "D1", "s2", "B", None, 1, False)
        m = materyal_ekle(con, "D1", "I", "insan")
        materyal_sec(con, "D1", m, 0)
        ornek_ekle(con, "D1", "s1", 3, satir(share={"materyal": 1.0}))
        ornek_ekle(con, "D1", "s2", 3, satir(share=None))   # kalibreli ama share yok
        r = yonetim.ders(con, "D1")["materyaller"][0]
        self.assertEqual(r["n_kalibreli"], 2)
        self.assertEqual(r["n_bakma"], 1)
        self.assertEqual(r["bakma_pct"], 100)

    def test_csv_formul_enjeksiyonu(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "D", "K", 1)
        ogrenci_ekle(con, "D1", "s1", "=CMD()", None, 1, False)
        m = materyal_ekle(con, "D1", "@x", "insan")
        materyal_sec(con, "D1", m, 0)
        ornek_ekle(con, "D1", "s1", 3, satir(mat_pts=[[float("nan"), 0.5]]))
        s = yonetim.csv_uzun(con).splitlines()[1]
        self.assertIn(",'=CMD(),'@x,", s)
        self.assertEqual(len(yonetim.ders(con, "D1")["materyaller"][0]["isi"]), 18)

    def test_kalibresiz_ogrenci_veri_yok(self):
        con, _, _ = kur(kalibreli=False)
        o = yonetim.ogrenci(con, "D1", "s1")
        self.assertEqual(o["bakis"], [])
        self.assertIn(o["kalite"]["not"], ("veri yok", "düşük"))
        m = yonetim.ders(con, "D1")["materyaller"][0]
        self.assertIsNone(m["bakma_pct"])
        self.assertEqual(m["n_kalibreli"], 0)

    def test_ogrenci_bakis_ve_kalite(self):
        con, _, _ = kur()
        o = yonetim.ogrenci(con, "D1", "s1")
        self.assertEqual(o["bakis"][0], [112000 - 1000, .5, .5])
        self.assertEqual(o["kalite"]["kamerada_pct"], 100)
        self.assertEqual(o["kalite"]["kalibreli_pct"], 100)
        self.assertEqual(o["kalite"]["hz"], 1.0)  # 6 nokta / (3*2 sn)
        self.assertEqual(len(o["ornekler"]), 3)

    def test_bitmemis_ders_listede(self):
        con, _, _ = kur()
        r = yonetim.dersler(con)
        self.assertEqual(len(r), 1)
        self.assertIs(r[0]["bitmedi"], True)
        self.assertEqual(r[0]["sure_dk"], round((122 - 100) / 60, 1))
        self.assertEqual(r[0]["n_ogrenci"], 2)
        self.assertEqual(r[0]["n_insan"], 1)
        self.assertEqual(r[0]["n_yz"], 1)

    def test_dersler_filtre(self):
        con, _, _ = kur()
        self.assertEqual(len(yonetim.dersler(con, ara="konu")), 1)
        self.assertEqual(yonetim.dersler(con, ara="yok"), [])
        self.assertEqual(yonetim.dersler(con, bas=500), [])

    def test_karsilastirma_eslesme_koda_gore(self):
        con, _, _ = kur()
        r = yonetim.karsilastirma(con)
        self.assertEqual(len(r["eslesik"]), 1)
        self.assertEqual(r["eslesik"][0]["katilimci"], "P01")
        self.assertEqual(r["eslesik"][0]["insan"]["bakma_pct"], 75)
        self.assertEqual(r["eslesik"][0]["yz"]["bakma_pct"], 40)
        self.assertEqual(r["kodsuz_n"], 1)
        self.assertEqual(r["tur"]["insan"]["n_ornek"], 3)
        self.assertEqual(r["eslesik"][0]["insan"]["n_bakma"], 1)
        self.assertEqual(r["eslesik"][0]["insan"]["n_ogrenci"], 1)

    def test_karsilastirma_ogrenci_basina_ortalama(self):
        # s1: 4 örnek, s2: 1 örnek, s3: kalibresiz 1 örnek. Havuz (örnek ağırlıklı) ortalama farklı çıkardı.
        con = ac(":memory:")
        ders_ekle(con, "D1", "D", "K", 1)
        for sid in ("s1", "s2", "s3"):
            ogrenci_ekle(con, "D1", sid, sid, None, 1, False)
        m = materyal_ekle(con, "D1", "I", "insan")
        materyal_sec(con, "D1", m, 0)
        for t in (3, 5, 7, 9):
            ornek_ekle(con, "D1", "s1", t, satir(share={"materyal": 1.0}, attention=80, energy=50))
        ornek_ekle(con, "D1", "s2", 5, satir(share={"materyal": 0.0}, attention=20, energy=10, emotion="mutlu"))
        ornek_ekle(con, "D1", "s3", 5, satir(gaze_cal=0, share=None, attention=50, energy=30, emotion="mutlu"))
        g = yonetim.karsilastirma(con)["tur"]["insan"]
        self.assertEqual(g["bakma_pct"], 50)        # havuz: 80
        self.assertEqual(g["n_bakma"], 2)           # s3 kalibresiz: bakmaya katılmaz
        self.assertEqual(g["n_ogrenci"], 3)
        self.assertEqual(g["ort_dikkat"], 50.0)     # havuz: 65
        self.assertEqual(g["n_dikkat"], 3)
        self.assertEqual(g["ort_enerji"], 30.0)     # havuz: 40
        self.assertEqual(g["baskin_duygu"], "mutlu")  # havuz: notr (4/6)
        self.assertEqual(g["duygu_pct"], {"mutlu": 67, "notr": 33})
        self.assertEqual(g["n_ornek"], 6)

    def test_csv_uzun_basliklar(self):
        con, _, _ = kur()
        s = yonetim.csv_uzun(con)
        self.assertEqual(
            s.splitlines()[0],
            "ders,katilimci,ogrenci,materyal,tur,sure_sn,bakma_pct,n_bakma_ornek,"
            "n_kalibreli_ornek,ort_dikkat,ort_enerji,baskin_duygu,n_ornek")
        self.assertEqual(len(s.splitlines()), 4)  # s1/insan, s2/insan, s1/yz
        self.assertFalse(s.startswith("﻿"))

    def test_csv_uzun_n_ve_bilinmeyen_sure(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "D", "K", 1)
        ogrenci_ekle(con, "D1", "s1", "A", None, 1, False)
        m = materyal_ekle(con, "D1", "I", "insan")
        materyal_sec(con, "D1", m, 0)
        ornek_ekle(con, "D1", "s1", 3, satir(share={"materyal": 1.0}))
        ornek_ekle(con, "D1", "s1", 5, satir(share=None))             # kalibreli, share yok
        ornek_ekle(con, "D1", "s1", 7, satir(gaze_cal=0, share=None))  # kalibresiz
        # span'ı silinmiş (süresi bilinmeyen) materyal: 0 değil boş
        con.execute("DELETE FROM material_spans")
        import csv as _csv
        import io as _io
        rows = list(_csv.DictReader(_io.StringIO(yonetim.csv_uzun(con))))
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["bakma_pct"], r["n_bakma_ornek"], r["n_kalibreli_ornek"], r["n_ornek"]),
                         ("100", "1", "2", "3"))
        self.assertEqual(r["sure_sn"], "")
        self.assertIsNone(yonetim.ders(con, "D1")["materyaller"][0]["sure_sn"])

    def test_csv_ham(self):
        con, _, _ = kur()
        self.assertEqual(len(yonetim.csv_ham(con, "D1").splitlines()), 5)

    def test_csv_ham_ham_sutunlari(self):
        import csv as _csv, io as _io
        con, _, _ = kur()
        ornek_ekle(con, "D1", "s2", 130, satir(ham={"n": 7, "yaw": {"ort": 0.01, "min": -0.02, "max": 0.03},
                                                  "ifade": {"happy": 0.5}, "pose3": None, "kirpma": 1}))
        rows = list(_csv.DictReader(_io.StringIO(yonetim.csv_ham(con, "D1"))))
        self.assertEqual(len(rows), 5)
        self.assertIn("gecis", rows[0])   # eski sütunlar yerinde
        r = next(x for x in rows if x["t"] == "130.0")
        self.assertEqual((r["ham_n"], r["ham_yaw_ort"], r["ham_yaw_min"], r["ham_ifade_happy"], r["ham_kirpma"]),
                         ("7", "0.01", "-0.02", "0.5", "1"))
        self.assertEqual((r["ham_pose3_dist"], r["ham_ear_ort"]), ("", ""))
        self.assertEqual(json.loads(r["ham"])["n"], 7)
        eski = next(x for x in rows if x["t"] != "130.0")
        self.assertEqual((eski["ham_n"], eski["ham"]), ("", ""))

    def test_ders_zaman_kutulari(self):
        con, _, _ = kur()
        z = yonetim.ders(con, "D1")["zaman"]
        self.assertEqual([k["t"] for k in z], [110, 120])
        self.assertEqual(z[0]["n"], 3)
        self.assertEqual(z[0]["duygular"], {"notr": 2, "mutlu": 1})

    def test_gecis_ornegi_materyale_girmez_ders_toplamina_girer(self):
        con, m1, m2 = kur()
        ornek_ekle(con, "D1", "s2", 121, satir(attention=20))   # paket [119, 121]: m1 -> m2
        self.assertEqual(tuple(con.execute(
            "SELECT material_id, gecis FROM samples WHERE t=121").fetchone()), (None, 1))
        d = yonetim.ders(con, "D1")
        mats = {m["id"]: m["n_ornek"] for m in d["materyaller"]}
        self.assertEqual(mats, {m1: 3, m2: 1})
        self.assertEqual(sum(k["n"] for k in d["zaman"]), 5)
        s2 = next(o for o in d["ogrenciler"] if o["sid"] == "s2")
        self.assertEqual(s2["n_ornek"], 2)
        self.assertEqual(yonetim.dersler(con)[0]["ort_dikkat"], 68.0)   # (80*4 + 20) / 5
        self.assertEqual(yonetim.karsilastirma(con)["tur"]["yz"]["n_ornek"], 1)
        self.assertIn("gecis", yonetim.csv_ham(con, "D1").splitlines()[0])

    def test_baskin_duygu_esitlikte_alfabetik(self):
        rs = [{"lesson_code": "D1", "sid": "s1", "gaze_cal": 0, "share": None, "attention": 1,
               "energy": 1, "emotion": e} for e in ("zorlaniyor", "mutlu")]
        rs += [{"lesson_code": "D1", "sid": "s2", "gaze_cal": 0, "share": None, "attention": 1,
                "energy": 1, "emotion": e} for e in ("notr", "mutlu", "notr", "zorlaniyor")]
        # s1: mutlu .5, zorlaniyor .5; s2: notr .5, mutlu .25, zorlaniyor .25 -> mutlu = zorlaniyor = .375
        for sira in (rs, list(reversed(rs))):
            g = yonetim._grup_ozet(sira)
            self.assertEqual(g["baskin_duygu"], "mutlu")
        self.assertEqual(yonetim._baskin(["zorlaniyor", "mutlu"]), "mutlu")
        self.assertEqual(yonetim._baskin(["mutlu", "zorlaniyor"]), "mutlu")

    def test_kalite_esikleri(self):
        self.assertEqual(yonetim.kalite(95, 85, 9, 150), "iyi")
        self.assertEqual(yonetim.kalite(75, 60, 5, 400), "orta")
        self.assertEqual(yonetim.kalite(None, None, None, None), "veri yok")
        self.assertEqual(yonetim.kalite(50, 10, 1, None), "düşük")


class CihazOnayTest(unittest.TestCase):
    def kur(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "Ders", "Konu", 100)
        ders_ekle(con, "D2", "Ders2", "Konu", 200)
        ogrenci_ekle(con, "D1", "s1", "Ali", None, 101, False, 150.0, "v1")
        ogrenci_ekle(con, "D1", "s2", "Veli", None, 101, False)
        ogrenci_ekle(con, "D2", "s3", "Ayse", None, 201, False)
        return con

    def test_onay(self):
        con = self.kur()
        o = {s["sid"]: s for s in yonetim.ders(con, "D1")["ogrenciler"]}
        self.assertEqual(o["s1"]["onay"], {"var": True, "t": 150.0, "surum": "v1"})
        self.assertFalse(o["s2"]["onay"]["var"])
        self.assertEqual(yonetim.ogrenci(con, "D1", "s1")["onay"]["surum"], "v1")

    def test_bakis_iki_deneme(self):
        con = self.kur()
        bakis_testi_yaz(con, "D1", "s1", 300, "a.json", "ara", None, None)
        bakis_testi_yaz(con, "D1", "s1", 400, "a-2.json", "bitti", 123.4, "E5")
        o = {s["sid"]: s for s in yonetim.ders(con, "D1")["ogrenciler"]}
        self.assertEqual(o["s1"]["bakis"], {"durum": "bitti", "deneme": 2, "gl_acc": 123.4, "model": "E5", "t": 400})
        self.assertEqual(o["s2"]["bakis"]["durum"], "baslamadi")
        self.assertEqual(o["s2"]["bakis"]["deneme"], 0)
        den = yonetim.ogrenci(con, "D1", "s1")["bakis_denemeleri"]
        self.assertEqual([d["dosya"] for d in den], ["a.json", "a-2.json"])

    def test_bakis_bitmedi_ve_suruyor(self):
        con = self.kur()
        bakis_testi_yaz(con, "D1", "s1", 300, "b.json", "bitti", 50.0, None)
        bakis_testi_yaz(con, "D1", "s2", 300, "c.json", "ara", None, None)
        o = {s["sid"]: s for s in yonetim.ders(con, "D1")["ogrenciler"]}
        self.assertEqual(o["s1"]["bakis"]["durum"], "bitmedi")
        self.assertEqual(o["s2"]["bakis"]["durum"], "suruyor")
        bakis_testi_yaz(con, "D1", "s2", 400, "c2.json", "durdu", None, None)   # 09.12: kalibrasyon durdu
        o = {s["sid"]: s for s in yonetim.ders(con, "D1")["ogrenciler"]}
        self.assertEqual(o["s2"]["bakis"]["durum"], "durdu")

    def test_cihaz_ozet_cihaz2den(self):
        s = {"tarayici": "Chrome 120.0.1", "kamera": "1280x720", "fps": 30, "islemeFps": 25, "isci": True,
             "cihaz2": {"cekirdek": 8, "bellekGB": 8, "gpu": "RTX", "ua": "Mozilla Windows NT 10.0",
                        "uaVeri": {"platform": "Windows"}}}
        c = yonetim.cihaz_ozet(s)
        self.assertEqual((c["tarayici"], c["tarayiciSurum"], c["isletimSistemi"]), ("Chrome", "120.0.1", "Windows"))
        self.assertEqual((c["cekirdek"], c["bellekGB"], c["gpu"]), (8, 8, "RTX"))
        self.assertEqual((c["kameraCozunurluk"], c["kameraFpsAyar"], c["islemeFps"], c["isci"]), ("1280x720", 30, 25, True))
        self.assertIsNone(c["kameraFpsOlculen"])
        self.assertIsNone(c["delegate"])

    def test_cihaz_ozet_varsa_kullanilir(self):
        s = {"cihaz2": {"cekirdek": 4}, "cihazOzet": {"cekirdek": 12, "kameraFpsOlculen": 27.5}}
        c = yonetim.cihaz_ozet(s)
        self.assertEqual((c["cekirdek"], c["kameraFpsOlculen"]), (12, 27.5))

    def test_cihaz_tam_alanlari(self):
        tam = {"islemci": {"mantiksalCekirdek": 16}, "gpu": {"webglRenderer": "ANGLE X", "webglVendor": "Google"},
               "kamera": {"label": "Cam", "ayar": {"width": 640, "height": 480, "frameRate": 30}},
               "diger": {"mediapipeDelegate": "GPU", "isci": False}}
        c = yonetim.cihaz_ozet({"cihazTam": tam})
        self.assertEqual((c["cekirdek"], c["gpu"], c["kamera"], c["kameraCozunurluk"], c["kameraFpsAyar"]),
                         (16, "ANGLE X", "Cam", "640x480", 30))
        self.assertEqual((c["delegate"], c["isci"]), ("GPU", False))

    def test_kurulum_yoksa_none(self):
        con = self.kur()
        o = {s["sid"]: s for s in yonetim.ders(con, "D1")["ogrenciler"]}
        self.assertIsNone(o["s1"]["cihaz"])
        self.assertIsNone(yonetim.ogrenci(con, "D1", "s1")["cihaz"])
        self.assertIsNone(yonetim.ogrenci(con, "D1", "s1")["cihaz_tam"])
        self.assertIsNone(yonetim.cihaz_ozet(None))

    def test_bozuk_bicim_cokmez(self):
        con = self.kur()
        for kötü in ("x", [1], 5, None, {"cihazTam": {"gpu": "x"}}, {"cihazTam": {"islemci": 3, "kamera": {"ayar": []}}},
                     {"cihaz2": "x", "cihazOzet": [1]}, {"cihaz2": {"uaVeri": "x"}}, {"cihazOzet": {"gpu": {"a": 1}}}):
            c = yonetim.cihaz_ozet(kötü)
            self.assertTrue(c is None or isinstance(c, dict))
            yonetim.cihaz_tam(kötü)
        kurulum_ekle(con, "D1", "s1", 110, {"cihazTam": {"gpu": "x", "kamera": [], "islemci": "y"}, "cihaz2": 7})
        self.assertEqual(len(yonetim.ders(con, "D1")["ogrenciler"]), 2)
        self.assertIsNotNone(yonetim.ogrenci(con, "D1", "s1"))
        self.assertEqual(len(yonetim.cihazlar(con)), 3)

    def test_cihazlar_tum_dersler(self):
        con = self.kur()
        kurulum_ekle(con, "D1", "s1", 110, {"tarayici": "Edge 1.2", "cihaz2": {"cekirdek": 4}})
        kurulum_ekle(con, "D2", "s3", 210, {"tarayici": "Chrome 9", "kamera": "640x480"})
        liste = yonetim.cihazlar(con)
        self.assertEqual({(r["code"], r["sid"]) for r in liste}, {("D1", "s1"), ("D1", "s2"), ("D2", "s3")})
        r = {x["sid"]: x for x in liste}
        self.assertEqual(r["s1"]["cihaz"]["cekirdek"], 4)
        self.assertEqual(r["s3"]["cihaz"]["kameraCozunurluk"], "640x480")
        self.assertIsNone(r["s2"]["cihaz"])
        self.assertEqual(r["s3"]["ders"], "Ders2")


class YeniVeriTest(unittest.TestCase):
    """09.12: koyu-beyaz karşılaştırması (bakış testi kaydı) ve kamera/ışık özeti (ders olay günlüğü) yönetim ekranında."""

    def setUp(self):
        import tempfile, os
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        os.makedirs(os.path.join(self.dir, "ders_olay"))
        self.os = os

    def tearDown(self):
        self.td.cleanup()

    def yaz(self, ad, veri):
        with open(self.os.path.join(self.dir, ad), "w", encoding="utf-8") as f:
            f.write(veri if isinstance(veri, str) else json.dumps(veri))

    def test_koyu_beyaz_dosyadan(self):
        bt = {"karsilastirma": {"koyu9": {"koyu": 389, "beyaz": 358, "fark": -31, "n": [5, 5]}},
              "parlaklik": {"koyu": 143, "ders": 106}, "model": {"koyu9": 168, "beyaz9": 246},
              "dersModeli": "karmaH", "ton": {"koyu": "#0f141b", "ders": "rgb(246, 247, 249)"}, "noktalar": [{"x": 1}]}
        self.yaz("t1.json", {"beyazTur": bt})
        r = yonetim.koyu_beyaz(self.dir, "t1.json")
        self.assertEqual(r["karsilastirma"]["koyu9"]["beyaz"], 358)
        self.assertEqual(r["parlaklik"], {"koyu": 143, "ders": 106})
        self.assertEqual(r["dersModeli"], "karmaH")
        self.assertNotIn("noktalar", r)                       # ayrıntı dosyada kalır
        self.yaz("t2.json", {"beyazTur": None})
        self.assertIsNone(yonetim.koyu_beyaz(self.dir, "t2.json"))
        self.yaz("t3.json", {"beyazTur": {"hata": "kamera yok"}})
        self.assertEqual(yonetim.koyu_beyaz(self.dir, "t3.json"), {"hata": "kamera yok"})
        self.yaz("bozuk.json", "{")
        self.assertIsNone(yonetim.koyu_beyaz(self.dir, "bozuk.json"))
        self.assertIsNone(yonetim.koyu_beyaz(self.dir, "yok.json"))
        # klasör dışına çıkılmaz: yalnız dosya adı kullanılır (dışarıdaki dosya okunmaz, içerideki aynı ad okunur)
        dis = self.os.path.join(self.os.path.dirname(self.dir), "disari_kb_test.json")
        with open(dis, "w", encoding="utf-8") as f:
            json.dump({"beyazTur": {"hata": "disari"}}, f)
        try:
            self.assertIsNone(yonetim.koyu_beyaz(self.dir, "../disari_kb_test.json"))
        finally:
            self.os.remove(dis)
        self.assertEqual(yonetim.koyu_beyaz(self.dir, "../t1.json")["dersModeli"], "karmaH")
        self.assertIsNone(yonetim.koyu_beyaz(None, "t1.json"))

    def test_koyu_beyaz_ikinci_surum(self):
        # 09.12 2. sürüm: beyaz bölüm mevcut modeli düzeltir; sürüm, düzeltmeden önceki ders modeli ve nokta kaynağı da gelir
        bt = {"surum": 2, "karsilastirma": {"karmaH": {"koyu": 110, "once": 200, "sonra": 130, "tonEtkisi": 90, "duzeltmeEtkisi": -70, "n": [5, 5, 5]}},
              "dersModeli": "karmaH", "dersModeliOnce": "reL", "noktaKaynagi": "kullanılmamış yerler", "noktalar": [{"tur": "beyaz_once"}]}
        self.yaz("v2.json", {"beyazTur": bt})
        r = yonetim.koyu_beyaz(self.dir, "v2.json")
        self.assertEqual(r["surum"], 2)
        self.assertEqual(r["dersModeliOnce"], "reL")
        self.assertEqual(r["noktaKaynagi"], "kullanılmamış yerler")
        self.assertEqual(r["karsilastirma"]["karmaH"]["duzeltmeEtkisi"], -70)
        self.assertNotIn("noktalar", r)

    def test_kamera_isik_olay_gunlugunden(self):
        sat = [
            {"olaylar": [[1000, "kamera", {"width": 1920, "height": 1080, "exposureMode": "manual", "exposureTime": 156.25,
                                           "whiteBalanceMode": "manual", "colorTemperature": 4600, "zoom": 100}],
                         [1000, "kameraMod", {"modSirasi": 1, "istenen": "1920x1080@30", "gelen": "1920x1080@30", "enCok": "1920x1080", "uyari": False}],
                         [1001, "kameraKilit", {"cozulen": ["exposureMode"], "neden": "acilis"}],
                         [1002, "kirpKay", {"neden": "yuz"}], [1003, "kirpKay", {"neden": "kay"}], [1004, "kirpKay", {"neden": "kay"}]]},
            {"olaylar": [[2000, "isikUyari", {"deger": 80, "ref": 120, "oran": 0.67, "refKaynak": "beyaz_tur"}],
                         [2100, "kalite", {"yuzsuzYuzde": 78.1}], [2200, "kalite", {"yuzsuzYuzde": 2.3}],
                         [2300, "konumSonuc", {"once": 1855, "olcek": {"ax": 1.2, "bx": -841, "ay": 1.2, "by": 2217}}],
                         [2400, "istek", ["/api/x", 1, 1, 1]], "bozuk", [2500]]},
        ]
        self.yaz("ders_olay/D1_s1.jsonl", "\n".join(json.dumps(x) for x in sat) + "\n{bozuk satir\n")
        r = yonetim.kamera_isik(self.dir, "D1", "s1")
        self.assertEqual(r["acilislar"], [{"t": 1000, "gelen": "1920x1080@30", "istenen": "1920x1080@30", "enCok": "1920x1080",
                                           "modSirasi": 1, "uyari": False}])
        self.assertEqual(r["kamera"]["exposureMode"], "manual")
        self.assertEqual(r["kamera"]["colorTemperature"], 4600)
        self.assertEqual(r["kamera"]["ptz"], {"zoom": 100})
        self.assertEqual(r["kilit"], [{"t": 1001, "cozulen": ["exposureMode"], "neden": "acilis"}])
        self.assertEqual(r["isikUyari"], [{"t": 2000, "deger": 80, "ref": 120, "oran": 0.67, "refKaynak": "beyaz_tur"}])
        self.assertEqual(r["kirpKay"], {"yuz": 1, "kay": 2})
        self.assertEqual(r["yuzsuzYuzde"], [78.1, 2.3])
        self.assertEqual(r["konumSonuc"], [{"t": 2300, "once": 1855, "olcek": {"ax": 1.2, "bx": -841, "ay": 1.2, "by": 2217}}])
        self.assertEqual(r["konumAtlandi"], 0)
        self.yaz("ders_olay/D1_s2.jsonl", json.dumps({"olaylar": [[1, "konumAtlandi", {"neden": "zaman_asimi"}],
                                                                [2, "konumAtlandi", {"neden": "atla"}]]}) + "\n")
        self.assertEqual(yonetim.kamera_isik(self.dir, "D1", "s2")["konumAtlandi"], 2)
        self.assertIsNone(yonetim.kamera_isik(self.dir, "D1", "s9"))           # günlük yok
        self.assertIsNone(yonetim.kamera_isik(self.dir, "D1", "../x"))         # geçersiz sid
        self.assertIsNone(yonetim.kamera_isik(None, "D1", "s1"))

    def test_ogrenci_yeni_alanlar(self):
        con, _, _ = kur()
        self.yaz("ders_olay/D1_s1.jsonl", json.dumps({"olaylar": [[1, "isikUyari", {"deger": 1}]]}) + "\n")
        o = yonetim.ogrenci(con, "D1", "s1", test_dir=self.dir)
        self.assertEqual(len(o["kamera_isik"]["isikUyari"]), 1)
        self.assertIsNone(yonetim.ogrenci(con, "D1", "s1")["kamera_isik"])    # klasör verilmezse yok (sahte değer yok)


if __name__ == "__main__":
    unittest.main()


class CihazDetayTest(unittest.TestCase):
    """09.12: cihazlar sayfası için ayrıntılı cihaz alanları; ölçülen kamera fps'i bakış testi dosyasından (kaynak belirtilir)."""

    def test_detay_kurulumdan_ve_testten(self):
        import tempfile, os
        kur = {"uzaklikCm": 48, "gecikmeMs": 20, "cihazTam": {
            "ekran": {"width": 2560, "height": 1440, "availWidth": 2560, "availHeight": 1392, "dpr": 1, "colorDepth": 24,
                      "tamEkran": True, "innerW": 2560, "innerH": 1440},
            "bellek": {"jsHeapLimitMB": 4192}, "gpu": {"webgl2": True, "webgpu": True, "webgpuAdapter": {"architecture": "maxwell"}},
            "kamera": {"yetenek": {"maxWidth": 1920, "maxHeight": 1080, "maxFrameRate": 30}, "videoGirisSayisi": 1},
            "ag": {"effectiveType": "4g", "downlinkMbps": 10, "rttMs": 50},
            "diger": {"dil": "tr-TR", "saatDilimi": "Europe/Istanbul", "dokunmatikNokta": 0}}}
        with tempfile.TemporaryDirectory() as td:
            ad = "20261209_112637_XQNFSM_989a89_x.json"
            with open(os.path.join(td, ad), "w", encoding="utf-8") as f:
                json.dump({"cihazOzet": {"kameraFpsOlculen": 29.9}, "katilimci": {"gozluk": "yok",
                           "ekranBoyu": {"yontem": "kart", "inc": 27, "kartInc": 27.5}}}, f)
            bc = yonetim.bakis_cihaz(td, ad)
            self.assertEqual(bc["kameraFpsOlculen"], 29.9)
            d = yonetim.cihaz_detay(kur, bc)
            self.assertIsNone(yonetim.bakis_cihaz(td, "../disari.json"))
        self.assertEqual(d["ekran"], "2560×1440")
        self.assertEqual(d["ekranKullanilabilir"], "2560×1392")
        self.assertEqual(d["kameraMaks"], "1920×1080 @30")
        self.assertEqual(d["agTuru"], "4g")
        self.assertEqual(d["webgpuMimari"], "maxwell")
        self.assertEqual(d["uzaklikCm"], 48)
        self.assertEqual(d["gozluk"], "yok")
        self.assertEqual(d["ekranInc"], 27.5)
        self.assertEqual(d["kameraFpsOlculen"], 29.9)
        self.assertEqual(d["kameraFpsKaynak"], "bakış testi")

    def test_detay_veri_yoksa_none(self):
        d = yonetim.cihaz_detay(None, None)
        self.assertTrue(all(v is None for v in d.values()))
        self.assertEqual(set(d), set(yonetim.CIHAZ_DETAY_ALAN))


class DerslerSayilarTest(unittest.TestCase):
    """09.12: ders listesinde kamerayı açan ve bakış testini bitiren öğrenci sayısı."""

    def test_kamerali_ve_bakis_bitti(self):
        from kayit import kurulum_ekle, bakis_testi_yaz
        con, _, _ = kur()
        r = yonetim.dersler(con)[0]
        self.assertEqual((r["n_kamerali"], r["n_bakis_bitti"]), (0, 0))
        kurulum_ekle(con, "D1", "s1", 105, {"kamera": "1920x1080"})
        kurulum_ekle(con, "D1", "s1", 106, {"kamera": "1920x1080"})
        bakis_testi_yaz(con, "D1", "s1", 107, "a.json", "bitti", 120.0, "karmaH")
        bakis_testi_yaz(con, "D1", "s2", 108, "b.json", "suruyor")
        r = yonetim.dersler(con)[0]
        self.assertEqual((r["n_kamerali"], r["n_bakis_bitti"]), (1, 1))


class KameraYeriIzlemeTest(unittest.TestCase):
    """09.12: kamera konumu beyanı ve hareketli nokta (izleme) sonucu cihaz ayrıntısına girer."""

    def test_kamera_yeri_ve_izleme(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as td:
            ad = "20261209_120000_D1_s1_x.json"
            with open(os.path.join(td, ad), "w", encoding="utf-8") as f:
                json.dump({"katilimci": {"gozluk": "yok", "kameraYeri": {"konum": "ust_orta", "tur": "harici", "kaynak": "beyan"}},
                           "izleme": {"hata": {"biz": {"n": 300, "medyan": 140}, "reL": {"n": 300, "medyan": 95}}, "hizPxSn": 499}}, f)
            d = yonetim.cihaz_detay(None, yonetim.bakis_cihaz(td, ad))
        self.assertEqual(d["kameraKonum"], "ust_orta")
        self.assertEqual(d["kameraTur"], "harici")
        self.assertEqual(d["izlemeEnIyi"], "reL 95 px")

    def test_eski_kayit_none(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "a.json"), "w", encoding="utf-8") as f:
                json.dump({"katilimci": {"kameraYeri": "bozuk"}, "izleme": None}, f)
            d = yonetim.cihaz_detay(None, yonetim.bakis_cihaz(td, "a.json"))
        self.assertIsNone(d["kameraKonum"])
        self.assertIsNone(d["izlemeEnIyi"])


class HamIslemeTest(unittest.TestCase):
    """09.12: işlenen kare/sn ve işçi gecikmesi kurulum satırında boşsa dersin ham ölçümlerinin medyanı (sekme görünürken)."""

    def _kur(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "Ders", "Konu", 100)
        ogrenci_ekle(con, "D1", "s1", "Ali", None, 101, False)
        kurulum_ekle(con, "D1", "s1", 102, {"kamera": "1920x1080", "fps": 30, "isci": True, "islemeFps": None, "gecikmeMs": None})
        for t, fps, gec, gizli in ((104, 10, 60, 0), (106, 20, 80, 0), (108, 30, 100, 0), (110, 0, None, 1), (112, None, None, 0)):
            ornek_ekle(con, "D1", "s1", t, satir(tab_hidden=gizli, ham={"islemeFps": fps, "isciGecikmeMs": gec}))
        return con

    def test_medyan_gorunur_ornekler(self):
        o = yonetim.ham_isleme(self._kur(), "D1", "s1")
        self.assertEqual(o, {"islemeFps": 20, "isciGecikmeMs": 80, "n": 3})

    def test_ogrenci_cihaz_ve_kurulum_satiri(self):
        o = yonetim.ogrenci(self._kur(), "D1", "s1")
        self.assertEqual(o["cihaz"]["islemeFps"], 20)
        self.assertIn("ham", o["cihaz_kaynak"]["islemeFps"])
        k = o["kurulumlar"][0]
        self.assertIsNone(k["setup"]["islemeFps"])            # kayıt olduğu gibi kalır
        self.assertEqual(k["olcum"], {"islemeFps": 20, "isciGecikmeMs": 80, "n": 3})

    def test_olcum_yoksa_none(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "Ders", "Konu", 100)
        ogrenci_ekle(con, "D1", "s1", "Ali", None, 101, False)
        self.assertIsNone(yonetim.ham_isleme(con, "D1", "s1"))

    def test_cihazlar_listesi(self):
        r = [x for x in yonetim.cihazlar(self._kur()) if x["sid"] == "s1"][0]
        self.assertEqual(r["cihaz"]["islemeFps"], 20)
        self.assertEqual(r["cihazDetay"]["isciGecikmeMs"], 80)


class EskiBakisNoktasiTest(unittest.TestCase):
    """09.12: 2 sn örnek penceresinden eski (−3 sn'den önce) bakış noktaları öğrenci görünümüne girmez (bakış testinden kalma)."""

    def test_eski_noktalar_atilir(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "Ders", "Konu", 100)
        ogrenci_ekle(con, "D1", "s1", "Ali", None, 101, False)
        ornek_ekle(con, "D1", "s1", 400, satir(gaze=[[-19752, .8, .1], [-1500, .5, .5], [-200, .4, .4]]))
        b = yonetim.ogrenci(con, "D1", "s1")["bakis"]
        self.assertEqual([p[0] for p in b], [398500, 399800])


class YeniOzetlerTest(unittest.TestCase):
    """14.12: genel (sayfa) bakış ısısı, HSEmotion özeti, bakış durumu (bakisDurum) ve etkileşim özeti."""

    def _ders(self, materyal=False):
        con = ac(":memory:")
        ders_ekle(con, "D1", "Ders", "Konu", 100)
        ogrenci_ekle(con, "D1", "s1", "Ali", None, 101, False)
        ogrenci_ekle(con, "D1", "s2", "Veli", None, 101, False)
        if materyal:
            materyal_sec(con, "D1", materyal_ekle(con, "D1", "I", "insan"), 100)
        hse = {"top": "Happiness", "p": .8, "valence": .5, "arousal": .1}
        ornek_ekle(con, "D1", "s1", 110, satir(gaze=[[-1000, .1, .1], [-500, .1, .1], [-200, 1.2, .5], [-19000, .5, .5]],
                                               ham={"hse": hse, "bakisDurum": "aktif"}))
        ornek_ekle(con, "D1", "s1", 112, satir(gaze=[[-900, .99, .99]], ham={"hse": dict(hse, top="Neutral", valence=-.1, arousal=.3)}))
        ornek_ekle(con, "D1", "s2", 112, satir(gaze=[], gaze_cal=0, ham={"bakisDurum": "model_yok"}))
        ornek_ekle(con, "D1", "s2", 114, satir(gaze=[], gaze_cal=0, ham={"bakisDurum": "model_yok"}))
        ornek_ekle(con, "D1", "s2", 116, satir(gaze=[], gaze_cal=0, ham={"bakisDurum": "kaba"}))
        ornek_ekle(con, "D1", "s2", 118, satir(gaze=[], gaze_cal=0))   # 14.12 öncesi gibi: bakisDurum yok
        return con

    def test_sayfa_isi_materyalsiz(self):
        d = yonetim.ders(self._ders(), "D1")
        z = d["sayfa_isi"]
        self.assertEqual(d["materyaller"], [])
        self.assertEqual((z["nokta"], z["disari"], z["disari_pct"], z["n_ogr"]), (3, 1, 25, 1))   # eski (−19 sn) nokta atılır
        self.assertEqual(len(z["isi"]), 18)
        self.assertEqual(len(z["isi"][0]), 32)
        self.assertEqual(z["isi"][1][3], 1.0)       # (0.1, 0.1) iki nokta → en yoğun
        self.assertEqual(z["isi"][17][31], 0.5)     # (0.99, 0.99) tek nokta

    def test_sayfa_isi_yoksa_none(self):
        con = ac(":memory:")
        ders_ekle(con, "D1", "Ders", "Konu", 100)
        ogrenci_ekle(con, "D1", "s1", "Ali", None, 101, False)
        ornek_ekle(con, "D1", "s1", 110, satir(gaze=[], gaze_cal=0))
        self.assertIsNone(yonetim.ders(con, "D1")["sayfa_isi"])
        self.assertIsNone(yonetim.ders(con, "D1")["hse"])
        self.assertIsNone(yonetim.ogrenci(con, "D1", "s1")["sayfa_isi"])
        self.assertIsNone(yonetim.sayfa_isi([]))

    def test_sayfa_isi_yalniz_disarida(self):
        z = yonetim.sayfa_isi([{"sid": "s", "gaze_cal": 1, "gaze": json.dumps([[-10, 1.5, .5], [-5, -.1, .2]])}])
        self.assertIsNone(z["isi"])
        self.assertEqual((z["nokta"], z["disari"], z["disari_pct"]), (0, 2, 100))

    def test_hse_ders_ve_ogrenci(self):
        con = self._ders()
        h = yonetim.ders(con, "D1")["hse"]
        self.assertEqual(h["n"], 2)
        self.assertEqual(h["n_ogr"], 1)
        self.assertEqual(h["yuzde"], {"Happiness": 50, "Neutral": 50})
        self.assertEqual((h["valence"], h["arousal"]), (0.2, 0.2))
        o = yonetim.ogrenci(con, "D1", "s1")
        self.assertEqual(o["hse"]["n"], 2)
        self.assertEqual(o["hse_zaman"], [[110, .5, .1], [112, -.1, .3]])
        self.assertIsNone(yonetim.ogrenci(con, "D1", "s2")["hse"])
        self.assertEqual(yonetim.ogrenci(con, "D1", "s2")["hse_zaman"], [])

    def test_hse_gecersiz_sinif_sayilmaz(self):
        self.assertIsNone(yonetim.hse_ozet([("s", json.dumps({"hse": {"top": "Joy", "valence": 1}})), ("s", None), ("s", "bozuk")]))

    def test_bakis_durum(self):
        con = self._ders()
        d = yonetim.ders(con, "D1")
        s1, s2 = d["ogrenciler"]
        self.assertEqual(s1["bakis_nokta"], 4)
        self.assertEqual(s2["bakis_nokta"], 0)
        b = s2["bakis_durum"]
        self.assertEqual((b["n"], b["kayitsiz"], b["en_sik_neden"]), (3, 1, "model_yok"))
        self.assertEqual(b["yuzde"], {"model_yok": 67, "kaba": 33})
        o = yonetim.ogrenci(con, "D1", "s1")["bakis_durum"]
        self.assertEqual((o["n"], o["kayitsiz"], o["yuzde"], o["en_sik_neden"]), (1, 1, {"aktif": 100}, None))

    def test_bakis_durum_kayit_yok(self):
        b = yonetim.bakis_durum_ozet([None, json.dumps({"n": 3}), json.dumps({"bakisDurum": "uydurma"})])
        self.assertEqual((b["n"], b["kayitsiz"], b["en_sik_neden"], b["yuzde"]), (0, 3, None, {}))

    def test_etkilesim_ozet(self):
        from kayit import olay_ekle
        con = self._ders()
        olay_ekle(con, "D1", None, 120, "poll", {"id": "p1", "text": "Anladınız mı?", "sure": 20})
        olay_ekle(con, "D1", "s1", 121, "poll_answer", {"id": "p1", "answer": "hayir", "how": "tik"})
        olay_ekle(con, "D1", "s1", 122, "poll_answer", {"id": "p1", "answer": "evet", "how": "bas"})   # son cevap sayılır
        olay_ekle(con, "D1", "s2", 123, "poll_answer", {"id": "p1", "answer": "hayir", "how": "tik"})
        olay_ekle(con, "D1", "s2", 124, "poll_answer", {"id": "p9", "answer": "evet", "how": "tik"})   # soru kaydı yok
        olay_ekle(con, "D1", None, 130, "dikkat_soru", {})
        olay_ekle(con, "D1", "s1", 131, "dikkat_cevap", {"cevap": "evet", "ms": 4000})
        olay_ekle(con, "D1", "s2", 131, "dikkat_cevap", {"cevap": None, "ms": None})
        olay_ekle(con, "D1", "s1", 140, "reaction", {"emoji": "👍", "how": "el"})
        olay_ekle(con, "D1", "s2", 141, "reaction", {"emoji": "👍", "how": "tik"})
        olay_ekle(con, "D1", "s2", 150, "yardim", {"id": "y1"})
        olay_ekle(con, "D1", "s2", 151, "yardim_goruldu", {"id": "y1"})
        olay_ekle(con, "D1", "s1", 160, "uygunsuz", {"hareket": "orta_parmak", "n": 1})
        olay_ekle(con, "D1", "s1", 161, "uygunsuz", {"hareket": "orta_parmak", "n": 2})
        e = yonetim.ders(con, "D1")["etkilesim"]
        p1, p9 = e["sorular"]
        self.assertEqual((p1["text"], p1["evet"], p1["hayir"], p1["cevap_olay"]), ("Anladınız mı?", 1, 1, 3))
        self.assertEqual((p1["bas"], p1["tik"]), ({"evet": 1, "hayir": 0}, {"evet": 0, "hayir": 1}))
        self.assertEqual((p9["text"], p9["t"], p9["evet"]), (None, None, 1))
        dk = e["dikkat"]
        self.assertEqual((dk["gonderim"], dk["kayit"], dk["evet"], dk["cevapsiz"], dk["cevap_pct"], dk["evet_pct"], dk["ort_ms"]),
                         (1, 2, 1, 1, 50, 100, 4000))
        self.assertEqual(e["tepki"], {"n": 2, "sayi": {"👍": 2}, "nasil": {"el": 1, "tik": 1}})
        self.assertEqual(e["ogrenci"]["s1"]["uygunsuz"], 2)
        self.assertEqual(e["ogrenci"]["s2"]["yardim"], 1)
        self.assertEqual(e["ogrenci"]["s2"]["yardim_goruldu"], 1)
        self.assertEqual(e["ogrenci"]["s1"]["poll_answer"], 2)

    def test_etkilesim_bos(self):
        e = yonetim.etkilesim_ozet([])
        self.assertEqual(e["sorular"], [])
        self.assertIsNone(e["dikkat"]["cevap_pct"])
        self.assertEqual(e["ogrenci"], {})
