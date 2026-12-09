// Kamera modu (08.12.2026, yüksek çözünürlüklü kamera tasarımı): kameranın yeteneğine göre mod seçimi, açma,
// istenen/gelen karşılaştırması ve kalibrasyondan sonra odak/pozlama/beyaz dengesi kilidi.
// Çözünürlük sabit değil: kamera değişebilir; en yüksek desteklenen mod seçilir (masaüstü sarmalayıcısında kullanıcı
// çözünürlük seçtiyse o geçerli). Desteklemeyen tarayıcıda yeni kısıtlar sessizce yok sayılır.
(function (G) {
  const KILIT = [["focusMode", "focusDistance"], ["exposureMode", "exposureTime"], ["whiteBalanceMode", "colorTemperature"]];

  // Aday modlar: en yüksek, 1920×1080, 1280×720 (kameranın aralığında olanlar), büyükten küçüğe
  function adaylar(cap) {
    const W = cap?.width, H = cap?.height;
    if (!W?.max || !H?.max) return [];
    const fps = Number.isFinite(cap.frameRate?.max) ? Math.min(60, cap.frameRate.max) : null;
    const uygun = (w, h) => w <= W.max && h <= H.max && (W.min == null || w >= W.min) && (H.min == null || h >= H.min);
    const o = [];
    for (const [w, h] of [[W.max, H.max], [1920, 1080], [1280, 720]]) {
      if (uygun(w, h) && !o.some((m) => m.w === w && m.h === h)) o.push({ w, h, fps });
    }
    return o.sort((a, b) => b.w * b.h - a.w * a.h);
  }

  function sec(cap, { tercih = null, sira = null } = {}) {
    const A = adaylar(cap);
    if (!A.length) return null;
    if (tercih) {
      const m = A.find((a) => a.w === tercih.w && a.h === tercih.h);
      if (m) return { ...m, fps: Number.isFinite(tercih.fps) ? tercih.fps : m.fps };
    }
    if (Number.isInteger(sira) && sira >= 0) return { ...A[sira % A.length] };
    return { ...A[0] };
  }

  // Uyarı: çözünürlük istenenden düşük ya da kare hızı istenenin yarısından az. Her fark ayrıca döner (kayıt için).
  function karsilastir(istenen, st) {
    if (!istenen || !st) return { uyari: !!istenen, fark: null };
    const fark = {};
    if (st.width !== istenen.w) fark.w = [istenen.w, st.width ?? null];
    if (st.height !== istenen.h) fark.h = [istenen.h, st.height ?? null];
    const f = Number.isFinite(st.frameRate) ? Math.round(st.frameRate * 10) / 10 : null;
    if (istenen.fps && f !== istenen.fps) fark.fps = [istenen.fps, f];
    const uyari = !(st.width >= istenen.w) || !(st.height >= istenen.h) || (!!istenen.fps && !(f >= istenen.fps / 2));
    return { uyari, fark: Object.keys(fark).length ? fark : null };
  }

  // Mod sırası: depodaki sayıyı döndürür, bir sonrakini yazar
  function siraSonraki(depo, anahtar, n) {
    let k = 0;
    try { k = parseInt(depo.getItem(anahtar), 10); } catch {}
    if (!Number.isInteger(k) || k < 0) k = 0;
    try { depo.setItem(anahtar, String((k + 1) % Math.max(1, n))); } catch {}
    return k;
  }

  // Ders modu sırası (09.12, kullanıcı kararı): her yeni derste sıradaki mod denenir (karşılaştırma verisi birikir); aynı derste
  // sayfa yenilenince aynı mod kalır (kalibrasyon derse bağlı, yeni derste zaten yeniden yapılır). Döner: { sira, yeni }
  function dersSirasi(depo, kod, n) {
    if (!depo) return { sira: null, yeni: true };
    let onceki = null; try { onceki = depo.getItem("dn_modsira_ders"); } catch {}
    if (onceki === String(kod)) {
      let k = null; try { k = parseInt(depo.getItem("dn_modsira_k"), 10); } catch {}
      if (Number.isInteger(k) && k >= 0) return { sira: k, yeni: false };
    }
    const k = siraSonraki(depo, "dn_modsira_i", n);
    try { depo.setItem("dn_modsira_ders", String(kod)); depo.setItem("dn_modsira_k", String(k)); } catch {}
    return { sira: k, yeni: true };
  }

  // 09.12 kullanıcı kararı: kamera hep otomatikte. Pozlama/renk kilidi yalnız adreste kilit=1 varsa (deneme için): kamera
  // getSettings ile bayat değer bildiriyor (her açılışta 156.25 / 4600 K), "şimdiki değerde kilitle" yanlış değere kilitliyordu.
  function kilitIstendi(arama) {
    try { return new URLSearchParams(arama || "").get("kilit") === "1"; } catch { return false; }
  }

  // Aynı derste sayfa yenilenince kalibrasyonun modu korunur (09.12). Kayıtlı mod (dn_kamera_mod, gaze.save yazar) yalnız BU dersin
  // kalibrasyonundan geliyorsa döner; başka dersten ya da ders bilgisi olmayan eski kayıttan gelen mod dersin sırasını ezmez.
  function dersTercih(depo, kod) {
    let m = null; try { m = JSON.parse(depo?.getItem?.("dn_kamera_mod") || "null"); } catch { return null; }
    return m && typeof m === "object" && m.ders != null && String(m.ders) === String(kod) ? m : null;
  }

  // Kameranın bildirdiği pan/tilt/zoom/kadraj takibi (kamera_olcum sayfasının yerine, ders kaydına). Yalnız kameranın verdiği
  // alanlar; hiçbiri yoksa null (sahte değer yazılmaz). ff: kameranın kendi yüz takibi (1/0).
  function ptzOku(track) {
    let st; try { st = track?.getSettings?.(); } catch { return null; }
    if (!st) return null;
    const o = {};
    for (const k of ["pan", "tilt", "zoom"]) if (Number.isFinite(st[k])) o[k] = st[k];
    if (typeof st.faceFraming === "boolean") o.ff = st.faceFraming ? 1 : 0;
    return Object.keys(o).length ? o : null;
  }

  async function ac({ md = G.navigator?.mediaDevices, tercih = null, sira = null, ptz = true } = {}) {
    const temel = { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" };
    let stream;
    if (ptz) {
      try { stream = await md.getUserMedia({ video: { ...temel, pan: true, tilt: true, zoom: true }, audio: false }); }
      catch (e) { if (!(e && (e.name === "OverconstrainedError" || e.name === "TypeError" || e instanceof TypeError))) throw e; }
    }
    if (!stream) stream = await md.getUserMedia({ video: temel, audio: false });
    const track = stream.getVideoTracks()[0];
    let cap = {};
    try { cap = track?.getCapabilities?.() || {}; } catch {}
    // Kayıtlı tercih başka kameraya aitse (etiketi tutmuyorsa) yok sayılır: kamera değişmiş olabilir
    if (tercih?.etiket && track?.label && tercih.etiket !== track.label) tercih = null;
    const sar = G.__dnKamera?.cozunurluk;
    if (sar?.w && sar?.h) tercih = { w: sar.w, h: sar.h };
    const istenen = sec(cap, { tercih, sira }) || { w: 1280, h: 720, fps: null };
    let hata = null;
    if (!(istenen.w === 1280 && istenen.h === 720) && track?.applyConstraints) {
      const k = { width: { ideal: istenen.w }, height: { ideal: istenen.h } };
      if (istenen.fps) k.frameRate = { ideal: istenen.fps };
      try { await track.applyConstraints(k); } catch (e) { hata = String(e?.message || e).slice(0, 160); }
    }
    let gelen = {};
    try { gelen = track?.getSettings?.() || {}; } catch {}
    const karsi = karsilastir(istenen, gelen);
    if (hata) { karsi.hata = hata; karsi.uyari = karsi.uyari || !(gelen.width >= istenen.w); }
    return { stream, istenen, gelen, cap, karsi };
  }

  // 09.12 deneme: kamera şimdiki değeri (exposureTime, colorTemperature…) bildirmiyorsa "manual" değersiz uygulanınca sürücü kendi
  // varsayılanına geçti (görüntü ~%30 karardı, renk bozuldu). Değeri bilinmeyen ayar kilitlenmez (degersiz); kilitlenenin değeri döner.
  async function kilitle(track) {
    const kilitli = [], olmayan = [], degersiz = [], deger = {};
    let cap = {}, st = {};
    try { cap = track?.getCapabilities?.() || {}; st = track?.getSettings?.() || {}; } catch {}
    for (const [mod, ad] of KILIT) {
      if (!track || !Array.isArray(cap[mod]) || !cap[mod].includes("manual")) { olmayan.push(mod); continue; }
      if (!Number.isFinite(st[ad])) { olmayan.push(mod); degersiz.push(mod); continue; }
      try { await track.applyConstraints({ advanced: [{ [mod]: "manual", [ad]: st[ad] }] }); kilitli.push(mod); deger[ad] = st[ad]; } catch { olmayan.push(mod); }
    }
    return { kilitli, olmayan, degersiz, deger };
  }

  async function coz(track) {
    const o = [];
    let cap = {};
    try { cap = track?.getCapabilities?.() || {}; } catch {}
    for (const [mod] of KILIT) {
      if (!track || !Array.isArray(cap[mod]) || !cap[mod].includes("continuous")) continue;
      try { await track.applyConstraints({ advanced: [{ [mod]: "continuous" }] }); o.push(mod); } catch {}
    }
    return o;
  }

  G.KameraMod = { adaylar, sec, karsilastir, siraSonraki, dersSirasi, dersTercih, kilitIstendi, ptzOku, ac, kilitle, coz };
})(typeof window !== "undefined" ? window : globalThis);
