# Konum değişince bakış düzeltmesi — tasarım (08.12.2026, kullanıcı onayladı)

## Neden
Öğrenci sandalyesini/konumunu değiştirince ders sayfasındaki bakış tahmini hemen bozuluyor; dakikalık ders içi kontrol
noktası gelince ancak "biraz" düzeliyor. İki neden: (1) düzeltme bir sonraki dakikalık noktayı bekliyor; (2) kayma düzeltmesi
yalnız sabit kaydırma ve eski konumun noktalarıyla (son 8 hata medyanı) karışıyor; uzaklık değişince bozulan ölçek düzelmiyor.

## Hedef
Konum değişimi algılanınca beklemeden düzeltmek: önce 1 nokta, hata hâlâ büyükse 5 nokta ile ölçek + kaydırma.

## Hedef dışı
- Modeli ders sayfasında yeniden eğitmek (eğitim bakış testi sayfasında kalır).
- Model seçim kuralını değiştirmek (kullanıcı kararı: karmaH öncelikli kalır).
- Yalan veri: düzeltmenin etkisi yalnız gerçek ölçümle (öncesi/sonrası hata) kaydedilir.

## Onaylanan yaklaşım (kullanıcı seçimi: "önce 1 nokta, hata büyükse 3–5 nokta")
1. **Algılama** (ders sayfası, student.js): `gaze.latest.pose3` (yaw, pitch °; dist cm) son düzeltme anındaki poza
   (referans) göre karşılaştırılır. |Δdist| ≥ 8 cm veya |Δyaw| ≥ 10° veya |Δpitch| ≥ 8° koşulu kesintisiz 3 sn sürerse
   "konum değişti". Tetiklemeler arası en az 20 sn. Kalibrasyon/ölçüm sürerken, duraklatılmışken, sekme gizliyken çalışmaz.
   Referans yoksa (ilk an) o anki poz referans olur.
2. **1 nokta**: mevcut ders içi kontrol noktasıyla aynı ölçüm (`BakisOlcum.kontrol`, tur `konum_1`). Önce eski kayma ve
   ölçek sıfırlanır (eski konumun düzeltmesi yeni konumda geçersiz), sonra noktadan kayma öğrenilir (mevcut kural).
3. **Hata büyükse 5 nokta**: 1. noktada seçilen modelin düzeltmesiz doğruluğu > 150 px ise hemen `BakisOlcum.O.SON`
   (ders sonu 5 noktası) ile ölçülür (tur `konum_5`). Her eksen için hedef = a·tahmin + b en küçük kareler; a 0,6–1,6
   aralığına sınırlanır, en az 4 geçerli nokta (her biri ≥ 5 kare) yoksa uygulanmaz. Uygulanınca kayma sıfırlanır
   (ölçek+kaydırma zaten ortalamayı hedefe oturtur); sonraki dakikalık noktalar bunun üstüne kayma öğrenir.
4. Dakikalık kontrol saati düzeltmeden itibaren yeniden başlar; referans poz o anki poz olur.
5. Ana modele düşülmüşse (gaze.secim yok) kayma/ölçek uygulanmaz (mevcut kuralla aynı); ölçüm yine kaydedilir.

## Kayıt
Her tetikleme `ders_olay`a olay ve `ders_olcum`a ölçüm satırı olarak yazılır: tetikleyen fark (Δdist/Δyaw/Δpitch),
referans ve o anki poz, 1. nokta öncesi hata, 5 nokta yapıldıysa a/b değerleri, uygulandı mı ve nedeni.
`gaze.kaymaBilgi()` ölçeği de içerir; ham ölçülere (`ham.bakisKayma`) böylece girer.

## Benim (Claude) kararlarım — denemeden sonra kayıtlarla ayarlanacak
Eşikler 8 cm / 10° / 8° / 3 sn / 20 sn / 150 px; a sınırı 0,6–1,6; en az 4 nokta.

## Builder'a kalan
Algılama saf işlev olarak (`static/konum_duzelt.js`, node testli), ölçek uydurma saf işlev; gaze.js'te ölçeğin
seçilen model tahminine kaymadan önce uygulanması; bakis_olcum.js `gosterilen` hesabının ölçeği de içermesi.
