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
assert.equal((sayfa.match(/await tonaGec\([A-Z_]+, "[^"]+"/g) || []).length, 1, "tonaGec çağrıları metin vermiyor");
// 09.12 (2. sürüm): beyaz bölüm mevcut modeli ders tonunda düzeltir: uyarı ortada, önce ölçülen 5 tıklama sonra öğretilir, sonra kontrol, sonra derse aktarım
{
  const bt = sayfa.slice(sayfa.indexOf("async function beyazTur"), sayfa.indexOf("async function bakarakKalibrasyon"));
  assert.match(bt, /tonaGec\(DERS_TON, "Ekran beyaza dönüyor[^"]*", true,\s*\{ x: Math\.round\(innerWidth \/ 2\), y: Math\.round\(innerHeight \/ 2\) \}\)/, "beyaz uyarısı ortada değil");
  const i1 = bt.indexOf('tiklamaTuru(O, "beyaz_once")'), i2 = bt.indexOf("ogret(b.win"), i3 = bt.indexOf('tiklamaTuru(K, "beyaz_kontrol")'), i4 = bt.indexOf('$("#saveBtn").onclick()');
  assert.ok(i1 > 0 && i1 < i2 && i2 < i3 && i3 < i4, "beyaz bölüm sırası yanlış (ölç → düzelt → kontrol → aktar)");
  assert.match(bt, /uzakNoktalar\(onceki, 10\)/, "beyaz noktaları kullanılmamış yerlerden seçilmiyor");
  assert.match(bt, /TonIsik\.ikiyeBol\(U\)/, "beyaz noktaları yakın çiftlere bölünmüyor");
  assert.doesNotMatch(bt, /new GazeModel\(\); m\.fit/, "beyazda sıfırdan model kuruluyor");
  const tk = sayfa.slice(sayfa.indexOf('document.addEventListener("pointerdown"'), sayfa.indexOf("// ---- Göz/yüz profili"));
  assert.match(tk, /const ogrenir = !dogrula \|\| \(\(dogrula === "kontrol" \|\| dogrula === "beyaz_kontrol"\) && ADIM_OGRET\);/, "beyaz ölçüm tıklaması hemen öğretiliyor");
  assert.match(tk, /if \(dogrula === "beyaz_once"\) BEYAZ_BEKLEYEN\.push/, "beyaz düzeltme tıklaması saklanmıyor");
  assert.match(sayfa, /if \(guide\.bitince\) \{ const f = guide\.bitince; guide = null; f\(\); return; \}/, "tıklamalı tur bitince sürmüyor");
}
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
// 09.12: ton geçişi uyarısı verilen yerde (2. sürüm: beyaz uyarısı ekranın ortasında, yukarıda sınanır)
assert.match(ton, /async function tonaGec\(renk, metin, gecis = false, q = null\)/, "tonaGec nokta almıyor");
// 09.12: kamera konumu sorusu (zorunlu, kameraya göre hatırlanır) ve kayıtlara girişi
assert.match(sayfa, /id="ayarKamYer"/, "kamera konumu sorusu yok");
assert.match(sayfa, /id="ayarKamTur"/, "kamera türü sorusu yok");
assert.match(sayfa, /const hazir = gzSecildi && ekSecildi && kySecildi &&/, "kamera konumu zorunlu değil");
assert.match(sayfa, /katilimci: \{ gozluk: GOZLUK, ekranBoyu: EKRAN_BOYU, kameraYeri: KAMERA_YERI \}/, "kamera konumu test kaydına girmiyor");
assert.match(sayfa, /gozluk: GOZLUK, ekranBoyu: EKRAN_BOYU, kameraYeri: KAMERA_YERI, n: KARE/, "kamera konumu kare başlığına girmiyor");
assert.match(sayfa, /gozluk: GOZLUK, ekranBoyu: EKRAN_BOYU, kameraYeri: KAMERA_YERI, zoom:/, "kamera konumu derse aktarılmıyor");
assert.match(sayfa, /dn_kamera_yeri_/, "kamera konumu hatırlanmıyor");
// 09.12: hareketli hedef: kontrol noktalarından sonra, koyu-beyazdan önce; yalnız bakış (tıklama yok sayılır); kayda girer
assert.match(sayfa, /<script src="\/izleme_yol\.js"><\/script>/, "izleme_yol.js yüklenmiyor");
assert.match(sayfa, /if \(kayit && bakarakTamam\) \{ await hareketliHedef\(\); await beyazTur\(\); \}/, "izleme sırası yanlış");
const izF = sayfa.slice(sayfa.indexOf("async function hareketliHedef"), sayfa.indexOf("async function hareketliHedef") + 3500);
assert.match(izF, /bakarak: true/, "izlemede tıklama yok sayılmıyor");
assert.match(izF, /glFazBasla\("izleme"\)/, "izleme aşaması kaydedilmiyor");
assert.match(izF, /t0Ep/, "izleme başlangıç anı kaydedilmiyor");
assert.match(sayfa, /FAZ_TEK: \[[^\]]*"izleme"/, "izlemede RealEye öznitelikleri hesaplanmıyor");
assert.match(sayfa, /beyazTur: BEYAZ_SONUC, izleme: IZLEME_SONUC/, "izleme sonucu test kaydına girmiyor");
// 09.12: ders: kamera konumu ders kaydı başlığında; tıklamadan sonraki 0,5 sn her karede büyük göz kesiti
{
  const ogr = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8");
  assert.match(ogr, /ekranBoyu: gaze\?\.report\?\.ekranBoyu \?\? null, kameraYeri: gaze\?\.report\?\.kameraYeri \?\? null/, "kamera konumu ders başlığında yok");
  assert.match(ogr, /if \(olcumSuruyor \|\| t - sonTik < TIK_REB_MS \|\| t - sonReB >= 1000\)/, "tıklamada büyük göz kesiti alınmıyor");
  assert.match(ogr, /const TIK_REB_MS = 500/);
}
// 09.12: kart düğmesi hiçbir çağrıda "undefined" yazmaz; hareketli nokta kartı düğme yazısı verir
assert.match(sayfa, /function hazirKarti\(baslik, metin, dugme = "Başla"\)/, "kart düğmesinin varsayılan yazısı yok");
assert.match(sayfa, /hazirKarti\(`🎯 Hareketli nokta \(\$\{S\} sn\)`, `[^`]+`, "Başla"\)/, "hareketli nokta kartı düğme yazısı vermiyor");
// 09.12: ton geçişinde önceki noktanın sarı halkası ve etiketi kalmaz (uyarı sol üstte, eski nokta sağ altta kalıyordu)
assert.match(ton, /async function tonaGec[^\n]*\n  document\.querySelectorAll\("\.tgt"\)\.forEach\(\(n\) => n\.remove\(\)\); noktaEtiketSil\(\);/, "ton geçişinde eski nokta kalıyor");
// 09.12 (WTD2SE incelemesi): ölçüm gönderilmeyen sürede (bakış testi, duraklatma) biriken bakış noktaları ve ham pencere atılır;
// işlenen kare/sn tabanı sıfırlanır (yoksa testten sonraki ilk örneğe 20 sn önceki noktalar giriyordu)
{
  const ogr = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8").split("\r\n").join("\n");
  assert.match(ogr, /if \(paused \|\| !analyzer \|\| kalCerceve \|\| !analyzer\.running\) \{ olcumsuzAt\(\); return; \}/, "ölçümsüz sürede pencere atılmıyor");
  assert.match(ogr, /function olcumsuzAt\(\) \{ kareOnceki = null; gaze\?\.flush\?\.\(\); analyzer\?\.hamAl\?\.\(\); \}/);
  // sekme/odak olayında 1 sn içinde ikinci örnek gönderilmez (çift örnek)
  assert.match(ogr, /const olayGonder = \(\) => \{ if \(analyzer && performance\.now\(\) - sonGonderim >= 1000\) sendMetrics\(\); \};/, "olayda çift örnek engellenmiyor");
  assert.match(ogr, /sonGonderim = performance\.now\(\);/);
  assert.doesNotMatch(ogr, /addEventListener\("blur", \(\) => \{ if \(analyzer\) sendMetrics\(\); \}\)/);
  // kontrol noktası sekme gizliyken yapıldıysa sıra harcanmaz, sekme görünür olunca yeniden sorulur
  assert.match(ogr, /if \(L\.some\(\(m\) => m\.gizli\)\) \{ olcumSira--; tekrar = true; \}/, "gizli sekmedeki kontrol noktası tekrarlanmıyor");
  const olc = fs.readFileSync(new URL("../static/bakis_olcum.js", import.meta.url), "utf8");
  assert.match(olc, /gizli: gizli \|\| document\.hidden/, "kontrol noktasında gizli sekme işaretlenmiyor");
}
// 09.12: ders örneği kararları dikkat_karar.js ile (ekran dışı, yüz, HSE nedeni); ham kayıtta karar girdileri de durur
{
  const ogr = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8");
  const html = fs.readFileSync(new URL("../static/student.html", import.meta.url), "utf8");
  assert.match(html, /<script src="\/dikkat_karar\.js"><\/script>\s*<script src="\/student\.js">/);
  assert.match(ogr, /const away = DikkatKarar\.ekranDisi\(\{ basAway: s\.lookingAway, basTasma: s\.basTasma, g, gizli: document\.hidden \}\);/);
  assert.match(ogr, /face: DikkatKarar\.yuzVar\(ham, s\.face\)/);
  assert.match(ogr, /ham\.hseDurum = DikkatKarar\.hseNeden\(/);
  assert.match(ogr, /ham\.sonKareYuz = s\.face \? 1 : 0; ham\.basTasma = s\.basTasma \? 1 : 0;/);
  assert.match(fs.readFileSync(new URL("../static/analyzer.js", import.meta.url), "utf8"), /s\.basTasma = !!det && \(dy > 0 \|\| dp > 0\);/);
}
console.log("sayfa_sira: tamam");
