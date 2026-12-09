// Ders örneği kararları (09.12, kullanıcı kararı; WTD2SE/XQNFSM/RWYP5H incelemesi).
//  ekranDisi: "ekran dışı" kararlarının çoğu kalibre bakış modelinden geliyordu ve noktalar hep aynı yöne kaçıyordu (kalibrasyon
//    kayması). Bakış modeli artık yalnız baş da öğrenilmiş ekran alanının dışına taşıyorken "ekran dışı" der; baş eşiği aştıysa
//    (eski karar) her zaman ekran dışıdır. Sekme gizliyse ekran dışı.
//  yuzVar: yüz bayrağı son kareye değil 2 sn penceresindeki karelerin yarısından fazlasına bakar (son kare kaçınca "yüz yok" diyordu).
//  hseNeden: HSE değeri gelmediğinde nedeni (kayıtta ham.hseDurum).
(function (G) {
  const GAZE_DISARI = 0.6;
  function ekranDisi({ basAway, basTasma, g, gizli = false }) {
    const bakisDisari = !!(g && (g.cal || g.coarse) && (g.share?.disari || 0) >= GAZE_DISARI);
    return !!gizli || !!basAway || (bakisDisari && !!basTasma);
  }
  function yuzVar(ham, sonKare) {
    return ham && ham.n > 0 ? ham.yuzN * 2 > ham.n : !!sonKare;
  }
  function hseNeden({ acik, gizli = false, occluded = false, status = "", probs = null }) {
    if (!acik) return "kapali";
    if (gizli) return "sekme_gizli";
    if (occluded) return "el_ortuyor";
    if (status === "yüz yok") return "yuz_yok";
    if (String(status).startsWith("hata")) return "hata";
    if (!probs) return "olcum_yok";
    return "eski";
  }
  G.DikkatKarar = { ekranDisi, yuzVar, hseNeden, GAZE_DISARI };
})(globalThis);
