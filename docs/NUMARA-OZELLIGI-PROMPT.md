# Numara etiketi özelliğini başka sürüme taşıma promptu

Aşağıdaki bloğu olduğu gibi diğer sürümün (örn. `servis-defteri-bulut`) Claude oturumuna yapıştır. Bu belge, servis-defteri'ndeki **Numara etiketi** özelliğinin ne yaptığını ve nasıl yapıldığını anlatır.

---

**GÖREV:** QR Çıkar sayfasına, müşteriye hediye parçanın üstüne yapışacak "Numara etiketi" özelliğini ekle. Kurallarım: dürüst raporla (çalıştırıp doğrulamadığın şeye "test ettim" deme), mevcut özellikleri bozma, veritabanını sıfırlama/gereksiz migration yapma, Windows+Linux uyumunu koru, emin olmadığında sor.

## Ne yapar
- QR Çıkar sayfasında iki sekme var: **Linkler** (var olan) ve **Numara** (yeni, adres `#numara` ile doğrudan açılır).
- Numara sekmesi: tek bir giriş kutusu (telefon klavyesi, ortalı büyük yazı), altında **canlı önizleme** (58×40 mm etiketin PNG'si), **Yazıcıdan Çıkart (USB)** butonu ve adet (1–20) seçici.
- Numara **hiçbir yere kaydedilmez** (veritabanı yok). Günlüğe yalnız son 4 hane yazılır (`…1234`).
- Etiket QR içermez, yalnız büyük ve kalın numara yazar.

## Numara kuralı (hem sunucuda hem tarayıcıda AYNI olmalı)
- Yalnız rakam, boşluk, `+`, `(`, `)`, `-`. Başka karakter reddedilir (TSPL komutuna kaçak olmasın).
- **Türkiye numarası tam 11 hane** olmalı. Şu girişler kabul edilir ve hepsi `0532 111 22 33` olarak normalleşir: `0532 111 22 33`, `+90 532 111 22 33`, `5321112233` (10 hane, 5 ile başlıyorsa başına 0 eklenir), `0 (532) 111-22-33`.
- **Yabancı numara yalnız `+` (veya `00`) ile başlarsa** kabul edilir, 8–15 hane (örn. `+49 170 1234567`).
- Diğer her şey reddedilir. Örn. `1231231231231` (13 hane), `1234567` (7 hane), `053211122334` (12 hane). **Önceki hata buydu:** eski kural "7–15 hane herhangi bir sayı" diyordu, bu yüzden anlamsız 13 haneli sayı etiket olarak çıkabiliyordu.
- Hata metni: `Numara geçersiz: N hane girdin. 11 haneli numara yaz (örn. 0532 111 22 33); yabancı numara + ile başlamalı.`

## Canlı denetim (hata sonrası değil, yazarken)
Kullanıcı yazarken numara geçersizse **"Yazıcıdan Çıkart" butonu kapalı kalır**, önizleme gizlenir ve kutunun altında kırmızı `⛔ …` mesajı çıkar. Geçerli olunca buton otomatik açılır. JS tarafında `nHata(v)` fonksiyonu sunucudaki kuralın birebir kopyasıdır; `nGecerli()` bunu kullanır. Sunucu yine de denetler (tarayıcıyı atlatan istek reddedilir, HTTP 400).

## Etiket yazıcı tarafı (`etiket_yazici.py`)
Etiket: **58×40 mm, 8 nokta/mm → 464×320 nokta**, TSPL komutları (TSC uyumlu USB termal yazıcı).
- `numara_duzenle(ham) -> (satırlar, çarpan)`: yukarıdaki kuralı uygular. TR numarası **3 satıra** bölünür (`0532` / `111` / `22 33`) ve **2 kat büyük** yazılır. Yabancı/diğer numaralar kelime sınırından en çok 13 karakterlik satırlara bölünür (en çok 4 satır), 1 kat.
- `numara_ofset() -> (x, y)`: yalnız numara etiketine özel kaydırma. Varsayılan `NUMARA_X_OFFSET=-4`, `NUMARA_Y_OFFSET=-9` (nokta). **Neden:** gerçek baskıda yazı yaklaşık 3,5 mm sağa kayıyor ve alt satır etiket kenarına değiyordu. QR etiketinin kendi kaydırması (`ETIKET_X_OFFSET`, varsayılan 24) ayrıdır, birbirine karışmaz.
- `tspl_numara(numara)`: `SIZE/GAP/DIRECTION/REFERENCE/DENSITY/SPEED/CLS` başlığı + her satır için `TEXT x,y,"5",0,m,m,"satır"`. Font "5" (en büyük yerleşik font), karakter **32×48 nokta × çarpan**, satır arası 6 nokta. Metin hem yatay hem dikey **ortalanır**; yazı kalın görünsün diye her satır **m nokta kaydırılıp iki kez** basılır (sahte kalın).
- `numara_bas(numara, adet)`: `(ok, mesaj)` döner. **Çift dokunuş koruması** vardır: aynı numara 3 saniye içinde tekrar gelirse "Etiket az önce gönderildi" der (anahtar: `numara:` + yalnız rakamlar). Yazıcıya gönderim başarısız olursa kilit geri alınır, kullanıcı hemen yeniden deneyebilir.
- `onizleme_png(komutlar, ofset)`: aynı TSPL komutlarını PNG'ye çizer. **Yazıcıyla birebir aynı yerde** görünsün diye ofseti çıkarır (önizleme ofsetsiz, yani etiketin gerçek ortası; yazıcı ofsetle basar). Önizleme yaklaşık bir çizimdir, gerçek yazı tipi biraz farklıdır.

## Sunucu rotaları (`app.py`, ikisi de `@login_required`)
- `GET /qr-cikar/numara/onizleme.png?n=…` → PNG; geçersizse `400 text/plain` (hata metni).
- `POST /qr-cikar/numara/yazdir` (form: `numara`, `adet`, CSRF) → `numara_bas` sonucunu mevcut `_yazdir_cevap` ile JSON döner. Adet 1–20'ye sıkıştırılır.

## Testler
Birim testler: satırlara bölme (4 geçerli biçim + yabancı + geçersizler: boş, `abc`, `123`, `0532 111 22 3x`, 16 rakam, `0532;DROP`, `1231231231231`, `1234567`, `05321112233 5`), TSPL çıktısının yalnız metin olduğu (QR yok), ofsetlerin etkisi, önizlemenin ortalı olduğu, rotaların yetki/400/adet sınırı, sayfanın gerekli öğeleri (`id="sk-no"`, `id="no-giris"`, `/qr-cikar/numara/yazdir`, "Numara kaydedilmez"). Tarayıcıda: 13 hane → buton kapalı + mesaj; `0532 111 22 33`, `+49 170 1234567`, `5321112233` → açık.

## Bulut sürümü için dikkat
- Bu özellik yazıcıya bağlı **yerel** sunucuda çalışır. Bulutta yazıcı yoksa: önizleme + doğrulama bulutta, asıl yazdırma yerel ajan/istemci üzerinden olmalı. Nasıl bağlanacağını bana sor.
- Numara çok dükkânlı yapıda da **kaydedilmemeli**; günlükte yalnız son 4 hane.
- Gerçek yazıcıda ofset değerlerini bir deneme etiketiyle doğrula; değerler bir fotoğraftan tahmin edildi.
