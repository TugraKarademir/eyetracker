// Normalize göz kesiti (static/re_yama.js reNormKesit, 10.12): döndürülmüş gözde kesit yine yatay çıkar ve ölçek köşe arasına göre.
// Çalıştırma: node tests/re_norm.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

// Sahte tuval: kaynak görüntü f(x, y) (0-255); drawImage hangi bölgeyi okuduğunu kaydeder, getImageData o bölgeyi verir
let bolge = null, f = null;
const ctx2 = { clearRect() {}, drawImage(_s, x0, y0, w, h) { bolge = { x0, y0, w, h }; },
  getImageData(_a, _b, w, h) { const d = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const v = f(bolge.x0 + x + 0.5, bolge.y0 + y + 0.5), i = 4 * (y * w + x); d[i] = d[i + 1] = d[i + 2] = v; d[i + 3] = 255; }
    return { data: d }; } };
const ctx = vm.createContext({ Math, Float32Array, Float64Array, Uint8Array, Number, Array, Object, document: { createElement: () => ({ width: 0, height: 0, getContext: () => ctx2 }) } });
vm.runInContext(fs.readFileSync(new URL("../static/re_yama.js", import.meta.url), "utf8"), ctx);
const reNormKesit = vm.runInContext("reNormKesit", ctx);

// İki göz: merkezler (300,200) ve (420,200+...), 30° döndürülmüş; köşe arası 40 px. Görüntü: göz doğrusu boyunca 6 px'lik parlak şerit.
const th = Math.PI / 6, L = 40, merkez = [[300, 200], [400, 258]];
const p = Array.from({ length: 478 }, () => [0, 0]);
const kose = [[362, 263], [33, 133]];
merkez.forEach(([cx, cy], k) => { const [i, j] = kose[k];
  p[i] = [cx - L / 2 * Math.cos(th), cy - L / 2 * Math.sin(th)]; p[j] = [cx + L / 2 * Math.cos(th), cy + L / 2 * Math.sin(th)]; });
f = (x, y) => { // en yakın göz doğrusuna dik uzaklık < 3 px → 255
  for (const [cx, cy] of merkez) { const d = Math.abs(-(x - cx) * Math.sin(th) + (y - cy) * Math.cos(th)), u = (x - cx) * Math.cos(th) + (y - cy) * Math.sin(th);
    if (d < 3 && Math.abs(u) < 40) return 255; }
  return 0; };
const r = reNormKesit({}, p);
assert.ok(r && r.g.length === 2 * 60 * 36 && r.p.length === 8);
for (let k = 0; k < 2; k++) {
  const sat = (row) => { let s = 0; for (let c = 10; c < 50; c++) s += r.g[k * 2160 + row * 60 + c]; return s / 40; };
  assert.ok(sat(17) > 200 && sat(18) > 200, `göz ${k}: orta satır parlak değil (${sat(17)})`);   // şerit yatay ve ortada
  assert.ok(sat(2) < 10 && sat(33) < 10, `göz ${k}: üst/alt satır karanlık değil`);
  assert.ok(Math.abs(r.p[4 * k + 2] - L) < 0.01 && Math.abs(r.p[4 * k + 3] - th) < 1e-3);
}
assert.equal(reNormKesit({}, p.slice(0, 400)), null);
console.log("re_norm: tamam");

// 10.12 (hız): büyük + normalize kesit tek okumayla aynı sonucu verir; okuma sayısı 1
{
  let okuma = 0; const eski = ctx2.getImageData; ctx2.getImageData = (...a) => { okuma++; return eski(...a); };
  const E = vm.runInContext("reEgitimKesitleri", ctx)({}, p);
  assert.equal(okuma, 1);
  const tekN = reNormKesit({}, p), tekB = vm.runInContext("reBuyukKesit", ctx)({}, p);
  assert.deepEqual([...E.reN.g], [...tekN.g]); assert.deepEqual([...E.reN.p], [...tekN.p]);
  assert.ok(tekB, "büyük kesit alınamadı"); assert.deepEqual([...E.reB], [...tekB]);
  assert.deepEqual({ ...vm.runInContext("reEgitimKesitleri", ctx)({}, p.slice(0, 400)) }, { reB: null, reN: null });
  ctx2.getImageData = eski;
  console.log("re_norm: tek okuma tamam");
}
