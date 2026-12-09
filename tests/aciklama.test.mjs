// 09.12: yönetim ekranında her sütun/etiketin açıklaması (ipucu) ve öğrenci sayfasının tam genişlik + sıralı/sayfalı tabloları
import assert from "node:assert/strict";
import fs from "node:fs";
const js = fs.readFileSync(new URL("../static/admin.js", import.meta.url), "utf8").split("\r\n").join("\n");
const html = fs.readFileSync(new URL("../static/admin.html", import.meta.url), "utf8").split("\r\n").join("\n");
const govde = (ad) => { const b = js.indexOf("function " + ad), e = js.indexOf("\n}\n", b) + 2; assert.ok(b > 0, ad + " yok"); return js.slice(b, e); };

// ipucu yardımcısı: title + görünür işaret (.ip), açıklama kaçışlı
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const satirAl = (bas) => { const b = js.indexOf(bas); assert.ok(b >= 0, bas + " yok"); return js.slice(b, js.indexOf("\n", b)); };
const { ip, thIp } = new Function("esc", satirAl("const ip =") + "\n" + satirAl("const thIp =") + "; return { ip, thIp };")(esc);
assert.equal(ip("Hata", ""), "Hata");
assert.equal(ip("Hata", 'a "b"'), '<span class="ip" title="a &quot;b&quot;">Hata</span>');
assert.match(thIp("Zaman", "x"), /^<th title="x"><span class="ip" title="x">Zaman<\/span><\/th>$/);
assert.match(html, /\.ip \{[^}]*dotted/, "ipucu işareti için stil yok");
assert.match(html, /\.ip::after \{[^}]*ⓘ/, "ⓘ işareti yok");

// Kurulum: her sütunun açıklaması ve tablo anlamını anlatan giriş notu
const KUR = js.slice(js.indexOf("const KUR_ALAN"), js.indexOf("function sekmeKurulum"));
for (const a of ["kamera", "fps", "ekran", "pencere", "dpr", "fs", "tarayici", "uzaklikCm", "islemeFps", "isci", "gecikmeMs"]) {
  assert.ok(KUR.includes(`["${a}",`), a + " KUR_ALAN'da yok");
  assert.match(KUR, new RegExp(`\\b${a}: "[^"]{15,}"`), a + " sütununun açıklaması yok");
}
const sk = govde("sekmeKurulum");
assert.match(sk, /thIp\(/, "kurulum başlıklarında ipucu yok");
assert.match(sk, /anlık görüntüsü/, "kurulumun ne olduğu anlatılmıyor");
assert.match(sk, /yalnız işlenen kare\/sn ya da işçi gecikmesi değişirse yeni satır açılmaz/, "yeni satır kuralı anlatılmıyor");
assert.match(sk, /ders başından/, "zaman sütununun neye göre olduğu yok");
assert.match(sk, /medyan, n=\$\{r\.olcum\.n\}/, "(medyan, n=…) davranışı bozulmuş");
assert.match(sk, /degisti/, "değişen hücre vurgusu bozulmuş");

// öğrenci sayfası: tam genişlik ve uzun tablolar sıralı/sayfalı
assert.match(js, /GENIS = new Set\(\[[^\]]*"ogrenci"/, "öğrenci sayfası tam genişlik değil");
for (const [f, ad] of [["sekmeKalite", "ogr_kal"], ["sekmeKurulum", "ogr_kur"], ["sekmeCihaz", "ogr_bakis"], ["sekmeOlaylar", "ogr_olay"]])
  assert.match(govde(f), new RegExp(`tabloDuzen\\(el\\.querySelector\\([^)]*\\), "${ad}"\\)`), `${f}: ${ad} tablosu tabloDuzen'e verilmiyor`);
assert.match(govde("koyuBeyazHtml") + govde("sekmeCihaz"), /tabloDuzen\(t, "ogr_kb/, "koyu-beyaz tabloları düzenlenmiyor");

// başlık ve etiket açıklamaları diğer sayfalarda da var
for (const f of ["viewDersler", "viewDers", "viewKalibrasyon", "sekmeKalite", "sekmeCihaz", "sekmeOlaylar", "koyuBeyazHtml", "kameraIsikHtml"])
  assert.match(govde(f), /\b(thIp|ip)\(/, f + " içinde açıklama yok");
assert.match(govde("viewMateryal"), /ip\(/, "materyal özetinde açıklama yok");
// Cihazlar: her sütunun ipucu var
const CS = js.slice(js.indexOf("const CIH_SUTUN"), js.indexOf("const CIH_IPUCU"));
const CI = js.slice(js.indexOf("const CIH_IPUCU"), js.indexOf("const KAMYER_AD"));
for (const [, k] of CS.matchAll(/\["(\w+)", "/g)) assert.match(CI, new RegExp(`\\b${k}: "`), k + " sütununun ipucu yok");
// Cihaz bilgisi etiketleri
const CE = js.slice(js.indexOf("const CIHAZ_ETIKET"), js.indexOf("const dAd"));
assert.ok([...CE.matchAll(/\["\w+", "[^"]+", "[^"]{10,}"\]/g)].length >= 14, "cihaz etiketlerinin açıklaması eksik");
assert.equal([...CE.matchAll(/\["\w+", "[^"]+"\]/g)].length, 0, "açıklamasız cihaz etiketi var");
console.log("aciklama: tamam");
