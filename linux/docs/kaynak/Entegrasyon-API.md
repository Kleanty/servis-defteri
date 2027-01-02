<!-- Servis-Defteri-Entegrasyon-API.pdf bu dosyadan üretilir (pandoc -f gfm -> HTML -> Chromium PDF). Örnek kodlar docs/ornekler/ dosyalarından alınmıştır. -->

# Servis Defteri Entegrasyon API

**Sürüm 1.1** · Makine-makine (server-to-server) REST API · JSON · HTTPS · Temel adres: `https://alanadiniz.com/api/v1`

Bu belgedeki `alanadiniz.com`, Servis Defteri'ni işleten işletmenin alan adıyla değiştirilir. Adresi ve API anahtarını işletme size iletir.

## 1. Genel bakış

Servis Defteri'nde atölye çalışanı tarafından açılmış servis (iş emri) kaydı, harici bir sistemden (ör. muhasebe yazılımı) gelen bilgiyle eşleştirilir ve güncellenir. API varsayılan olarak yeni servis kaydı açmaz: gönderilen plakaya ait tek açık iş emrini bulur ve bilgiyi ona işler. Eşleşme güvenli değilse kayıt kalıcı olarak saklanır ve insan incelemesine (Karar bekleyen) alınır; hiçbir kayıt tahminle bağlanmaz. Otomatik tamamlama yoktur. (İşletme isterse `.env` içindeki `ENTEGRASYON_YENI_KAYIT=1` ayarıyla, araç ya da açık iş emri bulunamadığında yeni iş emri açılmasını etkinleştirebilir; varsayılan kapalıdır.)

**Akış**

1. Atölye çalışanı aracı Servis Defteri'nde plaka ve km ile kaydeder (iş emri açılır, etiket basılır).
2. Muhasebe yazılımı servisi işleyip kaydı oluşturunca tek bir `POST /is-emirleri` gönderir.
3. Servis Defteri kaydı plakadaki açık iş emriyle eşleştirir; "İşlemler", durum, marka/model ve eksik müşteri bilgilerini günceller. Etiket yeniden basılmaz, yeni iş emri açılmaz.
4. Muhasebe belgeyi düzeltirse aynı `kayit_no` ile yeniden gönderir; bağlı iş emri güncellenir. Düzeltmede yalnızca değişen alanları göndermek yeterlidir (bkz. Bölüm 5.1).

## 2. Kimlik doğrulama

Her istekte API anahtarı gönderilir (anahtar ayrı ve güvenli bir kanaldan iletilir; e-posta/mesajlaşma ile açık yazılmamalıdır):

`Authorization: Bearer <API_ANAHTARI>` (alternatif: `X-API-Key: <API_ANAHTARI>`)

Art arda 10 hatalı anahtar denemesinde ilgili IP için 5 dakika 429 döner (`Retry-After: 300`). Anahtar sızarsa yenisi üretilir; eski anahtar o anda geçersiz olur.

## 3. HTTPS ve istemci gereksinimleri

API yalnızca HTTPS (TLS 1.2 veya üzeri) ile kullanılır. Düz `http://` istekleri `400 HTTPS_REQUIRED` ile reddedilir. Yönlendirmeleri (301/302) POST olarak takip etmeyen istemciler için adresi doğrudan `https://` ile yapılandırın.

**Önemli — User-Agent başlığı:** Sunucunun önünde bir güvenlik duvarı (ör. Cloudflare) çalışıyor olabilir. User-Agent olmayan ya da kütüphane varsayılanını taşıyan istekler 403 ile engellenebilir (gövde boş ya da JSON değildir). İsteklerinize anlamlı bir kimlik ekleyin, örn. `User-Agent: MuhasebeYazilimi/1.0`. Sabit çıkış IP'niz varsa işletmeye bildirin.

## 4. Uç noktalar

| Yöntem | Yol | Açıklama |
|---|---|---|
| POST | `/is-emirleri` | Servis kaydı bildirimi (eşleştirme, güncelleme). `?dene=1` ile deneme modu: hiçbir şey yazılmaz |
| GET | `/kayitlar/{kayit_no}` | Bir kaydın durumu (anahtar gerekir; gövde döndürmez) |
| GET | `/durum` | Bekleyen kayıt sayısı, son kayıt zamanı (anahtar gerekir) |
| GET | `/saglik` | Sağlık kontrolü (anahtar gerekmez, veri döndürmez) |

