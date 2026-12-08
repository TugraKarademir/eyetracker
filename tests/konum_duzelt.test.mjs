// Konum değişimi algılama ve 5 noktadan ölçek uydurma (static/konum_duzelt.js). Çalıştırma: node tests/konum_duzelt.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/konum_duzelt.js", import.meta.url), "utf8"), ctx);
const { izle, olcekUydur, ESIK } = ctx.KonumDuzelt;
const P = (dist, yaw = 0, pitch = 0) => ({ yaw, pitch, dist });

// ilk çağrı referans kurar
let r = izle(null, P(60), 0);
assert.equal(r.tetik, null); assert.equal(r.d.ref.dist, 60);
// 3 sn kesintisiz aşım gerekir
let d = r.d;
r = izle(d, P(70), 1000); assert.equal(r.tetik, null); d = r.d;
r = izle(d, P(70), 3500); assert.equal(r.tetik, null); d = r.d;
r = izle(d, P(70), 4100); assert.ok(r.tetik); assert.equal(r.tetik.fark.dist, 10); d = r.d;
// tetiklemeler arası ARA_MS
for (const t of [5000, 6000, 7000, 8000, 9000]) { r = izle(d, P(80), t); assert.equal(r.tetik, null); d = r.d; }
r = izle(d, P(80), 24200); assert.ok(r.tetik, "20 sn sonra yeniden tetikler"); d = r.d;
// poz null sayacı sıfırlar
let e = izle(null, P(60), 0).d;
e = izle(e, P(70), 0).d; e = izle(e, null, 1500).d; e = izle(e, P(70), 2000).d;
assert.equal(izle(e, P(70), 4000).tetik, null);
// yaw tek başına tetikler, pitch 7° tetiklemez
let y = izle(null, P(60), 0).d;
y = izle(y, P(60, 11), 100).d; assert.ok(izle(y, P(60, 11), 3200).tetik);
let p = izle(null, P(60), 0).d;
p = izle(p, P(60, 0, 7), 100).d; assert.equal(izle(p, P(60, 0, 7), 3200).tetik, null);
assert.equal(ESIK.BES_PX, 150);

// ölçek uydurma
const nok = [[100, 100], [500, 120], [300, 400], [700, 600], [900, 900]];
const L = nok.map(([x, yy]) => ({ ort: [x, yy], hedef: [1.2 * x + 30, 0.9 * yy - 20], n: 10 }));
const o = olcekUydur(L);
assert.deepEqual({ ...o }, { ax: 1.2, bx: 30, ay: 0.9, by: -20, n: 5 });
const L2 = nok.map(([x, yy]) => ({ ort: [x, yy], hedef: [2 * x, yy], n: 10 }));
assert.equal(olcekUydur(L2).ax, 1.6);
assert.equal(olcekUydur(L.slice(0, 3)), null);
assert.equal(olcekUydur([...L.slice(0, 3), { ...L[3], n: 3 }]), null, "n < 5 olan nokta sayılmaz");
assert.equal(olcekUydur(nok.map(() => ({ ort: [5, 5], hedef: [5, 5], n: 9 }))), null, "varyans 0");
console.log("konum_duzelt: tamam");
