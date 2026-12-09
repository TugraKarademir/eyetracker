// Kırpma penceresinden bağımsız tam kare öznitelikleri (static/gaze.js gzTamKareLm, gzPose3Tam, gzKure; kare_kayit.js).
// Çalıştırma: node tests/tam_kare.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const kod = fs.readFileSync(new URL("../static/gaze.js", import.meta.url), "utf8");
const gz = kod.slice(kod.indexOf("const GZ = {"), kod.indexOf("};", kod.indexOf("const GZ = {")) + 2);
const fn = kod.slice(kod.indexOf("function gzKure"), kod.indexOf("class GazeModel"));
const ctx = vm.createContext({ Math, Number, Object, Array });
vm.runInContext(gz + "\n" + fn + "\nthis.GZ = GZ; this.kure = gzKure; this.tamLm = gzTamKareLm; this.tamPoz = gzPose3Tam; this.uyar = gzKameraUyar;", ctx);
const { kure, tamLm, tamPoz, uyar } = ctx;

// Sahte 478 yüz noktası (tam karede, [a, b] aralığında, belirlenimci)
const sahteLm = (a, b) => Array.from({ length: 478 }, (_, i) => ({ x: a + (b - a) * ((i * 37) % 101) / 100, y: a + (b - a) * ((i * 53) % 97) / 96, z: ((i * 11) % 13 - 6) / 100 }));
const pencereyeKoy = (L, k) => L.map((q) => ({ x: (q.x * k.vw - k.x0) / k.cw, y: (q.y * k.vh - k.y0) / k.ch, z: q.z * k.vw / k.cw }));
const maxFark = (a, b) => { let m = 0; const A = Array.isArray(a[0]) || typeof a[0] === "object" ? a.flatMap((q) => [q.x, q.y, q.z]) : a, B = Array.isArray(b[0]) || typeof b[0] === "object" ? b.flatMap((q) => [q.x, q.y, q.z]) : b; for (let i = 0; i < A.length; i++) m = Math.max(m, Math.abs(A[i] - B[i])); return m; };

const tam = sahteLm(0.40, 0.60);
const k1 = { x0: 1280, y0: 720, cw: 1280, ch: 720, vw: 3840, vh: 2160 }, k2 = { ...k1, x0: 1400, y0: 700 };
const a = tamLm(pencereyeKoy(tam, k1), k1), b = tamLm(pencereyeKoy(tam, k2), k2);
assert.ok(maxFark(a, b) < 1e-9, "aynı yüz, farklı pencere → aynı tam kare noktaları");
assert.ok(maxFark(a, tam) < 1e-9);
const ka = kure(a, 3840, 2160), kb = kure(b, 3840, 2160);
assert.ok(ka && kb); assert.ok(maxFark(ka, kb) < 1e-6, "göz küresi (ex, ey, ölçek dahil) pencereden bağımsız");
assert.strictEqual(tamLm(tam, null), tam);
// küçültülmüş çıkış (tam kare 3840 → 1280 çıkış): lm çıkışta 0-1 olduğundan çeviri aynı
const kt = { x0: 0, y0: 0, cw: 3840, ch: 2160, vw: 3840, vh: 2160 };
assert.ok(maxFark(tamLm(pencereyeKoy(tam, kt), kt), tam) < 1e-9);

