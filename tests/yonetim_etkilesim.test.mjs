// 14.12: yönetim ekranı — yeni olay türleri zaman çizelgesinde, bakış durumu (neden), sayfa ısısı ve HSE grafiği bağlantıları
import assert from "node:assert/strict";
import fs from "node:fs";
const js = fs.readFileSync(new URL("../static/admin.js", import.meta.url), "utf8").split("\r\n").join("\n");
const html = fs.readFileSync(new URL("../static/admin.html", import.meta.url), "utf8");
const al = (ad) => { const b = js.indexOf("function " + ad + "("), e = js.indexOf("\n}\n", b) + 2; assert.ok(b > 0, ad + " yok"); return js.slice(b, e); };
const sabit = (ad) => { const b = js.indexOf("const " + ad + " = "), e = js.indexOf("};", b) + 2; assert.ok(b >= 0, ad + " yok"); return js.slice(b, e); };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const nTag = (n, b) => ` [n=${n} ${b}]`;

// olay sözlüğü: yeni türler işaretlenir; sınıf geneli olanlar ayrı
const OLAY = new Function(sabit("OLAY") + "; return OLAY;")();
for (const k of ["poll", "dikkat_soru", "poll_answer", "dikkat_cevap", "reaction", "yardim", "yardim_goruldu", "uygunsuz"]) assert.ok(OLAY[k], k + " zaman çizelgesinde yok");
assert.deepEqual(Object.keys(OLAY).filter((k) => OLAY[k].sinif).sort(), ["dikkat_soru", "poll"]);
const olayGorunur = new Function("OLAY", al("olayGorunur") + "; return olayGorunur;")(OLAY);
assert.equal(olayGorunur({ kind: "poll", data: {} }), true);
assert.equal(olayGorunur({ kind: "hand", data: { up: false } }), false);
assert.equal(olayGorunur({ kind: "topic", data: {} }), false);
assert.match(js, /sekil === "elmas"/, "elmas işareti çizilmiyor");

const olayDetay = new Function(al("olayDetay") + "; return olayDetay;")();
assert.equal(olayDetay({ kind: "poll", data: { text: "Anladınız mı?" } }), "Anladınız mı?");
assert.equal(olayDetay({ kind: "poll_answer", data: { answer: "hayir" } }), "hayır");
assert.equal(olayDetay({ kind: "dikkat_cevap", data: { cevap: null } }), "cevapsız");
assert.equal(olayDetay({ kind: "reaction", data: { emoji: "👍" } }), "👍");
assert.equal(olayDetay({ kind: "yardim", data: null }), "");

// bakış durumu: veri yoksa "kayıt yok" (tahmin yok); bakış varsa neden yazılmaz
const BAKIS_DURUM_AD = new Function(sabit("BAKIS_DURUM_AD") + "; return BAKIS_DURUM_AD;")();
assert.equal(Object.keys(BAKIS_DURUM_AD).length, 7);
assert.equal(BAKIS_DURUM_AD.yer_olculmedi, "sayfanın ekrandaki yeri ölçülmedi");
const bakisNeden = new Function("esc", "nTag", "BAKIS_DURUM_AD", al("bakisNeden") + "; return bakisNeden;")(esc, nTag, BAKIS_DURUM_AD);
assert.match(bakisNeden({ bakis_nokta: 5, bakis_durum: { n: 3, en_sik_neden: "kaba", yuzde: { kaba: 100 } } }), /bakış var/);
assert.match(bakisNeden({ bakis_nokta: 0, bakis_durum: { n: 0, kayitsiz: 9, en_sik_neden: null, yuzde: {} } }), /kayıt yok/);
assert.match(bakisNeden({ bakis_nokta: 0, bakis_durum: null }), /kayıt yok/);
assert.equal(bakisNeden({ bakis_nokta: 0, bakis_durum: { n: 3, en_sik_neden: "model_yok", yuzde: { model_yok: 67, kaba: 33 } } }), "kalibrasyon yok %67 [n=3 örnek]");
assert.match(bakisNeden({ bakis_nokta: 0, bakis_durum: { n: 2, en_sik_neden: null, yuzde: { aktif: 100 } } }), /^aktif/);
const bakisDurumHtml = new Function("esc", "nTag", "BAKIS_DURUM_AD", al("bakisDurumHtml") + "; return bakisDurumHtml;")(esc, nTag, BAKIS_DURUM_AD);
assert.equal(bakisDurumHtml({ n: 3, kayitsiz: 0, sayi: { kaba: 1, model_yok: 2 }, yuzde: { kaba: 33, model_yok: 67 } }), "kalibrasyon yok %67 · kalibrasyon zayıf %33 [n=3 örnek]");
assert.match(bakisDurumHtml({ n: 0, kayitsiz: 4, sayi: {}, yuzde: {} }), /kayıt yok.*4 örnekte kayıt yok/);

// HSE adları teacher.js ile aynı
const tjs = fs.readFileSync(new URL("../static/teacher.js", import.meta.url), "utf8");
const hA = /const HSE_AD = (\{[^\n]*?\});/.exec(js)[1], hT = /const HSE_AD = (\{[^\n]*?\});/.exec(tjs)[1];
assert.equal(hA, hT, "HSE_AD teacher.js ile farklı");

// bağlantılar: ders sayfasında sayfa ısısı / HSE / etkileşimler; öğrenci ısı sekmesinde materyalsiz de sayfa ısısı
assert.match(js, /sayfaIsiKart\(d\.sayfa_isi, "sayfaIsi"/);
assert.match(js, /hseKart\(d\.hse, "sınıf geneli"\)/);
assert.match(js, /etkilesimKart\(d\.etkilesim/);
assert.match(js, /bu derste materyal yok \(materyal ısısı yok\)\.<\/span><\/div>` \+ sayfa/);
assert.match(js, /bakisDurumHtml\(o\.bakis_durum\)/);
// grafik yüksekliği panellerle tutarlı (valence/arousal paneli eklendi)
const P = JSON.parse(/const GR_PANEL = (\[[^\n;]*\]);/.exec(js)[1].replace(/"/g, '"'));
const pad = /const GR_PAD = \{ l: \d+, r: \d+, t: (\d+), b: (\d+) \}, GR_ARA = (\d+);/.exec(js);
assert.ok(P.some(([k]) => k === "va"), "valence/arousal paneli yok");
const yuk = P.reduce((a, [, h]) => a + h, 0) + (P.length - 1) * +pad[3] + +pad[1] + +pad[2];
assert.match(html, new RegExp(`\\.og \\{ width: 100%; height: ${yuk}px;`), "grafik tuvali yüksekliği " + yuk + " değil");
console.log("yonetim_etkilesim: tamam");
