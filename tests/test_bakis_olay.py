"""bakis_olay.py testleri (10.12): yaklaşık fiksasyon ve sıçrama."""
import json
import os
import tempfile
import unittest

import bakis_olay


def kare(ep, x, y, yok=False):
    return {"ep": ep, "yok": 1} if yok else {"ep": ep, "g": [x, y]}


class BakisOlay(unittest.TestCase):
    def test_iki_fiksasyon_bir_sicrama(self):
        K = [kare(i * 80, 100 + (i % 2) * 20, 100) for i in range(6)]          # 0-400 ms: (100,100) civarı
        K += [kare(480 + i * 80, 900, 500 + (i % 2) * 20) for i in range(6)]  # 480-880 ms: (900,500) civarı
        F = bakis_olay.fiksasyonlar([(k["ep"], *k["g"]) for k in K])
        self.assertEqual(len(F), 2)
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "ders_kare"))
        with open(os.path.join(d, "ders_kare", "D1_s1.jsonl"), "w") as f:
            f.write(json.dumps({"kareler": K[:6]}) + "\n" + json.dumps({"kareler": K[6:] + [kare(900, 0, 0, yok=True)]}) + "\n")
        r = bakis_olay.ogrenci(d, "D1", "s1")
        self.assertEqual((r["nokta"], r["fiks"], r["sicrama"]), (12, 2, 1))
        self.assertEqual(r["sicrama_px"], round(((900 - 110) ** 2 + (510 - 100) ** 2) ** 0.5))
        self.assertEqual(bakis_olay.ogrenci(d, "D1", "s1"), r)   # önbellek
        self.assertIsNone(bakis_olay.ogrenci(d, "D1", "yok"))
        self.assertIsNone(bakis_olay.ogrenci(d, "D1", "../x"))

    def test_bosluk_sicrama_sayilmaz(self):
        K = [(i * 80.0, 100.0, 100.0) for i in range(5)] + [(2000 + i * 80.0, 900.0, 900.0) for i in range(5)]
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "ders_kare"))
        with open(os.path.join(d, "ders_kare", "D1_s1.jsonl"), "w") as f:
            f.write(json.dumps({"kareler": [{"ep": e, "g": [x, y]} for e, x, y in K]}) + "\n")
        r = bakis_olay.ogrenci(d, "D1", "s1")
        self.assertEqual((r["fiks"], r["sicrama"]), (2, 0))   # 1,6 sn'lik boşluk: bölüt kesilir

    def test_dagilim_buyukse_fiksasyon_yok(self):
        self.assertEqual(bakis_olay.fiksasyonlar([(i * 80.0, i * 200.0, 0.0) for i in range(10)]), [])


if __name__ == "__main__":
    unittest.main()
