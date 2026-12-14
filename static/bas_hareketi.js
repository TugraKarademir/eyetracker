// Baş hareketiyle evet / hayır (14.12, kullanıcı kararı): öğretmen evet/hayır sorusu sorduğunda öğrenci başını aşağı-yukarı
// sallarsa "evet", sağa-sola sallarsa "hayır". Yalnız soru açıkken çalışır (dinlerken doğal baş sallamaları sayılmasın).
// Girdi: MediaPipe 3B baş pozu (gaze.latest.pose3; yaw, pitch derece). Yöntem: son PENCERE sn içinde eksen başına yön değiştiren
// salınım bacağı (her bacak bir önceki uç noktadan en az GENLIK derece). Evet: pitch'te ≥ SALINIM bacak ve pitch hareketi yaw'ın
// BASKIN katı; hayır tersi. Eşikler elle seçildi, doğrulanmadı. Saf; node testinde sentetik sinyalle sınanır (tests/bas_hareketi.test.mjs).
(function (G) {
  const BAS_CFG = { PENCERE: 2.0, GENLIK: 5, SALINIM: 3, BASKIN: 1.5 };   // SALINIM: bacak (aşağı-yukarı-aşağı = 3; bakıp dönmek 2 bacak, sayılmaz)
  // Bir eksendeki salınım bacakları: en az genlik derecelik tek yönlü hareketler (aşağı, yukarı, aşağı… = 3 bacak) ve toplam yol
  function salinim(D, genlik) {
    if (D.length < 2) return { n: 0, yol: 0 };
    let yon = 0, bas = D[0], uc = D[0], n = 0, yol = 0;
    for (const v of D) {
      if (yon === 0) { if (v - bas >= genlik) { yon = 1; uc = v; } else if (bas - v >= genlik) { yon = -1; uc = v; } continue; }
      if (yon === 1) { if (v > uc) uc = v; else if (uc - v >= genlik) { n++; yol += uc - bas; bas = uc; yon = -1; uc = v; } }
      else { if (v < uc) uc = v; else if (v - uc >= genlik) { n++; yol += bas - uc; bas = uc; yon = 1; uc = v; } }
    }
    if (yon !== 0 && Math.abs(uc - bas) >= genlik) { n++; yol += Math.abs(uc - bas); }   // süren son bacak
    return { n, yol };
  }
  function olustur(cfg = {}) {
    const C = { ...BAS_CFG, ...cfg };
    let S = [];
    return {
      // t: saniye; dönüş: "evet" | "hayir" | null
      ekle(t, yaw, pitch) {
        if (!Number.isFinite(t) || !Number.isFinite(yaw) || !Number.isFinite(pitch)) return null;
        S.push([t, yaw, pitch]);
        while (S.length && t - S[0][0] > C.PENCERE) S.shift();
        const p = salinim(S.map((x) => x[2]), C.GENLIK), y = salinim(S.map((x) => x[1]), C.GENLIK);
        let k = null;
        if (p.n >= C.SALINIM && p.yol >= C.BASKIN * y.yol) k = "evet";
        else if (y.n >= C.SALINIM && y.yol >= C.BASKIN * p.yol) k = "hayir";
        if (k) S = [];
        return k;
      },
      sifirla() { S = []; },
    };
  }
  G.BasHareketi = { BAS_CFG, salinim, olustur };
})(typeof window !== "undefined" ? window : globalThis);
