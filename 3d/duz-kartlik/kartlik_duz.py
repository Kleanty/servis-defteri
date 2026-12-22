#!/usr/bin/env python3
"""
DÜZ KARTLIK  (Bambu Lab A1 mini için, desteksiz, tek parça)
===========================================================
Köşeleri yuvarlak, düz bir plaka (66 x 48 x 2,5 mm). Üstünde 0,6 mm'lik etiket çukuru var;
58x40 mm servis defteri etiketi buraya yapışır. Torpido üstüne yatık konur (çift taraflı bant).
Hareketli parça yok; hiçbir yüzey havada kalmıyor → destek gerekmez.

KULLANIM
  python3 kartlik_duz.py            → kartlik-duz.stl ve tabla-duz.stl yazılır, kontrol sonucu ekrana basılır
  KOSE_R=8 python3 kartlik_duz.py   → ortam değişkeniyle ölçü değiştir

AYARLAR (aşağıda, her birinin yanında "değiştirirsen ne olur" yazar). Değiştirince çıkan
"ASMA KONTROLÜ" satırında "destek gerekmez" yazmıyorsa değeri geri al.
"""
import math, os, sys
import numpy as np
import trimesh
from shapely.geometry import Polygon, LineString, box
from shapely.ops import unary_union
from shapely import affinity

KLASOR = os.path.dirname(os.path.abspath(__file__))


def _f(ad, varsayilan):
    """Ortam değişkeninden sayı okur; yoksa varsayılanı kullanır."""
    return float(os.environ.get(ad, varsayilan))


# ------------------------------------------------------------------ ÖLÇÜLER
# Etiket boyu (servis defteri numara etiketi 58x40 mm).
ETIKET_G = _f('ETIKET_G', 58.0)   # etiket genişliği
ETIKET_Y = _f('ETIKET_Y', 40.0)   # etiket yüksekliği

# PAY: etiketin etrafında kalan boşluk (levha etiketten bu kadar büyük).
#  - Artırırsan levha büyür, daha çok filament ve tabla yeri harcar, köşe yuvarlağı rahat durur.
PAY = _f('PAY', 4.0)

# KOSE_R: köşe yuvarlama (yukarıdan bakışta plaka köşeleri). 0 = keskin köşe (daha çabuk basılır ama
# keskin kenar çizer). 8 üstü yüzeye göre fazla yuvarlak olur ve etiketi keser.
KOSE_R = _f('KOSE_R', 5.0)

# DUZ_K: düz kartlığın kalınlığı. 2.5 mm: PETG için "kafa rahat" denge (3 mm gereksiz sağlamdı, 2.4 biraz ince bulundu).
#  - İncelirsen (2.0 altı) torpido sıcağında eğilebilir; kalınlaştırırsan (3+) sağlam ama filament boşa gider.
#  - 0,2 mm katmanla 2.5 mm = 12,5 kat: slicer 12 ya da 13 kata yuvarlar, sorun olmaz. Tam kat isteyenler 2.4 veya 2.6 seçer.
DUZ_K = _f('DUZ_K', 2.5)
# CEP_DERIN / CEP_PAYI: düz kartlığın üstündeki etiket çukuru (etiket buraya yapışır, kenarı yüksek kalır)
CEP_DERIN = _f('CEP_DERIN', 0.5)    # derinleştirirsen etiket gömülür ama kalın etiket taşar tersine; 0 = çukur yok
CEP_PAYI = _f('CEP_PAYI', 0.5)      # etiketten bu kadar geniş. Azaltırsan etiket zor oturur.

# TABLA: Bambu A1 mini 180x180. KENAR: tabla kenarında bırakılacak güvenli pay; ARA: parçalar arası boşluk.
# ARA'yı 4 altına indirme: kenar yüzeyleri kaynaşabilir/etekler birleşir.
TABLA = _f('TABLA', 180.0)
KENAR = _f('KENAR', 7.0)
ARA = _f('ARA', 5.0)

