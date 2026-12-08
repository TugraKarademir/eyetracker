// Fiziksel ekran boyutu (kullanıcı kararı 08.12.2026): tarayıcı ekranın kaç cm olduğunu vermez (CSS pikseli ≈ 1/96 inç kabulü gerçek
// boyutu göstermez). Bakış testinin kamera adımında iki yol: (1) kart yöntemi: öğrenci ekrandaki çerçeveyi kimlik/banka kartının
// boyuna getirir; ISO/IEC 7810 ID-1 kart 85,60 × 53,98 mm → mm başına CSS pikseli; (2) inç listesi ya da "Bilmiyorum".
// Biri zorunlu. Hesaplanamayan değer null (uydurma yok). Saf kısımlar node testinde sınanır (tests/ekran_boyu.test.mjs).
(function (G) {
  const KART_MM = [85.6, 53.98];
  const INC_LISTE = [10.1, 11.6, 12.5, 13.3, 14, 15.6, 16, 17.3, 18.5, 19.5, 21.5, 23.8, 24, 27, 32, 34];
  const r = (v, b) => Math.round(v * 10 ** b) / 10 ** b;
  // kartGenPx: kart çerçevesinin CSS piksel genişliği; sw, sh: screen.width/height (CSS px). Geçersizse null.
  function kartHesap(kartGenPx, sw, sh) {
    if (![kartGenPx, sw, sh].every((v) => Number.isFinite(v) && v > 0)) return null;
    const pxMm = kartGenPx / KART_MM[0], w = sw / pxMm, h = sh / pxMm;
    return { pxMm: r(pxMm, 4), kartGenPx: r(kartGenPx, 1), ekranMm: [r(w, 1), r(h, 1)], kartInc: r(Math.hypot(w, h) / 25.4, 1) };
  }
  // Kayda giden nesne. Kart ölçüldüyse yöntem "kart" (daha kesin; inç de seçildiyse o da yazılır), yoksa inç, yoksa "bilmiyorum".
  // Hiçbiri yoksa null (adım tamamlanmamış).
  function kayit({ kart = null, inc = null, bilmiyorum = false, sw, sh, dpr, kaynak = "bu_oturum" } = {}) {
    const incSayi = Number.isFinite(inc) && inc > 0 ? inc : null;
    const yontem = kart ? "kart" : incSayi ? "inc" : bilmiyorum ? "bilmiyorum" : null;
    if (!yontem) return null;
    return { yontem, inc: incSayi, kartInc: kart?.kartInc ?? null, pxMm: kart?.pxMm ?? null, kartGenPx: kart?.kartGenPx ?? null,
             ekranMm: kart?.ekranMm ?? null, ekranCss: Number.isFinite(sw) && Number.isFinite(sh) ? [sw, sh] : null,
             dpr: Number.isFinite(dpr) ? dpr : null, kaynak, t: Date.now() };
  }
  // Aynı çözünürlükte bir önceki ölçüm (tarayıcıda saklı) yeniden sorulmasın diye; anahtar çözünürlüğe bağlı (monitör değişince yeniden)
  const saklaAnahtar = (sw, sh) => `dn_ekran_boyu_${sw}x${sh}`;
  const metin = (e) => !e ? "belirtilmedi" : e.yontem === "bilmiyorum" ? "bilmiyor"
    : e.yontem === "kart" ? `${String(e.kartInc).replace(".", ",")} inç (kartla ölçüldü${e.inc ? `; beyan ${String(e.inc).replace(".", ",")}` : ""})`
    : `${String(e.inc).replace(".", ",")} inç (beyan)`;
  G.EkranBoyu = { KART_MM, INC_LISTE, kartHesap, kayit, saklaAnahtar, metin };
})(typeof window !== "undefined" ? window : globalThis);
