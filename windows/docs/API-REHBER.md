# Servis Defteri API Rehberi

**Dış sistem (muhasebe, fatura, ERP programı) ile Servis Defteri'ni bağlama kılavuzu.** Bu rehber "ne işe yarar, nasıl kurulur, hangi istek ne yapar, sorun olursa ne yapılır" sorularını adım adım yanıtlar. Alan alan teknik tanım için `Servis-Defteri-Entegrasyon-API.pdf` ve `openapi.yaml` dosyalarına bakın. Bu rehberdeki tüm istek ve yanıtlar gerçek bir Servis Defteri üzerinde çalıştırılarak alınmıştır.

## 1. Bu API ne işe yarar?

Usta aracı Servis Defteri'nde açar (plaka + km; iş emri ve etiket oluşur). Muhasebe programı servisi işleyip kaydı oluşturunca **tek bir istek** gönderir. Servis Defteri bu isteği ustanın açtığı iş emriyle eşleştirir ve işi **ustanın yeniden yazmasına gerek kalmadan** günceller:

- **"İşlemler"** alanı karşı sistemin gönderdiğiyle dolar.
- **Durum** (Beklemede / Devam Ediyor / Tamamlandı) güncellenir; Tamamlandı ise gidiş zamanı yazılır.
- Müşteri/araç bilgilerinden **boş olanlar** tamamlanır (dolu olan ezilmez).

![Akış](api-rehber-akis.png)

Üç kural vardır:

1. **Tahmin yok.** Plaka, km ve açık iş emri tam uyuşmuyorsa kayıt bağlanmaz; ustanın kararına bırakılır (202).
2. **Yinelenme yok, düzeltme var.** Aynı `kayit_no` aynı içerikle gelirse işlem tekrarlanmaz; içerik değişmişse (muhasebe belgeyi düzeltti) bağlı iş emri **güncellenir**. Plaka değiştiyse karar ustaya bırakılır.
3. **Yeni iş emri açılmaz** (varsayılan). İstenirse tek bir ayarla değişir (bkz. Bölüm 5).

## 2. 10 dakikada başlayın

| Adım | Ne yapılır | Nerede |
|---|---|---|
| 1 | **API anahtarını bulun.** Kurulum sırasında otomatik üretilir: `.env` dosyasında `ENTEGRASYON_API_ANAHTARI=...` satırı. Boşsa API kapalıdır (404). Yenisi için: `python -c "import secrets;print(secrets.token_urlsafe(32))"` | Linux: `.env` (kurulum klasörü) · Windows: `C:\ServisDefteri\.env` |
| 2 | **Alan adı ve HTTPS.** Dış sistem sunucuya internetten HTTPS ile erişir (ör. `https://alanadiniz.com/api/v1`). Düz `http://` reddedilir (400 `HTTPS_REQUIRED`). | Kurulumdaki alan adı/Cloudflare adımı |
| 3 | **Ayarı değiştirdiyseniz yeniden başlatın.** | Linux: `./servis yeniden` · Windows: `SERVIS-DEFTERI.bat` → 3 |
| 4 | **Bağlantıyı deneyin** (anahtar gerekmez): `curl https://alanadiniz.com/api/v1/saglik` → `200` | herhangi bir bilgisayar |
| 5 | **Kendi kendine test:** demo kayıtlarla 26 senaryo, hata varsa nerede olduğunu söyler. | Linux: `./servis api-test` · Windows: `SERVIS-DEFTERI.bat` → 7 |
| 6 | **İlk gerçek istek:** Bölüm 4'teki "Basit eşleşme" örneğini kendi plakanızla gönderin. | |

> **Önemli:** Her isteğe anlamlı bir `User-Agent` ekleyin (ör. `MuhasebeYazilimi/1.0`). Sunucunun önünde Cloudflare gibi bir güvenlik duvarı varsa kimliksiz/varsayılan kimlikli istekler **403** ile engellenebilir.

## 3. Ne gönderirsem ne olur? (alan alan)

Yalnızca **`plaka`** zorunludur. `kayit_no` önerilir. Gerisi isteğe bağlıdır; ne kadar çok bilgi gönderirseniz eşleşme o kadar güvenli olur.

