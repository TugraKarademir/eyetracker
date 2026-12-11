// Kare kare kayıt satırı: bakış testi (bakis_test.html kareKaydet) ve ders (student.js) aynı biçimi kullanır.
// Ortak model eğitimi için (kullanıcı kararı 25.11.2026): her MediaPipe karesinin öznitelikleri, zamanı ve görüntü kalitesi.
// Satır anahtarları (yoksa null; uydurma yok):
//  kt = kare zamanı sn (performance saati), ep = aynı an epoch ms, ct = kameranın yakaladığı an epoch ms (rVFC captureTime),
//  pf = kameranın gösterilen kare sayacı (ardışık farkı > 1 → arada kare düştü), q = görüntü kalitesi
//  [yüz parlaklık, kontrast, sol-sağ farkı, netlik, aşırı %, az %, göz şeridi parlaklık, göz şeridi aşırı %],
//  b = kırpma, ac = göz açıklığı, raw = ham vektör, p3 = [yaw,pitch,roll,dist,tx,ty,tz], bs = blendshape (bsAd sırası),
//  ir = iris mm [sağ, sol], y2 = [burun x, y, göz köşesi arası] modele giden karenin pikseli (kırpma varsa kırpmanın),
//  wg = WebGazer göz yaması, ku = göz küresi [4 açı, göz x, göz y, ölçek] (modele giden karede),
//  p3T / y2T / kuT = aynı değerlerin tam kamera karesindeki karşılığı (yalnız kırpma varken; 08.12.2026, yüzü izleyen kırpma:
//  bakış modelleri ve konum düzeltmesi bu tam kare değerlerini kullanır),
//  re = göz kesiti (yalnız hesaplandıysa), reB = büyük göz kesiti (2 × 80×40 gri 0-255, eğitim için; yalnız istendiği karelerde; reBmt = alındığı video karesinin medya zamanı),
//  reN = normalize göz kesiti (2 × 60×36 gri 0-255; göz köşeleri yatay ve köşe arası sabit ölçekte; reB ile aynı karelerde), reNp = [cx, cy, köşe arası px, açı rad] × 2 (10.12),
//  kptz = kameranın bildirdiği { pan, tilt, zoom, ff } (yalnız bildirilenler; kamera hiçbirini bildirmiyorsa alan yok),
//  yok = 1 → bu karede yüz bulunamadı (öznitelik yok),
//  lm = MediaPipe yüz noktaları düz dizi [x0,y0,z0, x1,y1,z1, ...] (478 nokta; x,y modele giden karede 0-1, z MediaPipe göreli derinlik),
//  lmK = o karenin boyutu [w, h] ya da kırpma/yakınlaştırma varsa [w, h, x0, y0, cw, ch, vw, vh] (tam video karesine çevirmek için:
//  X = (x0 + x·cw) / vw); ortak modelde sonradan yeni öznitelik hesaplanabilsin diye (kullanıcı kararı 02.12.2026)
(function (G) {
  const yuv = (v, d) => (v == null || !Number.isFinite(v) ? null : +v.toFixed(d));
  const dizi = (a, d) => (Array.isArray(a) || ArrayBuffer.isView(a) ? Array.from(a, (v) => yuv(v, d)) : null);
  const P3 = ["yaw", "pitch", "roll", "dist", "tx", "ty", "tz"];
  // l: gaze.latest ya da yüzsüz kare { t, ep, vm, yok: true }; bsAd: blendshape adlarının sırası; ek: satırın başına konacak alanlar
  // secenek.re: göz kesiti eklensin mi (büyük: kare başına ~1600 sayı)
  function satir(l, bsAd, ek = {}, secenek = {}) {
    const r = { ...ek, kt: yuv(l.t, 4), ep: l.ep ?? null, ct: l.vm?.ct ?? null, pf: l.vm?.pf ?? null, q: dizi(l.q, 1) };
    if (l.kptz) r.kptz = { ...l.kptz };   // kameranın bildirdiği pan/tilt/zoom/ff (09.12); bildirmeyen kamerada alan yok
    if (l.yok) { r.yok = 1; return r; }
    // Kırpma varken latest.pose3/yuz2d/kure tam karede; eski anlam (modele giden kare) pose3K/yuz2dK/kureK'da.
    // Eski alanlar eski anlamıyla yazılır, tam kare değerleri p3T/y2T/kuT olarak eklenir (yalnız kırpma varken).
    const p3v = (p) => (p ? P3.map((k) => yuv(p[k], 3)) : null), y2v = (y) => (y ? [yuv(y.nx, 1), yuv(y.ny, 1), yuv(y.size, 1)] : null);
    const kirpli = !!(l.pose3K || l.yuz2dK || l.kureK);
    Object.assign(r, { b: l.blink ? 1 : 0, ac: yuv(l.open, 4), raw: dizi(l.raw, 5),
      p3: p3v(kirpli ? l.pose3K : l.pose3),
      bs: l.bs && bsAd ? bsAd.map((k) => yuv(l.bs[k], 4)) : null,
      ir: l.irisMm ? [dizi(l.irisMm.sag, 3), dizi(l.irisMm.sol, 3)] : null,
      y2: y2v(kirpli ? l.yuz2dK : l.yuz2d),
      wg: dizi(l.wgp, 1), ku: dizi(kirpli ? l.kureK : l.kure, 4) });
    if (kirpli) Object.assign(r, { p3T: p3v(l.pose3), y2T: y2v(l.yuz2d), kuT: dizi(l.kure, 4) });
    if (secenek.re !== false) r.re = dizi(l.re, 3);
    // Büyük göz kesiti (eğitim; 08.12): 2 göz × 80×40 gri 0-255, kaynağın yerel pikselinden; yalnız etiketli anlarda ve derste saniyede 1
    if (secenek.reB !== false && l.reB) { r.reB = Array.from(l.reB); if (l.reBmt !== undefined) r.reBmt = l.reBmt; }
    // Normalize göz kesiti (10.12): reN = 2 × 60×36 gri 0-255 (döndürülmüş + ölçeklenmiş), reNp = [cx, cy, köşe arası px, açı rad] × 2
    if (secenek.reB !== false && l.reN?.g) { r.reN = Array.from(l.reN.g); r.reNp = l.reN.p; }
    if (secenek.lm !== false) {
      const L = l.lm;
      r.lm = L && L.length >= 478 ? L.flatMap((q) => [yuv(q.x, 4), yuv(q.y, 4), yuv(q.z, 4)]) : null;
      r.lmK = r.lm ? dizi(l.lmK, 1) : null;
    }
    return r;
  }
  // Kare akışı kalite sayacı (satırlardan): kare sayısı, yüzsüz kare, kareler arası süre (ort/sapma/en çok, ms; ep'den),
  // işlenmeden geçen kamera karesi (pf sayacındaki atlamaların toplamı). al(sifirla): özet; veri yoksa null alanlar.
  function kaliteSayaci() {
    let n = 0, yok = 0, sonEp = null, sonPf = null, dn = 0, ort = 0, m2 = 0, enCok = null, atlanan = 0, pfN = 0, ilk = null;
    return {
      ekle(r) {
        n++; if (r.yok) yok++;
        if (Number.isFinite(r.ep)) {
          if (ilk == null) ilk = r.ep;
          if (sonEp != null && r.ep > sonEp) { const d = r.ep - sonEp; dn++; const e = d - ort; ort += e / dn; m2 += e * (d - ort); if (enCok == null || d > enCok) enCok = d; }
          sonEp = r.ep;
        }
        if (Number.isFinite(r.pf)) { if (sonPf != null && r.pf > sonPf) { atlanan += r.pf - sonPf - 1; pfN++; } sonPf = r.pf; }
      },
      al(sifirla = false) {
        const o = { kare: n, yuzsuz: yok, yuzsuzYuzde: n ? Math.round(1000 * yok / n) / 10 : null,
                    sureSn: ilk != null && sonEp != null ? Math.round((sonEp - ilk) / 100) / 10 : null,
                    araOrtMs: dn ? Math.round(ort * 10) / 10 : null, araSapmaMs: dn > 1 ? Math.round(Math.sqrt(m2 / (dn - 1)) * 10) / 10 : null,
                    araEnCokMs: enCok, kameraAtlanan: pfN ? atlanan : null };
        if (sifirla) { n = yok = dn = ort = m2 = atlanan = pfN = 0; enCok = null; ilk = sonEp; }
        return o;
      },
    };
  }
  // Gönderim sınırı: önce büyük göz kesiti atılır (öznitelikler, yüz noktaları ve etiketler asla). idx verilirse yalnız o sıradaki
  // reB'li satırlardan atılır. Atılan satır sayısı döner.
  function reBAt(satirlar, idx = null) {
    const R = (satirlar || []).filter((s) => s && "reB" in s), sec = idx ? idx.map((i) => R[i]) : R;
    for (const s of sec) { delete s.reB; delete s.reBmt; delete s.reN; delete s.reNp; }
    return sec.length;
  }
  // govdeYap() gövdeyi (metin) kurar; sinir baytı aşarsa reB sığacak kadar, kayda eşit aralıkla yayılarak seyreltilir (inceleme I3:
  // hepsi değil). Tahmin reB başına ortalama bayttan; yine aşarsa kalan reB'lerin hepsi atılır.
  function reBSigdir(govdeYap, sinir, satirlar) {
    let govde = govdeYap(), atilan = 0;
    if (govde.length <= sinir) return { govde, atilan };
    const R = (satirlar || []).filter((s) => s && "reB" in s);
    if (R.length) {
      const bas = JSON.stringify(R.map((s) => ({ reB: s.reB, reBmt: s.reBmt, reN: s.reN, reNp: s.reNp }))).length / R.length;
      const k = Math.min(R.length, Math.ceil((govde.length - sinir) / Math.max(1, bas) * 1.05));
      if (k < R.length) {
        const idx = Array.from({ length: k }, (_, j) => Math.floor((j + 0.5) * R.length / k));
        atilan = reBAt(satirlar, idx); govde = govdeYap();
      }
      if (govde.length > sinir) { atilan += reBAt(satirlar); govde = govdeYap(); }
    }
    return { govde, atilan };
  }
  G.KareKayit = { satir, yuv, dizi, kaliteSayaci, reBAt, reBSigdir };
})(globalThis);
