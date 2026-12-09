// Işık (09.12.2026, kullanıcı kararı). Derste görüntü parlaklığı (kalite q[0]) referansın belirgin altına inip orada kalırsa
// öğrenci uyarılır. (Koyu/beyaz ekran karşılaştırması kaldırıldı: ders sayfası da kalibrasyon gibi koyu tonda.)
// Saf kısımlar node testinde sınanır (tests/ton_isik.test.mjs).
(function (G) {
  function medyan(a) {
    const s = (a || []).filter(Number.isFinite).sort((x, y) => x - y);
    if (!s.length) return null;
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  // Işık azalması: v = karenin parlaklığı (0-255), t = sn. Referans (ref) verilirse odur; yoksa dersin
  // ilk ILK_SN saniyesinin medyanı. Son PENCERE saniyenin medyanı referansın ORAN'ının ya da TABAN'ın altına düşüp en az SURE
  // saniye öyle kalırsa uyarı; sonra BEKLE saniye susar. Kısa karartılar (el, geçen biri) uyarı vermez.
  const VARS = { ORAN: 0.8, TABAN: 40, SURE: 10, PENCERE: 5, BEKLE: 120, ILK_SN: 20 };
  function isikIzle(d, v, t, { ref = null } = {}) {
    d = d ? { ...d, ornek: d.ornek.slice() } : { ornek: [], ilk: [], t0: t, ref: Number.isFinite(ref) ? ref : null, dusukBas: null, sonUyari: null };
    if (!Number.isFinite(v)) return { d, uyari: false, ref: d.ref, oran: null };
    if (d.ref == null) {
      if (t - d.t0 < VARS.ILK_SN) { d.ilk.push(v); return { d, uyari: false, ref: null, oran: null }; }
      d.ref = medyan(d.ilk); d.ilk = [];
      if (d.ref == null) { d.ref = v; }
    }
    d.ornek.push([t, v]);
    while (d.ornek.length && d.ornek[0][0] < t - VARS.PENCERE) d.ornek.shift();
    const m = medyan(d.ornek.map((x) => x[1])), oran = d.ref > 0 ? m / d.ref : null;
    const dusuk = (oran != null && oran < VARS.ORAN) || m < VARS.TABAN;
    let uyari = false;
    if (dusuk) {
      if (d.dusukBas == null) d.dusukBas = t;
      if (t - d.dusukBas >= VARS.SURE && (d.sonUyari == null || t - d.sonUyari >= VARS.BEKLE)) { uyari = true; d.sonUyari = t; }
    } else d.dusukBas = null;
    return { d, uyari, ref: d.ref, oran, deger: m };
  }

  G.TonIsik = { medyan, isikIzle, VARS };
})(typeof window !== "undefined" ? window : globalThis);
