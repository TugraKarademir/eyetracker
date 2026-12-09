// Konum değişince bakış düzeltmesi (kullanıcı kararı 08.12.2026; tasarım: docs/superpowers/specs/2026-12-08-konum-degisince-bakis-duzeltme-design.md).
// Saf işlevler; ders sayfası (student.js) kullanır, node testinde sınanır (tests/konum_duzelt.test.mjs).
//  izle: baş pozu (yaw/pitch °, dist cm) son düzeltme anındaki referansa göre eşiği SURE_MS boyunca kesintisiz aşarsa tetikler
//  olcekUydur: 5 noktadan her eksende hedef = a·tahmin + b (en küçük kareler); a sınırlı, yetersiz veride null
(function (G) {
  // 09.12 kullanıcı kararı: SURE_MS 3 sn → 10 sn, ARA_MS 20 sn → 3 dk (XQNFSM: 5,5 dk'da 6 istek; geniş ekranda köşeye bakarken baş dönüyor)
  const ESIK = { DIST: 8, YAW: 10, PITCH: 8, SURE_MS: 10000, ARA_MS: 180000, BES_PX: 150, A_MIN: 0.6, A_MAX: 1.6, MIN_NOKTA: 4, MIN_KARE: 5 };
  const r1 = (v) => Math.round(v * 10) / 10;
  const sayi = (v) => Number.isFinite(v);
  const fark = (ref, poz) => ({ dist: sayi(poz.dist) && sayi(ref.dist) ? r1(poz.dist - ref.dist) : null,
                                yaw: sayi(poz.yaw) && sayi(ref.yaw) ? r1(poz.yaw - ref.yaw) : null,
                                pitch: sayi(poz.pitch) && sayi(ref.pitch) ? r1(poz.pitch - ref.pitch) : null });
  const asti = (f) => (f.dist != null && Math.abs(f.dist) >= ESIK.DIST) || (f.yaw != null && Math.abs(f.yaw) >= ESIK.YAW)
    || (f.pitch != null && Math.abs(f.pitch) >= ESIK.PITCH);

  // d = { ref, asimT, sonT } (null olabilir); poz = { yaw, pitch, dist } ya da null; t ms. Döner { d, tetik }
  function izle(d, poz, t) {
    const s = { ref: d?.ref ?? null, asimT: d?.asimT ?? null, sonT: d?.sonT ?? null };
    if (!poz) { s.asimT = null; return { d: s, tetik: null }; }
    const p = { yaw: poz.yaw, pitch: poz.pitch, dist: poz.dist };
    if (!s.ref) { s.ref = p; s.asimT = null; return { d: s, tetik: null }; }
    const f = fark(s.ref, p);
    if (!asti(f)) { s.asimT = null; return { d: s, tetik: null }; }
    if (s.asimT == null) s.asimT = t;
    if (t - s.asimT < ESIK.SURE_MS || (s.sonT != null && t - s.sonT < ESIK.ARA_MS)) return { d: s, tetik: null };
    const tetik = { fark: f, ref: s.ref, poz: p };
    return { d: { ref: p, asimT: null, sonT: t }, tetik };
  }

  // L: [{ hedef: [x, y], ort: [x, y], n }] (ekran px). Döner { ax, bx, ay, by, n } ya da null
  function olcekUydur(L) {
    const P = (L || []).filter((o) => o && o.n >= ESIK.MIN_KARE && [...(o.hedef || []), ...(o.ort || [])].length === 4
      && [...o.hedef, ...o.ort].every(sayi));
    if (P.length < ESIK.MIN_NOKTA) return null;
    const eksen = (i) => {
      const x = P.map((o) => o.ort[i]), y = P.map((o) => o.hedef[i]), n = x.length;
      const mx = x.reduce((s, v) => s + v, 0) / n, my = y.reduce((s, v) => s + v, 0) / n;
      const vx = x.reduce((s, v) => s + (v - mx) ** 2, 0);
      if (!(vx > 0)) return null;
      let a = x.reduce((s, v, k) => s + (v - mx) * (y[k] - my), 0) / vx;
      a = Math.max(ESIK.A_MIN, Math.min(ESIK.A_MAX, a));
      return [Math.round(a * 1000) / 1000, Math.round(my - a * mx)];
    };
    const ex = eksen(0), ey = eksen(1);
    if (!ex || !ey) return null;
    return { ax: ex[0], bx: ex[1], ay: ey[0], by: ey[1], n: P.length };
  }
  // 09.12: ölçek makul mü? Ekranın iki kenarında (0 ve W / 0 ve H) bakışı ekranın yarısından fazla kaydırıyorsa makul değil
  // (kişi noktalara bakmamış ya da model bozulmuş; XQNFSM'de 4748 px kaydıran ölçek uygulanmıştı). Makul değilse uygulanmaz.
  function makul(o, W, H) {
    if (!o || !(W > 0) || !(H > 0) || ![o.ax, o.bx, o.ay, o.by].every(sayi)) return false;
    const kay = (a, b, x) => Math.abs(a * x + b - x);
    return Math.max(kay(o.ax, o.bx, 0), kay(o.ax, o.bx, W)) <= W / 2 && Math.max(kay(o.ay, o.by, 0), kay(o.ay, o.by, H)) <= H / 2;
  }
  G.KonumDuzelt = { ESIK, izle, olcekUydur, makul };
})(typeof window !== "undefined" ? window : globalThis);
