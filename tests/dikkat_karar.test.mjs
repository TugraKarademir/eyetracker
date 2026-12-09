// Ders örneği kararları (static/dikkat_karar.js; 09.12 kullanıcı kararı). Çalıştırma: node tests/dikkat_karar.test.mjs
//  1) ekranDisi: baş alan dışına çıktıysa her zaman; bakış modeli "dışarı" diyorsa yalnız baş da alan dışına taşıyorsa
//     (tek yöne kayan kalibrasyon tek başına "ekran dışı" saymaz); sekme gizliyse ekran dışı
//  2) yuzVar: penceredeki karelerin yarısından fazlasında yüz; pencerede kare yoksa son kare
//  3) hseNeden: HSE değeri gelmediğinde nedeni
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync(new URL("../static/dikkat_karar.js", import.meta.url), "utf8"), ctx);
const { ekranDisi, yuzVar, hseNeden } = ctx.DikkatKarar;
const gDis = { cal: true, share: { disari: 0.8 } }, gIc = { cal: true, share: { disari: 0.1 } };

assert.equal(ekranDisi({ basAway: true, basTasma: true, g: gIc }), true);
assert.equal(ekranDisi({ basAway: false, basTasma: false, g: gDis }), false, "kalibrasyon kayması tek başına ekran dışı sayıldı");
assert.equal(ekranDisi({ basAway: false, basTasma: true, g: gDis }), true);
assert.equal(ekranDisi({ basAway: false, basTasma: true, g: gIc }), false);
assert.equal(ekranDisi({ basAway: false, basTasma: true, g: { cal: false, coarse: true, share: { disari: 0.6 } } }), true);
assert.equal(ekranDisi({ basAway: false, basTasma: true, g: { cal: false } }), false);
assert.equal(ekranDisi({ basAway: false, basTasma: false, g: null, gizli: true }), true);

assert.equal(yuzVar({ n: 7, yuzN: 4 }, false), true, "7 karenin 4'ünde yüz varken yok dendi");
assert.equal(yuzVar({ n: 6, yuzN: 3 }, true), false);
assert.equal(yuzVar({ n: 6, yuzN: 0 }, true), false);
assert.equal(yuzVar(null, true), true);
assert.equal(yuzVar({ n: 0, yuzN: 0 }, false), false);

assert.equal(hseNeden({ acik: false }), "kapali");
assert.equal(hseNeden({ acik: true, gizli: true }), "sekme_gizli");
assert.equal(hseNeden({ acik: true, occluded: true, status: "el yüzü örtüyor (ölçüm yok)" }), "el_ortuyor");
assert.equal(hseNeden({ acik: true, status: "yüz yok" }), "yuz_yok");
assert.equal(hseNeden({ acik: true, status: "hata: x" }), "hata");
assert.equal(hseNeden({ acik: true, status: "çalışıyor", probs: null }), "olcum_yok");
assert.equal(hseNeden({ acik: true, status: "çalışıyor", probs: [1] }), "eski");
console.log("dikkat_karar: tamam");
