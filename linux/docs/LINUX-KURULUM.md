# Linux kurulumu

Raspberry Pi OS / Debian / Ubuntu için. Gerekli: Python 3.10+ (önerilen 3.11/3.12), internet (kurulumda paketler iner).

## 1. Kurulum (tek komut)
Zip'i **boşluksuz** bir klasöre çıkar (örn. `~/ServisDefteri`) ve kendi kullanıcınla (sudo ile **değil**) çalıştır:
```bash
cd ~/ServisDefteri
bash install/kurulum.sh        # sorulara E/h yanıtla; soru istemezsen: bash install/kurulum.sh --evet
```
Betik tek seferde şunları yapar (yönetici gerektiren kısım tek blokta, sudo şifresi bir kez sorulur):
1. Eksik paketleri kurar (`python3-venv`, `libusb`; cron yoksa `cron`).
2. Sanal ortam ve bağımlılıkları kurar (sürümler `constraints.txt` ile sabit).
3. `.env` oluşturur, **işletme adını** ve (isteğe bağlı) Google Haritalar linkini sorar; telefon, adres, saatler, hizmet kartları gibi diğerlerini sonra `./servis ozellestir` ile girersin, **API anahtarını** ve **ilk giriş şifresini** üretir.
4. Servisi kurar ve **açılışta kendiliğinden başlatır** (systemd).
5. **Bilgisayarı sunucu olarak ayarlar:** uyku/askıya alma/hazırda bekletme kapalı, dizüstüyse kapak kapanınca açık kalır, saat otomatik eşitlenir (NTP), USB etiket yazıcısına izin verilir.
6. **Yedeği kurar:** gece 02:00 zamanlayıcısı (bilgisayar o saatte kapalıysa açılınca alır; saat dilimi `.env` içindeki `SAAT_DILIMI`) ve **etiketi `servisyedek` olan USB bellek takılınca otomatik yedek**. Uygulamanın gerçekten cevap verdiğini doğrular.

Kurulum ilk çalıştırmada sırayla: (varsa) eski yedekten devam sorusu, **panel şifresi** (en az 10 karakter; boş bırakırsan rastgele üretilir), Google Haritalar linki, sistem adımları. 5. adımda (sudo) **E** demezsen servis kurulmaz ve kurulum bunu "KURULUM YARIM KALDI" diye açıkça yazar; sonradan `./servis kur`. En sonda **panel adresi, şifre bilgisi ve API anahtarı ekranda** gösterilir; bir kağıda yaz. Bir adım başarısız olursa betik bunu açıkça söyler (`XX`/`HATA`, `TAMAMLANAMADI`, sıfır olmayan çıkış kodu); "Kurulum tamam" yalnızca servis gerçekten çalışıp `/saglik` cevap verdiğinde yazılır. Betik güvenle tekrar çalıştırılabilir: mevcut `.env`, şifre ve anahtar değişmez.
Kurulum hata verirse: `data/kurulum.log`, `data/kurulum-pip.log` ve çözemezsen gönderebileceğin `data/kurulum-hata.txt` raporu.
Geri almak (uyku ayarları): `sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target && sudo rm /etc/systemd/logind.conf.d/servis-defteri.conf`.

## 2. Günlük kullanım: tek komut `./servis`
Argümansız çalıştırınca numaralı menü açılır. Komutlar:

| Komut | Ne yapar |
|---|---|
| `./servis` (menü) | Üstte durum özeti (servis kurulu mu, çalışıyor mu, adres, internet adresi, son yedek); altta Windows'taki SERVIS-DEFTERI.bat ile **aynı numaralar**: 1 başlat, 2 durdur, 3 yeniden, 4 yedek, 5 geri yükle, 6 şifre, 7 API testi, 8 yazıcı testi, 9 hata raporu, 10 Drive, 11 kur/güncelle, 12 kaldır, 13 alan adı, 14 konum |
| `./servis durum` | Servis, yedek zamanlayıcı, en yeni yedek, USB durumu |
| `./servis baslat` / `durdur` / `yeniden` | Servisi yönetir (servis kurulu değilse bunu açıkça söyler) |
| `./servis calistir` | Servis kurmadan, uygulamayı ön planda dener (Ctrl+C ile durur) |
| `./servis yedek` | Hemen yedek alır (USB `servisyedek` takılıysa oraya da) |
| `./servis geri-yukle` | Yedekten geri yükler (aşağıya bak) |
| `./servis sifre` | Panel şifresini değiştirir ve servisi yeniden başlatır |
| `./servis api-test` | Entegrasyon API'sini 17 senaryoyla dener (`--temizle` demo kayıtları siler) |
| `./servis yazici-test` | Takılı USB yazıcıları listeler ve deneme etiketi basar |
| `./servis rapor` | Durum + son kayıtlar + yazıcılar; `data/rapor.txt` dosyasına da yazar (şifre/anahtar içermez) |
| `./servis log` | Servis kayıtları (`log -f` canlı izler) |
| `./servis ozellestir` | İşletme bilgileri menüsü: ad, telefon, adres, saatler, harita, Google puanı, Instagram, hizmet kartları, markalar (`data/isletme.env`) |
| `./servis konum` / `domain` | Google Haritalar linkinden konum / alan adı bağlama (docs/DOMAIN-BAGLAMA.txt) |
| `./servis kaldir` | Servisleri, udev/uyku ayarlarını ve cron satırını siler; kayıtları saklama/silme sorulur |
| `./servis bulut-yedek-kur` | İsteğe bağlı Google Drive yedeği (kurulumda sorulmaz) |
| `./servis demo` | Boş veritabanına sahte müşteri/iş emri ekler |

