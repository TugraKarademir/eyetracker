"""ODAK (11.12): tarayıcıdaki static/odak_model.js, PyTorch modeliyle (egitim_demo.Model) aynı sonucu verir."""
import json
import re
import os
import subprocess
import tempfile
import unittest

import numpy as np
import torch

from egitim_demo import Model
import odak_egit
from odak_egit import disa_aktar

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _js_tahmin(model_json, re_, p3):
    d = tempfile.mkdtemp()
    yol, girdi = os.path.join(d, "m.json"), os.path.join(d, "g.json")
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(model_json, f)
    with open(girdi, "w", encoding="utf-8") as f:
        json.dump({"re": re_.tolist(), "p3": [[None if np.isnan(v) else float(v) for v in r] for r in p3]}, f)
    js = ("const fs=require('fs');require(process.argv[1]);const M=Odak.yukle(JSON.parse(fs.readFileSync(process.argv[2],'utf8')));"
          "const G=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));"
          "console.log(JSON.stringify(G.re.map((r,i)=>Odak.tahmin(M,r,G.p3[i].map(v=>v==null?NaN:v)))));")
    out = subprocess.run(["node", "-e", js, os.path.join(KOK, "static", "odak_model.js"), yol, girdi],
                         capture_output=True, text=True, check=True).stdout
    return np.array(json.loads(out))


def _ornek(n=4):
    rng = np.random.default_rng(1)
    ort, ss = rng.normal(size=59).astype(np.float32), (rng.random(59) + 0.5).astype(np.float32)
    re_ = rng.random((n, 1652)).astype(np.float32)
    p3 = rng.normal(size=(n, 7)).astype(np.float32); p3[1, 3] = np.nan   # eksik değer → 0
    goz = re_[:, 52:].reshape(-1, 2, 20, 40)
    goz = (goz - goz.mean((2, 3), keepdims=True)) / (goz.std((2, 3), keepdims=True) + 1e-3)
    geo = (np.concatenate([re_[:, :52], np.nan_to_num(p3)], 1) - ort) / ss
    return ort, ss, re_, p3, torch.from_numpy(goz.astype(np.float32)), torch.from_numpy(geo.astype(np.float32))


class OdakJs(unittest.TestCase):
    def test_js_python_ayni(self):
        torch.manual_seed(3)
        m = Model(59).eval()
        ort, ss, re_, p3, g, x = _ornek()
        with torch.no_grad():
            beklenen = m(g, x).numpy()
        np.testing.assert_allclose(_js_tahmin(disa_aktar(m, ort, ss, {"surum": 0}), re_, p3), beklenen, atol=1e-4)

    def test_topluluk_ortalama(self):
        """11.12: birden çok model → tarayıcı tahminlerin ortalamasını verir."""
        torch.manual_seed(4)
        ms = [Model(59).eval() for _ in range(3)]
        ort, ss, re_, p3, g, x = _ornek()
        with torch.no_grad():
            beklenen = np.mean([m(g, x).numpy() for m in ms], 0)
        np.testing.assert_allclose(_js_tahmin(disa_aktar(ms, ort, ss, {"surum": 0}), re_, p3), beklenen, atol=1e-4)

    def test_eski_bicim_okunur(self):
        """ODAK-1 dosyası (tek 'katmanlar') yeni yükleyiciyle aynı sonucu verir."""
        torch.manual_seed(5)
        m = Model(59).eval()
        ort, ss, re_, p3, g, x = _ornek()
        J = disa_aktar(m, ort, ss, {"surum": 0})
        J["katmanlar"] = J.pop("modeller")[0]["katmanlar"]
        with torch.no_grad():
            beklenen = m(g, x).numpy()
        np.testing.assert_allclose(_js_tahmin(J, re_, p3), beklenen, atol=1e-4)

    def test_gecersiz_girdi_bos(self):
        js = "require(process.argv[1]); console.log(JSON.stringify(Odak.tahmin({ort:[],ss:[],W:{}}, [1,2,3], null)));"
        out = subprocess.run(["node", "-e", js, os.path.join(KOK, "static", "odak_model.js")], capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "null")


