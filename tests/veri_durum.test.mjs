// Öğretmen paneli veri akışı ve katılımcı metni (static/veri_durum.js). Çalıştırma: node tests/veri_durum.test.mjs
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const ctx = vm.createContext({ Math, Number, String, JSON });
ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(new URL("../static/veri_durum.js", import.meta.url), "utf8"), ctx);
const { veriDurum, katilimciMetin, ekranMetin } = ctx.VeriDurum;

const v = (kareYas, ek = {}) => ({ online: true, veri: { kare: 200, lm: 190, re: 200, yuzsuz: 10, olay: 5, yedekten: 0, kareYas, olayYas: 1, ...ek } });
assert.equal(veriDurum(v(3)).etiket, "geliyor");
assert.equal(veriDurum(v(30)).etiket, "gecikiyor");
assert.equal(veriDurum(v(120)).etiket, "gelmiyor");
assert.deepEqual([...veriDurum(v(3)).ayrinti], ["son kare 3 sn önce", "200 kare", "yüz noktası %95", "yüzsüz %5"]);
assert.ok(veriDurum(v(3, { re: 100, yedekten: 2 })).ayrinti.includes("göz kesiti %50"));
assert.ok(veriDurum(v(3, { yedekten: 2 })).ayrinti.includes("2 parti yedekten"));
assert.equal(veriDurum({ online: true, veri: null }).etiket, "kare henüz gelmedi");
assert.equal(veriDurum({ online: false }).etiket, "veri yok");
assert.equal(katilimciMetin({ gozluk: "gozluk", ekranBoyu: { yontem: "kart", kartInc: 15.6, inc: null } }), "👓 gözlük · 📏 15,6 inç (kart)");
assert.equal(katilimciMetin(null), "👓 gözlük: veri yok · 📏 ekran boyu: veri yok");
assert.equal(ekranMetin({ yontem: "inc", inc: 14 }), "14 inç (beyan)");
assert.equal(ekranMetin({ yontem: "bilmiyorum" }), "ekran boyu: bilmiyor");
// Tarayıcıdan ayrılma: veri durunca "gelmiyor" yerine "tarayıcı değişti"; veri sürerken etikete eklenir
const ay = veriDurum({ ...v(120), tabHidden: true, ayriSn: 40 });
assert.equal(ay.etiket, "tarayıcı değişti (sekme gizli)");
assert.equal(ay.durum, "ayri");
assert.equal(ay.ayrinti[0], "öğrenci sekme gizli (40 sn'dir)");
assert.equal(veriDurum({ ...v(3), odakYok: true }).etiket, "geliyor · başka pencerede");
assert.equal(veriDurum({ ...v(120), odakYok: true, online: false }).etiket, "gelmiyor");   // çevrim dışıyken ayrılma yazılmaz
assert.equal(veriDurum({ online: true, veri: null, tabHidden: true }).etiket, "tarayıcı değişti (sekme gizli)");
console.log("veri_durum: tamam");
