// Konum değişimi algılama ve 5 noktadan ölçek uydurma (static/konum_duzelt.js). Çalıştırma: node tests/konum_duzelt.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/konum_duzelt.js", import.meta.url), "utf8"), ctx);
const { izle, olcekUydur, makul, ESIK } = ctx.KonumDuzelt;
const P = (dist, yaw = 0, pitch = 0) => ({ yaw, pitch, dist });

// 09.12 kullanıcı kararı: çok sık geliyordu (XQNFSM: 5,5 dk'da 6 kez). Değişiklik 10 sn kesintisiz sürmeli, istekler arası en az 3 dk.
assert.equal(ESIK.SURE_MS, 10000); assert.equal(ESIK.ARA_MS, 180000);
// ilk çağrı referans kurar
let r = izle(null, P(60), 0);
assert.equal(r.tetik, null); assert.equal(r.d.ref.dist, 60);
// 10 sn kesintisiz aşım gerekir
let d = r.d;
r = izle(d, P(70), 1000); assert.equal(r.tetik, null); d = r.d;
r = izle(d, P(70), 10500); assert.equal(r.tetik, null); d = r.d;
r = izle(d, P(70), 11100); assert.ok(r.tetik); assert.equal(r.tetik.fark.dist, 10); d = r.d;
// tetiklemeler arası ARA_MS (3 dk)
for (const t of [12000, 30000, 60000, 120000, 190000]) { r = izle(d, P(80), t); assert.equal(r.tetik, null); d = r.d; }
r = izle(d, P(80), 11100 + 180000 + 100); assert.ok(r.tetik, "3 dk sonra yeniden tetikler"); d = r.d;
// poz null sayacı sıfırlar
let e = izle(null, P(60), 0).d;
e = izle(e, P(70), 0).d; e = izle(e, null, 5000).d; e = izle(e, P(70), 6000).d;
assert.equal(izle(e, P(70), 12000).tetik, null);
// yaw tek başına tetikler, pitch 7° tetiklemez
let y = izle(null, P(60), 0).d;
y = izle(y, P(60, 11), 100).d; assert.ok(izle(y, P(60, 11), 10200).tetik);
let p = izle(null, P(60), 0).d;
p = izle(p, P(60, 0, 7), 100).d; assert.equal(izle(p, P(60, 0, 7), 10200).tetik, null);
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
// 09.12: makul olmayan ölçek uygulanmaz. Ölçek ekranın bir kenarındaki bakışı ekranın yarısından fazla kaydırıyorsa makul değil
// (kişi noktalara bakmamış ya da model bozulmuş). Örnekler XQNFSM dersindeki gerçek değerler (ekran 2560x1440).
assert.equal(makul({ ax: 1.2, bx: 30, ay: 0.9, by: -20 }, 1000, 1000), true);
assert.equal(makul({ ax: 1.145, bx: -2692, ay: 0.923, by: -454 }, 2560, 1440), false);
assert.equal(makul({ ax: 0.6, bx: -426, ay: 0.6, by: 658 }, 2560, 1440), false);
assert.equal(makul({ ax: 1.6, bx: -4748, ay: 1.541, by: -447 }, 2560, 1440), false);
assert.equal(makul({ ax: 1.063, bx: -191, ay: 1.315, by: -439 }, 2560, 1440), true);   // RWYP5H ilk düzeltme: sınırda değil
assert.equal(makul(null, 2560, 1440), false);
assert.equal(makul({ ax: 1, bx: 0, ay: 1, by: 0 }, 0, 0), false);
console.log("konum_duzelt: tamam");
