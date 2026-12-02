# Düz kartlık

Köşeleri yuvarlak, düz plaka (66 × 48 × 3 mm). Üstündeki 0,6 mm'lik çukura 58×40 mm numara etiketi yapışır; torpido üstüne çift taraflı bantla sabitlenir.

![Önizleme](duz-onizleme.png)

| Dosya | Ne |
|---|---|
| `kartlik-duz.stl` | Basılacak parça |
| `tabla-duz.stl` | 180×180 tablaya 6 adet dizilmiş |
| `kartlik_duz.py` | Üretici; her ayarın yanında "değiştirirsen ne olur" yazar. `python3 kartlik_duz.py` |

Gerekenler: `pip install numpy trimesh manifold3d shapely matplotlib`.

**Baskı:** olduğu gibi (döndürmeden), destek kapalı, PETG önerilir (araç içi yazın PLA'yı yumuşatır), 0,2 mm katman.

**Durum:** bilgisayardaki katman katman kontrolde havada kalan bölge çıkmadı, STL kapalı ve hatasız. Gerçek baskıda sınanmadı.
