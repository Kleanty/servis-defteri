# Güvenlik

## Yerleşik önlemler
- **Varsayılan şifre yok.** İlk açılışta rastgele şifre üretilir (`data/ILK_SIFRE.txt`, izin 0600); `sifre_degistir.py` değiştirince dosyayı siler.
- Şifre **PBKDF2-SHA256, 600.000 tur** ile saklanır (`data/.password_hash`, 0600).
- `SECRET_KEY` ortamdan verilir ya da `data/.secret_key` olarak otomatik üretilir (0600).
- **CSRF** belirteci tüm web POST formlarında; ayrıca `Origin`/`Referer` varsa aynı sunucu adıyla eşleşmesi beklenir. Yanlış giriş sınırı dakikada 5/IP.
- Oturum 14 gün (9 günlük bayram tatili aşılsın diye); her girişte/kullanımda süre yeniden başlar, 14 gün hiç açılmazsa şifre sorulur. Reddedilen API isteklerinde yalnızca bilinen alanlar saklanır; telefon, adres ve e-posta `***` olarak maskelenir, bilinmeyen alanlar ve çözümlenemeyen gövdeler kaydedilmez. Kayıtlar giriş yapmış kullanıcıya Dış sistem > Reddedilen sekmesinde gösterilir. **"Tüm cihazlardan çıkış"** tüm oturumları geçersiz kılar. Girişliyken sayfalar `no-store`.
- **Cihaz adı ve Hareketler:** Her telefon/bilgisayar ilk girişte bir ad ister (ör. "Usta telefonu"); aynı ad birden çok cihazda kullanılabilir (ayırmak için yanında kısa kod görünür). Ad, tarayıcıda imzalı bir "cihaz kartı" olarak 400 gün saklanır. **İstatistik → Hareketler** sayfası kim/hangi cihaz/hangi IP'den ne yaptığını listeler (giriş-çıkış, iş emri, müşteri/araç ekleme-düzenleme-silme, "tüm cihazlardan çıkış"). Kayıtlarda müşteri adı ve telefon **tutulmaz**; yalnızca plaka/kayıt no. 180 gün sonra otomatik silinir. Not: bu kart tarayıcıya bağlıdır, donanım kimliği değildir; ortak şifreyi bilen biri başka ad seçebilir. Bu bir hesap verebilirlik kaydıdır, kimlik doğrulama değildir.
- **Yedek kotası (Windows/Linux):** Yerel yedek klasörü, USB ve ek yedek klasörünün her birinde yedeklerin toplamı 4 GB'ı (`YEDEK_LIMIT_GB`) aşarsa en eski yedekler tek tek silinir, toplam 3,6 GB'ın altına inince durur. En yeni 30 günün yedekleri ve `servis_SON.db` asla silinmez. Google Drive'da 30 günden eskiler silinir.
- Dosya izinleri: kurulum `data` klasörünü ve `.env` dosyasını yalnızca SYSTEM ve Yöneticilere açar; `app`, `scripts`, `venv` klasörleri standart kullanıcılar için salt okunurdur (gerçek Windows'ta ilk kurulumda kurulum çıktısından doğrula). Paketteki `.gitignore` `.env`, `data/` ve `venv/` klasörlerini dışlar; GitHub'a yüklerken sırlar yanlışlıkla gitmez.
- Başlıklar: CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`. Vitrin dışı sayfalar `noindex`.
- QR adresi tahmin edilemez token'dır; anonim sayfada müşteri adı maskelenir, **telefon gösterilmez**.

## Senin sorumluluğun
- `.env`, `data/` ve yedekleri **asla** repoya koyma.
- Üretimde HTTPS (Cloudflare Tunnel / ters vekil) kullan.
- Ters vekil başlıkları yalnızca güvenilen vekilden gelirse dikkate alınır. Varsayılan güvenilen vekil aynı bilgisayardaki (127.0.0.1, ::1) vekildir; istemci IP'si `X-Forwarded-For` (sağdan ilk güvenilmeyen adres) ya da `CF-Connecting-IP` başlığından alınır; ayrı makinedeki vekil için `.env` içindeki `TRUSTED_PROXY_IPS` değerine yalnızca vekilin gerçek IP/CIDR adresini yaz, hiç güvenmemek için boş bırak (`TRUSTED_PROXY_IPS=`). Uygulama `CF-Connecting-IP` ve `X-Forwarded-Proto` başlıklarını yalnızca bu vekilden gelen isteklerde kullanır. Vekil bu başlıkları istemciden geldiği gibi geçirmemeli; kendisi doğrulayıp yazmalıdır. Uygulamayı doğrudan internete açma. CSRF Origin kontrolü, Host başlığını değiştiren vekillerde `ALLOWED_HOSTS` ile alan adını tanıtmayı gerektirir. En güvenli yol yalnızca Cloudflare Tunnel ile yayın yapmak ve uygulamayı `127.0.0.1`'de dinletmektir.
- Bootstrap **yerel** dosyadır (`static/vendor/`, lisansı yanında); dış CDN yok, CSP yalnızca kendi alan adına ve Google Haritalar çerçevesine izin verir.
- CSV dışa aktarma verisi müşteri bilgisi içerir; indirdiğin dosyaları güvenli sakla. Hücreler `= + - @` ile başlıyorsa Excel formül enjeksiyonuna karşı başına `'` konur.
- Yedekler müşteri verisi içerir; bulut depolama hedefini özel ve erişimi sınırlı tut. `rclone` aktarımında istemci tarafı şifreleme yapılandırılmamıştır; hedef sağlayıcının aktarım ve depolama şifrelemesi ayrıca doğrulanmalıdır.
- Sızıntı kontrolü: kişisel/marka kalıntısı kontrolü bu pakette otomatik değildir; dışarı paylaşmadan önce klasörde işletme adı, telefon ve alan adı gibi bilgileri elle arayın.

## Açık bildirim
Güvenlik açığı bulursan herkese açık issue yerine depo sahibine özel mesajla bildir.
