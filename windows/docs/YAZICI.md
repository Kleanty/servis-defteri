# Etiket yazıcı

Tek etiket türü: **58 × 40 mm, yatay** (solda büyük QR, sağda işletme adı ve plaka). TSPL dilini anlayan USB termal yazıcılar için.

> ⚠️ **Donanım notu:** XP-470B Raspberry Pi/Linux üzerinde gerçek donanımda denendi. Windows yolu (yazıcı kuyruğuna ham veri) otomatik testlerde sahte yazıcıyla doğrulandı; kendi bilgisayarınızda ve yazıcınızda ilk kurulumda mutlaka **SERVIS-DEFTERI.bat > Yazıcı testi** ile bir etiket çıkarın. Xprinter XP-DT325B gibi başka modellerde etiket boyutu/kaydırma da bu testle doğrulanmalıdır.

## Kurulum
1. Yazıcıyı USB ile bağla, aç, 58×40 mm etiket rulosunu tak; Windows'a yazıcı sürücüsünü kur (üretici sürücüsü ya da "Generic / Text Only").
2. `SERVIS-DEFTERI.bat` kurulumu takılı yazıcıları numaralı listeler; **etiket yazıcısını** seç (kâğıt yazıcısını değil). Seçilen tam ad `.env` içine `ETIKET_YAZICI_ADI` olarak yazılır.
3. Panelde araç → **Etiket** → **🖨️ Yazıcıdan Çıkart (USB)**.

## Nasıl gönderiyor?
Uygulama etiketi seçili Windows yazıcısının kuyruğuna **ham (RAW) TSPL** olarak gönderir (pywin32).
- Yazıcı `ETIKET_YAZICI_ADI` ile bulunur. Tam ad önerilir; ad birden fazla yazıcıyla eşleşiyorsa yazdırma **reddedilir** (yanlış yazıcıya gönderilmez).
- `ETIKET_YAZICI_ADI` boşsa yalnızca adı tek bir etiket yazıcısına benzeyen (xp-470 / xp-dt / xprinter / etiket / label) yazıcı seçilir; birden fazla aday varsa yine reddedilir.
- Kuyruğa yazma 12 saniyede yanıt vermezse anlaşılır hata gösterilir; arka plandaki iş bitmeden yeni baskı başlatılmaz (çift etiket çıkmaz). Art arda çift dokunuş 3 saniye engellenir.
- Hangi yazıcıların görüldüğünü görmek için: **SERVIS-DEFTERI.bat > Yazıcı testi**.

## Başka bir yazıcı kullanıyorsan
Yazıcı TSPL konuşmalıdır (yalnızca ESC/POS ya da ZPL konuşan yazıcıdan etiket çıkmaz). Yeni yazıcıyı kurup SERVIS-DEFTERI.bat kurulumunu tekrar çalıştırarak seç ya da `.env` içine tam adını `ETIKET_YAZICI_ADI=` olarak yaz.

## Ayar (`.env`)
| Değişken | Anlamı | Varsayılan |
|---|---|---|
| `ETIKET_BASLIK` | Etikette yazan ad (en fazla 18 karakter, Türkçe harfler ASCII'ye çevrilir; ilk kelime üst satıra, kalanı alta) | `SERVIS DEFTERI` |
| `ETIKET_X_OFFSET` | Sağa(+)/sola(−) kaydırma, nokta (8 nokta = 1 mm) | `24` (3 mm sağa) |
| `ETIKET_Y_OFFSET` | Aşağı(+)/yukarı(−) kaydırma, nokta | `0` (eksi = yukarı, 8 nokta = 1 mm) |
| `NUMARA_X_OFFSET` | Yalnız **Numara etiketi** için sağa(+)/sola(−) kaydırma, nokta | `-4` (0,5 mm sola) |
| `NUMARA_Y_OFFSET` | Yalnız Numara etiketi için aşağı(+)/yukarı(−) kaydırma, nokta | `-9` (yaklaşık 1 mm yukarı) |
| `ETIKET_YON` | `DIRECTION` 0 veya 1 (etiket ters çıkarsa değiştir) | `1` |
| `ETIKET_GAP_MM` | Etiketler arası boşluk | `3` |
| `ETIKET_YOGUNLUK` | Koyuluk 1–15 | `8` |
| `ETIKET_YAZICI_ADI` | Windows'ta yazıcının adı ya da bir parçası | otomatik |

Varsayılan kaydırma XP-470B + 58×40 mm rulo için ayarlanmıştır. Kendi yazıcında etiket kayık çıkarsa önce `ETIKET_X_OFFSET` ve `ETIKET_Y_OFFSET` değerlerini değiştir.
Plaka uzun ya da yabancıysa yazı tipi otomatik küçülür, etiketten taşmaz.

QR indirme seçeneği ekrandan kaldırıldı. Etiket, bilgisayara USB ile bağlı yazıcıdan çıkar.