## 5. POST /is-emirleri — istek alanları

Yalnızca `plaka` zorunludur; diğer alanların hepsi isteğe bağlıdır. İçerik türü `application/json` (UTF-8).

| Alan | Tür | Açıklama |
|---|---|---|
| `kayit_no` | string ≤64 | Karşı sistemdeki belge numarası. Yinelenme/düzeltme anahtarıdır. Önerilir. Gönderilmezse yalnızca birebir aynı içerikli istek tekrar sayılır. |
| `ziyaret_no` | string ≤64 | Karşı sistemdeki ziyaret/servis numarası. Aynı servisin birden çok belgesi aynı iş emrine bağlanır; daha önce eşleşmiş bir `ziyaret_no` ile aynı plakayla gelen belge, iş emri kapalı olsa bile aynı iş emrine gider. Farklı plaka → 202. |
| `plaka` | string | **Zorunlu.** `35 ABC 123` / `35ABC123`. Özel/yabancı plaka için `ozel_plaka: true`. |
| `km` | integer | Eşleştirmeyi güvenli kılar (varsayılan ±50 km). Kayıtlı giriş km'sinin yerine geçmez. |
| `marka`, `model` | string ≤40 | API'den ne geliyorsa araç onunla güncellenir; boş değer mevcut değeri silmez. Eski değer iş emri notuna "Araç bilgisi muhasebeden güncellendi (Marka: X → Y)" olarak yazılır. |
| `musteri_ad` | string ≤100 | Yalnızca isimsiz (İSİMSİZ) kayıtta güncellenir. |
| `telefon`, `eposta`, `adres` | string | Yalnızca boşsa tamamlanır. Geçersiz telefon/e-posta yok sayılır. |
| `yapilan_islem` | string \| string[] | Karşı sistem son karardır: mevcut "İşlemler"in yerine yazılır. Her istekte **tam listeyi** gönderin. Önceki metin (ustanın elle yazdığı dahil) kaybolmaz: iş emri düzenle sayfasındaki **İşlem metni geçmişi** bölümüne zaman, kaynak ve belge numarasıyla kaydedilir; aynı metin tekrar gelirse geçmişe satır eklenmez. Gönderilmezse alan değişmez. En çok 1000 karakter saklanır; fazlası kesilir ve yanıtta `uyari` döner. |
| `durum` | string | `Beklemede` \| `Devam Ediyor` \| `Tamamlandı`. Tamamlandı ise gidiş zamanı yazılır. Kapanmış iş emri API ile yeniden açılmaz. |
| `gelis_zamani`, `gidis_zamani` | ISO 8601 | Örn. `2026-10-22T14:30:00+03:00`; saat dilimsiz değer Türkiye saati sayılır. |
| `not` | string ≤1000 | İş emri notuna eklenir. 1000 karakterden uzunsa kesilir ve yanıtta `uyari` döner. |
| `belge_turu` | string ≤30 | `fatura`, `irsaliye` … Yalnızca bilgi. |
| `belge_durumu` | string | `aktif` \| `iptal` \| `iade`. Yalnızca bilgi; iş emrini kapatmaz/silmez. |
| `belge_tarihi` | ISO 8601 | Örn. `2026-11-20`. |
| `belge_surumu` | integer ≥0 | Kayıtlı sürümden düşükse istek uygulanmaz (`eski_surum:true`). Kısmi istekte kontrol isteğin kendi `belge_surumu` değeriyle yapılır; göndermezseniz kontrol yapılmaz ve kayıtlı sürüm korunur. |
| `kalemler` | dizi ≤100 | `[{"aciklama","miktar","birim","birim_fiyat","tutar"}]`. Yalnızca iş emri sayfasında gösterilir. Gönderilirse listenin tamamı yenisiyle değişir. |
| `belge_temizle` | boolean | `true` ise aynı `kayit_no`'nun kayıtlı **tüm belge alanları** (`ziyaret_no`, `belge_turu`, `belge_durumu`, `belge_tarihi`, `belge_surumu`, `kalemler`) silinir; aynı istekte gönderdiğiniz belge alanları yeni değer olarak yazılır. Belge sürüm kontrolü de sıfırlanır. |
| `dene` | boolean | `true` (ya da `?dene=1`): karar verilir, hiçbir şey yazılmaz. |

