// Ekran tonu ve ışık (09.12.2026, kullanıcı kararı). Kalibrasyon koyu ekranda yapılıyor, ders beyaz ekranda izleniyor; yüze
// vuran ışık değişiyor. (1) Koyu kalibrasyon bitince aynı ölçüm beyaz (ders tonu) ekranda tekrarlanır: noktaOzet iki tonun
// hatasını karşılaştırır. (2) Derste görüntü parlaklığı (kalite q[0]) referansın belirgin altına inip orada kalırsa öğrenci uyarılır.
// Saf kısımlar node testinde sınanır (tests/ton_isik.test.mjs).
(function (G) {
  function medyan(a) {
    const s = (a || []).filter(Number.isFinite).sort((x, y) => x - y);
    if (!s.length) return null;
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  // N: [{ tur, hedef: [x, y], tahmin: { yontem: [[x, y], ...] } }]. Her noktada yöntemin tahminlerinin medyan noktası ile hedef
  // arası uzaklık; yöntem başına bu uzaklıkların medyanı (px, tam sayı). Döner: { yontem: { n, medyan } }
  function noktaOzet(N, tur) {
    const H = {};
    for (const p of N || []) {
      if (tur && p.tur !== tur) continue;
      for (const [k, T] of Object.entries(p.tahmin || {})) {
        if (!T?.length) continue;
        const mx = medyan(T.map((q) => q[0])), my = medyan(T.map((q) => q[1]));
        if (mx == null || my == null) continue;
        (H[k] ||= []).push(Math.hypot(mx - p.hedef[0], my - p.hedef[1]));
      }
    }
    const o = {};
    for (const [k, e] of Object.entries(H)) o[k] = { n: e.length, medyan: Math.round(medyan(e)) };
    return o;
  }

  // Koyu-beyaz karşılaştırma (09.12): her yöntemin koyu ekrandaki ve beyaz ekrandaki kontrol hatası (aynı 5 nokta, yalnız bakış)
  // yan yana. fark = beyaz - koyu (eksi: beyazda daha iyi). n = [koyu nokta, beyaz nokta]. Döner: { yontem: { koyu, beyaz, fark, n } }
  function karsilastirma(N) {
    const K = noktaOzet(N, "koyu_kontrol"), B = noktaOzet(N, "beyaz_kontrol"), o = {};
    for (const k of new Set([...Object.keys(K), ...Object.keys(B)])) {
      const a = K[k]?.medyan ?? null, b = B[k]?.medyan ?? null;
      o[k] = { koyu: a, beyaz: b, fark: a != null && b != null ? b - a : null, n: [K[k]?.n ?? 0, B[k]?.n ?? 0] };
    }
    return o;
  }

  // 2. sürüm (09.12, kullanıcı kararı): beyaz bölüm mevcut modelin üstünden tıklamayla düzeltir. C: tıklamalar
  // [{ dogrulama, v: { yontem: { err } } }]; err tıklama öğretilmeden önceki hatadır. Yöntem başına medyan. Döner: { yontem: { n, medyan } }
  function tiklamaOzet(C, dogrula) {
    const H = {};
    for (const c of C || []) if (c.dogrulama === dogrula) for (const [k, r] of Object.entries(c.v || {})) if (Number.isFinite(r?.err)) (H[k] ||= []).push(r.err);
    const o = {};
    for (const [k, e] of Object.entries(H)) o[k] = { n: e.length, medyan: Math.round(medyan(e)) };
    return o;
  }
  // koyu: koyu ekrandaki kontrol tıklamaları; once: beyazda düzeltmeden önce; sonra: beyaz düzeltmeden sonra kontrol. Üçü de modelin
  // görmediği noktalar. tonEtkisi = once - koyu (artı: beyaz ekran modeli bozuyor), duzeltmeEtkisi = sonra - once (eksi: düzeltme iyileştirdi).
  function beyazKarsilastirma(C) {
    const K = tiklamaOzet(C, "kontrol"), O = tiklamaOzet(C, "beyaz_once"), S = tiklamaOzet(C, "beyaz_kontrol"), o = {};
    const fark = (a, b) => (a != null && b != null ? a - b : null);
    for (const k of new Set([...Object.keys(K), ...Object.keys(O), ...Object.keys(S)])) {
      const koyu = K[k]?.medyan ?? null, once = O[k]?.medyan ?? null, sonra = S[k]?.medyan ?? null;
      o[k] = { koyu, once, sonra, tonEtkisi: fark(once, koyu), duzeltmeEtkisi: fark(sonra, once), n: [K[k]?.n ?? 0, O[k]?.n ?? 0, S[k]?.n ?? 0] };
    }
    return o;
  }

  // Beyaz bölümün noktaları iki gruba (O: düzeltme, K: kontrol) en yakın çiftler hâlinde bölünür: her düzeltme noktasının
  // yanında bir kontrol noktası olur, iki grup ekrana aynı yayılır (09.12 testinde sıra sırayla bölünce düzeltme solda, kontrol sağda kalmıştı).
  // Çift sırası x+y'ye göre; çiftin hangi ucunun düzeltmeye gideceği dönüşümlü (taraf yanlılığı olmasın). Tek kalan düzeltmeye gider.
  function ikiyeBol(U) {
    const R = [...(U || [])].sort((a, b) => a.x + a.y - (b.x + b.y)), O = [], K = [];
    let sira = 0;
    while (R.length >= 2) {
      const a = R.shift();
      let j = 0, bd = Infinity;
      R.forEach((q, i) => { const d = Math.hypot(q.x - a.x, q.y - a.y); if (d < bd) { bd = d; j = i; } });
      const b = R.splice(j, 1)[0];
      if (sira++ % 2 === 0) { O.push(a); K.push(b); } else { O.push(b); K.push(a); }
    }
    if (R.length) O.push(R[0]);
    return { O, K };
  }

  // Işık azalması: v = karenin parlaklığı (0-255), t = sn. Referans (ref) beyaz kalibrasyon turundaki parlaklıktır; yoksa dersin
  // ilk ILK_SN saniyesinin medyanı. Son PENCERE saniyenin medyanı referansın ORAN'ının ya da TABAN'ın altına düşüp en az SURE
  // saniye öyle kalırsa uyarı; sonra BEKLE saniye susar. Kısa karartılar (el, geçen biri) uyarı vermez.
  const VARS = { ORAN: 0.8, TABAN: 40, SURE: 10, PENCERE: 5, BEKLE: 120, ILK_SN: 20 };
  function isikIzle(d, v, t, { ref = null } = {}) {
    d = d ? { ...d, ornek: d.ornek.slice() } : { ornek: [], ilk: [], t0: t, ref: Number.isFinite(ref) ? ref : null, dusukBas: null, sonUyari: null };
    if (!Number.isFinite(v)) return { d, uyari: false, ref: d.ref, oran: null };
    if (d.ref == null) {
      if (t - d.t0 < VARS.ILK_SN) { d.ilk.push(v); return { d, uyari: false, ref: null, oran: null }; }
      d.ref = medyan(d.ilk); d.ilk = [];
      if (d.ref == null) { d.ref = v; }
    }
    d.ornek.push([t, v]);
    while (d.ornek.length && d.ornek[0][0] < t - VARS.PENCERE) d.ornek.shift();
    const m = medyan(d.ornek.map((x) => x[1])), oran = d.ref > 0 ? m / d.ref : null;
    const dusuk = (oran != null && oran < VARS.ORAN) || m < VARS.TABAN;
    let uyari = false;
    if (dusuk) {
      if (d.dusukBas == null) d.dusukBas = t;
      if (t - d.dusukBas >= VARS.SURE && (d.sonUyari == null || t - d.sonUyari >= VARS.BEKLE)) { uyari = true; d.sonUyari = t; }
    } else d.dusukBas = null;
    return { d, uyari, ref: d.ref, oran, deger: m };
  }

  G.TonIsik = { medyan, noktaOzet, karsilastirma, tiklamaOzet, beyazKarsilastirma, ikiyeBol, isikIzle, VARS };
})(typeof window !== "undefined" ? window : globalThis);
