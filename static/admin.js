// Yönetim ekranı (araştırmacı paneli). Tek sayfa, adres karmasıyla gezinme.
// Kural: tahmini/eksik veri ölçülmüş gibi gösterilmez. Her ölçünün yanında n; değer yoksa "veri yok" (asla 0).
// Görünüm eklemek için: bir view fonksiyonu yaz, ROUTES tablosuna ekle.
"use strict";

// ---------------------------------------------------------------- durum, anahtar
const APP = $("#app");
const KEY_K = "dn_admin_key", GIZLE_K = "dn_admin_gizle";
const ss = {
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v == null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, v); } catch {} },
};
let KEY = ss.get(KEY_K);
let GIZLE = ss.get(GIZLE_K) === "1";
const CTX = { code: null };       // üst çubuktaki CSV / ders seçici için geçerli ders
let navSeq = 0, onResize = null;

class Yetkisiz extends Error {}

function askKey(msg = "") {
  KEY = null; ss.set(KEY_K, null);
  document.body.classList.add("anahtarsiz");
  APP.innerHTML = `<div class="center-wrap" style="min-height:60vh"><form class="card form-card" id="keyForm">
      <h2>Yönetim ekranı</h2>
      <p class="muted small">Yönetici anahtarı sunucu ilk çalıştığında konsolda gösterilir ve <code>data/yonetici_anahtari.txt</code> dosyasındadır.
        Bu sayfa yalnız sunucunun çalıştığı bilgisayardan açılır. Anahtar yalnız bu sekmede tutulur.</p>
      <label for="keyIn">Yönetici anahtarı</label>
      <input id="keyIn" type="password" autocomplete="off" required>
      <div class="error" id="keyErr">${esc(msg)}</div>
      <button class="btn primary" style="width:100%;margin-top:8px">Aç</button></form></div>`;
  $("#keyIn").focus();
  $("#keyForm").onsubmit = async (e) => {
    e.preventDefault();
    KEY = $("#keyIn").value.trim();
    if (!KEY) return;
    try { await aapi("kalite_esik"); }
    catch (err) { if (!(err instanceof Yetkisiz)) $("#keyErr").textContent = err.message; return; }
    ss.set(KEY_K, KEY);
    document.body.classList.remove("anahtarsiz");
    dersSeciciYukle();
    route();
  };
}

// ---------------------------------------------------------------- API
async function aapiResp(path, body) {
  let r;
  const headers = { "X-Admin-Key": KEY || "" };
  if (body) headers["Content-Type"] = "application/json";
  try { r = await fetch("/api/admin/" + path, body ? { method: "POST", headers, body: JSON.stringify(body) } : { headers, cache: "no-store" }); }
  catch { throw new Error("Sunucuya ulaşılamadı."); }
  if (r.status === 403) { askKey("Anahtar geçersiz ya da bu bilgisayardan açılmıyor."); throw new Yetkisiz(); }
  if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || `İstek başarısız (${r.status})`); }
  return r;
}
const aapi = async (path, body) => (await aapiResp(path, body)).json();
const enc = encodeURIComponent;
const gorselUrl = (code, id) => `/api/material/image?code=${enc(code)}&id=${enc(id)}&admin=${enc(KEY || "")}`;