Uygulamada tek iş alanı vardır: "İşlemler" (iş emri açılırken de, düzenlerken de aynı alan; eski "geliş nedeni" alanı kalktı ve API onu ne okur ne yazar). Usta açılışta buraya bir şey yazdıysa ve API farklı bir `yapilan_islem` gönderirse API'dekisi geçerli olur; ustanın metni silinmez, "İşlem metni geçmişi"ne alınır. İş emri silinip geri getirilirse geçmişi de geri gelir.

### 5.1 Kısmi güncelleme: gönderilmeyen alanlar korunur

Aynı `kayit_no` ile yalnızca değişen alanları gönderebilirsiniz. **Gönderilmeyen (yok, `null` ya da boş) alanlar kayıtlı değerini korur**: belge alanları, `kalemler`, müşteri ve araç bilgisi. Gönderilen alan yenisiyle değişir.

Örnek: ilk istekte `belge_surumu: 3` ve `kalemler` gönderildi. Sonra yalnızca `{"kayit_no":"K-10425","plaka":"35 ABC 123","yapilan_islem":["Yağ değişimi"]}` gönderirseniz sürüm 3 ve kalemler kayıtta kalır, yalnızca "İşlemler" güncellenir.

Bir alanı bilinçli olarak silmek için: `"kalemler": []` yalnızca kalemleri, `"belge_temizle": true` tüm belge alanlarını siler. Boş metin ya da `null` silme **sayılmaz**. Aynı içerik kısmi biçimde yeniden gelirse "tekrar" sayılır (`tekrar:true`).

**En basit istek**

```http
POST /api/v1/is-emirleri
Authorization: Bearer <API_ANAHTARI>
User-Agent: MuhasebeYazilimi/1.0
Content-Type: application/json

{ "plaka": "35ABC123", "km": 120000 }
```

**Tam istek örneği**

```bash
curl -X POST https://alanadiniz.com/api/v1/is-emirleri \
  -H "Authorization: Bearer <API_ANAHTARI>" -H "Content-Type: application/json" \
  -H "User-Agent: MuhasebeYazilimi/1.0" \
  -d '{"kayit_no":"K-10425","ziyaret_no":"Z-900","plaka":"35 ABC 123","km":120010,
       "yapilan_islem":["Yağ değişimi","Yağ filtresi"],"durum":"Tamamlandı",
       "belge_turu":"fatura","belge_durumu":"aktif","belge_tarihi":"2026-11-20","belge_surumu":1,
       "kalemler":[{"aciklama":"Motor yağı 5W30","miktar":4,"birim":"lt","tutar":1400}]}'
```

## 6. Yanıtlar

Her yanıtta `correlation_id` ve `X-Request-Id` başlığı bulunur (isteğinizdeki `X-Request-Id` aynen döner). Hata yanıtlarında `retryable` alanı aynı isteğin tekrar denenip denenmeyeceğini söyler.

Metin alanı sınırı aşıldığı için kesildiyse, başarılı yanıta ayrıca `"uyari": "yapilan_islem alanı 1000 karakterden uzun olduğu için kesilerek kaydedildi."` ve `"kesilen_alanlar": ["yapilan_islem"]` eklenir. İstek yine kabul edilmiştir; bu alanlar yoksa kesme olmamıştır.

