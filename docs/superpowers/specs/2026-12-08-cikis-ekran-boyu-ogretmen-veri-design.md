# Çıkışta veri kaybı, ekran boyutu ve öğretmen ekranında veri durumu (08.12.2026)

Kullanıcı kararları (08.12.2026): çıkış için üç yöntem birlikte; ekran boyutu kart + inç (biri zorunlu, "Bilmiyorum" geçerli);
otomatik tespit şimdilik canlıya eklenmez, kart/inç verisi birikince iris tahmini çevrim dışı karşılaştırılır, monitör adı okuma
o sonuca göre konuşulur; gözlük sorusu zorunlu, "Belirtmek istemiyor" kalır; 478 yüz noktası tutulur. Öğretmen ekranında bu
bilgiler ve "veri geliyor mu" görünür (kullanıcı isteği, aynı gün).

## Neden
Tarayıcı sayfa kapanırken en çok ~64 KB gönderebilir (sendBeacon / fetch keepalive); kare partisi ~1 MB. Kapanışa güvenen yöntem
kare verisini kurtaramaz, "cikis" olayı da çoğu zaman gitmez.

## Yaklaşım
1. **Sunucu çıkışı kendisi yazar** (`server.py` `cikis_tespit`, `sunucu_olay_yaz`): öğrencinin 2 sn'lik `/api/metrics` nabzı
   `OFFLINE_AFTER` (8 sn) kesilince `ders_olay/<DERS>_<sid>.jsonl` dosyasına `{"kaynak": "sunucu", "olaylar": [[son nabız ep,
   "cikis_sunucu", {esikSn, tespitEp}]]}`; nabız dönünce `donus` (`boslukSn`). Bir kez yazılır; demo hariç; hiç nabız gelmediyse
   yazılmaz. LOCK altında kuyruğa konur, dosyaya ticker LOCK dışında yazar (TESTLOG_LOCK → LOCK sırası korunur).
2. **3 sn'de bir gönderim** (`student.js`, önceden 10 sn): kayıp en çok ~3 sn.
3. **Tarayıcı yedeği** (`static/ders_yedek.js`, IndexedDB): sekme gizlenince, sayfa kapanırken ve gönderim başarısız olunca
   uçuştaki + bekleyen kare/beden/olay yazılır; her şey gidince silinir. Sayfa yeniden açılınca `yedekten: true` ile gönderilir
   (sunucu satıra `"yedekten": true` yazar). Uçuştaki parti iki kez gelebilir: analizde `ep` ile ayıklanır. 4xx'te kayıt atılır,
   ağ hatasında kalan parçalar saklanır.
4. **Ekran boyutu** (`static/ekran_boyu.js`, bakış testi kamera adımı): kart çerçevesi (ISO/IEC 7810 ID-1, 85,60 × 53,98 mm)
   kaydırıcıyla karta eşitlenir → `pxMm`, `ekranMm`, `kartInc`; ya da inç listesi / "Bilmiyorum". Kayıt: `katilimci.ekranBoyu`
   `{yontem: kart|inc|bilmiyorum, inc, kartInc, pxMm, kartGenPx, ekranMm, ekranCss, dpr, kaynak, t}`; ölçülmeyen alan null.
   Aynı çözünürlükte önceki ölçüm tarayıcıda saklanır (`kaynak: "kayitli"`), öğrenci değiştirebilir. Rapor üzerinden ders
   başlığına (`baslik.ekranBoyu`) da gider.
5. **Öğretmen ekranı** (`static/veri_durum.js`, `teacher.js`): kartta "📡 Veri: geliyor / gecikiyor / gelmiyor" (son kare ≤15 sn /
   ≤60 sn / üstü), kare sayısı, yüz noktalı kare yüzdesi, sunucunun gördüğü çıkış sayısı; "👓 gözlük · 📏 ekran boyu". Ayrıntı
   penceresinde "Veri akışı ve katılımcı" kutusu. Sunucu `public_student` → `veri` (sayaçlar + son partiden bu yana sn),
   `katilimci`, `cikisN`; hiç gelmediyse `veri: null` ("veri yok").

Ek düzeltme: bakış testi kare dosyası başlığında `gozluk, n, tasma, hata` bir yorumun içinde kalmıştı (kayda girmiyordu); koda alındı.

## Testler
`tests/ekran_boyu.test.mjs`, `tests/ders_yedek.test.mjs`, `tests/veri_durum.test.mjs`, `tests/test_sunucu.py` `VeriDurumuVeCikis`.
Tarayıcı testleri kullanıcıda.

## Açık kalan
- Sunucu değişiklikleri yeniden başlatma ister; 24 saatten eski açık dersler (CYTW2D) canlı listeden düşer, diskteki veri kalır.
- Onay metni güncellenmedi (kullanıcı kararı); metin "görüntü saklanmaz" diyor, tam kayıtta göz kesiti ve yüz noktaları saklanıyor.
