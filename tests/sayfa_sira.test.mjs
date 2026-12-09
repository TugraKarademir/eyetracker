// bakis_test.html: sayfa düzeyindeki kod, QS (adres parametreleri) tanımlanmadan önce QS'yi kullanmamalı.
// 09.12: beyaz tur için eklenen `const DERS_TON = QS.get(...)` QS'den önce çalışıp sayfanın bütün betiğini durduruyordu
// (kalibrasyon başlamıyordu). Fonksiyon gövdeleri sonra çalıştığı için yalnız girintisiz (sayfa düzeyi) satırlara bakılır.
// Çalıştırma: node tests/sayfa_sira.test.mjs
import fs from "node:fs";
import assert from "node:assert/strict";

const sayfa = fs.readFileSync(new URL("../static/bakis_test.html", import.meta.url), "utf8");
const satirlar = sayfa.split(/\r?\n/);
const qsTanim = satirlar.findIndex((s) => /^const QS = /.test(s));
assert.ok(qsTanim > 0, "const QS sayfada bulunamadı");
const erken = satirlar.slice(0, qsTanim).map((s, i) => [i + 1, s]).filter(([, s]) => /^(const|let|var) .*\bQS\./.test(s));
assert.deepEqual(erken, [], `QS tanımından (satır ${qsTanim + 1}) önce sayfa düzeyinde QS kullanılıyor`);

// 09.12 kullanıcı kararı: iki sayfa da kilidi yalnız ?kilit=1 ile açar; ders sayfası kamerayı açınca önceki oturumdan kalan elle
// ayarı çözer (sürücü elle modu sonraki açılışa taşıyor)
const ogr = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8");
for (const [ad, m] of [["bakis_test.html", sayfa], ["student.js", ogr]]) {
  assert.match(m, /const KILIT_ACIK = KameraMod\.kilitIstendi\(location\.search\)/, `${ad}: kilit varsayılanı KameraMod.kilitIstendi ile değil`);
}
assert.match(ogr, /KameraMod\.coz\([^)]*\)[^\n]*neden: "acilis"/, "student.js: kamera açılınca kilit çözülmüyor");
// 09.12: kamera ayarı yüz payını kırpmayla aynı ölçüyle (Kirpma.yuzPay) ölçer; ton beklemesinde talimat kutusu boş kalmaz
assert.match(sayfa, /yuzPay = Kirpma\.yuzPay\(f\.box, k, vw, vh\)/, "kamera ayarı yüz payını Kirpma.yuzPay ile ölçmüyor");
const ton = sayfa.slice(sayfa.indexOf("async function tonaGec"), sayfa.indexOf("async function beyazTur"));
assert.match(ton, /#gTxt"\)\.innerHTML = metin/, "ton beklemesinde talimat kutusu boş");
assert.equal((sayfa.match(/await tonaGec\([A-Z_]+, "[^"]+"/g) || []).length, 2, "tonaGec çağrıları metin vermiyor");
assert.match(ton, /visibility = "hidden"/, "ton beklemesinden sonra kutu gizlenmiyor");
// 09.12: konum düzeltmesi öğrenci "Başla"ya basmadan nokta göstermez; makul olmayan ölçek uygulanmaz
const kd = ogr.slice(ogr.indexOf("async function konumDuzelt"), ogr.indexOf("async function dersSonuKontrolu"));
assert.ok(kd.indexOf("BO.sonKart(") > 0 && kd.indexOf("BO.sonKart(") < kd.indexOf("BO.kontrol("), "konum düzeltmesi tıklamadan başlıyor");
assert.match(kd, /if \(basla !== true\) \{ OG\?\.ekle\("konumAtlandi"[^\n]*return; \}/, "yanıt yoksa atlanmıyor");
assert.match(kd, /KD\.makul\(o, innerWidth, innerHeight\)/, "ölçek makul mü bakılmıyor");
// 09.12: yalnız bakılan noktalarda (guide.bakarak: baş turu, koyu-beyaz turu) tıklama ne yazı çıkarır ne öğretilir
const tik = sayfa.slice(sayfa.indexOf('document.addEventListener("pointerdown"'), sayfa.indexOf("const tgt = guide ?"));
assert.match(tik, /guide\?\.bakarak/, "yalnız bakılan adımda tıklama engellenmiyor");
// 09.12: koyu-beyaz geçişi yumuşak (ani değil)
const tonF = sayfa.slice(sayfa.indexOf("function ekranTonu"), sayfa.indexOf("function ekranTonu") + 600);
assert.match(tonF, /transition/, "ekran tonu geçişi ani");
// 09.12: içi boş talimat kutusu hiçbir adımda görünmez (ekranın sol üst çeyreğinde boş sarı kutu kalıyordu)
assert.match(sayfa, /#guide:has\(> ?#gTxt:empty\) ?\{[^}]*display: ?none !important/, "boş talimat kutusu gizlenmiyor");
// 09.12: ton geçişi uyarısı bir sonraki noktanın yerinde (uzak köşede değil)
assert.match(ton, /async function tonaGec\(renk, metin, gecis = false, q = null\)/, "tonaGec nokta almıyor");
assert.equal((sayfa.match(/await tonaGec\([A-Z_]+, "[^"]+", (true|false), [KB]\[0\]\)/g) || []).length, 2, "tonaGec çağrıları sonraki noktayı vermiyor");
console.log("sayfa_sira: tamam");
