// Kalıcı bekleyen gönderim (14.12, kullanıcı kararı: "tarayıcı kapatılırsa veri kaybı olmasın"). Kalibrasyon sonundaki büyük
// gönderimler (kare verisi, ana kayıt, ısı testi) arka planda sürer; bu sırada tarayıcı kapanırsa veri kaybolmasın diye gövde
// GÖNDERİLMEDEN ÖNCE IndexedDB'ye yazılır, sunucu kabul edince (2xx) silinir. Kalan kayıtlar sayfa (bakış testi ya da ders) yeniden
// açılınca aynı adrese aynı gövdeyle gönderilir; sunucu aynı kimliğin dosyasının üzerine yazdığı için iki kez gelmesi zarar vermez.
// Başarısız kayıt silinmez (veri atılmaz); yalnız sunucu kabul edince silinir. Saf kısım (olustur) node testinde sahte depoyla sınanır
// (tests/bekleyen.test.mjs); IndexedDB katmanı yalnız tarayıcıda çalışır.
(function (G) {
  // depo: { yaz(kayit), sil(id), hepsi() } (hepsi: [{id, url, govde, basliklar, t}]); fetchFn: fetch uyumlu
  function olustur(depo, fetchFn) {
    const suruyor = new Set();   // bu sayfada şu an gönderilen kimlikler (açılıştaki yeniden gönderim aynı kaydı ikinci kez yollamasın)
    // Saklar, gönderir, kabul edilirse siler. Yanıtı döndürür (ya da fetch hatasını fırlatır). Depo yazılamazsa gönderim yine yapılır.
    async function gonder({ id, url, govde, basliklar = {}, signal }) {
      suruyor.add(id);
      try {
        try { await depo.yaz({ id, url, govde, basliklar, t: Date.now() }); } catch {}
        const r = await fetchFn(url, { method: "POST", headers: basliklar, body: govde, signal });
        if (r.ok) { try { await depo.sil(id); } catch {} }
        return r;
      } finally { suruyor.delete(id); }
    }
    // Saklı kayıtları sırayla gönderir. Döner: { gonderilen, kalan }
    // enAzYasMs: bundan yeni kayıtlar atlanır (başka bir sayfa — ör. gömülü test çerçevesi — hâlâ gönderiyor olabilir; 45 MB iki kez gitmesin)
    let calisiyor = false;
    async function yenidenGonder(enAzYasMs = 0) {
      if (calisiyor) return { gonderilen: 0, kalan: 0 };
      calisiyor = true;
      try { return await yenidenGonderIc(enAzYasMs); } finally { calisiyor = false; }
    }
    async function yenidenGonderIc(enAzYasMs) {
      let L = [];
      try { L = await depo.hepsi(); } catch { return { gonderilen: 0, kalan: 0 }; }
      let gonderilen = 0, kalan = 0;
      for (const k of L) {
        if (suruyor.has(k.id) || (enAzYasMs && Date.now() - (k.t || 0) < enAzYasMs)) continue;
        try {
          const r = await fetchFn(k.url, { method: "POST", headers: k.basliklar || {}, body: k.govde });
          if (r.ok) { gonderilen++; try { await depo.sil(k.id); } catch {} } else kalan++;
        } catch { kalan++; }
      }
      return { gonderilen, kalan };
    }
    return { gonder, yenidenGonder };
  }

  // ---- IndexedDB (yalnız tarayıcı) ----
  const DB_AD = "dersnabzi_bekleyen", DEPO = "istek";
  let dbP = null;
  function ac() {
    if (dbP) return dbP;
    dbP = new Promise((ok, red) => {
      if (typeof indexedDB === "undefined") return red(new Error("IndexedDB yok"));
      const q = indexedDB.open(DB_AD, 1);
      q.onupgradeneeded = () => q.result.createObjectStore(DEPO, { keyPath: "id" });
      q.onsuccess = () => ok(q.result); q.onerror = () => red(q.error);
    }).catch((e) => { dbP = null; throw e; });
    return dbP;
  }
  async function islem(kip, f) {
    const db = await ac();
    return new Promise((ok, red) => {
      const tx = db.transaction(DEPO, kip), q = f(tx.objectStore(DEPO)); let sonuc;
      if (q) q.onsuccess = () => { sonuc = q.result; };
      tx.oncomplete = () => ok(sonuc); tx.onerror = () => red(tx.error); tx.onabort = () => red(tx.error);
    });
  }
  const idbDepo = {
    yaz: (k) => islem("readwrite", (st) => st.put(k)),
    sil: (id) => islem("readwrite", (st) => st.delete(id)),
    hepsi: () => islem("readonly", (st) => st.getAll()),
  };
  const B = typeof fetch === "function" ? olustur(idbDepo, (...a) => fetch(...a)) : null;
  // Kendiliğinden yeniden gönderim (14.12: Mac'te Wi-Fi kopunca kalibrasyon sonu gönderimi düştü): açılıştan 5 sn sonra,
  // bağlantı geri gelince ve 2 dk'da bir. Yalnız 3 dk'dan eski kayıtlar (yenileri hâlâ gönderiliyor olabilir).
  function otomatik(bildir = () => {}) {
    if (!B) return;
    const dene = () => B.yenidenGonder(3 * 60 * 1000).then((o) => { if (o.gonderilen || o.kalan) bildir(o); }, () => {});
    setTimeout(dene, 5000);
    if (typeof addEventListener === "function") addEventListener("online", () => setTimeout(dene, 2000));
    setInterval(dene, 2 * 60 * 1000);
  }
  G.Bekleyen = { olustur, gonder: B?.gonder, yenidenGonder: B?.yenidenGonder, otomatik };
})(typeof window !== "undefined" ? window : globalThis);
