// 09.12: Cihazlar listesi açılışta en yeni ders üstte, kamerayı açmamış öğrenciler en altta
import assert from "node:assert/strict";
import fs from "node:fs";
const js = fs.readFileSync(new URL("../static/admin.js", import.meta.url), "utf8").split("\r\n").join("\n");
const bas = js.indexOf("function cihazVarsayilanSira"), son = js.indexOf("\n}\n", bas) + 2;
assert.ok(bas > 0, "cihazVarsayilanSira yok");
const f = new Function(js.slice(bas, son) + "; return cihazVarsayilanSira;")();
const r = (ders, i, cihaz, dersCihazsiz = false) => ({ ders, dersSira: i, cihaz, dersCihazsiz });
const s = [r("ads", 2, null, true), r("Beyaz Işık", 1, null), r("Beyaz Işık", 1, { k: 1 }), r("Deneme-134", 0, { k: 1 }), r("Deneme-134", 0, { k: 1 })];
const out = s.slice().sort(f).map((x) => x.ders + (x.cihaz ? "+" : "-"));
assert.deepEqual(out, ["Deneme-134+", "Deneme-134+", "Beyaz Işık+", "Beyaz Işık-", "ads-"]);
// cihazsız eski ders, cihazlı daha eski dersin de altında
const t = [r("yeni-bos", 0, null, true), r("eski", 5, { k: 1 })].sort(f).map((x) => x.ders);
assert.deepEqual(t, ["eski", "yeni-bos"]);
assert.match(js, /const CIH = \{ sirala: null/, "açılış sıralaması varsayılan değil");
// 09.12: sayfalama, tam genişlik, ayrıntı sütunları
assert.match(js, /const CIH_SAYFA = 50/, "sayfalama yok");
assert.match(js, /APP\.classList\.toggle\("genis", GENIS\.has\(r\)\)/, "cihazlar tam genişlik değil");
for (const k of ["ekran", "agTuru", "kameraMaks", "gozluk", "ekranInc", "uzaklikCm"]) assert.ok(js.includes("cihazDetay?." + k), k + " sütunu yok");
console.log("cihaz_sira: tamam");
