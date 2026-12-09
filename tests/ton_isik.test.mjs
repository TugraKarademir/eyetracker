// Beyaz (ders tonu) kalibrasyon turu özeti ve ders içi ışık azalması uyarısı (static/ton_isik.js).
// Çalıştırma: node tests/ton_isik.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object, Array, JSON });
vm.runInContext(fs.readFileSync(new URL("../static/ton_isik.js", import.meta.url), "utf8"), ctx);
const { medyan, isikIzle, noktaOzet, karsilastirma, tiklamaOzet, beyazKarsilastirma, ikiyeBol } = ctx.TonIsik;
const J = (x) => JSON.parse(JSON.stringify(x));

assert.equal(medyan([3, 1, 2]), 2);
assert.equal(medyan([]), null);

// noktaOzet: her nokta için yöntem başına tahminlerin medyanı ile hedef arası uzaklık; yöntem başına medyan hata
{
  const N = [
    { tur: "kontrol", hedef: [100, 100], tahmin: { biz: [[110, 100], [130, 100], [120, 100]], beyaz: [[100, 105]] } },
    { tur: "kontrol", hedef: [500, 500], tahmin: { biz: [[500, 540]], beyaz: [[500, 510]] } },
    { tur: "bakarak", hedef: [0, 0], tahmin: { biz: [[0, 300]] } },
  ];
  const o = noktaOzet(N, "kontrol");
  assert.deepEqual(J(o), { biz: { n: 2, medyan: 30 }, beyaz: { n: 2, medyan: 8 } });
  assert.deepEqual(J(noktaOzet(N, "bakarak")), { biz: { n: 1, medyan: 300 } });
}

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
// Koyu-beyaz karşılaştırma: her yöntemin koyu kontrol ve beyaz kontrol hatası yan yana; "fark" = beyaz - koyu (eksi: beyaz iyi)
{
  const N = [
    { tur: "koyu_kontrol", hedef: [0, 0], tahmin: { koyu9: [[10, 0]], beyaz9: [[40, 0]] } },
    { tur: "beyaz_kontrol", hedef: [0, 0], tahmin: { koyu9: [[50, 0]], beyaz9: [[20, 0]] } },
    { tur: "beyaz_bakarak", hedef: [0, 0], tahmin: { koyu9: [[999, 0]] } },
  ];
  assert.deepEqual(J(karsilastirma(N)), {
    koyu9: { koyu: 10, beyaz: 50, fark: 40, n: [1, 1] },
    beyaz9: { koyu: 40, beyaz: 20, fark: -20, n: [1, 1] },
  });
  assert.deepEqual(J(karsilastirma([{ tur: "beyaz_kontrol", hedef: [0, 0], tahmin: { x: [[3, 4]] } }])), { x: { koyu: null, beyaz: 5, fark: null, n: [0, 1] } });
}
// 2. sürüm (09.12): tıklamalı ölçüm. Koyu kontrol, beyazda düzeltmeden önce, beyazda düzeltmeden sonra (hepsi görülmemiş noktalar)
{
  const C = [
    { dogrulama: "kontrol", v: { biz: { err: 100 }, reL: { err: 80 } } },
    { dogrulama: "kontrol", v: { biz: { err: 120 } } },
    { dogrulama: "beyaz_once", v: { biz: { err: 200 }, reL: { err: 90 } } },
    { dogrulama: "beyaz_kontrol", v: { biz: { err: 130 }, reL: { err: null } } },
    { dogrulama: false, v: { biz: { err: 999 } } },
  ];
  assert.deepEqual(J(tiklamaOzet(C, "kontrol")), { biz: { n: 2, medyan: 110 }, reL: { n: 1, medyan: 80 } });
  assert.deepEqual(J(beyazKarsilastirma(C)), {
    biz: { koyu: 110, once: 200, sonra: 130, tonEtkisi: 90, duzeltmeEtkisi: -70, n: [2, 1, 1] },
    reL: { koyu: 80, once: 90, sonra: null, tonEtkisi: 10, duzeltmeEtkisi: null, n: [1, 1, 0] },
  });
  assert.deepEqual(J(beyazKarsilastirma([])), {});
}
// İkiye bölme: her düzeltme noktasının yakınında bir kontrol noktası olsun (09.12 testinde düzeltme solda, kontrol sağda kalmıştı)
{
  const U = [{ x: 40, y: 40 }, { x: 2000, y: 40 }, { x: 60, y: 900 }, { x: 1000, y: 500 }, { x: 2020, y: 900 },
             { x: 100, y: 60 }, { x: 1960, y: 80 }, { x: 80, y: 860 }, { x: 1040, y: 540 }, { x: 1980, y: 860 }];
  const { O, K } = ikiyeBol(U);
  assert.equal(O.length, 5); assert.equal(K.length, 5);
  for (const o of O) assert.ok(Math.min(...K.map((k) => Math.hypot(k.x - o.x, k.y - o.y))) < 100, "düzeltme noktasının yakınında kontrol yok");
  const ort = (A) => A.reduce((t, q) => t + q.x, 0) / A.length;
  assert.ok(Math.abs(ort(O) - ort(K)) < 100, "iki grup ekranın farklı yanlarında");
  const t = ikiyeBol([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 500, y: 0 }]); assert.equal(t.O.length + t.K.length, 3);
}
console.log("ton_isik: tamam");
