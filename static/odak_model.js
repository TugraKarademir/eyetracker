// ODAK (Otomatik, Doğrudan, Anlık Konumlama) — tarayıcıda çalışan bakış modeli (11.12, kullanıcı kararı).
// odak_egit.py'nin eğittiği ağın (egitim_demo.py Model) aynısı, düz JS ile: kalibrasyon yok, veri kaydı yok.
// Girdi: gaze.js'in karede hesapladığı re (1652: 52 yüz noktası/katsayı + 2 × 40×20 göz kesiti, 0-1) ve baş duruşu p3
// [yaw, pitch, roll, dist, tx, ty, tz]. Çıktı: pencereye göre 0-1 [x, y].
// Python ile aynı sonucu verdiği tests/test_odak.py'de sınanır.
(function (G) {
  const KESIT = { K: 2, H: 20, W: 40, BAS: 52 };

  function b64f32(s) {
    const bin = typeof atob === "function" ? atob(s) : Buffer.from(s, "base64").toString("binary");
    const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return new Float32Array(u.buffer);
  }

  // J.modeller: [{katmanlar}] (topluluk: tahminlerin ortalaması; 11.12). Eski biçim (ODAK-1): tek J.katmanlar.
  function yukle(J) {
    const agirlik = (kat) => { const W = {}; for (const k of kat) W[k.ad] = { s: k.sekil, v: b64f32(k.veri) }; return W; };
    const Ws = (J.modeller || [{ katmanlar: J.katmanlar }]).map((m) => agirlik(m.katmanlar));
    return { bilgi: J, Ws, W: Ws[0], ort: Float32Array.from(J.ort), ss: Float32Array.from(J.ss) };
  }

  // 3×3 evrişim, dolgu 1: x [cin][h][w] düz → [cout][h][w]
  function conv(x, cin, h, w, Wt, b, cout) {
    const y = new Float32Array(cout * h * w);
    for (let o = 0; o < cout; o++) {
      const yo = o * h * w;
      for (let i = 0; i < h * w; i++) y[yo + i] = b[o];
      for (let c = 0; c < cin; c++) {
        const xc = c * h * w, wk = (o * cin + c) * 9;
        for (let ky = 0; ky < 3; ky++) for (let kx = 0; kx < 3; kx++) {
          const k = Wt[wk + ky * 3 + kx]; if (k === 0) continue;
          const dy = ky - 1, dx = kx - 1;
          for (let r = Math.max(0, -dy); r < Math.min(h, h - dy); r++) {
            const yr = yo + r * w, xr = xc + (r + dy) * w + dx;
            for (let q = Math.max(0, -dx); q < Math.min(w, w - dx); q++) y[yr + q] += k * x[xr + q];
          }
        }
      }
    }
    return y;
  }
  const relu = (a) => { for (let i = 0; i < a.length; i++) if (a[i] < 0) a[i] = 0; return a; };
  function maxpool2(x, c, h, w) {
    const H = h >> 1, Wd = w >> 1, y = new Float32Array(c * H * Wd);
    for (let k = 0; k < c; k++) for (let r = 0; r < H; r++) for (let q = 0; q < Wd; q++) {
      const o = k * h * w + 2 * r * w + 2 * q;
      y[k * H * Wd + r * Wd + q] = Math.max(x[o], x[o + 1], x[o + w], x[o + w + 1]);
    }
    return y;
  }
  // PyTorch AdaptiveAvgPool2d: bölme sınırları floor(i·h/H) … ceil((i+1)·h/H)
  function adaptAvg(x, c, h, w, H, Wd) {
    const y = new Float32Array(c * H * Wd);
    for (let k = 0; k < c; k++) for (let i = 0; i < H; i++) for (let j = 0; j < Wd; j++) {
      const r0 = Math.floor(i * h / H), r1 = Math.ceil((i + 1) * h / H), q0 = Math.floor(j * w / Wd), q1 = Math.ceil((j + 1) * w / Wd);
      let s = 0; for (let r = r0; r < r1; r++) for (let q = q0; q < q1; q++) s += x[k * h * w + r * w + q];
      y[k * H * Wd + i * Wd + j] = s / ((r1 - r0) * (q1 - q0));
    }
    return y;
  }
  function linear(x, L) {
    const [o, n] = L.w.s, y = new Float32Array(o);
    for (let i = 0; i < o; i++) { let s = L.b.v[i]; const r = i * n; for (let j = 0; j < n; j++) s += L.w.v[r + j] * x[j]; y[i] = s; }
    return y;
  }
  const kat = (W, ad) => ({ w: W[ad + ".weight"], b: W[ad + ".bias"] });

  // tek ağın ileri hesabı (g: normalize göz kesitleri, geo: normalize yüz/baş sayıları)
  function ag(W, g, geo) {
    let x = relu(conv(g, 2, 20, 40, W["goz.0.weight"].v, W["goz.0.bias"].v, 16)); x = maxpool2(x, 16, 20, 40);
    x = relu(conv(x, 16, 10, 20, W["goz.3.weight"].v, W["goz.3.bias"].v, 32)); x = maxpool2(x, 32, 10, 20);
    x = relu(conv(x, 32, 5, 10, W["goz.6.weight"].v, W["goz.6.bias"].v, 48)); x = adaptAvg(x, 48, 5, 10, 2, 4);
    const h = relu(linear(geo, kat(W, "geo.0")));
    const z = new Float32Array(x.length + h.length); z.set(x); z.set(h, x.length);
    return linear(relu(linear(z, kat(W, "bas.0"))), kat(W, "bas.3"));
  }

  // re: 1652 sayı (0-1), p3: 7 sayı (eksik → 0). Geçersizse null.
  function tahmin(M, re, p3) {
    if (!re || re.length !== KESIT.BAS + KESIT.K * KESIT.H * KESIT.W) return null;
    const n = KESIT.H * KESIT.W, g = new Float32Array(KESIT.K * n);
    for (let k = 0; k < KESIT.K; k++) {   // her kesit kendi ortalaması ve std'siyle (ddof=0) + 1e-3
      let s = 0, s2 = 0; const o = KESIT.BAS + k * n;
      for (let i = 0; i < n; i++) s += re[o + i];
      const m = s / n; for (let i = 0; i < n; i++) s2 += (re[o + i] - m) ** 2;
      const sd = Math.sqrt(s2 / n) + 1e-3; for (let i = 0; i < n; i++) g[k * n + i] = (re[o + i] - m) / sd;
    }
    const geoN = M.ort.length, geo = new Float32Array(geoN);
    for (let i = 0; i < geoN; i++) {
      const v = i < KESIT.BAS ? re[i] : p3?.[i - KESIT.BAS];
      geo[i] = ((Number.isFinite(v) ? v : 0) - M.ort[i]) / M.ss[i];
    }
    const Ws = M.Ws || [M.W];
    let sx = 0, sy = 0;
    for (const W of Ws) { const y = ag(W, g, geo); sx += y[0]; sy += y[1]; }
    return [sx / Ws.length, sy / Ws.length];
  }

  G.Odak = { yukle, tahmin, KESIT };
})(typeof window !== "undefined" ? window : globalThis);
