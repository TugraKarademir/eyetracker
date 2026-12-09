// Ders içi ışık azalması uyarısı (static/ton_isik.js).
// Çalıştırma: node tests/ton_isik.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object, Array, JSON });
vm.runInContext(fs.readFileSync(new URL("../static/ton_isik.js", import.meta.url), "utf8"), ctx);
const { medyan, isikIzle } = ctx.TonIsik;
const J = (x) => JSON.parse(JSON.stringify(x));

assert.equal(medyan([3, 1, 2]), 2);
assert.equal(medyan([]), null);

// isikIzle: referansın %80'inin altına 10 sn kalırsa uyarı; sonra 120 sn susar; ışık düzelince sayaç sıfırlanır
{
  const o = { ref: 100 };
  let d = null, uyari = [];
  const ad = (v, t) => { const r = isikIzle(d, v, t, o); d = r.d; if (r.uyari) uyari.push(t); return r; };
  for (let t = 0; t < 30; t += 0.5) ad(95, t);            // normal
  assert.equal(uyari.length, 0);
  for (let t = 30; t < 39; t += 0.5) ad(70, t);           // 9 sn düşük: henüz değil
  assert.equal(uyari.length, 0);
  for (let t = 39; t < 45; t += 0.5) ad(70, t);           // 10 sn'yi geçti: bir kez
  assert.equal(uyari.length, 1);
  for (let t = 45; t < 150; t += 0.5) ad(70, t);          // sürüyor: 120 sn'de bir
  assert.equal(uyari.length, 1);
  for (let t = 150; t < 170; t += 0.5) ad(70, t);
  assert.equal(uyari.length, 2);
  const r = ad(70, 170); assert.equal(r.ref, 100); assert.ok(r.oran < 0.8);
}
// Kısa karartı (5 sn) uyarı vermez
{
  let d = null, n = 0;
  for (let t = 0; t < 60; t += 0.5) { const r = isikIzle(d, t >= 20 && t < 25 ? 40 : 100, t, { ref: 100 }); d = r.d; if (r.uyari) n++; }
  assert.equal(n, 0);
}
// Referans yoksa dersin ilk 20 sn'sinin medyanı referans olur
{
  let d = null, n = 0, son;
  for (let t = 0; t < 20; t += 0.5) { son = isikIzle(d, 120, t, {}); d = son.d; }
  assert.equal(son.ref, null);
  for (let t = 20; t < 40; t += 0.5) { son = isikIzle(d, 80, t, {}); d = son.d; if (son.uyari) n++; }
  assert.equal(son.ref, 120); assert.equal(n, 1);
}
// Değer yoksa (yüz/kalite yok) durum değişmez
{ const r = isikIzle(null, null, 0, { ref: 100 }); assert.equal(r.uyari, false); }
console.log("ton_isik: tamam");
