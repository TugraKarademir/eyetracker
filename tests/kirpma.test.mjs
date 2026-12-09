// Yüzü izleyen kırpma penceresi (static/kirpma.js). Çalıştırma: node tests/kirpma.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/kirpma.js", import.meta.url), "utf8"), ctx);
const { pencere, tamKare, izle, CIKTI, yuzPay } = ctx.Kirpma;
const J = (x) => JSON.parse(JSON.stringify(x));
assert.deepEqual(J(CIKTI), [1280, 720]);

const P = pencere(3840, 2160, 3, [0.5, 0.5]);
assert.deepEqual([P.cw, P.ch, P.ow, P.oh, P.x0, P.y0], [1280, 720, 1280, 720, 1280, 720]);
const T = tamKare(3840, 2160);
assert.deepEqual([T.x0, T.y0, T.cw, T.ch, T.ow, T.oh], [0, 0, 3840, 2160, 1280, 720]);
assert.equal(pencere(3840, 2160, 3, [0, 0]).x0, 0);
assert.equal(pencere(3840, 2160, 3, [1, 1]).x0, 2560);
const Q = pencere(1920, 1080, 1.2, [0.5, 0.5]);          // 1600x900 → çıkış 1280x720
assert.deepEqual([Q.cw, Q.ch, Q.ow, Q.oh], [1600, 900, 1280, 720]);
const R = pencere(1280, 720, 2, [0.5, 0.5]);               // küçük kaynak: çıkış = pencere
assert.deepEqual([R.cw, R.ch, R.ow, R.oh], [640, 360, 640, 360]);