| HTTP | Anlamı | Örnek gövde |
|---|---|---|
| 200 | Mevcut iş emriyle eşleşti | `{"ok":true,"eslesti":true,"durum":"eslesti","is_emri_id":12}` |
| 200 | Aynı `kayit_no` düzeltilmiş içerikle geldi: bağlı iş emri güncellendi | `{"ok":true,"durum":"guncellendi","is_emri_id":12,"yeni_arac":false}` |
| 200 | Aynı `kayit_no` aynı içerikle (değişiklik yok) | `{"ok":true,"tekrar":true,"durum":"eslesti"}` |
| 200 | Gelen `belge_surumu` kayıtlıdan eski, uygulanmadı | `{"ok":true,"eski_surum":true,"guncellendi":false}` |
| 200 | Deneme modu (`?dene=1`) | `{"ok":true,"dene":true,"durum":"eslesti",…}` |
| 202 | Güvenle eşleşemedi (ya da düzeltme farklı plakayla geldi ya da bağlı iş emri silinmiş ya da kayıtlı içerik okunamıyor); kalıcı kaydedildi, insan incelemesine alındı. Yeniden göndermeye gerek yoktur. | `{"ok":true,"eslesti":false,"durum":"beklemede","neden":"…"}` |
| 400 | Düz http | `{"ok":false,"kod":"HTTPS_REQUIRED"}` |
| 401 | Geçersiz/eksik anahtar | `{"ok":false,"kod":"INVALID_API_KEY"}` |
| 403 | Uygulamadan değil, önündeki güvenlik duvarından (gövde JSON değil). User-Agent ekleyin. | — |
| 404 | Entegrasyon etkin değil; ya da `GET /kayitlar/…` için kayıt yok (`NOT_FOUND`) | — |
| 409 | `CONFLICT`: aynı kayıt şu an eş zamanlı işleniyor; birkaç saniye sonra aynı istek tekrarlanır (`retryable:true`). Farklı içerikle aynı `kayit_no` artık 409 değildir; güncellemedir. | `{"ok":false,"kod":"CONFLICT","retryable":true}` |
| 422 | Eksik/geçersiz alan | `{"ok":false,"kod":"VALIDATION_ERROR","hata":"…","retryable":false}` |
| 429 | Çok fazla hatalı anahtar | `{"ok":false,"kod":"RATE_LIMITED","retryable":true}` |
| 500 | Geçici sunucu hatası — aynı istek güvenle tekrar denenebilir | `{"ok":false,"kod":"SERVER_ERROR","retryable":true}` |

**Hata yönetimi önerisi**

| Durum | İstemci davranışı |
|---|---|
| 200, 202 | Başarılı sayın; tekrar göndermeyin |
| 500, 502, 503, 504, ağ hatası, 409 `CONFLICT` | Üstel bekleme ile aynı isteği (aynı `kayit_no`) tekrar deneyin |
| 429 | `Retry-After` süresi (sn) kadar bekleyin |
| 400, 401, 403, 422 | Otomatik tekrar denemeyin; önce nedeni düzeltin |

## 7. Eşleştirme kuralları

| Durum | Davranış |
|---|---|
| Plaka kayıtlı, tek açık iş emri, km uygun (veya km gelmedi), iş emri güncel (≤5 gün) | Mevcut iş emrine işlenir; yeni iş emri açılmaz |
| Aynı `kayit_no`, aynı içerik | Yinelenmez, `tekrar:true` |
| Aynı `kayit_no`, farklı içerik, aynı plaka | Bağlı iş emri güncellenir (200 `guncellendi`); gönderilmeyen alanlar korunur |
| Aynı `kayit_no`, farklı plaka | 202: düzeltme satırı olarak usta onayına düşer; mevcut iş emri değişmez |
| Aynı `kayit_no`, bağlı iş emri silinmiş | 202: otomatik taşıma yapılmaz, usta onayına düşer |
| Aynı `kayit_no`, kayıtlı içerik okunamıyor (bozuk) | "Tekrar" sayılmaz. Bekleyen kayıt yeni gönderimle yeniden yazılır (202); iş emrine bağlı kayıt için otomatik işlem yapılmaz, yeni gönderim usta onayına düşer (202) |
| Aynı `ziyaret_no`, aynı plaka | Önceki belgenin iş emrine bağlanır (kapalı olsa bile) |
| Aynı `ziyaret_no`, farklı plaka | 202 (usta onayı) |
| Plaka kayıtsız / açık iş emri yok / birden fazla açık / km uyuşmuyor / çok eski | 202 — Karar bekleyen listesi, manuel eşleştirme |
| `belge_surumu` kayıtlıdan düşük | Uygulanmaz (`eski_surum:true`) |

