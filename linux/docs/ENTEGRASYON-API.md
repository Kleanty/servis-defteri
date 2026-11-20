# Servis Defteri Entegrasyon API (kısa özet)

Dış sistemin (ör. muhasebe programı) gönderdiği kaydı, ustanın Servis Defteri'nde açtığı iş emriyle eşleştirir. Varsayılan olarak yeni iş emri açmaz. Yalnızca `.env` içinde `ENTEGRASYON_YENI_KAYIT=1` seçiliyse, araç veya açık iş emri bulunamadığında yeni iş emri açabilir.
**Adım adım rehber (kurulum, gerçek senaryolar, hata yönetimi, örnek kodlar):** `API-REHBER.md` / `Servis-Defteri-API-Rehber.pdf`
Tam belge: `Servis-Defteri-Entegrasyon-API.pdf` (örnek kodlarla) · makine-okunur: `openapi.yaml` · örnekler: `ornekler/`

- `POST https://alanadiniz.com/api/v1/is-emirleri` · `GET /api/v1/saglik`
- Kimlik: `Authorization: Bearer <ENTEGRASYON_API_ANAHTARI>` · yalnızca HTTPS · isteğe anlamlı bir `User-Agent` ekle (boş/varsayılan kimlikler Cloudflare'de **403** ile kesilebilir)
- Zorunlu alan: `plaka`. İsteğe bağlı: `kayit_no`, `km`, `marka`, `model`, `musteri_ad`, `telefon`, `eposta`, `adres`, `yapilan_islem`, `durum`, `gelis_zamani`, `gidis_zamani`, `not` (eski örneklerdeki `notlar` adı da kabul edilir)
- `yapilan_islem`: karşı sistem son karar → mevcut "Yapılan işlem"in yerine yazılır, eski metin nota "Önceki işlem: …" olarak saklanır. "Ne yapılacak?" (geliş nedeni) alanına dokunulmaz.
- Müşteri/araç alanları yalnızca boşsa tamamlanır. `durum` gelirse uygulanır (Tamamlandı → gidiş zamanı yazılır).
- Eşleşme güvenli değilse (plaka kayıtsız / açık iş emri yok / birden fazla açık / km uyuşmuyor / iş emri çok eski) → `202`, kayıt üst menüdeki **🔗 Dış sistem** düğmesindeki **Karar bekleyen** sekmesine düşer. Reddedilen (kabul edilmeyen) istekler aynı sayfada **Reddedilen** sekmesinde görünür; telefon, adres ve e-posta gizlenir, bilinmeyen alanlar saklanmaz.

## .env ayarları
`ENTEGRASYON_API_ANAHTARI` (boşsa API kapalı; `venv/bin/python -c "import secrets;print(secrets.token_urlsafe(32))"` ile üret) · `ENTEGRASYON_KM_TOLERANS=50` · `ENTEGRASYON_GUN_ARALIGI=5` · `ENTEGRASYON_KAYIT_NO_ZORUNLU=0` · `ENTEGRASYON_HTTPS_ZORUNLU=1` · `ENTEGRASYON_YENI_KAYIT=0`

Not: HTTPS denetimi `X-Forwarded-Proto` başlığını yalnızca `.env` içindeki `TRUSTED_PROXY_IPS` ile açıkça güvenilen bir vekilden gelen istekte dikkate alır. Aynı bilgisayardaki vekil (Cloudflare Tunnel vb.) varsayılan olarak güvenilir; vekil ayrı makinedeyse iç IP/CIDR adresini bu ayara ekle. Doğrudan HTTP erişimini üretimde açma.

## Test
`venv/bin/python scripts/entegrasyon_deneme.py` — demo kayıtlarla 17 senaryo, nerede hata olduğunu söyler (`--temizle` demo kayıtları siler, `--internet --hafif` alan adı üzerinden bağlantı/güvenlik kontrolü yapar). Dışarıdan 403 gelirse sebep uygulama değil Cloudflare'dir (Security → Events).
Başka bir bilgisayardan tek kayıt göndermek için: `tools/disaridan_gonder.py`.
