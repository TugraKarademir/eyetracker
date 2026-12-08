// Fiziksel ekran boyutu (static/ekran_boyu.js). Çalıştırma: node tests/ekran_boyu.test.mjs
//  1) kartHesap: 85,6 mm kart 323,5 px → 3,78 px/mm; 1920×1080 CSS px ekran ≈ 508×286 mm ≈ 23 inç; geçersizde null
//  2) kayit: kart varsa yöntem kart (beyan inç de yazılır), yoksa inç, yoksa bilmiyorum, hiçbiri yoksa null
//  3) metin
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, String, JSON, Date });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/ekran_boyu.js", import.meta.url), "utf8"), ctx);
const { kartHesap, kayit, metin, saklaAnahtar } = ctx.EkranBoyu;

// 1)
const k = kartHesap(323.5, 1920, 1080);
assert.equal(k.pxMm, 3.7792);
assert.deepEqual([...k.ekranMm], [508.0, 285.8]);
assert.equal(k.kartInc, 22.9);
assert.equal(kartHesap(0, 1920, 1080), null);
assert.equal(kartHesap(300, NaN, 1080), null);
// 2)
const e = kayit({ kart: k, inc: 24, sw: 1920, sh: 1080, dpr: 1 });
assert.equal(e.yontem, "kart"); assert.equal(e.inc, 24); assert.equal(e.kartInc, 22.9); assert.deepEqual([...e.ekranCss], [1920, 1080]);
assert.equal(kayit({ inc: 15.6, sw: 1366, sh: 768 }).yontem, "inc");
assert.equal(kayit({ inc: 15.6 }).pxMm, null);   // kart yoksa ölçülmüş değer uydurulmaz
assert.equal(kayit({ bilmiyorum: true }).yontem, "bilmiyorum");
assert.equal(kayit({}), null);
assert.equal(kayit({ inc: NaN }), null);
// 3)
assert.equal(metin(e), "22,9 inç (kartla ölçüldü; beyan 24)");
assert.equal(metin(kayit({ inc: 15.6 })), "15,6 inç (beyan)");
assert.equal(metin(null), "belirtilmedi");
assert.equal(saklaAnahtar(1920, 1080), "dn_ekran_boyu_1920x1080");
console.log("ekran_boyu: tamam");