| Alan | Ne yapar | Servis Defteri'nde nerede görünür |
|---|---|---|
| `plaka` | Hangi araç/iş emri olduğunu belirler. `35 ABC 123` ve `35ABC123` aynıdır. Özel/yabancı plaka için `"ozel_plaka": true` ekleyin. | Araç, iş emri kartı |
| `km` | Eşleşmeyi **güvenli** yapar: ustanın girdiği giriş km'sinden en çok ±50 (ayarlanabilir) farklıysa eşleşmez. Kayıtlı km'nin yerine geçmez. | Karar bekleyen listesinde "Km uyuşmuyor" nedeni |
| `kayit_no` | Karşı sistemdeki belge/kayıt numarası. **Yinelenmeyi önler.** Önerilir; her servis için farklı olmalıdır. | Karar bekleyen/Reddedilen listesinde "Kayıt no" |
| `yapilan_islem` | Metin veya liste (`["Yağ değişimi","Yağ filtresi"]`). Mevcut "İşlemler"in **yerine** yazılır; önceki metin (ustanın yazdığı dahil) kaybolmaz: iş emri düzenle sayfasındaki **İşlem metni geçmişi** bölümüne zaman, kaynak ve belge numarasıyla kaydedilir; aynı metin tekrar gelirse geçmişe satır eklenmez. Gönderilmezse işlem alanı değişmez. En çok **1000 karakter** saklanır; fazlası kesilir ve yanıtta `uyari` + `kesilen_alanlar` döner (istek yine kabul edilir). | İş emri düzenle → **İşlemler** |
| `durum` | `Beklemede` \| `Devam Ediyor` \| `Tamamlandı`. Tamamlandı → iş emri kapanır. Gönderilmezse durum değişmez. Kapanmış iş emri API ile yeniden açılmaz (usta açar). | İş emri kartındaki durum |
| `gelis_zamani`, `gidis_zamani` | ISO 8601 (`2026-11-20T17:00:00+03:00`). Saat dilimsiz değer Türkiye saati sayılır. `gidis_zamani` yalnızca durum Tamamlandı iken gidiş zamanı olur. | Kartta Geliş / Teslim |
| `marka`, `model` | API'den ne geliyorsa araç **onunla güncellenir** (boş gelen mevcut değeri silmez). Eski değer iş emri notuna "Araç bilgisi muhasebeden güncellendi (Marka: X → Y)" olarak yazılır. | Araç sayfası |
| `musteri_ad`, `telefon`, `eposta`, `adres` | Yalnızca boşsa tamamlanır. İsim yalnızca "İSİMSİZ" kayıtta güncellenir. Geçersiz telefon/e-posta yok sayılır. | Araç sayfası, müşteri |
| `not` | İş emri notuna **eklenir**. En çok 1000 karakter; fazlası kesilir ve yanıtta `uyari` döner. | İş emri notu |
| `ziyaret_no` | Karşı sistemdeki **ziyaret/servis numarası**. Bir servise ait birden çok belge (irsaliye, fatura…) aynı iş emrine bağlanır; aynı `ziyaret_no` daha önce eşleşmişse, iş emri kapanmış olsa bile aynı plakayla gelen belge aynı iş emrine gider. Farklı plaka → 202 (onay). | Belgeler bölümü |
| `belge_turu` | Serbest kısa metin (`fatura`, `irsaliye`, `servis_fisi`…). Yalnızca bilgi. | İş emri düzenle → Muhasebe belgeleri |
| `belge_durumu` | `aktif` \| `iptal` \| `iade`. Yalnızca bilgi (iş emrini kapatmaz/silmez). | Belge satırında rozet |
| `belge_tarihi` | ISO 8601 (`2026-11-20`). | Belge satırı |
| `belge_surumu` | 0 veya büyük tam sayı. Kayıtlı sürümden düşükse istek uygulanmaz (Bölüm 4.7.2). | |
| `kalemler` | En çok 100 satır: `[{"aciklama","miktar","birim","birim_fiyat","tutar"}]`. Yalnızca ekranda gösterilir; hesaplamaya girmez. Aynı `kayit_no` ile yeniden gönderilirse liste bütünüyle yenisiyle değişir; `[]` gönderirseniz yalnızca kalemler silinir. | Belge satırının altında |
| `belge_temizle` | `true` ise aynı `kayit_no`nun kayıtlı **tüm belge alanları** (`ziyaret_no`, `belge_turu`, `belge_durumu`, `belge_tarihi`, `belge_surumu`, `kalemler`) silinir; aynı istekte gönderdiğiniz belge alanları yeni değer olarak yazılır. Belge sürüm kontrolü de sıfırlanır. | |
| `?dene=1` | Deneme modu: hiçbir şey yazılmaz (Bölüm 4.11). | |