// Baş pozu (inceleme C2, I1): kırpmada MediaPipe tx/ty'yi doğru, yalnız derinliği (tz) kat kadar yakın verir; açıyı kendi
// varsaydığı ışına göre verir. Gerçek (tam kare) değerden MediaPipe'ın göreceğini kurup geri çeviririz: hangi pencere olursa olsun
// aynı gerçeğe dönmeli.
const rad = Math.PI / 180, FOV = 63, F = (2160 / 2) / Math.tan(FOV / 2 * rad);
const isin = (t) => { const n = Math.hypot(...t); return [Math.atan2(-t[0] / n, -t[2] / n) / rad, Math.asin(-t[1] / n) / rad]; };
function mpGorur(G, k) {   // G: gerçek { tx, ty, tz, yaw, pitch, roll }
  const kat = k.vh / k.ch, dx = k.x0 + k.cw / 2 - k.vw / 2, dy = k.y0 + k.ch / 2 - k.vh / 2, derin = -G.tz;
  const t = [G.tx - derin * dx / F, G.ty + derin * dy / F, G.tz / kat];
  const [ry, rp] = isin([G.tx, G.ty, G.tz]), [my, mp] = isin(t);
  const relYaw = G.yaw - ry, relPitch = G.pitch - rp;
  return { yaw: relYaw + my, pitch: relPitch + mp, roll: G.roll, tx: t[0], ty: t[1], tz: t[2], dist: Math.hypot(...t), relYaw, relPitch };
}
const G = { tx: 12, ty: -6, tz: -62, yaw: 8, pitch: -4, roll: 1 };
const pencereler = [k1, k2, { ...k1, x0: 2560, y0: 1440 }, { x0: 600, y0: 300, cw: 1800, ch: 1013, vw: 3840, vh: 2160 }, kt];
for (const k of pencereler) {
  const T = tamPoz(mpGorur(G, k), k);
  for (const a of ["tx", "ty", "tz", "yaw", "pitch", "roll"]) assert.ok(Math.abs(T[a] - G[a]) < 1e-6, `${a} pencere ${k.x0},${k.y0},${k.cw}: ${T[a]} ≠ ${G[a]}`);
  assert.ok(Math.abs(T.dist - Math.hypot(G.tx, G.ty, G.tz)) < 1e-6);
}
const p = { yaw: 5, pitch: -3, roll: 1, dist: 60, tx: 0, ty: 0, tz: -60, relYaw: 5, relPitch: -3 };
assert.strictEqual(tamPoz(p, null), p);
// Kalibrasyon kamera denetimi
assert.equal(uyar({ kamera: "3840x2160", kameraEtiket: "Dell" }, "Dell", "3840x2160"), null);
assert.match(uyar({ kamera: "3840x2160", kameraEtiket: "Dell" }, "OBSBOT", "3840x2160"), /kamera/);
assert.match(uyar({ kamera: "1280x720", kameraEtiket: "Dell" }, "Dell", "3840x2160"), /1280x720/);
assert.equal(uyar({ kamera: "3840x2160" }, "Dell", "3840x2160"), null);
assert.match(uyar(null, "Dell", "3840x2160"), /eski/);
// tam kare çevirisinden önce yakınlaştırmayla yapılmış kalibrasyon: öznitelik anlamı değişti, kullanılmaz
assert.match(uyar({ kamera: "1280x720", zoom: 2 }, "Dell", "1280x720"), /yakınlaştırma/);
assert.equal(uyar({ kamera: "1280x720", zoom: 2, tamKare: 1 }, "Dell", "1280x720"), null);
assert.equal(uyar({ kamera: "1280x720", zoom: 1 }, "Dell", "1280x720"), null);

// Kare kaydı: eski alanlar kırpma anlamında, tam kare yeni alanlarda
const kk = vm.createContext({ Math, Number, Object, Array, ArrayBuffer });
kk.globalThis = kk;
vm.runInContext(fs.readFileSync(new URL("../static/kare_kayit.js", import.meta.url), "utf8"), kk);
const { satir } = kk.KareKayit;
const P3 = { yaw: 1, pitch: 2, roll: 3, dist: 60, tx: 1, ty: 2, tz: -60 };
const temel = { t: 1, ep: 1, raw: [0.1], pose3: P3, yuz2d: { nx: 10, ny: 20, size: 30 }, kure: [1, 2, 3, 4, 5, 6, 7], lm: null };
const r0 = satir(temel, null);
assert.equal(r0.p3T, undefined); assert.equal(r0.y2T, undefined); assert.equal(r0.kuT, undefined);
assert.equal(r0.y2[0], 10);
const r1 = satir({ ...temel, pose3K: { ...P3, tx: 9 }, yuz2dK: { nx: 1, ny: 2, size: 3 }, kureK: [9, 9, 9, 9, 9, 9, 9] }, null);
assert.equal(r1.p3[4], 9); assert.equal(r1.p3T[4], 1);
assert.equal(r1.y2[0], 1); assert.equal(r1.y2T[0], 10);
assert.equal(r1.ku[0], 9); assert.equal(r1.kuT[0], 1);
console.log("tam_kare: tamam");
