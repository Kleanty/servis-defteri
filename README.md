# 🔧 Servis Defteri

**Küçük oto servisler için tek ekranlı iş emri ve servis geçmişi uygulaması.**
Telefondan kullanılır, dükkandaki bir Windows bilgisayarda ya da Linux/Raspberry Pi'de çalışır, bulut aboneliği gerektirmez.

[English summary below](#english-summary)

> ⚠️ **Lisans: yalnızca inceleme.** Bu depodaki kodu okuyabilirsin; çalıştırmak, kullanmak, kopyalamak veya dağıtmak için izin yoktur. Ayrıntı: [LICENSE](LICENSE).

![Servis Defteri – panel](windows/docs/screenshots/03-panel.png)

---

## Ne işe yarar?

Küçük bir servisin en büyük derdi **kayıt tutmak**: "Bu araç en son ne zaman geldi, ne yapıldı?" Servis Defteri bunu
**araç geldiği anda 10 saniyede** kayda alır ve müşteriye **kendi aracının servis geçmişini gösteren bir QR kartı** verir.

Tasarım ilkesi: **usta elleri yağlıyken telefonla kullanabilmeli.** Az alan, büyük düğme, ezber gerektirmeyen akış.
Yeni iş emri için **yalnızca plaka ve giriş km** zorunludur; müşteri adı, telefon, marka ve model isteğe bağlıdır.


## Depo yapısı: Windows ve Linux ayrı klasörler

| Klasör | Ne için | Kurulum |
|---|---|---|
| [`windows/`](windows) | Dükkandaki Windows 10/11 bilgisayar | [`windows/README.md`](windows/README.md) · [`windows/docs/WINDOWS.md`](windows/docs/WINDOWS.md) — `SERVIS-DEFTERI.bat` ile numaralı menü, **11 = Kur** |
| [`linux/`](linux) | Raspberry Pi / Debian / Ubuntu | [`linux/README.md`](linux/README.md) · [`linux/docs/LINUX-KURULUM.md`](linux/docs/LINUX-KURULUM.md) — `bash install/kurulum.sh`, sonra `./servis` menüsü |

İki klasörde uygulama (`app/`) aynıdır; yalnızca kurulum, çalıştırma ve yedek betikleri platforma göre farklıdır. Her klasör kendi başına bir pakettir.

> **Çok dükkânlı (bulut) sürüm ayrı depodadır:** `servis-defteri-bulut`. Tek internete açık sunucuda birden fazla dükkân için tasarlanmıştır; bu depodaki paketlerle aynı kurulumu paylaşmaz.

## Genel işleyiş

> 📍 Hangi düğmeye basınca nereye gidildiği: **[Ekran akışı şeması](docs/AKIS-SEMASI.md)**
> 🔌 Muhasebe programı gibi dış sistemleri bağlamak için: **API rehberi** → [Linux](linux/docs/API-REHBER.md) · [Windows](windows/docs/API-REHBER.md)

```
Araç gelir ──► Plaka + giriş km ──► Araç/müşteri otomatik bulunur (yoksa açılır)
      │
      ▼
  İşlemler seçilir (sık yapılanlar tek dokunuş) ──► İş emri açılır
      │
      ▼
  Devam Ediyor ──► "Araç hazır" WhatsApp mesajı ──► Teslim Et (= Tamamlandı)
      │
      ▼
  Araç etiketi (QR) yazdırılır ──► sonraki gelişte QR okutulur, geçmiş görünür
```

1. **Vitrin sayfası (`/`)** – Herkese açık tanıtım: açık/kapalı rozeti, ara / WhatsApp / yol tarifi. `.env` ile ayarlanır.
2. **Usta paneli** – Şifre korumalı: açık işler, müşteriler, araçlar, istatistik.
3. **QR servis kartı (`/arac/<token>`)** – Araca özel, tahmin edilemez adres. Müşteri geçmişi görür (kişisel bilgiler maskeli); usta girişliyse Ara / Haber Et / Yeni İş Emri çubuğu çıkar.
4. **Etiket yazdırma** – 58×40 mm yatay QR etiketi, USB TSPL termal yazıcıya tek dokunuşla (Xprinter XP-470B). Sunucu evde, yazıcı dükkânda ise telefondan Bluetooth (BLE) ile de basılabilir (Android Chrome + HTTPS, bkz. `docs/YAZICI.md`).
5. **QR Çıkar** – Üst menüdeki QR simgesi: web sitesi, Instagram ve istediğin linkler için aynı yazıcıdan QR etiketi. Alt alta liste; her satırda **Önizle** ve **Sil**. Önizle etiketi gösterir, altında adet ve **Yazıcıdan Çıkart** açılır.


## Özellikler

- Tek ekranda **hızlı iş emri** (plaka biçimi doğrulama, araç/müşteri otomatik bulma)
- **İşlem seçici**: sık yapılanlar öğrenilir, kategoriler, kendi işlemini ekleme ("Eklediklerim")
- Durum akışı: Beklemede → Devam Ediyor → Tamamlandı (araç teslim edilince)
- **Araç hasar haritası**: iş emrinde araç şeması üzerinde parça başına hasar türü ve şiddeti (yalnızca usta görür)
- Para takibi bilinçli olarak yoktur; yalnızca servis kaydı tutulur
- İsteğe bağlı **entegrasyon API'si** (varsayılan kapalı, yalnızca HTTPS + API anahtarı): muhasebe programı plakadaki tek açık iş emrine işlem, durum ve not ekler; yeni iş emri açmaz, emin olunamayanlar "Eşleşmeyen" listesinde onay bekler. API belgesi (PDF), OpenAPI ve 5 dilde örnek kod her paketin `docs/` klasöründe, dışarıdan deneme aracı `tools/` klasöründedir
- **WhatsApp şablonları**, arama, istatistik, **Excel/CSV dışa aktarma**, **Silinenler** (30 gün geri alınabilir), **Hareketler** (hangi cihaz ne yaptı; İstatistik sayfasında, 180 gün)
- **Yedek**: gece otomatik yedek; Windows'ta USB bellek ve Google Drive, Linux'ta USB ve rclone seçenekleri
- **Çevrimdışı çalışır** (Bootstrap yerel dosyadır), telefonda öncelikli arayüz, Türkçe



## Ekran görüntüleri (Windows; Linux görüntüleri [`linux/docs/screenshots/`](linux/docs/screenshots) altında)

| | | |
|---|---|---|
| ![Vitrin](windows/docs/screenshots/01-vitrin.png) <br> Vitrin | ![Giriş](windows/docs/screenshots/02-giris.png) <br> Giriş | ![Panel](windows/docs/screenshots/03-panel.png) <br> Panel |
| ![Hızlı iş emri](windows/docs/screenshots/04-yeni-is-emri.png) <br> Hızlı iş emri | ![İşlem seçici](windows/docs/screenshots/05-islem-secici.png) <br> İşlem seçici | ![İş emirleri](windows/docs/screenshots/06-is-emirleri.png) <br> İş emirleri |
| ![Araçlar](windows/docs/screenshots/07-araclar.png) <br> Araçlar | ![Müşterinin araçları](windows/docs/screenshots/08-musteri-araclari.png) <br> Müşterinin araçları | ![QR kartı (müşteri)](windows/docs/screenshots/09-qr-musteri.png) <br> QR kartı (müşteri) |
| ![QR kartı (usta girişli)](windows/docs/screenshots/10-qr-usta.png) <br> QR kartı (usta girişli) | ![Etiket ekranı](windows/docs/screenshots/11-etiket-ekrani.png) <br> Etiket ekranı | ![İstatistik](windows/docs/screenshots/12-istatistik.png) <br> İstatistik |
| ![İş emri düzenle](windows/docs/screenshots/13-is-emri-duzenle.png) <br> İş emri düzenle | ![Eklediklerim](windows/docs/screenshots/15-eklediklerim.png) <br> Eklediklerim | ![Dışa aktarma](windows/docs/screenshots/16-disa-aktar.png) <br> Dışa aktarma |
| ![Entegrasyon: eşleşmeyen kayıtlar](windows/docs/screenshots/17-eslesmeyen-kayitlar.png) <br> Entegrasyon: eşleşmeyen kayıtlar | ![Cihaz adı](windows/docs/screenshots/18-cihaz-adi.png) <br> Cihaz adı | ![Hareketler](windows/docs/screenshots/19-hareketler.png) <br> Hareketler |
| ![Dış sistem: reddedilenler](windows/docs/screenshots/20-dis-sistem-reddedilen.png) <br> Dış sistem: reddedilenler | ![Hasar haritası](windows/docs/screenshots/21-hasar-haritasi.png) <br> Hasar haritası | ![Hasar paneli](windows/docs/screenshots/22-hasar-paneli.png) <br> Hasar paneli |
| ![İş emri kartında hasar](windows/docs/screenshots/23-hasar-is-emri-karti.png) <br> İş emri kartında hasar | ![QR Çıkar](windows/docs/screenshots/24-qr-cikar.png) <br> QR Çıkar: web sitesi, Instagram ve linkler | ![QR Çıkar önizleme](windows/docs/screenshots/25-qr-cikar-onizleme.png) <br> Önizle → etiket önizleme + Yazıcıdan Çıkart |

> Ekran görüntülerindeki tüm isimler, plakalar ve telefonlar uydurmadır. Görüntüler önceki bir sürümden alınmış olabilir; ayrıntılar değişmiş olabilir.

## Teknoloji

Python 3 · Flask 3 · Waitress · SQLite (WAL) · Jinja2 · Bootstrap 5.3 (yerel) · qrcode/Pillow · pyusb (Linux) / pywin32 (Windows). Uygulama `app/` altında, veritabanı kurulu klasörde `data/` altında.

## Durum

- **Windows** ve **Linux (Raspberry Pi)** sürümleri geliştiricisi tarafından gerçek cihazlarda kurulup denendi: kurulum, menü, etiket yazdırma ve QR servis sayfası çalışıyor.
- Raspberry Pi + Xprinter XP-470B gerçek donanımda test edildi.
- Otomatik testler (`tests/`) her push'ta GitHub Actions ile iki klasör için de koşar (henüz ilk push yapılmadı, sonuçlar görülmedi).
- `systemd` yeniden başlatma sınırı ayarları (`StartLimit*`, `RestartPreventExitStatus`) için ayrı bir sınama yapılmadı.

## Güvenlik özeti

Şifre PBKDF2-SHA256 (600.000 tur) · CSRF koruması · yanlış giriş sınırı · "tüm cihazlardan çıkış" · cihaz adı + hareket kaydı · güvenlik başlıkları ·
panel arama motorlarına kapalı · QR sayfasında müşteri adı maskeli. İlk açılışta rastgele yönetici şifresi üretilir (sabit şifre yoktur).
**`.env` ve `data/` klasörünü asla GitHub'a yükleme** (`.gitignore` dışlar). Ayrıntı: [GUVENLIK.md](linux/docs/GUVENLIK.md).

## Testler

```bash
cd linux      # ya da: cd windows
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Lisans

**Yalnızca inceleme (view-only).** Kod bu depoda okunabilir; kullanım, kopyalama, değiştirme ve dağıtım için yazılı izin gerekir. Ayrıntı: [LICENSE](LICENSE).

## İletişim
Kullanım izni, soru veya iş birliği için: **ahmet.taner.2002@hotmail.com**



---

## English summary

**Servis Defteri** ("Service Ledger") is a lightweight, self-hosted job-card and service-history app for **small independent auto repair shops**.
A mechanic opens a work order from a phone in ~10 seconds (only **plate and entry mileage are required**), tracks status, sends WhatsApp
notifications and hands the customer a **QR service card** (plus a printable 58×40 mm thermal label) showing the vehicle's service history with masked personal data.

Two self-contained packages: [`windows/`](windows) (menu-driven installer, scheduled task, USB/Google Drive backup) and [`linux/`](linux) (systemd, Raspberry Pi). The multi-shop (cloud) edition lives in a separate repository, `servis-defteri-bulut`.
Stack: Flask 3, Waitress, SQLite, Jinja2, Bootstrap 5. UI language: Turkish.

**License: view-only.** The source is public for inspection; it is not licensed for use, copying, modification or distribution. See [LICENSE](LICENSE).

**Contact:** ahmet.taner.2002@hotmail.com (permission requests, questions, collaboration).
