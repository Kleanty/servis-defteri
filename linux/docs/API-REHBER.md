# Servis Defteri API Rehberi

**Dış sistem (muhasebe, fatura, ERP programı) ile Servis Defteri'ni bağlama kılavuzu.** Bu rehber "ne işe yarar, nasıl kurulur, hangi istek ne yapar, sorun olursa ne yapılır" sorularını adım adım yanıtlar. Alan alan teknik tanım için `Servis-Defteri-Entegrasyon-API.pdf` ve `openapi.yaml` dosyalarına bakın. Bu rehberdeki tüm istek ve yanıtlar gerçek bir Servis Defteri üzerinde çalıştırılarak alınmıştır.

## 1. Bu API ne işe yarar?

Usta aracı Servis Defteri'nde açar (plaka + km; iş emri ve etiket oluşur). Muhasebe programı servisi işleyip kaydı oluşturunca **tek bir istek** gönderir. Servis Defteri bu isteği ustanın açtığı iş emriyle eşleştirir ve işi **ustanın yeniden yazmasına gerek kalmadan** günceller:

- **"Yapılan işlem"** alanı karşı sistemin gönderdiğiyle dolar.
- **Durum** (Beklemede / Devam Ediyor / Tamamlandı) güncellenir; Tamamlandı ise gidiş zamanı yazılır.
- Müşteri/araç bilgilerinden **boş olanlar** tamamlanır (dolu olan ezilmez).

![Akış](api-rehber-akis.png)

Üç kural vardır:

1. **Tahmin yok.** Plaka, km ve açık iş emri tam uyuşmuyorsa kayıt bağlanmaz; ustanın kararına bırakılır (202).
2. **Yinelenme yok.** Aynı `kayit_no` ikinci kez gönderilirse işlem tekrarlanmaz.
3. **Yeni iş emri açılmaz** (varsayılan). İstenirse tek bir ayarla değişir (bkz. Bölüm 5).

## 2. 10 dakikada başlayın

| Adım | Ne yapılır | Nerede |
|---|---|---|
| 1 | **API anahtarını bulun.** Kurulum sırasında otomatik üretilir: `.env` dosyasında `ENTEGRASYON_API_ANAHTARI=...` satırı. Boşsa API kapalıdır (404). Yenisi için: `python -c "import secrets;print(secrets.token_urlsafe(32))"` | Linux: `.env` (kurulum klasörü) · Windows: `C:\ServisDefteri\.env` |
| 2 | **Alan adı ve HTTPS.** Dış sistem sunucuya internetten HTTPS ile erişir (ör. `https://alanadiniz.com/api/v1`). Düz `http://` reddedilir (400 `HTTPS_REQUIRED`). | Kurulumdaki alan adı/Cloudflare adımı |
| 3 | **Ayarı değiştirdiyseniz yeniden başlatın.** | Linux: `./servis yeniden` · Windows: `SERVIS-DEFTERI.bat` → 3 |
| 4 | **Bağlantıyı deneyin** (anahtar gerekmez): `curl https://alanadiniz.com/api/v1/saglik` → `200` | herhangi bir bilgisayar |
| 5 | **Kendi kendine test:** demo kayıtlarla 17 senaryo, hata varsa nerede olduğunu söyler. | Linux: `./servis api-test` · Windows: `SERVIS-DEFTERI.bat` → 7 |
| 6 | **İlk gerçek istek:** Bölüm 4'teki "Basit eşleşme" örneğini kendi plakanızla gönderin. | |

> **Önemli:** Her isteğe anlamlı bir `User-Agent` ekleyin (ör. `MuhasebeYazilimi/1.0`). Sunucunun önünde Cloudflare gibi bir güvenlik duvarı varsa kimliksiz/varsayılan kimlikli istekler **403** ile engellenebilir.

## 3. Ne gönderirsem ne olur? (alan alan)

Yalnızca **`plaka`** zorunludur. Gerisi isteğe bağlıdır; ne kadar çok bilgi gönderirseniz eşleşme o kadar güvenli olur.