async function csvIndir(tur, code) {
  const r = await aapiResp(`csv?tur=${tur}${code ? "&code=" + enc(code) : ""}`);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await r.blob());
  a.download = `dersnabzi_${tur}${code ? "_" + code : ""}.csv`;
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
async function dosyaIndir(yol, ad) {
  const r = await aapiResp(yol);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await r.blob());
  a.download = (r.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || ad;
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

// ---------------------------------------------------------------- biçim yardımcıları
const KIND = { insan: { label: "İnsan", color: "#2f6fdb" }, yz: { label: "YZ", color: "#e8790c" }, diger: { label: "Diğer", color: "#8a94a3" } };
const kindOf = (k) => KIND[k] || KIND.diger;
const kindChip = (k) => `<span class="kind" style="--c:${kindOf(k).color}">${esc(KIND[k] ? KIND[k].label : k || "Diğer")}</span>`;
const YOK = '<span class="yok">veri yok</span>';
// 09.12: açıklama ipucu. Etiket noktalı altı çizili + ⓘ; açıklama fareyle üstüne gelince (title). Açıklama yoksa düz etiket.
const ip = (t, a) => (a ? `<span class="ip" title="${esc(a)}">${t}</span>` : t);
const thIp = (t, a) => `<th${a ? ` title="${esc(a)}"` : ""}>${ip(t, a)}</th>`;
// Birden çok sayfada geçen ölçülerin açıklaması (yonetim.py / server.py / student.js'teki hesaba göre)
const ACK = {
  ornek: "2 sn örnek: öğrenci sayfası ≈2 sn'de bir ölçüm gönderir; her gönderim bir örnektir.",
  dikkat: "Dikkat puanı (0–100, analyzer.js): baş yönünün öğrenilmiş ekran alanı dışına taşmasıyla düşer, gözler kapalıysa çeyreğe iner; yumuşatılmış. Değer: 2 sn örneklerin ortalaması.",
  enerji: "Enerji puanı (0–100, analyzer.js): son 60 sn göz kapalılık oranı (PERCLOS) ve son 3 dk esnemeden; yumuşatılmış. Değer: 2 sn örneklerin ortalaması.",
  duygu: "2 sn örneklerde en sık görülen duygu etiketi (face-api ifade olasılıklarından türetilir).",
  bakma: "Yalnız iyi kalibreli örneklerden: bakışın materyal bölgesinde kalan payının ortalaması (%). Bölge payı boş olan örnek sayılmaz.",
  kamerada: "Yüzün kamerada bulunduğu 2 sn örneklerin oranı (%). 09.12'den beri bir örnekte yüz, penceredeki karelerin yarısından fazlasında bulunduysa var sayılır; öncesinde yalnız son kareye bakılıyordu.",
  kalibreli: "Bakışı iyi kalibreli olan 2 sn örneklerin oranı (%). Kaba ya da kalibresiz örnekler bakış ölçülerine girmez.",
  hz: "Örnekleme: kalibreli 2 sn örneklerdeki tam ekran bakış noktası sayısı / (kalibreli örnek sayısı × 2 sn), Hz.",
  kalHata: "Son ders sayfası kalibrasyonunun raporundaki hata (px): kalibrasyonun kendi doğrulamasında tahmin edilen bakış ile hedef nokta arası uzaklık. Kayıt yoksa veri yok.",
  kalite: "Kalite notu: kamerada %, kalibreli %, örnekleme Hz ve son kalibrasyon hatasından eşiklere göre iyi / orta / düşük (tablonun altındaki nota bakın). Yalnız filtre ve uyarı içindir.",
  gl: "Bakış testinin GazeLab doğrulamasında (tıklamasız noktalar) derse aktarılan modelin noktalardan ortalama uzaklığı, px. Küçük = iyi. Son biten denemeden.",
  model: "Bakış testi sonunda ders sayfasına aktarılan bakış modeli (son biten denemeden).",
  onay: "KVKK onayının verildiği an ve onay metninin sürümü.",
  bakisTesti: "Son bakış testi denemesinin durumu: başlamadı / sürüyor / bitti / bitmedi (bitti ama model aktarılmadı) / durdu (kalibrasyon yarıda durdu); yanında deneme sayısı.",
  fiks: "Tam ekran bakış örneklerinden I-VT (30°/s, 80–400 ms) ile bulunan fiksasyon parçası sayısı · ortalama süre. Piksel→derece dönüşümü varsayıma dayanır (tahmin).",
  uzaklik: "Kameraya uzaklık: MediaPipe yüz ölçüsünden tahmin (cm), ölçüm değil.",
  zamanRel: "Ders başından (dersin oluşturulduğu andan) geçen süre, dk:sn.",
};
const nTag = (n, birim = "") => `<span class="n">${n == null ? "n yok" : `n=${n}${birim ? " " + birim : ""}`}</span>`;
const saatS = (d) => d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const val = (v, f = (x) => x) => (v == null ? YOK : f(v));
const ol = (v, n, f, birim) => `${val(v, f)}${nTag(n, birim)}`;          // ölçü + n
const pctF = (v) => "%" + v;
const fix1 = (v) => (Math.round(v * 10) / 10).toLocaleString("tr-TR");
const tarih = (t) => (t == null ? "—" : new Date(t * 1000).toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" }));
const mmss = (s) => { s = Math.max(0, Math.round(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const emoS = (e) => (e == null ? YOK : EMO[e] ? `${EMO[e].icon} ${EMO[e].label}` : esc(e));
const ortalama = (a) => { a = a.filter((x) => x != null); return a.length ? a.reduce((x, y) => x + y, 0) / a.length : null; };
function baskin(list) {
  const c = {}; for (const e of list) if (e != null) c[e] = (c[e] || 0) + 1;
  const k = Object.keys(c); return k.length ? k.reduce((a, b) => (c[b] > c[a] ? b : a)) : null;
}
function cssVar(v) {
  if (!v.startsWith("var(")) return v;
  return getComputedStyle(document.documentElement).getPropertyValue(v.slice(4, -1)).trim() || "#888";
}

// "Adları gizle": ad yerine katılımcı kodu; kodsuz öğrenciler ders içinde sid sırasına göre kodsuz-1, kodsuz-2 …
function adlar(ogrenciler) {
  const kodsuz = ogrenciler.filter((s) => !s.participant_code).map((s) => s.sid).sort();
  const m = new Map();
  for (const s of ogrenciler) {
    const etiket = s.participant_code || `kodsuz-${kodsuz.indexOf(s.sid) + 1}`;
    m.set(s.sid, GIZLE ? etiket : s.name || etiket);
  }
  return (sid) => m.get(sid) ?? (GIZLE ? "kodsuz-?" : sid);
}

// ---------------------------------------------------------------- tuval yardımcıları
function tuval(canvas) {
  const dpr = devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return null;
  canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  const ctx = canvas.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w, h };
}

// 18×32 ızgara (0–1, yonetim._isi biçimi) → düz 0–100 dizi; hiç nokta yoksa null (boş ızgara "veri yok"tur, sıfır ısı değil)
function duzIsi(isi) {
  if (!isi) return null;
  const flat = isi.flat();
  return flat.some((v) => v > 0) ? flat.map((v) => v * 100) : null;
}
// örnek satırlarının mat_pts noktalarından ızgara (yonetim._isi ile aynı kural)
function isiIzgara(rows) {
  const g = new Array(18 * 32).fill(0);
  let top = 0;
  for (const r of rows) for (const p of r.pts || []) {
    const u = +p[0], v = +p[1];
    if (!Number.isFinite(u) || !Number.isFinite(v)) continue;
    const y = Math.min(Math.max(Math.floor(v * 18), 0), 17), x = Math.min(Math.max(Math.floor(u * 32), 0), 31);
    g[y * 32 + x]++; top++;
  }
  const m = Math.max(...g);
  return { grid: m ? g.map((c) => (100 * c) / m) : null, nokta: top };
}

const _katman = new WeakMap();
function sisKatmani(grid) {
  const k = 10, off = document.createElement("canvas");
  off.width = 32 * k; off.height = 18 * k;
  const o = off.getContext("2d");
  o.fillStyle = "rgba(8,10,14,.92)"; o.fillRect(0, 0, off.width, off.height);
  o.globalCompositeOperation = "destination-out";
  grid.forEach((v, i) => {
    if (v <= 1) return;
    const x = ((i % 32) + 0.5) * k, y = (Math.floor(i / 32) + 0.5) * k;
    const g = o.createRadialGradient(x, y, 0, x, y, k * 2.2);
    g.addColorStop(0, `rgba(0,0,0,${Math.min(1, 0.25 + v / 100)})`); g.addColorStop(1, "rgba(0,0,0,0)");
    o.fillStyle = g; o.fillRect(x - k * 3, y - k * 3, k * 6, k * 6);
  });
  return off;
}
// Materyal görseli + ısı / sis. Noktalar (u,v) görselin içerik dikdörtgenine eşlenir; görsel yoksa boş 16:9 tuval.
function cizMateryal(canvas, { grid = null, img = null, mod = "isi", kucuk = false, bosYazi = "görsel yok" } = {}) {
  const T = tuval(canvas); if (!T) return;
  const { ctx, w, h } = T;
  ctx.fillStyle = "#0b0d10"; ctx.fillRect(0, 0, w, h);
  const oran = img ? img.naturalWidth / img.naturalHeight : 16 / 9;
  let aw = w, ah = w / oran; if (ah > h) { ah = h; aw = h * oran; }
  const ax = (w - aw) / 2, ay = (h - ah) / 2;
  const fs = kucuk ? 10 : 13;
  ctx.font = `${fs}px system-ui, sans-serif`; ctx.textAlign = "center";
  if (img) ctx.drawImage(img, ax, ay, aw, ah);
  else {
    ctx.strokeStyle = "rgba(255,255,255,.07)"; ctx.lineWidth = 1;
    for (let i = 1; i < 4; i++) {
      ctx.beginPath(); ctx.moveTo(ax + (aw * i) / 4, ay); ctx.lineTo(ax + (aw * i) / 4, ay + ah); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(ax, ay + (ah * i) / 4); ctx.lineTo(ax + aw, ay + (ah * i) / 4); ctx.stroke();
    }
    ctx.strokeStyle = "rgba(255,255,255,.18)"; ctx.strokeRect(ax + 0.5, ay + 0.5, aw - 1, ah - 1);
    ctx.fillStyle = "#8a94a3"; ctx.fillText(bosYazi, w / 2, ay + ah - (kucuk ? 6 : 14));
  }
  if (grid) {
    let c = _katman.get(grid);
    if (!c) { c = { isi: heatLayer(grid, 32, 18), sis: null }; _katman.set(grid, c); }
    if (mod === "sis" && !c.sis) c.sis = sisKatmani(grid);
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high";
    ctx.drawImage(mod === "sis" ? c.sis : c.isi, ax, ay, aw, ah);
  } else {
    ctx.fillStyle = "rgba(0,0,0,.55)"; ctx.fillRect(ax, ay + ah / 2 - fs, aw, fs * 2);
    ctx.fillStyle = "#e8ebf0"; ctx.fillText("bakış verisi yok", w / 2, ay + ah / 2 + fs / 3);
  }
  ctx.textAlign = "start";
}

const _gorsel = new Map();
// Önbellekler (_gorsel, _ham, _ogr, _fiks). Bitmemiş derste her girişte o dersin önbelleği silinir (canlı veriyle karışmasın).
function onbellekTemizle(code) {
  for (const m of [_gorsel, _ham, _ogr, _fiks]) for (const k of [...m.keys()]) if (code == null || k === code || k.startsWith(code + "/")) m.delete(k);
}
function gorselYukle(code, m) {
  if (!m.hasImage) return Promise.resolve(null);
  const k = code + "/" + m.id;
  if (!_gorsel.has(k)) _gorsel.set(k, new Promise((ok) => {
    const im = new Image();
    im.onload = () => ok(im); im.onerror = () => { _gorsel.delete(k); ok(null); };
    im.src = gorselUrl(code, m.id);
  }));
  return _gorsel.get(k);
}

// Zaman çizelgesi: materyal şeritleri (arka plan), dikkat/enerji çizgileri, duygu şeridi, olay işaretleri.
const OLAY = {
  alert: { label: "Uyarı", color: "#d64545", sekil: "ucgen" },
  hand: { label: "El kaldırma", color: "#e09b17", sekil: "daire" },
  chat: { label: "Sohbet", color: "#3b82f6", sekil: "kare" },
  // 14.12: etkileşimler. sinif: öğretmenin bütün sınıfa gönderdiği (elmas + kesik çizgi); diğerleri öğrencinin
  poll: { label: "Evet/hayır sorusu (sınıf)", color: "#0f9d8a", sekil: "elmas", sinif: true },
  dikkat_soru: { label: "Dikkat yoklaması (sınıf)", color: "#a855f7", sekil: "elmas", sinif: true },
  poll_answer: { label: "Evet/hayır cevabı", color: "#0f9d8a", sekil: "daire" },
  dikkat_cevap: { label: "Dikkat yoklaması cevabı", color: "#a855f7", sekil: "daire" },
  reaction: { label: "Tepki", color: "#22a06b", sekil: "kare" },
  yardim: { label: "Yardım işareti", color: "#f97316", sekil: "ucgen" },
  yardim_goruldu: { label: "Yardım: öğretmen gördü", color: "#f97316", sekil: "kare" },
  uygunsuz: { label: "Uygunsuz el hareketi", color: "#7f1d1d", sekil: "ucgen" },
};
function olayGorunur(o) { return !!OLAY[o.kind] && !(o.kind === "hand" && o.data && o.data.up === false); }
// zaman çizelgesi ipucunda olayın kısa ayrıntısı (metin olarak; çağıran kaçışlar)
function olayDetay(o) {
  const d = o.data && typeof o.data === "object" ? o.data : {};
  const eh = (c) => (c === "evet" ? "evet" : c === "hayir" ? "hayır" : null);
  if (o.kind === "poll_answer") return eh(d.answer) || "";
  if (o.kind === "dikkat_cevap") return eh(d.cevap) || "cevapsız";
  if (o.kind === "reaction") return d.emoji != null ? String(d.emoji) : "";
  return d.text != null ? String(d.text).slice(0, 60) : "";
}

function cizZaman(canvas, d) {
  const T = tuval(canvas); if (!T) return;
  const { ctx, w, h } = T;
  const pad = { l: 36, r: 12, t: 26, b: 44 };
  const iw = w - pad.l - pad.r, ih = h - pad.t - pad.b;
  const t0 = d.ders.created;
  const son = d.zaman.length ? d.zaman[d.zaman.length - 1].t + 10 : null;
  const t1 = Math.max(d.ders.ended ?? son ?? t0 + 60, ...d.spans.map((s) => s.t_end ?? 0), t0 + 10);
  const X = (t) => pad.l + ((t - t0) / (t1 - t0)) * iw, Y = (v) => pad.t + ih - (v / 100) * ih;
  const mats = new Map(d.materyaller.map((m) => [m.id, m]));
  ctx.font = "11px system-ui, sans-serif";
  // materyal şeritleri
  for (const s of d.spans) {
    const m = mats.get(s.material_id), x0 = X(s.t_start), x1 = X(s.t_end ?? t1);
    ctx.globalAlpha = 0.14; ctx.fillStyle = kindOf(m?.kind).color; ctx.fillRect(x0, pad.t, x1 - x0, ih); ctx.globalAlpha = 1;
    ctx.save(); ctx.beginPath(); ctx.rect(x0, pad.t, x1 - x0, ih); ctx.clip();
    ctx.fillStyle = kindOf(m?.kind).color; ctx.fillText(m ? m.name : "?", x0 + 4, pad.t + 12); ctx.restore();
  }
  // ızgara
  ctx.strokeStyle = cssVar("var(--border)"); ctx.fillStyle = cssVar("var(--muted)"); ctx.lineWidth = 1;
  for (const v of [0, 25, 50, 75, 100]) {
    const y = Y(v); ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke(); ctx.fillText(v, 8, y + 4);
  }
  for (let i = 0; i <= 5; i++) {
    const t = t0 + ((t1 - t0) * i) / 5, s = mmss(t - t0), tw = ctx.measureText(s).width;
    ctx.fillText(s, Math.min(Math.max(X(t) - tw / 2, pad.l), w - pad.r - tw), h - 6);
  }
  // çizgiler (kutu ortası; değer yoksa ya da kutu atlanmışsa çizgi kesilir)
  for (const [key, col] of [["dikkat", "var(--c-att)"], ["enerji", "var(--c-en)"]]) {
    ctx.strokeStyle = cssVar(col); ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.beginPath();
    let onceki = null;
    for (const z of d.zaman) {
      const v = z[key];
      if (v == null) { onceki = null; continue; }
      const x = X(z.t + 5), y = Y(v);
      onceki != null && z.t - onceki <= 10 ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      onceki = z.t;
    }
    ctx.stroke();
  }
  // duygu şeridi
  const ey = pad.t + ih + 6, eh = 12;
  for (const z of d.zaman) {
    const top = Object.values(z.duygular).reduce((a, b) => a + b, 0);
    if (!top) continue;
    let y = ey; const x0 = X(z.t), x1 = X(z.t + 10);
    for (const k of Object.keys(EMO).concat(Object.keys(z.duygular).filter((k) => !EMO[k]))) {
      const c = z.duygular[k]; if (!c) continue;
      const hh = (eh * c) / top;
      ctx.fillStyle = EMO[k] ? cssVar(EMO[k].color) : "#999"; ctx.fillRect(x0, y, Math.max(1, x1 - x0), hh); y += hh;
    }
  }
  // olaylar: konu/bitiş dikey çizgi, diğerleri işaret
  for (const o of d.olaylar) {
    const x = X(o.t);
    if (o.kind === "topic" || o.kind === "end") {
      ctx.strokeStyle = cssVar("var(--muted)"); ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t + ih); ctx.stroke(); ctx.setLineDash([]);
      continue;
    }
    if (!olayGorunur(o)) continue;
    if (OLAY[o.kind].sinif) {   // 14.12: sınıf geneli gönderim: renkli kesik çizgi
      ctx.strokeStyle = OLAY[o.kind].color; ctx.globalAlpha = 0.5; ctx.setLineDash([2, 4]);
      ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t + ih); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    }
    isaret(ctx, OLAY[o.kind], x, 12);
  }
  canvas._tl = { t0, t1, X, pad, iw, d };
}
function isaret(ctx, s, x, y) {
  ctx.fillStyle = s.color; ctx.beginPath();
  if (s.sekil === "ucgen") { ctx.moveTo(x - 5, y - 5); ctx.lineTo(x + 5, y - 5); ctx.lineTo(x, y + 4); }
  else if (s.sekil === "kare") ctx.rect(x - 4, y - 4, 8, 8);
  else if (s.sekil === "elmas") { ctx.moveTo(x, y - 6); ctx.lineTo(x + 5, y); ctx.lineTo(x, y + 6); ctx.lineTo(x - 5, y); }
  else ctx.arc(x, y, 4.5, 0, Math.PI * 2);
  ctx.fill();
}

let _tip = null;
function ipucu(html, ev) {
  if (!_tip) { _tip = document.createElement("div"); _tip.className = "tip"; document.body.append(_tip); }
  if (!html) { _tip.style.display = "none"; return; }
  _tip.innerHTML = html; _tip.style.display = "block";
  const r = _tip.getBoundingClientRect();
  _tip.style.left = Math.min(ev.clientX + 12, innerWidth - r.width - 8) + "px";
  _tip.style.top = ev.clientY + 14 + "px";
}
function zamanIpucu(canvas, adOf) {
  canvas.onmouseleave = () => ipucu(null);
  canvas.onmousemove = (ev) => {
    const tl = canvas._tl; if (!tl) return;
    const x = ev.offsetX; if (x < tl.pad.l || x > tl.pad.l + tl.iw) return ipucu(null);
    const t = tl.t0 + ((x - tl.pad.l) / tl.iw) * (tl.t1 - tl.t0);
    const z = tl.d.zaman.find((q) => t >= q.t && t < q.t + 10);
    const sp = tl.d.spans.find((s) => t >= s.t_start && t < (s.t_end ?? tl.t1));
    const m = sp && tl.d.materyaller.find((q) => q.id === sp.material_id);
    const yakin = tl.d.olaylar.filter((o) => olayGorunur(o) && Math.abs(tl.X(o.t) - x) < 6);
    let s = `<b>${mmss(t - tl.t0)}</b> · ${m ? esc(kindOf(m.kind).label + ": " + m.name) : "materyal seçili değil"}<br>`;
    s += z ? `dikkat ${val(z.dikkat, fix1)} · enerji ${val(z.enerji, fix1)} · n=${z.n} örnek (10 sn)` : "bu aralıkta örnek yok";
    for (const o of yakin) { const dt = olayDetay(o); s += `<br>${OLAY[o.kind].label}${o.sid ? " · " + esc(adOf(o.sid)) : ""}${dt ? ": " + esc(dt) : ""}`; }
    ipucu(s, ev);
  };
}

// ---------------------------------------------------------------- ham örnekler (CSV) ve fiksasyon
function csvAyristir(text) {
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; }
      else f += c;
    } else if (c === '"') q = true;
    else if (c === ",") { row.push(f); f = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(f); rows.push(row); row = []; f = "";
    } else f += c;
  }
  if (f || row.length) { row.push(f); rows.push(row); }
  return rows;
}
const _ham = new Map();
// /api/admin/csv?tur=ham → [{sid, t, mid, att, en, emo, face, cal, coarse, share, pts, gaze}] (yalnız okunur, önbellekli)
function hamOrnekler(code) {
  if (!_ham.has(code)) {
    const p = aapiResp(`csv?tur=ham&code=${enc(code)}`).then((r) => r.text()).then((txt) => {
      const satir = csvAyristir(txt.replace(/^﻿/, ""));
      const bas = satir.shift() || [], ix = Object.fromEntries(bas.map((k, i) => [k, i]));
      const ham = (s) => (/^'[=+\-@\t\r]/.test(s) ? s.slice(1) : s);
      const sayi = (s) => { if (s === "" || s == null) return null; const v = +s; return Number.isFinite(v) ? v : null; };
      const js = (s) => { if (!s) return null; try { return JSON.parse(s); } catch { return null; } };
      return satir.filter((r) => r.length >= bas.length).map((r) => ({
        sid: ham(r[ix.ogrenci]), t: +r[ix.t], mid: sayi(r[ix.material_id]), att: sayi(r[ix.attention]),
        en: sayi(r[ix.energy]), emo: r[ix.emotion] || null, face: sayi(r[ix.face]), cal: sayi(r[ix.gaze_cal]) === 1,
        coarse: sayi(r[ix.coarse]) === 1, share: js(r[ix.share]), pts: js(r[ix.mat_pts]), gaze: js(r[ix.gaze]) }));
    });
    p.catch(() => _ham.delete(code));
    _ham.set(code, p);
  }
  return _ham.get(code);
}
// yonetim._ozet ile aynı tanım: yalnız kalibreli ve dolu share'li örnekler; share'de materyal yoksa 0
function bakmaPct(rows) {
  const b = [];
  for (const r of rows) if (r.cal && r.share && typeof r.share === "object" && Object.keys(r.share).length) b.push(r.share.materyal || 0);
  return { v: b.length ? Math.round((100 * b.reduce((x, y) => x + y, 0)) / b.length) : null, n: b.length };
}

const _ogr = new Map();
const ogrenciVeri = (code, sid) => {
  const k = code + "/" + sid;
  if (!_ogr.has(k)) { const p = aapi(`ogrenci?code=${enc(code)}&sid=${enc(sid)}`); p.catch(() => _ogr.delete(k)); _ogr.set(k, p); }
  return _ogr.get(k);
};
const _fiks = new Map();
// Fiksasyonlar (GL.ivt, I-VT 30°/s, 80–400 ms) tam ekran bakış örneklerinden; piksel = pencere oranı × kurulumdaki pencere boyutu.
// Derece dönüşümü tahmindir (GL.DEG_PER_PX). Pencere boyutu kaydı olmayan öğrenci hesaba girmez (pencereYok).
// Dönen: { list: [{sid, mid, start(ms), dur}], ogrenci: Set(hesaplanan sid), pencereYok: [sid] }
function fiksasyonlar(code) {
  if (_fiks.has(code)) return _fiks.get(code);
  const p = (async () => {
    const rows = await hamOrnekler(code);
    const bySid = new Map();
    for (const r of rows) if (r.cal && Array.isArray(r.gaze) && r.gaze.length) (bySid.get(r.sid) || bySid.set(r.sid, []).get(r.sid)).push(r);
    const out = { list: [], ogrenci: new Set(), pencereYok: [] };
    for (const [sid, rs] of bySid) {
      const I = ogrenciIvt(rs, (await ogrenciVeri(code, sid)).kurulumlar);
      if (!I) { out.pencereYok.push(sid); continue; }
      for (const f of I.fix) out.list.push({ sid, mid: f.mid, start: f.start, dur: f.dur });
      out.ogrenci.add(sid);
    }
    return out;
  })();
  p.catch(() => _fiks.delete(code));
  _fiks.set(code, p);
  return p;
}
// Tek öğrencinin ham satırlarından (yalnız kalibreli, tam ekran bakışlı) I-VT. fiksasyonlar() ve öğrenci veri grafiği aynı kuralı kullanır.
// Segment: pencere boyutu ya da materyal değişince ya da 250 ms'den uzun boşlukta kesilir (fiksasyon materyal sınırını aşmaz).
// Dönen: { fix: [{mid,start,end,dur}], sac: [{start,end,dur}] | null, sacHz, segs: [[[tm, px, py, mid], …], …] } ya da pencere kaydı yoksa null.
// Fiksasyonlar GazeLab kuralıyla 400 ms'den uzunsa parçalara bölünür: sayı "I-VT parçası" sayısıdır.
// Sakkad (iki fiksasyon arası ≤ maxSacc ms) ancak örnek aralığı yeterince kısaysa ölçülebilir: bir segmentte 2 × medyan aralık > maxSacc ise
// sac = null ("ölçülemez"; ~10 Hz'de I-VT süzgeci hız tepesini 150 ms'den uzun yayar, 0 sakkad ölçüm değil yapı gereğidir).
function ogrenciIvt(rows, kurulumlar) {
  const kur = (kurulumlar || []).map((k) => ({ t: k.t, m: /^(\d+)x(\d+)$/.exec(k.setup?.pencere || "") })).filter((k) => k.m);
  if (!kur.length) return null;
  const boyut = (t) => { let s = kur[0]; for (const k of kur) if (k.t <= t) s = k; return [+s.m[1], +s.m[2]]; };
  const rs = rows.filter((r) => r.cal && Array.isArray(r.gaze) && r.gaze.length).sort((a, b) => a.t - b.t);
  const out = { fix: [], sac: [], sacHz: null, segs: [] }, araliklar = [];
  let olcumsuz = false;
  let seg = [], onceki = null, wh = null;
  const bitir = () => {
    if (seg.length) out.segs.push(seg);
    if (seg.length >= 3) {
      const I = GL.ivt(seg), mid = seg[0][3];
      for (const f of I.fixations) out.fix.push({ mid, start: f.start, end: f.end, dur: f.dur });
      const d = seg.slice(1).map((p, i) => p[0] - seg[i][0]).sort((x, y) => x - y), md = d[d.length >> 1];
      araliklar.push(...d);
      if (2 * md > I.opts.maxSacc) olcumsuz = true;
      // GL.ivt sakkadı: ardışık iki fiksasyon arası, 0 < süre ≤ maxSacc (aynı koşul; sayısı I.saccades ile aynı)
      for (let k = 1; k < I.fixations.length; k++) {
        const a = I.fixations[k - 1], b = I.fixations[k], dur = b.start - a.end;
        if (dur > 0 && dur <= I.opts.maxSacc) out.sac.push({ start: a.end, end: b.start, dur });
      }
    }
    seg = [];
  };
  for (const r of rs) {
    const b = boyut(r.t);
    if (!wh || b[0] !== wh[0] || b[1] !== wh[1] || (seg.length && seg[seg.length - 1][3] !== r.mid)) { bitir(); wh = b; onceki = null; }
    for (const g of r.gaze) {
      const tm = r.t * 1000 + g[0];
      if (onceki != null && (tm - onceki > 250 || tm < onceki)) bitir();
      seg.push([tm, g[1] * wh[0], g[2] * wh[1], r.mid]); onceki = tm;
    }
  }
  bitir();
  if (araliklar.length) { araliklar.sort((x, y) => x - y); const md = araliklar[araliklar.length >> 1]; if (md > 0) out.sacHz = 1000 / md; }
  if (olcumsuz) out.sac = null;
  return out;
}
// Bakış hızı (°/s, tahmin): GL.ivt'nin içindeki hesapla aynı (noiseWin ms medyan süzgeç, piksel × GL.DEG_PER_PX / sn).
function hizSerisi(seg) {
  const n = seg.length, half = GL.IVT_DEFAULTS.noiseWin / 2, fx = [], fy = [];
  const med = (a) => { a.sort((p, q) => p - q); const m = a.length >> 1; return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; };
  let a = 0, b = 0;
  for (let i = 0; i < n; i++) {
    while (b < n && seg[b][0] <= seg[i][0] + half) b++;
    while (seg[a][0] < seg[i][0] - half) a++;
    const w = seg.slice(a, b); fx[i] = med(w.map((p) => p[1])); fy[i] = med(w.map((p) => p[2]));
  }
  const out = [];
  for (let i = 1; i < n; i++) {
    const dt = (seg[i][0] - seg[i - 1][0]) / 1000;
    if (dt > 0) out.push([seg[i][0], (Math.hypot(fx[i] - fx[i - 1], fy[i] - fy[i - 1]) * GL.DEG_PER_PX) / dt]);
  }
  return out;
}
const FIKS_PARCA = "Fiksasyon sayısı “I-VT parçası” sayısıdır: GazeLab kuralıyla 400 ms'den uzun fiksasyon eşit parçalara bölünür.";
function fiksOzet(list) {
  return { n: list.length, ort: list.length ? Math.round(list.reduce((a, f) => a + f.dur, 0) / list.length) : null,
           ogr: new Set(list.map((f) => f.sid)).size };
}

// ---------------------------------------------------------------- görünüm 1: dersler
// ---------------------------------------------------------------- onay / bakış testi / cihaz (gerçek kayıttan)
const BAKIS_AD = { baslamadi: "başlamadı", suruyor: "sürüyor", bitti: "bitti", bitmedi: "bitmedi", durdu: "durdu" };
const onayHtml = (o) => (o && o.var ? `${tarih(o.t)}${o.surum ? ` · ${esc(o.surum)}` : ""}` : '<span style="color:#d64545;font-weight:600">onay yok</span>');
const bakisHtml = (b) => (b ? `${BAKIS_AD[b.durum] || esc(b.durum)}${b.deneme ? `<span class="n">${b.deneme} deneme</span>` : ""}` : YOK);
const glHtml = (b) => (b && b.gl_acc != null ? `${fix1(b.gl_acc)} px` : YOK);
const ramS = (v) => (v == null ? null : `≈${v} GB`);
const camS = (c) => (c.kameraCozunurluk ? c.kameraCozunurluk + (c.kameraFpsAyar != null ? `@${c.kameraFpsAyar}` : "") : null);
function cihazMetin(c) {
  if (!c) return null;
  const p = [[c.tarayici, c.tarayiciSurum].filter(Boolean).join(" "), c.isletimSistemi, c.cekirdek != null ? `${c.cekirdek} çekirdek` : null,
             ramS(c.bellekGB), c.gpu, camS(c)].filter(Boolean);
  return p.length ? p.join(" · ") : null;
}
const cihazHtml = (c) => { const m = cihazMetin(c); return m ? `<span class="small">${esc(m)}</span>` : YOK; };
const csvHucre = (v) => { v = v == null ? "" : String(v); return /^[=+\-@\t\r]/.test(v) ? "'" + v : v; };
function csvMetin(satirlar) {
  const q = (v) => { v = csvHucre(v); return /[",\n\r;]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; };
  return "\ufeff" + satirlar.map((r) => r.map(q).join(",")).join("\n");
}
function metinIndir(metin, ad) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([metin], { type: "text/csv;charset=utf-8" }));
  a.download = ad; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

// 09.12: ortak tablo düzeni (dersler, ders sayfası, kalibrasyon): başlığa tıklayınca sıralama, TABLO_N satırlık sayfalar.
// Sıralama değeri hücrenin data-v'si (tarih gibi) ya da metnin başındaki sayı, yoksa metin; "veri yok"/"—" her zaman sonda.
// class="ek" satırlar (açılan ayrıntı) bir önceki satıra bağlıdır, onunla birlikte taşınır. Durum sayfa yeniden çizilince korunur.
const TABLO_N = 50, TABLO_DURUM = {};
function hucreDeger(td) {
  const v = td.dataset ? td.dataset.v : undefined;
  if (v != null && v !== "") { const n = Number(v); return Number.isFinite(n) ? n : v; }
  const t = String(td.textContent || "").trim();
  if (!t || t === "—" || /^(veri yok|hesaplan|seçilmedi|gösterilmedi|kodsuz)/.test(t)) return null;
  const m = t.match(/^[%~≈]?\s*(-?\d+(?:[.,]\d+)?)/);
  return m ? Number(m[1].replace(",", ".")) : t;
}
function degerKarsilastir(a, b, yon) {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  if (typeof a === "number" && typeof b === "number") return (a - b) * yon;
  return String(a).localeCompare(String(b), "tr", { numeric: true }) * yon;
}
function tabloDuzen(tbl, ad) {
  if (!tbl || !tbl.rows.length) return;
  const D = (TABLO_DURUM[ad] ||= { s: null, yon: 1, sayfa: 0 });
  const bas = tbl.rows[0], th = [...bas.cells], gruplar = [];
  for (const r of [...tbl.rows].slice(1)) {
    if (r.classList.contains("ek") && gruplar.length) gruplar[gruplar.length - 1].push(r); else gruplar.push([r]);
  }
  if (gruplar.length === 1 && gruplar[0][0].cells.length === 1) return;   // tek "kayıt yok" satırı
  const kont = document.createElement("div");
  kont.className = "sayfala";
  (tbl.closest(".tbl") || tbl).after(kont);
  const ciz = () => {
    const G = gruplar.slice();
    if (D.s != null) G.sort((x, y) => degerKarsilastir(x[0].cells[D.s] ? hucreDeger(x[0].cells[D.s]) : null, y[0].cells[D.s] ? hucreDeger(y[0].cells[D.s]) : null, D.yon));
    const n = Math.max(1, Math.ceil(G.length / TABLO_N));
    D.sayfa = Math.min(Math.max(D.sayfa, 0), n - 1);
    const govde = bas.parentNode;
    G.forEach((g, i) => { const gor = i >= D.sayfa * TABLO_N && i < (D.sayfa + 1) * TABLO_N; for (const r of g) { r.style.display = gor ? "" : "none"; govde.appendChild(r); } });
    th.forEach((h, i) => (h.dataset.ok = D.s === i ? (D.yon > 0 ? " ▲" : " ▼") : ""));
    kont.innerHTML = n > 1 ? `<button class="btn sm" data-sf="-1" ${D.sayfa ? "" : "disabled"}>‹ Önceki</button>
      <span class="muted small">Sayfa ${D.sayfa + 1} / ${n} · ${D.sayfa * TABLO_N + 1}–${Math.min(G.length, (D.sayfa + 1) * TABLO_N)} / ${G.length} satır</span>
      <button class="btn sm" data-sf="1" ${D.sayfa < n - 1 ? "" : "disabled"}>Sonraki ›</button>` : `<span class="muted small">${G.length} satır</span>`;
    kont.querySelectorAll("[data-sf]").forEach((b) => (b.onclick = () => { D.sayfa += +b.dataset.sf; ciz(); }));
  };
  th.forEach((h, i) => { h.style.cursor = "pointer"; if (!h.title) h.title = "Sırala"; h.onclick = () => { D.yon = D.s === i ? -D.yon : 1; D.s = i; D.sayfa = 0; ciz(); }; });
  ciz();
}

const FILTRE = { ara: "", bas: "", bit: "", tur: "", ogretmen: "" };
async function viewDersler(_p, live) {
  const q = new URLSearchParams();
  if (FILTRE.ara) q.set("ara", FILTRE.ara);
  if (FILTRE.ogretmen) q.set("ogretmen", FILTRE.ogretmen);
  const ogretmenler = await aapi("ogretmenler");
  if (FILTRE.bas) q.set("bas", new Date(FILTRE.bas + "T00:00:00").getTime() / 1000);
  if (FILTRE.bit) q.set("bit", new Date(FILTRE.bit + "T23:59:59").getTime() / 1000);
  const liste = await aapi("dersler?" + q);
  if (!live()) return;
  const turOk = (d) => !FILTRE.tur || (FILTRE.tur === "insan" ? d.n_insan > 0 : FILTRE.tur === "yz" ? d.n_yz > 0 : d.n_insan > 0 && d.n_yz > 0);
  const goster = liste.filter(turOk);
  APP.innerHTML = `
    <div class="head"><h1>Dersler</h1><div class="muted small">Kalıcı kayda yazılmış dersler (demo öğrenciler hariç). Satıra tıklayınca ders açılır.</div></div>
    <form class="card filters" id="filt">
      <div class="grow"><label for="fAra">Ad / konu / kod</label><input id="fAra" value="${esc(FILTRE.ara)}" placeholder="ara…"></div>
      <div><label for="fBas">Başlangıç tarihi</label><input id="fBas" type="date" value="${esc(FILTRE.bas)}"></div>
      <div><label for="fBit">Bitiş tarihi</label><input id="fBit" type="date" value="${esc(FILTRE.bit)}"></div>
      <div><label for="fOgr">Öğretmen</label><select id="fOgr"><option value="">Hepsi</option><option value="-">Öğretmeni seçilmemiş</option>
        ${ogretmenler.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("")}</select></div>
      <div><label for="fTur">Materyal türü</label><select id="fTur">
        <option value="">Hepsi</option><option value="insan">İnsan materyali olan</option>
        <option value="yz">YZ materyali olan</option><option value="ikisi">İkisi de olan</option></select></div>
      <div class="row"><button class="btn primary">Uygula</button><button class="btn" type="button" id="fSifir">Temizle</button></div>
    </form>
    <div class="card"><div class="tbl"><table id="dersTbl">
      <tr>${thIp("Tarih", "Dersin oluşturulduğu (öğretmenin başlattığı) an.")}${thIp("Bitiş", "Öğretmenin dersi bitirdiği an; kayıt yoksa “bitiş kaydı yok”.")}
        ${thIp("Ders", "Ders adı ve ders kodu.")}${thIp("Öğretmen", "Dersi başlatırken listeden seçilen öğretmen.")}${thIp("Konu", "Öğretmenin girdiği konu.")}
        ${thIp("Süre", "Başlangıçtan bitişe dakika; bitiş kaydı yoksa son örneğe kadar.")}${thIp("Öğrenci", "Derse kayıtlı öğrenci sayısı (demo öğrenciler hariç).")}
        ${thIp("Kamera açan", "Kamerasını açan (en az bir kurulum kaydı gönderen) öğrenci sayısı.")}${thIp("Bakış testi biten", "Bakış testini bitiren öğrenci sayısı.")}
        ${thIp("Materyal", "Derste tanımlı materyal sayısı; parantezde insan / YZ materyali sayısı.")}
        ${thIp("Ort. dikkat", "Dersteki bütün 2 sn örneklerin dikkat ortalaması. " + ACK.dikkat)}
        ${thIp("Kalibreli örnek", "Bakışı iyi kalibreli 2 sn örneklerin tüm örneklere oranı (%).")}</tr>
      ${goster.map((d) => `<tr class="click" data-code="${esc(d.code)}">
        <td class="num" data-v="${d.created ?? ""}">${tarih(d.created)}</td>
        <td class="num" data-v="${d.ended ?? ""}">${d.ended != null ? tarih(d.ended) : '<span class="yok">bitiş kaydı yok</span>'}</td>
        <td><b>${esc(d.name || "—")}</b> <span class="muted small">${esc(d.code)}</span>${d.bitmedi ? ' <span class="pill" title="Bitiş kaydı yok; süre son örneğe göre">bitmedi</span>' : ""}</td>
        <td>${d.teacher_name ? esc(d.teacher_name) : '<span class="yok">seçilmedi</span>'}</td>
        <td>${esc(d.topic || "—")}</td>
        <td class="num">${val(d.sure_dk, (v) => fix1(v) + " dk")}</td>
        <td class="num">${d.n_ogrenci}</td>
        <td class="num">${d.n_kamerali ?? YOK}</td><td class="num">${d.n_bakis_bitti ?? YOK}</td>
        <td class="num">${d.n_materyal} <span class="muted small">(<span style="color:${KIND.insan.color}">İnsan ${d.n_insan}</span> / <span style="color:${KIND.yz.color}">YZ ${d.n_yz}</span>)</span></td>
        <td class="num" style="color:${levelColor(d.ort_dikkat)}">${ol(d.ort_dikkat, d.n_ogrenci, fix1, "öğr.")}</td>
        <td class="num">${ol(d.kalibreli_pct, d.n_ogrenci, pctF, "öğr.")}</td></tr>`).join("")}
    </table></div>
    ${goster.length ? "" : `<div class="muted" style="padding:14px 4px">${liste.length ? "Filtreye uyan ders yok." : "Kayıtlı ders yok."}</div>`}
    <div class="note">Ort. dikkat: tüm öğrencilerin 2 sn örneklerinin ortalaması. Kalibreli örnek: bakışı iyi kalibreli örneklerin yüzdesi (kaba/kalibresiz örnekler bakış ölçülerine girmez).</div></div>`;
  $("#fTur").value = FILTRE.tur;
  $("#fOgr").value = FILTRE.ogretmen;
  $("#filt").onsubmit = (e) => {
    e.preventDefault();
    Object.assign(FILTRE, { ara: $("#fAra").value.trim(), bas: $("#fBas").value, bit: $("#fBit").value, tur: $("#fTur").value, ogretmen: $("#fOgr").value });
    route();
  };
  $("#fSifir").onclick = () => { Object.assign(FILTRE, { ara: "", bas: "", bit: "", tur: "", ogretmen: "" }); route(); };
  APP.querySelectorAll("tr[data-code]").forEach((tr) => (tr.onclick = () => (location.hash = "#ders/" + enc(tr.dataset.code))));
  tabloDuzen(APP.querySelector("#dersTbl"), "dersler");
}

// ---------------------------------------------------------------- 14.12: sayfa ısısı, HSEmotion, bakış durumu, etkileşimler
const HSE_AD = { Anger: "😠 Öfke", Contempt: "😒 Küçümseme", Disgust: "🤢 İğrenme", Fear: "😨 Korku", Happiness: "😊 Mutluluk", Neutral: "😐 Nötr", Sadness: "😢 Üzüntü", Surprise: "😮 Şaşkınlık" };   // teacher.js HSE_AD ile aynı
const BAKIS_DURUM_AD = { model_yok: "kalibrasyon yok", ekran_degisti: "ekran değişti", takip_yok: "bakış takibi başlamadı", kaba: "kalibrasyon zayıf",
  pencere_kucuk: "pencere çok küçük", yer_olculmedi: "sayfanın ekrandaki yeri ölçülmedi", aktif: "aktif" };   // yonetim.BAKIS_DURUM_AD ile aynı
const ACK_YENI = {
  sayfaIsi: "Materyalden bağımsız: iyi kalibreli örneklerin sayfa izi (tam ekran bakış, pencereye göre oran) noktalarından 32×18 ızgara. Yalnız sayfa içi (0 ≤ x < 1, 0 ≤ y < 1) noktalar ısıya girer; dışındakiler “sayfa dışı” olarak ayrıca sayılır.",
  hse: "HSEmotion: öğrencinin tarayıcısında yüz görüntüsünden 8 sınıflı duygu tahmini (en olası sınıf) ve valence (olumsuz −1 → olumlu +1) / arousal (sakin −1 → uyarılmış +1). Yalnız ölçüm gelen 2 sn örnekler; tahmindir.",
  bakisDurum: "Öğrencinin tarayıcısının her 2 sn örnekte bildirdiği bakış durumu (14.12'den itibaren kaydedilir; öncesi “kayıt yok”, tahmin edilmez). Yüzde = o durumdaki örnek / durumu kayıtlı örnek.",
};
const isaretli2 = (v) => (v == null ? YOK : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
// Genel (sayfa) bakış ısısı kartı (tuval + özet); çizim: sayfaIsiCiz
function sayfaIsiKart(z, id, kapsam, ogrSay) {
  return `<div class="mat-grid"><div class="card"><h3>${ip("Genel (sayfa) bakış ısısı", ACK_YENI.sayfaIsi)}</h3>
      <canvas id="${id}" class="big"></canvas>
      <div class="note">${esc(kapsam)} Sayfa = öğrencinin tarayıcı penceresi (16:9 çerçeveye çizilir; gerçek pencere oranı öğrenciye göre değişir). Materyal ısılarından ayrıdır: materyal gösterilmese de görünür.</div></div>
    <div class="card"><h3>Özet</h3><dl class="ozet">
      ${satir(ip("Sayfa içi nokta", "Isıya giren (0 ≤ x < 1, 0 ≤ y < 1) bakış noktası sayısı."), z ? String(z.nokta) : YOK)}
      ${satir(ip("Sayfa dışı", "Sayfa (pencere) sınırı dışına düşen noktaların payı; n = toplam nokta."), z ? ol(z.disari_pct, z.nokta + z.disari, pctF, "nokta") : YOK)}
      ${ogrSay ? satir(ip("Öğrenci", "En az bir bakış noktası olan öğrenci."), z ? String(z.n_ogr) : YOK) : ""}
    </dl></div></div>`;
}
function sayfaIsiCiz(id, z) {
  const c = document.getElementById(id);
  if (c) cizMateryal(c, { grid: duzIsi(z?.isi), bosYazi: "sayfa (pencere)" });
}
function hseKart(h, kapsam) {
  if (!h) return `<div class="card"><h3>${ip("HSEmotion", ACK_YENI.hse)}</h3><p>${YOK} <span class="muted small">— ${esc(kapsam)}: HSEmotion ölçümü yok.</span></p></div>`;
  const sira = Object.keys(h.sayi).sort((a, b) => h.sayi[b] - h.sayi[a] || a.localeCompare(b));
  return `<div class="card"><h3>${ip("HSEmotion", ACK_YENI.hse)} <span class="muted small">— ${esc(kapsam)}</span></h3>
    <dl class="ozet ozet-gen">
      ${satir(ip("Ölçüm", "HSEmotion sonucu olan 2 sn örnek; öğr. = ölçümü olan öğrenci."), `${h.n} örnek${nTag(h.n_ogr, "öğr.")}`)}
      ${satir(ip("En sık sınıf", "Örneklerde en sık en olası sınıf."), h.baskin ? esc(HSE_AD[h.baskin] || h.baskin) : YOK)}
      ${satir(ip("Ort. valence", "Olumsuz (−1) → olumlu (+1); örnek ortalaması."), `${isaretli2(h.valence)}${nTag(h.n_va, "örnek")}`)}
      ${satir(ip("Ort. arousal", "Sakin (−1) → uyarılmış (+1); örnek ortalaması."), `${isaretli2(h.arousal)}${nTag(h.n_va, "örnek")}`)}
    </dl>
    <div class="tbl" style="margin-top:10px"><table class="hseTbl"><tr>${thIp("Sınıf", "HSEmotion'ın en olası sınıfı.")}${thIp("Pay", "Bu sınıfın en olası olduğu örneklerin payı (%).")}${thIp("Örnek", "Örnek sayısı.")}</tr>
      ${sira.map((k) => `<tr><td>${esc(HSE_AD[k] || k)}</td><td class="num">%${h.yuzde[k]}</td><td class="num">${h.sayi[k]}</td></tr>`).join("")}</table></div>
    <div class="note">Pay yuvarlanmıştır (toplam %100 olmayabilir). Duygu şeridi (face-api ifadeleri) ayrı bir ölçümdür.</div></div>`;
}
function bakisDurumHtml(b) {
  const eski = (k) => (k ? ` <span class="muted small">(${k} örnekte kayıt yok)</span>` : "");
  if (!b || !b.n) return `<span class="yok">kayıt yok</span>${eski(b && b.kayitsiz)}`;
  const sira = Object.keys(b.sayi).sort((x, y) => b.sayi[y] - b.sayi[x] || x.localeCompare(y));
  return sira.map((k) => `${esc(BAKIS_DURUM_AD[k] || k)} %${b.yuzde[k]}`).join(" · ") + nTag(b.n, "örnek") + eski(b.kayitsiz);
}
// ders sayfası öğrenci tablosu: bakış verisi olmayan öğrencide en sık neden (aktif dışı); kayıt yoksa "kayıt yok"
function bakisNeden(s) {
  if (s.bakis_nokta > 0) return '<span class="muted small">bakış var</span>';
  const b = s.bakis_durum;
  if (!b || !b.n) return '<span class="yok">kayıt yok</span>';
  if (!b.en_sik_neden) return `aktif${nTag(b.n, "örnek")}`;
  const k = b.en_sik_neden;
  return `${esc(BAKIS_DURUM_AD[k] || k)} %${b.yuzde[k]}${nTag(b.n, "örnek")}`;
}
const NASIL_AD = { el: "el işaretiyle", tik: "tıklayarak", bas: "baş hareketiyle" };
function etkilesimKart(E, ogrenciler, ad, rel) {
  const S = E.sorular, D = E.dikkat, T = E.tepki;
  const sorular = S.length ? `<div class="tbl"><table id="pollTbl"><tr>${thIp("Zaman", ACK.zamanRel + " Sorunun gönderildiği an.")}${thIp("Soru", "Öğretmenin evet/hayır sorusu.")}
      ${thIp("Evet", "Öğrenci başına son cevap (öğrenci cevabını değiştirebilir).")}${thIp("Hayır", "Öğrenci başına son cevap.")}
      ${thIp("Baş hareketiyle", "Son cevabı baş hareketiyle (evet: aşağı-yukarı, hayır: sağa-sola) verilen: evet / hayır.")}${thIp("Tıklamayla", "Son cevabı düğmeyle verilen: evet / hayır.")}
      ${thIp("Cevap kaydı", "Bütün cevap olayları (değiştirilen cevaplar dahil).")}</tr>
    ${S.map((p) => `<tr><td class="num" data-v="${p.t ?? ""}">${p.t == null ? YOK : rel(p.t)}</td><td>${p.text == null ? '<span class="yok">soru kaydı yok</span>' : esc(p.text)}</td>
      <td class="num">${p.evet}</td><td class="num">${p.hayir}</td><td class="num">${p.bas.evet} / ${p.bas.hayir}</td><td class="num">${p.tik.evet} / ${p.tik.hayir}</td><td class="num">${p.cevap_olay}</td></tr>`).join("")}
    </table></div>` : `<p>${YOK} <span class="muted small">— bu derste evet/hayır sorusu yok.</span></p>`;
  const dikkat = D.gonderim || D.kayit ? `<dl class="ozet ozet-gen">
      ${satir(ip("Gönderim", "Öğretmenin sınıfa gönderdiği dikkat yoklaması sayısı."), String(D.gonderim))}
      ${satir(ip("Cevap oranı", "Öğrencilerden gelen yoklama kayıtlarında (cevapsız = 20 sn içinde cevap yok, dahil) evet/hayır cevabının payı; n = kayıt. Kayıt göndermeyen (çevrimdışı) öğrenci sayılmaz."), ol(D.cevap_pct, D.kayit, pctF, "kayıt"))}
      ${satir(ip("Evet oranı", "Cevaplananlar içinde “evet, dersteydi” payı; n = cevap."), ol(D.evet_pct, D.evet + D.hayir, pctF, "cevap"))}
      ${satir(ip("Ort. cevap süresi", "Cevaplanan yoklamalarda sorudan cevaba geçen süre."), D.ort_ms == null ? YOK : fix1(D.ort_ms / 1000) + " sn")}
    </dl>` : `<p>${YOK} <span class="muted small">— bu derste dikkat yoklaması yok.</span></p>`;
  const tepki = T.n ? `<p>${Object.entries(T.sayi).sort((a, b) => b[1] - a[1]).map(([e, n]) => `${esc(e)} ${esc(TEPKI_ANLAM[e] || "")} <b>${n}</b>`).join(" · ")}
      <br><span class="muted small">${Object.entries(T.nasil).map(([h, n]) => `${esc(NASIL_AD[h] || h)} ${n}`).join(" · ") || "nasıl gönderildiği kayıtlı değil"}</span></p>`
    : `<p>${YOK} <span class="muted small">— bu derste tepki yok.</span></p>`;
  const sat = ogrenciler.map((s) => { const o = E.ogrenci[s.sid] || {}; const n = (k) => o[k] || 0;
    return `<tr><td><b>${esc(ad(s.sid))}</b></td><td class="num">${n("yardim")}</td><td class="num">${n("yardim_goruldu")}</td><td class="num">${n("uygunsuz")}</td>
      <td class="num">${n("poll_answer")}</td><td class="num">${n("dikkat_cevap")}</td><td class="num">${n("reaction")}</td></tr>`; }).join("");
  return `<div class="card"><h3>Etkileşimler</h3>
    <h4>Evet/hayır soruları</h4>${sorular}
    <h4>Dikkat yoklaması</h4>${dikkat}
    <h4>Tepkiler</h4>${tepki}
    <h4>Öğrenci başına</h4>${ogrenciler.length ? `<div class="tbl"><table id="etkOgrTbl"><tr>${thIp("Öğrenci", "Öğrencinin adı (“Adları gizle” açıksa kod).")}
      ${thIp("Yardım işareti", "Kamerada algılanan yardım işareti (otomatik algılama, yanlış olabilir).")}${thIp("Öğretmen gördü", "Öğretmenin yardım işaretine “Gördüm” demesi.")}
      ${thIp("Uygunsuz el hareketi", "Kamerada algılanan uygunsuz el hareketi (otomatik algılama, yanlış olabilir); olay sayısı.")}
      ${thIp("Evet/hayır cevabı", "Cevap olayı sayısı (değiştirilen cevaplar dahil).")}${thIp("Dikkat yoklaması", "Yoklama kaydı sayısı (cevapsız dahil).")}${thIp("Tepki", "Gönderilen tepki sayısı.")}</tr>
      ${sat}</table></div>` : `<p>${YOK}</p>`}
    <div class="note">Olay kaydından (14.12'den önceki derslerde bu etkileşimler yoktu; oralarda 0 = kayıt yok). Yardım işareti ve uygunsuz el hareketi öğretmen panelindeki öğrenci ayrıntısında gösterilmez; burada araştırmacı için öğrenci adıyla.</div></div>`;
}

// ---------------------------------------------------------------- görünüm 2: ders
let _esik = null;
async function viewDers([code], live) {
  const [d, esik] = await Promise.all([aapi(`ders?code=${enc(code)}`), _esik || aapi("kalite_esik")]);
  const an = new Date();
  _esik = esik;
  if (!live()) return;
  if (d.ders.ended == null) onbellekTemizle(d.ders.code);
  const L = d.ders, ad = adlar(d.ogrenciler);
  const t1 = L.ended ?? (d.zaman.length ? d.zaman[d.zaman.length - 1].t + 10 : null);
  const el = {}, sohbet = {};
  for (const o of d.olaylar) {
    if (!o.sid) continue;
    if (o.kind === "hand" && o.data?.up) el[o.sid] = (el[o.sid] || 0) + 1;
    if (o.kind === "chat") sohbet[o.sid] = (sohbet[o.sid] || 0) + 1;
  }
  APP.innerHTML = `
    <div class="head"><div class="muted small"><a href="#dersler">Dersler</a> / ${esc(L.code)}</div>
      <div class="row" style="justify-content:space-between;flex-wrap:wrap"><h1>${esc(L.name || L.code)}</h1>
        <button class="btn sm" id="dCsvHam" title="Bu dersin tüm 2 sn örnekleri (bakış, bölge payları, kurulum dışı)">CSV (ham)</button></div>
      <div class="muted small">${tarih(L.created)} · süre ${t1 != null ? mmss(t1 - L.created) + " (dk:sn)" : "veri yok"}${L.ended == null ? ' · <span class="pill">bitmedi (süre son örneğe göre)</span>' : ""}
        · veri anı: ${saatS(an)} · Konu: ${esc(L.topic || "—")} · ${d.ogrenciler.length} öğrenci · ${d.materyaller.length} materyal</div></div>
    <div class="card">
      <div class="row" style="justify-content:space-between;flex-wrap:wrap;margin-bottom:8px">
        <h3 style="margin:0">Zaman çizelgesi — sınıf ortalaması (10 sn kutular)</h3>
        <div class="legend"><span style="--c:var(--c-att)">Dikkat</span><span style="--c:var(--c-en)">Enerji</span>
          ${Object.entries(KIND).map(([, k]) => `<span style="--c:${k.color}">${k.label} materyali</span>`).join("")}
          ${Object.values(OLAY).map((s) => `<span style="--c:${s.color}">${s.label}</span>`).join("")}</div></div>
      <canvas id="tl"></canvas>
      <div class="legend" style="margin-top:6px">Duygu şeridi: ${Object.values(EMO).map((e) => `<span style="--c:${e.color}">${e.label}</span>`).join("")}</div>
      ${d.zaman.length ? "" : '<div class="note">Bu derste örnek yok (çizgiler: veri yok).</div>'}
    </div>
    <div class="card"><h3>Materyaller</h3><div class="tbl"><table id="matTbl">
      <tr>${thIp("Tür", "Materyal türü: insan, YZ ya da diğer (öğretmenin tanımladığı).")}${thIp("Materyal", "Materyal adı; tıklayınca materyal sayfası açılır.")}
        ${thIp("Ekranda", "Öğretmenin “şimdi bu” kayıtlarına göre materyalin ekranda kaldığı toplam süre (dk:sn).")}
        ${thIp("Materyale bakma", ACK.bakma + " n = ortalamaya en az bir örnekle katılan öğrenci.")}
        ${thIp("Ort. dikkat", "Materyal ekrandayken alınan 2 sn örneklerin dikkat ortalaması (n = örnek). " + ACK.dikkat)}
        ${thIp("Baskın duygu", "Materyal ekrandayken. " + ACK.duygu)}
        ${thIp("Fiksasyon (I-VT parçası, tahmin)", ACK.fiks + " n = hesaba giren öğrenci.")}
        ${thIp("Isı haritası", "Yalnız iyi kalibreli örneklerin materyal üzerindeki bakış noktalarının yoğunluğu.")}</tr>
      ${d.materyaller.map((m) => `<tr class="click" data-mat="${m.id}">
        <td>${kindChip(m.kind)}</td><td><a href="#materyal/${enc(L.code)}/${m.id}">${esc(m.name)}</a></td>
        <td class="num">${m.sure_sn ? mmss(m.sure_sn) : '<span class="yok">gösterilmedi</span>'}</td>
        <td class="num">${ol(m.bakma_pct, m.n_bakma, pctF, "öğr.")}</td>
        <td class="num" style="color:${levelColor(m.ort_dikkat)}">${ol(m.ort_dikkat, m.n_ornek, fix1, "örnek")}</td>
        <td>${emoS(m.baskin_duygu)}</td>
        <td class="num" data-fiks="${m.id}"><span class="muted small">hesaplanıyor…</span></td>
        <td><canvas class="mini" data-isi="${m.id}"></canvas></td></tr>`).join("")}
    </table></div>
    ${d.materyaller.length ? "" : '<div class="muted" style="padding:10px 4px">Bu derste materyal tanımlanmamış.</div>'}
    <div class="note">Materyale bakma ve ısı haritası yalnız iyi kalibreli öğrencilerden (materyale bakma n = ortalamaya en az bir örnekle katılan öğrenci). Fiksasyon: sayı · ortalama süre,
      tam ekran bakış örneklerinden I-VT (30°/s, 80–400 ms); piksel→derece dönüşümü tahmindir, konum materyal üzerine eşlenmez. ${FIKS_PARCA}<span id="pYok"></span></div></div>
    <div class="card"><h3>Öğrenciler</h3><div class="tbl"><table id="ogrTbl">
      <tr>${thIp("Öğrenci", "Öğrencinin adı (“Adları gizle” açıksa katılımcı kodu ya da kodsuz-N).")}${thIp("Kod", "Kalıcı katılımcı kodu; yeni kayıtlar kodsuzdur.")}
        ${thIp("Kalite", ACK.kalite)}${thIp("Son kal. hatası", ACK.kalHata)}${thIp("Kamerada", ACK.kamerada + " n = öğrencinin 2 sn örnek sayısı.")}
        ${thIp("Kalibreli", ACK.kalibreli)}${thIp("Örnekleme", ACK.hz)}
        ${thIp("Ort. dikkat", ACK.dikkat)}${thIp("Baskın duygu", ACK.duygu)}
        ${thIp("Materyale bakma", "Öğrencinin ham örneklerinden (CSV ham): kalibreli ve bölge payı dolu örneklerde materyal bölgesi payının ortalaması (%); n = örnek.")}
        ${thIp("✋", "Öğrencinin el kaldırma sayısı (olay kaydı, yalnız kaldırma).")}${thIp("Sohbet", "Öğrencinin gönderdiği sohbet mesajı sayısı.")}
        ${thIp("KVKK onayı", ACK.onay)}${thIp("Bakış testi", ACK.bakisTesti)}${thIp("GazeLab doğruluğu", ACK.gl)}
        ${thIp("Aktarılan model", ACK.model)}${thIp("Cihaz", "Öğrencinin son kurulum kaydından cihaz özeti: tarayıcı, işletim sistemi, çekirdek, RAM, GPU, kamera.")}
        ${thIp("Bakış yok: en sık neden", ACK_YENI.bakisDurum + " Yalnız hiç bakış noktası olmayan öğrencide: “aktif” dışındaki en sık durum ve payı.")}</tr>
      ${d.ogrenciler.map((s) => { const k = s.kalite; return `<tr class="click" data-sid="${esc(s.sid)}">
        <td><b>${esc(ad(s.sid))}</b></td><td>${s.participant_code ? esc(s.participant_code) : '<span class="muted small">kodsuz</span>'}</td>
        <td>${kaliteRozet(k.not)}</td>
        <td class="num">${val(k.kal_hata, (v) => Math.round(v) + " px")}</td>
        <td class="num">${ol(k.kamerada_pct, s.n_ornek, pctF, "örnek")}</td>
        <td class="num">${ol(k.kalibreli_pct, s.n_ornek, pctF, "örnek")}</td>
        <td class="num">${val(k.hz, (v) => fix1(v) + " Hz")}</td>
        <td class="num" style="color:${levelColor(s.ort_dikkat)}">${ol(s.ort_dikkat, s.n_ornek, fix1, "örnek")}</td>
        <td>${emoS(s.baskin_duygu)}</td>
        <td class="num" data-bakma="${esc(s.sid)}"><span class="muted small">hesaplanıyor…</span></td>
        <td class="num">${el[s.sid] || 0}</td><td class="num">${sohbet[s.sid] || 0}</td>
        <td class="num">${onayHtml(s.onay)}</td><td>${bakisHtml(s.bakis)}</td><td class="num">${glHtml(s.bakis)}</td>
        <td>${s.bakis && s.bakis.model ? esc(s.bakis.model) : YOK}</td><td>${cihazHtml(s.cihaz)}</td><td>${bakisNeden(s)}</td></tr>`; }).join("")}
    </table></div>
    ${d.ogrenciler.length ? "" : '<div class="muted" style="padding:10px 4px">Bu derse kayıtlı (demo olmayan) öğrenci yok.</div>'}
    <div class="note">${esikNotu(esik)}</div></div>
    ${sayfaIsiKart(d.sayfa_isi, "sayfaIsi", "Dersin bütün öğrencileri, bütün ders (materyal ekranda olsun olmasın).", true)}
    ${hseKart(d.hse, "sınıf geneli")}
    ${etkilesimKart(d.etkilesim, d.ogrenciler, ad, (t) => mmss(t - L.created))}`;
  $("#dCsvHam").onclick = () => csvIndir("ham", L.code).catch((e) => { if (!(e instanceof Yetkisiz)) toast(e.message); });

  const tl = $("#tl");
  const ciz = () => {
    cizZaman(tl, d);
    sayfaIsiCiz("sayfaIsi", d.sayfa_isi);
    d.materyaller.forEach((m) => gorselYukle(L.code, m).then((img) => {
      const c = APP.querySelector(`canvas[data-isi="${m.id}"]`);
      if (c && live()) cizMateryal(c, { grid: duzIsi(m.isi), img, kucuk: true });
    }));
  };
  ciz(); onResize = ciz;
  zamanIpucu(tl, ad);
  APP.querySelectorAll("tr[data-mat]").forEach((tr) => (tr.onclick = (e) => { if (e.target.tagName !== "A") location.hash = `#materyal/${enc(L.code)}/${tr.dataset.mat}`; }));
  APP.querySelectorAll("tr[data-sid]").forEach((tr) => (tr.onclick = () => (location.hash = `#ogrenci/${enc(L.code)}/${enc(tr.dataset.sid)}`)));
  tabloDuzen(APP.querySelector("#matTbl"), "ders_mat");
  tabloDuzen(APP.querySelector("#ogrTbl"), "ders_ogr");
  tabloDuzen(APP.querySelector("#pollTbl"), "ders_poll");
  tabloDuzen(APP.querySelector("#etkOgrTbl"), "ders_etk");

  // ham örneklerden ek ölçüler (öğrenci materyale bakma %, materyal fiksasyonları): sayfa açıldıktan sonra
  const hata = (sel) => APP.querySelectorAll(sel).forEach((c) => (c.innerHTML = '<span class="yok">hesaplanamadı</span>'));
  hamOrnekler(L.code).then((rows) => {
    if (!live()) return;
    for (const s of d.ogrenciler) {
      const c = APP.querySelector(`td[data-bakma="${CSS.escape(s.sid)}"]`), b = bakmaPct(rows.filter((r) => r.sid === s.sid));
      if (c) c.innerHTML = ol(b.v, b.n, pctF, "örnek");
    }
  }).catch((e) => { if (!(e instanceof Yetkisiz)) hata("td[data-bakma]"); });
  fiksasyonlar(L.code).then((F) => {
    if (!live()) return;
    for (const m of d.materyaller) {
      const c = APP.querySelector(`td[data-fiks="${m.id}"]`), z = fiksOzet(F.list.filter((f) => f.mid === m.id));
      if (c) c.innerHTML = z.n ? `${z.n} · ${z.ort} ms${nTag(z.ogr, "öğr.")}` : `${YOK}${nTag(0, "öğr.")}`;
    }
    if (F.pencereYok.length) $("#pYok").textContent = ` Pencere boyutu yok: ${F.pencereYok.length} öğrenci (fiksasyona girmedi).`;
  }).catch((e) => { if (!(e instanceof Yetkisiz)) hata("td[data-fiks]"); });
}
function esikNotu(esik) {
  const i = esik.iyi, o = esik.orta;
  return `Kalite notu (yalnız filtre ve uyarı içindir, veri silmez): <b>iyi</b> = kamerada ≥%${i.kamerada}, kalibreli ≥%${i.kalibreli},
    örnekleme ≥${i.hz} Hz ve son kalibrasyon hatası ≤${i.hata} px (hata kaydı yoksa bu koşula bakılmaz); <b>orta</b> = kamerada ≥%${o.kamerada}, kalibreli ≥%${o.kalibreli};
    geri kalanı <b>düşük</b>. Örnekleme: kalibreli 2 sn örneklerdeki tam ekran bakış noktası / saniye.`;
}
function kaliteRozet(n) {
  const c = { iyi: "var(--good)", orta: "var(--warn)", "düşük": "var(--bad)" }[n];
  return c ? `<span class="pill" style="color:${c}">${esc(n)}</span>` : YOK;
}

// ---------------------------------------------------------------- görünüm 3: materyal
const MAT_SEC = { key: "", sid: "", mod: "isi" };
async function viewMateryal([code, idS], live) {
  const id = +idS;
  const d = await aapi(`ders?code=${enc(code)}`);
  const an = new Date();
  if (!live()) return;
  if (d.ders.ended == null) onbellekTemizle(d.ders.code);
  const m = d.materyaller.find((x) => x.id === id);
  if (!m) { APP.innerHTML = `<div class="card">Materyal bulunamadı. <a href="#ders/${enc(code)}">Derse dön</a></div>`; return; }
  const L = d.ders, ad = adlar(d.ogrenciler);
  APP.innerHTML = `
    <div class="head"><div class="muted small"><a href="#dersler">Dersler</a> / <a href="#ders/${enc(L.code)}">${esc(L.name || L.code)}</a> / materyal</div>
      <h1>${kindChip(m.kind)} ${esc(m.name)}</h1>
      <div class="muted small">veri anı: ${saatS(an)}${L.ended == null ? ' · <span class="pill">bitmedi</span>' : ""}</div></div>
    <div class="mat-grid">
      <div class="card">
        <div class="opts">
          <label>Öğrenci <select id="mSid"><option value="">Tüm öğrenciler</option></select></label>
          <span><label><input type="radio" name="veri" value="tum" checked> Tüm bakış noktaları</label>
            <label title="Materyal üzerindeki noktalar zaman damgasız saklanıyor; fiksasyonlar materyal üzerinde konumlanamaz. Fiksasyon sayısı yanda (tam ekran)."
              style="opacity:.55"><input type="radio" name="veri" value="fiks" disabled> Fiksasyonlar (konum verisi yok)</label></span>
          <span><label><input type="radio" name="mod" value="isi"> Isı haritası</label><label><input type="radio" name="mod" value="sis"> Sis</label></span>
        </div>
        <canvas id="big" class="big"></canvas>
        <div class="range" id="aralik"><span>Başlangıç</span><input type="range" id="rBas"><span id="rBasT" class="num">—</span>
          <span>Bitiş</span><input type="range" id="rBit"><span id="rBitT" class="num">—</span></div>
        <div class="note" id="mNot"></div>
      </div>
      <div class="card"><h3>Özet (seçime göre)</h3><dl class="ozet" id="ozet"><dt>Yükleniyor…</dt><dd></dd></dl></div>
    </div>`;
  if (MAT_SEC.key !== code + "/" + id) Object.assign(MAT_SEC, { key: code + "/" + id, sid: "" });
  APP.querySelector(`input[name=mod][value=${MAT_SEC.mod}]`).checked = true;
  const big = $("#big");
  cizMateryal(big, { img: null });
  const [img, rows, F] = await Promise.all([gorselYukle(code, m), hamOrnekler(code),
    fiksasyonlar(code).catch((e) => { if (e instanceof Yetkisiz) throw e; return null; })]);
  if (!live()) return;
  const mr = rows.filter((r) => r.mid === id);
  const sids = [...new Set(mr.map((r) => r.sid))];
  const kalSid = new Set(mr.filter((r) => r.cal).map((r) => r.sid));
  $("#mSid").innerHTML += sids.map((s) => `<option value="${esc(s)}">${esc(ad(s))}${kalSid.has(s) ? "" : " (kalibre değil — bakış verisi yok)"}</option>`).join("");
  if (sids.includes(MAT_SEC.sid)) $("#mSid").value = MAT_SEC.sid; else MAT_SEC.sid = "";
  const ts = mr.map((r) => r.t), tMin = ts.length ? Math.min(...ts) : 0, tMax = ts.length ? Math.max(...ts) : 0;
  const rb = $("#rBas"), re = $("#rBit");
  for (const r of [rb, re]) { r.min = tMin; r.max = tMax; r.step = 2; r.disabled = !ts.length; }
  rb.value = tMin; re.value = tMax;
  const rel = (t) => mmss(t - L.created);

  const guncelle = () => {
    let a = +rb.value, b = +re.value; if (a > b) [a, b] = [b, a];
    $("#rBasT").textContent = ts.length ? rel(a) : "—"; $("#rBitT").textContent = ts.length ? rel(b) : "—";
    const secili = mr.filter((r) => r.t >= a && r.t <= b && (!MAT_SEC.sid || r.sid === MAT_SEC.sid));
    const kal = secili.filter((r) => r.cal), dis = secili.filter((r) => !r.cal);
    const I = isiIzgara(kal), bk = bakmaPct(secili);
    cizMateryal(big, { grid: I.grid, img, mod: MAT_SEC.mod });
    const ogrS = new Set(secili.map((r) => r.sid)), kalS = new Set(kal.map((r) => r.sid));
    const disS = [...ogrS].filter((s) => !kalS.has(s));
    let fx = null;
    if (F) fx = fiksOzet(F.list.filter((f) => f.mid === id && f.start >= (a - 2) * 1000 && f.start <= b * 1000 && (!MAT_SEC.sid || f.sid === MAT_SEC.sid)));
    const sat = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;
    $("#ozet").innerHTML =
      sat(ip("Aralık (ders saati)", "Kaydırıcılarla seçilen aralık, ders başından dk:sn."), ts.length ? `${rel(a)} – ${rel(b)}` : YOK) +
      sat(ip("Ekranda kalma (tüm ders)", "Öğretmenin “şimdi bu” kayıtlarına göre materyalin ekranda kaldığı toplam süre (aralıktan bağımsız)."), m.sure_sn ? mmss(m.sure_sn) : '<span class="yok">gösterilmedi</span>') +
      sat(ip("Öğrenci", "Aralıkta bu materyal sırasında örneği olan öğrenci; n = iyi kalibreli örneği olan öğrenci."), `${ogrS.size}${nTag(kalS.size, "kalibreli")}`) +
      sat(ip("2 sn örnek", ACK.ornek + " n = iyi kalibreli olanlar."), `${secili.length}${nTag(kal.length, "kalibreli")}`) +
      sat(ip("Isı haritası noktası", "İyi kalibreli örneklerin materyal üzerindeki bakış noktası sayısı."), I.nokta ? String(I.nokta) : YOK) +
      sat(ip("Materyale bakma", ACK.bakma + " n = örnek."), ol(bk.v, bk.n, pctF, "örnek")) +
      sat(ip("Ort. dikkat", ACK.dikkat), ol(ortalama(secili.map((r) => r.att)), secili.filter((r) => r.att != null).length, fix1, "örnek")) +
      sat(ip("Ort. enerji", ACK.enerji), ol(ortalama(secili.map((r) => r.en)), secili.filter((r) => r.en != null).length, fix1, "örnek")) +
      sat(ip("Baskın duygu", ACK.duygu), `${emoS(baskin(secili.map((r) => r.emo)))}${nTag(secili.filter((r) => r.emo).length, "örnek")}`) +
      sat(ip("Fiksasyon (I-VT parçası, tahmin)", ACK.fiks + " Başlangıcı aralıkta olan fiksasyonlar."), fx == null ? '<span class="yok">hesaplanamadı</span>' : fx.n ? `${fx.n} · ort. ${fx.ort} ms${nTag(fx.ogr, "öğr.")}` : `${YOK}${nTag(0, "öğr.")}`);
    $("#mNot").innerHTML = `Isı haritası ve bakış ölçüleri yalnız iyi kalibreli örneklerden. ` +
      (dis.length ? `Dışarıda kalan: ${dis.length} örnek (kalibresiz ya da kaba kalibrasyon)${disS.length ? `, ${disS.length} öğrencinin hiç bakış verisi yok` : ""}. ` : "") +
      (img ? "Noktalar görselin içerik alanına eşlenir." : m.hasImage ? "Görsel yüklenemedi; boş 16:9 tuval." : "Bu materyalin görseli yok; boş 16:9 tuval.") +
      " Fiksasyon sayısı tam ekran bakıştan I-VT ile; derece dönüşümü tahmin. " + FIKS_PARCA +
      (F && F.pencereYok.length ? ` Pencere boyutu yok: ${F.pencereYok.length} öğrenci (fiksasyona girmedi).` : "");
  };
  guncelle();
  onResize = guncelle;
  rb.oninput = re.oninput = guncelle;
  $("#mSid").onchange = (e) => { MAT_SEC.sid = e.target.value; guncelle(); };
  APP.querySelectorAll("input[name=mod]").forEach((r) => (r.onchange = () => { MAT_SEC.mod = r.value; guncelle(); }));
}

// ---------------------------------------------------------------- görünüm 4: öğrenci
const OGR = { sekme: "kalite", mid: null, mod: "isi" };
const SEKMELER = [["kalite", "Kalite"], ["grafik", "Veri grafiği"], ["isi", "Isı haritası"], ["kurulum", "Kurulum"], ["cihaz", "Cihaz ve kalibrasyon"], ["olaylar", "Olaylar"]];
const OLAY_AD = { hand: "El", lower_hand: "El indirildi (öğretmen)", chat: "Sohbet", reaction: "Tepki", alert: "Uyarı",
                  topic: "Konu", material: "Materyal", end: "Ders bitti",
                  // 14.12: etkileşim olayları
                  parmak: "Parmakla sayı", poll_answer: "Evet/hayır cevabı", poll: "Evet/hayır sorusu", yardim: "Yardım işareti",
                  yardim_goruldu: "Yardım işareti: öğretmen gördü", uygunsuz: "Uygunsuz el hareketi", dikkat_soru: "Dikkat yoklaması",
                  dikkat_cevap: "Dikkat yoklaması cevabı" };
const satir = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;

async function viewOgrenci([code, sid], live) {
  const [d, esik] = await Promise.all([aapi(`ders?code=${enc(code)}`), _esik || aapi("kalite_esik")]);
  _esik = esik;
  if (!live()) return;
  if (d.ders.ended == null) onbellekTemizle(d.ders.code);
  const [o, rows] = await Promise.all([ogrenciVeri(d.ders.code, sid), hamOrnekler(d.ders.code)]);
  const an = new Date();
  if (!live()) return;
  const L = d.ders, ad = adlar(d.ogrenciler), K = o.kalite, pc = o.bilgi.participant_code;
  const mine = rows.filter((r) => r.sid === sid), kal = mine.filter((r) => r.cal);
  const G = {
    L, o, mine, kal, mats: new Map(d.materyaller.map((m) => [m.id, m])), spans: d.spans,
    I: o.bakis.length ? ogrenciIvt(mine, o.kurulumlar) : null,
    rel: (t) => mmss(t - L.created),
  };
  APP.innerHTML = `
    <div class="head"><div class="muted small"><a href="#dersler">Dersler</a> / <a href="#ders/${enc(L.code)}">${esc(L.name || L.code)}</a> / öğrenci</div>
      <h1>${esc(ad(sid))} ${kaliteRozet(K.not)}</h1>
      <div class="muted small">${pc ? "Katılımcı kodu " + esc(pc) : "kodsuz (karşılaştırmada eşleştirmeye girmez)"} · derse giriş ${tarih(o.bilgi.joined)}
        · ${o.ornekler.length} örnek (2 sn) · veri anı: ${saatS(an)}${L.ended == null ? ' · <span class="pill">bitmedi</span>' : ""}</div></div>
    <div class="tabs" role="tablist">${SEKMELER.map(([k, t]) => `<button type="button" data-s="${k}">${t}</button>`).join("")}</div>
    <div id="sekme"></div>`;
  const ac = (k) => {
    OGR.sekme = k; onResize = null; ipucu(null);
    APP.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.s === k));
    ({ kalite: sekmeKalite, grafik: sekmeGrafik, isi: sekmeIsi, kurulum: sekmeKurulum, cihaz: sekmeCihaz, olaylar: sekmeOlaylar })[k]($("#sekme"), G, esik, live);
  };
  APP.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => ac(b.dataset.s)));
  ac(SEKMELER.some(([k]) => k === OGR.sekme) ? OGR.sekme : "kalite");
}

