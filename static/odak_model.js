// ODAK (Otomatik, Doğrudan, Anlık Konumlama) — tarayıcıda çalışan bakış modeli (11.12, kullanıcı kararı).
// odak_egit.py'nin eğittiği ağın (egitim_demo.py Model) aynısı, düz JS ile: kalibrasyon yok, veri kaydı yok.
// Girdi: gaze.js'in karede hesapladığı re (1652: 52 yüz noktası/katsayı + 2 × 40×20 göz kesiti, 0-1) ve baş duruşu p3
// [yaw, pitch, roll, dist, tx, ty, tz]. Çıktı: pencereye göre 0-1 [x, y].
// Python ile aynı sonucu verdiği tests/test_odak.py'de sınanır.
// 14.12 (odak_deney.py): yeni biçimler aynı dosyada okunur, eski sürümler (1, 2) aynen çalışır:
//   kişi kodu: bas.0 girdisi 448 + K (K = kod boyutu); kalibrasyonsuz kod 0. Odak.coz birkaç örnekten (tıklama) kod + sapma çözer.
//   varyans: bas.3 dört çıktı [x, y, log σ²x, log σ²y]; Odak.tahminAyrinti σ'yı da verir (sayfada güven göstergesi).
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
    const K = Ws[0]["bas.0.weight"].s[1] - 448, V = Ws[0]["bas.3.weight"].s[0] === 4;
    return { bilgi: J, Ws, W: Ws[0], ort: Float32Array.from(J.ort), ss: Float32Array.from(J.ss), K, varyans: V,
             kisi: null };   // kisi: {kod: [K], sapma: [2]} (null → kod 0, sapma 0: kalibrasyonsuz)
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

  // bas.0 ön aktivasyonu, kod katkısı hariç (128): göz + yüz/baş özniteliğinden (g: normalize kesit, geo: normalize sayılar)
  function onAktivasyon(W, g, geo) {
    let x = relu(conv(g, 2, 20, 40, W["goz.0.weight"].v, W["goz.0.bias"].v, 16)); x = maxpool2(x, 16, 20, 40);
    x = relu(conv(x, 16, 10, 20, W["goz.3.weight"].v, W["goz.3.bias"].v, 32)); x = maxpool2(x, 32, 10, 20);
    x = relu(conv(x, 32, 5, 10, W["goz.6.weight"].v, W["goz.6.bias"].v, 48)); x = adaptAvg(x, 48, 5, 10, 2, 4);
    const h = relu(linear(geo, kat(W, "geo.0")));
    const z = new Float32Array(x.length + h.length); z.set(x); z.set(h, x.length);
    const [o, n] = W["bas.0.weight"].s, w = W["bas.0.weight"].v, b = W["bas.0.bias"].v, pre = new Float64Array(o);
    for (let i = 0; i < o; i++) { let s = b[i]; const r = i * n; for (let j = 0; j < 448; j++) s += w[r + j] * z[j]; pre[i] = s; }
    return pre;
  }
  // ön aktivasyon + kod → bas.3 çıktısı (2 ya da 4)
  function basCikis(W, pre, kod) {
    const [o, n] = W["bas.0.weight"].s, w = W["bas.0.weight"].v, K = n - 448, h = new Float64Array(o);
    for (let i = 0; i < o; i++) {
      let s = pre[i]; if (kod) for (let j = 0; j < K; j++) s += w[i * n + 448 + j] * kod[j];
      h[i] = s > 0 ? s : 0;
    }
    const L = W["bas.3.weight"], c = L.s[0], y = new Float64Array(c);
    for (let i = 0; i < c; i++) { let s = W["bas.3.bias"].v[i]; for (let j = 0; j < o; j++) s += L.v[i * o + j] * h[j]; y[i] = s; }
    return y;
  }
  function ag(W, g, geo, kod) { return basCikis(W, onAktivasyon(W, g, geo), kod); }

  // re: 1652 sayı (0-1), p3: 7 sayı (eksik → 0) → ağ girdisi {g, geo}; geçersizse null
  function girdi(M, re, p3) {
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
    return { g, geo };
  }

  // Ayrıntılı tahmin: {xy: [x, y], sd: [σx, σy] | null} (0-1 birimi). kisi verilmezse M.kisi (o da yoksa kod 0, sapma 0).
  // Topluluk: ortalamaların ortalaması; varyans = ortalama varyans + ortalamaların varyansı.
  function tahminAyrinti(M, re, p3, kisi) {
    const G0 = girdi(M, re, p3); if (!G0) return null;
    const Ws = M.Ws || [M.W], ki = kisi || M.kisi;
    const cikislar = Ws.map((W) => ag(W, G0.g, G0.geo, ki?.kod));
    const n = cikislar.length, sap = ki?.sapma || [0, 0];
    const xy = [0, 1].map((a) => cikislar.reduce((s, y) => s + y[a], 0) / n + sap[a]);
    let sd = null;
    if (cikislar[0].length === 4) {
      sd = [0, 1].map((a) => {
        const ort = cikislar.reduce((s, y) => s + y[a], 0) / n;
        const v = cikislar.reduce((s, y) => s + Math.exp(Math.min(Math.max(y[a + 2], -10), 1)) + (y[a] - ort) ** 2, 0) / n;
        return Math.sqrt(v);
      });
    }
    return { xy, sd };
  }

  // Eski arayüz: [x, y] (eski sürümler için davranış aynı; M.kisi ayarlıysa kod/sapma uygulanır)
  function tahmin(M, re, p3) {
    const t = tahminAyrinti(M, re, p3);
    return t ? t.xy : null;
  }

  // Ağ sabit, yalnız kişi kodu + sapma çözülür (MAP, Adam; odak_deney.coz ile aynı algoritma ve önsel).
  // ornekler: [{re, p3, hedef: [x, y] (0-1), w?}] ya da hazır {pre: [Float64Array…], hedef, w}; secenek.hedef_sayisi: farklı
  // tıklama/nokta sayısı (önselin gücü; verilmezse örnek sayısı). Topluluk ya da K = 0 ise yalnız sapma çözülür.
  function coz(M, ornekler, secenek = {}) {
    const Ws = M.Ws || [M.W], K = Ws.length === 1 ? M.K : 0;
    const on = M.bilgi.kisi_onsel || { s2: 0.01, sapma_var: [0.01, 0.01], kod_var: [] };
    const veri = [];
    for (const o of ornekler) {
      let pre = o.pre;
      if (!pre) { const G0 = girdi(M, o.re, o.p3); if (!G0) continue; pre = Ws.map((W) => onAktivasyon(W, G0.g, G0.geo)); }
      veri.push({ pre, T: o.hedef, w: o.w ?? 1 });
    }
    const kod = new Array(K).fill(0), sapma = [0, 0];
    if (!veri.length) return { kod, sapma, ornek: 0 };
    const m = Math.max(1, secenek.hedef_sayisi ?? veri.length), adim = secenek.adim ?? 300, lr = secenek.lr ?? 0.03;
    const ac = Array.from({ length: K }, (_, j) => on.s2 / (m * on.kod_var[j])), ad = [0, 1].map((a) => on.s2 / (m * on.sapma_var[a]));
    const ws = veri.reduce((s, v) => s + v.w, 0);
    const m1c = new Array(K).fill(0), v1c = new Array(K).fill(0), m1d = [0, 0], v1d = [0, 0];
    for (let t = 1; t <= adim; t++) {
      const gd = [0, 0], gc = new Array(K).fill(0);
      for (const v of veri) {
        let o = [0, 0]; const ara = [];
        for (let k = 0; k < Ws.length; k++) {
          const W = Ws[k], [no, nn] = W["bas.0.weight"].s, w0 = W["bas.0.weight"].v, W3 = W["bas.3.weight"].v, b3 = W["bas.3.bias"].v;
          const h = new Float64Array(no);
          for (let i = 0; i < no; i++) { let s = v.pre[k][i]; for (let j = 0; j < K; j++) s += w0[i * nn + 448 + j] * kod[j]; h[i] = s; }
          for (let a = 0; a < 2; a++) { let s = b3[a]; for (let i = 0; i < no; i++) if (h[i] > 0) s += W3[a * no + i] * h[i]; o[a] += s / Ws.length; }
          ara.push(h);
        }
        const go = [0, 1].map((a) => 2 * (v.w / ws) * (o[a] + sapma[a] - v.T[a]));
        gd[0] += go[0]; gd[1] += go[1];
        if (K) {
          const W = Ws[0], [no, nn] = W["bas.0.weight"].s, w0 = W["bas.0.weight"].v, W3 = W["bas.3.weight"].v, h = ara[0];
          for (let i = 0; i < no; i++) {
            if (!(h[i] > 0)) continue;
            const gh = go[0] * W3[i] + go[1] * W3[no + i];
            for (let j = 0; j < K; j++) gc[j] += gh * w0[i * nn + 448 + j];
          }
        }
      }
      const b1 = 1 - 0.9 ** t, b2 = 1 - 0.999 ** t;
      for (let a = 0; a < 2; a++) {
        const g = gd[a] + 2 * ad[a] * sapma[a];
        m1d[a] = 0.9 * m1d[a] + 0.1 * g; v1d[a] = 0.999 * v1d[a] + 0.001 * g * g;
        sapma[a] -= lr * (m1d[a] / b1) / (Math.sqrt(v1d[a] / b2) + 1e-8);
      }
      for (let j = 0; j < K; j++) {
        const g = gc[j] + 2 * ac[j] * kod[j];
        m1c[j] = 0.9 * m1c[j] + 0.1 * g; v1c[j] = 0.999 * v1c[j] + 0.001 * g * g;
        kod[j] -= lr * (m1c[j] / b1) / (Math.sqrt(v1c[j] / b2) + 1e-8);
      }
    }
    return { kod, sapma, ornek: veri.length };
  }

  // tıklama örneği için ön aktivasyonları bir kez hesapla (her tıklamada yeniden çözerken ağ tekrar çalışmasın)
  function onHazirla(M, re, p3) {
    const G0 = girdi(M, re, p3); if (!G0) return null;
    return (M.Ws || [M.W]).map((W) => onAktivasyon(W, G0.g, G0.geo));
  }

  G.Odak = { yukle, tahmin, tahminAyrinti, coz, onHazirla, KESIT };
})(typeof window !== "undefined" ? window : globalThis);
