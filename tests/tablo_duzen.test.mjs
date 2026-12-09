// 09.12: yönetim tablolarında ortak sıralama + sayfalama (dersler, ders sayfası); hücre değeri data-v'den ya da metinden
import assert from "node:assert/strict";
import fs from "node:fs";
const js = fs.readFileSync(new URL("../static/admin.js", import.meta.url), "utf8").split("\r\n").join("\n");
const al = (ad) => { const b = js.indexOf("function " + ad), e = js.indexOf("\n}\n", b) + 2; assert.ok(b > 0, ad + " yok"); return js.slice(b, e); };
const hucreDeger = new Function(al("hucreDeger") + "; return hucreDeger;")();
const kars = new Function(al("hucreDeger") + al("degerKarsilastir") + "; return degerKarsilastir;")();
const td = (text, v) => ({ textContent: text, dataset: v == null ? {} : { v } });
assert.equal(hucreDeger(td("%88")), 88);
assert.equal(hucreDeger(td("12,5 dk")), 12.5);
assert.equal(hucreDeger(td("Deneme-134")), "Deneme-134");
assert.equal(hucreDeger(td("09.12.2026 11:03", "1796803397")), 1796803397);
assert.equal(hucreDeger(td("veri yok")), null);
assert.equal(hucreDeger(td("—")), null);
// veri yok her zaman sonda (iki yönde de)
const L = [null, 5, 1, null, 3];
assert.deepEqual(L.slice().sort((a, b) => kars(a, b, 1)), [1, 3, 5, null, null]);
assert.deepEqual(L.slice().sort((a, b) => kars(a, b, -1)), [5, 3, 1, null, null]);
assert.deepEqual(["ç", "b", "a"].sort((a, b) => kars(a, b, 1)), ["a", "b", "ç"]);
assert.match(js, /tabloDuzen\(APP\.querySelector\("#dersTbl"\)/, "dersler tablosu düzenlenmiyor");
assert.match(js, /tabloDuzen\(APP\.querySelector\("#ogrTbl"\)/, "ders sayfası öğrenci tablosu düzenlenmiyor");
assert.match(js, /tabloDuzen\(APP\.querySelector\("#matTbl"\)/, "ders sayfası materyal tablosu düzenlenmiyor");
assert.match(js, /GENIS = new Set\(\[[^\]]*"dersler"[^\]]*"ders"[^\]]*"cihazlar"/, "sayfalar tam genişlik değil");
console.log("tablo_duzen: tamam");