> **Tetikleme önerisi:** Bildirim her muhasebe hareketinde (ödeme, fatura satırı) değil, servis/iş emri kaydı oluştuğunda tek olay olarak gönderilmelidir. Aynı servis için birden fazla belge oluşuyorsa her biri farklı `kayit_no` ile, hepsi aynı `ziyaret_no` ile gönderilir. İş emri Tamamlandı ise, sonraki farklı plakalı ya da ziyaretsiz kayıtlar incelemeye alınır.

## 8. Güvenilirlik ve güvenlik

- **Idempotency ve düzeltme:** `kayit_no` ile tekrar gönderim güvenlidir; düzeltmeler eş zamanlı gelse bile tek iş emri güncellenir.
- **Kalıcılık:** Yanıt (200/202) dönmeden önce kayıt veritabanına yazılır.
- **Veri bütünlüğü:** Karşı sistemin veritabanına erişilmez; yalnızca gönderilen bilgi işlenir. Önceki "İşlemler" metni silinmez, geçmişe alınır.
- **İzlenebilirlik:** `correlation_id` / `X-Request-Id`.
- **Erişim:** HTTPS, API anahtarı, hatalı deneme sınırlaması; anahtar sızarsa yenisi üretilir.

## 9. Entegrasyon test planı

| # | Adım | Beklenen |
|---|---|---|
| 1 | `GET /saglik` | 200 — bağlantı ve TLS çalışıyor |
| 2 | Anahtarsız POST | 401 `INVALID_API_KEY` |
| 3 | Doğru anahtar, plakasız gövde | 422 `VALIDATION_ERROR` |
| 4 | Kayıtlı olmayan test plakası ile POST | 202 `beklemede` (Dış sistem sayfasında görünür) |
| 5 | Atölye test plakası ile iş emri açsın; plaka + km (+ `yapilan_islem`, `durum`) gönderin | 200 `eslesti:true`; iş emrinde işlem ve durum güncel |
| 6 | Aynı isteği aynı `kayit_no` ile tekrar gönderin | 200 `tekrar:true` |
| 7 | Aynı `kayit_no` ile `yapilan_islem` değiştirip gönderin | 200 `durum:"guncellendi"`, aynı `is_emri_id`; eski metin "İşlem metni geçmişi"nde |
| 8 | Aynı `kayit_no` ile farklı plaka gönderin | 202 `duzeltme:true`, iş emri değişmez |
| 9 | `?dene=1` ile herhangi bir istek | Yanıtta `dene:true`; Servis Defteri'nde hiçbir şey değişmez |
| 10 | `GET /kayitlar/<kayit_no>` ve `GET /durum` | 200, durum bilgisi |
| 11 | Önce `belge_surumu` ve `kalemler` ile gönderin; sonra aynı `kayit_no` ile yalnızca `yapilan_islem` | İkincisi 200 `guncellendi`; belge sürümü ve kalemler iş emrinde korunur |
| 12 | `"belge_temizle": true` ile aynı `kayit_no`'yu gönderin | Belge alanları ve kalemler silinir, "İşlemler" değişmez |

3. adımda 403 alırsanız bkz. Bölüm 3. Sorunda isteğin zamanını, `kayit_no` ve `correlation_id` değerlerini ve aldığınız yanıtı iletin. Sunucuda `./servis api-test` (Windows: SERVIS-DEFTERI.bat → 7) 26 senaryoluk kendi kendine testi çalıştırır.

## 10. Sürümleme ve destek

Bu belge v1.1'i tanımlar. Geriye uyumlu eklemeler (yeni isteğe bağlı alanlar, yeni sorgu uçları) sürüm değiştirmez. Makine-okunur tanım: `openapi.yaml` (OpenAPI 3.0). Destek için Servis Defteri'ni işleten işletmeyle iletişime geçin.

