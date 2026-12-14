// static/bekleyen.js: kalıcı gönderim (sahte depo + sahte fetch ile)
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
const ctx = {}; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../static/bekleyen.js", import.meta.url), "utf8"), ctx);
const { olustur } = ctx.Bekleyen;
const sahteDepo = () => { const m = new Map(); return { m, yaz: async (k) => { m.set(k.id, k); }, sil: async (id) => { m.delete(id); }, hepsi: async () => [...m.values()] }; };
{ // başarılı gönderim: önce saklanır, kabul edilince silinir
  const d = sahteDepo(); let gorulen = null;
  const B = olustur(d, async (u, o) => { gorulen = d.m.has("kare_1"); return { ok: true, status: 200 }; });
  await B.gonder({ id: "kare_1", url: "/api/testlog-kare", govde: "x" });
  assert.equal(gorulen, true); assert.equal(d.m.size, 0);
}
{ // kesilen ya da reddedilen gönderim: kayıt kalır (veri atılmaz), sonra yeniden gönderilir
  const d = sahteDepo();
  const B = olustur(d, async () => { throw new Error("tarayıcı kapandı"); });
  await assert.rejects(B.gonder({ id: "kare_2", url: "/u", govde: "y", basliklar: { "Content-Encoding": "gzip" } }));
  const B500 = olustur(d, async () => ({ ok: false, status: 500 }));
  await B500.gonder({ id: "testlog_2", url: "/v", govde: "z" });
  assert.equal(d.m.size, 2);
  const giden = [];
  const B2 = olustur(d, async (u, o) => { giden.push([u, o.body, o.headers]); return { ok: u === "/u", status: u === "/u" ? 200 : 503 }; });
  assert.deepEqual({ ...(await B2.yenidenGonder()) }, { gonderilen: 1, kalan: 1 });
  assert.deepEqual(giden.find((g) => g[0] === "/u"), ["/u", "y", { "Content-Encoding": "gzip" }]);
  assert.deepEqual([...d.m.keys()], ["testlog_2"]);
}
{ // depo yazılamasa da gönderim yapılır
  const B = olustur({ yaz: async () => { throw new Error("kota"); }, sil: async () => {}, hepsi: async () => [] }, async () => ({ ok: true }));
  assert.equal((await B.gonder({ id: "a", url: "/u", govde: "" })).ok, true);
}
{ // yeni kayıt (başka sayfa hâlâ gönderiyor olabilir) yaş sınırıyla atlanır; eskisi gönderilir
  const d = sahteDepo(); d.m.set("yeni", { id: "yeni", url: "/a", govde: "", t: Date.now() }); d.m.set("eski", { id: "eski", url: "/b", govde: "", t: Date.now() - 600000 });
  const giden = []; const B = olustur(d, async (u) => { giden.push(u); return { ok: true }; });
  assert.deepEqual({ ...(await B.yenidenGonder(180000)) }, { gonderilen: 1, kalan: 0 });
  assert.deepEqual(giden, ["/b"]); assert.deepEqual([...d.m.keys()], ["yeni"]);
}
console.log("bekleyen: tamam");