function bakisOlayHtml(b) {
  if (!b) return YOK;
  if (b.hata) return `<span class="yok">okunamadı</span>`;
  if (!b.fiks) return `${YOK} <span class="muted small">(${b.nokta} bakış noktası)</span>`;
  return `${b.fiks_dk} fiksasyon/dk · medyan ${b.fiks_ms} ms · sürenin %${b.fiks_pay}'i · ${b.sicrama} sıçrama (medyan ${b.sicrama_px ?? "–"} px)
    <span class="muted small">(${b.sure_dk} dk, ${b.nokta} nokta, ~${b.hz ?? "?"} tahmin/sn)</span>`;
}
function basHtml(b) {   // 09.12: baş uyarıları (yonetim.bas_ozet); değer yoksa "veri yok"
  if (!b) return YOK;
  const f = b.fark || {}, d = (v, u) => (v == null ? "?" : `${v}${u}`);
  const tas = b.tasma_pct == null ? "alan dışı: veri yok" : `alan dışı %${b.tasma_pct} <span class="muted small">(n = ${b.tasma_n} örnek)</span>`;
  const fark = b.fark_n ? ` · sapma yaw ${d(f.yaw, "°")}, pitch ${d(f.pitch, "°")}, uzaklık ${d(f.dist, " cm")} <span class="muted small">(n = ${b.fark_n})</span>` : "";
  return tas + fark;
}
function sekmeKalite(el, G, esik) {
  const { o, kal } = G, K = o.kalite, n = o.ornekler.length;
  const ic = o.bakis.filter((p) => p[1] >= 0 && p[1] <= 1 && p[2] >= 0 && p[2] <= 1).length;
  const kalRows = o.kalibrasyonlar;
  el.innerHTML = `
    <div class="card"><h3>Kalite</h3><dl class="ozet ozet-gen">
      ${satir(ip("Kalite notu", ACK.kalite), kaliteRozet(K.not) + (K.kal_hata == null ? ' <span class="yok">kalibrasyon hatası: veri yok</span>' : ""))}
      ${satir(ip("Kamerada görünme", ACK.kamerada + " n = öğrencinin 2 sn örnek sayısı."), ol(K.kamerada_pct, n, pctF, "örnek"))}
      ${satir(ip("Kalibreli zaman", ACK.kalibreli), ol(K.kalibreli_pct, n, pctF, "örnek"))}
      ${satir(ip("Bakış pencere içinde", "İyi kalibreli örneklerdeki tam ekran bakış noktalarından pencere sınırı (0–1) içinde kalanların payı; n = nokta."), ol(o.bakis.length ? Math.round((100 * ic) / o.bakis.length) : null, o.bakis.length, pctF, "nokta"))}
      ${satir(ip("Örnekleme", ACK.hz), ol(K.hz, kal.length, (v) => fix1(v) + " Hz", "kalibreli örnek"))}
      ${satir(ip("Son kalibrasyon hatası", ACK.kalHata), val(K.kal_hata, (v) => Math.round(v) + " px"))}
      ${satir(ip("Kalibrasyon sayısı", "Bu derste ders sayfasından kaydedilen kalibrasyon raporu sayısı (aşağıdaki tablo)."), String(kalRows.length))}
      ${satir(ip("Fiksasyon / sıçrama (yaklaşık)", "Ders karelerindeki bakış tahmininden. Fiksasyon: bakış en az 200 ms boyunca 150 px'lik kutuda kaldı (I-DT). Sıçrama: art arda iki fiksasyon arası geçiş; px = merkezler arası uzaklığın medyanı. Bakış tahmini ~6-12 kare/sn ve hatası ~100 px olduğu için gerçek sakkadlar ölçülemez; değerler karşılaştırma içindir."), bakisOlayHtml(o.bakis_olay))}
      ${satir(ip("Bakış durumu (bakış neden gelmiyor)", ACK_YENI.bakisDurum), bakisDurumHtml(o.bakis_durum))}
      ${satir(ip("Baş uyarıları", "Yüz görülen ders örneklerinden (sekme görünürken). Alan dışı: baş, kalibrasyonda öğrenilen ekran alanının dışına taşıyor (09.12'den önceki derslerde kaydedilmez). Sapma: kalibrasyondaki baş duruşuna göre mutlak farkın medyanı; yaw/pitch derece, uzaklık cm."), basHtml(o.bas))}
    </dl>
    <div class="note">${esikNotu(esik)}${K.kal_hata == null && K.not === "iyi" ? " <b>Bu öğrencide kalibrasyon hatası kaydı yok; “iyi” notu hata koşuluna bakılmadan verildi.</b>" : ""}
      Bakış pencere içinde: iyi kalibreli örneklerdeki tam ekran bakış noktalarından pencere sınırı (0–1) içinde kalanların payı.
      Baş uyarıları: dersin 2 sn'lik ham ölçümlerinden; ölçüm yoksa “veri yok”.
      Fiksasyon/sıçrama: ders karelerindeki bakış tahmininden YAKLAŞIK; kare hızı düşük ve tahmin hatası ~100 px olduğu için tek tek sakkad ölçülmez.</div></div>
    <div class="card"><h3>Kalibrasyonlar</h3>${kalRows.length ? `<div class="tbl"><table id="oKalTbl">
      <tr>${KAL_SUTUN.map(([t, a]) => thIp(t, a)).join("")}</tr>
      ${kalRows.map((k) => { const r = k.report && typeof k.report === "object" ? k.report : {}; const num = (v) => (typeof v === "number" ? v : null);
        return `<tr><td class="num" data-v="${k.t}">${G.rel(k.t)}</td><td class="num">${val(num(r.acc), (v) => Math.round(v) + " px")}</td>
          <td class="num">${val(num(r.prec), (v) => Math.round(v) + " px")}</td><td class="num">${val(num(r.hit3), pctF)}</td>
          <td class="num">${val(num(r.deg), (v) => "~" + fix1(v) + "°")}</td>
          <td>${r.coarse === true ? '<span class="pill" style="color:var(--bad)">kaba — bakış kaydedilmez</span>' : r.coarse === false ? '<span class="pill" style="color:var(--good)">iyi</span>' : YOK}</td>
          <td>${r.yontem ? esc(r.yontem) : YOK}</td><td>${r.kamera ? esc(r.kamera) : YOK}</td></tr>`; }).join("")}
    </table></div>` : `<p>${YOK} <span class="muted small">— kalibrasyon kaydı yok; bu öğrencinin bakış ölçüleri hesaplanmaz.</span></p>`}
    <div class="note">Zaman: ders başından (dk:sn). Hata: kalibrasyon sonrası ölçülen ortalama/medyan uzaklık (px). Derece değerleri tahmindir.</div></div>`;
  tabloDuzen(el.querySelector("#oKalTbl"), "ogr_kal");
}
// 09.12: ders sayfası kalibrasyon raporu sütunları (gaze.js raporu; bakış testinden aktarılan modelde bakis_test.html raporu)
const KAL_SUTUN = [
  ["Zaman", ACK.zamanRel + " Raporun sunucuya ulaştığı an."],
  ["Hata", "Kalibrasyonun kendi doğrulamasında tahmin edilen bakış ile hedef nokta arası uzaklık, px. Yönteme göre: 9 rastgele doğrulama noktasında ortalama, ya da öğretilmeden önce ölçülen tıklama/kontrol noktalarında medyan."],
  ["Titreme", "Her doğrulama noktasında tahminlerin kendi ortalamalarından ortalama sapması, px (kesinlik). Yalnız 9 noktalı doğrulamada hesaplanır; diğer yöntemlerde veri yok."],
  ["3×3 isabet", "Tahminin hedefle aynı 3×3 ekran hücresine düşme oranı (%). %60'ın altı kaba moddur: bakış noktası kaydedilmez."],
  ["Derece (tahmin)", "Hatanın açı karşılığı: 55 cm uzaklık ve 96 dpi varsayımıyla (ölçüm değil)."],
  ["Durum", "iyi: 3×3 isabet ≥%60; kaba: altında, bu kalibrasyonla bakış noktası kaydedilmez."],
  ["Yöntem", "Raporda yazılıysa kalibrasyon yöntemi; eski/klasik raporlarda yok."],
  ["Kamera", "Kalibrasyon anındaki kamera görüntüsünün çözünürlüğü (genişlik×yükseklik)."],
];

