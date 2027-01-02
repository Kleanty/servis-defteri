# Servis Defteri Entegrasyon API (kısa özet)

Dış sistemin (ör. muhasebe programı) gönderdiği kaydı, ustanın Servis Defteri'nde açtığı iş emriyle eşleştirir. Varsayılan olarak yeni iş emri açmaz. Yalnızca `.env` içinde `ENTEGRASYON_YENI_KAYIT=1` seçiliyse, araç veya açık iş emri bulunamadığında yeni iş emri açabilir.
**Adım adım rehber (kurulum, gerçek senaryolar, hata yönetimi, örnek kodlar):** `API-REHBER.md` / `Servis-Defteri-API-Rehber.pdf`
Tam belge: `Servis-Defteri-Entegrasyon-API.pdf` (örnek kodlarla) · makine-okunur: `openapi.yaml` · örnekler: `ornekler/`

- `POST https://alanadiniz.com/api/v1/is-emirleri` (deneme için `?dene=1`: hiçbir şey yazılmaz) · `GET /api/v1/saglik` · `GET /api/v1/kayitlar/<kayit_no>` · `GET /api/v1/durum`
- Kimlik: `Authorization: Bearer <ENTEGRASYON_API_ANAHTARI>` · yalnızca HTTPS · isteğe anlamlı bir `User-Agent` ekle (boş/varsayılan kimlikler Cloudflare'de **403** ile kesilebilir)
- Zorunlu alan: `plaka`. İsteğe bağlı: `kayit_no`, `km`, `marka`, `model`, `musteri_ad`, `telefon`, `eposta`, `adres`, `yapilan_islem`, `durum`, `gelis_zamani`, `gidis_zamani`, `not`, `ziyaret_no`, `belge_turu`, `belge_durumu` (aktif/iptal/iade), `belge_tarihi`, `belge_surumu`, `kalemler` (eski örneklerdeki `notlar` adı da kabul edilir)
- `yapilan_islem`: karşı sistem son karar → mevcut "İşlemler"in yerine yazılır, önceki metin (ustanın yazdığı dahil) kaybolmaz: iş emri düzenle sayfasındaki **İşlem metni geçmişi** bölümüne zaman, kaynak ve belge numarasıyla kaydedilir; aynı metin tekrar gelirse geçmişe satır eklenmez. Uygulamada tek iş alanı vardır ("İşlemler"; eski "geliş nedeni" alanı kalktı, API onu ne okur ne yazar).
- Aynı `kayit_no` farklı içerikle gelirse (düzeltme) bağlı iş emri **güncellenir** (200 `durum:"guncellendi"`, 409 yok); plaka değiştiyse 202 ile usta onayına düşer. Düşük `belge_surumu` uygulanmaz. Aynı `kayit_no` ile gelen kısmi istekte gönderilmeyen alanlar (belge alanları, `kalemler`, müşteri/araç bilgisi) kayıtlı değerini korur; silmek için `"kalemler": []` (yalnız kalemler) ya da `"belge_temizle": true` (tüm belge alanları). Saklı içeriği bozuk bir kayıt "tekrar" sayılmaz: bekleyen kayıt yeni gönderimle onarılır, eşleşmiş kayıt için yeni gönderim usta onayına düşer. Kapanmış (Tamamlandı) iş emri API ile yeniden açılmaz.
- `marka`/`model` API'den ne geliyorsa onunla güncellenir (eski değer iş emri notuna yazılır). Müşteri alanları yalnızca boşsa tamamlanır. `ziyaret_no` aynı ziyaretin belgelerini aynı iş emrinde toplar; belgeler iş emri sayfasında **Muhasebe belgeleri** bölümünde görünür. `durum` gelirse uygulanır (Tamamlandı → gidiş zamanı yazılır).
- Eşleşme güvenli değilse (plaka kayıtsız / açık iş emri yok / birden fazla açık / km uyuşmuyor / iş emri çok eski) → `202`, kayıt üst menüdeki **🔗 Dış sistem** düğmesindeki **Karar bekleyen** sekmesine düşer. Reddedilen (kabul edilmeyen) istekler aynı sayfada **Reddedilen** sekmesinde görünür; telefon, adres ve e-posta gizlenir, bilinmeyen alanlar saklanmaz.

## .env ayarları
`ENTEGRASYON_API_ANAHTARI` (kurulum otomatik üretir; boşsa API kapalı) · `ENTEGRASYON_KM_TOLERANS=50` · `ENTEGRASYON_GUN_ARALIGI=5` · `ENTEGRASYON_KAYIT_NO_ZORUNLU=0` · `ENTEGRASYON_HTTPS_ZORUNLU=1` · `ENTEGRASYON_YENI_KAYIT=0`

Not: HTTPS denetimi `X-Forwarded-Proto` başlığını yalnızca `.env` içindeki `TRUSTED_PROXY_IPS` ile açıkça güvenilen bir vekilden gelen istekte dikkate alır. Aynı bilgisayardaki vekil (Cloudflare Tunnel vb.) varsayılan olarak güvenilir; vekil ayrı makinedeyse iç IP/CIDR adresini bu ayara ekle. Doğrudan HTTP erişimini üretimde açma.

## Test
**SERVIS-DEFTERI.bat → 7) API testi** içindeki internet testi geçiyorsa (6/6) dışarıdan erişim ve güvenlik çalışıyordur. Dışarıdan 403 gelirse sebep uygulama değil Cloudflare'dir (Security → Events).
**SERVIS-DEFTERI.bat → 7) API testi** (demo kayıtlarla 26 senaryo, nerede hata olduğunu söyler) · `python scripts\entegrasyon_deneme.py --temizle` demo kayıtları siler.
Başka bir bilgisayardan tek kayıt göndermek için: `tools\DISARIDAN-GONDER.bat`.
