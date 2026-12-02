# Etiket yazıcı

Tek etiket türü: **58 × 40 mm, yatay** (solda büyük QR, sağda işletme adı ve plaka). TSPL dilini anlayan USB termal yazıcılar için.

> ✅ **Gerçek donanımda test edildi: Xprinter XP-470B** (203 dpi, USB, TSPL) — Raspberry Pi 4B üzerinde, uygulamadan tek dokunuşla.

## Kurulum
1. Yazıcıyı USB ile bağla, aç, 58×40 mm etiket rulosunu tak.
2. `bash install/kurulum.sh` takılı USB yazıcıları listeler; etiket yazıcısının numarasını seç. Seçim `.env` içine `ETIKET_USB_ID` olarak yazılır ve yalnızca o cihaza izin veren udev kuralı kurulur. (Yazıcıyı sonradan değiştirirsen: `./servis yazici-test`, çıkan kimliği `.env` içine yaz, kurulumu tekrar çalıştır.)
3. Paket gerekirse: `sudo apt install -y libusb-1.0-0` (kurulum betiği `pyusb`'ı sanal ortama kurar).
4. Panelde araç → **Etiket** → **🖨️ Yazıcıdan Çıkart (USB)**. Sağ üstteki rozet yazıcının bağlı olup olmadığını gösterir.

## Nasıl gönderiyor?
1. **Seçili yazıcı:** `.env` içindeki `ETIKET_USB_ID` ile pyusb üzerinden doğrudan USB. Seçili yazıcı takılı değilse başka hiçbir yazıcıya GÖNDERİLMEZ; hata gösterilir. `ETIKET_USB_ID` boşsa yalnızca bilinen XP-470B (`2d37:82c5`) aranır.
2. **Yedek yol:** `ETIKET_USB_ID` yoksa ve XP-470B bulunmazsa `/dev/etiket` ya da tek bir `/dev/usb/lp*` aygıtı kullanılır. Birden fazla yazıcı varsa ve seçim yapılmamışsa yazdırma reddedilir (tahmin edilmez).
3. `.env` içinde `ETIKET_AYGIT=/dev/xxx` verirsen yalnızca o aygıt kullanılır.

Yazıcı kapalı, kapak açık ya da kâğıt bitmişse uygulama donmaz; 8 saniye içinde anlaşılır bir hata gösterir. Art arda çift dokunuş 3 saniye engellenir.

## Başka bir yazıcı kullanıyorsan
`lsusb` çıktısındaki `xxxx:yyyy` kimliğini `.env` içine `ETIKET_USB_ID=xxxx:yyyy` olarak yaz. Yazıcı TSPL konuşmuyorsa (yalnızca ESC/POS ya da ZPL) etiket çıkmaz.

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
| `ETIKET_USB_ID` | Yazıcının USB kimliği | `2d37:82c5` |
| `ETIKET_AYGIT` | Elle aygıt yolu (USB yolu devre dışı kalır) | otomatik |

Varsayılan kaydırma XP-470B + 58×40 mm rulo için ayarlanmıştır. Kendi yazıcında etiket kayık çıkarsa önce `ETIKET_X_OFFSET` ve `ETIKET_Y_OFFSET` değerlerini değiştir.
Plaka uzun ya da yabancıysa yazı tipi otomatik küçülür, etiketten taşmaz.

QR indirme seçeneği ekrandan kaldırıldı. Etiket, bilgisayara USB ile bağlı yazıcıdan çıkar.
