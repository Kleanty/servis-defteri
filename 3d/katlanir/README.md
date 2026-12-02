# Katlanır numara standı (3D baskı, 45°)

QR Çıkar sayfasındaki **Numara** sekmesinden çıkan 58×40 mm etiketi aracın torpido üstüne / göğüslüğüne koymak için, **tek parça, katlanır** stand. Katlayınca düz bir plaka olur, torpidoya atılır.

![Önizleme](numara-standi-onizleme.png)

| | |
|---|---|
| Dosya | [`numara-standi.stl`](numara-standi.stl) (hazır, dilimlemeye gönder) |
| Üretici | [`numara_standi.py`](numara_standi.py) — ölçüleri değiştirmek için |
| Kontrol | [`cikinti_kontrol.py`](cikinti_kontrol.py) — havada kalan (destek isteyecek) bölgeleri arar |
| Ölçü | yaklaşık 41 × 33 × 66 mm (baskıdaki durumu), hacim 18,9 cm³ |
| Hedef yazıcı | Bambu Lab A1 mini, 0,4 mm nozul |

## Nasıl basılır

- Dosya **yan yatık** hazırdır, döndürme. Levha, ayak ve pim tablaya oturur.
- **PETG** önerilir (PLA'ya göre menteşe ve pim daha az kırılgan).
- 0,16 mm katman, **4–5 duvar**, dolgu %30–40, **5–8 mm brim**.
- Destek: ağaç (otomatik), **"Önce baskı tablasında"** açık. Halka rampasının altında küçük bir destek çıkabilir (yaklaşık 0,2 g); boşlukta durur, baskıdan sonra maşayla koparılır.
- Önizlemede destek **pim deliğine veya halka ile kulak arasındaki 0,4 mm boşluğa girmemeli**. Girerse o noktada kaynar ve menteşe dönmez.
- Baskıdan sonra ayağı elle birkaç kez aç kapat. Sıkıysa hafifçe zorlayıp gevşet.
- Altına ince silikon ped yapıştırırsan kaymaz.

## Yapı

- Etiket **çukur cebe** oturur (58×40 etiket için 0,5 mm pay, 0,6 mm derin).
- **Ø7 mm pim iki ucundan levhaya bağlıdır** (alt kulak 8 mm, üst kulak 10 mm). Ayak halkası ikisinin arasında döner; başlık olmadığı için eksende kaymaz.
- **Duruş açısı:** levha yerle **45°** yapar, yani yarı yatıktır ve yukarı, sürücüye doğru bakar. Daha dik istersen `EGIM` ile değiştir (önceki sürümlerde 65° ve 75° denendi).
- Durdurucu: ayak açılınca kuyruğu levhanın arkasına yaklaşık +2°'de dayanır. Katlanınca −45°'ye kadar çarpışma yoktur.

## Ayarlama (`numara_standi.py` başında)

| Sorun | Değiştir |
|---|---|
| Menteşe sıkı / dönmüyor | `CLR` 0,35 → 0,40–0,45 |
| Menteşe gevşek | `CLR` → 0,30 |
| Daha dik / daha yatık duruş | `EGIM` (varsayılan 45; 90 = dik). Varsayılan 45; değiştirince çıktıdaki çarpışma satırına bak, durdurucu için `KUYRUK` gerekebilir |
| Pim daha da kalın olsun | `PIM_R` (varsayılan 3,5) |
| Durdurucu erken/geç tutuyor | `KUYRUK` |
| Başka etiket boyu | `ETIKET_G`, `ETIKET_Y` |

Değiştirince `python3 numara_standi.py` çalıştır: `numara-standi.stl` yeniden yazılır ve çarpışma kontrolü ekrana gelir. Gerekenler: `pip install numpy trimesh manifold3d shapely`.

## Dürüst durum

- Bilgisayarda doğrulananlar (45° için yeniden çalıştırıldı): iki gövde de kapalı ve hatasız, 0°'den −45°'ye çarpışma sıfır, durdurucu yaklaşık +2°'de, katman analizinde havada kalan bölge yok.
- 65° sürümü Bambu A1 mini'de basıldığında slicer menteşe/rampa çevresine destek attı ve baskı o noktalarda bozuldu. 45° sürümde de aynı yerlerde destek çıkabilir; bu sürüm basılmadı. Önizlemede destek pim deliğine veya halka boşluğuna girerse destek kapatıp yalnız oradaki desteği boşalt ya da `mentese/` seçeneğini kullan.
- **Gerçek baskıda sınanmadı** (menteşe boşlukları, pimin yük altındaki dayanımı). İlk baskının ardından `CLR` değerini yazıcıya göre ayarla.
- Pim dik basıldığı için katman çizgilerine dik yönden gelen zorlamada en zayıf yöndür. Ø7 mm ve PETG bunu büyük ölçüde telafi eder ama yük testi yapılmadı. Yine de kırılırsa pimi 6–7 mm'lik çelik çubukla değiştirmek (delik açarak) veya pimi yatay basacak şekilde yeniden tasarlamak seçenekleridir.
