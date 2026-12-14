// Evrensel yardım işareti (Signal for Help; 14.12, kullanıcı kararı): avuç kameraya, başparmak avuca katlı, dört parmak açık (A);
// sonra dört parmak başparmağın üstüne kapanır (B: yumruk, başparmak içeride). A en az TUT_A sn, ardından en geç ARA sn içinde
// B en az TUT_B sn sürerse bir kez algılanır; BEKLE sn boyunca tekrar algılanmaz. Parmak durumları static/parmak.js ile.
// Öğrencinin ekranında HİÇBİR iz bırakmaz (yanındaki kişi görmesin); yalnız öğretmene gider. Eşikler elle seçildi, doğrulanmadı.
// Saf; node testinde sentetik el noktalarıyla sınanır (tests/yardim_isareti.test.mjs).
(function (G) {
  const YARDIM_CFG = { TUT_A: 0.4, TUT_B: 0.4, ARA: 2.5, BEKLE: 30 };
  function olustur(parmaklar, cfg = {}) {
    const C = { ...YARDIM_CFG, ...cfg };
    let aBas = null, aSon = null, aTamam = false, bBas = null, sonAlgi = -Infinity;
    return {
      // t: sn; lm: tek elin noktaları ya da null. Döner: true (işaret algılandı) ya da false
      ekle(t, lm) {
        const p = lm ? parmaklar(lm) : null;
        // 14.12: gerçek elde algılanmıyordu; gevşetildi: A'da en az 3 parmak açık, B'de en çok 1 parmak açık sayılır (kamera bir parmağı kaçırabilir)
        const A = !!p && p.dort >= 3 && !p.bas, B = !!p && p.dort <= 1 && !p.bas;
        if (A) { if (aBas == null) aBas = t; aSon = t; if (t - aBas >= C.TUT_A) aTamam = true; bBas = null; return false; }
        if (!A && aBas != null && !aTamam) aBas = null;   // kısa açık avuç: sayılmaz
        if (aTamam && B && t - aSon <= C.ARA + C.TUT_B) {
          if (bBas == null) bBas = t;
          if (t - bBas >= C.TUT_B && t - sonAlgi >= C.BEKLE) { sonAlgi = t; aBas = aSon = bBas = null; aTamam = false; return true; }
          return false;
        }
        if (aTamam && t - aSon > C.ARA) { aBas = aSon = null; aTamam = false; }
        if (!B) bBas = null;
        return false;
      },
    };
  }
  G.YardimIsareti = { YARDIM_CFG, olustur };
})(typeof window !== "undefined" ? window : globalThis);