// --- veri grafiği
const GR_PANEL = [["xy", 130], ["hiz", 80], ["fs", 16], ["mat", 16], ["att", 100], ["emo", 14], ["va", 70]];   // .og yüksekliği (admin.html) panellerle birlikte
const GR_PAD = { l: 100, r: 12, t: 8, b: 22 }, GR_ARA = 10;
const GR_RENK = { x: "#0f9d8a", y: "#a855f7", hiz: "#3b4252", fix: "#1f9d55", sac: "#d64545", val: "#e8790c", aro: "#2f6fdb" };
function grafikVeri(G) {
  const { o, I } = G;
  const ts = o.ornekler.map((r) => r[0]);
  const lo = [], hi = [];
  if (ts.length) { lo.push(ts[0] - 2); hi.push(ts[ts.length - 1]); }
  if (o.bakis.length) { lo.push(o.bakis[0][0] / 1000); hi.push(o.bakis[o.bakis.length - 1][0] / 1000); }
  if (!lo.length) return null;
  const tA = Math.min(...lo), tB = Math.max(...hi, tA + 10);
  const hiz = I ? I.segs.map(hizSerisi) : null;
  let vmax = 100;
  if (hiz) {
    const v = hiz.flat().map((p) => p[1]).sort((a, b) => a - b);
    if (v.length) vmax = Math.min(1000, Math.max(60, Math.ceil((v[Math.floor(v.length * 0.95)] * 1.3) / 50) * 50));
  }
  return { tA, tB, hiz, vmax };
}
function cizGrafik(canvas, G, V, sel) {
  const T = tuval(canvas); if (!T) return;
  const { ctx, w, h } = T, { o, I } = G, P = GR_PAD;
  const iw = w - P.l - P.r, X = (s) => P.l + ((s - V.tA) / (V.tB - V.tA)) * iw;
  const muted = cssVar("var(--muted)"), border = cssVar("var(--border)");
  ctx.font = "11px system-ui, sans-serif"; ctx.lineJoin = "round";
  const kutu = {}; let y = P.t;
  for (const [k, hh] of GR_PANEL) { kutu[k] = { y, h: hh }; y += hh + GR_ARA; }
  const yaz = (s, x, yy, c = muted) => { ctx.fillStyle = c; ctx.fillText(s, x, yy); };
  const sag = (s, yy, c = muted) => { ctx.textAlign = "right"; yaz(s, P.l - 4, yy, c); ctx.textAlign = "start"; };   // eksen değeri
  const yok = (k, s) => { const b = kutu[k]; ctx.fillStyle = muted; ctx.font = "italic 12px system-ui, sans-serif"; ctx.fillText(s, P.l + 8, b.y + b.h / 2 + 4); ctx.font = "11px system-ui, sans-serif"; };
  const cizgi = (pts, Y, kes, col, lw = 1.3) => {
    ctx.strokeStyle = col; ctx.lineWidth = lw; ctx.beginPath();
    let onceki = null;
    for (const [s, v] of pts) { const x = X(s), yy = Y(v); onceki != null && s - onceki <= kes ? ctx.lineTo(x, yy) : ctx.moveTo(x, yy); onceki = s; }
    ctx.stroke();
  };
  // seçim (arkada)
  if (sel) { ctx.fillStyle = "rgba(47,111,219,.10)"; ctx.fillRect(X(sel[0]), P.t, X(sel[1]) - X(sel[0]), y - GR_ARA - P.t); }
  // X / Y (%)
  let b = kutu.xy; const bxy = b, Yxy = (v) => bxy.y + bxy.h * (1 - (Math.min(120, Math.max(-20, v)) + 20) / 140);
  ctx.strokeStyle = border; ctx.lineWidth = 1;
  for (const v of [0, 50, 100]) { const yy = Yxy(v); ctx.beginPath(); ctx.moveTo(P.l, yy); ctx.lineTo(w - P.r, yy); ctx.stroke(); sag("%" + v, yy + 4); }
  yaz("X / Y (%)", 4, b.y + 12);
  if (o.bakis.length) {
    cizgi(o.bakis.map((p) => [p[0] / 1000, p[1] * 100]), Yxy, 0.25, GR_RENK.x);
    cizgi(o.bakis.map((p) => [p[0] / 1000, p[2] * 100]), Yxy, 0.25, GR_RENK.y);
  } else yok("xy", "veri yok — iyi kalibreli bakış örneği yok");
  // hız
  b = kutu.hiz; const bv = b, Yv = (v) => bv.y + bv.h * (1 - Math.min(v, V.vmax) / V.vmax);
  ctx.strokeStyle = border; ctx.beginPath(); ctx.moveTo(P.l, b.y + b.h); ctx.lineTo(w - P.r, b.y + b.h); ctx.stroke();
  yaz("Hız °/s", 4, b.y + 12); yaz("(tahmin)", 4, b.y + 25); sag(String(V.vmax), b.y + 10);
  if (V.hiz) {
    for (const s of V.hiz) cizgi(s.map(([tm, v]) => [tm / 1000, v]), Yv, 0.25, GR_RENK.hiz);
    const thr = GL.IVT_DEFAULTS.velThr;
    if (thr < V.vmax) { ctx.strokeStyle = GR_RENK.sac; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(P.l, Yv(thr)); ctx.lineTo(w - P.r, Yv(thr)); ctx.stroke(); ctx.setLineDash([]); sag(thr + " eşik", Yv(thr) + 4, GR_RENK.sac); }
  } else yok("hiz", o.bakis.length ? "veri yok — pencere boyutu kaydı yok" : "veri yok");
  // fiksasyon / sakkad şeridi
  b = kutu.fs; yaz(I && !I.sac ? "Fiksasyon" : "Fiks./sakkad", 4, b.y + 12);
  ctx.fillStyle = cssVar("var(--surface-2)"); ctx.fillRect(P.l, b.y, iw, b.h);
  if (I) {
    ctx.fillStyle = GR_RENK.fix; for (const f of I.fix) ctx.fillRect(X(f.start / 1000), b.y, Math.max(1, X(f.end / 1000) - X(f.start / 1000)), b.h);
    if (I.sac) { ctx.fillStyle = GR_RENK.sac; for (const s of I.sac) ctx.fillRect(X(s.start / 1000), b.y + 3, Math.max(1, X(s.end / 1000) - X(s.start / 1000)), b.h - 6); }
    else { ctx.textAlign = "right"; ctx.fillStyle = "rgba(0,0,0,.6)"; const tx = "sakkad: ölçülemez", tw = ctx.measureText(tx).width;
      ctx.fillRect(w - P.r - tw - 10, b.y + 1, tw + 8, b.h - 2); yaz(tx, w - P.r - 6, b.y + 12, "#fff"); ctx.textAlign = "start"; }
  } else yok("fs", "veri yok");
  // materyal şeridi
  b = kutu.mat; yaz("Materyal", 4, b.y + 12);
  ctx.fillStyle = cssVar("var(--surface-2)"); ctx.fillRect(P.l, b.y, iw, b.h);
  for (const s of G.spans) {
    const a = Math.max(s.t_start, V.tA), e = Math.min(s.t_end ?? V.tB, V.tB); if (e <= a) continue;
    const m = G.mats.get(s.material_id);
    ctx.fillStyle = kindOf(m?.kind).color; ctx.fillRect(X(a), b.y, X(e) - X(a), b.h);
    ctx.save(); ctx.beginPath(); ctx.rect(X(a), b.y, X(e) - X(a), b.h); ctx.clip(); yaz(m ? m.name : "?", X(a) + 4, b.y + 12, "#fff"); ctx.restore();
  }
  // dikkat / enerji
  b = kutu.att; const ba = b, Ya = (v) => ba.y + ba.h * (1 - v / 100);
  ctx.strokeStyle = border; ctx.lineWidth = 1;
  for (const v of [0, 50, 100]) { const yy = Ya(v); ctx.beginPath(); ctx.moveTo(P.l, yy); ctx.lineTo(w - P.r, yy); ctx.stroke(); sag(String(v), yy + 4); }
  yaz("Dikkat", 4, b.y + 12, cssVar("var(--c-att)")); yaz("Enerji", 4, b.y + 25, cssVar("var(--c-en)"));
  for (const [i, c] of [[1, "var(--c-att)"], [2, "var(--c-en)"]]) {
    const pts = o.ornekler.filter((r) => r[i] != null).map((r) => [r[0] - 1, r[i]]);
    cizgi(pts, Ya, 4.5, cssVar(c), 2);
  }
  // duygu
  b = kutu.emo; yaz("Duygu", 4, b.y + 11);
  for (const r of o.ornekler) {
    if (!r[3]) continue;
    ctx.fillStyle = EMO[r[3]] ? cssVar(EMO[r[3]].color) : "#999"; ctx.fillRect(X(r[0] - 2), b.y, Math.max(1, X(r[0]) - X(r[0] - 2)), b.h);
  }
  // 14.12: HSEmotion valence / arousal (−1…1), yalnız ölçüm olan örnekler
  b = kutu.va; const bh = b, Yh = (v) => bh.y + bh.h * (1 - (Math.min(1, Math.max(-1, v)) + 1) / 2);
  ctx.strokeStyle = border; ctx.lineWidth = 1;
  for (const v of [-1, 0, 1]) { const yy = Yh(v); ctx.beginPath(); ctx.moveTo(P.l, yy); ctx.lineTo(w - P.r, yy); ctx.stroke(); sag(String(v), yy + 4); }
  yaz("Valence", 4, b.y + 12, GR_RENK.val); yaz("Arousal", 4, b.y + 25, GR_RENK.aro); yaz("(HSE)", 4, b.y + 38);
  const hz = o.hse_zaman || [];
  if (hz.length) for (const [i, c] of [[1, GR_RENK.val], [2, GR_RENK.aro]]) cizgi(hz.filter((r) => r[i] != null).map((r) => [r[0] - 1, r[i]]), Yh, 4.5, c, 1.6);
  else yok("va", "veri yok — HSEmotion ölçümü yok");
  // zaman ekseni
  const yb = y - GR_ARA;
  for (let i = 0; i <= 6; i++) {
    const s = V.tA + ((V.tB - V.tA) * i) / 6, str = G.rel(s), tw = ctx.measureText(str).width;
    yaz(str, Math.min(Math.max(X(s) - tw / 2, P.l), w - P.r - tw), yb + 16);
  }
  if (sel) { ctx.strokeStyle = "#2f6fdb"; ctx.lineWidth = 1; for (const s of sel) { ctx.beginPath(); ctx.moveTo(X(s), P.t); ctx.lineTo(X(s), yb); ctx.stroke(); } }
  canvas._g = { iw, tA: V.tA, tB: V.tB };
}
const ayristirSure = (s) => {
  s = String(s).trim(); let m;
  if ((m = /^(\d+):([0-5]?\d)$/.exec(s))) return +m[1] * 60 + +m[2];
  return /^\d+(\.\d+)?$/.test(s) ? +s : null;
};
function sekmeGrafik(el, G, _e, live) {
  const V = grafikVeri(G);
  if (!V) { el.innerHTML = `<div class="card">${YOK} <span class="muted small">— bu öğrencinin hiç örneği yok.</span></div>`; return; }
  const { o, I, L } = G;
  el.innerHTML = `<div class="card">
    <div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px"><h3 style="margin:0">Veri grafiği</h3>
      <div class="legend"><span style="--c:${GR_RENK.x}">X (pencerenin %'si)</span><span style="--c:${GR_RENK.y}">Y (pencerenin %'si)</span>
        <span style="--c:${GR_RENK.hiz}">Hız (tahmin)</span><span style="--c:${GR_RENK.fix}">Fiksasyon</span><span style="--c:${GR_RENK.sac}">Sakkad</span>
        ${Object.values(KIND).map((k) => `<span style="--c:${k.color}">${k.label}</span>`).join("")}</div></div>
    <canvas id="og" class="og"></canvas>
    <div class="legend" style="margin-top:6px">Duygu: ${Object.values(EMO).map((e) => `<span style="--c:${e.color}">${e.label}</span>`).join("")}
      · HSEmotion: <span style="--c:${GR_RENK.val}">Valence</span><span style="--c:${GR_RENK.aro}">Arousal</span></div>
    <form class="secim" id="secF"><span class="muted small">Zaman aralığı (ders başından dk:sn; grafikte sürükleyerek de seçilir)</span>
      <label>Başlangıç <input id="sA" size="6" placeholder="0:00"></label><label>Bitiş <input id="sB" size="6" placeholder="0:00"></label>
      <button class="btn sm primary">Uygula</button><button class="btn sm" type="button" id="sTum">Tümü</button><span class="error" id="sErr"></span></form>
    <dl class="ozet ozet-gen" id="sOz"></dl>
    <div class="note">X/Y: tam ekran bakış, pencereye göre (0–100; pencere dışı −20…120 kırpılı), yalnız iyi kalibreli örnekler. Hız ve fiksasyon/sakkad:
      I-VT (GL.ivt: ${GL.IVT_DEFAULTS.velThr}°/s, ${GL.IVT_DEFAULTS.minFix}–${GL.IVT_DEFAULTS.maxFix} ms), piksel = pencere oranı × kurulumdaki pencere boyutu,
      derece = piksel × ${GL.DEG_PER_PX} (varsayım) → <b>tahmin</b>; hız ekseninin üstü kırpılı (${V.vmax}°/s).
      ${FIKS_PARCA} Aralık özeti: fiksasyon/sakkad başlangıcı aralıktaysa tüm süresi sayılır.
      ${I && !I.sac ? `Sakkad ölçülemez: örnekleme ~${I.sacHz ? Math.round(I.sacHz) : "?"} Hz; I-VT sakkad koşulu (≤${GL.IVT_DEFAULTS.maxSacc} ms) için ≥~${fix1(2000 / GL.IVT_DEFAULTS.maxSacc)} Hz gerekir.` : ""} Materyal şeridi: öğretmenin “şimdi bu” kayıtları. Dikkat/enerji/duygu: 2 sn örnekler. Valence/arousal: HSEmotion ölçümü olan 2 sn örnekler (−1…1, tahmin).</div></div>
    ${hseKart(o.hse, "bu öğrenci, bütün ders")}`;
  const cv = $("#og");
  const sacYok = () => `<span class="yok">ölçülemez</span> <span class="muted small">— örnekleme ~${I.sacHz ? Math.round(I.sacHz) : "?"} Hz; I-VT sakkad koşulu (≤${GL.IVT_DEFAULTS.maxSacc} ms) için ≥~${fix1(2000 / GL.IVT_DEFAULTS.maxSacc)} Hz gerekir</span>`;
  let sel = null;
  const ciz = () => cizGrafik(cv, G, V, sel);
  const ozet = () => {
    const [a, b] = sel || [V.tA, V.tB];
    $("#sA").value = G.rel(a); $("#sB").value = G.rel(b);
    const ic = (ms) => ms / 1000 >= a && ms / 1000 <= b;
    const nokta = o.bakis.filter((p) => ic(p[0])).length;
    const orn = o.ornekler.filter((r) => r[0] >= a && r[0] <= b);
    let fx = YOK, ort = YOK, sk = YOK;
    if (I) {
      const F = I.fix.filter((f) => ic(f.start)), S = I.sac ? I.sac.filter((s) => ic(s.start)) : null;
      fx = `${F.length}${nTag(nokta, "nokta")}`;
      ort = F.length ? `${Math.round(F.reduce((x, f) => x + f.dur, 0) / F.length)} ms${nTag(F.length, "fiks.")}` : `${YOK}${nTag(0, "fiks.")}`;
      sk = S ? `${S.length}${nTag(nokta, "nokta")}` : sacYok();
    }
    $("#sOz").innerHTML =
      satir(ip("Aralık", "Seçilen zaman aralığı, ders başından dk:sn; parantezde uzunluğu."), `${G.rel(a)} – ${G.rel(b)} (${mmss(b - a)})`) +
      satir(ip("Fiksasyon (I-VT parçası, tahmin)", ACK.fiks + " Başlangıcı aralıkta olanlar; n = aralıktaki bakış noktası."), fx) +
      satir(ip("Ort. fiksasyon süresi (tahmin)", "Aralıktaki fiksasyon parçalarının ortalama süresi, ms; n = fiksasyon."), ort) +
      satir(ip("Sakkad sayısı (tahmin)", "İki fiksasyon arası ≤ " + GL.IVT_DEFAULTS.maxSacc + " ms süren geçişler. Örnekleme bunun için çok seyrekse ölçülemez."), sk) +
      satir(ip("Bakış noktası", "Aralıktaki iyi kalibreli tam ekran bakış noktası sayısı."), nokta ? String(nokta) : YOK) +
      satir(ip("Ort. dikkat", ACK.dikkat), ol(ortalama(orn.map((r) => r[1])), orn.filter((r) => r[1] != null).length, fix1, "örnek")) +
      satir(ip("Ort. enerji", ACK.enerji), ol(ortalama(orn.map((r) => r[2])), orn.filter((r) => r[2] != null).length, fix1, "örnek")) +
      satir(ip("Baskın duygu", ACK.duygu), `${emoS(baskin(orn.map((r) => r[3])))}${nTag(orn.filter((r) => r[3]).length, "örnek")}`) +
      satir(ip("Ort. valence / arousal (HSE)", ACK_YENI.hse), (() => { const h = (o.hse_zaman || []).filter((r) => r[0] >= a && r[0] <= b);
        return h.length ? `${isaretli2(ortalama(h.map((r) => r[1])))} / ${isaretli2(ortalama(h.map((r) => r[2])))}${nTag(h.length, "örnek")}` : YOK; })()) +
      (I || !o.bakis.length ? "" : satir("Not", '<span class="yok">pencere boyutu kaydı yok: fiksasyon hesaplanamadı</span>'));
  };
  ciz(); ozet(); onResize = ciz;
  const sAt = (ev) => { const g = cv._g || { iw: 1, tA: V.tA, tB: V.tB }; return Math.min(V.tB, Math.max(V.tA, g.tA + ((ev.offsetX - GR_PAD.l) / g.iw) * (g.tB - g.tA))); };
  let surukle = null, bekle = false;
  cv.onmousedown = (ev) => { surukle = sAt(ev); };
  cv.onmousemove = (ev) => {
    if (surukle == null || bekle) return;
    const s = sAt(ev); sel = [Math.min(surukle, s), Math.max(surukle, s)];
    bekle = true; requestAnimationFrame(() => { bekle = false; if (live()) ciz(); });
  };
  const birak = (ev) => {
    if (surukle == null) return;
    const s = sAt(ev);
    sel = Math.abs(s - surukle) < ((V.tB - V.tA) / (cv._g?.iw || 1)) * 3 ? null : [Math.min(surukle, s), Math.max(surukle, s)];
    surukle = null; ciz(); ozet();
  };
  cv.onmouseup = birak; cv.onmouseleave = birak;
  $("#sTum").onclick = () => { sel = null; $("#sErr").textContent = ""; ciz(); ozet(); };
  $("#secF").onsubmit = (e) => {
    e.preventDefault();
    const a = ayristirSure($("#sA").value), b = ayristirSure($("#sB").value);
    if (a == null || b == null || b <= a) { $("#sErr").textContent = "dk:sn biçiminde, bitiş başlangıçtan sonra olmalı"; return; }
    $("#sErr").textContent = "";
    sel = [Math.max(V.tA, L.created + a), Math.min(V.tB, L.created + b)];
    if (sel[1] <= sel[0]) sel = null;
    ciz(); ozet();
  };
}

