// Parmakla sayı gösterme (14.12, kullanıcı kararı): öğrenci kamerada 1–5 parmak gösterir, aynı sayı TUT sn sabit kalınca bir kez
// gönderilir (öğretmen "1-5 arası ne kadar anladınız?" ya da çoktan seçmeli soru için kullanabilir). Girdi: MediaPipe el noktaları
// (21 nokta, normalize x, y, z). Kural (döndürmeden bağımsız, uzaklık oranları): parmak açık = bilekten uca uzaklık, bilekten köke
// uzaklığın ACIK_ORAN katından fazla ve orta eklemden uzak; başparmak açık = ucu işaret parmağı kökünden avuç genişliğinin
// BAS_ORAN katından uzak ve ucu orta parmak köküne başparmak ekleminden uzak. Eşikler elle seçildi, doğrulanmadı.
// 👍/👎 (model "Thumb_Up/Down" diyorsa), el kaldırma sürerken, el yüze değerken ve el dik değilken sayılmaz. Saf; node testinde sınanır (tests/parmak.test.mjs).
(function (G) {
  const PARMAK_CFG = { ACIK_ORAN: 1.35, BAS_ORAN: 0.6, TUT: 1.5, GAP: 0.6, DIK_ACI: 50 };   // DIK_ACI: el (bilek→orta parmak kökü) dikeyden en çok bu kadar eğik
  const d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, (a.z || 0) - (b.z || 0));
  // Parmak durumları: { dort: açık olan 4 parmak sayısı (işaret–serçe), bas: başparmak açık mı } ya da null (nokta eksik)
  function parmaklar(lm, C = PARMAK_CFG) {
    if (!Array.isArray(lm) || lm.length < 21 || lm.some((p) => !p || !Number.isFinite(p.x) || !Number.isFinite(p.y))) return null;
    const w = lm[0];
    let dort = 0;
    for (const [mcp, pip, tip] of [[5, 6, 8], [9, 10, 12], [13, 14, 16], [17, 18, 20]])
      if (d(w, lm[tip]) > C.ACIK_ORAN * d(w, lm[mcp]) && d(w, lm[tip]) > d(w, lm[pip])) dort++;
    const avuc = d(lm[5], lm[17]);
    const bas = avuc > 0 && d(lm[4], lm[5]) > C.BAS_ORAN * avuc && d(lm[4], lm[9]) > d(lm[3], lm[9]);
    return { dort, bas };
  }
  // Tek tek açık parmaklar: [işaret, orta, yüzük, serçe] boolean (parmaklar ile aynı ACIK_ORAN kuralı) ya da null (nokta eksik)
  function acikParmaklar(lm, C = PARMAK_CFG) {
    if (!Array.isArray(lm) || lm.length < 21 || lm.some((p) => !p || !Number.isFinite(p.x) || !Number.isFinite(p.y))) return null;
    const w = lm[0];
    return [[5, 6, 8], [9, 10, 12], [13, 14, 16], [17, 18, 20]].map(([mcp, pip, tip]) => d(w, lm[tip]) > C.ACIK_ORAN * d(w, lm[mcp]) && d(w, lm[tip]) > d(w, lm[pip]));
  }
  // El dik mi (parmaklar yukarı): sayı gösteren el dik tutulur; yüze dayalı, çeneyi tutan, masadaki el genelde yatık ya da aşağı (14.12)
  function dik(lm, C = PARMAK_CFG) {
    const w = lm?.[0], m = lm?.[9];
    if (!w || !m) return false;
    const dx = m.x - w.x, dy = w.y - m.y;   // görüntüde y aşağı artar: yukarı bakan elde dy > 0
    return dy > 0 && (Math.atan2(Math.abs(dx), dy) * 180) / Math.PI <= C.DIK_ACI;
  }
  // Döner: 0–5 (açık parmak sayısı) ya da null (nokta eksik)
  function say(lm, C = PARMAK_CFG) { const p = parmaklar(lm, C); return p ? p.dort + (p.bas ? 1 : 0) : null; }
  function olustur(cfg = {}) {
    const C = { ...PARMAK_CFG, ...cfg };
    let aday = null, since = null, son = 0, latched = null;
    return {
      // t: sn; lm: tek elin noktaları ya da null; engel: 👍/👎/el kaldırma sürüyor. Döner: gönderilecek sayı (1–5) ya da null
      ekle(t, lm, engel = false) {
        const n = !engel && lm && dik(lm, C) ? say(lm, C) : null;
        if (n == null || n === 0) {
          if (t - son > C.GAP) { aday = null; since = null; latched = null; }
          return null;
        }
        son = t;
        if (n !== aday) { aday = n; since = t; if (latched !== n) latched = null; }
        if (latched == null && t - since >= C.TUT) { latched = n; return n; }
        return null;
      },
      durum: () => ({ aday, tut: aday != null && since != null && latched == null ? son - since : 0 }),
    };
  }
  G.Parmak = { PARMAK_CFG, parmaklar, say, dik, acikParmaklar, olustur };
})(typeof window !== "undefined" ? window : globalThis);
