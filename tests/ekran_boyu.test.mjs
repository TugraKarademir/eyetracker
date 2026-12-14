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

// 4) 10.12 otomatik: sunucu kaydı (IP) önce; izin yoksa monitör adı sorulmaz; izinle ad gönderilir; bulunamazsa null
{
  const ko = kayit({ oto: { ad: "E2240", mm: [477, 268], inc: 21.5, kaynak: "bilgisayar" }, inc: 24, sw: 1920, sh: 1080, dpr: 1 });
  assert.equal(ko.yontem, "otomatik"); assert.equal(ko.inc, 21.5); assert.equal(ko.pxMm, 4.0252);
  assert.equal(metin(ko), "21,5 inç (otomatik: E2240)");
  assert.equal(kayit({ oto: { inc: null }, inc: 24 }).yontem, "inc");   // geçersiz otomatik sonuç yok sayılır
  const istek = [];
  const getir = (tablo) => async (u) => { istek.push(u); return { ekran: tablo[u] ?? null }; };
  const { otoBul } = ctx.EkranBoyu;
  let s = await otoBul({ sw: 1920, sh: 1080, getir: getir({ "/api/ekran?w=1920&h=1080": { inc: 21.5, ad: "E2240" } }) });
  assert.equal(s.ekran.inc, 21.5);
  istek.length = 0;
  let sorildi = 0;
  const ekranlar = async () => { sorildi++; return { currentScreen: { label: "LG E2240" } }; };
  s = await otoBul({ sw: 1280, sh: 720, dpr: 1.5, getir: getir({}), ekranlar, izinDurumu: "prompt" });
  assert.equal(s.ekran, null); assert.equal(sorildi, 0); assert.deepEqual(istek, ["/api/ekran?w=1920&h=1080"]);   // izin sorusu çıkmaz
  s = await otoBul({ sw: 1280, sh: 720, dpr: 1.5, getir: getir({ "/api/ekran?w=1920&h=1080&ad=LG%20E2240": { inc: 21.5 } }), ekranlar, izinIste: true });
  assert.equal(s.ekran.inc, 21.5); assert.equal(s.ad, "LG E2240");
  s = await otoBul({ sw: 1, sh: 1, getir: async () => { throw new Error("ağ"); }, ekranlar: null, izinIste: true });
  assert.deepEqual({ ...s }, { ekran: null, ad: null });
}
{ // 14.12: Mac'in yerleşik ekran adı tanınmaz sayılır (kullanıcıya kartla ölçmesi söylenir)
  const { yerlesikAd } = ctx.EkranBoyu;
  for (const ad of ["Yerleşik Retina Ekran", "Built-in Retina Display", "Color LCD"]) assert.ok(yerlesikAd(ad), ad);
  assert.ok(!yerlesikAd("LG E2240")); assert.ok(!yerlesikAd(null));
}
console.log("ekran_boyu otomatik: tamam");
