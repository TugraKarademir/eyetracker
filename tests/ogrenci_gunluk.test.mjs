// Öğretmen paneli öğrenci ayrıntısı: olay metinleri ve canlı gözlem günlüğü (static/ogrenci_gunluk.js).
// Çalıştırma: node tests/ogrenci_gunluk.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, String, JSON, Object, Set });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/ogrenci_gunluk.js", import.meta.url), "utf8"), ctx);
const { olayMetin, ozet, ekle, duyguDagilim } = ctx.OgrenciGunluk;

// Gizlilik: yardım işareti, "Gördüm" ve uygunsuz hareket hiç gösterilmez
for (const kind of ["yardim", "yardim_goruldu", "uygunsuz"]) assert.equal(olayMetin({ t: 1, kind, data: {} }), null, kind);

// Türkçe adlar ve ayrıntılar
assert.deepEqual({ ...olayMetin({ kind: "hand", data: { up: true } }) }, { ad: "El", ayrinti: "kaldırdı" });
assert.equal(olayMetin({ kind: "reaction", data: { emoji: "👍", how: "el", gecikme: 4 } }).ayrinti, "👍 Anladım · el işaretiyle · 4 sn gecikmeli gönderildi");
assert.equal(olayMetin({ kind: "poll_answer", data: { answer: "hayir", how: "bas", soru: "Anlaşıldı mı?" } }).ayrinti, "Hayır · baş hareketiyle · soru: “Anlaşıldı mı?”");
assert.equal(olayMetin({ kind: "dikkat_cevap", data: { cevap: null, ms: null } }).ayrinti, "Cevapsız (20 sn içinde cevap gelmedi)");
assert.equal(olayMetin({ kind: "dikkat_cevap", data: { cevap: "evet", ms: 2500 } }).ayrinti, "Evet, dersteydi · 2.5 sn&#39;de");
assert.equal(olayMetin({ kind: "chat", data: { text: "<b>x</b>" } }).ayrinti, "&lt;b&gt;x&lt;/b&gt;");   // kaçış
assert.equal(olayMetin({ kind: "lower_hand", data: null }).ad, "El indirildi (öğretmen)");

// Özet: ölçülmeyen değer "veri yok"; kalibrasyonsuz bakış "bakış takibi kapalı"; tahmin yok
const AD = { EMO: { notr: { label: "Nötr" } }, AOI: { materyal: { label: "Materyal" } }, HSE_AD: { Neutral: "😐 Nötr" } };
assert.deepEqual({ ...ozet({ online: false }, AD) }, { "Durum": "çevrim dışı" });
const o = ozet({ online: true, face: false, emotion: null, hse: { top: "Neutral" }, gazeCal: false }, AD);
assert.equal(o["Durum"], "kamerada görünmüyor");
assert.equal(o["Duygu"], "veri yok");
assert.equal(o["Duygu (HSEmotion)"], "veri yok");   // yüz yokken son HSE değeri gösterilmez
assert.equal(o["Bakış bölgesi"], "veri yok: bakış takibi kapalı");
// 14.12: neden biliniyorsa yazılır
assert.equal(ctx.OgrenciGunluk.ozet({ online: true, face: true, gazeCal: false, bakisDurum: "yer_olculmedi" })["Bakış bölgesi"].startsWith("veri yok: sayfanın ekrandaki yeri"), true);
{ const k = { onceki: null, satirlar: [] };   // HSE birikir, ölçüm kesilince kaybolmaz
  ctx.OgrenciGunluk.ekle(k, { online: true, face: true, hse: { top: "Neutral", p: 0.5 } }, 1, {});
  ctx.OgrenciGunluk.ekle(k, { online: true, face: false, hse: null }, 2, {});
  assert.equal(k.hse.n, 1); assert.equal(k.hse.son.top, "Neutral"); }
assert.equal(ozet({ online: true, face: true, emotion: "notr", gazeCal: true, gazeRegion: "materyal" }, AD)["Bakış bölgesi"], "Materyal");
assert.equal(ozet({ online: true, face: true, gazeCal: true, gazeRegion: null }, AD)["Bakış bölgesi"], "belirsiz");

// Günlük: değişince EKLER (üstüne yazmaz), en yeni üstte; aynı değer tekrar eklenmez; üst sınır
const k = { onceki: null, satirlar: [] };
const st = { online: true, face: true, emotion: "notr", gazeCal: true, gazeRegion: "materyal" };
assert.equal(ekle(k, st, 10, AD), 4);
assert.equal(ekle(k, st, 11, AD), 0);
assert.equal(ekle(k, { ...st, gazeRegion: null }, 12, AD), 1);
assert.equal(k.satirlar.length, 5);
assert.equal(k.satirlar[0].t, 12); assert.equal(k.satirlar[0].alan, "Bakış bölgesi"); assert.equal(k.satirlar[0].deger, "belirsiz");
assert.ok(k.satirlar.some((x) => x.alan === "Bakış bölgesi" && x.deger === "Materyal"), "eski değer kayboldu");
const k2 = { onceki: null, satirlar: [] };
for (let i = 0; i < 20; i++) ekle(k2, { online: i % 2 === 0 }, i, AD, 5);
assert.equal(k2.satirlar.length, 5);

// Duygu dağılımı: null (ölçülmeyen) sayılmaz; hiç yoksa null
assert.equal(duyguDagilim([[1, 50, null, null, null]]), null);
assert.deepEqual(JSON.parse(JSON.stringify(duyguDagilim([[1, 0, 0, "notr"], [2, 0, 0, "notr"], [3, 0, 0, "mutlu"], [4, 0, 0, null]]))),
  { n: 3, yuzde: { notr: 67, mutlu: 33 } });
console.log("ogrenci_gunluk: tamam");
