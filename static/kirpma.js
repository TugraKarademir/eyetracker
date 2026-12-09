// Yüzü izleyen kırpma penceresi (08.12.2026, yüksek çözünürlüklü kamera tasarımı).
// Kamera yüksek modda açılır; modele kaynaktaki bir dikdörtgen (x0, y0, cw, ch) en çok 1280×720'lik çıkışa (ow × oh)
// çizilerek gider (1920×1080 işlemek kare hızını 4-14/sn'ye düşürmüştü). Pencere yüzü izler: yüz kutusu pencerenin
// iç %60'ından çıkınca ~0,5 sn'de kayar; boyu yüze göre (yüz pencerenin ~yarısı, en çok verilen zoom); 2 sn yüz yoksa (ya da hiç görülmediyse) tüm kare (küçültülerek) verilir.
// Koordinatlar: merkez ve yüz kutusu tam karede 0-1.
(function (G) {
  const CIKTI = [1280, 720], IC = 0.6, KAY_SN = 0.5, KAYIP_SN = 2;
  const sinir = (v, a, b) => Math.min(b, Math.max(a, v));

  function pencere(vw, vh, zoom, merkez) {
    const z = Math.max(1, +zoom || 1), m = merkez || [0.5, 0.5];
    const cw = Math.min(vw, Math.round(vw / z)), ch = Math.min(vh, Math.round(vh / z));
    const x0 = Math.round(sinir(m[0] * vw - cw / 2, 0, vw - cw)), y0 = Math.round(sinir(m[1] * vh - ch / 2, 0, vh - ch));
    let ow = cw, oh = ch;
    if (cw > CIKTI[0] || ch > CIKTI[1]) { const k = Math.min(CIKTI[0] / cw, CIKTI[1] / ch); ow = Math.round(cw * k); oh = Math.round(ch * k); }
    return { x0, y0, cw, ch, ow, oh };
  }
  const tamKare = (vw, vh) => pencere(vw, vh, 1, [0.5, 0.5]);
  // Pencerenin tam karede kaplayabileceği merkez aralığına sıkıştırılmış merkez
  const sikistir = (m, zoom) => { const h = 0.5 / Math.max(1, zoom); return [sinir(m[0], h, 1 - h), sinir(m[1], h, 1 - h)]; };

  // Pencere boyu yüze göre (inceleme C1, 08.12): sabit 3× pencere yakın oturan kişinin yüzünü (4K'da ~660 px) içine alamıyor,
  // pencere her karede kayıyordu. Hedef yakınlaştırma yüzün pencerenin yarısını kaplaması: zh = 0,5 / max(yüz eni, yüz boyu),
  // [1, zoom] aralığında (zoom artık en çok yakınlaştırma). Yalnız yüz iç bölgeye sığmayınca (m > IC/z) ya da çok küçülünce
  // (m < 0,3/z) ve değişim %10'u aşınca değişir ("boy" olayı); küçük titremeler pencereyi oynatmaz.
  const hedefZ = (m, zMax) => sinir(0.5 / Math.max(1e-6, m), 1, zMax);

  // d: { merkez, z, bas, hedef, t0, sonYuzT, tam }; yuz: tam karede 0-1 kutu ya da null.
  // Dönüş: { d, pencere, kaydi, tam, neden } — kaydi yalnız bir hareketin başında / duruma geçişte true (olay seli olmasın).
  function izle(d, yuz, t, { vw, vh, zoom }) {
    const zMax = Math.max(1, +zoom || 1);
    if (zMax <= 1.01 && vw <= CIKTI[0]) return { d: d || null, pencere: null, kaydi: false, tam: false, neden: null };
    d = d ? { ...d } : { merkez: [0.5, 0.5], z: zMax, bas: null, hedef: null, t0: null, sonYuzT: null, tam: false, ilk: true };
    if (!(d.z >= 1)) d.z = zMax;
    d.z = Math.min(d.z, zMax);
    let kaydi = false, neden = null;
    if (!yuz) {
      if (!d.tam && (d.sonYuzT == null || t - d.sonYuzT >= KAYIP_SN)) { d.tam = true; d.bas = d.hedef = null; kaydi = true; neden = "tam"; }
    } else {
      d.sonYuzT = t;
      const yc = [(yuz.x0 + yuz.x1) / 2, (yuz.y0 + yuz.y1) / 2], m = Math.max(yuz.x1 - yuz.x0, yuz.y1 - yuz.y0);
      if (d.tam || d.ilk) { d.merkez = yc; d.z = hedefZ(m, zMax); d.tam = false; d.bas = d.hedef = null; kaydi = true; neden = "yuz"; }
      else {
        const zh = hedefZ(m, zMax);
        if ((m > IC / d.z || m < 0.3 / d.z) && Math.abs(zh - d.z) / d.z >= 0.1) {
          d.z = zh; d.bas = sikistir(d.merkez, zh); d.hedef = sikistir(yc, zh); d.t0 = t; kaydi = true; neden = "boy";
          d.merkez = d.bas;
        } else if (d.hedef && t - d.t0 < KAY_SN) {
          const a = (t - d.t0) / KAY_SN;
          d.merkez = [d.bas[0] + (d.hedef[0] - d.bas[0]) * a, d.bas[1] + (d.hedef[1] - d.bas[1]) * a];
        } else {
          if (d.hedef) { d.merkez = d.hedef; d.bas = d.hedef = null; }
          const c = sikistir(d.merkez, d.z), hx = IC * 0.5 / d.z, hy = IC * 0.5 / d.z;
          const tasti = yuz.x0 < c[0] - hx || yuz.x1 > c[0] + hx || yuz.y0 < c[1] - hy || yuz.y1 > c[1] + hy;
          // Pencere yalnız gidebileceği yere kayar (09.12): yüz karenin kenarındaysa sıkıştırılmış hedef şimdiki yerle aynıdır;
          // o zaman kayma yok (yoksa her 0,5 sn'de boş "kay" olayı ve titreme oluyordu)
          const h = sikistir(yc, d.z);
          if (tasti && (Math.abs(h[0] - c[0]) > 0.005 || Math.abs(h[1] - c[1]) > 0.005)) { d.bas = c; d.hedef = h; d.t0 = t; kaydi = true; neden = "kay"; }
        }
      }
    }
    d.ilk = false;
    const p = d.tam ? tamKare(vw, vh) : pencere(vw, vh, d.z, d.merkez);
    return { d, pencere: p, kaydi, tam: d.tam, neden };
  }

  // Yüzün penceredeki payı, izle ile aynı ölçü (09.12): genişlik ve yükseklik payının büyüğü. yuz: tam kareye göre 0-1;
  // p: { cw, ch } piksel pencere (tam kare dahil). Kamera ayarı bunu ölçüt alır; genişlikle ölçünce 16:9 pencerede yüz hep "küçük" kalıyordu.
  function yuzPay(yuz, p, vw, vh) {
    if (!yuz || !p || !(p.cw > 0) || !(p.ch > 0)) return 0;
    return Math.max((yuz.x1 - yuz.x0) * vw / p.cw, (yuz.y1 - yuz.y0) * vh / p.ch);
  }

  G.Kirpma = { CIKTI, IC, KAY_SN, KAYIP_SN, pencere, tamKare, izle, yuzPay };
})(typeof window !== "undefined" ? window : globalThis);
