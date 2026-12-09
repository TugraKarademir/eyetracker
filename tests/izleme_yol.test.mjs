// Hareketli hedef (izleme) yolu ve hata özeti (static/izleme_yol.js). Çalıştırma: node tests/izleme_yol.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object, Array, JSON, Float64Array });
vm.runInContext(fs.readFileSync(new URL("../static/izleme_yol.js", import.meta.url), "utf8"), ctx);
const { olustur, konum, ozet, SURE_SN, ISINMA_SN } = ctx.IzlemeYol;

assert.equal(SURE_SN, 30);          // kullanıcı kararı 09.12: 30 sn, ~13°/sn
assert.equal(ISINMA_SN, 0.5);

const W = 2560, H = 1440, Y = olustur(W, H);
// kapalı eğri: başlangıç = bitiş; ekranın kenar payı (%6) içinde kalır
const p0 = konum(Y, 0), p1 = konum(Y, SURE_SN);
assert.ok(Math.hypot(p0[0] - p1[0], p0[1] - p1[1]) < 1, "yol kapalı değil");
let enKucukX = 1e9, enBuyukX = -1e9, enKucukY = 1e9, enBuyukY = -1e9;
const hucre = new Set();
for (let s = 0; s <= SURE_SN; s += 0.01) {
  const [x, y] = konum(Y, s);
  enKucukX = Math.min(enKucukX, x); enBuyukX = Math.max(enBuyukX, x); enKucukY = Math.min(enKucukY, y); enBuyukY = Math.max(enBuyukY, y);
  hucre.add(`${Math.floor((x / W) * 8)},${Math.floor((y / H) * 6)}`);
}
assert.ok(enKucukX >= W * 0.06 - 1 && enBuyukX <= W * 0.94 + 1 && enKucukY >= H * 0.06 - 1 && enBuyukY <= H * 0.94 + 1, "kenar payı aşıldı");
assert.equal(hucre.size, 48, "yol ekranın tamamını (8×6 hücre) kaplamıyor");
// sabit hız: ardışık eşit zaman adımlarında eşit yol (±%2)
const adim = [];
for (let s = 0; s < SURE_SN - 1e-9; s += 0.5) {   // 0,5 sn içindeki yay uzunluğu (küçük adımların toplamı; kıvrımda düz mesafe kısa kalır)
  let yay = 0;
  for (let k = 0; k < 50; k++) { const a = konum(Y, s + k * 0.01), b = konum(Y, s + (k + 1) * 0.01); yay += Math.hypot(b[0] - a[0], b[1] - a[1]); }
  adim.push(yay);
}
const ort = adim.reduce((x, y) => x + y, 0) / adim.length;
assert.ok(adim.every((d) => Math.abs(d - ort) / ort < 0.02), "hız sabit değil");
assert.ok(Math.abs(Y.L / SURE_SN - ort * 2) / (ort * 2) < 0.02);
assert.equal(Y.tanim.tur, "lissajous");
assert.deepEqual([Y.tanim.a, Y.tanim.b], [3, 2]);

// ozet: ısınma (ilk ISINMA_SN) dışarıda; yöntem başına medyan hata; hedef yoksa ya da tahmin geçersizse sayılmaz
{
  const hedef = (s) => [100 * s, 0];
  const O = [
    { s: 0.2, tahmin: { biz: [0, 999] } },                  // ısınma: sayılmaz
    { s: 1, tahmin: { biz: [100, 10], reL: [100, 40] } },
    { s: 2, tahmin: { biz: [200, 30], reL: [200, NaN] } },
    { s: 3, tahmin: { biz: [300, 20] } },
  ];
  const r = JSON.parse(JSON.stringify(ozet(O, hedef)));
  assert.deepEqual(r.biz, { n: 3, medyan: 20 });
  assert.deepEqual(r.reL, { n: 1, medyan: 40 });
  assert.deepEqual(JSON.parse(JSON.stringify(ozet([], hedef))), {});
}
console.log("izleme_yol: tamam");
