// Ders verisi tarayıcı yedeği (static/ders_yedek.js) saf kısımları. Çalıştırma: node tests/ders_yedek.test.mjs
//  1) kayit: uçuştaki + tampon kareler (eski önce), boşsa null, kimlik yoksa null
//  2) parcalar: olay 5000, beden 3000, kare PARTI'lik parçalar; hepsi yedekten işaretli; kare başlığında yedek zamanı
//  3) gonder: 2xx gönderilir, 4xx atılır, ağ hatasında kalan parçalar kayda geri yazılır (IndexedDB sahte)
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, JSON, Date, Promise, Object, Array, console });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/ders_yedek.js", import.meta.url), "utf8"), ctx);
const Y = ctx.DersYedek;

// 1)
const r = Y.kayit({ code: "ABC", sid: "s_1234", ucusta: [{ ep: 1 }, { ep: 2 }], kareler: [{ ep: 3 }], beden: [{ tur: "el" }], olaylar: [[1, "tik"]], t: 5 });
assert.equal(r.anahtar, "ABC_s_1234");
assert.deepEqual([...r.kareler.map((k) => k.ep)], [1, 2, 3]);
assert.equal(Y.kayit({ code: "ABC", sid: "s_1234" }), null);
assert.equal(Y.kayit({ code: "ABC", sid: null, kareler: [{}] }), null);
assert.equal(Y.kayit({ code: "ABC", sid: "s_1234", ucusta: null, kareler: [{ ep: 9 }] }).kareler.length, 1);

// 2)
const buyuk = Y.kayit({ code: "ABC", sid: "s_1234", kareler: Array.from({ length: 320 }, (_, i) => ({ ep: i })), olaylar: Array.from({ length: 5001 }, () => [1, "x"]), t: 7 });
const P = Y.parcalar(buyuk, 150);
assert.deepEqual(JSON.parse(JSON.stringify(P.map((p) => [p.tur, p.n]))), [["olaylar", 5000], ["olaylar", 1], ["kareler", 150], ["kareler", 150], ["kareler", 20]]);
assert.ok(P.every((p) => p.govde.yedekten === true && p.govde.code === "ABC" && p.govde.sid === "s_1234"));
assert.equal(P[2].govde.baslik.yedekT, 7);

// 3) sahte IndexedDB: hepsi/yaz/sil yerine bellek (gonder iç fonksiyonları DersYedek üzerinden değil, kapanış içinden çağırır →
//    globalThis.indexedDB sahtesi)
function sahteIdb() {
  const depo = new Map();
  const istek = (f) => { const q = {}; setTimeout(() => { q.result = f(); q.onsuccess?.(); }); return q; };
  const db = { transaction: () => { const tx = {}; const st = {
      put: (v) => { depo.set(v.anahtar, structuredClone(v)); setTimeout(() => tx.oncomplete?.()); return istek(() => v.anahtar); },
      delete: (a) => { depo.delete(a); setTimeout(() => tx.oncomplete?.()); return istek(() => undefined); },
      getAll: () => { const q = istek(() => [...depo.values()].map((v) => structuredClone(v))); setTimeout(() => setTimeout(() => tx.oncomplete?.())); return q; } };
    tx.objectStore = () => st; return tx; } };
  return { depo, idb: { open: () => { const q = {}; setTimeout(() => { q.result = db; q.onsuccess(); }); return q; } } };
}
const S = sahteIdb();
ctx.indexedDB = S.idb; ctx.setTimeout = setTimeout; ctx.structuredClone = structuredClone;
await Y.yaz(Y.kayit({ code: "ABC", sid: "s_1234", kareler: Array.from({ length: 300 }, (_, i) => ({ ep: i })), olaylar: [[1, "x"]] }));
await Y.yaz(Y.kayit({ code: "XYZ", sid: "s_9999", kareler: [{ ep: 1 }] }));
let cagri = 0;
const o = await Y.gonder(150, async (u, opt) => {
  const g = JSON.parse(opt.body); cagri++;
  if (g.code === "XYZ") return { status: 404 };                 // ders yok: atılır
  if (g.kareler && g.kareler[0].ep === 150) throw new Error("ağ");   // ikinci kare partisinde ağ kesildi
  return { status: 200 };
});
assert.equal(o.gonderilen, 151); assert.equal(o.atilan, 1); assert.equal(o.kalan, 150);
assert.equal(S.depo.has("XYZ_s_9999"), false);
const kalan = S.depo.get("ABC_s_1234");
assert.equal(kalan.kareler.length, 150); assert.equal(kalan.kareler[0].ep, 150); assert.equal(kalan.olaylar.length, 0);
const o2 = await Y.gonder(150, async () => ({ status: 200 }));
assert.equal(o2.gonderilen, 150); assert.equal(S.depo.size, 0);
console.log("ders_yedek: tamam");
// I2 (inceleme): büyük göz kesitli (reB) kareler bayta göre bölünür; 413 gelirse reB atılıp yeniden denenir (kare atılmaz)
{
  const kb = Array.from({ length: 150 }, (_, i) => ({ kt: i, reB: [1] }));
  const P2 = Y.parcalar({ code: "C", sid: "s", t: 1, baslik: {}, kareler: kb, beden: [], olaylar: [] }, 150);
  assert.ok(P2.filter((p) => p.tur === "kareler").length > 1, "reB'li 150 kare tek partiye sığmaz");
  assert.equal(P2.reduce((n, p) => n + p.n, 0), 150);
  const govdeler = [];
  const o3 = await Y.gondurParca({ tur: "kareler", n: 2, govde: { kareler: [{ kt: 1, reB: [1] }, { kt: 2 }] } }, async (u, opt) => {
    const g = JSON.parse(opt.body); govdeler.push(g); return { status: g.kareler.some((k) => k.reB) ? 413 : 200 };
  });
  assert.equal(o3.durum, 200); assert.equal(o3.reBAtilan, 1); assert.equal(govdeler.length, 2);
}
console.log("ders_yedek (bayt): tamam");
