// static/parmak.js: parmak sayma (sentetik el noktaları)
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
const ctx = {}; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../static/parmak.js", import.meta.url), "utf8"), ctx);
const { say, olustur } = ctx.Parmak;
// Dik el (avuç kameraya, y aşağı artar). Bilek (0.5, 0.8); parmak kökleri y 0.6; açık parmak ucu y 0.4, kapalı uç avuçta y 0.65.
// Başparmak: açık = yana (x 0.3), kapalı = avucun önünde (orta parmak köküne yakın).
function el(acik, aci = 0) {   // acik: [baş, işaret, orta, yüzük, serçe] (true/false)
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
assert.equal(say(el([F, F, F, F, F])), 0);
assert.equal(say(el([F, T, F, F, F])), 1);
assert.equal(say(el([F, T, T, F, F])), 2);
assert.equal(say(el([F, T, T, T, F])), 3);
assert.equal(say(el([T, T, T, F, F])), 3);   // başparmak + işaret + orta ile 3
assert.equal(say(el([F, T, T, T, T])), 4);
assert.equal(say(el([T, T, T, T, T])), 5);
assert.equal(say(el([F, T, T, F, F], 0.5)), 2);   // el yana eğik
assert.equal(say(null), null); assert.equal(say(el([T, T, T, T, T]).slice(0, 10)), null);
{ // aynı sayı TUT sn tutulunca bir kez; değişince yeni sayı; el inip GAP geçince aynı sayı yeniden
  const d = olustur(), uc = el([F, T, T, T, F]), iki = el([F, T, T, F, F]);
  const cik = [];
  for (let i = 0; i <= 40; i++) { const k = d.ekle(i * 0.1, uc); if (k) cik.push([i, k]); }
  assert.deepEqual(cik, [[15, 3]]);
  let k2 = null; for (let i = 41; i <= 60; i++) k2 = k2 || d.ekle(i * 0.1, iki);
  assert.equal(k2, 2);
  assert.equal(d.ekle(6.1, uc, true), null);                       // engel (👍 / el kaldırma)
  let k3 = null; for (let i = 0; i <= 20; i++) k3 = k3 || d.ekle(7 + i * 0.1, null);   // el yok
  for (let i = 0; i <= 20; i++) k3 = k3 || d.ekle(10 + i * 0.1, uc);
  assert.equal(k3, 3);
}
{ // titreyen sayı (2-3 arası gidip gelen) gönderilmez
  const d = olustur(); let k = null;
  for (let i = 0; i < 40; i++) k = k || d.ekle(i * 0.1, i % 4 < 2 ? el([F, T, T, F, F]) : el([F, T, T, T, F]));
  assert.equal(k, null);
}
{ // yatık ya da aşağı bakan el (yüze dayalı, çene tutan) sayılmaz; hafif eğik el sayılır
  const { dik } = ctx.Parmak;
  assert.equal(dik(el([F, T, T, F, F], 0.5)), true);
  assert.equal(dik(el([F, T, T, F, F], 1.3)), false);
  assert.equal(dik(el([F, T, T, F, F], Math.PI)), false);
  const d = olustur(); let k = null;
  for (let i = 0; i < 40; i++) k = k || d.ekle(i * 0.1, el([T, T, T, T, T], 1.3));
  assert.equal(k, null);
}
console.log("parmak: tamam");
