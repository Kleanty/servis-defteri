# Servis Defteri — Linux

Küçük oto servis atölyeleri için iş emri / müşteri / araç takip uygulaması (Flask + SQLite, etiket yazıcısı ve QR desteği). Raspberry Pi OS / Debian / Ubuntu.

## Kurulum (tek komut)
```bash
cd ~/ServisDefteri            # zip'i boşluksuz bir klasöre çıkar
bash install/kurulum.sh       # kendi kullanıcınla, sudo ile değil
```
Betik paketleri kurar, `.env` oluşturur (işletme bilgilerini sorar), systemd servisini ve **gece yedeğini** kurar, bilgisayarı **sunucu olarak ayarlar** (uyku kapalı, saat eşitleme) ve en sonda **panel şifresi ile API anahtarını** ekranda gösterir.

## Günlük kullanım
`./servis` (menü; Windows'taki SERVIS-DEFTERI.bat ile aynı numaralar) ya da: `./servis durum | baslat | durdur | yeniden | yedek | geri-yukle | sifre | api-test | yazici-test | rapor | log | konum | domain | kur | kaldir | bulut-yedek-kur | calistir`

## Yedek
Her gece 02:00'de ve **etiketi `servisyedek` olan USB bellek takılınca** otomatik alınır; başka hiçbir USB belleğe yazılmaz. Google Drive yedeği isteğe bağlıdır (`./servis bulut-yedek-kur`).

## Klasörler
| Klasör | İçerik |
|---|---|
| `app/` | Uygulama kodu, şablonlar, statik dosyalar |
| `install/` | Kurulum betiği, systemd ve udev dosyaları |
| `scripts/` | Yedek, geri yükleme, şifre, API testi |
| `tools/` | Başka bilgisayardan kayıt gönderme aracı |
| `docs/` | Kurulum rehberi, API belgeleri, güvenlik, ekran görüntüleri |
| `tests/` | Otomatik testler |

Ayrıntılar: [`docs/LINUX-KURULUM.md`](docs/LINUX-KURULUM.md) · API: [`docs/ENTEGRASYON-API.md`](docs/ENTEGRASYON-API.md) · API rehberi: [`docs/API-REHBER.md`](docs/API-REHBER.md) · Alan adı: [`docs/DOMAIN-BAGLAMA.txt`](docs/DOMAIN-BAGLAMA.txt) · Yazıcı: [`docs/YAZICI.md`](docs/YAZICI.md) · Güvenlik: [`docs/GUVENLIK.md`](docs/GUVENLIK.md)
