# Yüksek çözünürlüklü kamera: yüzü izleyen kırpma, kamera modu, eğitim için büyük göz kesiti

Tarih: 2026-12-08 · Durum: taslak, kullanıcı onayı bekliyor (açık soru kalmadı) · Dal: labtest

## Amaç ve neden

Kullanıcı test için iki 4K kamera alıyor: Dell Pro 7 WB726 (4K 60 fps, 90° görüş) ve OBSBOT Meet Flip
(4K 30 fps / 1080p 60 fps, 16:9'da 72°). Amaç **test amaçlı, mümkün olduğunca çok ve iyi veri toplamak; bu veriyle
model eğitmek**. Uygulama bugün kamerayı her yerde 1280×720 ister; 4K kameranın fazladan pikseli hiçbir yere
ulaşmaz. Bu iş, kameranın verdiği gerçek pikseli bakış modeline ve kayda taşır.

Kullanıcının kararları (08.12):
- Yol: **A** (kendi yazılımımızla yüzü izleyen kırpma) + **C** (kamerayı yüksek çözünürlükte açmak) + kalibrasyondan
  sonra kamera ayarlarını sabitlemek. Kameranın kendi yapay zekâ takibi (B) bu işte kullanılmaz.
- Kameranın kendi kadraj takibi: değerleri (pan/tilt/zoom) **okunabiliyorsa kayda girsin**; kameralar gelince kısa bir
  ölçüm sayfasıyla bu değerlerin takiple değişip değişmediği görülecek. Değerden kalibrasyon düzeltmesi bu işin
  dışında; ölçüm sonucuna göre ayrıca tasarlanır.
- Çözünürlük **sabit olmayacak**: kamera değişebilir; uygulama kameranın desteklediğine göre açar.
- Farklı çözünürlükler denenecek: (1) kamera hep en yüksekte, düşük çözünürlükler sonradan kayıttan küçültülerek
  karşılaştırılır; (2) bakış testinde isteğe bağlı "mod sırası": her oturum kameranın sıradaki modunda açılır.
- Öneri listesinden 1–4 kabul edildi. **Video kaydı olmayacak.** Hareketli hedef görevi ve iki kamerayla aynı anda
  kayıt sonraki işler (bu tasarımda yok).

## Bugün ne var (koddan)

- Kamera açılışı: `student.js:50` ve `bakis_test.html:429` → `{ width: { ideal: 1280 }, height: { ideal: 720 } }`,
  kare hızı istenmiyor. Masaüstü sarmalayıcısı (`masaustu/kamera.js`) seçilen çözünürlüğü `ideal` olarak yazar
  (seçenekler: Otomatik / 1280×720 / 1920×1080).
- Dijital yakınlaştırma: `gaze.js` `_kaynak()` videodan `zoomC` merkezli, `vw/zoom × vh/zoom` boyutunda kırpar
  (en çok 3×). Merkez bakış testinin kamera ayarı adımında seçilir ve **kare kare kaymaz** (yorum: "öznitelikler
  tutarlı kalır"). Kırpma `lmK` ile kayda girer (`[w,h,x0,y0,cw,ch,vw,vh]`).
- Donanım yakınlaştırması yalnız bakış testinde, kamera `zoom` yeteneği veriyorsa (`bakis_test.html:2240`).
- Göz kesiti (`re_yama.js`): her göz 40×20 gri, kaynaktan küçültülerek; kare kaydında `re` (~1600 sayı/kare).
- Kalibrasyon geri yükleme (`gaze.js` `restore`): `report.kamera` (`"WxH"`) şimdiki video boyutuyla aynı değilse
  kullanılmaz. Kamera adı bakılmaz.
- **Zaten var olanlar (yeniden yapılmayacak):**
  - Kare zamanlaması: her kare satırında `ct` (kameranın yakaladığı an), `pf` (gösterilen kare sayacı);
    `kaliteSayaci` kaçan kamera karelerini (`kameraAtlanan`) ve kareler arası süreyi özetler (`kare_kayit.js`).
  - Kamera ayarlarının izlenmesi: `olay_gunlugu.js` başta tüm ayarları ve yetenek aralıklarını yazar, sonra her
    saniye bakıp değişen alanları ("kamera" olayı) yazar; listede `pan`, `tilt`, `zoom`, `faceFraming`,
    `exposure*`, `focus*`, `whiteBalance*` var.
  - Açılışta gelen çözünürlük/fps ve kamera yetenekleri `cihaz.js` ve bakış testi günlüğünde kayıtlı.

## Hedefler

1. **Kamera modu seçimi (sabit değil).** Kamera açılınca yetenekleri okunur; öğrenci sayfası ve bakış testi
   kameranın desteklediği en yüksek çözünürlükte açar. Birden çok kare hızı varsa en yüksek çözünürlükte en yüksek
   kare hızı. Bakış testinde isteğe bağlı **mod sırası** (aşağıda).
2. **Mod gerçekten açıldı mı kontrolü.** İstenen mod ile gelen (`getSettings`) karşılaştırılır. Tutmazsa
   (ör. USB 2'ye takılı 4K kamera 720p'ye düştü) ekranda görünür uyarı + kayda "kameraMod" olayı:
   `{ istenen, gelen, yetenek }`. Ders akışı durmaz. **Uyarı ölçütü (benim kararım):** ekran uyarısı yalnız
   çözünürlük istenenden düşükse ya da kare hızı istenenin yarısından azsa çıkar; her farklılık (ör. OBSBOT'ta 4K60
   istenip 4K30 gelmesi) uyarısız olarak "kameraMod" olayına yazılır. `getCapabilities` çözünürlük başına kare hızı
   vermediği için istenen mod "en yüksek çözünürlük + yetenekteki en yüksek kare hızı" olarak denenir, gelen
   gerçek mod kaydedilir.
3. **Yüzü izleyen yazılım kırpması.** Kaynak 1280×720'den büyükse modele **sabit boyutlu bir kırpma penceresi**
   gider; pencere yüzü izler. Yakınlaştırma kaydırıcısı bugünkü gibi kalır (pencere boyutunu belirler).
4. **Konumdan bağımsız öznitelikler.** Kırpma penceresi kaydığında bakış tahmini bozulmamalı: mutlak konuma bağlı
   her değer tam kamera karesine çevrilir (aşağıda "Koordinatlar").
5. **Eğitim için büyük göz kesiti.** Modelin kullandığı 40×20 kesite ek olarak kayda yüksek çözünürlüklü göz
   kesiti yazılır (`reB`).
6. **Kamera ayarlarını sabitleme.** Kalibrasyon bitince kamera izin veriyorsa odak, pozlama ve beyaz dengesi o anki
   değerlerinde elle (manual) moda alınır; sabitlenemeyenler kayda yazılır. Kalibrasyon başlarken otomatiğe döner.
7. **Kamera kimliği kalibrasyonda.** `report` kamera adını (`label`) ve modu tutar; `restore` adı veya çözünürlüğü
   tutmayan kalibrasyonu kullanmaz.
8. **Pan/tilt/zoom okunabilsin.** Kamera açılırken PTZ izni istenir ki `getSettings` pan/tilt/zoom versin
   (mevcut "kamera" olayı değişimleri zaten yazar). Kameranın takibi açıkken değerlerin değişip değişmediğini
   görmek için küçük bir **ölçüm sayfası**.

## Hedef olmayanlar / yapılmayacaklar

- Video kaydı yok; kamera görüntüsü kayda yalnız bugünkü biçimlerde (göz kesiti sayıları, yüz noktaları) girer.
- Yapay zekâyla büyütme (super-resolution) yok: pikseli uydurur, "yalan veri yok" ilkesine ters.
- Kameranın kendi takibinden (B) kalibrasyon düzeltmesi yok; yalnız kayıt + ölçüm sayfası.
- Hareketli hedef görevi, iki kamerayla aynı anda kayıt: sonraki işler.
- Bakış modelleri ve hat yapısı değişmez (40×20 kesit, mevcut öznitelikler aynı kalır).

## Başarısızlık sayılacaklar (anti-goals)

- Kırpma penceresi kayınca bakış noktasının sıçraması ya da konum düzeltmesinin boşuna tetiklenmesi.
- 4K yüzünden işlenen kare hızının düşmesi ve bunun fark edilmemesi (ölçülmeden "daha iyi" denmesi).
- Kamera sessizce düşük moda düşüp kayıtta yüksek mod sanılması.
- Kare kaydının diski ya da gönderimi tıkayacak kadar büyümesi.

## Yaklaşımlar (seçilen: A + C)

- **A. Yazılımla yüzü izleyen kırpma (seçildi).** Kamera yüksek modda; model sabit boyutlu, yüzü izleyen pencereyi
  işler. Kırpmanın yeri her karede bilinir → geometri kesin. İşlem maliyeti bugünkü boyutta kalır.
- **B. Kameranın kendi takibi / uzaktan kadraj (seçilmedi).** Kamera kadrajı kendisi kaydırınca uygulama ne kadar
  kaydığını bilemeyebilir; bakış bozulur, veri tutarsız olur. Yalnız ölçüm ve kayıt (Hedef 8).
- **C. Kamerayı yüksek çözünürlükte açmak (seçildi, A'nın tabanı).** Tek başına kazancı sınırlı (yüz bulucu kareyi
  küçültür); A ve büyük göz kesitiyle birlikte anlamlı.

## Tasarım ayrıntıları

### Kamera modu

- Yeni küçük modül (öneri: `static/kamera_mod.js`): `modlar(caps)` yetenekten aday modları üretir
  (en yüksek, 1920×1080, 1280×720; kameranın en yüksek kare hızıyla, aralık dışında kalanlar elenir);
  `sec(caps, tercih)` modu seçer; `karsilastir(istenen, settings)` uyuşmazlığı döndürür. Saf fonksiyonlar, birim test.
- Açılış iki adım: önce bugünkü gibi aç, yetenekleri oku, sonra `applyConstraints` ile seçilen moda geç
  (gerekirse yeniden `getUserMedia`). Masaüstünde kullanıcı çözünürlük seçtiyse (sarmalayıcı) o geçerli; "Otomatik"
  = bu tasarımdaki en yüksek mod.
- **Ders ve kalibrasyon modu:** Ders sayfası, yüklenecek kalibrasyon hangi modda yapıldıysa (`report.kameraMod`)
  kamera o modu destekliyorsa o modda açar; yoksa en yüksekte. (Gerekçe: bakış testi mod sırasıyla 1080p60'ta
  yapıldıysa ders 4K açarsa kalibrasyon geçersiz kalır ve öğrenci derste yeniden kalibre etmek zorunda kalır.)
- **Mod sırası (bakış testi):** Bakış testi ayarlarında kapalı varsayılan bir seçenek. Açıksa kameranın aday
  modlarından sıradaki kullanılır; sıra bu tarayıcıda `localStorage`'da kamera adıyla tutulur. Seçilen mod ve
  "sıra" bilgisi bakış testi kaydına (`GLK.kamera`) yazılır.

### Yüzü izleyen kırpma

- **Donanım yakınlaştırması (benim kararım):** Bugün bakış testi kamera `zoom` yeteneği verince donanım
  yakınlaştırmasına geçiyor ve yazılım kırpması hiç çalışmıyor; yeni kameralar `zoom` vereceği için A hiç devreye
  girmezdi. Kural: kaynak genişliği 1920 px veya üstüyse donanım yakınlaştırması kullanılmaz (kamera zoom'u en
  küçükte tutulur), yazılım kırpması kullanılır; daha küçük kaynakta bugünkü davranış sürer.
- **Kırpma genelleşir (benim kararım):** Kırpma artık "kaynaktaki dikdörtgen (x0, y0, cw, ch) → çıkış boyutu
  (ow × oh)" olur; çıkış en çok **1280×720** (bugünkü işlenen boyut; `bakis_test.html` notu: 1920×1080 işlemek kare hızını 4-14/sn'ye düşürmüştü). Dikdörtgen çıkıştan büyükse küçültülerek çizilir.
  `lmK` bugünkü 8 alanına ölçek eklenmez: `x0, y0, cw, ch` kaynakta, `w, h` çıkışta yazıldığı için tam kareye çevirme
  formülü (`X = (x0 + x·cw) / vw`) aynen geçerli kalır.
- İzleme kuralı (benim kararım, değiştirilebilir): pencere her karede kaymaz. Yüz kutusu pencerenin iç %60'ından
  çıkınca pencere merkezi yüze doğru ~0,5 sn içinde yumuşakça kayar; yüz yoksa pencere yerinde kalır; 2 sn yüz
  yoksa ya da oturum başında yüz henüz bulunmadıysa dikdörtgen **tüm kamera karesi** olur (çıkış boyutuna
  küçültülerek), yüz bulununca yeniden yüze kırpılır. Her yeniden konumlama kayda "kirpKay" olayı olarak girer.
- Ayar adımındaki "Yüze ortala" ve yakınlaştırma kaydırıcısı korunur; ders içinde izleme açık, bakış testinde
  kalibrasyon noktaları sırasında **dondurulur** (kalibrasyon örnekleri tek geometride toplanır; nokta aralarında
  kayabilir).

### Koordinatlar (Hedef 4)

Bugün yüz noktaları modele giden karede (kırpmanın içinde) 0-1. Kırpma artık kaydığı için mutlak konuma bağlı
değerler tam kareye çevrilir; şekle bağlı olanlar değişmez:
- Değişmeyenler (kırpma yerinden ve ölçeğinden bağımsız): `gzEyeFeatures` (göz içi oranlar), `gzHeadPose` (yüz içi
  oranlar), `irisMm` (iris yarıçapına bölünür), `gzKure`'nin ilk 4 değeri (göz yönleri), göz kesitleri (`re`, `wgp`:
  piksel kaynaktan alınır).
- Çevrilecekler: `yuz2d.nx/ny/size` (tam kare pikseline; bugün kırpma pikselinde — `kare_kayit.js` başlığı "video px"
  diyor, düzeltilecek), `gzKure`'nin son 3 değeri `ex, ey` (kırpma içinde 0-1) ve `olcek` (kırpma genişliğine bölünüyor,
  zoom'la büyüyor) — bunlar `bizK` ve `kureM` modellerine girer; `pose3`: `dist/tx/ty/tz` bugün zoom'la çarpılarak
  ölçekçe düzeltiliyor (`gaze.js:505`), eksik olan pencere kaymasının payı (`tx/ty` ve açılar; MediaPipe pencere
  merkezini kamera ekseni sayar → merkez dışı pencerede açı sapar; görüş açısı bilinmiyorsa yetenekten ya da sabit
  varsayımla — inşacı ölçsün). `pose3` `karma` (yaw, pitch, roll, tx, ty, tz) ve konum düzeltmesine (yaw, pitch, dist)
  girer.
- Kayıt: `lm` bugünkü gibi pencere içinde kalır, `lmK` her kare yazılır (biçim değişmez) → eski analizler bozulmaz.
  **Kullanıcı kararı (08.12):** görüntü yüze göre kırpılır (ayrıntı için), yüz noktaları tam kareye geri çevrilir ve
  konuma bağlı model girdileri tam karede hesaplanır. Modeller ve hat aynı; yalnız bu girdilerin koordinatı tam kare.
  Kayıtta eski alanlar (`y2`, `ku`, `p3`) bugünkü anlamıyla kalır; tam kare değerleri yeni alanlar olarak eklenir
  (öneri: `y2T`, `kuT`, `p3T`), eski analizler bozulmaz.
- Test: aynı yüz noktaları farklı pencere yerleriyle verildiğinde çevrilen öznitelikler eşit (tolerans içinde).

### Büyük göz kesiti (Hedef 5)

- `reB`: her göz için kaynak pikselden, model kesitiyle aynı kutudan, **80×40 gri** (öneri), 0-255 tamsayı.
- Ne zaman (öneri): **etiketli anlarda her kare** (kalibrasyon noktaları, kontrol noktaları, konum düzeltmesi,
  tıklama pencereleri) + ders içinde **saniyede 1 kare**. Gerekçe: eğitimde etiketli kareler asıl değerli olan;
  sürekli her kare kaydı diski hızla büyütür. Kaba hesap: 2×80×40 = 6400 sayı ≈ 20-25 KB/kare (JSON metin);
  saniyede 1 → ~80 MB/saat/öğrenci.
- Biçim: kare satırına `reB` alanı (yoksa yok), `kare_kayit.js` başındaki anahtar listesine eklenir.
- **Kapsam ve sınırlar (benim kararım):** Bakış testinde etiketli an = kalibrasyon noktaları ve kontrol noktaları
  (GazeLab görev kareleri değil). Bakış testi tek gönderimde 160 MB sunucu sınırına (`server.py`) ve 20.000 kare
  sınırına (`KARE.EN_COK`) tabi; ders 150 karelik partilerle 8 MB istek sınırına. Sınıra yaklaşılırsa **önce `reB`
  düşürülür** (öznitelikler, `lm` ve etiketler asla), düşürülen sayısı kayda yazılır. Ders partisinde `reB` varsa
  parti boyutu bayta göre küçültülür. 60 fps'de kare sayısı ikiye katlanır; sınır hesapları kare sayısına değil
  bayta göre yapılır.

### Kamera ayarlarını sabitleme (Hedef 6)

- Kalibrasyon bitince: `getCapabilities` içinde `focusMode/exposureMode/whiteBalanceMode` "manual" varsa o anki
  `focusDistance/exposureTime/colorTemperature` değerleriyle elle moda alınır. Başarı/başarısızlık "kameraKilit"
  olayına yazılır. Kalibrasyon başlarken "continuous"a döner, bitince yeniden kilitlenir.
- **Derste (benim kararım):** Ders çoğunlukla bakış testinden yüklenen kalibrasyonla başlar. Kilit, ders başında yüz
  bulunduktan ve otomatik ayarlar 5 sn oturduktan sonra **o anki** değerlerle konur (bakış testindeki değerler
  taşınmaz: oda ışığı değişmiş olabilir). Derste yeniden kalibrasyon olursa açılıp sonunda yeniden konur. Konum
  düzeltmesi ve kontrol noktaları kilidi açmaz (ölçüm, dersin kalan kısmıyla aynı ayarda yapılmalı).
- Ayar kapatılabilir (bakış testi ayarı ve ders adresinde parametre; varsayılan açık).

### PTZ okuma ve ölçüm sayfası (Hedef 8)

- `getUserMedia` video kısıtına `pan: true, tilt: true, zoom: true` eklenir (desteklemeyen tarayıcı/kamera yok sayar).
- Ölçüm sayfası (`static/kamera_olcum.html`, öneri): kamera önizlemesi, saniyede 10 kez `getSettings` pan/tilt/zoom
  ve yüz kutusunun karedeki yeri yan yana; sonuç JSON olarak indirilebilir ya da sunucuya `kamera_olcum` olarak
  gönderilir. Bu sayfa takip açıkken kullanıcı hareket ederek doldurur.

## Kısıtlar

- Yalan veri yok: ölçülmeyen değer `null`; küçültülmüş veri her zaman işaretli.
- `data/` commit edilmez. Push yalnız onayla.
- Ajanlar tarayıcı/smoke açmaz; birim test + kod incelemesi. Denemeyi kullanıcı yapar.
- Model yapısı ve 7 model hattı değişmez.
- Chrome dışı tarayıcıda yeni kısıtlar sessizce yok sayılmalı; sayfa bugünkü gibi çalışmalı.

## İnşacıya bırakılanlar

- Mod seçiminde `applyConstraints` mı yeniden `getUserMedia` mı (Chrome davranışına göre).
- İzleme yumuşatması: lab bilgisayarında işleme süresine göre.
- `pose3` açı düzeltmesinin yöntemi ve görüş açısı kaynağı.
- `reB` sıkıştırması (ör. tamsayı dizisi yerine base64) gerekirse.

## Kameralar gelince kullanıcının deneyeceği

1. Her kamera için bakış testi: hangi mod açıldı, uyarı çıktı mı (USB portu), işlenen kare hızı.
2. Mod sırası açık birkaç oturum.
3. Ölçüm sayfası: kameranın kendi takibi açıkken pan/tilt/zoom değişiyor mu.
4. Ders: kırpma kayarken bakış noktası sıçrıyor mu, konum düzeltmesi boşuna tetikleniyor mu.


## 09.12 güncellemesi (kullanıcı kararı)

- `kamera_olcum.html` kaldırıldı. Kameranın bildirdiği pan/tilt/zoom/kadraj takibi artık ders kare kaydına `kptz` olarak yazılır
  (yalnız bildirilen alanlar; bildirmeyen kamerada alan yok). Test verisi derste, öğrenciden otomatik toplanır.
- Çözünürlük sırası derste otomatik: her yeni derste sıradaki mod (en yüksek / 1080p / 720p); aynı derste sayfa yenilenince mod
  değişmez. Bakış testi sayfası (ayrı giriş ve gömülü kalibrasyon) olduğu gibi kalır.
