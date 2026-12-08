# Konum değişince bakış düzeltmesi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ders sayfasında öğrencinin konumu değişince beklemeden 1 nokta, hata büyükse 5 nokta ile bakış tahminini düzeltmek.

**Architecture:** Saf algılama ve ölçek uydurma `static/konum_duzelt.js`'te (node testli). `gaze.js` seçilen model tahminine kaymadan önce ölçek (a·p + b) uygular. `student.js` 1 sn'de bir pozu izler, tetiklenince mevcut `BakisOlcum.kontrol` ile ölçer, kayma/ölçeği günceller, olay ve ölçüm yazar.

**Tech Stack:** Düz tarayıcı JS (IIFE, `globalThis`), node `vm` testleri.

**Spec:** `docs/superpowers/specs/2026-12-08-konum-degisince-bakis-duzeltme-design.md`

## Global Constraints

- Eşikler: |Δdist| ≥ 8 cm veya |Δyaw| ≥ 10° veya |Δpitch| ≥ 8°, kesintisiz 3 sn; tetiklemeler arası ≥ 20 sn; 5 nokta eşiği 150 px (seçilen modelin düzeltmesiz `secim.dogruluk`).
- Ölçek: her eksende a 0,6–1,6'ya kırpılır; en az 4 geçerli nokta (her biri `secim.n` ≥ 5) yoksa `null`.
- Model eğitilmez; seçim kuralı değişmez; ana modele düşülmüşse (`gaze.secim` yok) kayma/ölçek uygulanmaz, ölçüm yine yazılır.
- Yalan veri yok: kayıtta yalnız ölçülen değerler; eksik değer `null`.
- Commit yok: kullanıcı önce dener, commit'i o ister. Ajanlar tarayıcı açmaz.

## Review Focus

- Poz anlık `null` (yüz kaybı): sayaç sıfırlanır, tetiklemez, hata vermez.
- Ölçüm/kalibrasyon sürerken, `paused`, `document.hidden`: izleme tetiklemez; dakikalık noktayla aynı anda iki ölçüm başlamaz (`olcumSuruyor`).
- 5 noktada yüz kaybı: < 4 geçerli nokta → ölçek uygulanmaz, neden kaydedilir.
- `gaze.secimBirak` / yeni kalibrasyon: ölçek de sıfırlanır.
- Ölçek sonrası dakikalık nokta: kayma hatası ölçekli tahminden hesaplanır (yoksa ölçek iki kez sayılır).

---

### Task 1: Saf algılama ve ölçek uydurma

**Files:**
- Create: `static/konum_duzelt.js`
- Test: `tests/konum_duzelt.test.mjs`

**Interfaces:**
- Produces: `globalThis.KonumDuzelt = { ESIK, izle, olcekUydur }`
  - `ESIK = { DIST: 8, YAW: 10, PITCH: 8, SURE_MS: 3000, ARA_MS: 20000, BES_PX: 150, A_MIN: 0.6, A_MAX: 1.6, MIN_NOKTA: 4, MIN_KARE: 5 }`
  - `izle(d, poz, t) -> { d, tetik }`: `d = { ref, asimT, sonT }` (ilk çağrıda `null` olabilir); `poz = { yaw, pitch, dist }` ya da `null`; `t` ms. `tetik` `null` ya da `{ fark: { dist, yaw, pitch }, ref, poz }`. Ref yoksa poz ref olur. Eşik aşımı `SURE_MS` boyunca sürer ve `t − sonT ≥ ARA_MS` (sonT null ise geçer) ise tetikler; tetiklemede `sonT = t`, `ref = poz`, `asimT = null`. Poz null ya da aşım yoksa `asimT = null`.
  - `olcekUydur(L) -> { ax, bx, ay, by, n } | null`: `L` = `[{ hedef: [x, y], ort: [x, y], n }]`; `n < MIN_KARE` olanlar atılır; kalan < `MIN_NOKTA` ya da bir eksende tahmin varyansı 0 ise `null`. Her eksen en küçük kareler `hedef = a·ort + b`; a kırpılırsa b = ort(hedef) − a·ort(ort) ile yeniden hesaplanır. Değerler 3 ondalık (a), tam sayı (b).

- [ ] **Step 1: Failing test** `tests/konum_duzelt.test.mjs` (veri_durum.test.mjs gibi vm ile yükler):
  - ilk çağrı `izle(null, {yaw:0,pitch:0,dist:60}, 0)` → `tetik === null`, `d.ref.dist === 60`
  - dist 70 ile t=1000 → null; t=3500 → null (2,5 sn); t=4100 → tetik, `tetik.fark.dist === 10`
  - tetikten sonra dist 80, t=5000…9000 sürekli → null (ARA_MS dolmadı); t=24200 → tetik
  - poz `null` araya girince sayaç sıfırlanır: aşım t=0, null t=1500, aşım t=2000, t=4000 → null
  - yaw +11 tek başına tetikler; pitch +7 tetiklemez
  - `olcekUydur` 5 nokta, hedef = 1.2·ort + 30 (x), 0.9·ort − 20 (y) → `ax 1.2, bx 30, ay 0.9, by -20, n 5`
  - a = 2.0 verisi → `ax === 1.6`; 3 geçerli nokta → `null`; `n: 3` olan nokta sayılmaz
- [ ] **Step 2:** `node tests/konum_duzelt.test.mjs` → FAIL (dosya yok)
- [ ] **Step 3:** `static/konum_duzelt.js`'i yukarıdaki imzalarla yaz.
- [ ] **Step 4:** `node tests/konum_duzelt.test.mjs` → `konum_duzelt: tamam`