**Bu belgeye sonradan eklenenler (v1.1 içinde, geriye uyumlu):** kısmi güncelleme davranışı (Bölüm 5.1), `belge_temizle` alanı, "İşlem metni geçmişi", metin kesilince `uyari` / `kesilen_alanlar` yanıt alanları, bağlı iş emri silinmiş ya da kayıtlı içeriği bozuk kayıtların davranışı (Bölüm 7).

## 11. Örnek kodlar

Aşağıdaki örneklerde `API_ANAHTARI` yerine size iletilen anahtar yazılır. Örnekler aynı isteği gönderir; 200 / 202 başarılı sayılır. Hepsinde User-Agent başlığı bulunur. Aynı dosyalar `docs/ornekler/` klasöründedir.

### curl

```bash
#!/bin/sh
# curl ornegi
BASE="https://alanadiniz.com/api/v1"
KEY="API_ANAHTARI"
curl -sS -X POST "$BASE/is-emirleri" \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -H "User-Agent: MuhasebeYazilimi/1.0" \
  -d '{"kayit_no":"K-10425","plaka":"35 ABC 123","km":120010,"yapilan_islem":["Yağ değişimi","Yağ filtresi"],"durum":"Tamamlandı"}'
```

### Python 3

```python
# Python 3 ornegi (ek paket gerekmez)
import json, time, urllib.request, urllib.error

BASE = "https://alanadiniz.com/api/v1"
KEY = "API_ANAHTARI"

def bildir(kayit, deneme=3):
    istek = urllib.request.Request(BASE + "/is-emirleri", data=json.dumps(kayit).encode("utf-8"), method="POST",
                                   headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "MuhasebeYazilimi/1.0"})
    for n in range(deneme):
        try:
            with urllib.request.urlopen(istek, timeout=20) as r:
                return r.status, json.loads(r.read().decode())          # 200 eslesti/tekrar, 202 incelemeye alindi
        except urllib.error.HTTPError as e:
            govde = json.loads(e.read().decode() or "{}")
            if e.code == 429: time.sleep(int(e.headers.get("Retry-After", "300"))); continue
            if e.code >= 500 or (e.code == 409 and govde.get("kod") == "CONFLICT"): time.sleep(2 ** n); continue   # gecici: ayni kayit_no ile tekrar
            return e.code, govde                                           # 401/422/409 haric (CONFLICT hariç): duzeltmeden tekrar denemeyin
        except OSError: time.sleep(2 ** n)
    return 0, {"hata": "ulasilamadi"}

if __name__ == "__main__":
    print(bildir({"kayit_no": "K-10425", "plaka": "35 ABC 123", "km": 120010, "yapilan_islem": ["Yağ değişimi"], "durum": "Tamamlandı"}))
```

### Node.js (18+)

```javascript
// Node.js 18+ ornegi (fetch yerlesik)
const BASE = "https://alanadiniz.com/api/v1";
const KEY = "API_ANAHTARI";

async function bildir(kayit) {
  const r = await fetch(BASE + "/is-emirleri", {
    method: "POST",
    headers: { "Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "MuhasebeYazilimi/1.0" },
    body: JSON.stringify(kayit),
  });
  return { durum: r.status, govde: await r.json() };   // 200 eslesti/tekrar, 202 incelemeye alindi
}

bildir({ kayit_no: "K-10425", plaka: "35 ABC 123", km: 120010, yapilan_islem: ["Yağ değişimi"], durum: "Tamamlandı" })
  .then(console.log).catch(console.error);
```

### PHP

