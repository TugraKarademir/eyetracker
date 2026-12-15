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
import odak_deney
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


def _node(js, *arg):
    out = subprocess.run(["node", "-e", js, os.path.join(KOK, "static", "odak_model.js"), *arg], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _dosya(veri):
    d = tempfile.mkdtemp(); yol = os.path.join(d, "v.json")
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(veri, f)
    return yol


class OdakDeneyJs(unittest.TestCase):
    """14.12: kişi kodu ve varyans çıktılı sürümler tarayıcıda Python ile aynı sonucu verir; çözücü aynı algoritma."""
    def _model(self, kod, varyans, tohum=7):
        torch.manual_seed(tohum)
        m = odak_deney.OdakAg(59, kod, varyans).eval()
        onsel = {"s2": 0.01, "sapma_var": [0.004, 0.003], "kod_var": [0.05] * kod}
        return m, onsel

    def test_kod_ve_varyans_ileri(self):
        m, onsel = self._model(4, True)
        ort, ss, re_, p3, g, x = _ornek()
        kod = np.array([0.3, -0.2, 0.1, 0.5], np.float32); sap = [0.02, -0.01]
        with torch.no_grad():
            o = m(g, x, torch.from_numpy(np.tile(kod, (len(x), 1)))).numpy()
            o0 = m(g, x).numpy()
        J = disa_aktar(m, ort, ss, {"surum": 0, "kisi_onsel": onsel})
        js = ("const fs=require('fs');require(process.argv[1]);const M=Odak.yukle(JSON.parse(fs.readFileSync(process.argv[2],'utf8')));"
              "const G=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));const k={kod:G.kod,sapma:G.sap};"
              "console.log(JSON.stringify({K:M.K,v:M.varyans,a:G.re.map((r,i)=>Odak.tahminAyrinti(M,r,G.p3[i],k)),"
              "b:G.re.map((r,i)=>Odak.tahmin(M,r,G.p3[i]))}));")
        r = _node(js, _dosya(J), _dosya({"re": re_.tolist(), "p3": np.nan_to_num(p3).tolist(), "kod": kod.tolist(), "sap": sap}))
        self.assertEqual((r["K"], r["v"]), (4, True))
        np.testing.assert_allclose([a["xy"] for a in r["a"]], o[:, :2] + sap, atol=1e-4)
        np.testing.assert_allclose([a["sd"] for a in r["a"]], np.exp(0.5 * np.clip(o[:, 2:], -10, 1)), rtol=1e-3)
        np.testing.assert_allclose(r["b"], o0[:, :2], atol=1e-4)   # M.kisi yok → kod 0, sapma 0 (kalibrasyonsuz)

    def test_coz_js_python_ayni(self):
        m, onsel = self._model(4, False)
        ort, ss, re_, p3, g, x = _ornek(6)
        T = np.random.default_rng(2).random((6, 2))
        pre = odak_deney.ozellik(m, ort, ss, re_[:, 52:].reshape(-1, 2, 20, 40).astype(np.float32),
                                 np.concatenate([re_[:, :52], np.nan_to_num(p3)], 1).astype(np.float32))
        c, d = odak_deney.coz(pre, odak_deney.ag_parca(m), T, onsel, 3)
        J = disa_aktar(m, ort, ss, {"surum": 0, "kisi_onsel": onsel})
        js = ("const fs=require('fs');require(process.argv[1]);const M=Odak.yukle(JSON.parse(fs.readFileSync(process.argv[2],'utf8')));"
              "const G=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));"
              "console.log(JSON.stringify(Odak.coz(M,G.re.map((r,i)=>({re:r,p3:G.p3[i],hedef:G.T[i]})),{hedef_sayisi:3})));")
        r = _node(js, _dosya(J), _dosya({"re": re_.tolist(), "p3": np.nan_to_num(p3).tolist(), "T": T.tolist()}))
        np.testing.assert_allclose(r["kod"], c, atol=2e-3)
        np.testing.assert_allclose(r["sapma"], d, atol=2e-3)

    def test_eski_surum_kisi_kodu_yok(self):
        """Eski biçim (Model, 2 çıktı): K = 0, varyans yok, sd null; çözücü yalnız sapma bulur."""
        torch.manual_seed(5)
        m = Model(59).eval()
        ort, ss, re_, p3, g, x = _ornek()
        with torch.no_grad():
            o = m(g, x).numpy()
        js = ("const fs=require('fs');require(process.argv[1]);const M=Odak.yukle(JSON.parse(fs.readFileSync(process.argv[2],'utf8')));"
              "const G=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));const T=G.re.map((r,i)=>Odak.tahmin(M,r,G.p3[i]).map(v=>v+0.1));"
              "const k=Odak.coz(M,G.re.map((r,i)=>({re:r,p3:G.p3[i],hedef:T[i]})),{adim:600});"
              "console.log(JSON.stringify({K:M.K,sd:Odak.tahminAyrinti(M,G.re[0],G.p3[0]).sd,k}));")
        r = _node(js, _dosya(disa_aktar(m, ort, ss, {"surum": 0})), _dosya({"re": re_.tolist(), "p3": np.nan_to_num(p3).tolist()}))
        self.assertEqual(r["K"], 0); self.assertIsNone(r["sd"]); self.assertEqual(r["k"]["kod"], [])
        self.assertTrue(np.all(np.array(r["k"]["sapma"]) > 0.03))   # önsel çeker ama yön doğru


class OdakDeneyParca(unittest.TestCase):
    def test_coz_sapmayi_bulur(self):
        torch.manual_seed(1)
        m = odak_deney.OdakAg(59, 4, False).eval()
        parca = odak_deney.ag_parca(m)
        pre = np.random.default_rng(0).normal(size=(40, 128))
        mu, _ = odak_deney.cikis(pre, parca)
        onsel = {"s2": 1e-4, "sapma_var": [1.0, 1.0], "kod_var": [1.0] * 4}
        c, d = odak_deney.coz(pre, parca, mu + [0.1, -0.05], onsel, 9, adim=800, lr=0.01)
        mu2, _ = odak_deney.cikis(pre, parca, c, d)
        self.assertLess(np.abs(mu2 - (mu + [0.1, -0.05])).mean(), 0.01)

    def test_cogalt(self):
        torch.manual_seed(0)
        g = torch.rand(5, 2, 20, 40)
        a = odak_deney.cogalt(g)
        self.assertEqual(tuple(a.shape), (5, 2, 20, 40))
        self.assertTrue(float(a.min()) >= 0 and float(a.max()) <= 1)
        self.assertGreater(float((a - g).abs().mean()), 0.01)
        n = odak_deney.kesit_norm(a)
        np.testing.assert_allclose(n.mean((2, 3)).numpy(), 0, atol=1e-4)

    def test_egit_deney_kucuk(self):
        rng = np.random.default_rng(0)
        n = 64
        ham = rng.random((n, 2, 20, 40)).astype(np.float32); geo = rng.normal(size=(n, 59)).astype(np.float32)
        y = rng.random((n, 2)).astype(np.float32); kisi = np.repeat(np.arange(4), 16)
        m, ort, ss, kp = odak_deney.egit_deney(ham, geo, y, kisi, 1, kod=4, varyans=True, cogaltma=True, agirlik=np.ones(n))
        self.assertEqual(kp["kod"].shape, (4, 4)); self.assertEqual(kp["sapma"].shape, (4, 2))
        pre = odak_deney.ozellik(m, ort, ss, ham, geo)
        mu, var = odak_deney.cikis(pre, odak_deney.ag_parca(m))
        self.assertEqual(mu.shape, (n, 2)); self.assertTrue((var > 0).all())
        on = odak_deney.kisi_onsel(pre, odak_deney.ag_parca(m), y.astype(np.float64), kisi, kp)
        self.assertEqual(len(on["kod_var"]), 4)

    def test_nokta_hedefleri_alt_kume(self):
        A = ["bakarak", "duzeltme"]
        anahtar, hn, asama = [], [], []
        for h, (x, y) in enumerate(odak_deney.IZGARA9):
            for _ in range(4):
                anahtar.append((0, 0, h)); hn.append([x, y]); asama.append(0)
        sec, hed = odak_deney.nokta_hedefleri(anahtar, np.array(hn), np.array(asama), A)
        self.assertEqual(len(set(sec["9"])), 9)
        self.assertTrue(set(sec["3"]) <= set(sec["9"]) and set(sec["1"]) <= set(sec["9"]))
        self.assertEqual(sec["1"], [(0, 0, 4)])   # orta
        self.assertIsNone(odak_deney.nokta_hedefleri(anahtar[:20], np.array(hn[:20]), np.array(asama[:20]), A))

    def test_kova_medyan(self):
        h = np.array([1.0] * 10 + [5.0] * 10 + [np.nan] * 3)
        e = np.array(["a"] * 10 + ["b"] * 10 + ["a"] * 3, dtype=object)
        r = odak_deney.kova_medyan(h, e, np.zeros(23, int), ["a", "b", "c"])
        self.assertEqual((r["a"]["medyan_px"], r["a"]["kare"], r["b"]["medyan_px"], r["c"]["kisi"]), (1.0, 10, 5.0, 0))


class OdakDeneyHat(unittest.TestCase):
    """--deney: genişletilmiş ölçüm + yeni sürüm; surumler.json sözleşmesi (deney, deney_ad, aciklama; son = en büyük; etkin korunur)."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        rng = np.random.default_rng(0)
        satir = []
        for k in range(4):
            for h, xy in enumerate(odak_deney.IZGARA9):
                satir += [(k, 0, h, xy) for _ in range(3)]
            for h in range(4):
                satir += [(k, 1, h, rng.random(2)) for _ in range(3)]
            satir += [(k, 2, -1, rng.random(2)) for _ in range(15)]
        n = len(satir)
        kisi = np.array([s[0] for s in satir]); asama = np.array([s[1] for s in satir], np.int8)
        D = {"kisi": kisi, "test": kisi.astype(np.int16), "asama": asama, "hedef_no": np.array([s[2] for s in satir], np.int16),
             "hedef_n": np.array([s[3] for s in satir], np.float32), "re_i": np.arange(n), "re": rng.random((n, 1652)).astype(np.float16),
             "hedef_yas_ms": np.full(n, 500.0), "ac": np.full(n, 0.3), "p3": rng.normal(size=(n, 7)).astype(np.float32),
             "ep": np.where(kisi[:, None] == 0, np.nan, 1e12 + np.arange(n)[:, None] * 33.0)[:, 0], "t_ms": np.arange(n) * 33.0,
             "kosul": np.tile([1920.0, 1080.0, 1920.0, 1080.0, 21.5], (n, 1))}
        D["kosul"][kisi == 1, 4] = np.nan
        self.npz = os.path.join(self.d, "egitim_20990101.npz")
        np.savez(self.npz, **D)
        with open(self.npz.replace(".npz", ".json"), "w", encoding="utf-8") as f:
            json.dump({"kosul_sutunlari": ["pencere_w", "pencere_h", "ekran_w", "ekran_h", "ekran_inc"],
                       "asama_kodlari": ["bakarak", "duzeltme", "bas_turu"]}, f)
        self.cikti, self.gecmis, self.olc = os.path.join(self.d, "odak"), os.path.join(self.d, "g.json"), os.path.join(self.d, "o.json")
        os.makedirs(self.cikti)
        with open(os.path.join(self.cikti, "surumler.json"), "w", encoding="utf-8") as f:
            json.dump({"son": 1, "etkin": 1, "surumler": [{"surum": 1, "egitim_tarihi": "x", "olcum_medyan_px": 9.0}]}, f)
        with open(os.path.join(self.cikti, "odak1.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.ortak = ["--npz", self.npz, "--tur", "1", "--grup", "2", "--cikti", self.cikti, "--gecmis", self.gecmis, "--olcum-dosyasi", self.olc,
                      "--onbellek", os.path.join(self.d, "onbellek")]

    def test_deney_surum_sozlesmesi(self):
        self.assertIsNone(odak_egit.main(self.ortak + ["--deney", "temel", "--yalniz-olc"]))
        self.assertFalse(os.path.exists(os.path.join(self.cikti, "odak2.json")))
        yol = odak_egit.main(self.ortak + ["--deney", "kisi_kodu+cogaltma"])
        self.assertEqual(os.path.basename(yol), "odak2.json")
        S = json.load(open(os.path.join(self.cikti, "surumler.json"), encoding="utf-8"))
        self.assertEqual((S["son"], S["etkin"]), (2, 1))
        eski, yeni = S["surumler"]
        self.assertEqual((eski["deney"], eski["olcum_medyan_px"], eski["egitim_tarihi"]), ("temel", 9.0, "x"))
        self.assertEqual(yeni["deney"], "kisi_kodu+cogaltma")
        self.assertTrue(yeni["deney_ad"] and yeni["aciklama"])
        J = json.load(open(yol, encoding="utf-8"))
        self.assertEqual((J["kod_boyut"], J["varyans"], J["tiklama_duzeltme"]), (4, False, True))
        G = json.load(open(self.gecmis, encoding="utf-8"))[-1]["olcum"]
        for k in ("medyan_px", "nokta_px", "bas_kovalari", "isik_kovalari", "tiklama", "nokta_cm"):
            self.assertIn(k, G)
        self.assertEqual(set(G["nokta_px"]), {"0", "1", "3", "9"})
        self.assertIsNotNone(G["temel_ayni_olcum"])        # aynı ölçümle temel karşılaştırması
        self.assertEqual(len(json.load(open(self.olc, encoding="utf-8"))), 2)

    def test_onbellek_ayni_olcum(self):
        """Grup modelleri önbellekten yüklenince ölçüm aynı çıkar (yeniden eğitim yok)."""
        odak_egit.main(self.ortak + ["--deney", "kisi_kodu", "--yalniz-olc"])
        self.assertEqual(len(os.listdir(os.path.join(self.d, "onbellek"))), 2)
        odak_egit.main(self.ortak + ["--deney", "kisi_kodu", "--yalniz-olc"])
        a, b = json.load(open(self.olc, encoding="utf-8"))
        self.assertEqual(a["olcum"]["nokta_px"], b["olcum"]["nokta_px"])

    def test_varyans_olcumu(self):
        odak_egit.main(self.ortak + ["--deney", "belirsizlik_tiklama"])
        G = json.load(open(self.gecmis, encoding="utf-8"))[-1]["olcum"]
        self.assertEqual(set(G["belirsizlik"]["en_guvenli_yuzde_medyan_px"]), {"100", "80", "50"})

    def test_zaman_anahtari_ep_yoksa_asama_sirasi(self):
        D = {"test": np.array([0, 0, 0, 1, 1, 1]), "asama": np.array([1, 0, 0, 1, 0, 0]), "ep": np.array([np.nan] * 3 + [50.0, 10.0, 20.0]),
             "t_ms": np.array([0.0, 5.0, 1.0, 0, 0, 0])}
        z = odak_deney.zaman_anahtari(D, np.arange(6), ["a", "b"])
        self.assertEqual(list(np.argsort(z[:3])), [2, 1, 0])   # ep'li testte aşama 0 önce
        self.assertEqual(list(np.argsort(z[3:])), [1, 2, 0])


class OdakSayfaSurum(unittest.TestCase):
    def test_surum_secim_sirasi(self):
        """?surum → etkin → son → 1; deney adı görünür."""
        s = open(os.path.join(KOK, "static", "odak.html"), encoding="utf-8").read()
        f = re.search(r"function surumSec\(liste\) \{(.*?)\n\}", s, re.S).group(1)
        js = f"const SURUM_ISTEK=process.argv[1]||null;function surumSec(liste){{{f}}};" \
             "console.log(JSON.stringify([surumSec({etkin:3,son:5}),surumSec({son:5}),surumSec(null)]));"
        r = subprocess.run(["node", "-e", js, ""], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(r), ["3", "5", "1"])
        r = subprocess.run(["node", "-e", js, "7"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(r), ["7", "7", "7"])
        self.assertIn("deneyAd", s)


if __name__ == "__main__":
    unittest.main()
