# Windows bilgisayara kurulum

Dükkandaki Windows PC uygulamanın sunucusu olur, etiket yazıcısı o PC'ye USB ile takılır. Hosting kiralamazsın; **sadece alan adı** (domain) alırsın. Kurulum yaklaşık 30–40 dakika sürer.

> **Durum:** Raspberry Pi + Xprinter XP-470B gerçek donanımda test edildi. Windows yazdırma yolu ve kurulum betikleri otomatik testlerle (sahte Windows yazıcısı) doğrulandı, Windows'ta kurulum ve yazdırma gerçek bilgisayarda da denendi. Yazıcı ilk kez bağlanırken 6. adımdaki menü **8) Yazıcı testi** ile kontrol et.

## Neye ihtiyacın var
- Windows 10 veya 11 bilgisayar. Dükkan açıkken **sürekli açık** kalacak (kapalıysa sistem de kapalıdır).
- Internet bağlantısı, bir alan adı (ör. `alanadiniz.com`) ve ücretsiz bir Cloudflare hesabı.
- Xprinter XP-470B (veya başka TSPL etiket yazıcısı) ve 58×40 mm etiket rulosu.

# DUKKAN BILGISAYARINA TEK TIKLA KURULUM (en kolay yol)
1. USB'deki zip'i bilgisayara at ve **Tumunu ayikla** (Extract all).
2. Cikan klasordeki **SERVIS-DEFTERI.bat** dosyasina cift tikla, acilan menude **11** yaz (Kur), "Yonetici izni" sorarsa **Evet** de.
3. Sorulari yanitla (isletme adi ve panel sifresi; telefon, adres, saatler gibi digerlerini kurulumdan sonra menu 17 "Ozellestir" ile girersin) ve bekle (internet gerekir, 5-10 dk).
4. En sonda ekranda **panel sifresi ve API anahtari** gorunur: bir kagida yaz. Masaustundeki **Servis Defteri** kisayolu panele gider.
Sonradan guncelleme: yeni zip'i ayikla, yine SERVIS-DEFTERI.bat (menüde 11) calistir. Kayitlar (data) ve .env ayarlarin silinmez.
Yazici surucusu kurulu degilse asagidaki 4. adima bak.

Kurulum betiği şunları kendisi yapar: Python 3.12'yi kurar, dosyaları `C:\ServisDefteri`'ne yerleştirir, paketleri kurar, işletme adını ve panel şifresini sorar (telefon, adres vb. için sonra menü 17 Özelleştir), dış sistem API anahtarını üretir, bilgisayar açılınca otomatik başlatmayı ve gece 02:00 yedeğini ayarlar, **bilgisayarı sunucu olarak ayarlar** (aşağıda 9. bölüm), yazıcıyı arar ve deneme etiketi basar. En sonda **panel şifresi ve API anahtarı ekranda** gösterilir; bir kağıda yaz.

## 1-3. Python, dosyalar, kurulum
Elle yapılacak bir şey yok: `SERVIS-DEFTERI.bat (menüde 11)` hepsini yapar (zip'i **Tümünü ayıkla** ile aç; Masaüstü/İndirilenler/OneDrive içinden değil, normal bir klasörden çalıştır). Alan adını henüz almadıysan `PUBLIC_BASE_URL`'e dokunma (8. bölüm).

## 4. Yazıcıyı tak ve sürücüsünü kur
1. XP-470B'yi USB ile tak, aç, rulo tak.
2. Üreticinin Windows sürücüsünü kur; yazıcı **Ayarlar → Yazıcılar ve tarayıcılar** içinde görünmeli. Sürücü bulamazsan Windows'un genel sürücüsü de yeter, çünkü uygulama yazıcıya ham veri gönderir:
   *Yazıcı ekle → "İstediğim yazıcı listede yok" → "Yerel yazıcı ekle" → Bağlantı noktası: `USB001` (varsa "Virtual printer port for USB") → Üretici: **Generic** → **Generic / Text Only** → ad olarak `Etiket` yaz.*
3. Windows'un "Varsayılan yazıcı" ayarına dokunma; uygulama etiketi asla varsayılan (kâğıt) yazıcıya göndermez.

## 5. Yazıcıyı uygulamaya tanıt
**SERVIS-DEFTERI.bat → 8) Yazıcı testi** çalıştır (yazıcıları listeler; birden fazla varsa — ör. "Xprinter XP-470B (Kopya 1)" — numarayla seçtirir ve `.env`'e yazar, sonra örnek etiket basar). Etiket yazıcın `>>` işaretiyle görünüyorsa tamam. Görünmüyorsa adının bir parçasını `.env` içine yaz: `ETIKET_YAZICI_ADI=XP-470B`

## 6. Etiket denemesi
**8) Yazıcı testi** → yazıcıdan örnek etiket çıkmalı. Çıkmazsa aşağıdaki "Sorun giderme" tablosuna bak. Etiket kaymışsa `.env` içinde `ETIKET_X_OFFSET` / `ETIKET_Y_OFFSET` ayarla (8 nokta = 1 mm, ayrıntı: docs\YAZICI.md).