const o = { vw: 3840, vh: 2160, zoom: 3 };
let r = izle(null, null, 0, o);
assert.equal(r.tam, true); assert.equal(r.pencere.cw, 3840);
r = izle(r.d, { x0: .1, y0: .15, x1: .2, y1: .25 }, .1, o);
assert.equal(r.tam, false); assert.equal(r.kaydi, true); assert.equal(r.neden, "yuz");
assert.ok(Math.abs(r.d.merkez[0] - .15) < 1e-9);
r = izle(r.d, { x0: .12, y0: .15, x1: .22, y1: .25 }, .2, o);
assert.equal(r.kaydi, false);                               // iç bölgede: kaymaz
r = izle(r.d, { x0: .30, y0: .15, x1: .40, y1: .25 }, .3, o);
assert.equal(r.kaydi, true); assert.equal(r.neden, "kay");
r = izle(r.d, { x0: .30, y0: .15, x1: .40, y1: .25 }, .55, o);
assert.equal(r.kaydi, false);                               // kayarken yeni olay yok
assert.ok(r.d.merkez[0] > .15 && r.d.merkez[0] < .35);
r = izle(r.d, { x0: .30, y0: .15, x1: .40, y1: .25 }, .9, o);
assert.ok(Math.abs(r.d.merkez[0] - .35) < 1e-6);
r = izle(r.d, null, 2.0, o); assert.equal(r.tam, false);   // 1,1 sn yüzsüz: yerinde
assert.ok(Math.abs(r.d.merkez[0] - .35) < 1e-6);
r = izle(r.d, null, 3.0, o); assert.equal(r.tam, true); assert.equal(r.kaydi, true); assert.equal(r.neden, "tam");
r = izle(r.d, null, 3.5, o); assert.equal(r.kaydi, false); // zaten tam
assert.equal(izle(null, { x0: .4, y0: .4, x1: .6, y1: .6 }, 0, { vw: 1280, vh: 720, zoom: 1 }).pencere, null);
// pencere hep kare içinde
r = izle(null, { x0: 0, y0: 0, x1: .05, y1: .05 }, 0, o);
assert.ok(r.pencere.x0 >= 0 && r.pencere.y0 >= 0 && r.pencere.x0 + r.pencere.cw <= 3840);
// C1 (inceleme): 4K'da yakın oturan kişinin yüzü (660 px ≈ 0,305 kare yüksekliği) 720 px pencereye sığmaz → pencere yüze göre
// büyür (çıkışa küçültülür), sakin yüzde 10 sn'de en çok ilk olay
{
  const yuz = { x0: .45, y0: .35, x1: .58, y1: .655 };   // hf .305, wf .13
  let d = null, olay = 0, son = null;
  for (let i = 0; i <= 300; i++) { const r = izle(d, yuz, i / 30, o); d = r.d; if (r.kaydi) olay++; son = r.pencere; }
  assert.ok(olay <= 1, `sakin yüzde olay sayısı ${olay}`);
  assert.ok(son.ch >= 660 / 0.6, `pencere yüzü iç bölgesine almalı (ch ${son.ch})`);
  assert.ok(son.oh <= 720 && son.ow <= 1280);
}
// küçük yüz (uzak): en çok yakınlaştırma (yerel piksel)
{ const r = izle(null, { x0: .45, y0: .45, x1: .51, y1: .57 }, 0, o); assert.equal(r.pencere.cw, 1280); }
// yüz büyüyünce (öne gelince) pencere büyür, "boy" olayı
{
  let r = izle(null, { x0: .45, y0: .45, x1: .51, y1: .57 }, 0, o);
  r = izle(r.d, { x0: .40, y0: .30, x1: .56, y1: .66 }, .1, o);
  assert.equal(r.kaydi, true); assert.ok(r.pencere.ch > 720);
}
// 09.12 deneme (R8BKT8): yüz karenin altına yakınken pencere aşağı daha fazla inemez; yüz iç bölgeye hiç giremediği için pencere
// her 0,5 sn'de "kay" olayı üretip titriyordu. Gidilemeyen yere kayma olmamalı: sakin yüzde 10 sn'de en çok ilk olay.
{
  const o2 = { vw: 1920, vh: 1080, zoom: 1.5 }, yuz = { x0: .40, y0: .60, x1: .58, y1: .98 };
  let d = null, olay = 0;
  for (let i = 0; i <= 300; i++) { const r = izle(d, yuz, i / 30, o2); d = r.d; if (r.kaydi) olay++; }
  assert.ok(olay <= 1, `kenardaki sakin yüzde olay sayısı ${olay}`);
}
// 09.12 deneme (XQNFSM): kamera ayarı yüz payını GENİŞLİKLE (%25) ölçüyordu, izle pencereyi yüzün büyük boyutuyla (normalize,
// yükseklik) kuruyor: 16:9 pencerede yüksekliği %50 olan yüzün genişliği ~%24 kalıyor, ayar "yaklaşın" diyor, yaklaştıkça pencere de
// büyüyor. yuzPay izle ile aynı ölçü: yüzün pencere içindeki genişlik ve yükseklik payının büyüğü.
{
  // son ayar karesi: yüz 459x550 px (1920x1080 kare), pencere 1765x958
  const yuz = { x0: 0.4, y0: 0.3, x1: 0.4 + 459 / 1920, y1: 0.3 + 550 / 1080 };
  const p = { x0: 47, y0: 61, cw: 1765, ch: 958 };
  assert.ok(Math.abs(yuzPay(yuz, p, 1920, 1080) - 550 / 958) < 1e-9);
  // izle'nin kurduğu pencerede yüz payı hedefe (0,5) yakın olur: ayarın eşiği (0,4) yaklaşmadan geçilir
  const o = { vw: 1920, vh: 1080, zoom: 2.7 };
  const uzak = { x0: 0.45, y0: 0.35, x1: 0.45 + 287 / 1920, y1: 0.35 + 344 / 1080 };   // ~48 cm
  const r = izle(null, uzak, 0, o);
  const pay = yuzPay(uzak, r.pencere, 1920, 1080);
  assert.ok(pay >= 0.45 && pay <= 0.55, `izle penceresinde yüz payı ${pay}`);
  // tam kare (yakınlaştırma yok): 48 cm'de pay eşiğin altında, yakınlaştırınca geçer
  assert.ok(yuzPay(uzak, tamKare(1920, 1080), 1920, 1080) < 0.4);
  assert.equal(yuzPay(null, p, 1920, 1080), 0);
  assert.equal(yuzPay(yuz, null, 1920, 1080), 0);
}
console.log("kirpma: tamam");
