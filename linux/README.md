# Servis Defteri — Linux

Küçük oto servis atölyeleri için iş emri / müşteri / araç takip uygulaması (Flask + SQLite, etiket yazıcısı ve QR desteği). Raspberry Pi OS / Debian / Ubuntu.

## Kurulum (tek komut)
```bash
cd ~/ServisDefteri            # zip'i boşluksuz bir klasöre çıkar
bash install/kurulum.sh       # kendi kullanıcınla, sudo ile değil
```
Betik paketleri kurar, `.env` oluşturur (işletme adını sorar; telefon, adres, saatler vb. sonra `./servis ozellestir` ile), systemd servisini ve **gece yedeğini** kurar, bilgisayarı **sunucu olarak ayarlar** (uyku kapalı, saat eşitleme) ve en sonda **panel şifresi ile API anahtarını** ekranda gösterir.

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

## Araç kimliği koruması

- **Araç kimliği plakadır** (`35 ABC 123` = `35ABC123`). Hızlı iş emri formunda kayıtlı bir plakaya farklı marka/model girilirse (ör. kayıtlı Fiat Egea, girilen Renault Clio) iş emri açılmaz; yanlış plaka başka aracın kaydına yazılmasın diye uyarı çıkar.
- **Plaka değiştirme:** iş emri geçmişi olan aracın plakası değiştirilirken "Plakayı değiştiriyorum" kutusu işaretlenmelidir (geçmiş ve etiketteki QR yeni plakaya ait olur). Değişiklik kayıtlara yazılır.
- **Denetim aracı:** `./servis arac-kontrol` veritabanını yalnızca okur (hiçbir şeyi değiştirmez) ve karışma izlerini listeler: aynı/boş QR, aynı plakanın farklı yazımları, km'si geriye giden araçlar, aynı telefona bağlı birden çok müşteri vb.