```php
<?php
// PHP 7.4+ ornegi (ek paket / curl eklentisi gerekmez)
$BASE = "https://alanadiniz.com/api/v1";
$KEY  = "API_ANAHTARI";

function bildir(array $kayit, int $deneme = 3): array {
    global $BASE, $KEY;
    $govde = json_encode($kayit, JSON_UNESCAPED_UNICODE);
    for ($n = 0; $n < $deneme; $n++) {
        $baglam = stream_context_create(['http' => [
            'method' => 'POST', 'timeout' => 20, 'ignore_errors' => true, 'content' => $govde,
            'header' => "Authorization: Bearer $KEY\r\nContent-Type: application/json\r\nUser-Agent: MuhasebeYazilimi/1.0\r\n",
        ]]);
        $yanit = @file_get_contents("$BASE/is-emirleri", false, $baglam);
        if ($yanit === false) { sleep(2 ** $n); continue; }                  // ag hatasi: tekrar dene
        preg_match('#HTTP/\S+ (\d+)#', $http_response_header[0], $m);
        $kod = (int)$m[1];
        $json = json_decode($yanit, true) ?? [];                              // 200 eslesti/tekrar, 202 incelemeye alindi
        if ($kod === 429) {                                                   // cok fazla hatali anahtar denemesi
            $bekle = 300;
            foreach ($http_response_header as $h) if (stripos($h, 'Retry-After:') === 0) $bekle = (int)trim(substr($h, 12));
            sleep($bekle); continue;
        }
        if ($kod >= 500 || ($kod === 409 && ($json['kod'] ?? '') === 'CONFLICT')) { sleep(2 ** $n); continue; }   // gecici: ayni kayit_no ile tekrar
        return [$kod, $json];                                                 // 401/422/409 haric (CONFLICT hariç): duzeltmeden tekrar denemeyin
    }
    return [0, ['hata' => 'ulasilamadi']];
}

[$kod, $govde] = bildir(["kayit_no" => "K-10425", "plaka" => "35 ABC 123", "km" => 120010,
                         "yapilan_islem" => ["Yağ değişimi", "Yağ filtresi"], "durum" => "Tamamlandı"]);
echo $kod, " ", json_encode($govde, JSON_UNESCAPED_UNICODE), "\n";
```

### Go

```go
// Go 1.18+ ornegi (yalnizca standart kutuphane): go run ornek.go
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"time"
)

const base = "https://alanadiniz.com/api/v1"
const key = "API_ANAHTARI"

func bildir(kayit map[string]any, deneme int) (int, map[string]any) {
	govde, _ := json.Marshal(kayit)
	istemci := &http.Client{Timeout: 20 * time.Second}
	for n := 0; n < deneme; n++ {
		istek, _ := http.NewRequest("POST", base+"/is-emirleri", bytes.NewReader(govde))
		istek.Header.Set("Authorization", "Bearer "+key)
		istek.Header.Set("Content-Type", "application/json")
		istek.Header.Set("User-Agent", "MuhasebeYazilimi/1.0")
		yanit, err := istemci.Do(istek)
		if err != nil { // ag hatasi: tekrar dene
			time.Sleep(time.Duration(1<<n) * time.Second)
			continue
		}
		ham, _ := io.ReadAll(yanit.Body)
		yanit.Body.Close()
		var j map[string]any
		_ = json.Unmarshal(ham, &j)
		if yanit.StatusCode == 429 { // Retry-After kadar bekle
			bekle, _ := strconv.Atoi(yanit.Header.Get("Retry-After"))
			if bekle == 0 { bekle = 300 }
			time.Sleep(time.Duration(bekle) * time.Second)
			continue
		}
		if yanit.StatusCode >= 500 || (yanit.StatusCode == 409 && j["kod"] == "CONFLICT") { // gecici: ayni kayit_no ile tekrar
			time.Sleep(time.Duration(1<<n) * time.Second)
			continue
		}
		return yanit.StatusCode, j // 200 eslesti/tekrar, 202 incelemeye alindi; 401/422/409 haric (CONFLICT hariç): duzeltmeden tekrar denemeyin
	}
	return 0, map[string]any{"hata": "ulasilamadi"}
}

func main() {
	kod, govde := bildir(map[string]any{
		"kayit_no": "K-10425", "plaka": "35 ABC 123", "km": 120010,
		"yapilan_islem": []string{"Yağ değişimi", "Yağ filtresi"}, "durum": "Tamamlandı",
	}, 3)
	fmt.Println(kod, govde)
}
```

### Java