function sekmeIsi(el, G, _e, live) {
  const { L, mine, o } = G, mats = [...G.mats.values()];
  // 14.12: materyalden bağımsız sayfa ısısı (materyal yoksa da görünür)
  const sayfa = sayfaIsiKart(o.sayfa_isi, "oSayfa", "Bu öğrencinin bütün ders boyunca (materyal ekranda olsun olmasın) iyi kalibreli bakış noktaları.", false);
  const sayfaCiz = () => sayfaIsiCiz("oSayfa", o.sayfa_isi);
  if (!mats.length) { el.innerHTML = `<div class="card">${YOK} <span class="muted small">— bu derste materyal yok (materyal ısısı yok).</span></div>` + sayfa; sayfaCiz(); onResize = sayfaCiz; return; }
  const sayi = (id) => mine.filter((r) => r.mid === id).length;
  if (!G.mats.has(OGR.mid)) OGR.mid = (mats.find((m) => sayi(m.id)) || mats[0]).id;
  el.innerHTML = `<div class="mat-grid"><div class="card">
      <div class="opts"><label>Materyal <select id="oMat">${mats.map((m) => `<option value="${m.id}">${esc(kindOf(m.kind).label + ": " + m.name)} (${sayi(m.id)} örnek)</option>`).join("")}</select></label>
        <span><label><input type="radio" name="omod" value="isi"> Isı haritası</label><label><input type="radio" name="omod" value="sis"> Sis</label></span></div>
      <canvas id="oBig" class="big"></canvas><div class="note" id="oNot"></div></div>
    <div class="card"><h3>Özet</h3><dl class="ozet" id="oOz"></dl></div></div>${sayfa}`;
  $("#oMat").value = OGR.mid;
  APP.querySelector(`input[name=omod][value=${OGR.mod}]`).checked = true;
  const ciz = async () => {
    const m = G.mats.get(OGR.mid), rs = mine.filter((r) => r.mid === m.id), kal = rs.filter((r) => r.cal);
    const I = isiIzgara(kal), img = await gorselYukle(L.code, m);
    if (!live() || OGR.mid !== m.id || !$("#oBig")) return;
    cizMateryal($("#oBig"), { grid: I.grid, img, mod: OGR.mod });
    const bk = bakmaPct(rs);
    $("#oOz").innerHTML = satir(ip("2 sn örnek", "Bu materyal ekrandayken alınan örnek. " + ACK.ornek + " n = iyi kalibreli."), `${rs.length}${nTag(kal.length, "kalibreli")}`) +
      satir(ip("Isı haritası noktası", "İyi kalibreli örneklerin materyal üzerindeki bakış noktası sayısı."), I.nokta ? String(I.nokta) : YOK) + satir(ip("Materyale bakma", ACK.bakma + " n = örnek."), ol(bk.v, bk.n, pctF, "örnek")) +
      satir(ip("Ekranda kalma (tüm ders)", "Öğretmenin “şimdi bu” kayıtlarına göre materyalin ekranda kaldığı toplam süre."), m.sure_sn ? mmss(m.sure_sn) : '<span class="yok">gösterilmedi</span>');
    $("#oNot").textContent = (rs.length && !kal.length ? "Bu materyalde öğrencinin iyi kalibreli örneği yok: bakış verisi yok. " : !rs.length ? "Öğrencinin bu materyal sırasında örneği yok. " : "") +
      "Yalnız iyi kalibreli örneklerin materyal üzerindeki noktaları; noktalar görselin içerik alanına eşlenir.";
  };
  const hepsi = () => { ciz(); sayfaCiz(); };
  hepsi(); onResize = hepsi;
  $("#oMat").onchange = (e) => { OGR.mid = +e.target.value; ciz(); };
  APP.querySelectorAll("input[name=omod]").forEach((r) => (r.onchange = () => { OGR.mod = r.value; ciz(); }));
}

const KUR_ALAN = [["kamera", "Kamera"], ["fps", "Kamera fps (ayar)"], ["ekran", "Ekran"], ["pencere", "Pencere"], ["dpr", "DPR"], ["fs", "Tam ekran"],
                  ["tarayici", "Tarayıcı"], ["uzaklikCm", "Uzaklık (tahmin)"], ["islemeFps", "İşlenen kare/sn"],
                  ["isci", "İşleme yeri"], ["gecikmeMs", "İşçi gecikmesi ms"]];
// 09.12: sütun açıklamaları (student.js kurulumBilgi; sunucu server.temiz_kurulum ile kırpar)
const KUR_IPUCU = {
  t: "Satırın yazıldığı an, ders başından (dk:sn). Bu andan bir sonraki satıra kadar geçerlidir.",
  kamera: "Kameranın verdiği görüntü çözünürlüğü (getSettings genişlik×yükseklik, piksel).",
  fps: "Kameraya ayarlanan kare hızı (getSettings frameRate, yuvarlı). Ayar değeridir; kameranın gerçek hızı ölçülmez.",
  ekran: "Ekranın çözünürlüğü (screen.width×height, CSS pikseli).",
  pencere: "Tarayıcının sayfa alanı (innerWidth×innerHeight, CSS pikseli). Bakış noktaları bu boyuta göre piksele çevrilir.",
  dpr: "Cihaz piksel oranı (devicePixelRatio): bir CSS pikselinin kaç fiziksel piksel olduğu; Windows ölçeklemesi ve tarayıcı yakınlaştırmasıyla değişir.",
  fs: "Sayfa tam ekran modunda mıydı (evet/hayır).",
  tarayici: "Tarayıcı adı ve ana sürümü (userAgent'tan).",
  uzaklikCm: "Kameraya uzaklık: bakış modülünün son karesindeki MediaPipe yüz ölçüsünden tahmin (cm), ölçüm değil.",
  islemeFps: "Yüz bulucunun gerçekten işlediği kare/sn: iki gönderim (~2 sn) arasında işlenen kare / geçen süre, 5'in katına yuvarlı.",
  isci: "Yüz bulucu nerede çalışıyor: Web Worker'da (İşçi) ya da sayfanın ana iş parçacığında (Ana).",
  gecikmeMs: "İşçi yolunda kare yakalamadan sonucun gelmesine kadar geçen ortalama süre (ms, 10'a yuvarlı); ana yolda boş.",
};
function sekmeKurulum(el, G) {
  const k = G.o.kurulumlar;
  // "isci" anahtarı olmayan eski kayıtta islemeFps başka bir ölçüdür (1 / işleme süresi): öyle işaretlenir
  const bic = (a, v, s) => (v == null || v === "" ? YOK : a === "islemeFps" && !("isci" in s) ? `${esc(v)} <span class="muted small">(eski tanım)</span>` : a === "fs" ? (v ? "evet" : "hayır") : a === "isci" ? (v ? "İşçi" : "Ana") : a === "uzaklikCm" ? `~${esc(v)} cm` : esc(v));
  el.innerHTML = `<div class="card"><h3>Kurulum (zaman içinde)</h3>
    <div class="note" style="margin:0 0 10px">Kurulum, öğrencinin ders sayfasındaki düzeneğinin anlık görüntüsüdür: kamera çözünürlüğü, kameraya ayarlanan fps,
      ekran, tarayıcı penceresi, piksel oranı (DPR), tam ekran, tarayıcı, tahmini uzaklık, işlenen kare/sn, işleme yeri (İşçi/Ana) ve işçi gecikmesi.
      Ders sayfası her ölçüm gönderiminde (~2 sn) bunu yollar; sunucu yalnız bu değerlerden biri (ya da kayda eklenen cihaz bilgisi) bir önceki satırdan
      farklıysa yeni satır yazar — yalnız işlenen kare/sn ya da işçi gecikmesi değişirse yeni satır açılmaz. Zaman sütunu ders başından (dk:sn);
      değişen hücre vurgulu. Sütun başlıklarının üstüne gelince açıklama görünür.</div>
    ${k.length ? `<div class="tbl"><table id="oKurTbl">
      <tr>${thIp("Zaman", KUR_IPUCU.t)}${KUR_ALAN.map(([a, t]) => thIp(t, KUR_IPUCU[a])).join("")}</tr>
      ${k.map((r, i) => { const s = r.setup || {}, p = i ? k[i - 1].setup || {} : null;
        // 09.12: kurulum satırında boş kalan işlenen kare/sn ve işçi gecikmesi, satırın geçerli olduğu aralıktaki ham ölçümlerin medyanı
        const olc = (a) => { const v = a === "islemeFps" ? r.olcum?.islemeFps : a === "gecikmeMs" ? r.olcum?.isciGecikmeMs : null;
          return s[a] == null && v != null ? `${esc(v)} <span class="muted small">(medyan, n=${r.olcum.n})</span>` : null; };
        return `<tr><td class="num" data-v="${r.t}">${G.rel(r.t)}</td>${KUR_ALAN.map(([a]) => `<td class="num${p && JSON.stringify(p[a]) !== JSON.stringify(s[a]) ? " degisti" : ""}">${olc(a) ?? bic(a, s[a], s)}</td>`).join("")}</tr>`; }).join("")}
    </table></div>` : `<p>${YOK} <span class="muted small">— kurulum kaydı yok.</span></p>`}
    <div class="note">Her satır bir değişiklik (aynı kurulum tekrar yazılmaz); değişen hücre vurgulu. İşlenen kare/sn ve işçi gecikmesi yalnız diğer ayarlar değiştiğinde kaydedilir; satır ilk gönderimde açıldığı için orada boştur.
      "(medyan, n=…)" işaretli değerler, o satırın geçerli olduğu sürede ≈2 sn'de bir alınan ham ölçümlerin medyanıdır (yalnız sekme görünürken; gizli sekmede tarayıcı kare işlemez). Uzaklık: MediaPipe yüz ölçüsünden tahmin.
      İşlenen kare/sn: iki gönderim (~2 sn) arasında gerçekten işlenen kare sayısı / geçen süre, 5'in katına yuvarlı.
      İşleme yeri: yüz bulucu Web Worker'da (İşçi) mı ana iş parçacığında (Ana) mı; İşçi gecikmesi: işçi yolunda kare yakalama → sonuç
      ortalaması (10 ms'ye yuvarlı; ana yolda boş). Eski kayıtlarda bu iki alan yoktur ve oradaki değer "eski tanım"
      (1 / kare başına işleme süresi; işçi yolunda şişkin) olarak işaretlidir. Cihaz türü kaydedilmiyor.</div></div>`;
  tabloDuzen(el.querySelector("#oKurTbl"), "ogr_kur");
}

// [alan, etiket, açıklama]: değerler öğrencinin son kurulum kaydından (yonetim.cihaz_ozet: cihazTam, yoksa cihaz2 ve kurulum alanları)
const CIHAZ_ETIKET = [
  ["tarayici", "Tarayıcı", "Tarayıcı adı (kurulumdaki userAgent'tan)."],
  ["tarayiciSurum", "Tarayıcı sürümü", "Tarayıcının ana sürümü."],
  ["isletimSistemi", "İşletim sistemi", "Tarayıcının bildirdiği platform; yoksa userAgent'tan çıkarılır (Windows 10 ile 11 ayrılamaz)."],
  ["cekirdek", "Mantıksal çekirdek", "navigator.hardwareConcurrency: mantıksal işlemci çekirdeği sayısı."],
  ["bellekGB", "RAM (tarayıcı bildirimi, GB)", "navigator.deviceMemory: tarayıcı en çok 8'e yuvarlar; gerçek bellek daha fazla olabilir."],
  ["gpu", "GPU", "WebGL'in bildirdiği ekran kartı adı (renderer)."],
  ["gpuVendor", "GPU üreticisi", "WebGL'in bildirdiği üretici (vendor)."],
  ["kamera", "Kamera", "Kameranın tarayıcıdaki adı (etiket)."],
  ["kameraCozunurluk", "Kamera çözünürlüğü", "Kameranın verdiği görüntü boyutu (getSettings genişlik×yükseklik)."],
  ["kameraFpsAyar", "Kamera fps (ayar)", "Kameraya ayarlanan kare hızı (getSettings frameRate); gerçek hız değildir."],
  ["kameraFpsOlculen", "Kamera fps (ölçülen)", "Kamera karelerinin gerçekte ölçülen hızı. Ders kurulumu bunu ölçmez; kaynak parantezde (çoğunlukla son biten bakış testi)."],
  ["islemeFps", "İşlenen fps (ölçülen)", "Yüz bulucunun saniyede gerçekten işlediği kare. Kurulumda yoksa dersin ham ölçümlerinin medyanı (kaynak parantezde)."],
  ["delegate", "MediaPipe delegate", "MediaPipe yüz bulucunun çalıştığı birim (GPU ya da CPU)."],
  ["isci", "Yüz bulucu işçide", "Yüz bulucu Web Worker'da mı (evet) ana iş parçacığında mı (hayır) çalışıyor."]];
const dAd = (a, v) => (a === "isci" ? (v ? "evet" : "hayır") : esc(v));
// 09.12: koyu-beyaz karşılaştırması (bakış testi kaydındaki beyazTur). Aynı 5 kontrol noktasında medyan hata px; küçük daha iyi.
const KB_AD = { koyu9: "Koyu ekranda 9 noktayla kurulan", beyaz9: "Beyaz ekranda 9 noktayla kurulan" };
function koyuBeyazHtml(den) {
  const S = den.map((r, i) => [i + 1, r.koyu_beyaz]).filter(([, k]) => k);
  if (!S.length) return `<p>${YOK} <span class="muted small">— bu öğrencinin bakış testinde beyaz ekran bölümü yok. Bu bölüm yalnız 09.12'deki laboratuvar testlerinde vardı; sonra kaldırıldı (ders sayfası da kalibrasyon gibi koyu tonda).</span></p>`;
  const px = (v) => (v == null ? YOK : `${Math.round(v)} px`);
  return S.map(([no, k]) => {
    if (k.hata) return `<p>Deneme ${no}: tamamlanamadı — ${esc(k.hata)}</p>`;
    const fk = (v) => (v == null ? YOK : `${v > 0 ? "+" : ""}${Math.round(v)} px`);
    if (k.surum === 2) {   // 09.12 2. sürüm: beyaz bölüm mevcut modeli ders tonunda tıklamayla düzeltir
      const C = k.karsilastirma || {}, sira = [...(C[k.dersModeli] ? [k.dersModeli] : []), ...Object.keys(C).filter((x) => x !== k.dersModeli).sort()];
      return `<p class="small">Deneme ${no} · ${ip("ekran tonları", "Kalibrasyon koyu tonda, beyaz bölüm ders ekranı tonunda yapılır.")}: koyu ${esc(k.ton?.koyu ?? "?")}, beyaz ${esc(k.ton?.ders ?? "?")} ·
        ${ip("yüz parlaklığı", "Kamera karesi parlaklığının medyanı (0–255): koyu = bakarak kalibrasyon, beyaz = beyaz bölüm. Derste ışık uyarısının referansı beyaz değerdir.")}: koyu ${k.parlaklik?.koyu ?? YOK}, beyaz ${k.parlaklik?.ders ?? YOK} ·
        ${ip("derse giden model", "Beyaz düzeltmeden sonra derse aktarılan yöntem; parantezde düzeltmeden önce aktarılan.")}: ${esc(k.dersModeli ?? YOK)} (önce ${esc(k.dersModeliOnce ?? YOK)}) ·
        ${ip("noktalar", "Beyaz bölümün tıklama noktalarının nereden seçildiği. Kullanılmamış yerler: modelin daha önce görmediği noktalar (adil ölçüm).")}: ${esc(k.noktaKaynagi ?? YOK)}</p>
        <div class="tbl"><table class="kb"><tr>${thIp("Model", "Bakış yöntemi; “derste kullanılan” beyaz düzeltmeden sonra derse aktarılandır.")}
          ${thIp("Koyu ekran kontrol", "Koyu ekrandaki kontrol tıklamalarında medyan hata (px). Her nokta öğretilmeden önce ölçülür.")}
          ${thIp("Beyaz, düzeltmeden önce", "Ders tonunda ilk 5 tıklamada medyan hata (px): mevcut model, hiç düzeltilmeden.")}
          ${thIp("Beyaz, düzeltmeden sonra", "İlk 5 tıklama modele öğretildikten sonra, yeni 5 kontrol tıklamasında medyan hata (px).")}
          ${thIp("Ton etkisi", "Beyaz düzeltmeden önce − koyu kontrol (px). Artı: beyaz ekran modeli bozuyor.")}
          ${thIp("Düzeltme etkisi", "Beyaz düzeltmeden sonra − önce (px). Eksi: düzeltme hatayı azalttı.")}
          ${thIp("Nokta", "Hesaba giren tıklama sayısı: koyu kontrol / beyaz önce / beyaz sonra.")}</tr>
        ${sira.map((m) => { const c = C[m]; return `<tr><td>${esc(m)}${m === k.dersModeli ? " <span class=\"muted small\">(derste kullanılan)</span>" : ""}</td>
          <td class="num">${px(c.koyu)}</td><td class="num">${px(c.once)}</td><td class="num">${px(c.sonra)}</td>
          <td class="num">${fk(c.tonEtkisi)}</td><td class="num">${fk(c.duzeltmeEtkisi)}</td><td class="num">${(c.n || []).join(" / ")}</td></tr>`; }).join("")}</table></div>`;
    }
    const C = k.karsilastirma || {}, sira = [...["koyu9", "beyaz9", k.dersModeli].filter((x) => x && C[x]), ...Object.keys(C).filter((x) => !["koyu9", "beyaz9", k.dersModeli].includes(x)).sort()];
    return `<p class="small">Deneme ${no} · ${ip("ekran tonları", "Turlarda kullanılan ekran arka plan tonları (koyu ve ders ekranı tonu).")}: koyu ${esc(k.ton?.koyu ?? "?")}, beyaz ${esc(k.ton?.ders ?? "?")} ·
      ${ip("yüz parlaklığı", "Her turda kamera karesi parlaklığının medyanı (0–255).")}: koyu ${k.parlaklik?.koyu ?? YOK}, beyaz ${k.parlaklik?.ders ?? YOK} ·
      ${ip("model karesi", "Koyu/beyaz 9 noktalı modeli kurmakta kullanılan kare (öznitelik) sayısı.")}: koyu9 ${k.model?.koyu9 ?? YOK}, beyaz9 ${k.model?.beyaz9 ?? YOK}</p>
      <div class="tbl"><table class="kb"><tr>${thIp("Model", "Karşılaştırılan bakış modeli; “derste kullanılan” derse aktarılan modeldir.")}
        ${thIp("Koyu ekranda", "Koyu tonlu ekranda 5 kontrol noktasında, yalnız bakılarak ölçülen medyan hata (px).")}
        ${thIp("Beyaz ekranda", "Ders ekranı tonunda (beyaz) aynı 5 kontrol noktasında medyan hata (px).")}
        ${thIp("Fark (beyaz − koyu)", "Beyaz ekrandaki hata eksi koyu ekrandaki hata (px); artı = beyazda daha kötü.")}
        ${thIp("Nokta", "Hesaba giren kontrol noktası sayısı: koyu / beyaz.")}</tr>
      ${sira.map((m) => { const c = C[m]; return `<tr><td>${esc(KB_AD[m] || m)}${m === k.dersModeli ? " <span class=\"muted small\">(derste kullanılan)</span>" : ""}</td>
        <td class="num">${px(c.koyu)}</td><td class="num">${px(c.beyaz)}</td><td class="num">${fk(c.fark)}</td>
        <td class="num">${(c.n || []).join(" / ")}</td></tr>`; }).join("")}</table></div>`;
  }).join("") + `<div class="note">Aynı 5 kontrol noktasında, yalnız bakılarak ölçülen medyan hata (küçük daha iyi). "Koyu/beyaz 9 noktayla kurulan" modeller aynı türde ve yalnız o tondaki 9 bakış noktasıyla kurulur; eşit karşılaştırma bunlardır. Ayrıntılı noktalar kayıt dosyasında. 09.12 sonrası denemelerde (2. sürüm) beyaz bölüm sıfırdan model kurmaz; mevcut modeli ders tonunda tıklamayla düzeltir ve düzeltilmiş model derse gider.</div>`;
}
// 09.12: ders olay günlüğünden kamera ve ışık (ders_olay/<DERS>_<sid>.jsonl)
function kameraIsikHtml(k) {
  if (!k) return `<p>${YOK} <span class="muted small">— bu öğrencinin ders olay günlüğü yok.</span></p>`;
  const kam = k.kamera, kay = Object.entries(k.kirpKay || {});
  const kilitAd = (r) => r.cozulen ? `otomatiğe döndü (${esc((r.cozulen || []).join(", ") || "yok")})${r.neden ? ` · ${esc(r.neden)}` : ""}`
    : `kilitlendi (${esc((r.kilitli || []).join(", ") || "yok")})${r.deger ? ` · ${esc(JSON.stringify(r.deger))}` : ""}`;
  const yz = k.yuzsuzYuzde || [];
  return `<dl class="ozet ozet-gen">
      ${satir(ip("Kamera açılışları", "Her kamera açılışında gelen mod (genişlik×yükseklik@fps); istenenden farklıysa istenen parantezde. sıra: derslere dönüşümlü denenen mod sırası (en yüksek / 1080p / 720p; bakış testinde açık/kapalı); en çok: kameranın bildirdiği en yüksek çözünürlük."), k.acilislar.length ? k.acilislar.map((a) => `${esc(a.gelen ?? "?")}${a.istenen && a.istenen !== a.gelen ? ` (istenen ${esc(a.istenen)})` : ""}${a.modSirasi != null ? ` · sıra ${a.modSirasi}` : ""}${a.enCok ? ` · en çok ${esc(a.enCok)}` : ""}`).join("<br>") : YOK)}
      ${satir(ip("Son açılışta kamera ayarı", "Son açılışta kameranın getSettings değerleri: çözünürlük @ fps, pozlama modu (süre), beyaz dengesi modu (renk sıcaklığı K). Bilinmeyen “?”."), kam ? `${kam.width ?? "?"}×${kam.height ?? "?"} @ ${kam.frameRate ?? "?"} · pozlama ${esc(kam.exposureMode ?? "?")}${kam.exposureTime != null ? ` (${kam.exposureTime})` : ""} · beyaz dengesi ${esc(kam.whiteBalanceMode ?? "?")}${kam.colorTemperature != null ? ` (${kam.colorTemperature} K)` : ""}` : YOK)}
      ${satir(ip("Pan / tilt / zoom", "Kameranın bildirdiği pan / tilt / zoom değerleri; çoğu kamera bildirmez."), kam?.ptz ? esc(Object.entries(kam.ptz).map(([a, v]) => `${a} ${v}`).join(", ")) : `${YOK} <span class="muted small">kamera bildirmedi</span>`)}
      ${satir(ip("Kamera kilidi", "Odak/pozlama/beyaz dengesinin o anki değerlerde kilitlenmesi ya da otomatiğe döndürülmesi kayıtları (kilit yalnız ?kilit=1 ile çalışır)."), k.kilit.length ? k.kilit.map(kilitAd).join("<br>") : YOK)}
      ${satir(ip("Işık uyarısı", "Yüz parlaklığı referansın altına düşüp en az 10 sn öyle kaldığında verilen uyarı sayısı; değer / ref (0–255)."), k.isikUyari.length ? `${k.isikUyari.length} kez · ${k.isikUyari.map((u) => `${u.deger ?? "?"} / ref ${u.ref ?? "?"}`).join(", ")}` : "0")}
      ${satir(ip("Kırpma kayması", "Kamera karesinden yüz için kırpılan alanın kaydırılma sayısı, nedene göre (nedenler aşağıdaki notta)."), kay.length ? kay.map(([n, v]) => `${esc(n)} ${v}`).join(", ") : "0")}
      ${satir(ip("Yüz bulunamayan kare (dakikalık)", "Her dakikada işlenen karelerden yüz bulunamayanların yüzdesi (dakikada bir kayıt)."), yz.length ? `${yz.map((v) => `%${Math.round(v)}`).join(", ")}` : YOK)}
      ${satir(ip("Konum düzeltmesi", "Öğrencinin konumu değişince yapılan kontrol noktası ölçümü: kaç kez yapıldı, düzeltmeden önce ölçülen hata (px), kaç kez atlandı, kaç ölçek uygulanmadı."), `${k.konumSonuc.length ? `${k.konumSonuc.length} kez · önceki hata ${k.konumSonuc.map((r) => r.once == null ? "?" : `${r.once} px`).join(", ")}` : "0"}${k.konumAtlandi ? ` · ${k.konumAtlandi} kez atlandı (öğrenci başlatmadı)` : ""}${k.konumSonuc.some((r) => r.olcek?.reddedildi) ? ` · ${k.konumSonuc.filter((r) => r.olcek?.reddedildi).length} ölçek makul olmadığı için uygulanmadı` : ""}`)}
      ${satir(ip("Dikkat sorusu", "Ders sırasında birkaç dakikada bir sorulan 'az önce aklınız dersteydi mi?' sorusu (öğrencinin kendi beyanı; 10.12'den önceki derslerde yok). Cevapsız: 20 sn içinde cevap gelmedi."), k.dikkatSoru?.sorulan ? `${k.dikkatSoru.sorulan} soru · evet ${k.dikkatSoru.evet} · hayır ${k.dikkatSoru.hayir} · cevapsız ${k.dikkatSoru.cevapsiz}` : YOK)}
    </dl><div class="note">Ders sayfasının olay günlüğünden. Işık uyarısı: yüz parlaklığı referansın altına düştü (referans dersin ilk 20 sn'si; 09.12 testlerinde beyaz bölümden). Kırpma kayması nedenleri: yuz (yüz bulundu), kay (pencere kaydı), boy (boyut değişti), tam (tam kareye döndü).</div>`;
}