| Alan | Ne yapar | Servis Defteri'nde nerede görünür |
|---|---|---|
| `plaka` | Hangi araç/iş emri olduğunu belirler. `35 ABC 123` ve `35ABC123` aynıdır. Özel/yabancı plaka için `"ozel_plaka": true` ekleyin. | Araç, iş emri kartı |
| `km` | Eşleşmeyi **güvenli** yapar: ustanın girdiği giriş km'sinden en çok ±50 (ayarlanabilir) farklıysa eşleşmez. Kayıtlı km'nin yerine geçmez. | Karar bekleyen listesinde "Km uyuşmuyor" nedeni |
| `kayit_no` | Karşı sistemdeki belge/kayıt numarası. **Yinelenmeyi önler.** Önerilir; her servis için farklı olmalıdır. | Karar bekleyen/Reddedilen listesinde "Kayıt no" |
| `yapilan_islem` | Metin veya liste (`["Yağ değişimi","Yağ filtresi"]`). Mevcut "Yapılan işlem"in **yerine** yazılır; eski metin nota "Önceki işlem: …" olarak saklanır. Gönderilmezse işlem alanı değişmez. | İş emri düzenle → **Yapılan işlem** |
| `durum` | `Beklemede` \| `Devam Ediyor` \| `Tamamlandı`. Tamamlandı → iş emri kapanır. Gönderilmezse durum değişmez. | İş emri kartındaki durum |
| `gelis_zamani`, `gidis_zamani` | ISO 8601 (`2026-11-20T17:00:00+03:00`). Saat dilimsiz değer Türkiye saati sayılır. `gidis_zamani` yalnızca durum Tamamlandı iken gidiş zamanı olur. | Kartta Geliş / Teslim |
| `marka`, `model` | Yalnızca araçta **boşsa** doldurulur. | Araç sayfası |
| `musteri_ad`, `telefon`, `eposta`, `adres` | Yalnızca boşsa tamamlanır. İsim yalnızca "İSİMSİZ" kayıtta güncellenir. Geçersiz telefon/e-posta yok sayılır. | Araç sayfası, müşteri |
| `not` | İş emri notuna **eklenir**. | İş emri notu |

**Değiştirilemeyen:** "Ne yapılacak?" (geliş nedeni) alanı API'den değişmez; onu usta girer.

## 4. Gerçek senaryolar ve yanıtlar

Aşağıdaki her istek, gerçek bir Servis Defteri'ne gönderilip yanıtı olduğu gibi alınmıştır. Her istekte `Authorization: Bearer <API_ANAHTARI>`, `User-Agent` ve `Content-Type: application/json` başlıkları vardır.

### 4.1 Sağlık kontrolü

Bağlantı ve TLS çalışıyor mu? Veri döndürmez; kurulumdan sonraki ilk deneme budur.

**İstek** — `GET /api/v1/saglik` (anahtar gerekmez)

**Yanıt** — HTTP **200**

```json
{
  "hizmet": "servis-defteri",
  "ok": true,
  "surum": 1
}
```


### 4.2 Anahtarsız istek

Anahtar göndermeden istek: güvenlik açık.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "plaka": "35 ABC 123"
}
```

**Yanıt** — HTTP **401**

```json
{
  "hata": "Geçersiz API anahtarı.",
  "kod": "INVALID_API_KEY",
  "ok": false
}
```

Anahtarsız istek reddedilir. Bu yanıtı görüyorsanız kimlik doğrulama çalışıyor demektir.
### 4.3 Zorunlu alan eksik

Doğru anahtar, ama plaka yok: yalnızca doğrulama çalışıyor mu diye bakar.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "km": 1000
}
```

**Yanıt** — HTTP **422**

```json
{
  "hata": "plaka zorunlu.",
  "kod": "VALIDATION_ERROR",
  "ok": false
}
```

Anahtar kabul edildi; eksik alanı `hata` söyler.
### 4.4 En basit istek: sadece plaka + km