class OdakHat(unittest.TestCase):
    """11.12: veri geldikçe tekrar çalışan eğitim hattı: yeni sürüm yazar, eskilerin üzerine yazmaz, sürüm listesi ve geçmiş tutar."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        rng = np.random.default_rng(0)
        n = 48
        D = {"kisi": np.repeat(np.arange(4), n // 4), "re_i": np.arange(n), "re": rng.random((n, 1652)).astype(np.float16),
             "hedef_yas_ms": np.full(n, 500.0), "hedef_n": rng.random((n, 2)).astype(np.float32), "ac": np.full(n, 0.3),
             "p3": rng.normal(size=(n, 7)).astype(np.float32), "kosul": np.tile([1920.0, 1080.0], (n, 1))}
        self.npz = os.path.join(self.d, "egitim_20990101.npz")
        np.savez(self.npz, **D)
        with open(self.npz.replace(".npz", ".json"), "w", encoding="utf-8") as f:
            json.dump({"kosul_sutunlari": ["pencere_w", "pencere_h"]}, f)
        self.cikti, self.gecmis = os.path.join(self.d, "odak"), os.path.join(self.d, "gecmis.json")
        self.ortak = ["--npz", self.npz, "--tur", "1", "--grup", "2", "--cikti", self.cikti, "--gecmis", self.gecmis]

    def test_surumler_birikir_eski_korunur(self):
        y1 = odak_egit.main(self.ortak)
        y2 = odak_egit.main(self.ortak + ["--k", "2", "--olcme"])
        self.assertEqual([os.path.basename(y1), os.path.basename(y2)], ["odak1.json", "odak2.json"])
        S = json.load(open(os.path.join(self.cikti, "surumler.json"), encoding="utf-8"))
        self.assertEqual(S["son"], 2)
        self.assertEqual([s["surum"] for s in S["surumler"]], [1, 2])
        self.assertIsNotNone(S["surumler"][0]["olcum_medyan_px"])
        self.assertIsNone(S["surumler"][1]["olcum_medyan_px"])
        self.assertEqual(len(json.load(open(y2, encoding="utf-8"))["modeller"]), 2)
        self.assertEqual(len(json.load(open(self.gecmis, encoding="utf-8"))), 2)
        once = open(y1, "rb").read()
        with self.assertRaises(SystemExit):
            odak_egit.main(self.ortak + ["--surum", "1", "--olcme"])
        self.assertEqual(open(y1, "rb").read(), once)


class OdakSayfa(unittest.TestCase):
    """Kullanıcı kararı: sayfa hiçbir şey sormaz, kalibrasyon yapmaz, veri kaydetmez ya da göndermez."""
    def test_kayit_ve_gonderim_yok(self):
        s = open(os.path.join(KOK, "static", "odak.html"), encoding="utf-8").read()
        for yasak in ("localStorage", "sendBeacon", "method: \"POST\"", "calibrate(", "/api/", "prompt(", "<select", "<input"):
            self.assertNotIn(yasak, s, yasak)
        self.assertIn("gaze.reKayit = true", s)

    def test_ust_duzey_ad_cakismasi_yok(self):
        """11.12 hatası: sayfa betiği common.js'teki const $'ı yeniden tanımlıyordu; tarayıcı bütün betiği atladı, Başlat çalışmadı."""
        s = open(os.path.join(KOK, "static", "odak.html"), encoding="utf-8").read()
        ad = lambda t: set(re.findall(r"^(?:const|let|var|class|function)\s+([\w$]+)", t, re.M))   # noqa: E731
        dis = set()
        for src in re.findall(r'<script src="/([\w.]+)"', s):
            dis |= ad(open(os.path.join(KOK, "static", src), encoding="utf-8").read())
        ic = ad("\n".join(re.findall(r"<script>(.*?)</script>", s, re.S)))
        self.assertEqual(ic & dis, set())
        # gerekli yardımcılar gerçekten yüklenen dosyalarda
        self.assertTrue({"$", "GazeTracker", "OneEuro"} <= dis)


if __name__ == "__main__":
    unittest.main()
