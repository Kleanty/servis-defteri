# Servis Defteri – Hata Giderme Raporu (3. tur)

Kapsam: Entegrasyon (muhasebe belgesi), işlem metni geçmişi, bekleyen kayıt listesi, veritabanı, test ve kurulum incelemesi.
Dosya numaraları `linux/app/` içindir; `windows/app/` aynı değişikliği aldı (iki paketin `app.py` dosyaları aynı).
Uygulama adı, mimari ve mevcut akışlar değişmedi. Koda işletme veya şirket adı eklenmedi; "Vega" gibi bir ad depoda hiçbir yerde geçmiyor, entegrasyon genel bir API.

## Doğrulama sonuçları (önceki bulgular)

| # | Önceki bulgu | Sonuç |
|---|---|---|
| 4.1 | Tamamlanmış iş emrine yeni belge bağlanamıyor | **Kısmen doğru.** Aynı `ziyaret_no` daha önce eşleşmişse tamamlanmış iş emrine otomatik bağlanıyordu (`app.py` ~1480, `durum` filtresi yok). Bağlantı yoksa kayıt beklemeye düşüyor; bu kasıtlı ve doğru (plaka tek başına yeni ziyaret olabilir, belirsiz eşleşme otomatik yapılmaz). Eksik olan: **elle bağlama tamamlanmış iş emrini reddediyordu** (`eslesmeyen_islem`). |
| 4.2 | Belge kimliği | **Sorun yok.** `kayit_no` birincil anahtar (`database.py`), aynı numara tekrar gelince düzeltme/tekrar olarak işleniyor. Numara yoksa varsayılan olarak yalnızca birebir aynı içerik tekrar sayılıyor; `ENTEGRASYON_KAYIT_NO_ZORUNLU=1` ile reddediliyor (422). |
| 4.3 | `yapilan_islem` eski metni siliyor | **Doğru (P1).** `_ent_isle` eski metni hiçbir yere yazmadan eziyordu. |
| 4.4 | Eşzamanlı istekler | **Sorun yok.** Mevcut testler (20 ve 15 iş parçacıklı) tek kayıt ve 500 yok sonucunu veriyor; `IntegrityError` yolu tekrar/düzeltme mantığına düşüyor. |
| 5.1 | `LIMIT 100` | **Doğru (P2).** Bekleyen listede 100'den sonrası görünmüyor, rozet de en fazla 100 gösteriyordu. |

## Yapılan düzeltmeler

1. **P1 – İşlem metni geçmişi.** Yeni `islem_gecmisi` tablosu (yalnızca ekleme, mevcut veriye dokunmaz). Muhasebe metni değiştirince eski metin zaman, kaynak ve `kayit_no` ile kaydediliyor. Aynı metin (büyük/küçük harf farkı dahil) tekrar gelirse satır eklenmiyor. Geçmiş, iş emri düzenle sayfasında "İşlem metni geçmişi" bölümünde görünüyor. Muhasebe yine son karar verici. İş emri silinince geçmişi de siliniyor. (`app.py` 1289-1300, 779, 803; `database.py` 65-66)
2. **P1 – Tamamlanmış iş emrine elle bağlama.** Bekleyen kayıtta, aynı aracın açık iş emirlerine ek olarak son 5 tamamlanmış iş emri seçenek olarak çıkıyor ("tamamlanmış, yeniden açılmaz" yazısıyla). Bağlayınca iş emri yeniden açılmıyor, tamamlanma tarihi korunuyor. Başka aracın iş emrine bağlama hâlâ engelli. Otomatik eşleşme **değişmedi**. (`app.py` `_ent_aday_isemirleri`, `eslesmeyen_islem`)
3. **P2 – Bekleyen kayıtlar.** Sayfa başına 50 kayıt, Önceki/Sonraki, doğru toplam (rozet dahil), arama (kayıt no, neden, içerik). Arama sayfa değişiminde korunuyor. (`app.py` `eslesmeyen_kayitlar`, `eslesmeyen_kayitlar.html`)
4. **P2 – İndeks.** `entegrasyon_kayit(durum, olusturuldu_at)`. `EXPLAIN QUERY PLAN` bekleyen sorgusunda tam tablo taraması gösteriyordu. Boş veritabanında çalıştırdım; büyük veride ölçüm yapmadım.
5. **Belgeler.** `API-REHBER.md`, `ENTEGRASYON-API.md`, `openapi.yaml` (her iki paket) eski "eski metin saklanmaz" ifadesi yerine geçmiş davranışını anlatıyor.

API istek ve yanıt biçimi değişmedi.

## Eklenen testler

