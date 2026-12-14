// bakis_test.html: sayfa düzeyindeki kod, QS (adres parametreleri) tanımlanmadan önce QS'yi kullanmamalı.
// 09.12: (eski beyaz tur) `const DERS_TON = QS.get(...)` QS'den önce çalışıp sayfanın bütün betiğini durduruyordu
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
// 09.12: kamera ayarı yüz payını kırpmayla aynı ölçüyle (Kirpma.yuzPay) ölçer
assert.match(sayfa, /yuzPay = Kirpma\.yuzPay\(f\.box, k, vw, vh\)/, "kamera ayarı yüz payını Kirpma.yuzPay ile ölçmüyor");
// 09.12 (kullanıcı kararı): beyaz ekran bölümü kaldırıldı; ders sayfası kalibrasyonla aynı koyu temaya sabit
{
  for (const a of ["async function beyazTur", "async function tonaGec", "DERS_TON", "BEYAZ_SONUC", "beyaz_once", "beyaz_kontrol", "tiklamaTuru", "guide.bitince"])
    assert.ok(!sayfa.includes(a), `bakış testinde beyaz bölümden kalan: ${a}`);
  assert.match(sayfa, /const ogrenir = !dogrula \|\| \(dogrula === "kontrol" && ADIM_OGRET\);/, "kontrol tıklaması öğretim kuralı değişti");
  assert.match(fs.readFileSync(new URL("../static/student.html", import.meta.url), "utf8"), /<html lang="tr" data-tema="koyu">/, "öğrenci sayfası koyu temaya sabit değil");
  assert.match(fs.readFileSync(new URL("../static/style.css", import.meta.url), "utf8"), /html\[data-tema="koyu"\] \{[^}]*--bg: #0f1216/, "koyu tema değişkenleri yok");
  assert.doesNotMatch(ogr, /dn_isik_ref_|&ton=/, "öğrenci sayfası beyaz tura bağlı ışık referansı/ton kullanıyor");
}
// 09.12: konum düzeltmesi öğrenci "Başla"ya basmadan nokta göstermez; makul olmayan ölçek uygulanmaz
const kd = ogr.slice(ogr.indexOf("async function konumDuzelt"), ogr.indexOf("async function dersSonuKontrolu"));
assert.ok(kd.indexOf("BO.sonKart(") > 0 && kd.indexOf("BO.sonKart(") < kd.indexOf("BO.kontrol("), "konum düzeltmesi tıklamadan başlıyor");
assert.match(kd, /if \(basla !== true\) \{ OG\?\.ekle\("konumAtlandi"[^\n]*return; \}/, "yanıt yoksa atlanmıyor");
assert.match(kd, /KD\.makul\(o, innerWidth, innerHeight\)/, "ölçek makul mü bakılmıyor");
// 09.12: yalnız bakılan noktalarda (guide.bakarak: baş turu, hareketli nokta) tıklama ne yazı çıkarır ne öğretilir
const tik = sayfa.slice(sayfa.indexOf('document.addEventListener("pointerdown"'), sayfa.indexOf("const tgt = guide ?"));
assert.match(tik, /guide\?\.bakarak/, "yalnız bakılan adımda tıklama engellenmiyor");
// 09.12: içi boş talimat kutusu hiçbir adımda görünmez (ekranın sol üst çeyreğinde boş sarı kutu kalıyordu)
assert.match(sayfa, /#guide:has\(> ?#gTxt:empty\) ?\{[^}]*display: ?none !important/, "boş talimat kutusu gizlenmiyor");
// 09.12: kamera konumu sorusu (zorunlu, kameraya göre hatırlanır) ve kayıtlara girişi
assert.match(sayfa, /id="ayarKamYer"/, "kamera konumu sorusu yok");
assert.match(sayfa, /id="ayarKamTur"/, "kamera türü sorusu yok");
assert.match(sayfa, /const hazir = gzSecildi && ekSecildi && kySecildi &&/, "kamera konumu zorunlu değil");
assert.match(sayfa, /katilimci: \{ gozluk: GOZLUK, ekranBoyu: EKRAN_BOYU, kameraYeri: KAMERA_YERI \}/, "kamera konumu test kaydına girmiyor");
assert.match(sayfa, /gozluk: GOZLUK, ekranBoyu: EKRAN_BOYU, kameraYeri: KAMERA_YERI, n: KARE/, "kamera konumu kare başlığına girmiyor");
assert.match(sayfa, /gozluk: GOZLUK, ekranBoyu: EKRAN_BOYU, kameraYeri: KAMERA_YERI, zoom:/, "kamera konumu derse aktarılmıyor");
assert.match(sayfa, /dn_kamera_yeri_/, "kamera konumu hatırlanmıyor");
// 09.12: hareketli hedef: kontrol noktalarından sonra; yalnız bakış (tıklama yok sayılır); kayda girer
assert.match(sayfa, /<script src="\/izleme_yol\.js"><\/script>/, "izleme_yol.js yüklenmiyor");
assert.match(sayfa, /if \(kayit && bakarakTamam\) await hareketliHedef\(\);/, "izleme sırası yanlış");
const izF = sayfa.slice(sayfa.indexOf("async function hareketliHedef"), sayfa.indexOf("async function hareketliHedef") + 3500);
assert.match(izF, /bakarak: true/, "izlemede tıklama yok sayılmıyor");
assert.match(izF, /glFazBasla\("izleme"\)/, "izleme aşaması kaydedilmiyor");
assert.match(izF, /t0Ep/, "izleme başlangıç anı kaydedilmiyor");
assert.match(sayfa, /FAZ_TEK: \[[^\]]*"izleme"/, "izlemede RealEye öznitelikleri hesaplanmıyor");
assert.match(sayfa, /tiklamaOz: tiklamaOz, izleme: IZLEME_SONUC/, "izleme sonucu test kaydına girmiyor");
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
// 09.12 (WTD2SE incelemesi): ölçüm gönderilmeyen sürede (bakış testi, duraklatma) biriken bakış noktaları ve ham pencere atılır;
// işlenen kare/sn tabanı sıfırlanır (yoksa testten sonraki ilk örneğe 20 sn önceki noktalar giriyordu)
{
  const ogr = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8").split("\r\n").join("\n");
  assert.match(ogr, /if \(paused \|\| !analyzer \|\| kalCerceve \|\| !analyzer\.running\) \{ olcumsuzAt\(\); return; \}/, "ölçümsüz sürede pencere atılmıyor");
  assert.match(ogr, /function olcumsuzAt\(\) \{ kareOnceki = null; gaze\?\.flush\?\.\(\); analyzer\?\.hamAl\?\.\(\); \}/);
  // sekme/odak olayında 1 sn içinde ikinci örnek gönderilmez (çift örnek)
  assert.match(ogr, /const olayGonder = \(\) => \{ if \(analyzer && performance\.now\(\) - sonGonderim >= 1000\) sendMetrics\(\); \};/, "olayda çift örnek engellenmiyor");
  assert.match(ogr, /sonGonderim = performance\.now\(\);/);
  assert.match(ogr, /sendTimer = setInterval\(\(\) => \{ if \(performance\.now\(\) - sonGonderim >= 1000\) sendMetrics\(\); \}, 2000\)/, "zamanlayıcı olaydan hemen sonra çift örnek gönderiyor");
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
  assert.match(ogr, /const yuz = DikkatKarar\.yuzVar\(ham, s\.face\);/);
  // 09.12 (yalan veri yok): yüz yokken enerji ve duygu boş gider
  assert.match(ogr, /energy: yuz \? s\.energy : null, emotion: yuz \? s\.emotion : null,\s*face: yuz,/, "yüz yokken enerji/duygu gönderiliyor");
  assert.match(ogr, /ham\.hseDurum = DikkatKarar\.hseNeden\(/);
  assert.match(ogr, /ham\.sonKareYuz = s\.face \? 1 : 0; ham\.basTasma = s\.basTasma \? 1 : 0;/);
  assert.match(fs.readFileSync(new URL("../static/analyzer.js", import.meta.url), "utf8"), /s\.basTasma = !!det && \(dy > 0 \|\| dp > 0\);/);
}
console.log("sayfa_sira: tamam");
// 09.12: küçük ekranda (Mac, araç çubuklu tam ekran ~1470×835) kartların altı kesiliyordu ("Kalibrasyona geç" erişilemiyordu):
// tam sayfa kartlar kaydırılabilir, sığarsa ortada; başlangıç kartı ekran boyunu aşmaz; kamera önizlemesi ekran boyuna göre küçülür
{
  assert.match(sayfa, /\.kaydirKart \{[^}]*overflow-y: auto/, "kaydırılabilir kart stili yok");
  assert.match(sayfa, /\.kaydirKart > :first-child \{[^}]*margin-top: auto/, "kart sığınca ortalanmıyor");
  assert.match(sayfa, /\.kaydirKart > :last-child \{[^}]*margin-bottom: auto/, "kart sığınca ortalanmıyor");
  assert.equal((sayfa.match(/\.className = "kaydirKart"/g) || []).length, 3, "hazır kartı, kamera ayarı ve başla kartı kaydırılabilir değil");
  assert.match(sayfa, /#startCard \{[^}]*max-height: calc\(100vh - 16px\)[^}]*overflow: auto/s, "başlangıç kartı ekranı aşabiliyor");
  assert.match(sayfa, /id="ayarCv"[^>]*width:min\(640px,92vw,64vh\)/, "kamera önizlemesi ekran boyuna göre küçülmüyor");
}
console.log("sayfa_sira: küçük ekran tamam");

{ // 10.12: yüz profili adımı yeterli kare toplanana kadar uzar (yavaş bilgisayarda test "yüz profili alınamadı" diye duruyordu)
  assert.match(sayfa, /const PROFIL_HEDEF_KARE = 15;/);
  assert.match(sayfa, /if \(gecen >= sec \* 1000 && \(S\.length >= hedef \|\| gecen >= enCok\)\) break;/, "profil adımı kare hedefine göre uzamıyor");
  assert.doesNotMatch(sayfa, /await sleep\(sec \* 1000\);\n  beep\(\);/, "profil adımı hâlâ sabit süreli");
}
console.log("sayfa_sira: yüz profili uzar");

{ // 10.12: eski bakış karesinin pozu ham ölçüye yazılmaz
  const ogr2 = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8");
  assert.match(ogr2, /if \(!p \|\| !Number\.isFinite\(L\.ep\) \|\| Date\.now\(\) - L\.ep > 1000\) return null;/, "eski poz ham ölçüye giriyor");
}
console.log("sayfa_sira: eski poz atılır");

{ // 10.12: uzun süre yüz yoksa ders kareleri kaydedilmez (davranış testi: işlev metinden çıkarılıp çalıştırılır)
  const ogr3 = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8");
  const govde = ogr3.match(/DERS_KARE\.YUZSUZ_SN = 30;[\s\S]*?\nfunction yuzsuzAtla\(l\) \{[\s\S]*?\n\}\n/)[0];
  const olay = [];
  const f = new Function("DERS_KARE", "gaze", "window", govde + "return yuzsuzAtla;")({}, null, { OlayGunlugu: { ekle: (t, v) => olay.push([t, v]) } });
  assert.equal(f({ ep: 0 }), false);              // yüz var
  assert.equal(f({ ep: 10000, yok: 1 }), false);  // 10 sn yüzsüz: kaydedilir
  assert.equal(f({ ep: 31000, yok: 1 }), true);   // 31 sn: duraklar
  assert.equal(f({ ep: 32000, yok: 1 }), true);
  assert.equal(f({ ep: 33000 }), false);          // yüz geldi: sürer
  assert.deepEqual(olay.map((o) => o[0]), ["kareDuraklat", "kareSurdur"]);
  assert.equal(olay[1][1].atlanan, 2);
}
console.log("sayfa_sira: yüzsüz ders kaydı duraklar");

{ // 10.12: ders içi dikkat sorusu: cevapsız null (uydurulmaz), gizli sekmede/bakış testinde sorulmaz, analizör başlayınca kurulur
  const o4 = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8");
  assert.match(o4, /if \(paused \|\| kalCerceve \|\| bitiyor \|\| document\.hidden \|\| !analyzer\?\.running \|\| DIKKAT_SORU\.kart\) \{ dikkatSoruKur\(\); return; \}/);
  assert.match(o4, /const zaman = setTimeout\(\(\) => bitir\(null\), DIKKAT_SORU\.SURE \* 1000\);/);
  // 14.12 (kullanıcı kararı): kendiliğinden kurulmaz; öğretmen "dikkat_soru" gönderince sorulur
  assert.doesNotMatch(o4, /sendTimer = setInterval\([^\n]*\n    dikkatSoruKur\(\);/);
  assert.match(o4, /m\.type === "dikkat_soru"\) dikkatSoruSor\(\)/);
}
console.log("sayfa_sira: dikkat sorusu");

// 10.12 kullanıcı kararı (laboratuvarda ses yok): göz kapalı adımı ekranın tek seferlik yumuşak aydınlanmasıyla biter; tekrar/yanıp sönme yok
{
  assert.match(sayfa, /faceStep\("😌 <b>Gözlerinizi kapatın<\/b><br>ekran aydınlanınca açın", 3, \{ parla: true \}\)/);
  const govde = sayfa.slice(sayfa.indexOf("async function ekranParlat()"), sayfa.indexOf("async function faceStep("));
  assert.ok(govde.length > 0, "ekranParlat yok");
  assert.equal((govde.match(/opacity = "1"/g) || []).length, 1, "ekran yalnız bir kez aydınlanmalı");
  assert.doesNotMatch(govde, /setInterval|animation/, "yanıp sönme olmamalı");
  assert.doesNotMatch(sayfa, /bip sesini duyunca/);
}

// 10.12 kullanıcı kararı: kamera ayarından sonra ve kalibrasyon kartlarında "oturuşunuzu değiştirmeyin" + canlı uzaklık uyarısı
{
  assert.match(sayfa, /Şimdiki oturuşunuzu test bitene kadar koruyun/);
  const bas = sayfa.indexOf("function hareketsizDurum()"), son = sayfa.indexOf("function hazirKarti(");
  const H = new Function("gaze", "GLK", "HAREKETSIZ", "performance", sayfa.slice(bas, son) + "; return hareketsizDurum();");
  const P = { now: () => 10000 }, E = { YUZ_SN: 1 };
  const d = (dist, t = 9.9, ref = 50) => H({ latest: { t, pose3: { dist } } }, { ayar: { uzaklik: ref } }, E, P);
  assert.equal(Math.round(100 * d(60).sapma), 20);
  assert.equal(d(60, 5).yuz, false);                       // eski kare: yüz yok
  assert.equal(d(60, 9.9, null).sapma, null);              // kamera ayarı yoksa uydurulmaz
  const kart = sayfa.slice(son, sayfa.indexOf("// ---- Ekran tonu"));
  assert.match(kart, /adimSimdi !== "isi"/); assert.match(kart, /clearInterval\(iz\)/);
  console.log("sayfa_sira: hareketsiz uyarısı");
}