## 7. Uygulamayı başlat
Kurulum bitince uygulama zaten çalışır ve bilgisayar her açıldığında (kimse oturum açmasa bile) kendiliğinden başlar; çökerse yeniden denenir. Tarayıcıda `http://localhost:5000` ya da masaüstündeki **Servis Defteri** kısayolu. Girişte kurulumda belirlediğin (ya da ekranda gösterilen) şifreyi kullan; sonra istersen `windows\SIFRE-DEGISTIR.bat` ile değiştir. Pencerede denemek istersen `windows\2-BASLAT.bat` (önce `DURDUR.bat`).

## 8. Alan adını bağla (Cloudflare Tunnel)
Router'da port açmak gerekmez, HTTPS otomatik gelir.
1. cloudflare.com → ücretsiz hesap → **Add a site** → alan adını ekle. Alan adını aldığın firmada **nameserver**'ları Cloudflare'in verdiği ikisiyle değiştir (yayılması birkaç saat sürebilir).
2. Cloudflare panelinde **Zero Trust → Networks → Tunnels → Create a tunnel → Cloudflared**. Windows'u seç; gösterilen kurulum komutunu **yönetici PowerShell**'e yapıştır (cloudflared'ı Windows servisi olarak kurar).
3. Tünelde **Public hostname** ekle: alan adın → Servis: **HTTP** → `localhost:5000`.
4. **Site alan adında açıldıktan sonra** `.env` içine `PUBLIC_BASE_URL=https://alanadiniz.com` yaz ve **SERVIS-DEFTERI.bat → 3) Yeniden başlat**'ı yönetici olarak çalıştır. Önce yazarsan o arada basılan etiketlerin QR kodu açılmayan bir adrese gider.

(Cloudflare arayüzündeki menü adları zamanla değişebilir; "Tunnel" ve "Public hostname" kelimelerini ara.)

> **Eski sürümden yükseltme:** `C:\ServisDefteri\data` ve `.env` dosyalarını yedekle, yeni sürümü ayrı bir klasöre aç, `data` ve `.env`'i oraya kopyala, `SERVIS-DEFTERI.bat (menüde 11)` çalıştır. Şema aynıdır, veriler korunur; sorun olursa eski klasöre dönersin. Cloudflare Tunnel aynı PC'deyse ek ayar gerekmez.

## 9. Bilgisayar ayarları (kurulum otomatik yapar)
Kurulum 5. adımda bilgisayarı sunucu olarak ayarlar; her satır ekranda OK / !! olarak görünür, biri olmazsa diğerleri devam eder:
- **Uyku, hazırda bekletme, disk kapanması: kapalı.** Ekran kapanabilir, bilgisayar uyumaz. Hızlı Başlatma da kapanır (açılışta servis temiz başlar).
- **Dizüstüyse kapak kapanınca açık kalır**; USB güç tasarrufu kapatılır (yazıcı bağlantısı kopmasın).
- **Windows Update** en geç gece yeniden başlatır (etkin saatler 07:00-01:00). Yeniden başlayınca uygulama kendiliğinden döner.
- **Saat otomatik** eşitlenir; **Yazdırma Biriktiricisi** otomatik başlar (etiket için). Kayıt saatleri `.env` içindeki `SAAT_DILIMI` (varsayılan Europe/Istanbul) ile yazılır.
- Geri almak istersen: yönetici komut satırında `powercfg /restoredefaultschemes`.

Senin yapman gerekenler: küçük bir **UPS** tak; BIOS'ta "AC Power Loss → Power On" varsa aç (elektrik gelince bilgisayar kendiliğinden açılsın); bilgisayarı kullanıcı şifresi/kilit ekranıyla koru, Windows Defender açık kalsın. Veri `C:\ServisDefteri\data` içindedir.