**Not:** Uygulamada tek iş alanı vardır: "İşlemler" (iş emri açılırken de, düzenlerken de aynı alan; eski "Ne yapılacak?" / geliş nedeni alanı kaldırıldı). Usta açılışta buraya bir şey yazdıysa ve API farklı bir `yapilan_islem` gönderirse API'dekisi geçerli olur, ustanın yazdığı metin silinir (nota da yazılmaz). Eski kayıtlardaki geliş nedeni silinmez.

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

**Servis Defteri'nde:** İş emri bu istekle eşleştirilir. İşlem bilgisi gönderilmediği için "İşlemler" **uydurulmaz**, değişmez. Yeni iş emri açılmaz.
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

**Servis Defteri'nde (gerçek sonuç):** iş emri **Tamamlandı** olur, gidiş zamanı 17:00 yazılır, "İşlemler" **Yağ değişimi, Yağ filtresi** olur, araçta boş olan marka/model (**Renault Clio**) tamamlanır, not alanına **Fatura F-55** eklenir.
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
### 4.7 Aynı kayit_no, düzeltilmiş içerik (güncelleme)

**Durum:** Muhasebe belgeyi düzeltti; `K-10425` aynı numarayla bu kez iki işlem ve `durum: Tamamlandı` ile geldi. **Hata değildir**: belge daha önce bağlandığı iş emrini günceller (409 dönmez).

**İstek** — `POST /api/v1/is-emirleri`

```json
{
  "kayit_no": "K-10425",
  "ziyaret_no": "Z-900",
  "plaka": "35 ABC 123",
  "km": 120010,
  "yapilan_islem": ["Yağ değişimi", "Yağ filtresi"],
  "durum": "Tamamlandı",
  "belge_turu": "fatura",
  "belge_durumu": "aktif",
  "belge_tarihi": "2026-11-20",
  "belge_surumu": 2
}
```

**Yanıt** — HTTP **200**

```json
{
  "arac_id": 1,
  "durum": "guncellendi",
  "eslesti": true,
  "etiket": "gerekmez",
  "is_emri_id": 1,
  "ok": true,
  "tekrar": false,
  "yeni_arac": false
}
```

**Servis Defteri'nde:** aynı iş emri güncellenir; yeni iş emri açılmaz. "İşlemler" tam listeyle değişir, bu yüzden **her istekte işlemlerin tam listesini** gönderin (yalnızca yeni eklenen satırı göndermeyin). Önceki metin (ustanın elle yazdığı dahil) iş emrinin "İşlemler" alanında tutulmaz ve nota da eklenmez; ama değişiklik geçmişinde (`islem_gecmisi` tablosu) zaman, kaynak ve belge numarasıyla saklanır ve iş emri düzenle sayfasındaki **İşlem metni geçmişi** bölümünde görünür. İş emri silinip geri getirilirse geçmişi de geri gelir. İş emri **Tamamlandı** ise ve gelen `durum` Tamamlandı değilse iş emri **yeniden açılmaz**; açmak ustanın kararıdır.

### 4.7.1 Aynı kayit_no, farklı plaka (usta onayı)

**Durum:** Aynı `K-10425` bu kez başka bir plakayla geldi. Yanlış araca yazmamak için kayıt değiştirilmez; düzeltme ayrı bir satır olarak onaya düşer.

**Yanıt** — HTTP **202**

```json
{
  "durum": "beklemede",
  "duzeltme": true,
  "eslesti": false,
  "neden": "Aynı kayit_no farklı plakayla düzeltilmiş (kayıtlı: 35 ABC 123, gelen: 06 XYZ 789). Yanlış araca yazmamak için onay bekliyor.",
  "ok": true,
  "tekrar": false
}
```

**Servis Defteri'nde:** 🔗 Dış sistem → Karar bekleyen listesinde görünür (kayıt no `K-10425~D…` olarak). Mevcut iş emri değişmez. Aynı düzeltmeyi tekrar göndermek ikinci satır açmaz.

### 4.7.1b Kısmi güncelleme: gönderilmeyen alanlar korunur