# KATMAN: asma kontrolü için varsayılan katman kalınlığı (0.2 mm baskı için 0.2 de yapabilirsin, 0.4 daha sıkı kontrol).
KATMAN = _f('KATMAN', 0.4)
# MAX_ACI: bu açıdan (düşeyden) fazla çıkıntı = destek istenebilir. Bambu varsayılanı ≈ 30-45°; 40 temkinli.
MAX_ACI = _f('MAX_ACI', 40.0)

G = ETIKET_G + 2 * PAY           # plaka genişliği (x yönü)
LF = ETIKET_Y + 2 * PAY          # plaka boyu


# ------------------------------------------------------------------ YARDIMCILAR
def _yuvarla(p, r):
    """Dış (dışbükey) köşeleri r kadar yuvarlar. İnce parçalar (<2r) silinir, dikkat."""
    return p.buffer(-r).buffer(r) if r > 0 else p


def _dolgu(p, r):
    """İç (içbükey) köşeleri r kadar doldurur; yumuşak birleşim = daha sağlam."""
    return p.buffer(r).buffer(-r) if r > 0 else p


def _prizma_yz(poly, x0, x1):
    """(y,z) düzlemindeki profili x0..x1 arasında x yönünde uzatır."""
    m = trimesh.creation.extrude_polygon(poly, x1 - x0)
    v = m.vertices[:, [2, 0, 1]].copy()          # (X,Y,Z) -> (x=Z, y=X, z=Y)  (dönüşüm çift: yön bozulmaz)
    v[:, 0] += x0
    return trimesh.Trimesh(v, m.faces, process=True)


def _prizma_xy(poly, z0, z1):
    """(x,y) düzlemindeki profili z0..z1 arasında uzatır."""
    m = trimesh.creation.extrude_polygon(poly, z1 - z0)
    m.apply_translation([0, 0, z0])
    return m


def _prizma_xz(poly, y0, y1):
    """(x,z) düzlemindeki profili y0..y1 arasında uzatır."""
    m = trimesh.creation.extrude_polygon(poly, y1 - y0)
    m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))  # y' = -Z, z' = Y
    m.apply_translation([0, y1, 0])
    return m


def _kes(a, b):
    return trimesh.boolean.intersection([a, b], engine='manifold')


def yuvarlak_dikdortgen(w, d, r, merkez=(0, 0)):
    return affinity.translate(box(-w / 2, -d / 2, w / 2, d / 2).buffer(-r).buffer(r, resolution=16), *merkez)


# ------------------------------------------------------------------ 1) DÜZ KARTLIK
def duz():
    """Düz, köşeleri yuvarlak plaka; üstte etiket çukuru. Tablaya düz yatar, kendi başına destek gerekmez."""
    d = ETIKET_Y + 2 * PAY
    m = _prizma_xy(yuvarlak_dikdortgen(G, d, KOSE_R), 0, DUZ_K)
    if CEP_DERIN > 0:
        cep = _prizma_xy(yuvarlak_dikdortgen(ETIKET_G + CEP_PAYI, ETIKET_Y + CEP_PAYI, 2.0), DUZ_K - CEP_DERIN, DUZ_K + 1)
        m = trimesh.boolean.difference([m, cep], engine='manifold')
    return m


# ------------------------------------------------------------------ TABLA DİZİLİMİ
def diz(mesh, kenar=None):
    """Parçayı tabla üzerinde ızgara düzeninde (iki yönü de deneyerek) en çok sığacak şekilde çoğaltır.
    Parçanın tabla izdüşümü (bounding box) esas alınır; yuvarlak köşeler için bu güvenli taraftır."""
    b = mesh.bounds
    w, d = b[1][0] - b[0][0], b[1][1] - b[0][1]
    kul = TABLA - 2 * (KENAR if kenar is None else kenar)
    en_iyi = None
    for dondur in (False, True):
        ww, dd = (d, w) if dondur else (w, d)
        nx = int((kul + ARA) // (ww + ARA)); ny = int((kul + ARA) // (dd + ARA))
        if en_iyi is None or nx * ny > en_iyi[0]:
            en_iyi = (nx * ny, nx, ny, dondur, ww, dd)
    adet, nx, ny, dondur, ww, dd = en_iyi
    parcalar = []
    toplam_w = nx * ww + (nx - 1) * ARA
    toplam_d = ny * dd + (ny - 1) * ARA
    for i in range(nx):
        for j in range(ny):
            c = mesh.copy()
            c.apply_translation([-(b[0][0] + b[1][0]) / 2, -(b[0][1] + b[1][1]) / 2, 0])
            if dondur:
                c.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 0, 1]))
            x = -toplam_w / 2 + ww / 2 + i * (ww + ARA)
            y = -toplam_d / 2 + dd / 2 + j * (dd + ARA)
            c.apply_translation([x + TABLA / 2, y + TABLA / 2, 0])
            parcalar.append(c)
    return trimesh.util.concatenate(parcalar), adet, (nx, ny, dondur, toplam_w, toplam_d)