**Durum:** Usta `35 ABC 123` plakalı aracı 120000 km ile açmıştı. Muhasebe programı yalnızca plaka ve km gönderir.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "plaka": "35ABC123",
  "km": 120010
}
```

**Yanıt** — HTTP **200**

```json
{
  "arac_id": 1,
  "durum": "eslesti",
  "eslesti": true,
  "is_emri_id": 1,
  "ok": true,
  "tekrar": false
}
```

**Servis Defteri'nde:** İş emri bu istekle eşleştirilir. İşlem bilgisi gönderilmediği için "Yapılan işlem" **uydurulmaz**, değişmez. Yeni iş emri açılmaz.
### 4.5 Tam kayıt: işlem + durum + gidiş

**Durum:** Servis bitti, muhasebe programı faturayı kesip tüm bilgiyi gönderir.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "kayit_no": "K-10425",
  "plaka": "35 ABC 123",
  "km": 120010,
  "marka": "Renault",
  "model": "Clio",
  "yapilan_islem": [
    "Yağ değişimi",
    "Yağ filtresi"
  ],
  "durum": "Tamamlandı",
  "gidis_zamani": "2026-11-20T17:00:00+03:00",
  "not": "Fatura F-55"
}
```

**Yanıt** — HTTP **200**

```json
{
  "arac_id": 1,
  "durum": "eslesti",
  "eslesti": true,
  "is_emri_id": 1,
  "ok": true,
  "tekrar": false
}
```

**Servis Defteri'nde (gerçek sonuç):** iş emri **Tamamlandı** olur, gidiş zamanı 17:00 yazılır, "Yapılan işlem" **Yağ değişimi, Yağ filtresi** olur, araçta boş olan marka/model (**Renault Clio**) tamamlanır, not alanına **Fatura F-55** eklenir. "Ne yapılacak?" (Periyodik bakım) değişmez.
### 4.6 Aynı isteğin tekrarı (güvenli)

**Durum:** Ağ koptu, programınız aynı isteği aynı `kayit_no` ile yeniden gönderdi.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "kayit_no": "K-10425",
  "plaka": "35 ABC 123",
  "km": 120010,
  "marka": "Renault",
  "model": "Clio",
  "yapilan_islem": [
    "Yağ değişimi",
    "Yağ filtresi"
  ],
  "durum": "Tamamlandı",
  "gidis_zamani": "2026-11-20T17:00:00+03:00",
  "not": "Fatura F-55"
}
```

**Yanıt** — HTTP **200**

```json
{
  "durum": "eslesti",
  "is_emri_id": 1,
  "mesaj": "Bu kayit_no daha önce işlendi, tekrar işlem yapılmadı.",
  "ok": true,
  "tekrar": true
}
```

**Servis Defteri'nde:** hiçbir şey değişmez, çift kayıt oluşmaz. `tekrar:true` görürseniz başarılı sayın.
### 4.7 Aynı kayıt_no, farklı içerik (çakışma)

**Durum:** `K-10425` daha önce başka içerikle işlenmişti; şimdi aynı numarayla farklı işlem geldi.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "kayit_no": "K-10425",
  "plaka": "35 ABC 123",
  "km": 120010,
  "yapilan_islem": [
    "Fren balatası"
  ],
  "durum": "Tamamlandı"
}
```

**Yanıt** — HTTP **409**

```json
{
  "durum": "eslesti",
  "hata": "Bu kayit_no daha önce FARKLI içerikle işlendi; kayıt değiştirilmedi. Düzeltme için yeni bir kayit_no kullanın veya Servis Defteri'nden elle düzenleyin.",
  "is_emri_id": 1,
  "kod": "IDEMPOTENCY_CONFLICT",
  "ok": false
}
```

**Servis Defteri'nde:** kayıt **değiştirilmez**. Düzeltme için yeni bir `kayit_no` kullanın ya da ustanın düzenlemesini isteyin. Bu yanıtta otomatik tekrar denemeyin.
### 4.8 Plaka kayıtlı değil (usta kararına)

