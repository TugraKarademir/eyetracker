// static/bas_hareketi.js: baş sallama ile evet/hayır (sentetik sinyal)
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
const ctx = {}; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../static/bas_hareketi.js", import.meta.url), "utf8"), ctx);
const { olustur } = ctx.BasHareketi;
// 15 Hz örnekle, f Hz salınım; ilk karar döner
const oynat = (yawA, pitchA, sure = 2, f = 1.5, gurultu = 0) => {
  const d = olustur(); let k = null;
  for (let i = 0; i <= sure * 15 && !k; i++) {
    const t = i / 15, s = Math.sin(2 * Math.PI * f * t), r = () => (Math.random() - 0.5) * gurultu;
    k = d.ekle(t, 3 + yawA * s + r(), -2 + pitchA * s + r());
  }
  return k;
};
assert.equal(oynat(1, 10), "evet");          // aşağı-yukarı
assert.equal(oynat(12, 1), "hayir");         // sağa-sola
assert.equal(oynat(0, 0, 3, 1.5, 2), null);  // durgun baş, ±1° titreme
assert.equal(oynat(1, 3), null);             // küçük dinleme sallanması (genlik eşiğin altında)
assert.equal(oynat(10, 10), null);           // çapraz/dairesel: hiçbir eksen baskın değil
{ // aşağı bakıp kalmak (1 bacak) ya da klavyeye bakıp dönmek (2 bacak) evet sayılmaz
  for (const f of [(i) => (i < 5 ? 0 : -15), (i) => (i < 5 || i > 15 ? 0 : -15)]) {
    const d = olustur(); let k = null;
    for (let i = 0; i < 30; i++) k = k || d.ekle(i / 15, 0, f(i));
    assert.equal(k, null);
  }
}
assert.equal(olustur().ekle(0, NaN, 1), null);
console.log("bas_hareketi: tamam");