# ------------------------------------------------------------------ ASMA KONTROLÜ
def asma_kontrol(mesh, kt=None, max_aci=None):
    """STL'yi KATMAN KATMAN keser; her katmanın bir alttakinin (izin verilen taşma kadar genişletilmiş)
    dışında kalan alanını 'havada' sayar. izin = kt * tan(max_aci). Dönen: (en kötü alan mm², sorunlu katman listesi)."""
    kt = kt or KATMAN
    max_aci = max_aci or MAX_ACI
    izin = kt * math.tan(math.radians(max_aci)) + 0.02
    z = np.arange(kt / 2, mesh.bounds[1][2], kt)
    onceki = None
    sorun = []
    for zz in z:
        s = mesh.section(plane_origin=[0, 0, zz], plane_normal=[0, 0, 1])
        if s is None:
            onceki = None
            continue
        p2, _ = s.to_planar(to_2D=np.eye(4), check=False)
        g = None
        for halka in p2.discrete:
            if len(halka) < 3:
                continue
            q = Polygon(halka).buffer(0)
            g = q if g is None else g.symmetric_difference(q)
        if g is None:
            continue
        if onceki is not None:
            havada = g.difference(onceki.buffer(izin))
            if havada.area > 0.5:                      # 0.5 mm² altı = yüzey pürüzü, destek tetiklemez
                # Havada kalan şeridin DAR kenarı = köprü açıklığı. 1.5 mm'den dar köprü (örn. üçgen pencerenin
                # tepe noktasının kapanması) her slicer'da sorunsuz basılır, destek istemez.
                mr = havada.minimum_rotated_rectangle
                xs, ys = mr.exterior.coords.xy
                kenar = sorted([math.hypot(xs[1]-xs[0], ys[1]-ys[0]), math.hypot(xs[2]-xs[1], ys[2]-ys[1])])
                if kenar[0] > 1.5:
                    sorun.append((round(float(zz), 1), round(float(havada.area), 1), f'açıklık {kenar[0]:.1f} mm'))
        onceki = g
    return sorun


def rapor(ad, m, kontrol=True):
    ws = f'watertight={m.is_watertight}'
    bb = m.bounds
    ek = ''
    if kontrol:
        sorun = asma_kontrol(m)
        ek = '  ASMA KONTROLÜ: ' + ('destek gerekmez (havada kalan katman yok)' if not sorun
                                   else f'{len(sorun)} katmanda havada alan var, ilk: {sorun[:4]}')
    print(f"{ad}: {ws} boyut={np.round(bb[1] - bb[0], 1)} mm hacim={m.volume / 1000:.1f} cm³{ek}")



def main():
    du = duz()
    rapor('düz kartlık', du)
    du.export(os.path.join(KLASOR, 'kartlik-duz.stl'))
    t, adet, (nx, ny, dondur, tw, td) = diz(du)
    t.export(os.path.join(KLASOR, 'tabla-duz.stl'))
    print(f"tabla-duz.stl: {adet} adet ({nx}x{ny}), kaplanan alan {tw:.0f}x{td:.0f} mm / {TABLA:.0f}x{TABLA:.0f} tabla")


if __name__ == '__main__':
    main()
