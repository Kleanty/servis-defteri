# Menteşeli kartlık (45-45-90)

İki plaka düz basılır, arada yerinde baskı menteşe vardır. Açınca A4 kâğıdı gibi çadır olur: iki plaka da 48 mm, ikisi de tablayla **45°** yapar, aralarındaki (tepedeki) açı **90°**.

![Önizleme](mentese-onizleme.png)

| Dosya | Ne |
|---|---|
| `kartlik-mentese.stl` | Basılacak parça (iki gövde tek dosyada) |
| `tabla-mentese.stl` | 180×180 tablaya 2 adet (parça 107 mm uzun; kenar payı 3 mm, skirt/brim kullanma) |
| `kartlik_mentese.py` | Üretici; her ayarın yanında "değiştirirsen ne olur" yazar. `python3 kartlik_mentese.py` |

Gerekenler: `pip install numpy trimesh manifold3d shapely matplotlib`. Açıyı değiştirmek için `M_YUZ_ACI` (45 varsayılan; 30 → arka plaka kısa/60°, 60 → arka plaka uzun/30°), menteşe boşluğu için `M_BOSLUK` (0,3).

**Baskı:** olduğu gibi, destek kapalı, PETG önerilir, 0,2 mm katman. Altına silikon ped/bant koy; dönmeyi durduran kilit yok.

**Dürüst durum:**
- Bilgisayarda iki gövde ayrı ve kapalı, 0°–90° katlamada çakışma yok. Pim Ø4, yatay basılır (katmanlara paralel), boşluk 0,3 mm.
- Pimin alt yarısı iki boğum boşluğunun (12,8 mm) üstünde köprü olarak basılır; slicer destek koyarsa 0,3 mm'lik boşlukta sökülemez. İlk baskıda sıkı çıkarsa elle birkaç kez oynat.
- Gerçek baskıda sınanmadı.
