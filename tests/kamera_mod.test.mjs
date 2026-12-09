// Kamera modu seçimi, açma, karşılaştırma, kilit (static/kamera_mod.js). Çalıştırma: node tests/kamera_mod.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, Object, JSON, Array, Promise, Error, TypeError, URLSearchParams, console });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/kamera_mod.js", import.meta.url), "utf8"), ctx);
const { adaylar, sec, karsilastir, siraSonraki, ac, kilitle, coz, dersSirasi, ptzOku, dersTercih, kilitIstendi } = ctx.KameraMod;
const J = (x) => JSON.parse(JSON.stringify(x));

const cap4k = { width: { min: 160, max: 3840 }, height: { min: 120, max: 2160 }, frameRate: { min: 1, max: 60 } };
assert.deepEqual(J(adaylar(cap4k).map((m) => `${m.w}x${m.h}@${m.fps}`)), ["3840x2160@60", "1920x1080@60", "1280x720@60"]);
assert.deepEqual(J(adaylar({ width: { max: 1280 }, height: { max: 720 }, frameRate: { max: 30 } }).map((m) => m.w)), [1280]);
assert.deepEqual(J(adaylar({})), []);
assert.deepEqual(J(adaylar(null)), []);
assert.equal(adaylar({ width: { max: 1920 }, height: { max: 1080 } })[0].fps, null);   // kare hızı bilinmiyor
assert.equal(sec(cap4k, {}).w, 3840);
assert.equal(sec(cap4k).w, 3840);
assert.equal(sec(cap4k, { tercih: { w: 1920, h: 1080 } }).w, 1920);
assert.equal(sec(cap4k, { tercih: { w: 1920, h: 1080, fps: 30 } }).fps, 30);
assert.equal(sec(cap4k, { tercih: { w: 999, h: 1 } }).w, 3840);
assert.equal(sec(cap4k, { sira: 4 }).w, 1920);
assert.equal(sec({}, {}), null);

assert.equal(karsilastir({ w: 3840, h: 2160, fps: 60 }, { width: 3840, height: 2160, frameRate: 30 }).uyari, false);
assert.equal(karsilastir({ w: 3840, h: 2160, fps: 60 }, { width: 3840, height: 2160, frameRate: 29 }).uyari, true);
assert.equal(karsilastir({ w: 3840, h: 2160, fps: 30 }, { width: 1280, height: 720, frameRate: 30 }).uyari, true);
assert.equal(karsilastir({ w: 1280, h: 720, fps: 30 }, { width: 1280, height: 720, frameRate: 30 }).fark, null);
assert.deepEqual(J(karsilastir({ w: 3840, h: 2160, fps: 60 }, { width: 3840, height: 2160, frameRate: 30 }).fark), { fps: [60, 30] });

const depo = { m: {}, getItem(k) { return this.m[k] ?? null; }, setItem(k, v) { this.m[k] = String(v); } };
assert.deepEqual(J([0, 1, 2, 3].map(() => siraSonraki(depo, "s", 3))), [0, 1, 2, 0]);

// Sahte kamera
function sahte({ cap = cap4k, settings = { width: 1280, height: 720, frameRate: 30 }, ptzHata = false, applyHata = false } = {}) {
  const kayit = { gum: [], apply: [] };
  const track = {
    label: "Sahte", getCapabilities: () => cap, getSettings: () => ({ ...settings }),
    async applyConstraints(c) { kayit.apply.push(J(c)); if (applyHata) throw new Error("olmaz"); if (c.width) Object.assign(settings, { width: c.width.ideal, height: c.height.ideal, frameRate: Math.min(30, c.frameRate?.ideal ?? 30) }); if (c.advanced) Object.assign(settings, ...c.advanced); },
  };
  const md = { async getUserMedia(k) { kayit.gum.push(J(k)); if (ptzHata && k.video.pan) throw new TypeError("pan yok"); return { getVideoTracks: () => [track] }; } };
  return { md, kayit, track, settings };
}

