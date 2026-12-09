// 09.12 (2. sürüm): yönetim ekranında beyaz bölümün düzeltme sonuçları (koyu kontrol → beyaz önce → beyaz sonra)
import assert from "node:assert/strict";
import fs from "node:fs";
const js = fs.readFileSync(new URL("../static/admin.js", import.meta.url), "utf8").split("\r\n").join("\n");
const govde = (ad) => { const b = js.indexOf("function " + ad), e = js.indexOf("\n}\n", b) + 2; assert.ok(b > 0, ad + " yok"); return js.slice(b, e); };
const satirAl = (bas) => { const b = js.indexOf(bas); assert.ok(b >= 0, bas + " yok"); return js.slice(b, js.indexOf("\n", b)); };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const kb = new Function("esc", "YOK", `${satirAl("const ip =")}\n${satirAl("const thIp =")}\n${satirAl("const KB_AD =")}\n${govde("koyuBeyazHtml")}\nreturn koyuBeyazHtml;`)(esc, "veri yok");

const v2 = { surum: 2, ton: { koyu: "#0f141b", ders: "#f6f7f9" }, dersModeli: "karmaH", dersModeliOnce: "reL", noktaKaynagi: "kullanılmamış yerler",
  parlaklik: { koyu: 140, ders: 110 },
  karsilastirma: { karmaH: { koyu: 110, once: 200, sonra: 130, tonEtkisi: 90, duzeltmeEtkisi: -70, n: [5, 5, 5] },
                   reL: { koyu: 80, once: null, sonra: 95, tonEtkisi: null, duzeltmeEtkisi: null, n: [5, 0, 5] } } };
const h = kb([{ koyu_beyaz: v2 }]);
for (const s of ["Koyu ekran kontrol", "Beyaz, düzeltmeden önce", "Beyaz, düzeltmeden sonra", "Ton etkisi", "Düzeltme etkisi"]) assert.ok(h.includes(s), s + " sütunu yok");
assert.match(h, /karmaH[^]*?\(derste kullanılan\)/, "derse giden model işaretli değil");
assert.ok(h.includes("+90 px") && h.includes("-70 px"), "farklar yazılmıyor");
assert.ok(h.includes("kullanılmamış yerler"), "nokta kaynağı yazılmıyor");
assert.ok(h.includes("reL"), "düzeltmeden önceki ders modeli yazılmıyor");
assert.ok(h.indexOf("karmaH") < h.indexOf(">reL<"), "derse giden model ilk satırda değil");
assert.ok(!/undefined|NaN/.test(h), "undefined/NaN var");
// 1. sürüm kayıtları (eski koyu9/beyaz9 karşılaştırması) hâlâ gösterilir
const h1 = kb([{ koyu_beyaz: { karsilastirma: { koyu9: { koyu: 389, beyaz: 358, fark: -31, n: [5, 5] } }, dersModeli: "karmaH", ton: {}, parlaklik: {}, model: {} } }]);
assert.ok(h1.includes("Koyu ekranda 9 noktayla kurulan") && h1.includes("358 px"), "eski kayıt gösterilmiyor");
assert.ok(kb([{ koyu_beyaz: { surum: 2, hata: "kamera yok" } }]).includes("kamera yok"), "hata gösterilmiyor");
console.log("beyaz_yonetim: tamam");
