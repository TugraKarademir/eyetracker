// static/yardim_isareti.js: yardım işareti sırası (A: dört parmak açık + başparmak içeride → B: yumruk, başparmak içeride)
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
const ctx = {}; vm.createContext(ctx);
for (const f of ["parmak.js", "yardim_isareti.js"]) vm.runInContext(fs.readFileSync(new URL(`../static/${f}`, import.meta.url), "utf8"), ctx);
const { parmaklar } = ctx.Parmak, { olustur } = ctx.YardimIsareti;
// Durumları doğrudan veren sahte parmak okuyucu: el = { dort, bas }
const oku = (x) => x;
const A = { dort: 4, bas: false }, B = { dort: 0, bas: false }, BAS_YUKARI = { dort: 0, bas: true }, BES = { dort: 4, bas: true };
const oynat = (dizi, d = olustur(oku)) => { let k = false, t = 0; for (const [el, sn] of dizi) for (let i = 0; i < sn * 15; i++, t += 1 / 15) k = d.ekle(t, el) || k; return k; };
assert.equal(oynat([[A, 1], [B, 1]]), true);                       // doğru sıra
assert.equal(oynat([[A, 1], [null, 0.5], [B, 1]]), true);          // arada el bir an kaybolursa da
assert.equal(oynat([[B, 1], [A, 1]]), false);                      // ters sıra
assert.equal(oynat([[A, 0.2], [B, 1]]), false);                    // açık avuç çok kısa
assert.equal(oynat([[A, 1], [null, 4], [B, 1]]), false);           // arada çok uzun
assert.equal(oynat([[BES, 1], [B, 1]]), false);                    // başparmak açık el sallama / beş
assert.equal(oynat([[A, 1], [BAS_YUKARI, 1]]), false);             // 👍 ile biten
assert.equal(oynat([[A, 1], [B, 0.2]]), false);                    // yumruk çok kısa
{ const d = olustur(oku); assert.equal(oynat([[A, 1], [B, 1]], d), true); assert.equal(oynat([[A, 1], [B, 1]], d), false); }   // BEKLE içinde tekrar yok
assert.equal(typeof parmaklar, "function");
console.log("yardim_isareti: tamam");