function sekmeCihaz(el, G) {
  const o = G.o, c = o.cihaz, den = o.bakis_denemeleri || [], tam = o.cihaz_tam, ck = o.cihaz_kaynak || {};
  const dosyaOk = (ad) => /^[\w.-]+\.json$/.test(ad || "");
  const notlar = tam && tam.kaynak === "cihazTam" ? [tam.veri.bellek?.bellekNot, tam.veri.islemci?.cpuModelNeden].filter(Boolean) : [];
  el.innerHTML = `<div class="card"><h3>KVKK onayı</h3><p>${onayHtml(o.onay)}</p></div>
    <div class="card"><h3>Bakış testi denemeleri</h3>${den.length ? `<div class="tbl"><table id="oBakTbl">
      <tr>${thIp("#", "Deneme sırası (zamana göre).")}${thIp("Zaman", "Denemenin sunucuya son yazıldığı an (ara kayıtlar aynı satırı günceller).")}
        ${thIp("Durum", "sürüyor: yalnız ara kayıt var; bitti: sonuç ekranına ulaştı ve model aktarıldı; bitmedi: bitti ama model aktarılmadı; durdu: kalibrasyon yarıda durdu (ör. yüz profili alınamadı).")}
        ${thIp("GazeLab doğruluğu", "Bu denemenin GazeLab doğrulamasında (tıklamasız noktalar) derse aktarılan modelin noktalardan ortalama uzaklığı, px. Küçük = iyi.")}
        ${thIp("Aktarılan model", "Bu denemenin sonunda ders sayfasına aktarılan bakış modeli.")}${thIp("Kayıt dosyası", "Bakış testinin ham kayıt dosyası (JSON); tıklayınca iner.")}</tr>
      ${den.map((r, i) => `<tr><td class="num">${i + 1}</td><td class="num" data-v="${r.t ?? ""}">${tarih(r.t)}</td>
        <td>${r.durum === "bitti" ? (r.model ? "bitti" : "bitmedi") : r.durum === "durdu" ? "durdu" : "sürüyor"}</td><td class="num">${glHtml(r)}</td>
        <td>${r.model ? esc(r.model) : YOK}</td>
        <td>${dosyaOk(r.dosya) ? `<a href="#" data-dosya="${esc(r.dosya)}">${esc(r.dosya)}</a>` : esc(r.dosya || "")}</td></tr>`).join("")}
    </table></div>` : `<p>${YOK} <span class="muted small">— bakış testi başlamadı.</span></p>`}</div>
    <div class="card"><h3>Koyu – beyaz ekran karşılaştırması (yalnız 09.12 testleri)</h3>${koyuBeyazHtml(den)}</div>
    <div class="card"><h3>Kamera ve ışık (ders)</h3>${kameraIsikHtml(o.kamera_isik)}</div>
    <div class="card"><h3>Cihaz bilgisi</h3>${c || tam ? `<dl class="ozet ozet-gen">
      ${CIHAZ_ETIKET.map(([a, t, acik]) => satir(ip(t, acik), c && c[a] != null ? dAd(a, c[a]) + (ck[a] ? ` <span class="muted small">(${esc(ck[a])})</span>` : "") : YOK)).join("")}</dl>
      ${tam ? `<div class="note">Kaynak: ${tam.kaynak === "cihazTam" ? "tam cihaz bilgisi (cihazTam)" : "eski kurulum alanları (cihaz2)"}.</div>` : ""}`
      : `<p>${YOK} <span class="muted small">— kurulum kaydı yok.</span></p>`}
      <div class="note">RAM tarayıcı tarafından en çok 8 GB'a yuvarlanır (≤8 GB); gerçek bellek bundan fazla olabilir. İşlemci modeli tarayıcıdan alınamaz; yalnız mantıksal çekirdek sayısı bilinir.
        Kamera fps için ayar (getSettings) ile ölçülen değer ayrıdır; işlenen fps yüz bulucunun gerçekten işlediği kare hızıdır.${notlar.map((n) => " " + esc(n)).join("")}</div></div>`;
  el.querySelectorAll("a[data-dosya]").forEach((a) => (a.onclick = (e) => { e.preventDefault();
    dosyaIndir(`bakis_dosya?ad=${enc(a.dataset.dosya)}`, a.dataset.dosya).catch((x) => { if (!(x instanceof Yetkisiz)) toast(x.message); }); }));
  tabloDuzen(el.querySelector("#oBakTbl"), "ogr_bakis");
  el.querySelectorAll("table.kb").forEach((t, i) => tabloDuzen(t, "ogr_kb" + i));
}

const TEPKI_ANLAM = { "👍": "Anladım", "❓": "Anlamadım", "🐢": "Biraz yavaş", "💡": "Fikrim var", "🎉": "Harika" };   // teacher.js TEPKI_AD ile aynı
function sekmeOlaylar(el, G) {
  const ay = (e) => {
    const d = e.data;
    if (e.kind === "hand") return d?.up ? "kaldırdı" : "indirdi";
    if (e.kind === "chat") return esc(d?.text ?? "");
    const nasil = { el: "el işaretiyle", tik: "tıklayarak", bas: "baş hareketiyle" };
    const gec = d?.gecikme ? ` · ${d.gecikme} sn gecikmeli gönderildi` : "";
    if (e.kind === "reaction") return esc(`${d?.emoji ?? ""} ${TEPKI_ANLAM[d?.emoji] ?? ""}${d?.how ? " · " + (nasil[d.how] ?? d.how) : ""}`) + gec;
    if (e.kind === "parmak") return `${esc(String(d?.n ?? ""))} parmak${gec}`;
    if (e.kind === "poll_answer") return esc(`${d?.answer === "evet" ? "Evet" : d?.answer === "hayir" ? "Hayır" : d?.answer ?? ""}${d?.how ? " · " + (nasil[d.how] ?? d.how) : ""}`);
    if (e.kind === "yardim") return "Kamerada yardım işareti algılandı (otomatik algılama, yanlış olabilir)";
    if (e.kind === "yardim_goruldu") return "Öğretmen “Gördüm” dedi; öğrenciye gizli onay gitti";
    if (e.kind === "uygunsuz") return "Orta parmak algılandı; öğrenciye uyarı gösterildi (otomatik algılama, yanlış olabilir)";
    if (e.kind === "dikkat_cevap") return d?.cevap == null ? "Cevapsız (20 sn içinde cevap gelmedi)"
      : esc(`${d.cevap === "evet" ? "Evet, dersteydi" : "Hayır, değildi"}${d.ms != null ? ` · ${(d.ms / 1000).toFixed(1)} sn'de` : ""}`);
    return d == null ? "" : `<code>${esc(JSON.stringify(d))}</code>`;
  };
  const ev = G.o.olaylar;
  el.innerHTML = `<div class="card"><h3>Olaylar (ham)</h3>${ev.length ? `<div class="tbl"><table id="oOlayTbl">
      <tr>${thIp("Zaman", ACK.zamanRel + " Olayın sunucuya ulaştığı an.")}${thIp("Tür", "Olay türü: el kaldırma/indirme, sohbet, tepki vb.")}
        ${thIp("Ayrıntı", "Olayın kayıttaki verisi: el için kaldırdı/indirdi, sohbet için metin, tepki için emoji; diğerlerinde ham JSON.")}</tr>
      ${ev.map((e) => `<tr><td class="num" data-v="${e.t}">${G.rel(e.t)}</td><td>${esc(OLAY_AD[e.kind] || e.kind)}</td><td>${ay(e)}</td></tr>`).join("")}
    </table></div>` : `<p>${YOK} <span class="muted small">— bu öğrenciye ait olay yok.</span></p>`}
    <div class="note">Yalnız bu öğrenciye ait olaylar; sınıf geneli olaylar (konu, materyal, uyarı, bitiş) ders sayfasındaki zaman çizelgesinde.</div></div>`;
  tabloDuzen(el.querySelector("#oOlayTbl"), "ogr_olay");
}

// ---------------------------------------------------------------- görünüm 5: karşılaştırma (insan / YZ)
const KARS = { secili: null };   // null = tüm dersler
async function viewKarsilastirma(_p, live) {
  const liste = await aapi("dersler");
  if (!live()) return;
  const kodlar = liste.map((d) => d.code);
  if (KARS.secili) KARS.secili = KARS.secili.filter((c) => kodlar.includes(c));
  const secili = KARS.secili ?? kodlar;
  const r = secili.length ? await aapi("karsilastirma?dersler=" + enc(secili.join(","))) : null;
  if (!live()) return;
  // grup değerleri ders × öğrenci başına ortalama (yonetim._grup_ozet); birim: tür tablosunda ders × öğrenci, eşleşik hücrede ders
  const hucre = (g, b = "ders×öğr.") => `<td class="num">${ol(g.bakma_pct, g.n_bakma, pctF, b)}</td>
    <td class="num" style="color:${levelColor(g.ort_dikkat)}">${ol(g.ort_dikkat, g.n_dikkat, fix1, b)}</td><td class="num">${ol(g.ort_enerji, g.n_enerji, fix1, b)}</td>`;
  const duyguS = (g) => (g.baskin_duygu == null ? `${YOK}${nTag(0, "ders×öğr.")}` : `${emoS(g.baskin_duygu)}${nTag(g.n_duygu, "ders×öğr.")}<br><span class="muted small">${
    Object.entries(g.duygu_pct || {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${esc(EMO[k] ? EMO[k].label : k)} %${v}`).join(" · ")}</span>`);
  const fark = (a, b, f) => (a == null || b == null ? YOK : f(b - a));
  const isaretli = (v, f = String) => (v > 0 ? "+" : "") + f(v);
  APP.innerHTML = `
    <div class="head"><h1>Karşılaştırma — insan / YZ materyali</h1>
      <div class="muted small">Seçili dersler boyunca, örnekler o an ekrandaki materyalin türüne göre gruplanır (materyalsiz örnekler girmez).</div></div>
    <form class="card" id="kF"><div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:8px"><h3 style="margin:0">Dersler (${secili.length}/${liste.length})</h3>
        <div class="row"><button type="button" class="btn sm" id="kHep">Hepsi</button><button type="button" class="btn sm" id="kHic">Hiçbiri</button><button class="btn sm primary">Uygula</button></div></div>
      <div class="kdersler">${liste.map((d) => `<label><input type="checkbox" value="${esc(d.code)}"${secili.includes(d.code) ? " checked" : ""}>
        ${esc(d.name || d.code)} <span class="muted small">${esc(d.code)} · ${tarih(d.created)}</span></label>`).join("") || '<span class="muted">Kayıtlı ders yok.</span>'}</div></form>
    ${!r ? `<div class="card">${YOK} <span class="muted small">— ders seçilmedi.</span></div>` : `
    <div class="card"><div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:8px"><h3 style="margin:0">Materyal türüne göre</h3>
        <button class="btn sm" id="kCsv" title="Uzun biçim: ders × öğrenci × materyal × ölçü">${secili.length === 1 ? `CSV (uzun) — ${esc(secili[0])}` : "CSV (uzun) — tüm dersler"}</button></div>
      <div class="tbl"><table><tr><th>Tür</th><th title="Kalibreli öğrencilerin bakışının materyal bölgesindeki payı">Materyale bakma</th><th>Ort. dikkat</th><th>Ort. enerji</th><th>Duygu (baskın · dağılım)</th><th>Ders × öğrenci</th><th title="İkincil bilgi; ortalamalar örnek ağırlıklı değildir">2 sn örnek</th></tr>
        ${["insan", "yz", "diger"].map((k) => { const g = r.tur[k]; return `<tr><td>${kindChip(k)}</td>${hucre(g)}<td>${duyguS(g)}</td><td class="num">${g.n_ogrenci}</td><td class="num muted">${g.n_ornek}</td></tr>`; }).join("")}
      </table></div>
      <div class="note">Her değer <b>öğrenci başına</b> hesaplanır: önce her ders × öğrenci için kendi ortalaması (o türdeki örneklerinden), sonra bunların ortalaması
        (çok örneği olan öğrenci ağır basmaz). n = o ölçüye değer veren ders × öğrenci sayısı; 2 sn örnek yalnız ikincil bilgidir.
        Materyale bakma yalnız iyi kalibreli örneklerden. Duygu dağılımı: her öğrencinin duygu payları, öğrenciler üzerinden ortalama.
        Fiksasyon türe göre bu tabloda yok (ders/materyal sayfalarında, tahmin).
        ${secili.length > 1 && secili.length < liste.length ? "CSV yalnız tek ders ya da tüm dersler için alınabilir; seçim CSV'ye uygulanmaz." : ""}</div></div>
    <div class="card"><h3>Eşleştirilmiş katılımcılar (aynı kişi hem insan hem YZ materyali gördü)</h3>
      ${r.eslesik.length ? `<div class="tbl"><table>
        <tr><th>Katılımcı</th><th>İnsan: bakma</th><th>İnsan: dikkat</th><th>İnsan: enerji</th><th>YZ: bakma</th><th>YZ: dikkat</th><th>YZ: enerji</th>
          <th>Fark (YZ − insan): bakma</th><th>Fark: dikkat</th><th>Fark: enerji</th></tr>
        ${r.eslesik.map((e) => `<tr><td><b>${esc(e.katilimci)}</b></td>${hucre(e.insan, "ders")}${hucre(e.yz, "ders")}
          <td class="num">${fark(e.insan.bakma_pct, e.yz.bakma_pct, (v) => isaretli(v) + " puan")}</td>
          <td class="num">${fark(e.insan.ort_dikkat, e.yz.ort_dikkat, (v) => isaretli(Math.round(v * 10) / 10, fix1))}</td>
          <td class="num">${fark(e.insan.ort_enerji, e.yz.ort_enerji, (v) => isaretli(Math.round(v * 10) / 10, fix1))}</td></tr>`).join("")}
      </table></div>` : `<p>${YOK} <span class="muted small">— seçili derslerde hem insan hem YZ materyali görmüş kodlu katılımcı yok.</span></p>`}
      <div class="note">Eşleştirme katılımcı koduna göre, dersler arası. Kodsuz öğrenci (ders × öğrenci): <b>${r.kodsuz_n}</b> — eşleştirmeye girmedi.
        Hücre değeri: katılımcının o türdeki ders değerlerinin ortalaması (n = ders). Fark yalnız iki değer de varsa hesaplanır.</div></div>`}`;
  const kutular = () => [...APP.querySelectorAll(".kdersler input")];
  $("#kHep").onclick = () => kutular().forEach((c) => (c.checked = true));
  $("#kHic").onclick = () => kutular().forEach((c) => (c.checked = false));
  $("#kF").onsubmit = (e) => {
    e.preventDefault();
    const s = kutular().filter((c) => c.checked).map((c) => c.value);
    KARS.secili = s.length === kodlar.length ? null : s;
    route();
  };
  if (r) $("#kCsv").onclick = () => csvIndir("uzun", secili.length === 1 ? secili[0] : null).catch((e) => { if (!(e instanceof Yetkisiz)) toast(e.message); });
}

// ---------------------------------------------------------------- katılımcılar
async function viewKatilimcilar(_p, live) {
  const liste = await aapi("katilimcilar");
  if (!live()) return;
  APP.innerHTML = `
    <div class="head"><h1>Katılımcılar</h1><div class="muted small">Kalıcı katılımcı kodları. Öğrenci giriş formunda artık kod alanı yok: yeni kayıtlar kodsuz olur ve insan/YZ eşleştirmesine girmez; bu liste önceki (kodlu) kayıtlar içindir.</div></div>
    <form class="card filters" id="kpF"><div class="grow"><label for="kpKod">Yeni kod</label><input id="kpKod" maxlength="20" placeholder="ör. P03" autocomplete="off" required></div>
      <div><button class="btn primary">Ekle</button></div><div class="error" id="kpErr" style="flex-basis:100%"></div></form>
    <div class="card"><h3>Kodlar (${liste.length})</h3>${liste.length ? `<div class="tbl"><table><tr><th>Kod</th><th>Oluşturma</th></tr>
      ${liste.map((p) => `<tr><td><b>${esc(p.code)}</b></td><td class="num">${tarih(p.created)}</td></tr>`).join("")}</table></div>`
      : '<p class="muted">Henüz katılımcı kodu yok.</p>'}
      <div class="note">Biçim: A–Z, 0–9, _ ve - (1–20 karakter); küçük harf büyüğe çevrilir. Aynı kod ikinci kez eklenmez.</div></div>`;
  $("#kpKod").focus();
  $("#kpF").onsubmit = async (e) => {
    e.preventDefault();
    const kod = $("#kpKod").value.trim();
    if (!kod) return;
    try {
      const r = await aapi("katilimci", { kod });
      toast(liste.some((p) => p.code === r.kod) ? `${r.kod} zaten vardı` : `${r.kod} eklendi`);
      route();
    } catch (err) { if (!(err instanceof Yetkisiz)) $("#kpErr").textContent = err.message; }
  };
}

// ---------------------------------------------------------------- ekranlar (10.12)
// Bakış testi ekran boyunu öğrenciye ölçtürmeden bulur: (1) laboratuvar betiğinin bilgisayar kaydı (IP), (2) monitör adı → bu tablo.
async function viewEkranlar(_p, live) {
  const E = await aapi("ekranlar");
  if (!live()) return;
  const virgul = (v) => (v == null ? "—" : String(v).replace(".", ","));
  const KAYNAK = { edid: "monitörün kendisi (betik)", yonetici: "elle yazıldı" };
  APP.innerHTML = `
    <div class="head"><h1>Ekranlar</h1><div class="muted small">Bakış testi ekran boyunu önce buradan arar; bulursa öğrenciye kart ya da inç sorulmaz. Bulamazsa kart/inç adımı yedek olarak çıkar.</div></div>
    <div class="card"><h3>Laboratuvar bilgisayarları (${E.bilgisayarlar.length})</h3>${E.bilgisayarlar.length ? `<div class="tbl"><table>
      <tr><th>IP</th><th>Bilgisayar</th><th>Monitör</th><th>Boy</th><th>Çözünürlük</th><th>Kayıt</th></tr>
      ${E.bilgisayarlar.flatMap((b) => b.monitorler.map((m, i) => `<tr><td>${i ? "" : esc(b.ip)}</td><td>${i ? "" : esc(b.bilgisayar || "—")}</td><td>${esc(m.ad || "—")}</td>
        <td class="num">${virgul(m.inc)} inç (${m.mm.map(Math.round).join(" × ")} mm)</td><td class="num">${m.px ? m.px.join("×") : "—"}</td><td class="num">${i ? "" : tarih(b.t)}</td></tr>`)).join("")}</table></div>`
      : '<p class="muted">Henüz kayıt yok.</p>'}
      <div class="note">Her laboratuvar bilgisayarında bir kez: <code>powershell -ExecutionPolicy Bypass -File araclar\ekran_kaydet.ps1 -Sunucu http://&lt;sunucu&gt;:8030</code> (yönetici yetkisi gerekmez). Monitör değişirse yeniden çalıştırın.</div></div>
    <div class="card"><h3>Monitör modelleri (${E.modeller.length})</h3>
      <form class="filters" id="ekF"><div class="grow"><label for="ekAd">Monitör adı</label><input id="ekAd" maxlength="60" required autocomplete="off" placeholder="ör. DELL P2219H"></div>
        <div><label for="ekInc">İnç</label><input id="ekInc" maxlength="5" required autocomplete="off" placeholder="21,5" style="width:6em"></div>
        <div><button class="btn primary">Kaydet</button></div><div class="error" id="ekErr" style="flex-basis:100%"></div></form>
      ${E.modeller.length ? `<div class="tbl"><table><tr><th>Ad</th><th>Boy</th><th>Kaynak</th><th></th></tr>
      ${E.modeller.map((m) => `<tr><td><b>${esc(m.ad)}</b></td><td class="num">${virgul(m.inc)} inç${m.mm ? ` (${m.mm.map(Math.round).join(" × ")} mm)` : ""}</td>
        <td>${esc(KAYNAK[m.kaynak] || m.kaynak)}</td><td><button class="btn" data-sil="${esc(m.ad)}">Sil</button></td></tr>`).join("")}</table></div>` : '<p class="muted">Henüz model yok.</p>'}
      <div class="note">Chrome/Edge'de öğrenci "İzin ver" derse tarayıcı monitörün adını verir; ad bu tabloda varsa boy buradan gelir.</div></div>
    <div class="card"><h3>Tanınmayan monitör adları (${E.bilinmeyen.length})</h3>${E.bilinmeyen.length ? `<div class="tbl"><table><tr><th>Ad</th><th>Kaç kez</th><th></th></tr>
      ${E.bilinmeyen.map((u) => `<tr><td>${esc(u.ad)}</td><td class="num">${u.n}</td><td><button class="btn" data-yaz="${esc(u.ad)}">Boyunu yaz</button></td></tr>`).join("")}</table></div>`
      : '<p class="muted">Yok.</p>'}<div class="note">Tarayıcının verdiği ama tabloda olmayan adlar. Boyunu bir kez yazınca sonraki testlerde otomatik bulunur.</div></div>`;
  $("#ekF").onsubmit = async (e) => {
    e.preventDefault();
    try { await aapi("ekran", { ad: $("#ekAd").value.trim(), inc: $("#ekInc").value.trim() }); toast("Kaydedildi"); route(); }
    catch (err) { if (!(err instanceof Yetkisiz)) $("#ekErr").textContent = err.message; }
  };
  APP.querySelectorAll("[data-yaz]").forEach((b) => { b.onclick = () => { $("#ekAd").value = b.dataset.yaz; $("#ekInc").focus(); }; });
  APP.querySelectorAll("[data-sil]").forEach((b) => {
    b.onclick = async () => {
      if (!confirm(`${b.dataset.sil} silinsin mi?`)) return;
      try { await aapi("ekran", { ad: b.dataset.sil, sil: true }); route(); } catch (err) { if (!(err instanceof Yetkisiz)) toast(err.message); }
    };
  });
}

// ---------------------------------------------------------------- öğretmenler
// Öğretmen girişi henüz yok: burada eklenen öğretmenler ders başlatma formunda listeden seçilir.
async function viewOgretmenler(_p, live) {
  const liste = await aapi("ogretmenler");
  if (!live()) return;
  const sayi = (v) => (v ? v.toLocaleString("tr-TR") : "0");
  APP.innerHTML = `
    <div class="head"><h1>Öğretmenler</h1><div class="muted small">Öğretmen girişi henüz açık değil: öğretmen dersi başlatırken adını listeden seçer, ders verisi ona bağlanır.</div></div>
    <form class="card filters" id="ogF">
      <input type="hidden" id="ogId">
      <div class="grow"><label for="ogAd">Ad soyad</label><input id="ogAd" maxlength="80" required autocomplete="off"></div>
      <div class="grow"><label for="ogEp">E-posta</label><input id="ogEp" type="email" maxlength="120" autocomplete="off"></div>
      <div class="grow"><label for="ogKu">Kurum</label><input id="ogKu" maxlength="120" autocomplete="off"></div>
      <div class="grow"><label for="ogNot">Not</label><input id="ogNot" maxlength="500" autocomplete="off"></div>
      <div class="row"><button class="btn primary" id="ogKaydet">Öğretmen ekle</button><button class="btn hidden" type="button" id="ogVazgec">Vazgeç</button></div>
      <div class="error" id="ogErr" style="flex-basis:100%"></div>
    </form>
    <div class="card"><h3>Öğretmenler (${liste.length})</h3>${liste.length ? `<div class="tbl"><table>
      <tr><th>Ad</th><th>E-posta</th><th>Kurum</th><th>Ders</th><th>Öğrenci</th><th>2 sn örnek</th><th>Kalibrasyon</th><th>Son ders</th><th>Durum</th><th></th></tr>
      ${liste.map((t) => `<tr data-id="${esc(t.id)}">
        <td><b>${esc(t.name)}</b>${t.note ? `<div class="muted small">${esc(t.note)}</div>` : ""}</td>
        <td>${esc(t.email || "—")}</td><td>${esc(t.kurum || "—")}</td>
        <td class="num">${sayi(t.n_ders)}</td><td class="num">${sayi(t.n_ogrenci)}</td><td class="num">${sayi(t.n_ornek)}</td><td class="num">${sayi(t.n_kalibrasyon)}</td>
        <td class="num">${t.son_ders ? tarih(t.son_ders) : "—"}</td>
        <td>${t.aktif ? '<span class="pill" style="color:var(--good)">aktif</span>' : '<span class="pill">pasif</span>'}</td>
        <td style="white-space:nowrap"><button class="btn sm" data-ders>Dersleri</button> <button class="btn sm" data-kal>Kalibrasyonlar</button>
          <button class="btn sm" data-duz>Düzenle</button> <button class="btn sm" data-akt>${t.aktif ? "Pasifleştir" : "Aktifleştir"}</button></td></tr>`).join("")}
    </table></div>` : '<p class="muted">Henüz öğretmen yok. Yukarıdan ekleyin.</p>'}
    <div class="note">Pasif öğretmen ders başlatma listesinde görünmez; eski dersleri ve verileri silinmez. Öğretmen seçmeden başlatılan dersler “Dersler” listesinde “seçilmedi” olarak görünür.</div></div>`;
  const formuSifirla = () => { ["#ogId", "#ogAd", "#ogEp", "#ogKu", "#ogNot"].forEach((s) => ($(s).value = "")); $("#ogKaydet").textContent = "Öğretmen ekle"; $("#ogVazgec").classList.add("hidden"); };
  $("#ogVazgec").onclick = formuSifirla;
  $("#ogF").onsubmit = async (e) => {
    e.preventDefault();
    const id = $("#ogId").value;
    try {
      await aapi("ogretmen", { ...(id ? { id } : {}), name: $("#ogAd").value, email: $("#ogEp").value, kurum: $("#ogKu").value, note: $("#ogNot").value });
      toast(id ? "Öğretmen güncellendi" : "Öğretmen eklendi");
      route();
    } catch (err) { if (!(err instanceof Yetkisiz)) $("#ogErr").textContent = err.message; }
  };
  APP.querySelectorAll("tr[data-id]").forEach((tr) => {
    const t = liste.find((x) => x.id === tr.dataset.id);
    tr.querySelector("[data-ders]").onclick = () => { Object.assign(FILTRE, { ara: "", bas: "", bit: "", tur: "", ogretmen: t.id }); location.hash = "#dersler"; };
    tr.querySelector("[data-kal]").onclick = () => { KAL.ogretmen = t.id; location.hash = "#kalibrasyon"; };
    tr.querySelector("[data-duz]").onclick = () => {
      $("#ogId").value = t.id; $("#ogAd").value = t.name || ""; $("#ogEp").value = t.email || ""; $("#ogKu").value = t.kurum || ""; $("#ogNot").value = t.note || "";
      $("#ogKaydet").textContent = "Kaydet"; $("#ogVazgec").classList.remove("hidden"); $("#ogAd").focus();
    };
    tr.querySelector("[data-akt]").onclick = async () => {
      try { await aapi("ogretmen", { id: t.id, aktif: !t.aktif }); route(); }
      catch (err) { if (!(err instanceof Yetkisiz)) toast(err.message); }
    };
  });
}

// ---------------------------------------------------------------- kalibrasyon ve model verileri
// Modeli iyileştirmek için gereken her şey: bakış testi oturumları (yöntem başına GazeLab/kontrol), ders sayfası kalibrasyonları,
// ham kayıtlar ve tek dosyalık veri paketi.
const KAL = { ogretmen: "", acik: null };
const medyan = (a) => { a = a.filter((x) => x != null).sort((x, y) => x - y); return a.length ? (a.length % 2 ? a[(a.length - 1) / 2] : (a[a.length / 2 - 1] + a[a.length / 2]) / 2) : null; };
// ---- Derin öğrenme (09.12, kullanıcı isteği): toplanan verinin derin öğrenme için dökümü ve yol haritası.
// Sayılar sunucudaki kayıtlardan (veri_seti.py); ilk açılışta büyük kare dosyaları taranır (1-2 dk), sonra önbellekten gelir.
// 14.12: ODAK eğitimleri (odak_egit.py'nin yazdığı sürümler): hızlı gelir, kare taraması beklenmeden üstte gösterilir
// 14.12 (kullanıcı isteği): kart sürüm geçiş paneli: her sürüm odak.html'de açılır; "Etkin yap" surumler.json "etkin"i yazar
// (odak.html ?surum= verilmezse etkin sürümü, o da yoksa son sürümü açar). Ölçüm alanları genel tabloda; olmayan alan "veri yok".
const ODAK_DENEY = { temel: "Temel", kisi_kodu: "Kişi kodu", belirsizlik_tiklama: "Belirsizlik + tıklama", cogaltma: "Çoğaltma", "kisi_kodu+cogaltma": "Kişi kodu + çoğaltma" };
function odakOlcumDuz(o, on = "", out = {}) {   // iç içe ölçüm nesnesini "a.b" anahtarlarına açar (2 düzey); diziler kısa JSON
  for (const [k, v] of Object.entries(o || {})) {
    const ad = on ? `${on}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v) && !on) odakOlcumDuz(v, ad, out);
    else out[ad] = v;
  }
  return out;
}
function odakDeger(v) {
  if (v == null) return YOK;
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("tr-TR") : (Math.round(v * 10) / 10).toLocaleString("tr-TR");
  if (typeof v === "boolean") return v ? "evet" : "hayır";
  if (typeof v === "object") { const s = JSON.stringify(v); return `<span class="small" title="${esc(s)}">${esc(s.length > 80 ? s.slice(0, 80) + "…" : s)}</span>`; }
  return esc(String(v));
}
function odakKarti(D) {
  const L = D?.surumler || [];
  if (!L.length) return `<div class="card" id="odakKart"><h3>ODAK eğitimleri</h3><div class="muted small">Henüz eğitilmiş ODAK sürümü yok (static/odak/surumler.json bulunamadı). Eğitim: <code>python odak_egit.py</code> (KOMUTLAR.md, bölüm 6).</div></div>`;
  const px = (v) => (v == null ? YOK : `${Math.round(v)} px`);
  const etkin = D.etkin ?? D.son;   // odak.html'in ?surum= olmadan açtığı sürüm
  const pill = (renk, metin) => ` <span class="pill" style="background:var(--${renk});color:#fff">${metin}</span>`;
  const linkBtn = "text-decoration:none";
  const satirlar = [...L].reverse().map((v) => {
    const ac = v.dosya_var
      ? `<a class="btn sm" style="${linkBtn}" href="/odak.html?surum=${enc(v.surum)}" target="_blank" rel="noopener">Aç</a>`
      : '<button class="btn sm" disabled title="Model dosyası yok">Aç</button>';
    const etkinYap = v.surum === etkin ? "" : `<button class="btn sm" data-odak-etkin="${esc(v.surum)}"${v.dosya_var ? "" : ' disabled title="Model dosyası yok"'}>Etkin yap</button>`;
    const deney = v.deney_ad || ODAK_DENEY[v.deney] || v.deney;
    return `<tr${v.surum === etkin ? ' style="background:var(--surface-2)"' : ""}>
      <td style="white-space:nowrap"><b>ODAK-${esc(v.surum)}</b>${v.surum === etkin ? pill("good", D.etkin == null ? "Etkin (son sürüm)" : "Etkin") : ""}${v.surum === D.son && v.surum !== etkin ? pill("accent", "son") : ""}${v.dosya_var ? "" : pill("warn", "model dosyası yok")}</td>
      <td>${deney ? `<b>${esc(deney)}</b>` : '<span class="muted small">—</span>'}${v.aciklama ? `<div class="muted small">${esc(v.aciklama)}</div>` : ""}</td>
      <td>${esc(v.egitim_tarihi ?? "")}</td>
      <td>${v.kare != null ? Number(v.kare).toLocaleString("tr-TR") : YOK} kare · ${v.kisi_kaydi ?? YOK} kişi kaydı<div class="muted small">${v.k ?? "?"} model · ${v.tur ?? "?"} tur</div></td>
      <td><b>${px(v.olcum_medyan_px)}</b>${v.olcum?.titreme_px != null ? ` <span class="muted small">titreme ${px(v.olcum.titreme_px)}</span>` : ""}</td>
      <td class="small muted">${esc(v.olcum_notu ?? v.olcum?.yontem ?? "")}${v.egitim_dosyasi ? `<br>${esc(v.egitim_dosyasi)}` : ""}</td>
      <td style="white-space:nowrap">${ac} ${etkinYap}</td></tr>`;
  }).join("");
  // Karşılaştırma: bütün sürümlerin ölçüm alanları (kova ölçümleri dahil) yan yana; bir sürümde olmayan alan "veri yok"
  const olculu = [...L].reverse().filter((v) => v.olcum && Object.keys(v.olcum).length);
  const duz = olculu.map((v) => odakOlcumDuz(v.olcum));
  const anahtarlar = [...new Set(duz.flatMap((d) => Object.keys(d)))];
  const karsilastirma = olculu.length ? `<details style="margin-top:10px"><summary><b>Ölçüm ayrıntısı ve sürüm karşılaştırması</b> <span class="muted small">(${anahtarlar.length} alan; baş sapması / ışık kovaları, nokta sayısına göre medyan varsa burada)</span></summary>
      <div class="tbl"><table><thead><tr><th>Alan</th>${olculu.map((v) => `<th class="num">ODAK-${esc(v.surum)}</th>`).join("")}</tr></thead><tbody>
      ${anahtarlar.map((k) => `<tr><td class="small">${esc(k)}</td>${duz.map((d) => `<td class="num">${k in d ? odakDeger(d[k]) : YOK}</td>`).join("")}</tr>`).join("")}
      </tbody></table></div><div class="note">Farklı ölçüm düzenleriyle (not sütunu) elde edilen değerler birebir karşılaştırılamaz.</div></details>` : "";
  return `<div class="card" id="odakKart"><h3>ODAK eğitimleri</h3>
    <div class="muted small" style="margin-bottom:8px">Kalibrasyonsuz bakış modeli (Otomatik, Doğrudan, Anlık Konumlama). Ölçüm: kişi dışarıda bırakılarak (model o kişiyi hiç görmeden), kişi başına medyan bakış hatası, sonra kişiler üzerinden medyan. Düşük daha iyi. Sürümler arası karşılaştırma için not sütununa bakın: farklı ölçümler birebir karşılaştırılamaz. Yeni eğitim: <code>python odak_egit.py --yeni-veri</code></div>
    <div class="row" style="gap:8px;margin-bottom:8px;flex-wrap:wrap;align-items:center">
      <a class="btn sm primary" style="${linkBtn}" href="/odak.html" target="_blank" rel="noopener">Etkin sürümü aç (ODAK-${esc(etkin ?? "?")})</a>
      ${D.etkin != null && D.etkin !== D.son ? `<button class="btn sm" data-odak-etkin="">Son sürüme dön (ODAK-${esc(D.son)})</button>` : ""}
      <span class="muted small">“Etkin yap”: odak.html adres çubuğunda sürüm verilmeden açıldığında bu sürümü kullanır.</span></div>
    <div class="tbl"><table><thead><tr><th>Sürüm</th><th>Deney</th><th>Tarih</th><th>Veri</th><th>Bakış hatası</th><th>Ölçüm notu</th><th></th></tr></thead><tbody>${satirlar}</tbody></table></div>
    ${karsilastirma}<div class="error" id="odakErr"></div></div>`;
}
function odakBagla(live) {   // "Etkin yap" / "Son sürüme dön": yazınca yalnız ODAK kartı yeniden çizilir
  const kart = APP.querySelector("#odakKart");
  if (!kart) return;
  kart.querySelectorAll("[data-odak-etkin]").forEach((b) => {
    b.onclick = async () => {
      const surum = b.dataset.odakEtkin === "" ? null : Number(b.dataset.odakEtkin);
      const acik = [...kart.querySelectorAll("[data-odak-etkin]")].filter((x) => !x.disabled);   // dosyası olmayanlar kapalı kalır
      acik.forEach((x) => (x.disabled = true));
      try {
        await aapi("odak_etkin", { surum });
        const D = await aapi("odak");
        if (!live()) return;
        kart.outerHTML = odakKarti(D);
        odakBagla(live);
        toast(surum == null ? "Etkin sürüm kaldırıldı: odak.html son sürümü açar" : `Etkin sürüm: ODAK-${surum}`);
      } catch (err) {
        if (err instanceof Yetkisiz) return;
        const e = kart.querySelector("#odakErr");
        if (e) e.textContent = "Etkin sürüm ayarlanamadı: " + err.message;
        acik.forEach((x) => (x.disabled = false));
      }
    };
  });
}
async function viewDerin(_p, live) {
  const D = await aapi("odak").catch(() => null);
  if (!live()) return;
  let odakHtml = odakKarti(D);
  APP.innerHTML = odakHtml + '<div class="card muted">Kare dosyaları taranıyor… İlk açılış 1-2 dakika sürebilir; sonraki açılışlar önbellekten gelir.</div>';
  odakBagla(live);
  const V = await aapi("veri_seti");
  if (!live()) return;
  odakHtml = APP.querySelector("#odakKart")?.outerHTML ?? odakHtml;   // tarama sırasında etkin sürüm değiştiyse güncel kart korunur
  const O = V.ozet, E = V.kisi_esik, kayit = O.kisi, kodlu = V.kisiler.filter((k) => k.kod).length;
  const sayi = (v) => (v == null ? YOK : Number(v).toLocaleString("tr-TR"));
  const mb = (b) => (b == null ? YOK : b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : Math.round(b / 1e6) + " MB");
  const enAz = V.referans.reduce((a, r) => (r.kisi < a.kisi ? r : a), V.referans[0]);
  const durum = (ok, metin) => `<span class="pill" style="background:${ok ? "var(--good)" : "var(--warn)"};color:#fff">${ok ? "uygun" : "yetersiz"}</span> ${metin}`;
  const gunler = V.tarih.map((g) => `${g.gun.slice(6, 8)}.${g.gun.slice(4, 6)}`).join(", ");
  APP.innerHTML = `
    <div class="head"><h1>Derin öğrenme</h1><div class="muted small">Bakış tahmini için toplanan etiketli veri, eksikleri ve başlangıç yolu.
      Bütün sayılar sunucudaki kayıtlardan sayılır (test_kayitlari/). Kamera görüntüsü yoktur; yüz noktaları, göz kesitleri ve baş duruşu sayısal olarak saklanır.</div></div>
    ${odakHtml}
    <div class="card"><h3>Özet</h3><dl class="ozet ozet-gen">
      ${satir(ip("Öğrenci kaydı", "Kare kaydı olan bakış testlerinin ders + öğrenci kimliğine göre sayısı. KİŞİ SAYISI DEĞİLDİR: aynı kişi her derse yeniden katıldığında yeni kayıt açılır; katılımcı kodu girilmedikçe kayıtlar birleştirilemez."), `${sayi(kayit)} <span class="muted small">(katılımcı kodlu: ${sayi(kodlu)})</span>`)}
      ${satir(ip("Farklı ad", "Kayıtlardaki farklı öğrenci adları (büyük/küçük harf birleştirilir). 'Katılımcı 3', '1' gibi genel adlar kimseyi tanıtmadığı için ayrı sayılır. Aynı kişi farklı yazımla (ör. ad / ad soyad) birden çok sayılabilir; farklı kişiler aynı adla tek sayılabilir. Gerçek kişi sayısı kayıtlardan kesin çıkarılamaz."), `${sayi(O.farkli_ad)} <span class="muted small">+ genel adlı ${sayi(O.genel_ad)} kayıt (kaç kişi olduğu bilinmiyor)</span>`)}
      ${satir(ip("Bakış testi (kare kayıtlı)", "Kare başına kaydı olan test sayısı; biten = sonuç ekranına ulaşıp GazeLab doğruluğu olan."), `${sayi(O.test)} <span class="muted small">(biten ${sayi(O.test_biten)})</span>`)}
      ${satir(ip("Etiketli kare", "Hedefi bilinen kare: öğrenci bilinen bir noktaya bakıyor, tıklıyor ya da hareketli noktayı izliyor."), `${sayi(O.etiketli)} <span class="muted small">/ ${sayi(O.kare)} kare · ${gunler}</span>`)}
      ${satir(ip("Kare hızı", "Test başına etiketli karelerin ardışık aralıklarından (medyan); testlerin medyanı."), O.hz_medyan == null ? YOK : O.hz_medyan + " kare/sn")}
      ${satir(ip("Ders kareleri (etiketsiz)", "Ders sırasında kaydedilen kareler; hedef bilinmez. Yüzlü: yüz bulunan kare."), `${sayi(O.ders_kare)} <span class="muted small">(yüzlü ${sayi(O.ders_kare_yuzlu)})</span>`)}
      ${satir(ip("Ders içi etiketli ölçüm", "Ders içi/ders sonu kontrol noktaları ve ders sayfasındaki tıklamalar (hedefi bilinen)."), `${sayi(O.ders_nokta)} nokta · ${sayi(O.ders_tiklama)} tıklama`)}
      ${satir(ip("Disk", "Bakış testi kare dosyaları + ders kare dosyaları."), `${mb(O.bayt)} + ${mb(O.ders_kare_bayt)}`)}
    </dl></div>
    <div class="card"><h3>Yeterli mi?</h3>
      <div class="tbl"><table><tr><th>Veri seti</th><th class="num">Kişi</th><th class="num">Etiketli kare</th><th>Not</th></tr>
        <tr><td><b>Bizim veri</b></td><td class="num">? <span class="muted small">(${sayi(kayit)} kayıt, ${sayi(O.farkli_ad)} farklı ad)</span></td><td class="num">${sayi(O.etiketli)}</td><td class="small">webcam; laboratuvar ve sınıf bilgisayarları; görüntü yok, sayısal öznitelikler</td></tr>
        ${V.referans.map((r) => `<tr><td>${esc(r.ad)}</td><td class="num">${sayi(r.kisi)}</td><td class="num">${sayi(r.kare)}</td><td class="muted small">${esc(r.not)}</td></tr>`).join("")}
      </table></div>
      <ul class="small" style="line-height:1.7">
        <li>${durum(false, `<b>Sıfırdan model eğitmek:</b> kişiden bağımsız modeller yüzlerce–binlerce kişiyle eğitiliyor (en küçük açık veri seti ${esc(enAz.ad)}: ${enAz.kisi} kişi, ${sayi(enAz.kare)} kare). Asıl sınır kare değil, kişi sayısı.`)}</li>
        <li>${durum(kayit >= E.alt && kodlu >= E.alt, `<b>Kendi modelimizi kişiden bağımsız eğitmek:</b> kaba başlangıç eşiği ${E.alt}–${E.ust} kişi (${esc(E.not)}). Bizde ${kayit} kayıt, ${O.farkli_ad} farklı ad ve ${O.genel_ad} genel adlı kayıt var; katılımcı kodu olmadığı için gerçek kişi sayısı bilinmiyor.`)}</li>
        <li>${durum(O.etiketli > 0, `<b>Yüz noktaları + göz kesiti üzerinde küçük model ve kişiye ridge kalibrasyonu:</b> mevcut veriyle denenebilir. Değerlendirme kişi bazında ayrılmalı (bir kişinin bütün testleri ya eğitimde ya testte).`)}</li>
        <li>${durum(O.kisi_cok_gun > 0, `<b>Zamanla kayma (aynı kişi, farklı günler):</b> farklı günde kaydı olan kişi: ${O.kisi_cok_gun}. Katılımcı kodu kullanılmadıkça ölçülemez.`)}</li>
      </ul></div>
    <div class="card"><h3>Aşamalara göre etiketli kare</h3><div class="tbl"><table id="dlAsama"><tr>${thIp("Aşama", "Bakış testindeki adım.")}${thIp("Kare", "Hedefi bilinen kare sayısı.")}${thIp("Pay", "Bütün etiketli karelere oranı.")}</tr>
      ${V.asama.map((a) => `<tr><td>${esc(a.ad)}</td><td class="num">${sayi(a.kare)}</td><td class="num">%${O.etiketli ? Math.round((100 * a.kare) / O.etiketli) : 0}</td></tr>`).join("")}</table></div></div>
    <div class="card"><h3>Alanların kapsamı (etiketli karelerde)</h3><div class="tbl"><table id="dlAlan"><tr>${thIp("Alan", "Kare kaydındaki alan.")}${thIp("Kare", "Bu alanın dolu olduğu etiketli kare.")}${thIp("Pay", "Etiketli karelere oranı. Eski sürümlerde bazı alanlar kaydedilmiyordu.")}${thIp("Boyut", "Kare başına değer sayısı.")}</tr>
      ${V.alan.map((a) => `<tr><td>${esc(a.ad)} <span class="muted small">${esc(a.alan)}</span></td><td class="num">${sayi(a.kare)}</td><td class="num">${a.pct == null ? YOK : "%" + a.pct}</td><td class="num">${sayi(a.boyut)}</td></tr>`).join("")}</table></div></div>
    <div class="card"><h3>Derslere göre</h3><div class="tbl"><table id="dlDers"><tr>${thIp("Ders", "Dersin adı ve kodu.")}${thIp("Tarih", "Dersin açıldığı gün.")}${thIp("Kayıt", "Bu dersteki öğrenci kaydı (kare kayıtlı bakış testi olan).")}${thIp("Test", "Kare kayıtlı bakış testi.")}${thIp("Etiketli kare", "Hedefi bilinen kare.")}</tr>
      ${(V.dersler || []).map((d) => `<tr><td>${esc(d.ad || d.ders)} <span class="muted small">${esc(d.ders)}</span></td><td>${d.tarih ? new Date(d.tarih * 1000).toLocaleDateString("tr-TR") : YOK}</td><td class="num">${d.kayit}</td><td class="num">${d.test}</td><td class="num">${sayi(d.etiketli)}</td></tr>`).join("")}</table></div>
      <div class="note">Laboratuvar ve deneme dersleri kayıtta ayrı işaretlenmez; ayrım ders adından okunur.</div></div>
    <div class="card"><h3>Kayıtlar</h3><div class="tbl"><table id="dlKisi"><tr>${thIp("Öğrenci", "Dersteki ad (yeniden adlandırılmış olabilir).")}${thIp("Ders", "Kaydın dersi; katılımcı kodu varsa kod.")}${thIp("Test", "Kare kayıtlı test (parantezde biten).")}${thIp("Etiketli kare", "Hedefi bilinen kare.")}${thIp("Kamera", "Kamera çözünürlüğü.")}${thIp("Gözlük", "Katılımcının beyanı.")}${thIp("GazeLab", "Biten testlerde GazeLab doğruluğu medyanı (px).")}</tr>
      ${V.kisiler.map((k) => `<tr><td>${esc(k.ad || "?")}</td><td class="small">${esc(k.kod ? "kod " + k.kod : (k.ders_ad ? k.ders_ad + " · " + (k.ders || "") : k.kisi))}</td><td class="num">${k.test} (${k.biten})</td><td class="num">${sayi(k.etiketli)}</td>
        <td>${k.kamera.length ? esc(k.kamera.join(", ")) : YOK}</td><td>${k.gozluk.length ? esc(k.gozluk.join(", ")) : YOK}</td><td class="num">${k.gl_medyan == null ? YOK : Math.round(k.gl_medyan) + " px"}</td></tr>`).join("")}</table></div>
      ${V.hatali.length ? `<div class="note">Okunamayan dosyalar: ${V.hatali.map((h) => esc(h.dosya)).join(", ")}</div>` : ""}</div>
    <div class="card"><h3>Yöntem (kendi modelimiz; hazır model ya da başkasının veri seti kullanılmaz)</h3><ol class="small" style="line-height:1.7">
      <li><b>Değerlendirme düzeni:</b> kişi bazında ayırma (bir kişinin bütün testleri ya eğitimde ya testte); medyan ve p90 hata. Mevcut modeller (karmaH, reL…) temel çizgi.</li>
      <li><b>İlk model:</b> yüz noktaları + baş duruşu + göz kesiti → küçük sinir ağı (işlemcide eğitilir); üstüne kişi başına ridge kalibrasyonu (bugünkü yaklaşımın devamı).</li>
      <li><b>Tarayıcıda çalıştırma:</b> GPU sürücüsü olmayan bilgisayarlarda işlemciyle; model 1-2 MB altı, kare hızı en zayıf bilgisayarda ölçülür.</li>
    </ol>
    <h3>Veri toplama</h3><ol class="small" style="line-height:1.7">
      <li>Her öğrenciye kalıcı katılımcı kodu; aynı kişiden farklı günlerde test.</li>
      <li>Daha çok kişi ve çeşitlilik: gözlük, ışık, kamera.</li>
    </ol><div class="note">Ayrıntılı araştırma notu ve kaynaklar: outputs/derin_ogrenme_arastirma.md (sunucu klasöründe).</div></div>`;
  odakBagla(live);
  ["dlDers", "dlAsama", "dlAlan", "dlKisi"].forEach((id) => tabloDuzen(APP.querySelector("#" + id), "derin_" + id));
}

