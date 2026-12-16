# Servis Defteri — Windows

Küçük oto servis atölyeleri için iş emri / müşteri / araç takip uygulaması (Flask + SQLite, etiket yazıcısı ve QR desteği).

## Kurulum (tek tık)
1. Zip'i **Tümünü ayıkla** ile bir klasöre aç.
2. `SERVIS-DEFTERI.bat` dosyasına çift tıkla (yönetici izni sorarsa **Evet**), menüde **11** yaz.
3. Soruları yanıtla ve bekle. En sonda ekranda **panel şifresi ve API anahtarı** görünür; bir kağıda yaz.

Kurulum Python'u kurar, paketi `C:\ServisDefteri` içine yerleştirir, uygulamayı bilgisayar açılınca otomatik başlayacak şekilde ayarlar, **sunucu ayarlarını** (uyku/hazırda bekletme kapalı, saat eşitleme) yapar ve yedek görevlerini kurar.

## Günlük kullanım
Hepsi tek dosyada: **`SERVIS-DEFTERI.bat`** (numaralı menü): Başlat · Durdur · Yeniden başlat · Yedek al · Yedekten geri yükle · Şifre değiştir · API testi · Yazıcı testi / yazıcı seçimi · Hata raporu · Google Drive yedeği · Kur · Kaldır · Alan adı bağla (13) · Konum: Google Haritalar linki (14).

## Yedek
Her gece 02:00'de, her açılışta ve **birim adı (etiketi) `servisyedek` olan USB bellek takılınca** otomatik alınır. Başka hiçbir USB belleğe yazılmaz. Google Drive yedeği isteğe bağlıdır (menü 10).

## Klasörler
| Klasör | İçerik |
|---|---|
| `app/` | Uygulama kodu, şablonlar, statik dosyalar |
| `install/` | Kurulum, kaldırma, görev zamanlayıcı, Drive kurulumu |
| `scripts/` | Yedek, geri yükleme, şifre, API testi, yazıcı testi |
| `tools/` | Başka bilgisayardan kayıt gönderme aracı |
| `docs/` | Kurulum rehberi, API belgeleri, güvenlik, ekran görüntüleri |
| `tests/` | Otomatik testler |

Ayrıntılar: [`docs/WINDOWS.md`](docs/WINDOWS.md) · API: [`docs/ENTEGRASYON-API.md`](docs/ENTEGRASYON-API.md) · API rehberi: [`docs/API-REHBER.md`](docs/API-REHBER.md) · Alan adı: [`docs/DOMAIN-BAGLAMA.txt`](docs/DOMAIN-BAGLAMA.txt) · Yazıcı: [`docs/YAZICI.md`](docs/YAZICI.md) · Güvenlik: [`docs/GUVENLIK.md`](docs/GUVENLIK.md)

## Araç kimliği koruması

- **Araç kimliği plakadır** (`35 ABC 123` = `35ABC123`). Hızlı iş emri formunda kayıtlı bir plakaya farklı marka/model girilirse (ör. kayıtlı Fiat Egea, girilen Renault Clio) iş emri açılmaz; yanlış plaka başka aracın kaydına yazılmasın diye uyarı çıkar.
- **Plaka değiştirme:** iş emri geçmişi olan aracın plakası değiştirilirken "Plakayı değiştiriyorum" kutusu işaretlenmelidir (geçmiş ve etiketteki QR yeni plakaya ait olur). Değişiklik kayıtlara yazılır.
- **Denetim aracı:** `SERVIS-DEFTERI.bat → 16 (veya `SERVIS-DEFTERI.bat arac-kontrol`)` veritabanını yalnızca okur (hiçbir şeyi değiştirmez) ve karışma izlerini listeler: aynı/boş QR, aynı plakanın farklı yazımları, km'si geriye giden araçlar, aynı telefona bağlı birden çok müşteri vb.
