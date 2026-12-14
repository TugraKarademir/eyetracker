// static/uygunsuz_hareket.js: orta parmak algılama (sentetik el noktaları)
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
const ctx = {}; vm.createContext(ctx);
for (const f of ["parmak.js", "uygunsuz_hareket.js"]) vm.runInContext(fs.readFileSync(new URL(`../static/${f}`, import.meta.url), "utf8"), ctx);
const { acikParmaklar, dik } = ctx.Parmak, { olustur } = ctx.UygunsuzHareket;
function el(acik, aci = 0) {   // acik: [baş, işaret, orta, yüzük, serçe]; tests/parmak.test.mjs ile aynı
  const P = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.8, z: 0 }));
  const xs = [0.44, 0.49, 0.54, 0.59];
  [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]].forEach(([m, p, dd, u], i) => {
    const x = xs[i], a = acik[i + 1];
    P[m] = { x, y: 0.6, z: 0 }; P[p] = a ? { x, y: 0.53, z: 0 } : { x, y: 0.56, z: -0.03 };
    P[dd] = a ? { x, y: 0.47, z: 0 } : { x, y: 0.6, z: -0.05 }; P[u] = a ? { x, y: 0.41, z: 0 } : { x, y: 0.66, z: -0.04 };
  });
  P[1] = { x: 0.45, y: 0.75, z: 0 }; P[2] = { x: 0.41, y: 0.7, z: 0 };
  if (acik[0]) { P[3] = { x: 0.37, y: 0.66, z: 0 }; P[4] = { x: 0.33, y: 0.62, z: 0 }; }
  else { P[3] = { x: 0.45, y: 0.66, z: -0.03 }; P[4] = { x: 0.5, y: 0.64, z: -0.04 }; }
  if (aci) { const c = Math.cos(aci), s = Math.sin(aci); for (const p of P) { const dx = p.x - 0.5, dy = p.y - 0.8; p.x = 0.5 + c * dx - s * dy; p.y = 0.8 + s * dx + c * dy; } }
  return P;
}
const F = false, T = true;
assert.equal(JSON.stringify(acikParmaklar(el([F, F, T, F, F]))), "[false,true,false,false]");
assert.equal(acikParmaklar(null), null);
const oynat = (lm, sn, d = olustur(acikParmaklar, dik), t0 = 0) => { let k = false; for (let i = 0; i < sn * 15; i++) k = d.ekle(t0 + i / 15, lm) || k; return k; };
assert.equal(oynat(el([F, F, T, F, F]), 1.2), true);           // orta parmak tek başına
assert.equal(oynat(el([T, F, T, F, F]), 1.2), true);           // başparmak serbest
assert.equal(oynat(el([F, F, T, F, F]), 0.5), false);          // kısa
assert.equal(oynat(el([F, T, T, F, F]), 2), false);            // ✌
assert.equal(oynat(el([F, T, F, F, F]), 2), false);            // tek işaret parmağı
assert.equal(oynat(el([F, F, T, F, F], 1.3), 2), false);       // yatık el
{ const d = olustur(acikParmaklar, dik); assert.equal(oynat(el([F, F, T, F, F]), 1.2, d), true); assert.equal(oynat(el([F, F, T, F, F]), 2, d, 5), false); }   // 60 sn içinde tekrar yok
{ const d = olustur(acikParmaklar, dik); assert.equal(oynat(el([F, F, T, F, F]), 1.2, d), true); assert.equal(oynat(el([F, F, T, F, F]), 1.2, d, 70), true); }   // 60 sn sonra yine
console.log("uygunsuz_hareket: tamam");
