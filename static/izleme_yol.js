// Hareketli hedef (izleme) görevi: bakış testinde noktanın gezdiği yol ve izleme hatası özeti (09.12, kullanıcı kararı).
// Yol: Lissajous 3:2 (faz π/2), ekranın %6 kenar payı içinde; 8×6 ızgaranın bütün hücrelerinden geçer (köşeler dahil).
// Nokta yol boyunca SABİT HIZLA gider (yay uzunluğuna göre); bir tur SURE_SN sürer (2560×1440'ta ~500 px/sn ≈ 13°/sn).
// tanim kayda yazılır: kameranın her kareyi çektiği andaki gerçek hedef sonradan aynı formülle hesaplanabilir.
(function (G) {
  const SURE_SN = 30, ISINMA_SN = 0.5, KENAR = 0.06, N = 6000;
  // W×H pencere (px) için yol; d: birikimli yay uzunluğu (px), P: örnek noktalar
  function olustur(W, H, kenar = KENAR) {
    const a = 3, b = 2, faz = Math.PI / 2;
    const cx = W / 2, cy = H / 2, ax = (W / 2) * (1 - 2 * kenar), ay = (H / 2) * (1 - 2 * kenar);
    const P = new Float64Array(2 * (N + 1)), d = new Float64Array(N + 1);
    for (let i = 0; i <= N; i++) {
      const u = (2 * Math.PI * i) / N;
      P[2 * i] = cx + ax * Math.sin(a * u + faz); P[2 * i + 1] = cy + ay * Math.sin(b * u);
      if (i) d[i] = d[i - 1] + Math.hypot(P[2 * i] - P[2 * i - 2], P[2 * i + 1] - P[2 * i - 1]);
    }
    return { P, d, L: d[N], tanim: { tur: "lissajous", a, b, faz: +faz.toFixed(6), W, H, kenar, cx, cy, ax, ay, sureSn: SURE_SN,
      not: "x = cx + ax·sin(a·u + faz), y = cy + ay·sin(b·u), u ∈ [0, 2π]; u yay uzunluğu sabit hızla artacak biçimde (L px / sureSn)" } };
  }
  // s: başlangıçtan geçen saniye → [x, y] (pencere px). Tur sonunda başa döner.
  function konum(Y, s) {
    const hedef = (((s / SURE_SN) % 1) + 1) % 1 * Y.L || (s > 0 ? Y.L : 0);
    let lo = 0, hi = N;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (Y.d[m] <= hedef) lo = m; else hi = m; }
    const p = Y.d[hi] > Y.d[lo] ? (hedef - Y.d[lo]) / (Y.d[hi] - Y.d[lo]) : 0;
    return [Y.P[2 * lo] + p * (Y.P[2 * hi] - Y.P[2 * lo]), Y.P[2 * lo + 1] + p * (Y.P[2 * hi + 1] - Y.P[2 * lo + 1])];
  }
  const medyan = (a) => { const s = a.slice().sort((x, y) => x - y), n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null; };
  // O: [{ s, tahmin: { yöntem: [x, y] } }], hedef(s) → [x, y]. İlk ISINMA_SN (göz noktaya yetişirken) sayılmaz.
  function ozet(O, hedef) {
    const H = {};
    for (const o of O) {
      if (!(o.s >= ISINMA_SN)) continue;
      const h = hedef(o.s);
      for (const [k, q] of Object.entries(o.tahmin || {})) {
        if (!q || !Number.isFinite(q[0]) || !Number.isFinite(q[1])) continue;
        (H[k] ||= []).push(Math.hypot(q[0] - h[0], q[1] - h[1]));
      }
    }
    const out = {};
    for (const [k, e] of Object.entries(H)) out[k] = { n: e.length, medyan: Math.round(medyan(e)) };
    return out;
  }
  G.IzlemeYol = { olustur, konum, ozet, medyan, SURE_SN, ISINMA_SN };
})(globalThis);
