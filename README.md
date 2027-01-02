# 🔧 Servis Defteri

**Küçük oto servisler için tek ekranlı iş emri ve servis geçmişi uygulaması.**
Telefondan kullanılır, dükkandaki bir Windows bilgisayarda ya da Linux/Raspberry Pi'de çalışır, bulut aboneliği gerektirmez. Telefonla dükkân dışından açmak için ayrıca bir alan adı ve Cloudflare Tunnel bağlanır (bkz. `docs/DOMAIN-BAGLAMA.txt`).

[English summary below](#english-summary)

> ⚠️ **Lisans: yalnızca inceleme.** Bu depodaki kodu okuyabilirsin; çalıştırmak, kullanmak, kopyalamak veya dağıtmak için izin yoktur. Ayrıntı: [LICENSE](LICENSE).

![Servis Defteri – panel](docs/screenshots/03-panel.png)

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

1. **Vitrin sayfası (`/`)** – Herkese açık tanıtım: açık/kapalı rozeti, ara / WhatsApp / yol tarifi. **Özelleştir** menüsüyle (Linux: `./servis ozellestir`, Windows: `SERVIS-DEFTERI.bat` > 17) ayarlanır: işletme adı, telefon, adres, saatler, kapalı günler, harita, Google puanı, Instagram, hizmet kartları, markalar. Bilgiler `data/isletme.env` dosyasında durur; `.env` yalnızca şifre/anahtar/teknik ayarlar içindir (alanların listesi: `isletme.env.example`).
2. **Usta paneli** – Şifre korumalı: açık işler, müşteriler, araçlar, istatistik.
3. **QR servis kartı (`/arac/<token>`)** – Araca özel, tahmin edilemez adres. Müşteri geçmişi görür (kişisel bilgiler maskeli); usta girişliyse Ara / Haber Et / Yeni İş Emri çubuğu çıkar.
4. **Etiket yazdırma** – 58×40 mm yatay QR etiketi, USB TSPL termal yazıcıya tek dokunuşla (Xprinter XP-470B). Yazıcı sunucu bilgisayara USB ile bağlanır (bkz. `docs/YAZICI.md`).
5. **QR Çıkar** – Üst menüdeki QR simgesi: web sitesi, Instagram ve istediğin linkler için aynı yazıcıdan QR etiketi. Alt alta liste; her satırda **Önizle** ve **Sil**. Önizle etiketi gösterir, altında adet ve **Yazıcıdan Çıkart** açılır.


**Listeleri düzenleme (dükkâna göre):** Marka, model önerisi, yakıt, şanzıman ve hazır işlem düğmeleri `data` klasöründeki iki düz yazı dosyasından gelir. İlk açılışta paketle gelen hazır dosyalar (`app/varsayilan/`) `data` klasörüne kendiliğinden kopyalanır; Not Defteri ile açıp düzenlersin, yeniden başlatmaya gerek yoktur ve güncelleme bu dosyalara dokunmaz.

- `data/markalar.txt` — her satır bir marka: `Renault: Clio, Megane, Symbol`. Markayı çıkarmak için satırı sil, eklemek için yeni satır yaz. Model listesi yalnızca öneridir; listede olmayan model elle yazılır.
- `data/listeler.txt` — `[Yakıt]`, `[Şanzıman]` ve `[İşlem: 🛢️ Kategori]` bölümleri; her satır bir seçenek.

Dosya bozulursa bozuk satırlar atlanır, hiç okunamazsa `app/varsayilan/` içindeki hazır liste kullanılır. Dosyayı silersen oradan yeniden oluşturulur. Eski kayıtlardaki marka veya yakıt listeden çıksa da kayıtta aynen görünür.

## 3D parça: numara standı

QR Çıkar sayfasındaki **Numara** sekmesiyle çıkan etiket için torpido üstü kartlık için üç seçenek: katlanır stand (45°), menteşeli 45° çadır ve düz kartlık (Bambu A1 mini için hazır STL) [`3d/`](3d) klasöründedir; basım ayarları ve ölçü değiştirme: [`3d/README.md`](3d/README.md).

![Katlanır numara standı](3d/katlanir/numara-standi-onizleme.png)

## Özellikler

- Tek ekranda **hızlı iş emri** (plaka biçimi doğrulama, araç/müşteri otomatik bulma)
- **İşlem seçici**: sık yapılanlar öğrenilir, kategoriler, kendi işlemini ekleme ("Eklediklerim")
- Durum akışı: Beklemede → Devam Ediyor → Tamamlandı (araç teslim edilince)
- **Araç hasar haritası**: iş emrinde araç şeması üzerinde parça başına hasar türü ve şiddeti (yalnızca usta görür)
- Para takibi bilinçli olarak yoktur; yalnızca servis kaydı tutulur
- **Otomatik güncelleme** (isteğe bağlı, varsayılan kapalı): dükkanlar her gece GitHub'daki yeni sürüme bakar; önce veritabanı + kod yedeği alır, `data/` ve `.env`'e dokunmadan yeniler, sağlık kontrolü geçmezse eski sürüme döner. Windows görev zamanlayıcı, Linux/Pi systemd timer. Ayrıntı: `docs/GUNCELLEME.md`
- İsteğe bağlı **entegrasyon API'si** (varsayılan kapalı, yalnızca HTTPS + API anahtarı): muhasebe programı plakadaki tek açık iş emrine işlem, durum ve not ekler; varsayılan olarak yeni iş emri açmaz (yalnızca `.env` içinde `ENTEGRASYON_YENI_KAYIT=1` ise açar), emin olunamayanlar "Eşleşmeyen" listesinde onay bekler. API belgesi (PDF), OpenAPI ve 5 dilde örnek kod her paketin `docs/` klasöründe, dışarıdan deneme aracı `tools/` klasöründedir
- **WhatsApp şablonları**, arama, istatistik, **Excel/CSV dışa aktarma**, **Silinenler** (30 gün geri alınabilir), **Hareketler** (hangi cihaz ne yaptı; İstatistik sayfasında, 180 gün)
- **Yedek**: gece otomatik yedek; Windows'ta USB bellek ve Google Drive, Linux'ta USB ve rclone seçenekleri. Veritabanıyla birlikte küçük bir `ayarlar_SON.zip` de yedeklenir (işletme bilgisi, marka/model ve işlem listeleri, logo); şifre ve API anahtarı (`.env`) yedeğe girmez
- **Çevrimdışı çalışır** (Bootstrap yerel dosyadır), telefonda öncelikli arayüz, Türkçe



## Ekran görüntüleri

Telefon görünümü (güncel sürüm 1.0.0, 28 Ara 2026); masaüstü genişliği en altta. **Windows ve Linux paketlerinde arayüz aynıdır**; yalnızca kurulum ve betikler farklıdır. Görüntüler örnek (uydurma) verilerle alınmıştır. Dosyalar: [`docs/screenshots/`](docs/screenshots).

| | | |
|---|---|---|
| ![Vitrin](docs/screenshots/01-vitrin.png) <br> Vitrin | ![Giriş](docs/screenshots/02-giris.png) <br> Giriş | ![Panel](docs/screenshots/03-panel.png) <br> Panel |
| ![Yeni iş emri](docs/screenshots/04-yeni-is-emri.png) <br> Yeni iş emri | ![İşlem seçici](docs/screenshots/05-islem-secici.png) <br> İşlem seçici | ![İş emirleri](docs/screenshots/06-is-emirleri.png) <br> İş emirleri |
| ![Araçlar](docs/screenshots/07-araclar.png) <br> Araçlar | ![Müşterinin araçları](docs/screenshots/08-musteri-araclari.png) <br> Müşterinin araçları | ![QR kartı (müşteri)](docs/screenshots/09-qr-musteri.png) <br> QR kartı (müşteri) |
| ![QR kartı (usta girişli)](docs/screenshots/10-qr-usta.png) <br> QR kartı (usta girişli) | ![Etiket ekranı](docs/screenshots/11-etiket-ekrani.png) <br> Etiket ekranı | ![İstatistik](docs/screenshots/12-istatistik.png) <br> İstatistik |
| ![İş emri düzenle](docs/screenshots/13-is-emri-duzenle.png) <br> İş emri düzenle | ![Eklediklerim](docs/screenshots/15-eklediklerim.png) <br> Eklediklerim | ![Dışa aktarma](docs/screenshots/16-disa-aktar.png) <br> Dışa aktarma |
| ![Entegrasyon: eşleşmeyen kayıtlar](docs/screenshots/17-eslesmeyen-kayitlar.png) <br> Entegrasyon: eşleşmeyen kayıtlar | ![Cihaz adı](docs/screenshots/18-cihaz-adi.png) <br> Cihaz adı | ![Hareketler](docs/screenshots/19-hareketler.png) <br> Hareketler |
| ![Dış sistem: reddedilenler](docs/screenshots/20-dis-sistem-reddedilen.png) <br> Dış sistem: reddedilenler | ![Hasar haritası](docs/screenshots/21-hasar-haritasi.png) <br> Hasar haritası | ![Hasar paneli](docs/screenshots/22-hasar-paneli.png) <br> Hasar paneli |
| ![İş emri kartında hasar](docs/screenshots/23-hasar-is-emri-karti.png) <br> İş emri kartında hasar | ![QR Çıkar](docs/screenshots/24-qr-cikar.png) <br> QR Çıkar: Linkler sekmesi | ![QR Çıkar önizleme](docs/screenshots/25-qr-cikar-onizleme.png) <br> Önizle → etiket önizleme + Yazıcıdan Çıkart |
| ![Numara etiketi](docs/screenshots/26-qr-cikar-numara.png) <br> Numara sekmesi: yalnız numara etiketi | ![Yazı etiketi](docs/screenshots/27-qr-cikar-yazi.png) <br> Yazı sekmesi: serbest yazı etiketi | ![IBAN etiketi](docs/screenshots/28-qr-cikar-iban.png) <br> Yazı sekmesi: IBAN etiketi |
| ![Müşteriler](docs/screenshots/29-musteriler.png) <br> Müşteriler | ![Arama](docs/screenshots/30-arama.png) <br> Arama | ![Silinenler](docs/screenshots/31-silinenler.png) <br> Silinenler (30 gün) |
| ![Araç sayfası](docs/screenshots/32-arac-detay.png) <br> Araç sayfası | ![Bildirimler](docs/screenshots/33-bildirimler.png) <br> Bildirimler: internet / tünel kesintileri | |

**Masaüstü (1280 px)**

![Masaüstü – iş emirleri](docs/screenshots/14-masaustu-is-emirleri.png)

## Teknoloji

Python 3 · Flask 3 · Waitress · SQLite (WAL) · Jinja2 · Bootstrap 5.3 (yerel) · qrcode/Pillow · pyusb (Linux) / pywin32 (Windows). Uygulama `app/` altında, veritabanı kurulu klasörde `data/` altında.

## Durum

- **Windows** ve **Linux (Raspberry Pi)** sürümleri geliştiricisi tarafından gerçek cihazlarda kurulup denendi: kurulum, menü, etiket yazdırma ve QR servis sayfası çalışıyor.
- Raspberry Pi + Xprinter XP-470B gerçek donanımda test edildi.
- Otomatik testler (`tests/`) her push'ta GitHub Actions ile iki klasör için de koşar.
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
