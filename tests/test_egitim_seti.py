"""egitim_seti.py testi (10.12): yalnız etiketli yüzlü kareler; olmayan alan uydurulmaz."""
import gzip
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

import egitim_seti


class EgitimSeti(unittest.TestCase):
    def test_uretim(self):
        d = tempfile.mkdtemp(); td = os.path.join(d, "t"); os.makedirs(td)
        K = [{"a": "bakarak", "h": [100, 50, 1], "ep": 1000, "p3": [1, 2, 3, 60, 0, 0, 0], "reB": [7] * 6400},
             {"a": "bakarak", "h": [100, 50, 1], "ep": 1080, "lm": [0.5] * 1434},
             {"a": "ayar", "h": None, "ep": 1100},            # hedefsiz: alınmaz
             {"a": "kontrol", "h": [10, 20, 2], "yok": 1}]   # yüzsüz: alınmaz
        with gzip.open(os.path.join(td, "20261210_100000_abcdef_kare.json.gz"), "wt", encoding="utf-8") as f:
            json.dump({"ders": "D1", "sid": "s1", "ad": "Ali", "kareKimlik": "20261210_100000_abcdef",
                       "baslik": {"pencere": [200, 100]}, "kareler": K}, f)
        cikti = os.path.join(d, "c")
        with mock.patch.object(sys, "argv", ["x", "--test-dir", td, "--db", os.path.join(d, "yok.db"), "--cikti", cikti]):
            egitim_seti.main()
        npz = [f for f in os.listdir(cikti) if f.endswith(".npz")][0]
        D = np.load(os.path.join(cikti, npz))
        self.assertEqual(len(D["kisi"]), 2)
        self.assertEqual(D["hedef_n"][0].tolist(), [0.5, 0.5])
        self.assertEqual(D["hedef_yas_ms"].tolist(), [0, 80])
        self.assertEqual((D["reB_i"].tolist(), D["lm_i"].tolist()), ([0], [1]))
        self.assertTrue(np.isnan(D["p3"][1]).all())   # ikinci karede p3 yok: NaN, uydurulmaz
        A = json.load(open(os.path.join(cikti, npz.replace(".npz", ".json")), encoding="utf-8"))
        self.assertEqual((A["kare"], A["kisi_kaydi"], A["kisiler"][0]["anahtar"]), (2, 1, "D1/s1"))
        # koşul: pencere bilinir, kamera bilgisi yok → NaN (uydurulmaz); her kareye yayılır
        K = dict(zip(A["kosul_sutunlari"], D["kosul"][0].tolist()))
        self.assertEqual(K["pencere_w"], 200.0)
        self.assertTrue(np.isnan(K["kamera_w"]) and np.isnan(K["goz_en_boy"]))
        self.assertEqual(D["kosul"].shape, (2, len(A["kosul_sutunlari"])))

    def test_yuz_yapi(self):
        lm = [0.0] * 1434
        def nok(i, x, y): lm[3 * i], lm[3 * i + 1] = x, y
        for i, x in ((234, 0.3), (454, 0.7), (33, 0.36), (133, 0.44), (362, 0.56), (263, 0.64)): nok(i, x, 0.5)
        for i, y in ((159, 0.49), (145, 0.51), (386, 0.49), (374, 0.51)): nok(i, 0.4 if i in (159, 145) else 0.6, y)
        oran, enboy = egitim_seti.yuz_yapi([lm], (1.0, 1.0))
        self.assertAlmostEqual(oran, 0.3)      # iç köşeler arası 0.12 / yanak 0.4
        self.assertAlmostEqual(enboy, 4.0)     # göz genişliği 0.08 / yüksekliği 0.02


if __name__ == "__main__":
    unittest.main()