**Durum:** Servis Defteri'nde hiç açılmamış bir plaka için kayıt geldi.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "kayit_no": "K-10500",
  "plaka": "06 XYZ 789",
  "km": 50000,
  "yapilan_islem": [
    "Triger seti"
  ],
  "durum": "Tamamlandı"
}
```

**Yanıt** — HTTP **202**

```json
{
  "durum": "beklemede",
  "eslesti": false,
  "neden": "Bu plaka Servis Defteri'nde kayıtlı değil.",
  "ok": true,
  "tekrar": false
}
```

**Servis Defteri'nde:** kayıt **kaybolmaz**; ustanın **🔗 Dış sistem → Karar bekleyen** listesine düşer, nedeni yazar. Siz yeniden göndermezsiniz.
### 4.9 Km uyuşmuyor

**Durum:** Usta aracı 80000 km ile açmıştı; gelen km 95000.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "kayit_no": "K-10501",
  "plaka": "34 DEF 456",
  "km": 95000,
  "yapilan_islem": [
    "Balata"
  ],
  "durum": "Tamamlandı"
}
```

**Yanıt** — HTTP **202**

```json
{
  "durum": "beklemede",
  "eslesti": false,
  "neden": "Km uyuşmuyor (Servis Defteri: 80000, gelen: 95000).",
  "ok": true,
  "tekrar": false
}
```

**Servis Defteri'nde:** güvenle eşleşemediği için yine **Karar bekleyen**'e düşer; usta doğru iş emrine bağlayabilir.
### 4.10 Geçersiz alan değeri

**Durum:** `durum` alanına tanımsız bir değer gönderildi.

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "plaka": "34 DEF 456",
  "durum": "Bitti"
}
```

**Yanıt** — HTTP **422**

```json
{
  "hata": "durum geçersiz. Geçerli değerler: Beklemede, Devam Ediyor, Tamamlandı",
  "kod": "VALIDATION_ERROR",
  "ok": false
}
```

Geçerli değerleri yanıt söyler: `Beklemede`, `Devam Ediyor`, `Tamamlandı`. Kayıt **Reddedilen** sekmesinde de görünür.


## 5. Davranışı değiştiren ayarlar (`.env`)

| Ayar | Varsayılan | Etkisi |
|---|---|---|
| `ENTEGRASYON_API_ANAHTARI` | kurulumda üretilir | Boşsa API kapalıdır (404). Sızarsa yenisini yazın; eski anahtar anında geçersiz olur. |
| `ENTEGRASYON_KM_TOLERANS` | `50` | Gelen km ile ustanın km'si en çok bu kadar farklı olabilir. |
| `ENTEGRASYON_GUN_ARALIGI` | `5` | Açık iş emri bundan eskiyse otomatik bağlanmaz (202). |
| `ENTEGRASYON_KAYIT_NO_ZORUNLU` | `0` | `1` ise `kayit_no` olmayan istek 422 ile reddedilir. |
| `ENTEGRASYON_HTTPS_ZORUNLU` | `1` | Üretimde `1` kalmalı. `0` yalnızca aynı bilgisayardaki denemeler içindir. |
| `ENTEGRASYON_YENI_KAYIT` | `0` | `1` ise **araç veya açık iş emri bulunamadığında** yeni iş emri açılır (etiket otomatik basılmaz). `0` iken bu istekler 202 ile ustanın kararına gider. |

Değişiklikten sonra uygulamayı yeniden başlatın.

## 6. 202 geldi: usta ne yapar?

202 hata **değildir**; kayıt güvenle saklanmıştır ve yeniden göndermeye gerek yoktur. Usta üst menüdeki **🔗 Dış sistem** düğmesine girer:

- **Karar bekleyen** sekmesi: her kartta gelen bilgi (plaka, km, müşteri, işlemler, durum, not, kayıt no) ve eşleşmenin neden yapılamadığı görünür. Üç seçenek vardır: **Bu iş emrine bağla** (listeden doğru iş emrini seçer), **➕ Yeni iş emri aç**, **Yoksay**. Hiçbir şey kendiliğinden tahmin edilmez.
- **Reddedilen** sekmesi: kabul edilmeyen istekler (ör. 422). Burada işlem yapılmaz; hata dış sistemde düzeltilip yeniden gönderilir. Telefon, adres ve e-posta gizlenir.

## 7. Hata yönetimi: hangi yanıtta ne yapılır?

| Yanıt | Anlamı | İstemci ne yapmalı |
|---|---|---|
| **200** | Eşleşti ve güncellendi (ya da aynı `kayit_no` zaten işlenmişti: `tekrar:true`) | Başarılı sayın, tekrar göndermeyin |
| **202** | Güvenle eşleşemedi, usta kararına alındı | Başarılı sayın, tekrar göndermeyin |
| **400** `HTTPS_REQUIRED` | Düz http ile gelindi | Adresi `https://` yapın |
| **401** `INVALID_API_KEY` | Anahtar yanlış/eksik | Anahtarı `.env`'den kontrol edin; otomatik tekrar denemeyin |
| **403** (gövde boş/JSON değil) | Uygulama değil, önündeki güvenlik duvarı (Cloudflare) engelledi | `User-Agent` ekleyin; sabit IP'niz varsa işletmeye bildirin |
| **404** | API kapalı (anahtar yok) ya da adres yanlış | `ENTEGRASYON_API_ANAHTARI` ve adres |
| **409** `IDEMPOTENCY_CONFLICT` | Aynı `kayit_no` daha önce **farklı içerikle** işlenmiş; kayıt değişmedi | Düzeltme için yeni `kayit_no` kullanın; otomatik tekrar denemeyin |
| **409** `CONFLICT` | Aynı kayıt şu an eş zamanlı işleniyor | Birkaç saniye sonra aynı isteği tekrarlayın |
| **422** `VALIDATION_ERROR` | Alan eksik/geçersiz (`hata` metni nedenini söyler) | Alanı düzeltin, sonra tekrar gönderin |
| **429** `RATE_LIMITED` | Art arda 10 hatalı anahtar | `Retry-After` kadar (5 dk) bekleyin |
| **500/502/503/504**, ağ hatası | Geçici sorun | Üstel bekleme ile **aynı isteği** (aynı `kayit_no`) tekrarlayın; güvenlidir |