{
  const s = sahte();
  const r = await ac({ md: s.md });
  assert.equal(s.kayit.gum[0].video.pan, true);
  assert.deepEqual(s.kayit.apply[0], { width: { ideal: 3840 }, height: { ideal: 2160 }, frameRate: { ideal: 60 } });
  assert.equal(r.istenen.w, 3840); assert.equal(r.gelen.width, 3840); assert.equal(r.karsi.uyari, false);
}
{
  ctx.__dnKamera = { cozunurluk: { w: 1280, h: 720 } };
  const s = sahte();
  const r = await ac({ md: s.md });
  assert.equal(s.kayit.apply.length, 0, "sarmalayıcının seçtiği 1280x720 ezilmez");
  assert.equal(r.istenen.w, 1280);
  delete ctx.__dnKamera;
}
{
  const s = sahte({ ptzHata: true });
  const r = await ac({ md: s.md });
  assert.equal(s.kayit.gum.length, 2); assert.equal(s.kayit.gum[1].video.pan, undefined); assert.ok(r.stream);
}
{
  const s = sahte({ applyHata: true });
  const r = await ac({ md: s.md });
  assert.ok(r.karsi.hata); assert.equal(r.karsi.uyari, true);
}
{
  const s = sahte({ cap: { ...cap4k, exposureMode: ["continuous", "manual"], exposureTime: { min: 1, max: 1000 } },
                    settings: { width: 3840, height: 2160, exposureMode: "continuous", exposureTime: 120 } });
  const k = await kilitle(s.track);
  assert.deepEqual(J(k.kilitli), ["exposureMode"]); assert.deepEqual(J(k.olmayan), ["focusMode", "whiteBalanceMode"]);
  assert.deepEqual(s.kayit.apply.at(-1), { advanced: [{ exposureMode: "manual", exposureTime: 120 }] });
  const c = await coz(s.track);
  assert.deepEqual(J(c), ["exposureMode"]);
  assert.deepEqual(s.kayit.apply.at(-1), { advanced: [{ exposureMode: "continuous" }] });
}
{
  // kayıtlı mod başka kameraya aitse yok sayılır (en yüksek seçilir); aynı kameradaysa kullanılır
  const s1 = sahte(); const r1 = await ac({ md: s1.md, tercih: { w: 1920, h: 1080, etiket: "Başka" } });
  assert.equal(r1.istenen.w, 3840);
  const s2 = sahte(); const r2 = await ac({ md: s2.md, tercih: { w: 1920, h: 1080, etiket: "Sahte" } });
  assert.equal(r2.istenen.w, 1920);
}
assert.deepEqual(J(await kilitle(null)), { kilitli: [], olmayan: ["focusMode", "exposureMode", "whiteBalanceMode"], degersiz: [], deger: {} });
// 09.12 deneme (RWYP5H): kamera şimdiki pozlama/renk sıcaklığı değerini bildirmiyorsa "manual" değersiz uygulanınca sürücü kendi
// varsayılanına geçiyor: görüntü %30 karardı, renk bozuldu. Değeri bilinmeyen ayar kilitlenmez; kilitlenenlerin değeri sonuçta yazılır.
{
  const s = sahte({ cap: { ...cap4k, exposureMode: ["continuous", "manual"], whiteBalanceMode: ["continuous", "manual"] },
                    settings: { width: 3840, height: 2160, exposureMode: "continuous", whiteBalanceMode: "continuous", colorTemperature: 4600 } });
  const n0 = s.kayit.apply.length;
  const k = await kilitle(s.track);
  assert.deepEqual(J(k.kilitli), ["whiteBalanceMode"]);
  assert.deepEqual(J(k.olmayan), ["focusMode", "exposureMode"]);
  assert.deepEqual(J(k.degersiz), ["exposureMode"]);
  assert.deepEqual(J(k.deger), { colorTemperature: 4600 });
  assert.equal(s.kayit.apply.length, n0 + 1);
  assert.deepEqual(s.kayit.apply.at(-1), { advanced: [{ whiteBalanceMode: "manual", colorTemperature: 4600 }] });
}