Uygulama Waitress ile `127.0.0.1:5000` üzerinde çalışır (`install/servis-defteri.service.example` şablonundan kurulum üretir).
**Cihaz adı:** Giriş yaptıktan sonra her telefon/bilgisayar bir kez ad ister; kim neyi yaptığı **İstatistik → Hareketler** sayfasında 180 gün görünür.

## 3. Yedek ve geri yükleme
**Yedek nereye gider?**
1. `data/yedekler/` (her zaman).
2. **Etiketi `servisyedek` olan USB bellek** (takılıysa): `ServisDefteriYedek/` klasörüne. Başka etiketli hiçbir belleğe yazılmaz.
3. Google Drive (yalnızca `./servis bulut-yedek-kur` yapıldıysa).

**USB belleği hazırlamak (bir kez):** belleği biçimlendir ve etiketini `servisyedek` yap (ör. `sudo e2label /dev/sdX1 servisyedek` ext4 için; FAT için `sudo fatlabel /dev/sdX1 servisyedek`; masaüstünde diskler uygulamasından da verilir). Sonra belleği tak: yedek **kendiliğinden** alınır, bellek güvenle çıkarılır ve sökülebilir. Bellek her gece 02:00 yedeğinde de (takılıysa) güncellenir. Durum: `./servis durum`; kayıt: `data/yedek.log`.
Yedekler yazılırken geçici adla yazılıp doğrulanır (SQLite `integrity_check`), yarım yedek görünmez. Kota: her klasörde toplam `YEDEK_LIMIT_GB` (varsayılan 4) aşılırsa en eskiler silinir; en yeni 30 gün ve en yeni 3 yedek korunur.

**Geri yükleme:** `./servis geri-yukle` → servis kısa süre durdurulur → yedekler listelenir (bu bilgisayar / USB / Drive, en yeni üstte) → numarayı seç, `EVET` yaz → seçilen yedek devreye alınır, **mevcut veritabanı silinmez** (`data/servis_ONCEKI_<tarih>.db` olarak saklanır) → servis yeniden başlar. Şifre dosyasına dokunulmaz.
Yedek kapsamı: veritabanı (müşteri, araç, iş emri, hareketler). `.env` ve `data/.secret_key` ayrıca kopyalanmalıdır (sunucu tamamen değişirse).

## 4. İnternete açma
Telefondan QR okutulabilmesi için herkese açık bir adres gerekir. Öneri: **Cloudflare Tunnel** (port açmadan, ücretsiz TLS) veya Caddy/nginx ters vekil. Adım adım: `docs/DOMAIN-BAGLAMA.txt`. Adresi, site açıldıktan sonra `.env` içinde `PUBLIC_BASE_URL` olarak ver. Yalnızca yerel ağda `http://` denerken `FORCE_HTTPS_COOKIE=0`.
**Vekil ayarı:** vekil **aynı bilgisayarda** ise ek ayar gerekmez (127.0.0.1/::1 varsayılan olarak güvenilir; HTTPS bilgisi ve gerçek istemci IP'si okunur).
- **nginx:** `proxy_set_header Host $host; proxy_set_header X-Forwarded-Proto $scheme; proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`. Host'u değiştiren vekilde `.env` içine `ALLOWED_HOSTS=alanadi.com` yaz.
- **Vekil BAŞKA bir makinede ise:** `.env` içine `DINLE_ADRES=192.168.1.20` (bu makinenin **özel ağ** IP'si; `0.0.0.0` KULLANMA) ve `TRUSTED_PROXY_IPS=192.168.1.10` (vekilin IP'si), sonra `./servis yeniden`. Güvenlik duvarında 5000 portuna yalnızca vekilin IP'sinden izin ver.

## 5. Güncelleme / eski sürümden geçiş
- Aynı klasörde güncelleme: yeni dosyaları üzerine kopyala (**`data/` ve `.env`'e dokunma**), `venv/bin/pip install -r requirements.txt -c constraints.txt`, `./servis yeniden`. Veritabanı otomatik güncellenir.
- Eski (düz klasör düzenli) sürümden geçiş: yeni sürümü **ayrı bir klasöre** aç, eski `data/` ve `.env` dosyalarını oraya kopyala, `bash install/kurulum.sh` çalıştır (eski `data/` korunur). Eski klasörün adı/yolu servis dosyasında geçtiği için kurulum servisi yeni yola yeniden yazar.
- Saat dilimi `SAAT_DILIMI` (varsayılan `Europe/Istanbul`) ile belirlenir.

## 6. Entegrasyon API'si (isteğe bağlı)
Muhasebe programının iş emrine işlem/not/durum eklemesi için. Anahtar kurulumda üretilir (`.env` → `ENTEGRASYON_API_ANAHTARI`, ayrıca `data/ENTEGRASYON-ANAHTARI.txt`). Adres: `https://alan-adin/api/v1/is-emirleri` (yalnızca HTTPS). Belgeler: `docs/ENTEGRASYON-API.md`, `docs/Servis-Defteri-Entegrasyon-API.pdf`, `docs/openapi.yaml`, `docs/ornekler/`. Deneme: `./servis api-test`. Başka bir bilgisayardan tek kayıt göndermek için `tools/disaridan_gonder.py` (yalnızca Python gerekir).

## 7. Testler (geliştirici)
```bash
venv/bin/python -m unittest discover -s tests -v
```
Testler gerçek `data/` klasörünü kullanmaz; geçici klasörde çalışır.