Hangi olayda gönderilmeli? Her muhasebe hareketinde (ödeme, fatura satırı) değil, **servis/iş emri kaydı oluştuğunda tek olay** olarak. Aynı servis için birden çok belge oluşuyorsa her biri **farklı `kayit_no`** ile gönderilir. `Tamamlandı` gönderilen iş emri kapanır; sonraki kayıtlar usta kararına alınır.

## 8. Örnek kodlar

`docs/ornekler/` klasöründe aynı isteği gönderen hazır örnekler vardır. Hepsinde `User-Agent` başlığı, hata durumuna göre tekrar deneme ve `429`/`409` işleme bulunur. Dosyadaki `alanadiniz.com` ve `API_ANAHTARI` kendi değerlerinizle değiştirilir.

| Dosya | Dil | Nasıl çalışır | Bu rehber hazırlanırken denendi mi? |
|---|---|---|---|
| `ornek.sh` | curl (Linux/macOS) | `sh ornek.sh` | Evet, gerçek sunucuya karşı |
| `ornek.py` | Python 3 (ek paket yok) | `python3 ornek.py` | Evet |
| `ornek.js` | Node.js 18+ | `node ornek.js` | Evet |
| `ornek.php` | PHP 7.4+ (eklenti gerekmez) | `php ornek.php` | Evet |
| `ornek.go` | Go 1.18+ | `go run ornek.go` | Evet |
| `Ornek.java` | Java 11+ (yalnız JDK) | `java Ornek.java` | Evet |
| `ornek.ps1` | PowerShell 5.1+ | `powershell -File ornek.ps1` | **Hayır** (bu ortamda PowerShell yok) |
| `ornek.cs` | C# (.NET 6+) | `dotnet run` ile bir konsol projesine koyun | **Hayır** (bu ortamda .NET yok) |

Kısa örnek (curl, tek satır):

```bash
curl -sS -X POST https://alanadiniz.com/api/v1/is-emirleri \
  -H "Authorization: Bearer API_ANAHTARI" -H "Content-Type: application/json" \
  -H "User-Agent: MuhasebeYazilimi/1.0" \
  -d '{"plaka":"35 ABC 123","km":120010}'
```

Python'da hata sınıflarını ayıran asgari kullanım:

```python
kod, govde = bildir({"kayit_no": "K-10425", "plaka": "35 ABC 123", "km": 120010,
                     "yapilan_islem": ["Yağ değişimi"], "durum": "Tamamlandı"})
if kod in (200, 202):   print("tamam", govde)              # tekrar göndermeyin
elif kod == 0:          print("ulaşılamadı: kuyruğa alıp sonra deneyin")
else:                   print("düzeltmeden tekrar denemeyin:", kod, govde)
```

## 9. Sorun giderme

| Belirti | Olası neden | Çözüm |
|---|---|---|
| `curl .../saglik` bağlanmıyor | Alan adı/tünel kapalı, uygulama çalışmıyor | Linux: `./servis durum` · Windows: `SERVIS-DEFTERI.bat` menüsü; alan adı ayarını kontrol edin |
| `saglik` 404 | `ENTEGRASYON_API_ANAHTARI` boş | `.env`'e anahtar yazıp yeniden başlatın |
| Hep 401 | Anahtarda boşluk/satır sonu, eski anahtar | Anahtarı `.env`'den birebir kopyalayın; yeniden başlatmayı unutmayın |
| 403, gövde boş | Cloudflare/güvenlik duvarı | `User-Agent` ekleyin; Cloudflare → Security → Events'e bakın |
| Hep 202, "plaka kayıtlı değil" | Usta aracı Servis Defteri'nde henüz açmamış | Önce ustanın aracı kaydetmesi gerekir (ya da Bölüm 5'teki `ENTEGRASYON_YENI_KAYIT=1`) |
| 202, "Km uyuşmuyor" | Gelen km ustanın girdiğinden çok farklı | Doğru km gönderin ya da toleransı artırın |
| 202, açık iş emri yok | İş emri zaten Tamamlandı veya hiç açılmamış | Ustanın iş emrini açık tuttuğundan emin olun |
| 422 | Eksik/geçersiz alan | Yanıttaki `hata` metnini okuyun |
| Türkçe karakterler bozuk | İstek UTF-8 değil | `Content-Type: application/json; charset=utf-8`, gövdeyi UTF-8 gönderin |

Destek isterken şunları iletin: isteğin **zamanı**, `kayit_no`, aldığınız **yanıt** (HTTP kodu + gövde). Linux'ta `./servis rapor`, Windows'ta `SERVIS-DEFTERI.bat` → 9 tek dosyalık durum raporu üretir.

## 10. Canlıya almadan önce kontrol listesi

- [ ] `GET /saglik` dışarıdan `https://` ile 200 dönüyor
- [ ] Anahtarsız POST 401, plakasız POST 422 dönüyor
- [ ] Kayıtlı olmayan test plakası 202 dönüyor ve **🔗 Dış sistem → Karar bekleyen**'de görünüyor
- [ ] Usta test plakasıyla iş emri açınca, plaka + km (+ `yapilan_islem`, `durum`) gönderimi 200 dönüyor ve iş emri güncelleniyor
- [ ] Aynı `kayit_no` ile tekrar gönderim `tekrar:true` dönüyor, çift kayıt oluşmuyor
- [ ] İstemci 5xx/ağ hatasında aynı `kayit_no` ile tekrar deniyor; 401/422/409'da denemiyor
- [ ] Anahtar kodda/e-postada açık yazılı değil; yalnızca entegrasyonu kuracak kişide
- [ ] `ENTEGRASYON_HTTPS_ZORUNLU=1` (varsayılan) açık

## 11. İlgili dosyalar

| Dosya | İçerik |
|---|---|
| `ENTEGRASYON-API.md` | Tek sayfalık özet |
| `Servis-Defteri-Entegrasyon-API.pdf` | Tam teknik belge (alan tabloları, eşleştirme kuralları) |
| `openapi.yaml` | Makine-okunur tanım (OpenAPI 3.0): Postman/Insomnia/Swagger'a aktarılabilir |
| `ornekler/` | Çalışan örnek kodlar (yukarıdaki tablo) |
| `tools/disaridan_gonder.py` | Başka bir bilgisayardan **tek** gerçek kayıt gönderir (sorularla; anahtar ekranda görünmez) |
| `scripts/entegrasyon_deneme.py` | Kendi kendine test (demo kayıtlarla, `--temizle` ile siler) |