Aynı `kayit_no` ile yalnızca değişen alanları gönderebilirsiniz. **Gönderilmeyen (yok, `null` ya da boş) alanlar kayıtlı değerini korur**: belge alanları, `kalemler`, müşteri ve araç bilgisi. Gönderilen alan yenisiyle değişir. Örneğin ilk istekte `belge_surumu: 3` ve kalemler varsa, sonra yalnızca `{"kayit_no","plaka","yapilan_islem"}` gönderirseniz sürüm 3 ve kalemler yerinde kalır, sürüm kontrolü çalışmaya devam eder. İş emrine yazılan değerler yalnızca isteğin kendi alanlarından hesaplanır; gönderilmeyen alan iş emrinde bir şeyi değiştirmez.

Bir alanı bilinçli olarak silmek için: `"kalemler": []` yalnızca kalemleri, `"belge_temizle": true` tüm belge alanlarını siler. Boş metin ya da `null` silme **sayılmaz**.

### 4.7.2 Eski belge sürümü

`belge_surumu` gönderirseniz, kayıtlı sürümden **düşük** sürümlü bir istek uygulanmaz (ağ gecikmesiyle sıra karışsa bile eski belge yenisini ezmez):

```json
{
  "durum": "eslesti",
  "eski_surum": true,
  "guncellendi": false,
  "is_emri_id": 1,
  "mesaj": "Gelen belge sürümü (1) kayıtlı sürümden (2) eski; değişiklik uygulanmadı.",
  "ok": true,
  "tekrar": false
}
```

Bu yanıt başarılıdır; tekrar göndermeyin.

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

### 4.11 Deneme modu (hiçbir şey yazılmaz)

Canlı veriyi değiştirmeden isteğin ne yapacağını görmek için adrese `?dene=1` ekleyin (ya da gövdeye `"dene": true`). Aynı karar mantığı çalışır, ama **hiçbir kayıt/iş emri/hata günlüğü yazılmaz**; yanıtta `"dene": true` bulunur.

```json
{
  "arac_id": 1,
  "dene": true,
  "durum": "eslesti",
  "eslesti": true,
  "is_emri_id": 1,
  "ok": true,
  "tekrar": false
}
```

### 4.12 Kaydın durumunu sorma

`GET /api/v1/kayitlar/<kayit_no>` (anahtar gerekir). Gövde döndürmez, yalnızca durum bilgisi verir; yoksa `404 NOT_FOUND`.

```json
{
  "arac_id": 1,
  "bekleyen_duzeltme": 1,
  "belge_durumu": "aktif",
  "belge_surumu": 2,
  "belge_tarihi": "2026-11-20 00:00:00",
  "belge_turu": "fatura",
  "durum": "eslesti",
  "guncellendi_at": "2026-12-12 07:46:58",
  "is_emri_id": 1,
  "kayit_no": "K-10425",
  "ok": true,
  "olusturuldu_at": "2026-12-12 07:46:58",
  "yeni_arac": 0,
  "ziyaret_no": "Z-900"
}
```

`bekleyen_duzeltme`: bu belge için onay bekleyen düzeltme satırı sayısı.

### 4.13 Servis durumu

`GET /api/v1/durum` (anahtar gerekir): kaç kayıt onay bekliyor, son kayıt ne zaman geldi. İzleme için uygundur.

```json
{
  "bekleyen": 1,
  "hizmet": "servis-defteri",
  "ok": true,
  "son_kayit": "2026-12-12 07:46:58",
  "sunucu_zamani": "2026-12-12 07:46:58",
  "surum": 1
}
```

### 4.14 Her yanıttaki izleme alanları

Her yanıtta `correlation_id` ve `X-Request-Id` başlığı bulunur (isteğe kendi `X-Request-Id` değerinizi ekleyebilirsiniz; aynen döner). Destek isterken bunu iletin. Hata yanıtlarında ayrıca `retryable` vardır: `true` ise aynı isteği (aynı `kayit_no`) bekleyip tekrar deneyin, `false` ise düzeltmeden tekrar denemeyin.