`tests/test_api_entegrasyon.py` (+5): işlem geçmişi ve tekrar; tamamlanmış iş emrine ikinci fatura ve farklı ziyaret; elle bağlama (tamamlanmış, başka araç reddi); `kayit_no` zorunluyken eksik numara; 120 bekleyen kayıt (sayfalama, arama, toplam, taşan sayfa).
`tests/test_database.py` (+1): eski veritabanında yeni tablo ve indeksler eklenir, veri korunur, ikinci açılışta silinmez.
Önceki turdan: CSV dışa aktarma, çöp kutusu ve geri alma (3 test, `test_akis.py`).
Üç yeni davranış testi, kodu eski haline getirince başarısız oldu (geçici bozarak denendi).

## Test sonuçları (gerçekten çalıştırıldı)

- Linux paketi: **239 test, OK** (1 atlandı).
- Windows paketi: **249 test, OK** (6 atlandı: Windows'a özgü testler bu Linux makinede atlanır).
- `pyflakes` temiz.
- Her ikisi de Linux makinede, `unittest` ile çalıştı.

## Çalıştırılamayan / doğrulanmayan

- Windows `.bat`/`.ps1` betikleri, servis kurulumu, yazıcı: **çalıştırılmadı**. Yalnızca Python testleri gerçek Windows'ta (GitHub Actions) çalıştı.
- Gerçek Raspberry Pi kurulumu, USB yedek, gerçek yazıcı: çalıştırılmadı.
- Gerçek muhasebe programına bağlantı: yapılmadı, yalnızca test istekleri.
- Yeni arayüz (arama kutusu, sayfalama, geçmiş bölümü) tarayıcıda gözle kontrol edilmedi; şablonlar testlerde derlendi ve çıktısı doğrulandı.
- PDF API belgeleri eski "saklanmaz" ifadesini içermiyor (metinlerinde aradım), güncellenmeleri gerekmedi.

## Çözülmemiş / karar bekleyen

- **CI (P2) – çözüldü:** Windows paketi için gerçek `windows-latest` işi (`test-windows`) eklendi. İlk çalıştırmada kırmızı çıktı (1 başarısızlık + 20 hata, 237 test); düzeltmelerden sonra **249 testin hepsi gerçek Windows'ta geçti** (8 atlandı).
  - 20 hata: CI, `.bat`/`kur.ps1` gibi `PYTHONUTF8=1` ile başlatılmıyordu (yerel kod sayfası cp1252). CI işine `PYTHONUTF8: "1"` eklendi; gerçek kurulum zaten böyle çalışıyor.
  - **Ürün düzeltmesi 1:** `app/config.py` ilk kurulum şifre başlığını yazdıramazsa (UTF-8 olmayan konsol) başlatma çöküyordu; artık ASCII yedek mesaj yazıyor.
  - **Ürün düzeltmesi 2 (Windows):** `scripts/calistir.py` — Windows'ta `SO_REUSEADDR` başka programın dinlediği porta bağlanmaya izin veriyordu, yani sunucu portu paylaşıp "kullanılıyor" hatası vermiyordu. Windows'ta artık önce özel (`SO_EXCLUSIVEADDRUSE`) bağlanma deneniyor; port doluysa mevcut açık hata ve yeniden deneme akışı çalışıyor.
  - Test: `test_wal_icindeki_kayit_onceki_kopyada_kalir` Windows'ta atlanır (açık bağlantı varken dosya değiştirilemez; gerçek kullanımda servis önce durdurulur).
- **Tek ortak parola, rol yok (P3):** Kullanıcı/rol sistemi büyük bir mimari değişiklik; yapılmadı.
- **Güncelleme paketi imzasız (P3).** Güncelleyici yalnızca HTTPS ve zip doğrulamasına dayanıyor.
- Tamamlanmış iş emrine **otomatik** bağlama yalnızca `ziyaret_no` ile; numarasız belge incelemeye düşüyor (kasıtlı).
- Önceki turlardan: Windows klasör izinleri, `kaldir.ps1`, işlem arama kutusu ve QR sekmeleri için ARIA, iş emri düzenlemede son kaydeden kazanır.

## Hız ölçümü (Linux, test istemcisi)

20.000 iş emri, 5.000 araç, 20.000 entegrasyon kaydı (10.000 bekleyen): bekleyen kayıtlar sayfası 45-90 ms, iş emirleri 30 ms, iş emirleri CSV 460 ms. Bekleyen sorgusu yeni indeksi kullanıyor (`EXPLAIN QUERY PLAN`). Raspberry Pi'de ölçülmedi, orada daha yavaş olur.

## Elle doğrulanması gerekenler

1. Dükkâna kurmadan önce Pi'de ve Windows'ta temiz kurulum, iş emri, yedek ve geri yükleme.
2. Gerçek muhasebe entegrasyonuyla: aynı ziyarete iki fatura, tamamlanmış iş emrine üçüncü belge.
3. Telefonda eşleşmeyen kayıtlar sayfası ve iş emri düzenledeki geçmiş bölümü.

## Önerilen iyileştirmeler

Windows CI; kullanıcı/rol sistemi; güncelleme imzası; büyük veride (20 bin iş emri üzerinde) sorgu süresi ölçümü; PDF belgelerinin yeniden üretimi.