```java
// Java 11+ ornegi (yalnizca JDK): java Ornek.java
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

public class Ornek {
    static final String BASE = "https://alanadiniz.com/api/v1";
    static final String KEY = "API_ANAHTARI";

    public static void main(String[] args) throws Exception {
        String json = "{\"kayit_no\":\"K-10425\",\"plaka\":\"35 ABC 123\",\"km\":120010,"
                + "\"yapilan_islem\":[\"Yağ değişimi\",\"Yağ filtresi\"],\"durum\":\"Tamamlandı\"}";
        HttpClient istemci = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(20)).build();
        for (int n = 0; n < 3; n++) {
            HttpRequest istek = HttpRequest.newBuilder(URI.create(BASE + "/is-emirleri"))
                    .timeout(Duration.ofSeconds(20))
                    .header("Authorization", "Bearer " + KEY)
                    .header("Content-Type", "application/json; charset=utf-8")
                    .header("User-Agent", "MuhasebeYazilimi/1.0")           // bos/varsayilan kimlik guvenlik duvarinca engellenebilir
                    .POST(HttpRequest.BodyPublishers.ofString(json)).build();
            try {
                HttpResponse<String> yanit = istemci.send(istek, HttpResponse.BodyHandlers.ofString());
                int kod = yanit.statusCode();
                if (kod == 429) { Thread.sleep(1000L * yanit.headers().firstValue("Retry-After").map(Integer::parseInt).orElse(300)); continue; }
                if (kod >= 500 || (kod == 409 && yanit.body().contains("\"CONFLICT\""))) { Thread.sleep(1000L << n); continue; }   // gecici: ayni kayit_no ile tekrar
                System.out.println(kod + " " + yanit.body());                // 200 eslesti/tekrar, 202 incelemeye alindi
                return;                                                      // 401/422/409 haric (CONFLICT hariç): duzeltmeden tekrar denemeyin
            } catch (java.io.IOException e) { Thread.sleep(1000L << n); }     // ag hatasi: tekrar dene
        }
        System.out.println("ulasilamadi");
    }
}
```

### PowerShell

```powershell
# PowerShell 5.1+ ornegi
$Base = "https://alanadiniz.com/api/v1"
$Key  = "API_ANAHTARI"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12   # eski sistemlerde TLS 1.2 gerekir

$kayit = @{ kayit_no = "K-10425"; plaka = "35 ABC 123"; km = 120010; yapilan_islem = @("Yağ değişimi", "Yağ filtresi"); durum = "Tamamlandı" }
$govde = [Text.Encoding]::UTF8.GetBytes(($kayit | ConvertTo-Json -Compress))
try {
    $yanit = Invoke-RestMethod -Method Post -Uri "$Base/is-emirleri" -ContentType "application/json; charset=utf-8" `
             -Headers @{ Authorization = "Bearer $Key"; "User-Agent" = "MuhasebeYazilimi/1.0" } -Body $govde
    $yanit | ConvertTo-Json            # eslesti=true -> 200, durum=beklemede -> 202
} catch {
    $kod = [int]$_.Exception.Response.StatusCode
    "HTTP $kod : " + $_.ErrorDetails.Message   # 401/422 duzeltmeden tekrar denenmez; 5xx tekrar denenir
}
```

### C# (.NET)

```csharp
// C# (.NET 6+ / .NET Framework 4.7.2+) ornegi
using System;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Threading.Tasks;

class Program
{
    const string Base = "https://alanadiniz.com/api/v1";
    const string Key = "API_ANAHTARI";

    static async Task Main()
    {
        using var http = new HttpClient();
        http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", Key);
        http.DefaultRequestHeaders.UserAgent.ParseAdd("MuhasebeYazilimi/1.0");   // User-Agent gonderin; bos/varsayilan kimlikler guvenlik duvarinca engellenebilir
        var json = "{\"kayit_no\":\"K-10425\",\"plaka\":\"35 ABC 123\",\"km\":120010,\"yapilan_islem\":[\"Yağ değişimi\"],\"durum\":\"Tamamlandı\"}";
        var yanit = await http.PostAsync(Base + "/is-emirleri", new StringContent(json, Encoding.UTF8, "application/json"));
        Console.WriteLine((int)yanit.StatusCode + " " + await yanit.Content.ReadAsStringAsync());
        // 200 eslesti/tekrar, 202 incelemeye alindi -> basarili sayin. 5xx ve 429 (Retry-After) tekrar denenir.
    }
}
```