```json
{
  "hata": "belge_durumu geçersiz. Geçerli değerler: aktif, iptal, iade.",
  "kod": "VALIDATION_ERROR",
  "ok": false,
  "retryable": false
}
```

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
| **200** | Eşleşti ve güncellendi; ya da aynı `kayit_no` düzeltme olarak işlendi (`durum:"guncellendi"`); ya da zaten işlenmişti (`tekrar:true`); ya da eski `belge_surumu` (`eski_surum:true`) | Başarılı sayın, tekrar göndermeyin |
| **202** | Güvenle eşleşemedi, usta kararına alındı | Başarılı sayın, tekrar göndermeyin |
| **400** `HTTPS_REQUIRED` | Düz http ile gelindi | Adresi `https://` yapın |
| **401** `INVALID_API_KEY` | Anahtar yanlış/eksik | Anahtarı `.env`'den kontrol edin; otomatik tekrar denemeyin |
| **403** (gövde boş/JSON değil) | Uygulama değil, önündeki güvenlik duvarı (Cloudflare) engelledi | `User-Agent` ekleyin; sabit IP'niz varsa işletmeye bildirin |
| **404** | API kapalı (anahtar yok) ya da adres yanlış | `ENTEGRASYON_API_ANAHTARI` ve adres |
| **409** `CONFLICT` | Aynı kayıt şu an eş zamanlı işleniyor (`retryable:true`) | Birkaç saniye sonra aynı isteği tekrarlayın. Farklı içerikle aynı `kayit_no` artık 409 değil, güncellemedir |
| **422** `VALIDATION_ERROR` | Alan eksik/geçersiz (`hata` metni nedenini söyler) | Alanı düzeltin, sonra tekrar gönderin |
| **429** `RATE_LIMITED` | Art arda 10 hatalı anahtar | `Retry-After` kadar (5 dk) bekleyin |
| **500/502/503/504**, ağ hatası | Geçici sorun | Üstel bekleme ile **aynı isteği** (aynı `kayit_no`) tekrarlayın; güvenlidir |

Hangi olayda gönderilmeli? Her muhasebe hareketinde (ödeme, fatura satırı) değil, **servis/iş emri kaydı oluştuğunda tek olay** olarak. Aynı servis için birden çok belge oluşuyorsa her biri **farklı `kayit_no`** ile, hepsi aynı **`ziyaret_no`** ile gönderilir. `Tamamlandı` gönderilen iş emri kapanır; sonraki kayıtlar usta kararına alınır.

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
| Düzeltme 202'ye düştü, "farklı plakayla düzeltilmiş" | Aynı `kayit_no` başka plakayla geldi | Ustanın Karar bekleyen listesinde onaylaması gerekir; plaka doğruysa yeni `kayit_no` kullanın |
| 202, "kayıtlı içeriği okunamıyor (bozuk)" | Sunucuda o `kayit_no`nun saklı içeriği bozulmuş; önceki durum doğrulanamadığı için değişiklik otomatik uygulanmadı | Usta Karar bekleyen listesinde görür. İçeriği doğru olan gönderimi aynı `kayit_no` ile yeniden göndermek bekleyen kayıtlarda kaydı onarır; eşleşmiş kayıtlarda yeni gönderim onaya düşer |
| Belge değişmedi, `eski_surum:true` | `belge_surumu` kayıtlıdan düşük | Beklenen davranış; güncel sürümü gönderin |
| Canlıyı bozmadan denemek istiyorum | | Adrese `?dene=1` ekleyin |
| Türkçe karakterler bozuk | İstek UTF-8 değil | `Content-Type: application/json; charset=utf-8`, gövdeyi UTF-8 gönderin |

Destek isterken şunları iletin: isteğin **zamanı**, `kayit_no`, aldığınız **yanıt** (HTTP kodu + gövde). Linux'ta `./servis rapor`, Windows'ta `SERVIS-DEFTERI.bat` → 9 tek dosyalık durum raporu üretir.

## 10. Canlıya almadan önce kontrol listesi

- [ ] `GET /saglik` dışarıdan `https://` ile 200 dönüyor
- [ ] Anahtarsız POST 401, plakasız POST 422 dönüyor
- [ ] Kayıtlı olmayan test plakası 202 dönüyor ve **🔗 Dış sistem → Karar bekleyen**'de görünüyor
- [ ] Usta test plakasıyla iş emri açınca, plaka + km (+ `yapilan_islem`, `durum`) gönderimi 200 dönüyor ve iş emri güncelleniyor
- [ ] Aynı `kayit_no` ile tekrar gönderim `tekrar:true` dönüyor, çift kayıt oluşmuyor
- [ ] İstemci 5xx/ağ hatasında aynı `kayit_no` ile tekrar deniyor; 401/422'de denemiyor (`retryable:false`); 409 `CONFLICT` ve 5xx'te `retryable:true` ise deniyor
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
