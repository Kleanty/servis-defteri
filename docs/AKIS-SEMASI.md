# Ekran akışı ve düğme haritası

Hangi düğmeye basınca nereye gidildiğini gösterir. Sarı çerçeveli kutular son düzenlemede değişen/eklenen ekranlardır; kırmızı kutu müşterinin QR okutunca gördüğü sayfadır.

![Akış şeması](akis-semasi.png)

```mermaid
flowchart TD
  classDef sayfa fill:#e8f5ee,stroke:#1f8f5f,color:#141615
  classDef yeni fill:#fff3bf,stroke:#d9a400,stroke-width:3px,color:#141615
  classDef islem fill:#eef2f7,stroke:#64748b,color:#141615
  classDef pub fill:#fde8e8,stroke:#d62828,color:#141615

  MENU["Alt menü (telefon) / üst menü (bilgisayar)<br/>Panel · İş Emirleri · ➕ Yeni · Araçlar · Müşteriler"]:::islem
  PANEL["PANEL /panel<br/>arama · ➕ Yeni · Açık · Bugün teslim · Bugün gelen<br/>⚠️ N gündür (yalnız Devam Ediyor)"]:::sayfa
  LISTE["İŞ EMİRLERİ /is-emirleri<br/>Açık(Hepsi · Devam · Beklemede) · Teslim(Bugün · Son 100) · Hepsi · arama<br/>kart: İşe Başla/Teslim Et · 📞 · 💬 · Düzenle"]:::sayfa
  YENI["➕ YENİ İŞ EMRİ /yeni<br/>plaka → km → işlem çipleri → not · hasar<br/>(?plaka= ile plaka+müşteri otomatik dolar)"]:::yeni
  ARAMA["ARAMA /ara<br/>araç + müşteri sonuçları"]:::sayfa
  ARACLAR["ARAÇLAR /araclar<br/>plaka/müşteri araması · ➕ Yeni araç kaydet"]:::sayfa
  ARAC["ARAÇ SAYFASI /araclar/id<br/>➕ Yeni İş Emri · 📞 · 💬 · Etiket · QR Kartı · Müşteri<br/>servis geçmişi · altta Aracı düzenle"]:::yeni
  ARACDUZ["ARAÇ DÜZENLE<br/>(Sil burada)"]:::sayfa
  MUS["MÜŞTERİLER /musteriler<br/>arama · ➕ Yeni müşteri"]:::sayfa
  MUSDETAY["MÜŞTERİNİN ARAÇLARI<br/>/araclar?musteri=id (birden fazla araç)"]:::sayfa
  MUSDUZ["MÜŞTERİ DÜZENLE<br/>(Sil burada; aracı varsa silinmez)"]:::sayfa
  DUZ["İŞ EMRİ DÜZENLE<br/>üstte araç + müşteri + 📞💬 · durum 3 düğme<br/>Yapılan işlem (API için) · altta Kaydet · Vazgeç · Sil"]:::yeni
  ETIKET["ETİKET / QR /arac/id/qr<br/>fiziksel etiket yazdır"]:::sayfa
  QRC["QR ÇIKAR /qr-cikar<br/>Web sitesi · Instagram · eklenen linkler: ad + [Önizle] + [Sil]<br/>Önizle → önizleme + adet + Yazıcıdan Çıkart · altta Link ekle"]:::sayfa
  QR["QR SERVİS KARTI /arac/token<br/>MÜŞTERİ okutunca: araç + geçmiş + usta ile iletişim/WhatsApp<br/>usta girişliyse: Ara · Haber Et · Yeni İş Emri Aç"]:::pub

  MENU --> PANEL & LISTE & YENI & ARACLAR & MUS
  MENU -->|"üst menü: QR ikonu"| QRC
  PANEL -->|"➕"| YENI
  PANEL -->|"Açık · ⚠️ N gündür · Bugün teslim"| LISTE
  PANEL -->|"Bugün gelen satırı"| ARAC
  PANEL -->|"arama"| ARAMA
  ARAMA --> ARAC
  ARAMA -->|"plaka yoksa Yeni İş Emri"| YENI
  ARACLAR -->|"araç seç"| ARAC
  ARACLAR -->|"kart: 📋 İş Emri Aç"| YENI
  MUS -->|"müşteri seç"| MUSDETAY
  MUS -->|"Düzenle"| MUSDUZ
  MUSDETAY --> ARAC
  YENI -->|"Kaydet: kayıtlı araç"| LISTE
  YENI -->|"Kaydet: YENİ araç"| ETIKET
  YENI -->|"Vazgeç / Geri = geldiği ekran"| MENU
  ETIKET -->|"işe devam"| LISTE
  LISTE -->|"plaka / müşteri"| ARAC
  LISTE -->|"Düzenle"| DUZ
  LISTE -->|"İşe Başla · Teslim Et"| LISTE
  ARAC -->|"Yeni İş Emri (plaka dolu)"| YENI
  ARAC -->|"geçmiş kaydı"| DUZ
  ARAC -->|"Etiket"| ETIKET
  ARAC -->|"QR Kartı"| QR
  ARAC -->|"Müşteri"| MUSDUZ
  ARAC -->|"Aracı düzenle"| ARACDUZ
  ARACDUZ -->|"Kaydet / Vazgeç"| ARAC
  DUZ -->|"araç başlığı"| ARAC
  DUZ -->|"Kaydet / Vazgeç = geldiği ekran"| LISTE
  QR -->|"usta: Yeni İş Emri Aç"| YENI
  QR -->|"usta: kayıt düzenle"| DUZ
```

