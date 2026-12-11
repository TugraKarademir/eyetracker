// Öğretmen paneli: öğrenciden ders verisi geliyor mu (kullanıcı isteği 08.12.2026: "test sırasında veri geliyor gelmiyor bilgisi")
// ve katılımcı bilgileri (gözlük, ekran boyutu). Sunucu public_student → veri (sayaçlar, son partiden bu yana sn), katilimci, cikisN.
// Saf; node testinde sınanır (tests/veri_durum.test.mjs).
(function (G) {
  const ESIK = { iyi: 15, gec: 60 };   // sn: kare 3 sn'de bir gelir; 15 sn'ye kadar "geliyor", 60 sn'ye kadar "gecikiyor"
  const yuzde = (a, b) => (b ? Math.round((100 * a) / b) : null);
  const sayi = (n) => Number(n || 0).toLocaleString("tr-TR");
  // { durum: iyi|gec|yok|bekliyor, etiket, renk, yasSn, ayrinti: [metin] }
  // Öğrenci tarayıcıdan ayrıldıysa (sekme gizli ya da pencere odakta değil; kullanıcı isteği 08.12.2026: "veri gelmiyor" yerine
  // "tarayıcı değişti" yazsın) etiket bunu söyler: gizli sekmede kamera işleme ve HSEmotion durur, veri bu yüzden gelmez.
  function ayrilma(st) {
    if (!st?.online || !(st.tabHidden || st.odakYok)) return null;
    const nerede = st.tabHidden ? "sekme gizli" : "başka pencerede";
    return { nerede, sure: st.ayriSn != null ? `${st.ayriSn} sn'dir` : null };
  }
  function veriDurum(st) {
    const d = veriDurumHam(st), a = ayrilma(st);
    if (!a) return d;
    const not = `öğrenci ${a.nerede}${a.sure ? ` (${a.sure})` : ""}`;
    if (d.durum === "iyi") return { ...d, etiket: `${d.etiket} · ${a.nerede}`, ayrinti: [not, ...d.ayrinti] };
    return { ...d, durum: "ayri", etiket: `tarayıcı değişti (${a.nerede})`, renk: "#8b5cf6", ayrinti: [not, ...d.ayrinti] };
  }
  function veriDurumHam(st) {
    const v = st?.veri;
    if (!v || !v.kare) {
      const olayVar = v && v.olayYas != null;
      return { durum: st?.online ? "bekliyor" : "yok", etiket: st?.online ? "kare henüz gelmedi" : "veri yok", renk: st?.online ? "#f59e0b" : "#94a3b8",
               yasSn: null, ayrinti: olayVar ? [`olay ${v.olayYas} sn önce`] : [] };
    }
    const yas = v.kareYas, durum = yas == null ? "yok" : yas <= ESIK.iyi ? "iyi" : yas <= ESIK.gec ? "gec" : "yok";
    const etiket = { iyi: "geliyor", gec: "gecikiyor", yok: "gelmiyor" }[durum];
    const renk = { iyi: "#22c55e", gec: "#f59e0b", yok: "#ef4444" }[durum];
    const ayrinti = [`son kare ${yas} sn önce`, `${sayi(v.kare)} kare`];
    const lm = yuzde(v.lm, v.kare), re = yuzde(v.re, v.kare), yz = yuzde(v.yuzsuz, v.kare);
    ayrinti.push(`yüz noktası %${lm}`);
    if (re != null && re < 100) ayrinti.push(`göz kesiti %${re}`);
    if (yz) ayrinti.push(`yüzsüz %${yz}`);
    if (v.yedekten) ayrinti.push(`${v.yedekten} parti yedekten`);
    return { durum, etiket, renk, yasSn: yas, ayrinti };
  }
  const GOZLUK = { yok: "gözlük/lens yok", gozluk: "gözlük", lens: "kontakt lens", belirtmedi: "gözlük: belirtmedi" };
  const virgul = (x) => String(x).replace(".", ",");
  function ekranMetin(e) {
    if (!e) return null;
    if (e.yontem === "bilmiyorum") return "ekran boyu: bilmiyor";
    if (e.yontem === "otomatik") return `${virgul(e.inc)} inç (otomatik${e.ad ? `: ${e.ad}` : ""})`;
    if (e.yontem === "kart") return `${virgul(e.kartInc)} inç (kart)${e.inc ? ` · beyan ${virgul(e.inc)}` : ""}`;
    return `${virgul(e.inc)} inç (beyan)`;
  }
  // Kart satırı: "👓 gözlük · 📏 15,6 inç (kart)"; bilinmeyen alan "veri yok"
  function katilimciMetin(k) {
    const g = k?.gozluk ? GOZLUK[k.gozluk] || k.gozluk : "gözlük: veri yok";
    const e = ekranMetin(k?.ekranBoyu) || "ekran boyu: veri yok";
    return `👓 ${g} · 📏 ${e}`;
  }
  G.VeriDurum = { ESIK, veriDurum, ayrilma, katilimciMetin, ekranMetin, GOZLUK };
})(typeof window !== "undefined" ? window : globalThis);