// Ders modu sırası (09.12, kullanıcı kararı): her yeni derste sıradaki mod; aynı derste sayfa yenilenince aynı mod kalır
{
  const D = new Map(), depo = { getItem: (k) => (D.has(k) ? D.get(k) : null), setItem: (k, v) => D.set(k, String(v)) };
  const a = dersSirasi(depo, "AAA", 3), a2 = dersSirasi(depo, "AAA", 3), b = dersSirasi(depo, "BBB", 3), c = dersSirasi(depo, "CCC", 3), d = dersSirasi(depo, "DDD", 3);
  assert.deepEqual(J([a, a2, b, c, d]), [{ sira: 0, yeni: true }, { sira: 0, yeni: false }, { sira: 1, yeni: true }, { sira: 2, yeni: true }, { sira: 0, yeni: true }]);
  assert.deepEqual(J(dersSirasi(null, "X", 3)), { sira: null, yeni: true });   // depo yoksa sıra yok (en yüksek mod)
}
// Kamera pan/tilt/zoom: yalnız kameranın bildirdiği alanlar; hiçbiri yoksa null (sahte değer yok)
assert.equal(ptzOku({ getSettings: () => ({ width: 1920 }) }), null);
assert.equal(ptzOku(null), null);
assert.deepEqual(J(ptzOku({ getSettings: () => ({ pan: 3600, tilt: -7200, zoom: 150 }) })), { pan: 3600, tilt: -7200, zoom: 150 });
assert.deepEqual(J(ptzOku({ getSettings: () => ({ zoom: 100, faceFraming: true }) })), { zoom: 100, ff: 1 });
assert.equal(ptzOku({ getSettings: () => { throw new Error("x"); } }), null);

// 09.12 deneme (RWYP5H): dn_kamera_mod derse bağlı değildi; aynı derse ikinci girişte başka dersin kalibrasyon modu (1920x1080)
// dersin sıradaki modunu (1280x720) ezdi. Kayıtlı mod yalnız aynı dersin kalibrasyonundan geliyorsa kullanılır.
{
  const depo = (o) => ({ getItem: (k) => (k in o ? o[k] : null) });
  const m = { etiket: "Sahte", w: 1920, h: 1080, fps: 30 };
  assert.deepEqual(J(dersTercih(depo({ dn_kamera_mod: JSON.stringify({ ...m, ders: "RWYP5H" }) }), "RWYP5H")), { ...m, ders: "RWYP5H" });
  assert.equal(dersTercih(depo({ dn_kamera_mod: JSON.stringify({ ...m, ders: "ESKI01" }) }), "RWYP5H"), null);
  assert.equal(dersTercih(depo({ dn_kamera_mod: JSON.stringify(m) }), "RWYP5H"), null);   // eski kayıt: ders bilgisi yok
  assert.equal(dersTercih(depo({ dn_kamera_mod: "bozuk{" }), "RWYP5H"), null);
  assert.equal(dersTercih(depo({}), "RWYP5H"), null);
  assert.equal(dersTercih(null, "RWYP5H"), null);
}
// 09.12 kullanıcı kararı: kamera hep otomatikte; pozlama/renk kilidi yalnız ?kilit=1 ile (deneme için). Kamera bayat değer
// bildirdiğinden (her açılışta 156.25 / 4600 K) "şimdiki değerde kilitle" yanlış değere kilitliyordu.
assert.equal(kilitIstendi(""), false);
assert.equal(kilitIstendi("?gomulu=1&ders=X"), false);
assert.equal(kilitIstendi("?kilit=0"), false);
assert.equal(kilitIstendi("?kilit=1"), true);
assert.equal(kilitIstendi("?ders=X&kilit=1"), true);
assert.equal(kilitIstendi(undefined), false);
console.log("kamera_mod: tamam");