## Kaydet / Vazgeç davranışı

| İşlem | Davranış |
|---|---|
| Araç sayfasından / araç kartından yeni iş emri | Plaka ve müşteri bilgileri dolu gelir (`/yeni?plaka=…`); imleç KM alanına gider |
| Panelden, listeden, alt menüden yeni iş emri | Form boş açılır |
| Yeni iş emri **Kaydet** | Kayıtlı araçsa iş emri listesine; yeni araçsa etiket/QR ekranına |
| Yeni iş emri **Vazgeç / Geri** | Geldiği ekrana döner (araç sayfası, panel, liste…) |
| İş emri düzenle **Kaydet / Vazgeç** | Geldiği ekrana döner (araç sayfası, liste sekmesi, QR kartı); belirtilmediyse iş emri listesi |
| Araç düzenle **Kaydet / Vazgeç** | Araç sayfasına (ya da geldiği ekrana) |
| Araç sayfasında **Etiket** | Etiket / QR yazdırma ekranı |
| Araç sayfasında **QR Kartı** | Müşterinin QR okutunca gördüğü sayfa (`/arac/<token>`) |

Dönüş adresleri yalnızca uygulamanın bilinen iç sayfalarından kabul edilir (dışarıya yönlendirme yapılamaz).

## Silme
İş emri, araç ve müşteri silme düğmeleri ilgili **düzenle** sayfasının en altındadır (kartlarda ve listelerde yoktur). Silinenler 30 gün geri alınabilir. Aracı olan müşteri silinemez.

## İki ayrı QR işlevi
- **QR Servis Kartı** (`/arac/<token>`): müşteri okutur; araç bilgisi ve servis geçmişi görür, ustayla iletişime/WhatsApp'a geçebilir. Usta girişliyse aynı sayfada Ara / Haber Et / Yeni İş Emri Aç çubuğu çıkar.
- **Etiket / QR** (`/arac/<id>/qr`): fiziksel etiketi oluşturur ve yazdırır.

## QR Çıkar (üst menüdeki QR simgesi)
Web sitesi, Instagram ve istediğin linkler için USB etiket yazıcısından QR etiketi çıkarır. Liste alt alta; her satırda **Önizle** ve **Sil** düğmesi vardır. Önizle'ye basınca o satırın altında etiket önizlemesi, adet ve **Yazıcıdan Çıkart** açılır. Web sitesi ve (kurulumda yazıldıysa) Instagram listeye bir kez eklenir; silinince geri gelmez. "Link ekle" formuyla yenisi eklenir. Bu, araç etiketinden (Etiket / QR) ayrı bir sayfadır ve aynı yazıcı kodunu kullanır.

**Numara sekmesi:** QR Çıkar sayfasının üstünde *Linkler / Numara* sekmeleri vardır. Numara sekmesinde telefon numarası yazılır (örn. `0532 111 22 33`, `+90…` da olur); etikette yalnızca büyük numara çıkar, önizleme yazarken görünür, adet seçilip USB'den basılır. Numara hiçbir yere kaydedilmez, günlüğe yalnız son 4 hane yazılır.
