# Otomatik güncelleme

Amaç: tek bir GitHub deposundan yayınladığın yeni sürümün, kurduğun bütün dükkanlara kendiliğinden gitmesi. Her dükkanın **kendi verisi** (kayıtlar, şifre, `.env` ayarları) yerinde kalır; yalnızca program dosyaları yenilenir.

## Mantık (SCM/Git gibi, ama dükkanda Git gerekmez)
- **Kod** tek yerde: GitHub deposu. Dükkanlara özel kod kopyası **yok**.
- **Dükkana özel her şey** iki yerde: `data/` (veritabanı, şifre özeti, yedekler) ve `.env` (port, API anahtarı, güncelleme ayarı…); işletme adı, telefon vb. `data/isletme.env` içindedir (yani `data/` ile birlikte korunur). Güncelleme bunlara dokunmaz.
- Yeni sürüm yayınlamak = GitHub'da **Release** oluşturmak (etiket `v1.2.0`). Dükkanlar her gece 03:30 civarı bakar, yeni sürüm varsa kurar.

## Dükkanda ne olur (otomatik)
1. GitHub'da en yeni Release'e bakar. Kurulu sürümden büyük değilse hiçbir şey yapmaz.
2. Kodu indirir, **kurmadan önce** kontrol eder (paket bu işletim sistemine uygun mu, `VERSION` etiketle aynı mı, Python dosyaları derleniyor mu).
3. **Yedek alır:** veritabanının kopyası + eski program dosyaları (`data/guncelleme/` içinde, son 3 güncelleme saklanır).
4. Uygulamayı durdurur, yeni dosyaları koyar (`data/`, `venv/`, `.env` hariç), gerekirse paketleri kurar, uygulamayı başlatır.
5. `/saglik` adresine 90 saniye bakar. **Cevap vermezse** eski dosyaları geri koyar (veritabanı şeması değiştiyse veritabanını da güncelleme öncesi yedekten döndürür) ve eski sürüm çalışmaya devam eder.
6. Sonuç `data/guncelleme/durum.json` ve `guncelleme.log` içinde.

## Kurulum: "Sürekli güncel kalsın mı? [e/H]"
- Kurulum (Windows: **Kur / güncelle**, Linux/Pi: `./servis kur`) işletme bilgilerinden sonra bir kez sorar: **Sürekli güncel kalsın mı? [e/H]**. Sadece Enter = **H** (güncelleme kapalı); açmak için `e` yaz.
  - **E:** `.env`'e `GUNCELLEME_DEPO=Kleanty/servis-defteri` ve `GUNCELLEME_OTOMATIK=1` yazılır. Dükkan her gece yeni sürüme bakar ve kurar.
  - **H:** `GUNCELLEME_DEPO=` (boş) yazılır, güncelleme kapalı kalır. Sonra tekrar sorulmaz.
- Daha önce karar verilmiş dükkanda (`.env`'de bu satır varsa) kurulum tekrar çalıştırılınca **sorulmaz**. Zaten kurulu eski dükkanda satır yoksa, **Kur / güncelle** çalıştırınca bir kez sorar (veriler silinmez).
- Sonradan değiştirmek: Windows menü **15 → A** (aç) / **H** (kapat); Linux/Pi `./servis guncelle ac` / `./servis guncelle kapat`.
- Etkileşimsiz Linux kurulumunda (`-y`) soru sorulmadan **açılır**; elle onay vermeyen etkileşimsiz ortamda karar verilmez, kapalı kalır.
- GitHub deposu **herkese açık (public)** olmalı; böylece dükkanlar anahtar/şifre olmadan indirebilir. Private depo bu yöntemle çalışmaz. Lisans "yalnızca inceleme" kalabilir.
- Zamanlayıcı kurulumla birlikte eklenir (Linux: `servis-defteri-guncelle.timer`, Windows: `ServisDefteri-Guncelle` görevi). Ayar kapalıysa gece çalışsa da hiçbir şey yapmaz.

## Yeni sürüm yayınlama (senin yapacağın)
1. `linux/VERSION` ve `windows/VERSION` dosyalarındaki numarayı artır (iki dosya **aynı** olsun, örn. `1.1.0`).
2. Değişiklikleri GitHub'a gönder (testler Actions'ta koşar; yeşil olmadan yayınlama).
3. GitHub → **Releases → Draft a new release** → etiket `v1.1.0` (VERSION ile birebir) → **Publish**.
4. Dükkanlar o gece güncellenir. Taslak (draft) ve ön sürüm (pre-release) kurulmaz.

Etiket ile `VERSION` uyuşmazsa dükkan **kurmaz** ve hata yazar.

## Kontrollü yaymak
- Önce tek bir dükkanı ya da kendi bilgisayarını dene: diğerlerinin `.env`'inde `GUNCELLEME_SURUM=1.0.0` yazarsan o dükkan o sürümde **sabit** kalır. Yeni sürüm iyi çalışınca satırı sil ya da yeni numarayı yaz.
- `GUNCELLEME_OTOMATIK=0`: dükkan yalnızca bakar, kendiliğinden kurmaz. Elle kurmak için `./servis guncelle-kur` (Windows: menü 15).

## Komutlar
| Linux / Pi | Windows (SERVIS-DEFTERI.bat) | Ne yapar |
|---|---|---|
| `./servis guncelle` | menü 15 → B | Yeni sürüm var mı bakar, değiştirmez |
| `./servis guncelle-kur` | menü 15 → K | Yeni sürümü şimdi kurar |
| `./servis guncelle-geri-al` | menü 15 → G | Son güncellemeyi geri alır |
| `./servis guncelle ac` / `kapat` | menü 15 → A / H | Sürekli güncel kalmayı açar / kapatır |
| `./servis guncelle durum` | menü 15 | Son sonuç, kurulu sürüm, ayar açık mı |

## Bilmen gerekenler
- **Güven:** GitHub hesabını kontrol eden herkes bütün dükkanlara kod gönderebilir. Hesapta **iki adımlı doğrulama** aç, depoya yazma yetkisini kısıtla.
- **Veritabanı değişikliği:** yeni sürüm tabloya sütun eklerse bu, uygulama açılırken kendiliğinden yapılır (eski veri korunur). Geriye dönülürse yukarıdaki 5. adım veritabanını da döndürür; geri alma anına kadar yazılan kayıtlar o durumda kaybolabilir, bu yüzden otomatik geri alma yalnızca sürüm sağlıksız açıldığında (ilk dakikalar) devreye girer.
- **Eski sürüme otomatik inilmez** (`GUNCELLEME_SURUM` kurulu sürümden küçükse hata verir).
- **İnternet yoksa** o gece atlanır, ertesi gece tekrar denenir. Kurulu sürüm çalışmaya devam eder.
- Güncelleme sırasında uygulama 10–60 saniye kapalı kalır; gece 03:30 bu yüzden seçildi.
- **Sürümü panelde görme:** `./servis durum` ve Windows menüsü 15 kurulu sürümü gösterir.
