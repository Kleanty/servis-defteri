# Düz kartlık

Köşeleri yuvarlak, düz plaka (66 × 48 × **2,5 mm**; 3 mm gereksiz sağlamdı). Üstündeki 0,5 mm'lik çukura 58×40 mm numara etiketi yapışır; torpido üstüne çift taraflı bantla sabitlenir.

![Önizleme](duz-onizleme.png)

| Dosya | Ne |
|---|---|
| `kartlik-duz.stl` | Basılacak parça |
| `tabla-duz.stl` | 180×180 tablaya 6 adet dizilmiş |
| `kartlik_duz.py` | Üretici; her ayarın yanında "değiştirirsen ne olur" yazar. `python3 kartlik_duz.py` |

Gerekenler: `pip install numpy trimesh manifold3d shapely matplotlib`.

**Baskı (PETG, Bambu A1 mini, önerilen ayarlar; STL dosyası ayar taşımaz, bunları slicer'da sen seçersin):**

| Ayar | Değer | Neden |
|---|---|---|
| Malzeme / profil | Bambu Studio'da Generic PETG (ya da PETG Basic) | Araç içi yazın 60 °C'yi geçer; PLA yumuşar |
| Katman yüksekliği | 0,2 mm | 2,5 mm = 12,5 kat (slicer 12-13 kata yuvarlar, sorun olmaz); etiket çukuru 0,5 mm, altında 2,0 mm et kalır |
| Duvar | 3 | Kenarlar sağlam, yuvarlak köşe temiz |
| Üst / alt katman | 4 / 4 | Plaka ince olduğu için zaten neredeyse dolu çıkar; çukurun altında 2,0 mm et kalır |
| Dolgu | %15 gyroid (ya da hiç fark etmez) | 2,5 mm'de dolgu çok az yer kaplar |
| Destek | Kapalı | Havada kalan yüzey yok |
| Brim / skirt | Gerekmez | Düz taban geniş |
| Yönlendirme | Olduğu gibi, çukur yukarı | Döndürme |

Altına çift taraflı bant ya da ince silikon ped yapıştır. Tablaya 6 adet sığar (`tabla-duz.stl`).

**Durum:** bilgisayardaki katman katman kontrolde havada kalan bölge çıkmadı, STL kapalı ve hatasız. Gerçek baskıda sınanmadı.