### Task 2: gaze.js ve bakis_olcum.js'te ölçek

**Files:**
- Modify: `static/gaze.js` (alan kurulumları ~290, ~713, `secimBirak` ~732; tahmin ~564; `kaymaBilgi` ~738)
- Modify: `static/bakis_olcum.js:86-91` (`gosterilen`)
- Test: `tests/kayma.test.mjs` (gzOlcekUygula eklenir)

**Interfaces:**
- Consumes: Task 1 `olcekUydur` çıktısı biçimi.
- Produces:
  - saf `gzOlcekUygula(olcek, p) -> [x, y]` (`olcek` null → p aynen); `gzKaymaBos` yakınına, `function gzSecimOz`'dan önce (test dilimi bu sırayı kullanır).
  - `GazeEngine`: `this.olcek` (null), `olcekAyarla(o)` (yalnız `this.secim` varken; değilse null kalır), `olcekSifirla()`, `olcekli(p)` = `gzOlcekUygula(this.olcek, p)`. `kaymaBilgi()` → `{ x, y, n, olcek }` (`olcek` null ya da `{ax,bx,ay,by}`).
  - Tahminde: `if (secimOk) { [px, py] = this.olcekli([px, py]); if (this.kayma.n) … }`. `hist.p` düzeltmesiz kalır.
  - `this.olcek = null` her `this.kayma = gzKaymaBos()` atamasının yanında (kurulum, kalibrasyon yükleme, secimBirak).
  - bakis_olcum `noktaOlc`: `gos.push` ölçekli+kaymalı (`g.olcekli ? g.olcekli(h.p) : h.p` + kay).

- [ ] **Step 1:** kayma.test.mjs dilimine `gzOlcekUygula` ekle; assert: `(null,[10,20]) → [10,20]`; `({ax:2,bx:5,ay:0.5,by:-10},[10,20]) → [25,0]`.
- [ ] **Step 2:** `node tests/kayma.test.mjs` → FAIL
- [ ] **Step 3:** gaze.js ve bakis_olcum.js değişiklikleri.
- [ ] **Step 4:** `node tests/kayma.test.mjs` ve `node tests/bakis_olcum.test.mjs` → geçer

### Task 3: student.js bağlantısı

**Files:**
- Modify: `static/student.html` (`/konum_duzelt.js`, `/bakis_olcum.js`'ten sonra)
- Modify: `static/student.js` (ders içi kontrol bloğu ~407-449)

**Interfaces:**
- Consumes: Task 1 `KonumDuzelt`, Task 2 `gaze.olcekli/olcekAyarla/olcekSifirla/kaymaSifirla/kaymaNoktadan`, `BO.kontrol`, `BO.O.NOKTA/SON`, `window.OlayGunlugu.ekle`, `olcumGonder`, `gzKontrolKarar`.
- Produces: davranış.

- [ ] **Step 1:** Dakikalık noktada kayma hatası ölçekli ortalamadan: `const so = gaze.olcekli(sec.ort); gaze.kaymaNoktadan(m.hedef[0] - so[0], m.hedef[1] - so[1])`.
- [ ] **Step 2:** `let konumD = null;` ve 1 sn'lik `setInterval`: dakikalık noktanın koşullarıyla aynı koruma (`!window.KonumDuzelt || !OLCUM_DK || olcumSuruyor || bitiyor || !bakisHazir() || kalCerceve || paused || document.hidden` → `konumD.asimT = null`, return). `gaze.latest?.pose3` → `{yaw,pitch,dist}`; `izle`; tetik varsa `konumDuzelt(tetik)`.
- [ ] **Step 3:** `async function konumDuzelt(tetik)`: `olcumSuruyor = true`; try:
  1. `OlayGunlugu.ekle("konum", { fark, ref, poz })`; `gaze.kaymaSifirla(); gaze.olcekSifirla()`.
  2. `L1 = await BO.kontrol(gaze, [[0.5, 0.5]], "konum_1", () => "📐 Konumunuz değişti: bu noktaya bakın")`; m = L1[0]; güvenlik ağı ve kayma dakikalık noktadakiyle aynı (`gzKontrolKarar`, `secimBirak`, `kaymaNoktadan` ölçekli); `m.konum = { fark, ref, poz }`.
  3. `gaze.secim` var ve `m.secim?.dogruluk > ESIK.BES_PX` ise `L5 = await BO.kontrol(gaze, BO.O.SON, "konum_5", (i, n) => `📐 Konum düzeltmesi ${i + 1}/${n}: noktaya bakın`)`; `o = olcekUydur(L5.filter(x => x.secim?.ort).map(x => ({ hedef: x.hedef, ort: x.secim.ort, n: x.secim.n })))`; o varsa `gaze.kaymaSifirla(); gaze.olcekAyarla(o)`; son satıra `olcek: o, olcekNeden: o ? null : "yetersiz nokta"`.
  4. `olcumGonder([...L1, ...(L5 || [])])`; `OlayGunlugu.ekle("konumSonuc", { once: m.secim?.dogruluk ?? null, bes: !!L5, olcek: o ?? null })`.
  finally: `olcumSuruyor = false; olcumSonraki = Date.now() + OLCUM_DK * 60000; konumD.ref = gaze.latest?.pose3 ? {...} : konumD.ref` (yeni konum referans).
- [ ] **Step 4:** Bütün testler: `for f in tests/*.test.mjs; do node "$f"; done` ve `python -m pytest tests -q` → geçer. `node -e "new Function(fs.readFileSync('static/student.js','utf8'))"` sözdizimi tamam.
