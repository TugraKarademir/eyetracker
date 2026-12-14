// student.js sendMetrics: sunucuya giden ölçüm gövdesinde bakış (gaze), ekran, kurulum, kalibrasyon (...kal) ve sekme/odak alanları
// GERÇEKTEN (yorum dışında) bulunmalı. 11.12'de (0356f3a) bir açıklama satırın ortasına eklenince bu alanlar `//` yorumunun içinde
// kaldı: öğretmen panelinde ısı haritası, bakış bölgesi ve kalibrasyon boş geliyordu (14.12 bildirimi).
// Çalıştırma: node tests/ogrenci_govde.test.mjs
import fs from "node:fs";
import assert from "node:assert/strict";

const kod = fs.readFileSync(new URL("../static/student.js", import.meta.url), "utf8");
const bas = kod.indexOf("const govde = { code: CODE, sid: SID, attention");
assert.ok(bas > 0, "sendMetrics gövdesi bulunamadı");
const son = kod.indexOf("};", bas);
const govde = kod.slice(bas, son)
  .split(/\r?\n/).map((s) => s.replace(/\/\/.*$/, "")).join("\n");   // satır yorumlarını at: yalnız gerçekten gönderilen kod kalsın
for (const alan of ["gaze: g", "ekran: ekranBilgi()", "kurulum", "...kal", "tabHidden: document.hidden", "odakYok:", "eyesClosed:", "face: yuz", "lookingAway:", "hse:"])
  assert.ok(govde.includes(alan), `ölçüm gövdesinde yorum dışında yok: ${alan}`);
console.log("ogrenci_govde: tamam");
