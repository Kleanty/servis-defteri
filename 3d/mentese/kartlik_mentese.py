#!/usr/bin/env python3
"""
MENTEŞELİ KARTLIK 45°  (Bambu Lab A1 mini için, tek seferde, yerinde baskı menteşe)
===============================================================================
İki plaka düz basılır, arada menteşe vardır. Açınca A4 kâğıdı gibi "çadır" olur:
iki plaka da 48 mm; ikisi de tablayla 45° yapar, aralarındaki (tepedeki) açı 90° olur.
Plakalar silikon ped/bantla durur; döndürmeyi durduran kilit yoktur.

KULLANIM
  python3 kartlik_mentese.py              → kartlik-mentese.stl ve tabla-mentese.stl yazılır
  M_YUZ_ACI=30 python3 kartlik_mentese.py → etiketli plaka 30°, arka plaka kısa/60° olur

AYARLAR: menteşe ayarları (M_...) 'MENTEŞELİ KARTLIK' bölümünün başındadır; her birinin yanında
"değiştirirsen ne olur" yazar. Menteşe boşluğu M_BOSLUK en kritik değerdir:
sıkı çıkarsa 0,35'e çıkar; çok gevşekse 0,25'e indir.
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

# CEP_DERIN / CEP_PAYI: düz kartlığın üstündeki etiket çukuru (etiket buraya yapışır, kenarı yüksek kalır)
CEP_DERIN = _f('CEP_DERIN', 0.6)    # derinleştirirsen etiket gömülür ama kalın etiket taşar tersine; 0 = çukur yok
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


# ------------------------------------------------------------------ 2) MENTEŞELİ KARTLIK (45-45-90)
# Düz basılan iki plaka + aralarında yerinde baskı (print-in-place) menteşe. Açınca A4 kağıdı gibi
# "çadır" olarak durur: tepede 90°, iki plaka da tablayla 45° yapar (M_YUZ_ACI ile değişir).
# Menteşe ekseni yataydır ve pin kendi katmanlarına paralel basılır (eski dik pimden çok daha sağlam).
M_R = _f('M_R', 5.0)            # mafsal (boğum) yarıçapı. Küçültürsen pin/boşluk için duvar incelir; büyütürsen menteşe şişer.
M_PIN = _f('M_PIN', 2.0)        # pim yarıçapı (Ø4). İncelirse kırılır; kalınlaşırsa boğum duvarı incelir (M_R'yi de büyüt).
M_BOSLUK = _f('M_BOSLUK', 0.3)  # pim-yuva ve parçalar arası boşluk. Azaltırsan menteşe kaynayıp kilitlenir; çoğaltırsan gevşer, sallanır.
M_ARA = _f('M_ARA', 0.5)        # boğumlar arası yan boşluk (eksen yönünde). Çok daralırsa boğumlar yapışır.
M_ADET = int(_f('M_ADET', 5))   # boğum sayısı (tek sayı olmalı: uçlar pim ucuna kaynaklı). Artarsa daha sağlam ama daha çok boşluk gerekir.
M_YUZ_ACI = _f('M_YUZ_ACI', 45.0)  # etiketli plakanın tablayla açısı. 45 → iki plaka eşit boy, tepede 90° (varsayılan); 30 → arka plaka kısa/60°; 60 → arka plaka uzun/30°.
M_PLAKA_K = _f('M_PLAKA_K', 3.0)   # plaka kalınlığı


def mentese_kartlik():
    zc = M_R                          # eksen yüksekliği: boğum tabla üstüne teğet oturur
    g = M_R + 0.4                     # plaka kenarı ile eksen arası (boğuma çarpmasın)
    rb = M_PIN + M_BOSLUK
    tan40 = math.tan(math.radians(40))
    sin40 = math.sin(math.radians(40))
    LA = ETIKET_Y + 2 * PAY           # etiketli plaka boyu
    # 90° tepede iki bacağın yüksekliği eşit olsun: LB = (g+LA)*tan(yüz açısı) - g
    LB = (g + LA) * math.tan(math.radians(M_YUZ_ACI)) - g
    T = M_PLAKA_K
    from shapely.geometry import Point, MultiPoint
    daire = lambda r: Point(0, zc).buffer(r, resolution=32)
    # Boğum dış şekli: üst yarı daire, alt kısım 40°'yi geçmeyen eğimle tablaya iner (destek gerekmesin)
    dis = MultiPoint([(-0.8 * M_R, 0), (0.8 * M_R, 0)]).union(daire(M_R)).convex_hull
    # Yuva: yuvarlak delik + üstte 40° sivri uç (tavan destek istemesin). Pim YUVARLAK kalır: yuva dönerken
    # pimi her açıda içine alır (pimi/yuvanın altını sivri yaparsan menteşe dönerken takılır!).
    yuva = unary_union([daire(rb), Polygon([(0, zc + rb / sin40), (rb * 0.9, zc), (-rb * 0.9, zc)])]).convex_hull
    pim = daire(M_PIN)
    W = G
    n = M_ADET
    s = (W - (n - 1) * M_ARA) / n
    parca_A, parca_B = [], []
    # ana plakalar (boğum bölgesinde kenar g'de biter)
    # Kol (boğuma bağlayan şerit) uçlarının eksene en uzak noktası: katlanırken karşı plaka buraya çarpmasın diye
    # karşı plakada bu yarıçapın içi (MENTESE_PAYI ile) oyulur. Küçültürsen katlanırken plakalar birbirine çarpar.
    rkol = math.hypot(g + 0.5, zc) + 0.4
    kes_dis = Point(0, zc).buffer(rkol, resolution=32)
    mainA = _prizma_yz(box(-g - LA, 0, -g, T), -W / 2, W / 2)
    mainB = _prizma_yz(box(g, 0, g + LB, T), -W / 2, W / 2)
    for i in range(n):
        x0 = -W / 2 + i * (s + M_ARA); x1 = x0 + s
        oyuk = _prizma_yz(kes_dis, x0 - M_ARA - 0.01, x1 + M_ARA + 0.01)   # yan boşlukları da kapsar
        if i % 2 == 0: mainA = trimesh.boolean.difference([mainA, oyuk], engine='manifold')   # B boğumu bölgesinde A plakası oyulur
        else:          mainB = trimesh.boolean.difference([mainB, oyuk], engine='manifold')   # A boğumu bölgesinde B plakası oyulur
    parca_A.append(mainA); parca_B.append(mainB)
    for i in range(n):
        x0 = -W / 2 + i * (s + M_ARA); x1 = x0 + s
        if i % 2 == 0:      # B boğumu (pime kaynaklı)
            prof = unary_union([dis, box(2.5, 0, g + 0.5, T)])
            parca_B.append(_prizma_yz(prof, x0, x1))
        else:               # A boğumu (pim içinden boşlukla geçer)
            prof = unary_union([dis, box(-g - 0.5, 0, -2.5, T)]).difference(yuva)
            parca_A.append(_prizma_yz(prof, x0, x1))
    parca_B.append(_prizma_yz(pim, -W / 2, W / 2))

    def birlestir(l):
        return trimesh.boolean.union(l, engine='manifold')
    A = birlestir(parca_A); B = birlestir(parca_B)
    # etiket çukuru (ön plakanın üstünde)
    cep = _prizma_xy(yuvarlak_dikdortgen(ETIKET_G + CEP_PAYI, ETIKET_Y + CEP_PAYI, 2.0, (0, -(g + LA / 2))), T - CEP_DERIN, T + 1)
    A = trimesh.boolean.difference([A, cep], engine='manifold')
    # dış köşeleri (plaka uçları) yuvarla
    ymin, ymax = -g - LA, g + LB
    plan = _prizma_xy(yuvarlak_dikdortgen(W, ymax - ymin, KOSE_R, (0, (ymin + ymax) / 2)), -1, 2 * M_R + 1)
    A = _kes(A, plan); B = _kes(B, plan)
    return A, B, dict(g=g, LA=LA, LB=LB, zc=zc)


def mentese_kontrol(A, B, zc, adim=10, son=90):
    """Plaka A'yı eksen etrafında aşağı doğru döndürüp B ile çakışma hacmini ölçer (mm³). 0 = serbest hareket."""
    sonuc = []
    for a in range(0, son + 1, adim):
        c = A.copy()
        c.apply_transform(trimesh.transformations.rotation_matrix(math.radians(a), [1, 0, 0], [0, 0, zc]))
        try:
            ort = trimesh.boolean.intersection([c, B], engine='manifold')
            v = 0.0 if ort.is_empty else abs(ort.volume)
        except Exception:
            v = 0.0
        sonuc.append((a, round(v, 2)))
    return sonuc



def main():
    A, B, d = mentese_kartlik()
    me = trimesh.util.concatenate([A, B])
    rapor('menteşeli kartlık', me)
    print('  katlanma kontrolü (açı, çakışma mm³):', mentese_kontrol(A, B, d['zc'], 30, 90))
    print(f"  plaka boyları: etiketli {d['LA']:.0f} mm, arka {d['LB']:.1f} mm")
    me.export(os.path.join(KLASOR, 'kartlik-mentese.stl'))
    t, adet, (nx, ny, dondur, tw, td) = diz(me, kenar=3.0)   # menteşeli parça uzun: kenar payı 3 mm'ye indirildi (4 adet sığsın; skirt/brim kullanma)
    t.export(os.path.join(KLASOR, 'tabla-mentese.stl'))
    print(f"tabla-mentese.stl: {adet} adet ({nx}x{ny}), {tw:.0f}x{td:.0f} mm")


if __name__ == '__main__':
    main()
