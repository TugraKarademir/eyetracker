// Uygunsuz el hareketi (orta parmak; 14.12, kullanıcı kararı): orta parmak açık, işaret/yüzük/serçe kapalı (başparmak serbest), el dik
// (Parmak.dik) ve bu durum en az TUT sn kesintisiz sürerse bir kez algılanır; BEKLE sn boyunca tekrar algılanmaz.
// Yalnız öğrencinin ekranında uyarı gösterilir ve kalıcı kayda yazılır; öğretmene gitmez (server.py UYGUNSUZ_OGRETMENE).
// Eşikler elle seçildi, doğrulanmadı. Saf; node testinde sentetik el noktalarıyla sınanır (tests/uygunsuz_hareket.test.mjs).
(function (G) {
  const UYGUNSUZ_CFG = { TUT: 1.0, BEKLE: 60 };
  function olustur(acikParmaklar, dik, cfg = {}) {
    const C = { ...UYGUNSUZ_CFG, ...cfg };
    let bas = null, sonAlgi = -Infinity;
    return {
      // t: sn; lm: tek elin noktaları ya da null. Döner: true (algılandı) ya da false
      ekle(t, lm) {
        const a = lm ? acikParmaklar(lm) : null;
        if (!a || !(a[1] && !a[0] && !a[2] && !a[3]) || !dik(lm)) { bas = null; return false; }
        if (bas == null) bas = t;
        if (t - bas >= C.TUT && t - sonAlgi >= C.BEKLE) { sonAlgi = t; bas = null; return true; }
        return false;
      },
    };
  }
  G.UygunsuzHareket = { UYGUNSUZ_CFG, olustur };
})(typeof window !== "undefined" ? window : globalThis);
