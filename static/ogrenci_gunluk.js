// Öğretmen paneli öğrenci ayrıntısı (14.12, kullanıcı isteği: "anlık çekiyor ama üstüne yazsın; liste hâlinde kümülatif gitsin"):
//  1) Olay listesi: sunucunun kalıcı kaydından (/api/student → olaylar; en yenisi önce) Türkçe ad + ayrıntı.
//  2) Canlı gözlem günlüğü: panel açıkken sunucunun her anlık görüntüsünde öğrencinin durumu / duygusu / bakış bölgesi değiştiyse
//     satır EKLENİR (üstüne yazılmaz). Ölçülmeyen değer "veri yok" yazılır; tahminle doldurulmaz.
// Gizlilik (kullanıcı kararı 14.12): yardım işareti ve uygunsuz el hareketi bu listelerde hiç gösterilmez (sunucu da göndermez).
// Saf; node testinde sınanır (tests/ogrenci_gunluk.test.mjs).
(function (G) {
  const GIZLI = new Set(["yardim", "yardim_goruldu", "uygunsuz"]);
  // static/admin.js OLAY_AD ile aynı adlar (gizli türler hariç)
  const OLAY_AD = { hand: "El", lower_hand: "El indirildi (öğretmen)", chat: "Sohbet", reaction: "Tepki", alert: "Uyarı",
    topic: "Konu", material: "Materyal", end: "Ders bitti", parmak: "Parmakla sayı", poll_answer: "Evet/hayır cevabı",
    poll: "Evet/hayır sorusu", dikkat_soru: "Dikkat yoklaması", dikkat_cevap: "Dikkat yoklaması cevabı" };
  const TEPKI_ANLAM = { "👍": "Anladım", "❓": "Anlamadım", "🐢": "Biraz yavaş", "💡": "Fikrim var", "🎉": "Harika" };
  const NASIL = { el: "el işaretiyle", tik: "tıklayarak", bas: "baş hareketiyle" };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // Bir olay → { ad, ayrinti (HTML, kaçışlı) }; gizli tür → null
  function olayMetin(e) {
    if (!e || GIZLI.has(e.kind)) return null;
    const d = e.data;
    const gec = d?.gecikme ? ` · ${d.gecikme} sn gecikmeli gönderildi` : "";
    let a;
    if (e.kind === "hand") a = d?.up ? "kaldırdı" : "indirdi";
    else if (e.kind === "lower_hand") a = "öğretmen elini indirdi";
    else if (e.kind === "chat") a = esc(d?.text ?? "");
    else if (e.kind === "reaction") a = esc(`${d?.emoji ?? ""} ${TEPKI_ANLAM[d?.emoji] ?? ""}${d?.how ? " · " + (NASIL[d.how] ?? d.how) : ""}`) + gec;
    else if (e.kind === "parmak") a = `${esc(String(d?.n ?? ""))} parmak${gec}`;
    else if (e.kind === "poll_answer") a = esc(`${d?.answer === "evet" ? "Evet" : d?.answer === "hayir" ? "Hayır" : d?.answer ?? ""}`
      + `${d?.how ? " · " + (NASIL[d.how] ?? d.how) : ""}${d?.soru ? ` · soru: “${d.soru}”` : ""}`);
    else if (e.kind === "dikkat_cevap") a = d?.cevap == null ? "Cevapsız (20 sn içinde cevap gelmedi)"
      : esc(`${d.cevap === "evet" ? "Evet, dersteydi" : "Hayır, değildi"}${d.ms != null ? ` · ${(d.ms / 1000).toFixed(1)} sn'de` : ""}`);
    else a = d == null ? "" : `<code>${esc(JSON.stringify(d))}</code>`;
    return { ad: OLAY_AD[e.kind] || e.kind, ayrinti: a };
  }

  // Anlık görüntüden izlenen alanlar (metin). ad: { EMO, AOI, HSE_AD } etiket sözlükleri (common.js / teacher.js).
  function ozet(st, ad = {}) {
    const EMO = ad.EMO || {}, AOI = ad.AOI || {}, HSE = ad.HSE_AD || {};
    if (!st?.online) return { "Durum": "çevrim dışı" };
    const durum = st.tabHidden ? "başka sekmede" : st.odakYok ? "başka pencerede" : !st.face ? "kamerada görünmüyor"
      : st.eyesClosed ? "gözleri kapalı" : st.lookingAway ? "ekrana bakmıyor" : "ekrana bakıyor";
    const o = { "Durum": durum };
    o["Duygu"] = st.emotion ? (EMO[st.emotion]?.label || st.emotion) : "veri yok";
    // Sekme gizliyken kamera işlenmez: son HSEmotion değeri bayattır (ayrıntı penceresindeki kural)
    o["Duygu (HSEmotion)"] = st.face && !st.tabHidden && st.hse?.top ? (HSE[st.hse.top] || st.hse.top) : "veri yok";
    // 14.12: bakış gelmiyorsa nedeni (static/gaze.js durumKodu)
    const NEDEN = { model_yok: "kalibrasyon yok", ekran_degisti: "ekran değişti, yeniden kalibrasyon gerekli", takip_yok: "bakış takibi başlamadı",
      kaba: "kalibrasyon zayıf (yalnız ekrana bakıyor mu)", pencere_kucuk: "tarayıcı penceresi çok küçük", yer_olculmedi: "sayfanın ekrandaki yeri ölçülmedi (öğrenci fareyi oynatmalı ya da tam ekran yapmalı)" };
    o["Bakış bölgesi"] = !st.gazeCal ? `veri yok: ${NEDEN[st.bakisDurum] || "bakış takibi kapalı"}` : st.gazeRegion ? (AOI[st.gazeRegion]?.label || st.gazeRegion) : "belirsiz";
    return o;
  }

  // Günlüğe ekle: önceki özetle karşılaştırıp değişen alanları yeni satır olarak başa ekler (en yeni üstte), en çok `max` satır.
  // kayit: { onceki: özet | null, satirlar: [{t, alan, deger}] }. Döner: eklenen satır sayısı.
  function ekle(kayit, st, t, ad, max = 300) {
    const yeni = ozet(st, ad), eski = kayit.onceki || {};
    // 14.12 (kullanıcı isteği): HSEmotion kutusu ölçüm kesilince boşalıyordu; birikimli tutulur (son geçerli değer + ders boyunca dağılım)
    if (st?.online && st.face && !st.tabHidden && st.hse?.top) {
      kayit.hse = kayit.hse || { say: {}, n: 0, son: null };
      kayit.hse.say[st.hse.top] = (kayit.hse.say[st.hse.top] || 0) + 1; kayit.hse.n++;
      kayit.hse.son = { ...st.hse, t };
    }
    let n = 0;
    for (const [alan, deger] of Object.entries(yeni)) {
      if (eski[alan] === deger) continue;
      kayit.satirlar.unshift({ t, alan, deger }); n++;
    }
    kayit.onceki = yeni;
    if (kayit.satirlar.length > max) kayit.satirlar.length = max;
    return n;
  }

  // Ders boyunca duygu dağılımı (bellekteki örnekler [t, dikkat, enerji, duygu, materyal]); ölçülmeyen (null) sayılmaz.
  function duyguDagilim(samples) {
    const say = {};
    let n = 0;
    for (const x of samples || []) { const e = x?.[3]; if (e) { say[e] = (say[e] || 0) + 1; n++; } }
    return n ? { n, yuzde: Object.fromEntries(Object.entries(say).map(([k, v]) => [k, Math.round((100 * v) / n)])) } : null;
  }

  G.OgrenciGunluk = { GIZLI, OLAY_AD, olayMetin, ozet, ekle, duyguDagilim };
})(typeof window !== "undefined" ? window : globalThis);