## 10. Yedek
- Otomatik yedek her gece 02:00'de ve her açılışta alınır: `data\yedekler\` (klasördeki yedekler 4 GB'ı aşarsa en eskiler silinir; en yeni 30 gün her zaman korunur. Sınır: `.env` içinde `YEDEK_LIMIT_GB`). Elle: `windows\YEDEK-AL.bat`.
- **USB bellek yedeği (otomatik):** Belleğin adını (birim etiketi) `servisyedek` yap (Bu Bilgisayar → belleğe sağ tık → Yeniden adlandır; büyük/küçük harf önemsiz). Bellek takılınca en geç 15 dakika içinde yedek `ServisDefteriYedek\` klasörüne kopyalanır; takılı kalırsa 6 saatte bir tazelenir, gece 02:00 yedeği de oraya gider. Takılı değilse yedek yerelde alınır, bellek takılınca otomatik tamamlanır. Başka bir ad istersen `.env` içine `USB_YEDEK_ADI=...` yaz.
- **Google Drive yedeği (online):** Bir kez **SERVIS-DEFTERI.bat → 10) Google Drive yedeği kur**'u seç. Tarayıcı açılır, yedeğin gideceği Google hesabıyla giriş yapıp "İzin ver" de. Sonrası otomatik: Drive'da `ServisDefteriYedek` klasörüne yalnızca yeni yedekler yüklenir (30 günden eskiler silinir); internet yoksa sonra yeniden denenir. İzin yalnızca bu programın yüklediği dosyalarla sınırlıdır, Drive'daki diğer dosyalarına erişmez. Hata olursa `data\yedek.log` dosyasına bakılır.
- USB'ye ve Drive'a yalnızca veritabanı gider. `YEDEK_KLASORU` verirsen oraya ayrıca yönetici şifresinin özeti (`password_hash.txt`, düz şifre değil) de kopyalanır; o klasör OneDrive gibi buluta eşleniyorsa özet de buluta gider.
- **Yedeklerin bilgisayarla aynı diskte kalması yetmez.** USB/Drive yoksa `.env` içine `YEDEK_KLASORU=D:\ServisYedek` yaz (ikinci disk ya da OneDrive klasörü olabilir); her yedek oraya da kopyalanır. Panelde "Son yedek" satırı yedeğin güncel olup olmadığını gösterir.
- **Geri yükleme:** **SERVIS-DEFTERI.bat → 5) Yedekten geri yükle**: bu bilgisayardaki, USB'deki ya da Drive'daki yedekler listelenir, birini seç, EVET yaz. Mevcut kayıtlar silinmez, `data\servis_ONCEKI_<tarih>.db` olarak saklanır; uygulama kendiliğinden durup yeniden başlar.

## 11. Güncelleme
Yeni sürümün zip'ini ayıkla ve `SERVIS-DEFTERI.bat (menüde 11)` dosyasını tekrar çalıştır: dosyaları değiştirir, paketleri günceller, uygulamayı yeniden başlatır. `data` klasörüne, `.env` dosyasına, şifreye ve API anahtarına dokunmaz.

## 12. Muhasebe / dış sistem entegrasyonu (isteğe bağlı)
Muhasebe programı kayıt açınca Servis Defteri'ne haber verebilir: plakanın açık iş emrine yapılan işlem, durum ve notlar işlenir (yeni iş emri açılmaz, etiket basılmaz). Emin olunamayan kayıtlar üst menüdeki **🔗 Dış sistem** düğmesinde (Karar bekleyen sekmesi) bekler; reddedilen istekler aynı sayfada Reddedilen sekmesindedir.
- Kurulum API anahtarını kendisi üretir (`.env` içinde `ENTEGRASYON_API_ANAHTARI`, ayrıca `data\ENTEGRASYON-ANAHTARI.txt`) ve kurulum sonunda ekranda da gösterir (kurulum kaydına yazılmaz). Anahtar boşsa API kapalıdır.
- Adres: `https://alan-adin/api/v1/is-emirleri` (yalnızca HTTPS; alan adı bağlandıktan sonra, bkz. adım 8).
- Entegrasyon firmasına verilecek belgeler: `docs\Servis-Defteri-Entegrasyon-API.pdf`, `docs\openapi.yaml`, `docs\ornekler\`. Yönetici rehberi (firmaya verilmez): `docs\YONETIM-REHBERI.pdf`.
- Denemek için: **SERVIS-DEFTERI.bat → 7) API testi**. Başka bir bilgisayardan tek kayıt göndermek için: `tools\DISARIDAN-GONDER.bat`.

## Günlük kullanım: tek dosya `SERVIS-DEFTERI.bat`
Çift tıkla, numaralı menü açılır (yönetici izni sorarsa **Evet**). Menüsüz de çalışır: `SERVIS-DEFTERI.bat yedek`.

| No | Komut | Ne yapar |
|---|---|---|
| 1 | `baslat` | Uygulamayı başlatır (görev kuruluysa arka planda) |
| 2 / 3 | `durdur` / `yeniden` | Durdurur / yeniden başlatır |
| 4 | `yedek` | Hemen yedek alır (USB `servisyedek` takılıysa oraya da) |
| 5 | `geri-yukle` | Yedekten geri yükler (mevcut kayıtlar silinmez, yan yana saklanır) |
| 6 | `sifre` | Panel şifresini değiştirir, uygulamayı yeniden başlatır |
| 7 | `api-test` | Entegrasyon API'sini demo kayıtlarla dener |
| 8 | `yazici-test` | Yazıcıları listeler, örnek etiket basar |
| 9 | `rapor` | Sorun anında tek dosyalık durum raporu (kayıt + bilgisayar bilgisi) |
| 10 | `drive` | İsteğe bağlı Google Drive yedeğini kurar |
| 11 | `kur` | Kurulum / güncelleme (tek tık) |
| 12 | `kaldir` | Kurulumu geri alır |
| 13 | `domain` | Alan adını bağlar (isteğe bağlı Cloudflare token'i), site açılınca `PUBLIC_BASE_URL` yazar |
| 14 | `konum` | Google Haritalar linkini yapıştır: harita + işletme adı |
| 17 | `ozellestir` | İşletme bilgileri menüsü: ad, telefon, adres, saatler, harita, Google puanı, Instagram, hizmet kartları, markalar (`data\isletme.env`) |

Klasör düzeni: `app/` (uygulama), `install/` (kurulum betikleri), `scripts/` (yedek, geri yükleme, şifre, testler), `tools/` (dışarıdan kayıt gönderme), `docs/`, `tests/`. Kurulum paketi `C:\ServisDefteri` klasörüne kopyalar; `.env` ve `data\` orada durur.

## Sorun giderme
| Belirti | Çözüm |
|---|---|
| Pakette hata / internet | İnternet var mı kontrol et, `SERVIS-DEFTERI.bat (menüde 11)`'ı tekrar çalıştır. |
| Etiket çıkmıyor, "yazıcı bulunamadı" | **8) Yazıcı testi** → adı `.env` içine `ETIKET_YAZICI_ADI` olarak yaz. |
| "Yazıcı çevrimdışı görünüyor" | USB kablosu, yazıcının açık olması. Windows'ta yazıcıya sağ tık → "Yazdırma kuyruğunu aç" → Yazıcı menüsünde **"Yazıcıyı çevrimdışı kullan"** işaretliyse kaldır. |
| İş kuyrukta takılı kalıyor | "Print Spooler" hizmeti çalışmalı (Hizmetler). Kuyruktaki işleri iptal et, yazıcıyı kapat-aç. |
| Etiket boş / saçma karakter çıkıyor | Yazıcı TSPL konuşmuyor olabilir; yazıcı komut dilini TSPL yap (üretici aracı). |
| Etiket kayık / ters | `.env`: `ETIKET_X_OFFSET`, `ETIKET_Y_OFFSET`, `ETIKET_YON` (0 veya 1). |
| Siteye dışarıdan girilemiyor | Tünel servisi çalışıyor mu (Cloudflare panelinde "Healthy")? Uygulama `localhost:5000`'de açılıyor mu? |
| Bilgisayar yeniden başlayınca site gelmiyor | Kurulum (`SERVIS-DEFTERI.bat (menüde 11)`) yönetici izniyle bitti mi? Görev Zamanlayıcı'da "ServisDefteri" görevi var mı? |
| Hata ayrıntısı | `data\uygulama.log` ve `data\sunucu.log` dosyalarına bak. |
| Yerel ağdan (dükkan Wi-Fi'si) telefonla bağlanmak | `.env`: `DINLE_ADRES=0.0.0.0`, uygulamayı yeniden başlat; telefonda `http://BILGISAYAR-IP:5000`. Güvenlik duvarı izin sorarsa "Özel ağlar"a izin ver. |


KALDIRMA (kurulumun tersi)
------------------------------------------------------------
SERVIS-DEFTERI.bat dosyasina cift tikla, menuden 12 (Kaldir) sec (yonetici izni sorarsa Evet). Sunlari yapar:
  - "ServisDefteri", "ServisDefteri-Yedek" ve "ServisDefteri-YedekKontrol" Windows gorevlerini siler, calisan uygulamayi durdurur
  - masaustundeki "Servis Defteri" kisayollarini siler
  - kayitlarin ne olacagini SORAR: [1] saklayip C:\ServisDefteriYedek-<tarih> klasorune kopyala (onerilen),
    [2] hepsini sil (geri donusu yok), [3] sadece durdur, klasore dokunma
  - C:\ServisDefteri klasorunu siler
  - Python'u yalnizca kurulum yukledi ise ve sen "e" dersen kaldirir
Dokunmaz: Cloudflare tuneli, yazici surucusu, .env icindeki dis yedek klasoru.
Kaldirma kaydi: %TEMP%\servis-defteri-kaldir.log
