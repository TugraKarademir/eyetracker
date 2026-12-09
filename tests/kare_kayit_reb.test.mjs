// Büyük göz kesiti reB (eğitim için, 80×40 × 2 göz) kare kaydında ve gönderim sınırında atılması (static/kare_kayit.js).
// Çalıştırma: node tests/kare_kayit_reb.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object, Array, ArrayBuffer, JSON });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/kare_kayit.js", import.meta.url), "utf8"), ctx);
const { satir, reBAt, reBSigdir } = ctx.KareKayit;

const yuzlu = { t: 1, ep: 1, raw: [0.1], pose3: null, lm: null };
const r = satir({ ...yuzlu, reB: new Uint8Array(6400).fill(7) }, null);
assert.equal(r.reB.length, 6400); assert.equal(r.reB[0], 7);
assert.equal(satir(yuzlu, null).reB, undefined);
assert.equal(satir({ ...yuzlu, reB: new Uint8Array(6400) }, null, {}, { reB: false }).reB, undefined);

const S = [{ a: 1, reB: [1] }, { a: 2 }, { a: 3, reB: [2] }];
assert.equal(reBAt(S), 2);
assert.ok(S.every((s) => !("reB" in s))); assert.deepEqual(S.map((s) => s.a), [1, 2, 3]);
assert.equal(reBAt([]), 0);

// reBSigdir(govdeYap, sinir): gövde sınırı aşarsa reB atılır, yeniden kurulur; { govde, atilan }
const satirlar = [{ a: 1, reB: new Array(1000).fill(255) }, { a: 2 }];
const yap = () => JSON.stringify({ kareler: satirlar });
let s = reBSigdir(yap, 1e6, satirlar);
assert.equal(s.atilan, 0); assert.ok(s.govde.includes("reB"));
s = reBSigdir(yap, 500, satirlar);
assert.equal(s.atilan, 1); assert.ok(!s.govde.includes("reB")); assert.ok(s.govde.includes('"a":2'));
// I3: sınır aşılınca reB hepsi değil, sığacak kadar seyreltilerek atılır
{
  const S2 = Array.from({ length: 40 }, (_, i) => ({ a: i, reB: new Array(1000).fill(200) }));
  const yap2 = () => JSON.stringify({ kareler: S2 });
  const tam = yap2().length, sinir = Math.round(tam * 0.6);
  const r2 = reBSigdir(yap2, sinir, S2);
  assert.ok(r2.govde.length <= sinir, "sığdı");
  assert.ok(r2.atilan > 0 && r2.atilan < 40, `seyreltildi (${r2.atilan})`);
  assert.ok(S2.some((x) => x.reB) && S2.every((x) => "a" in x));
}
// I5: reB'nin alındığı video karesinin medya zamanı (işlenen kareden farklı olabilir) kayda girer
{ const r3 = satir({ ...yuzlu, reB: new Uint8Array(4), reBmt: 12.345 }, null); assert.equal(r3.reBmt, 12.345); }
const J = (x) => JSON.parse(JSON.stringify(x));
// Kamera pan/tilt/zoom (09.12): satıra kptz olarak; yoksa alan hiç yazılmaz
{ const r4 = satir({ ...yuzlu, kptz: { pan: 1, zoom: 150 } }, null); assert.deepEqual(J(r4.kptz), { pan: 1, zoom: 150 });
  assert.ok(!("kptz" in satir(yuzlu, null))); assert.deepEqual(J(satir({ t: 1, yok: true, kptz: { zoom: 2 } }, null).kptz), { zoom: 2 }); }
console.log("kare_kayit_reb: tamam");
