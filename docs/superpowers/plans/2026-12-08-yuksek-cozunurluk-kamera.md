# Yüksek çözünürlüklü kamera Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Kamera desteklediği en yüksek modda açılır; model yüzü izleyen 1280×720'lik kırpmayı işler, konuma bağlı girdiler tam karede hesaplanır; eğitim için büyük göz kesiti, kamera ayar kilidi, PTZ okuma ve ölçüm sayfası.

**Architecture:** İki yeni saf modül (`kamera_mod.js`: mod seçimi/açma/kilit; `kirpma.js`: pencere ve izleme) + `gaze.js` içinde tam kare çevirisi. Sayfalar (`student.js`, `bakis_test.html`) bu modülleri kullanır. Kayıt biçimi geriye uyumlu: eski alanlar aynı anlamda, yeni alanlar eklenir.

**Tech Stack:** Tarayıcı JS (betik etiketiyle yüklenen IIFE'ler, `G.Ad = {...}` dışa aktarma), node `vm` ile birim test (`tests/*.test.mjs`), Python sunucu değişmez.

**Spec:** `docs/superpowers/specs/2026-12-08-yuksek-cozunurluk-kamera-design.md`

## Global Constraints

- Yalan veri yok: ölçülemeyen değer `null`; uydurma yok; super-resolution yok; video kaydı yok.
- Modeller ve 7 model hattı değişmez; yalnız konuma bağlı girdilerin koordinatı tam kare olur.
- Modele giden kare en çok **1280×720**.
- Donanım yakınlaştırması yalnız kaynak genişliği **< 1920** ise; ≥ 1920'de yazılım kırpması.
- İzleme: yüz kutusu pencerenin iç **%60**'ından çıkınca ~**0,5 sn**'de kayar; **2 sn** yüz yoksa tam kare.
- Büyük göz kesiti `reB`: göz başına **80×40** gri, 0-255 tamsayı; bakış testinde kalibrasyon + kontrol noktaları; derste etiketli anlar + **saniyede 1**.
- Uyarı: çözünürlük istenenden düşük ya da fps istenenin yarısından az; her fark "kameraMod" olayına.
- Sınırlar: ders isteği 8 MB (`DERS_VERI_MAX_BYTES`), bakış testi 160 MB (`KARE_MAX_BYTES`); aşılacaksa önce `reB` atılır, sayısı yazılır.
- Kayıt alanları: eski `y2`, `ku`, `p3` kırpma anlamında kalır; tam kare değerleri `y2T`, `kuT`, `p3T` (yalnız kırpma varken yazılır).
- Ajanlar tarayıcı/preview/smoke açmaz; doğrulama `node --check`, `node tests/X.test.mjs`, `python -m pytest -q tests`.
- Commit yok (kullanıcı isteyince). `data/` asla.
- Chrome dışı tarayıcıda yeni kısıtlar (pan/tilt/zoom, applyConstraints) hata vermeden yok sayılır.

## Review Focus

1. Gömülü bakış testi (derste `?gomulu`, aynı kamera) farklı mod isterse öğrencinin akışı yeniden yapılandırılır → gömülü modda üst sayfanın modu kullanılır, mod sırası kapalı (Task 6 testi: `KameraMod.sec` gömülü tercihle).
2. Kırpma kayarken bakış tahmini sıçraması → tam kare öznitelikleri pencere yerinden bağımsız (Task 3 testi).
3. Yüz kaybolup dönünce pencerenin tam kareden yüze geçişi geometrisi (Task 2 testi).
4. Masaüstü sarmalayıcısının seçtiği çözünürlüğün ezilmesi → `window.__dnKamera.cozunurluk` varsa tercih o (Task 1 testi).
5. Gönderim sınırını aşan parti → `reB` atılır, öznitelikler kalır (Task 5 testi).

---

### Task 1: `kamera_mod.js` — mod seçimi, açma, karşılaştırma, kilit

**Files:**
- Create: `static/kamera_mod.js`
- Test: `tests/kamera_mod.test.mjs`

**Interfaces:**
- Produces: `G.KameraMod = { adaylar, sec, karsilastir, siraSonraki, ac, kilitle, coz }`
  - `adaylar(cap) -> [{w,h,fps}]`: `cap.width.max × cap.height.max`, `1920×1080`, `1280×720` (kameranın aralığında olanlar, tekrarsız, büyükten küçüğe); `fps = min(60, cap.frameRate.max)` ya da `null`. `cap` boş/eksikse `[]`.
  - `sec(cap, { tercih = null, sira = null }) -> {w,h,fps}|null`: `tercih` (`{w,h,fps?}`) adaylarda varsa o (fps yoksa adayınki); yoksa `sira` sayısıysa `adaylar[sira % n]`; yoksa ilk aday.
  - `karsilastir(istenen, st) -> { uyari: bool, fark: object|null }`: `uyari = st.width < istenen.w || st.height < istenen.h || (istenen.fps && st.frameRate < istenen.fps / 2)`; `fark` farklı alanlar (`{w:[istenen,gelen], ...}`) ya da `null`.
  - `siraSonraki(depo, anahtar, n) -> number`: depo (`localStorage` benzeri) `anahtar`daki sayıyı okur, `(k+1) % n` yazar, eski `k`'yı döndürür (yoksa 0).
  - `async ac({ md = navigator.mediaDevices, tercih = null, sira = null, ptz = true }) -> { stream, istenen, gelen, cap, karsi }`: önce `{ width:{ideal:1280}, height:{ideal:720}, facingMode:"user", pan/tilt/zoom: true (ptz ise) }` ile açar; `cap` okur; `G.__dnKamera?.cozunurluk` varsa `tercih = {w,h}` (sarmalayıcı önceliği); `sec` ile mod; mod 1280×720 değilse `track.applyConstraints({ width:{ideal:w}, height:{ideal:h}, frameRate:{ideal:fps} })` (hata yutulur, kayda `karsi.hata`); `gelen = getSettings()`; `karsi = karsilastir`. `pan/tilt/zoom` ile açma `OverconstrainedError`/`TypeError` verirse ptz'siz yeniden dener.
  - `async kilitle(track) -> { kilitli: string[], olmayan: string[] }`: `focusMode/exposureMode/whiteBalanceMode` için yetenekte `"manual"` varsa o anki `focusDistance/exposureTime/colorTemperature` ile `applyConstraints({ advanced:[{...}] })`; olmayan ya da hata verenler `olmayan`.
  - `async coz(track) -> string[]`: aynı üç ayarı yetenekte `"continuous"` varsa ona döndürür.

- [ ] **Step 1: Test yaz** (`vm` ile yükle; sahte `md.getUserMedia` ve sahte track: `getCapabilities`, `getSettings`, `applyConstraints` kayıt tutar)

```js
const cap4k = { width: { min: 160, max: 3840 }, height: { min: 120, max: 2160 }, frameRate: { min: 1, max: 60 } };
assert.deepEqual(adaylar(cap4k).map((m) => `${m.w}x${m.h}@${m.fps}`), ["3840x2160@60", "1920x1080@60", "1280x720@60"]);
assert.deepEqual(adaylar({ width: { max: 1280 }, height: { max: 720 }, frameRate: { max: 30 } }).map((m) => m.w), [1280]);
assert.deepEqual(adaylar({}), []);
assert.equal(sec(cap4k, {}).w, 3840);
assert.equal(sec(cap4k, { tercih: { w: 1920, h: 1080 } }).w, 1920);
assert.equal(sec(cap4k, { tercih: { w: 999, h: 1 } }).w, 3840);       // aday değilse en yüksek
assert.equal(sec(cap4k, { sira: 4 }).w, 1920);                         // 4 % 3 = 1
assert.equal(karsilastir({ w: 3840, h: 2160, fps: 60 }, { width: 3840, height: 2160, frameRate: 30 }).uyari, false);  // OBSBOT 4K30
assert.equal(karsilastir({ w: 3840, h: 2160, fps: 60 }, { width: 3840, height: 2160, frameRate: 29 }).uyari, true);
assert.equal(karsilastir({ w: 3840, h: 2160, fps: 30 }, { width: 1280, height: 720, frameRate: 30 }).uyari, true);  // USB 2
assert.equal(karsilastir({ w: 1280, h: 720, fps: 30 }, { width: 1280, height: 720, frameRate: 30 }).fark, null);
// siraSonraki: 0,1,2,0
// ac: sahte md ile applyConstraints {width:{ideal:3840}...} çağrıldı; G.__dnKamera={cozunurluk:{w:1280,h:720}} iken applyConstraints çağrılmadı;
//     ptz'li açma TypeError atınca ptz'siz ikinci çağrı yapıldı
// kilitle: yetenekte exposureMode ["continuous","manual"] → kilitli ["exposureMode"], focusMode yok → olmayan ["focusMode","whiteBalanceMode"]
```

- [ ] **Step 2:** `node tests/kamera_mod.test.mjs` → FAIL (dosya yok)
- [ ] **Step 3:** `static/kamera_mod.js` yaz (IIFE, `G.KameraMod`).
- [ ] **Step 4:** `node --check static/kamera_mod.js && node tests/kamera_mod.test.mjs` → PASS
- [ ] **Step 5:** Commit yok (kullanıcı isteyince).

### Task 2: `kirpma.js` — pencere ve yüz izleme

**Files:**
- Create: `static/kirpma.js`
- Test: `tests/kirpma.test.mjs`

**Interfaces:**
- Produces: `G.Kirpma = { CIKTI: [1280, 720], IC: 0.6, KAY_SN: 0.5, KAYIP_SN: 2, pencere, tamKare, izle }`
  - `pencere(vw, vh, zoom, merkez) -> { x0, y0, cw, ch, ow, oh }`: `cw = round(vw/zoom)`, `ch = round(vh/zoom)`, merkez (0-1) etrafında kare içine sıkıştırılmış; `ow,oh` = `cw,ch` 1280×720'den büyükse en-boy korunarak 1280'e (yükseklik orantılı) küçültülmüş, değilse aynı.
  - `tamKare(vw, vh) -> pencere(vw, vh, 1, [0.5,0.5])`.
  - `izle(d, yuz, t, { vw, vh, zoom }) -> { d, pencere, kaydi: bool, tam: bool }`: `d = { merkez:[x,y], hedef, sonYuzT, tam }`; `yuz` tam karede 0-1 kutu `{x0,y0,x1,y1}` ya da `null`. Kurallar: yüz yok ve `t - sonYuzT ≥ KAYIP_SN` (ya da hiç yüz görülmedi) → `tam=true`, `pencere = tamKare`. Yüz var: `tam` ise merkez yüz merkezine atlar, `tam=false`, `kaydi=true`. Değilse yüz kutusu pencerenin merkezli %60'lık iç bölgesinden taşıyorsa `hedef = yüz merkezi`; merkez hedefe doğru `KAY_SN`'de tamamlanacak şekilde doğrusal ilerler (adım `dt/KAY_SN` oranında); merkez değiştiyse `kaydi=true` yalnız hareket başlarken (olay seli olmasın). `zoom ≤ 1.01` ve `vw ≤ 1280` → `pencere = null` (kırpma yok, bugünkü davranış).

- [ ] **Step 1: Test yaz**

```js
const P = pencere(3840, 2160, 3, [0.5, 0.5]);
assert.deepEqual([P.cw, P.ch, P.ow, P.oh, P.x0, P.y0], [1280, 720, 1280, 720, 1280, 720]);
const T = tamKare(3840, 2160); assert.deepEqual([T.x0, T.y0, T.cw, T.ch, T.ow, T.oh], [0, 0, 3840, 2160, 1280, 720]);
assert.equal(pencere(3840, 2160, 3, [0, 0]).x0, 0);                       // kenara sıkışır
const o = { vw: 3840, vh: 2160, zoom: 3 };
let r = izle(null, null, 0, o); assert.equal(r.tam, true);                // yüz hiç görülmedi → tam kare
r = izle(r.d, { x0: .1, y0: .1, x1: .2, y1: .3 }, .1, o); assert.equal(r.tam, false); assert.equal(r.kaydi, true);
assert.ok(Math.abs(r.d.merkez[0] - .15) < 1e-9);
let d = r.d; r = izle(d, { x0: .12, y0: .1, x1: .22, y1: .3 }, .2, o); assert.equal(r.kaydi, false);  // iç bölgede: kaymaz
r = izle(r.d, { x0: .30, y0: .1, x1: .40, y1: .3 }, .3, o); assert.equal(r.kaydi, true);              // taştı: kaymaya başlar
r = izle(r.d, { x0: .30, y0: .1, x1: .40, y1: .3 }, .55, o); assert.ok(r.d.merkez[0] > .15 && r.d.merkez[0] < .35);
r = izle(r.d, { x0: .30, y0: .1, x1: .40, y1: .3 }, .9, o); assert.ok(Math.abs(r.d.merkez[0] - .35) < 1e-6);
r = izle(r.d, null, 2.0, o); assert.equal(r.tam, false);                  // 1,1 sn yüzsüz: yerinde
r = izle(r.d, null, 3.0, o); assert.equal(r.tam, true);                   // 2 sn: tam kare
assert.equal(izle(null, { x0: .4, y0: .4, x1: .6, y1: .6 }, 0, { vw: 1280, vh: 720, zoom: 1 }).pencere, null);
```

- [ ] **Step 2:** `node tests/kirpma.test.mjs` → FAIL
- [ ] **Step 3:** `static/kirpma.js` yaz.
- [ ] **Step 4:** `node --check static/kirpma.js && node tests/kirpma.test.mjs` → PASS

### Task 3: Tam kare öznitelikleri (`gaze.js`, `kare_kayit.js`)

**Files:**
- Modify: `static/gaze.js` (yeni saf fonksiyonlar `gzKure` yanına; `_isleYuz` ~486-520)
- Modify: `static/kare_kayit.js` (başlık yorumu, `satir`)
- Test: `tests/tam_kare.test.mjs`

**Interfaces:**
- Produces (gaze.js, saf):
  - `gzTamKareLm(lm, kirp) -> lm'`: kırpma yoksa aynı dizi; varsa her nokta `x' = (x0 + x·cw)/vw`, `y' = (y0 + y·ch)/vh`, `z' = z·cw/vw`.
  - `GZ.MP_DIKEY_FOV = 63` (MediaPipe yüz geometrisinin varsaydığı dikey görüş, derece).
  - `gzPose3Kaydir(p3, kirp) -> p3'`: kırpma yoksa aynı; varsa (ölçek zaten `gaze.js:505`'te yapılıyor, ona dokunulmaz) pencere merkezinin tam karedeki açısal farkı eklenir: `f = (vh/2)/tan(FOV/2)` (piksel odak), `ax = atan(((x0+cw/2) - vw/2)/f)`, `ay = atan(((y0+ch/2) - vh/2)/f)` derece; `yaw += ax·işaret`, `pitch += ay·işaret`, `tx += dist·tan(ax)`, `ty += dist·tan(ay)` — işaretler `gzPose3`'teki eksen yönleriyle tutarlı seçilir ve test sabitler: merkezdeki yüze bakan, pencere sağa kaymış durumda tam kare açısı ile pencere açısı arasındaki fark pencere kayması kadar.
- `_isleYuz` sonrası `latest`: `pose3`, `yuz2d`, `kure` artık **tam kare** (modeller ve konum düzeltmesi bunu kullanır); kırpma varken eski değerler `pose3K`, `yuz2dK`, `kureK` olarak da tutulur. `yuz2d` tam kare pikselinde (`vw,vh` ile), `kure = gzKure(lmT, vw, vh)`.
- `KareKayit.satir`: `p3`, `y2`, `ku` **eski anlamda** (`pose3K ?? pose3` vb.); kırpma varsa ek `p3T`, `y2T`, `kuT` (tam kare). Başlık yorumu: `y2` "modele giden kare pikseli", yeni alanlar tanımlı.

- [ ] **Step 1: Test yaz** (`kayma.test.mjs` gibi `gaze.js`'ten dilimle: `GZ`, `gzKure`, `gzTamKareLm`, `gzPose3Kaydir`; `kare_kayit.js` vm ile)

```js
// sahte 478 nokta: yüz tam karede [0.40..0.60]; aynı yüz iki farklı pencerede görülür
const tam = sahteLm(0.40, 0.60);
const k1 = { x0: 1280, y0: 720, cw: 1280, ch: 720, vw: 3840, vh: 2160 }, k2 = { ...k1, x0: 1400, y0: 700 };
const a = gzTamKareLm(pencereyeKoy(tam, k1), k1), b = gzTamKareLm(pencereyeKoy(tam, k2), k2);
assert.ok(maxFark(a, b) < 1e-9);
const ka = gzKure(a, 3840, 2160), kb = gzKure(b, 3840, 2160);
assert.ok(maxFark(ka, kb) < 1e-6);                                      // ex, ey, olcek pencereden bağımsız
assert.strictEqual(gzTamKareLm(tam, null), tam);
const p = { yaw: 0, pitch: 0, roll: 0, dist: 60, tx: 0, ty: 0, tz: -60 };
assert.deepEqual(gzPose3Kaydir(p, null), p);
const m = gzPose3Kaydir(p, { x0: 1280, y0: 720, cw: 1280, ch: 720, vw: 3840, vh: 2160 });
assert.ok(Math.abs(m.yaw) < 1e-9 && Math.abs(m.tx) < 1e-9);             // ortadaki pencere: değişmez
const s = gzPose3Kaydir(p, { x0: 2560, y0: 720, cw: 1280, ch: 720, vw: 3840, vh: 2160 });
assert.ok(Math.abs(s.tx) > 0 && Math.sign(s.tx) === Math.sign(Math.tan(1)) );  // sağdaki pencere: tx > 0 (gzPose3 ekseni: sağ +)
// KareKayit.satir: kırpmasız latest → p3T/y2T/kuT yok; kırpmalı latest (pose3K, pose3 farklı) → p3 = pose3K, p3T = pose3
```

- [ ] **Step 2:** `node tests/tam_kare.test.mjs` → FAIL
- [ ] **Step 3:** `gaze.js`'e fonksiyonlar + `_isleYuz` değişikliği; `kare_kayit.js` güncellemesi. `gzPose3` eksen yönlerini oku, `tx` işaretini ona göre sabitle (test bunu doğrular; tutmazsa testteki işaret yorumu değil kod düzeltilir ve ledger'a ruling yazılır).
- [ ] **Step 4:** `node --check static/gaze.js static/kare_kayit.js && node tests/tam_kare.test.mjs` ve tüm `tests/*.test.mjs` → PASS

### Task 4: `gaze.js` kırpma entegrasyonu ve kamera kimliği

**Files:**
- Modify: `static/gaze.js` (`_kaynak`, `setZoom`, `_isleYuz` sonunda izleme, `save`, `restore`, rapor kurulumu)
- Test: `tests/tam_kare.test.mjs` (ek) ya da `tests/kamera_kimlik.test.mjs`

**Interfaces:**
- Consumes: `Kirpma.pencere/tamKare/izle` (Task 2), `gzTamKareLm` (Task 3).
- Produces:
  - `gaze.izleAcik` (bool, varsayılan `true`), `gaze.kirpDondur` (bool; `true` iken `izle` çağrılmaz), `gaze.onKirpKay = (pencere, neden) => {}` (neden `"kay" | "tam" | "yuz"`).
  - `_kaynak()`: `Kirpma` varsa ve (zoom > 1.01 ya da `vw > 1280`) pencere `Kirpma` ile (izleme durumu `this._kirpD`), tuval `ow×oh`, `drawImage(v, x0,y0,cw,ch, 0,0,ow,oh)`; `this.kirp = { x0, y0, cw, ch, vw, vh }` (biçim aynı; `w,h` zaten `lmK`'ye `ow,oh` olarak gider). `zoom` öznitelik ölçeği için `vw/cw` kullanılır (`gaze.js:505`'teki çarpan `u.zoom` yerine kırpmadan hesaplanan `vw/cw`).
  - Yüz kutusu izleme girdisi: `this.face.box` (zaten tam karede 0-1).
  - `gzKameraUyar(report, etiket, cam) -> string|null` (saf): `report.kamera !== cam` → çözünürlük nedeni; `report.kameraEtiket && etiket && report.kameraEtiket !== etiket` → kamera adı nedeni; yoksa `null`. `restore` bunu kullanır.
  - Rapor: `report.kameraEtiket = track.label || null`, `report.kameraMod = { w, h, fps }` (rapor nerede kuruluyorsa `kamera:` alanının yanına).
  - `save()` ayrıca `localStorage["dn_kamera_mod"] = JSON({ etiket, w, h, fps })` yazar (hata yutulur).

- [ ] **Step 1: Test:** `gzKameraUyar({ kamera: "3840x2160", kameraEtiket: "Dell" }, "Dell", "3840x2160") === null`; etiket "OBSBOT" → metin içerir "kamera"; `kamera: "1280x720"` → metin içerir "1280x720"; eski rapor (`kameraEtiket` yok) + aynı çözünürlük → `null`.
- [ ] **Step 2:** FAIL gör.
- [ ] **Step 3:** Uygula.
- [ ] **Step 4:** `node --check static/gaze.js` + tüm JS testleri → PASS

### Task 5: Büyük göz kesiti `reB` ve gönderim sınırları

**Files:**
- Modify: `static/re_yama.js` (yeni `reBuyukKesit(src, p, w = 80, h = 40) -> Uint8Array|null`, `reyHazirla`'nın göz kutusu kuralıyla, 2 göz art arda, gri 0-255)
- Modify: `static/gaze.js` (`this.reBIste = null` işlevi; `_isleYuz`'da `this.reBIste?.()` doğruysa ve kırpma değilse `latest.reB`)
- Modify: `static/kare_kayit.js` (`satir`: `l.reB` varsa `r.reB = Array.from(l.reB)`; yeni `reBAt(satirlar) -> number` reB'li satırlardan alanı siler, sayıyı döndürür)
- Modify: `static/student.js` (parti gövdesi > 7 000 000 bayt ise `KareKayit.reBAt` uygula, `reBAtilan` sayacı partinin başlığına), `static/bakis_test.html` (`kareGonder`: gövde > 150 000 000 ise `reBAt`, yeniden `stringify`, `tlog` ile sayı; `kareBaslik()`'a `reBAtilan`)
- Test: `tests/kare_kayit_reb.test.mjs`

**Interfaces:**
- Produces: `KareKayit.reBAt`, `gaze.reBIste` (sayfalar Task 6'da bağlar), satır alanı `reB` (uzunluk 6400).

- [ ] **Step 1: Test:** `satir({ ...yuzlu, reB: new Uint8Array(6400).fill(7) }, ...)` → `r.reB.length === 6400 && r.reB[0] === 7`; `reB` yoksa alan yok; `reBAt([{reB:[1]},{},{reB:[2]}]) === 2` ve satırlarda `reB` kalmaz, diğer alanlar kalır.
- [ ] **Step 2:** FAIL gör. **Step 3:** Uygula (`reBuyukKesit` tuval kullanır; `node --check` ile doğrulanır). **Step 4:** `node --check static/re_yama.js static/kare_kayit.js static/gaze.js static/student.js` + test → PASS. `bakis_test.html` için betik bloğu sözdizimi: mevcut testler + elle okuma.

### Task 6: Sayfa entegrasyonu (`student.js`, `student.html`, `bakis_test.html`)

**Files:**
- Modify: `static/student.html`, `static/bakis_test.html` (betik etiketleri: `kamera_mod.js`, `kirpma.js`, `gaze.js`'ten önce)
- Modify: `static/student.js` (~50 kamera açılışı; kilit; `reBIste`; `onKirpKay`)
- Modify: `static/bakis_test.html` (~429 `start()`; ~2240 ayar adımı donanım zoom kuralı; kalibrasyon başı/sonu kilit ve `kirpDondur`; mod sırası kutusu; `reBIste`; gömülü mod)

**Interfaces:**
- Consumes: Task 1, 2, 4, 5 arayüzleri.
- Kurallar (spec'ten):
  - **student.js:** `tercih = JSON(localStorage.dn_kamera_mod)` (etiket şimdiki kamerayla aynıysa; aynılık açıldıktan sonra `track.label` ile denetlenir, değilse tercih yok sayılır ve mod yeniden seçilir) → `KameraMod.ac({ tercih })`. `karsi.uyari` ise `#vbadge`/toast: "Kamera istenen modda açılmadı: {gelen} ({istenen} istendi). USB 3 portunu deneyin." `OlayGunlugu.ekle("kameraMod", { istenen, gelen, fark, uyari })` her zaman.
  - **Kilit (ders):** `bakisHazir()` ve yüz var iken 5 sn kesintisiz geçince bir kez `KameraMod.kilitle(track)` → `OlayGunlugu.ekle("kameraKilit", sonuc)`; `kalCerceve` açılınca `coz`, kapanınca 5 sn kuralıyla yeniden. `?kilit=0` kapatır.
  - **reBIste (ders):** `olcumSuruyor || tıklama penceresi açık || (t - sonReB ≥ 1 sn)`; tıklama penceresi için mevcut tıklama kayıt bayrağını kullan (yoksa yalnız ilk ikisi; ruling yaz).
  - **onKirpKay (ders):** `OlayGunlugu.ekle("kirpKay", { neden, x0, y0, cw, ch })`.
  - **bakis_test start():** `GOMULU` ise `tercih` üst sayfanın kamerası (`?kmod=WxH@fps` ders sayfası `kalCerceve` URL'sine ekler), `sira = null`. Değilse `localStorage.dn_modsira === "1"` ise `sira = KameraMod.siraSonraki(localStorage, "dn_modsira_i:" + etiket, n)`. `GLK.kamera` += `{ istenen: "WxH@fps", mod, sira, karsi, etiket }`.
  - **Mod sırası kutusu:** kamera ayar kartında (gömülü değilken) "Mod sırası (test): her oturumda kameranın sıradaki modu" onay kutusu → `localStorage.dn_modsira`; bir sonraki oturumda geçerli (kartta bu yazar).
  - **Donanım zoom:** `donanim = !!cap.zoom && video.videoWidth < 1920`.
  - **Kalibrasyon:** rehberli kalibrasyon ve kontrol noktaları süresince `gaze.kirpDondur = true`; kalibrasyon başında `KameraMod.coz`, bitince (`guideStop` sonrası model kurulunca) `kilitle` (`?kilit=0` kapatır), sonuç `tlog` + olay. `reBIste = () => !!guide || kontrolSuruyor` (mevcut kontrol bayrağının adı kodda bulunur).
- [ ] **Step 1:** Uygula. **Step 2:** `node --check static/student.js` ve tüm JS testleri + `python -m pytest -q tests` → PASS. `bakis_test.html` satır içi betikleri için: değişen bloklar elle gözden geçirilir (tarayıcı açılmaz).

### Task 7: Ölçüm sayfası `kamera_olcum.html`

**Files:**
- Create: `static/kamera_olcum.html` (+ satır içi betik)

**Interfaces:**
- Consumes: `KameraMod.ac` (Task 1), `FaceLandmarker` yüklemesi bakış testindekiyle aynı yoldan (gaze.js `startGaze`/sınıfı nasıl kuruyorsa).
- Davranış: önizleme; 10 Hz satır `{ t, pan, tilt, zoom, faceFraming, yuz: {x0,y0,x1,y1}|null, w, h }`; "Başlat/Durdur", "JSON indir" (`kamera_olcum_<tarih>.json`). Sunucuya gönderim yok (ruling: indirme yeterli, sunucu değişmez). Üstte yönerge: "Kameranın kendi takibini açın, sağa-sola ve öne-arkaya hareket edin."
- [ ] **Step 1:** Yaz. **Step 2:** Satır içi betiği geçici dosyaya çıkarıp `node --check`; JS testleri → PASS.

## Son

- Bütün dal için bağımsız inceleme (en yetenekli model; tarayıcı açmaz).
- Kullanıcıya deneme listesi (spec'in son bölümü).
