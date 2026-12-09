// Ders verisi tarayıcı yedeği (kullanıcı kararı 08.12.2026): sayfa kapanırken bekleyen kare/beden/olay partisi sunucuya
// gönderilemez (tarayıcı kapanışta en çok ~64 KB gönderir, kare partisi ~1 MB). Bu yüzden sekme gizlenince, sayfa kapanırken ve
// gönderim başarısız olunca bekleyen veri IndexedDB'ye yazılır; öğrenci aynı tarayıcıda sayfayı yeniden açınca kendi ders/öğrenci
// kimliğiyle "yedekten: true" işaretli gönderilir. Uçuştaki (gönderilirken kesilen) parti de yazıldığı için aynı kare iki kez
// gelebilir: analizde kare zamanı (ep) ile ayıklanır. Saf kısımlar (kayit, parcalar) node testinde sınanır (tests/ders_yedek.test.mjs).
(function (G) {
  const DB_AD = "dersnabzi_yedek", DEPO = "bekleyen";
  const anahtar = (code, sid) => `${code}_${sid}`;

  // Saklanacak kayıt: uçuştaki + tampondaki kareler (eski önce), beden ve olaylar. Gönderilecek bir şey yoksa null.
  function kayit({ code, sid, baslik = null, ucusta = [], kareler = [], beden = [], olaylar = [], t = Date.now() }) {
    if (!code || !sid) return null;
    const K = [...(ucusta || []), ...(kareler || [])];
    if (!K.length && !(beden || []).length && !(olaylar || []).length) return null;
    return { anahtar: anahtar(code, sid), code, sid, t, baslik, kareler: K, beden: [...(beden || [])], olaylar: [...(olaylar || [])] };
  }
  // Kaydı istek gövdelerine böler (sunucu sınırları: kare partisi PARTI, beden 3000, olay 5000); hepsi yedekten işaretli
  function parcalar(r, PARTI = 150) {
    const out = [], ort = { code: r.code, sid: r.sid, yedekten: true };
    for (let i = 0; i < r.olaylar.length; i += 5000) out.push({ tur: "olaylar", n: Math.min(5000, r.olaylar.length - i), govde: { ...ort, olaylar: r.olaylar.slice(i, i + 5000) } });
    for (let i = 0; i < r.beden.length; i += 3000) out.push({ tur: "beden", n: Math.min(3000, r.beden.length - i), govde: { ...ort, beden: r.beden.slice(i, i + 3000) } });
    // Kare partisi hem sayıyla (PARTI) hem bayt tahminiyle sınırlı (inceleme I2): büyük göz kesitli (reB) kareler 8 MB istek
    // sınırını aşmasın; tahmin ders sayfasındakiyle aynı (kare ~24 KB, reB +26 KB, parti ~6 MB)
    for (let i = 0; i < r.kareler.length;) {
      let n = 0, tah = 0;
      while (i + n < r.kareler.length && n < PARTI) { tah += 24000 + (r.kareler[i + n].reB ? 26000 : 0); if (tah > 6e6 && n > 0) break; n++; }
      out.push({ tur: "kareler", n, govde: { ...ort, baslik: { ...(r.baslik || {}), yedekT: r.t }, kareler: r.kareler.slice(i, i + n) } });
      i += n;
    }
    return out;
  }

  // Tek parçayı gönderir; 413 (gövde çok büyük) gelirse reB atılıp bir kez yeniden denenir: kare atılmaz. Döner: { durum, reBAtilan }
  async function gondurParca(p, fetchFn) {
    const yolla = async (g) => { try { return (await fetchFn("/api/ders-veri", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(g) })).status; } catch { return 0; } };
    let durum = await yolla(p.govde), reBAtilan = 0;
    if (durum === 413 && p.tur === "kareler") {
      const K = p.govde.kareler.map((k) => { if (!k.reB) return k; reBAtilan++; const { reB, reBmt, ...kalan } = k; return kalan; });
      if (reBAtilan) durum = await yolla({ ...p.govde, kareler: K });
    }
    return { durum, reBAtilan };
  }

  // ---- IndexedDB (yalnız tarayıcı) ----
  let dbP = null;
  function ac() {
    if (dbP) return dbP;
    dbP = new Promise((ok, red) => {
      if (typeof indexedDB === "undefined") return red(new Error("IndexedDB yok"));
      const q = indexedDB.open(DB_AD, 1);
      q.onupgradeneeded = () => q.result.createObjectStore(DEPO, { keyPath: "anahtar" });
      q.onsuccess = () => ok(q.result); q.onerror = () => red(q.error);
    }).catch((e) => { dbP = null; throw e; });
    return dbP;
  }
  async function islem(kip, f) {
    const db = await ac();
    return new Promise((ok, red) => {
      const tx = db.transaction(DEPO, kip), st = tx.objectStore(DEPO); let sonuc;
      const q = f(st); if (q) q.onsuccess = () => { sonuc = q.result; };
      tx.oncomplete = () => ok(sonuc); tx.onerror = () => red(tx.error); tx.onabort = () => red(tx.error);
    });
  }
  const yaz = (r) => islem("readwrite", (st) => st.put(r));
  const sil = (a) => islem("readwrite", (st) => st.delete(a));
  const hepsi = () => islem("readonly", (st) => st.getAll()).then((x) => x || []);

  // Saklı kayıtları gönderir. Sunucu 2xx: parça tamam; 4xx (ders/öğrenci yok, bozuk): gönderilemez, atılır (sonsuz deneme olmasın);
  // (413 önce reB'siz yeniden denenir); ağ hatası / 5xx: kalan parçalarla kayıt yerinde bırakılır, sonraki açılışta yeniden denenir. Döner: { gonderilen, atilan, kalan }.
  async function gonder(PARTI = 150, fetchFn = (u, o) => fetch(u, o)) {
    const ozet = { gonderilen: 0, atilan: 0, kalan: 0 };
    let R; try { R = await hepsi(); } catch { return ozet; }
    for (const r of R) {
      const P = parcalar(r, PARTI); let i = 0, durdu = false;
      for (; i < P.length; i++) {
        const { durum } = await gondurParca(P[i], fetchFn);
        if (durum >= 200 && durum < 300) ozet.gonderilen += P[i].n;
        else if (durum >= 400 && durum < 500) ozet.atilan += P[i].n;
        else { durdu = true; break; }
      }
      try {
        if (!durdu) await sil(r.anahtar);
        else {   // kalan parçalar kayda geri yazılır
          const kalan = P.slice(i), al = (tur) => kalan.filter((p) => p.tur === tur).flatMap((p) => p.govde[tur]);
          const yeni = { ...r, olaylar: al("olaylar"), beden: al("beden"), kareler: al("kareler") };
          ozet.kalan += yeni.olaylar.length + yeni.beden.length + yeni.kareler.length;
          await yaz(yeni);
        }
      } catch {}
    }
    return ozet;
  }

  G.DersYedek = { kayit, parcalar, gondurParca, yaz, sil, hepsi, gonder, anahtar };
})(typeof window !== "undefined" ? window : globalThis);