async function viewKalibrasyon(_p, live) {
  const [testler, kalib, ogretmenler] = await Promise.all([aapi("bakis_testleri"), aapi("kalibrasyonlar" + (KAL.ogretmen ? "?ogretmen=" + enc(KAL.ogretmen) : "")), aapi("ogretmenler")]);
  if (!live()) return;
  // Yöntem özeti: bütün bakış testlerinde
  const Y = {};
  for (const s of testler) for (const y of s.yontemler) {
    const o = (Y[y.method] ||= { kod: y.method, ad: y.label, gl: [], km: [], k150: [], en: 0, akt: 0 });
    o.gl.push(y.gl_accuracy_px); o.km.push(y.control_median_px); o.k150.push(y.control_hit150_pct);
  }
  for (const s of testler) { if (s.en_iyi && Y[s.en_iyi.kod]) Y[s.en_iyi.kod].en++; if (s.aktarim?.kod && Y[s.aktarim.kod]) Y[s.aktarim.kod].akt++; }
  const yont = Object.values(Y).map((o) => ({ ...o, glM: medyan(o.gl), kmM: medyan(o.km), k150O: ortalama(o.k150), n: o.gl.filter((x) => x != null).length }))
    .sort((a, b) => (a.glM ?? 1e9) - (b.glM ?? 1e9));
  const px = (v) => (v == null ? YOK : Math.round(v) + " px");
  const tamam = testler.filter((s) => s.status === "completed").length;
  APP.innerHTML = `
    <div class="head"><h1>Kalibrasyon ve model verileri</h1><div class="muted small">Bakış modelini iyileştirmek için toplanan bütün veriler. Kamera görüntüsü yoktur; yalnız sayısal ölçümler.</div></div>
    <div class="card"><h3>İndir</h3>
      <div class="row" style="flex-wrap:wrap;gap:8px">
        <button class="btn primary" id="paket">⬇ Veri paketi (ZIP)</button>
        ${["sessions", "methods", "phases", "session_stats", "gaze", "head", "mouse"].map((k) => `<a class="btn sm" href="/api/testlog/export.csv?kind=${k}">CSV: ${k}</a>`).join("")}
      </div>
      <div class="note">Veri paketi: <code>dersler.db</code> (dersler, öğretmenler, 2 sn örnekler, tam sayfa bakış izi, kurulumlar, ders kalibrasyonları), <code>gazelab.db</code> (bakış testi oturumları ve yöntem ölçüleri) ve bakış testinin ham günlükleri (tıklama başına kareler, öznitelikler). CSV'ler yalnız bakış testi verisidir.</div></div>
    <div class="card"><h3>Yöntem karşılaştırması <span class="muted small">(${testler.length} bakış testi, ${tamam} tamamlanan)</span></h3>
      <div class="tbl"><table id="yontTbl"><tr>${thIp("Yöntem", "Bakış tahmin yöntemi (ad ve kod).")}
        ${thIp("GazeLab doğruluk (medyan)", "Oturum başına GazeLab doğruluğunun (tıklamasız doğrulama noktalarında ortalama hata, px) oturumlar üzerinden medyanı; n = değeri olan oturum.")}
        ${thIp("Kontrol hatası (medyan)", "Oturum başına kontrol noktası medyan hatasının (öğretilmeden ölçülen tıklama noktaları, px) oturumlar üzerinden medyanı.")}
        ${thIp("Kontrol ≤150 px (ort.)", "Kontrol noktalarından hatası ≤150 px olanların oranı (%), oturumlar üzerinden ortalama.")}
        ${thIp("En iyi GazeLab", "Bu yöntemin oturumdaki en düşük GazeLab doğruluk hatasına sahip yöntem olduğu oturum sayısı.")}
        ${thIp("Ders sayfasına aktarıldı", "Bakış testi sonunda ders sayfasına aktarılan yöntem olduğu oturum sayısı.")}</tr>
      ${yont.map((o) => `<tr><td><b>${esc(o.ad || o.kod)}</b> <span class="muted small">${esc(o.kod)}</span></td><td class="num">${px(o.glM)}${nTag(o.n, "oturum")}</td><td class="num">${px(o.kmM)}</td>
        <td class="num">${o.k150O == null ? YOK : "%" + Math.round(o.k150O)}</td><td class="num">${o.en}</td><td class="num">${o.akt}</td></tr>`).join("") || `<tr><td colspan="6" class="yok">Bakış testi yok</td></tr>`}
      </table></div>
      <div class="note">GazeLab doğruluğu: tıklamasız doğrulama noktalarında, nokta öğretilmeden önce ölçülen hata. Kontrol: öğretilmeden ölçülen yeni tıklama noktaları. Satırlar GazeLab medyanına göre sıralı.</div></div>
    <div class="card"><h3>Bakış testi oturumları</h3><div class="tbl"><table id="oturumTbl">
      <tr>${thIp("Tarih", "Bakış testi oturumunun başladığı an.")}${thIp("Durum", "tamamlandı: test sonuna ulaştı; started: yarıda kaldı ya da sürüyor.")}
        ${thIp("Ekran", "Bakış testi sırasında ekran çözünürlüğü (CSS pikseli).")}
        ${thIp("Kamera · yakınlaştırma", "Kamera görüntü çözünürlüğü ve kamera ayarı adımında seçilen yakınlaştırma (×).")}
        ${thIp("Uzaklık", "Kamera ayarı adımında MediaPipe yüz ölçüsünden tahmin edilen uzaklık (cm), ölçüm değil.")}
        ${thIp("En iyi GazeLab", "Bu oturumda GazeLab doğruluk hatası en düşük yöntem ve hatası (px).")}
        ${thIp("Aktarılan model", "Ders sayfasına aktarılan yöntem ve seçim gerekçesi (test günlüğünden).")}${thIp("Ham kayıt", "Oturumun ham kayıt dosyası (JSON).")}</tr>
      ${testler.map((s) => `<tr class="click" data-s="${esc(s.id)}">
        <td class="num" data-v="${s.created ?? ""}">${tarih(s.created)}</td><td>${s.status === "completed" ? "tamamlandı" : s.status ? esc(s.status) : YOK}</td>
        <td class="num">${s.ekran ? esc(s.ekran) : YOK}</td><td class="num">${s.kamera ? esc(s.kamera) : YOK}${s.zoom ? ` · ${s.zoom}×` : ""}</td><td class="num">${s.uzaklik ? s.uzaklik + " cm" : YOK}</td>
        <td>${s.en_iyi ? `${esc(s.en_iyi.ad)} <b>${Math.round(s.en_iyi.gl)} px</b>` : YOK}</td>
        <td>${s.aktarim ? `${esc(s.aktarim.ad || s.aktarim.kod)}<div class="muted small">${esc(s.aktarim.gerekce || "")}</div>` : YOK}</td>
        <td>${s.dosya ? `<button class="btn sm" data-dosya="${esc(s.dosya)}">JSON</button>` : "—"}</td></tr>
        ${KAL.acik === s.id ? `<tr class="ek"><td colspan="8" style="background:var(--surface-2)"><table>
          <tr>${thIp("Yöntem", "Bakış tahmin yöntemi.")}${thIp("GL doğruluk", "GazeLab: tıklamasız doğrulama noktalarında tahmin ile hedef arası ortalama uzaklık (px).")}
            ${thIp("GL kesinlik", "GazeLab: her noktada tahminlerin kendi ortalamalarından sapmasının (karekök ortalama kare) noktalar üzerinden ortalaması (px).")}
            ${thIp("GL düzeltmeli", "GazeLab: aynı noktalara eksen başına doğrusal düzeltme (ölçek + kayma) uydurulduktan sonraki ortalama hata (px); düzeltme aynı noktalardan uydurulur.")}
            ${thIp("Kontrol medyan", "Öğretilmeden ölçülen kontrol tıklamalarında medyan hata (px).")}${thIp("Kontrol ≤150", "Kontrol tıklamalarından hatası ≤150 px olanların oranı (%).")}
            ${thIp("3×3", "Kontrol tıklamalarında tahminin hedefle aynı 3×3 ekran hücresine düşme oranı (%).")}
            ${thIp("Hz", "Kayıt sırasında bu yöntemin bakış örnekleme hızı: örnek sayısı / kapsanan süre.")}</tr>
          ${[...s.yontemler].sort((a, b) => (a.gl_accuracy_px ?? 1e9) - (b.gl_accuracy_px ?? 1e9)).map((y) => `<tr><td>${esc(y.label || y.method)}</td><td class="num">${px(y.gl_accuracy_px)}</td><td class="num">${px(y.gl_precision_px)}</td>
            <td class="num">${px(y.gl_corrected_px)}</td><td class="num">${px(y.control_median_px)}</td><td class="num">${y.control_hit150_pct == null ? YOK : "%" + Math.round(y.control_hit150_pct)}</td>
            <td class="num">${y.control_cell_pct == null ? YOK : "%" + Math.round(y.control_cell_pct)}</td><td class="num">${y.sample_hz == null ? YOK : fix1(y.sample_hz)}</td></tr>`).join("")}
        </table></td></tr>` : ""}`).join("") || `<tr><td colspan="8" class="yok">Bakış testi yok</td></tr>`}
    </table></div><div class="note">Satıra tıklayınca yöntem ayrıntısı açılır.</div></div>
    <div class="card"><div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:8px"><h3 style="margin:0">Ders sayfası kalibrasyonları (${kalib.length})</h3>
      <select id="kalOgr" style="width:auto"><option value="">Bütün öğretmenler</option>${ogretmenler.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("")}</select></div>
      <div class="tbl"><table id="kalibTbl">
      <tr>${thIp("Tarih", "Kalibrasyon raporunun sunucuya ulaştığı an.")}${thIp("Öğretmen", "Dersin öğretmeni.")}${thIp("Ders", "Ders adı ve kodu.")}
        ${thIp("Öğrenci", "Öğrenci adı (“Adları gizle” açıksa katılımcı kodu).")}
        ${thIp("Model", "Ders sayfasında kullanılan bakış modeli (bakış testinden aktarılan; yoksa ana model) ve seçim gerekçesi.")}
        ${thIp("Hata", "Raporun hatası (px): kalibrasyonun kendi doğrulamasında / kontrol noktalarında tahmin ile hedef arası uzaklık.")}
        ${thIp("3×3", "Tahminin hedefle aynı 3×3 ekran hücresine düşme oranı (%). %60 altı kaba mod.")}
        ${thIp("GazeLab", "Aynı yöntemin bakış testindeki GazeLab (tıklamasız) doğrulama hatası (px).")}
        ${thIp("Kamera · yakınlaştırma", "Kalibrasyondaki kamera çözünürlüğü (raporda yoksa o anki kurulumdan) ve yakınlaştırma (×).")}
        ${thIp("Ekran · pencere", "Kalibrasyon anındaki kurulum kaydından ekran ve tarayıcı penceresi boyutu.")}
        ${thIp("Uzaklık", ACK.uzaklik + " Kalibrasyon anındaki kurulum kaydından.")}</tr>
      ${kalib.map((k) => `<tr class="click" data-ogr="${esc(k.code)}/${esc(k.sid)}">
        <td class="num" data-v="${k.t ?? ""}">${tarih(k.t)}</td><td>${k.ogretmen ? esc(k.ogretmen) : '<span class="yok">seçilmedi</span>'}</td>
        <td>${esc(k.ders || "—")} <span class="muted small">${esc(k.code)}</span></td>
        <td>${esc(GIZLE ? k.pcode || "kodsuz" : k.ogrenci || "—")}</td>
        <td>${esc(k.model)}${k.gerekce ? `<div class="muted small">${esc(k.gerekce)}</div>` : ""}</td>
        <td class="num">${px(k.acc)}</td><td class="num">${k.hit3 == null ? YOK : "%" + k.hit3}</td><td class="num">${px(k.gl_acc)}</td>
        <td class="num">${k.kamera ? esc(k.kamera) : YOK}${k.zoom ? ` · ${k.zoom}×` : ""}</td><td class="num">${k.ekran ? esc(k.ekran) : YOK}${k.pencere ? ` · ${esc(k.pencere)}` : ""}</td>
        <td class="num">${k.uzaklik ? Math.round(k.uzaklik) + " cm" : YOK}</td></tr>`).join("") || `<tr><td colspan="11" class="yok">Ders sayfasından gelen kalibrasyon yok</td></tr>`}
    </table></div><div class="note">Hata ve 3×3: ders sayfasına aktarılan yöntemin kontrol noktalarındaki ölçüsü. GazeLab: aynı yöntemin tıklamasız doğrulaması. Satıra tıklayınca öğrencinin ders verisi açılır.</div></div>`;
  $("#kalOgr").value = KAL.ogretmen;
  $("#kalOgr").onchange = (e) => { KAL.ogretmen = e.target.value; route(); };
  const indir = (yol, ad) => dosyaIndir(yol, ad).catch((e) => { if (!(e instanceof Yetkisiz)) toast(e.message); });
  $("#paket").onclick = async (e) => { const b = e.target; b.disabled = true; b.textContent = "Hazırlanıyor…"; await indir("veri_paketi", "dersnabzi_veri.zip"); b.disabled = false; b.textContent = "⬇ Veri paketi (ZIP)"; };
  APP.querySelectorAll("[data-dosya]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); indir("bakis_dosya?ad=" + enc(b.dataset.dosya), b.dataset.dosya); }));
  APP.querySelectorAll("tr[data-s]").forEach((tr) => (tr.onclick = () => { KAL.acik = KAL.acik === tr.dataset.s ? null : tr.dataset.s; route(); }));
  APP.querySelectorAll("tr[data-ogr]").forEach((tr) => (tr.onclick = () => (location.hash = "#ogrenci/" + tr.dataset.ogr.split("/").map(enc).join("/"))));
  tabloDuzen(APP.querySelector("#yontTbl"), "kal_yont");
  tabloDuzen(APP.querySelector("#oturumTbl"), "kal_oturum");
  tabloDuzen(APP.querySelector("#kalibTbl"), "kal_ders");
}

// ---------------------------------------------------------------- yönlendirme
// karma: #<rota>/<parametreler…>; parametreler URL-kodlu. Ders kodu içeren rotalar: ilk parametre = ders kodu.
// sirala null (açılış): en yeni ders üstte (dersler listesinin sırası), ders içinde kamerayı açmamış (cihaz yok) öğrenci en altta, sonra cihazsız dersler
const CIH = { sirala: null, ters: false };
function cihazVarsayilanSira(a, b) {
  const ay = a.cihaz ? 0 : 1, by = b.cihaz ? 0 : 1;
  const dersBos = (r) => (r.dersCihazsiz ? 1 : 0);
  return dersBos(a) - dersBos(b) || a.dersSira - b.dersSira || ay - by;
}
const CIH_SUTUN = [
  ["ders", "Ders", (r) => r.ders || r.code],
  ["ogrenci", "Öğrenci", (r) => r.ogrenci],
  ["tarayici", "Tarayıcı", (r) => [r.cihaz?.tarayici, r.cihaz?.tarayiciSurum].filter(Boolean).join(" ") || null],
  ["os", "İşletim sistemi", (r) => r.cihaz?.isletimSistemi],
  ["cekirdek", "Çekirdek", (r) => r.cihaz?.cekirdek],
  ["ram", "RAM (≈GB)", (r) => r.cihaz?.bellekGB],
  ["gpu", "GPU", (r) => r.cihaz?.gpu],
  ["kamera", "Kamera", (r) => [r.cihaz?.kamera, r.cihaz?.kameraCozunurluk].filter(Boolean).join(" ") || null],
  ["fpsAyar", "Ayar fps", (r) => r.cihaz?.kameraFpsAyar],
  ["fpsOlc", "Ölçülen fps", (r) => r.cihaz?.kameraFpsOlculen],
  ["isl", "İşlenen fps", (r) => r.cihaz?.islemeFps],
  ["bakis", "Bakış testi", (r) => (r.bakis ? BAKIS_AD[r.bakis.durum] || r.bakis.durum : null)],
  ["gl", "GazeLab hatası (px)", (r) => r.bakis?.gl_acc],
  ["model", "Aktarılan model", (r) => r.bakis?.model],
  // 09.12: ayrıntı (yonetim.CIHAZ_DETAY_ALAN): kurulumun cihazTam'ı + son biten bakış testi
  ["delegate", "MediaPipe", (r) => r.cihaz?.delegate],
  ["isci", "Yüz bulucu işçide", (r) => evetHayir(r.cihaz?.isci)],
  ["isciGec", "İşçi gecikmesi ms", (r) => r.cihazDetay?.isciGecikmeMs],
  ["ekran", "Ekran", (r) => r.cihazDetay?.ekran],
  ["ekranKul", "Kullanılabilir ekran", (r) => r.cihazDetay?.ekranKullanilabilir],
  ["pencere", "Tarayıcı alanı", (r) => r.cihazDetay?.pencere],
  ["dpr", "Piksel oranı", (r) => r.cihazDetay?.dpr],
  ["renk", "Renk derinliği", (r) => r.cihazDetay?.renkDerinligi],
  ["tamEkran", "Tam ekran", (r) => evetHayir(r.cihazDetay?.tamEkran)],
  ["inc", "Ekran inç (ölçülen)", (r) => r.cihazDetay?.ekranInc],
  ["gozluk", "Gözlük / lens", (r) => r.cihazDetay?.gozluk],
  ["uzaklik", "Uzaklık cm", (r) => r.cihazDetay?.uzaklikCm],
  ["kamYer", "Kamera konumu", (r) => KAMYER_AD[r.cihazDetay?.kameraKonum] || r.cihazDetay?.kameraKonum],
  ["kamTur", "Kamera türü", (r) => KAMTUR_AD[r.cihazDetay?.kameraTur] || r.cihazDetay?.kameraTur],
  ["izleme", "Hareketli nokta (en iyi)", (r) => r.cihazDetay?.izlemeEnIyi],
  ["kamMaks", "Kamera en yüksek", (r) => r.cihazDetay?.kameraMaks],
  ["kamSay", "Kamera sayısı", (r) => r.cihazDetay?.videoGirisSayisi],
  ["heap", "JS bellek sınırı MB", (r) => r.cihazDetay?.jsHeapMB],
  ["webgl2", "WebGL2", (r) => evetHayir(r.cihazDetay?.webgl2)],
  ["webgpu", "WebGPU", (r) => evetHayir(r.cihazDetay?.webgpu)],
  ["gpuMimari", "GPU mimarisi", (r) => r.cihazDetay?.webgpuMimari],
  ["gpuVendor", "GPU üretici", (r) => r.cihaz?.gpuVendor],
  ["agTur", "Ağ türü", (r) => r.cihazDetay?.agTuru],
  ["agHiz", "Ağ hızı Mbps", (r) => r.cihazDetay?.agHizMbps],
  ["agRtt", "Ağ gecikmesi ms", (r) => r.cihazDetay?.agGecikmeMs],
  ["dil", "Dil", (r) => r.cihazDetay?.dil],
  ["saat", "Saat dilimi", (r) => r.cihazDetay?.saatDilimi],
  ["dokun", "Dokunmatik nokta", (r) => r.cihazDetay?.dokunmatikNokta],
];
// 09.12: her sütunun açıklaması. Değerler öğrencinin son kurulum kaydından (cihazTam: sayfa açılıp bakış modeli yüklenince bir kez toplanır);
// "bakış testi" yazanlar öğrencinin son biten bakış testi dosyasından.
const CIH_IPUCU = {
  ders: "Ders adı (yoksa kodu).",
  ogrenci: "Öğrenci adı (“Adları gizle” açıksa katılımcı kodu ya da kodsuz-N).",
  tarayici: "Tarayıcı adı ve sürümü.",
  os: "Tarayıcının bildirdiği platform; yoksa userAgent'tan (Windows 10 ile 11 ayrılamaz).",
  cekirdek: "Mantıksal işlemci çekirdeği sayısı (navigator.hardwareConcurrency).",
  ram: "navigator.deviceMemory (GB): tarayıcı en çok 8'e yuvarlar; gerçek bellek daha fazla olabilir.",
  gpu: "WebGL'in bildirdiği ekran kartı adı.",
  kamera: "Kameranın tarayıcıdaki adı ve görüntü çözünürlüğü.",
  fpsAyar: "Kameraya ayarlanan kare hızı (getSettings frameRate); gerçek hız değildir.",
  fpsOlc: "Kameranın gerçekte ölçülen kare hızı (son biten bakış testinden).",
  isl: "Yüz bulucunun saniyede gerçekten işlediği kare; kurulumda yoksa dersin ham ölçümlerinin medyanı (sekme görünürken).",
  bakis: "Son bakış testi denemesinin durumu: başlamadı / sürüyor / bitti / bitmedi (bitti ama model aktarılmadı) / durdu (kalibrasyon yarıda durdu).",
  gl: "GazeLab doğrulamasında derse aktarılan modelin noktalardan ortalama uzaklığı (piksel). Küçük = iyi; 250 px altı geçer.",
  model: "Bakış testi sonunda ders sayfasına aktarılan bakış modeli.",
  delegate: "MediaPipe yüz bulucunun çalıştığı birim (GPU ya da CPU).",
  isci: "Yüz bulucu Web Worker'da mı (evet) ana iş parçacığında mı (hayır).",
  isciGec: "İşçi yolunda kare yakalamadan sonuca ortalama süre (ms); kurulumda yoksa dersin ham ölçümlerinin medyanı.",
  ekran: "Ekran çözünürlüğü (screen.width×height, CSS pikseli).",
  ekranKul: "Görev çubuğu vb. dışında kullanılabilir ekran alanı (screen.availWidth×availHeight).",
  pencere: "Tarayıcının sayfa alanı (innerWidth×innerHeight), cihaz bilgisi toplandığı anda.",
  dpr: "Cihaz piksel oranı (devicePixelRatio): bir CSS pikselinin kaç fiziksel piksel olduğu.",
  renk: "Ekran renk derinliği (screen.colorDepth, bit).",
  tamEkran: "Cihaz bilgisi toplandığı anda sayfa tam ekran mıydı.",
  inc: "Bakış testinde belirlenen ekran köşegeni (inç): kart yöntemiyle ölçüldüyse kart sonucu, değilse testin kaydettiği değer (hangi yolla girildiği bu sütunda görünmez).",
  gozluk: "Bakış testinde katılımcının beyanı: gözlük / lens.",
  uzaklik: "Kameraya uzaklık: MediaPipe yüz ölçüsünden tahmin (cm), son kurulum kaydından.",
  kamYer: "Katılımcının beyanı: kamera ekranın neresinde.",
  kamTur: "Katılımcının beyanı: dizüstü (dahili) ya da ayrı (USB) kamera.",
  izleme: "Bakış testindeki hareketli noktada en iyi yöntemin medyan hatası (piksel; işleme gecikmesi dahil).",
  kamMaks: "Kameranın bildirdiği en yüksek çözünürlük ve fps (getCapabilities).",
  kamSay: "Tarayıcının gördüğü video girişi (kamera) sayısı.",
  heap: "JavaScript bellek sınırı (performance.memory.jsHeapSizeLimit, MB); yalnız Chromium tarayıcılar verir.",
  webgl2: "Tarayıcıda WebGL2 var mı.",
  webgpu: "Tarayıcıda WebGPU var mı.",
  gpuMimari: "WebGPU bağdaştırıcısının bildirdiği GPU mimarisi.",
  gpuVendor: "WebGL'in bildirdiği GPU üreticisi.",
  agTur: "Tarayıcının tahmin ettiği ağ türü (navigator.connection.effectiveType: 4g, 3g …).",
  agHiz: "Tarayıcının tahmin ettiği indirme hızı (navigator.connection.downlink, Mbps).",
  agRtt: "Tarayıcının tahmin ettiği ağ gidiş-dönüş süresi (navigator.connection.rtt, ms).",
  dil: "Tarayıcı dili (navigator.language).",
  saat: "Tarayıcının saat dilimi.",
  dokun: "Dokunmatik ekranın desteklediği en çok dokunma noktası (navigator.maxTouchPoints); 0 = dokunmatik yok.",
};
// 09.12: bakış testindeki kamera konumu sorusunun seçenekleri (bakis_test.html KAMYER_AD / KAMTUR_AD ile aynı)
const KAMYER_AD = { ust_orta: "üstte ortada", ust_sol: "üstte solda", ust_sag: "üstte sağda", alt: "altta", sol: "solda", sag: "sağda", bilmiyorum: "bilmiyor" };
const KAMTUR_AD = { dahili: "dizüstü (dahili)", harici: "ayrı (USB)", bilmiyorum: "bilmiyor" };
function evetHayir(v) { return v == null ? null : v ? "evet" : "hayır"; }
const CIH_SAYFA = 50;   // sayfa başına satır
async function viewCihazlar(_p, live) {
  const liste = await aapi("dersler");
  const sonuc = await Promise.allSettled(liste.map((l) => aapi(`ders?code=${enc(l.code)}`)));
  const yetkisiz = sonuc.find((r) => r.status === "rejected" && r.reason instanceof Yetkisiz);
  if (yetkisiz) throw yetkisiz.reason;
  const dd = sonuc.filter((r) => r.status === "fulfilled").map((r) => r.value);
  const okunamadi = sonuc.length - dd.length;
  if (!live()) return;
  const satirlar = [];
  dd.forEach((d, dersSira) => {   // dersler listesi en yeniden eskiye gelir
    const ad = adlar(d.ogrenciler), dersCihazsiz = !d.ogrenciler.some((s) => s.cihaz);
    for (const s of d.ogrenciler) satirlar.push({ ders: d.ders.name || d.ders.code, code: d.ders.code, sid: s.sid, ogrenci: ad(s.sid), cihaz: s.cihaz, cihazDetay: s.cihazDetay, bakis: s.bakis, dersSira, dersCihazsiz });
  });
  const sirali = () => {
    if (!CIH.sirala) return satirlar.slice().sort(cihazVarsayilanSira);
    const f = CIH_SUTUN.find((c) => c[0] === CIH.sirala) || CIH_SUTUN[0], dir = CIH.ters ? -1 : 1;
    return satirlar.slice().sort((a, b) => {
      const x = f[2](a), y = f[2](b);
      if (x == null && y == null) return 0;
      if (x == null) return 1;               // veri yok her zaman sonda
      if (y == null) return -1;
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "tr")) * dir;
    });
  };
  const hucre = (c, r) => { const v = c[2](r); return v == null ? YOK : esc(v); };
  let sayfa = 0;
  const ciz = () => {
    const tum = sirali(), sSay = Math.max(1, Math.ceil(tum.length / CIH_SAYFA));
    sayfa = Math.min(Math.max(sayfa, 0), sSay - 1);
    const gorunen = tum.slice(sayfa * CIH_SAYFA, (sayfa + 1) * CIH_SAYFA);
    const sayfaHtml = sSay > 1 ? `<div class="sayfala"><button class="btn sm" data-sf="-1" ${sayfa ? "" : "disabled"}>‹ Önceki</button>
        <span class="muted small">Sayfa ${sayfa + 1} / ${sSay} · ${sayfa * CIH_SAYFA + 1}–${sayfa * CIH_SAYFA + gorunen.length} / ${tum.length}</span>
        <button class="btn sm" data-sf="1" ${sayfa < sSay - 1 ? "" : "disabled"}>Sonraki ›</button></div>` : "";
    APP.innerHTML = `<div class="head"><h1>Cihazlar</h1><div class="muted small">${CIH.sirala ? "" : "en yeni ders üstte (sıralamak için başlığa tıklayın) · "}${satirlar.length} öğrenci · ${dd.length} ders${okunamadi ? ` · <b>${okunamadi} ders okunamadı</b>` : ""} · değerler öğrencinin son kurulum kaydından
        <button class="btn sm" id="cihCsv" style="margin-left:8px">CSV (cihazlar)</button></div></div>
      <div class="card">${sayfaHtml}<div class="tbl"><table class="cih-tbl">
        <tr>${CIH_SUTUN.map((c) => `<th data-s="${c[0]}" style="cursor:pointer" title="${esc(CIH_IPUCU[c[0]] || "Sırala")}">${ip(c[1], CIH_IPUCU[c[0]])}${CIH.sirala === c[0] ? (CIH.ters ? " ▼" : " ▲") : ""}</th>`).join("")}</tr>
        ${gorunen.map((r) => `<tr class="click" data-h="${esc(r.code)}/${esc(r.sid)}">${CIH_SUTUN.map((c) => `<td class="${/^(cekirdek|ram|fps|isl|gl)/.test(c[0]) ? "num" : ""}">${hucre(c, r)}</td>`).join("")}</tr>`).join("")}
      </table></div>${sayfaHtml}${satirlar.length ? "" : '<div class="muted" style="padding:10px 4px">Kayıtlı öğrenci yok.</div>'}
      <div class="note">Ayar fps: kameraya istenen/ayarlanan değer (getSettings). Ölçülen fps: kamera karelerinin gerçekte ölçülen hızı (kayıtta yoksa "veri yok").
        Ölçülen fps ders kurulumunda ölçülmez; öğrencinin son biten bakış testinden alınır.
        GazeLab hatası (px): bakış testinin GazeLab doğrulamasında, derse aktarılan modelin noktalardan ortalama uzaklığı (küçük = iyi; 250 px altı geçer).
        Ekran inç, gözlük: bakış testinde ölçülen/sorulan. Diğer ayrıntılar öğrencinin son kurulum kaydından.
        İşlenen fps: yüz bulucunun işlediği kare hızı. RAM tarayıcı tarafından en çok 8 GB'a yuvarlanır; işlemci modeli tarayıcıdan alınamaz. "veri yok": kayıtta bu değer bulunmuyor.</div></div>`;
    APP.querySelectorAll("th[data-s]").forEach((th) => (th.onclick = () => { CIH.ters = CIH.sirala === th.dataset.s ? !CIH.ters : false; CIH.sirala = th.dataset.s; sayfa = 0; ciz(); }));
    APP.querySelectorAll("[data-sf]").forEach((b) => (b.onclick = () => { sayfa += +b.dataset.sf; ciz(); }));
    const ilk = APP.querySelector(".cih-tbl th");
    if (ilk) APP.querySelector(".cih-tbl").style.setProperty("--cih-s1", ilk.offsetWidth + "px");
    APP.querySelectorAll("tr[data-h]").forEach((tr) => (tr.onclick = () => { const i = tr.dataset.h.indexOf("/"); location.hash = `#ogrenci/${enc(tr.dataset.h.slice(0, i))}/${enc(tr.dataset.h.slice(i + 1))}`; }));
    $("#cihCsv").onclick = () => metinIndir(csvMetin([CIH_SUTUN.map((c) => c[1]), ...sirali().map((r) => CIH_SUTUN.map((c) => c[2](r)))]), "dersnabzi_cihazlar.csv");
  };
  ciz();
}

const ROUTES = {
  dersler: { view: viewDersler },
  ders: { view: viewDers, dersli: true },
  materyal: { view: viewMateryal, dersli: true },
  ogrenci: { view: viewOgrenci, dersli: true },
  karsilastirma: { view: viewKarsilastirma },
  katilimcilar: { view: viewKatilimcilar },
  ogretmenler: { view: viewOgretmenler },
  kalibrasyon: { view: viewKalibrasyon },
  cihazlar: { view: viewCihazlar },
  ekranlar: { view: viewEkranlar },
  derin: { view: viewDerin },
};

function karma() {
  const [r, ...p] = location.hash.replace(/^#/, "").split("/").map((s) => { try { return decodeURIComponent(s); } catch { return s; } });
  return ROUTES[r] ? { r, p } : { r: "dersler", p: [] };
}

const GENIS = new Set(["dersler", "ders", "ogrenci", "cihazlar", "kalibrasyon", "derin", "materyal", "karsilastirma", "katilimcilar", "ogretmenler", "ekranlar"]);
async function route() {
  if (!KEY) return askKey();
  const { r, p } = karma(), R = ROUTES[r];
  if (R.dersli) p[0] = String(p[0] || "").toUpperCase();
  CTX.code = R.dersli ? p[0] : null;
  cubukGuncelle(r);
  APP.classList.toggle("genis", GENIS.has(r));   // tablo ağırlıklı sayfalar ekranı kaplar
  const seq = ++navSeq, live = () => seq === navSeq;
  onResize = null; ipucu(null);
  APP.innerHTML = '<div class="card muted">Yükleniyor…</div>';
  try { await R.view(p, live); }
  catch (e) {
    if (e instanceof Yetkisiz || !live()) return;
    APP.innerHTML = `<div class="card"><b>Yüklenemedi:</b> ${esc(e.message)} <a href="#dersler" style="margin-left:8px">Dersler</a></div>`;
  }
}

function cubukGuncelle(r) {
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.r === r || (a.dataset.r === "dersler" && ROUTES[r]?.dersli)));
  const sel = $("#dersSec");
  if (CTX.code && ![...sel.options].some((o) => o.value === CTX.code)) sel.add(new Option(CTX.code, CTX.code));
  sel.value = CTX.code || "";
  $("#csvHam").classList.toggle("hidden", !CTX.code);
  $("#csvUzun").title = CTX.code ? `Uzun biçim CSV: ${CTX.code}` : "Uzun biçim CSV: tüm dersler";
}

async function dersSeciciYukle() {
  try {
    const liste = await aapi("dersler");
    const sel = $("#dersSec");
    sel.innerHTML = '<option value="">Ders seç…</option>' + liste.map((d) =>
      `<option value="${esc(d.code)}">${esc(d.name || d.code)} · ${esc(d.code)}</option>`).join("");
    sel.value = CTX.code || "";
  } catch { /* 403 → anahtar formu zaten açıldı */ }
}

// üst çubuk
$("#gizle").checked = GIZLE;
$("#gizle").onchange = (e) => { GIZLE = e.target.checked; ss.set(GIZLE_K, GIZLE ? "1" : "0"); route(); };
$("#dersSec").onchange = (e) => { if (e.target.value) location.hash = "#ders/" + enc(e.target.value); };
const csvTik = (tur) => () => csvIndir(tur, CTX.code).catch((e) => { if (!(e instanceof Yetkisiz)) toast(e.message); });
$("#csvUzun").onclick = csvTik("uzun");
$("#csvHam").onclick = csvTik("ham");
$("#cikis").onclick = () => { onbellekTemizle(null); _esik = null; askKey(""); };
addEventListener("hashchange", route);
addEventListener("resize", () => onResize && onResize());

if (KEY) { dersSeciciYukle(); route(); } else askKey();
