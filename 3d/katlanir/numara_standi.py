#!/usr/bin/env python3
"""Katlanır numara standı — TEK PARÇA, yerinde basılan menteşe (Bambu Lab A1 mini). Varsayılan duruş 45°.
- Pim kalın (Ø6) ve İKİ UÇTAN levhaya bağlı (alt ve üst kulak); ayak halkası ikisinin arasında.
- Her şey tablaya yan yatık oturur (x ekseni yukarı), destek yok: kulakların ve halkanın altı 45° pahlı.
- Etiket yeri çukur (cep), çerçeve değil.
Gereken: numpy trimesh manifold3d shapely.  Çıktı: numara-standi.stl (ölçüler mm). Kullanım: python3 numara_standi.py  (STL'yi yazar ve kontrolleri yazdırır)"""
import math, os
import numpy as np, trimesh
from trimesh import transformations as tf
from trimesh.creation import cylinder
M = 'manifold'

# ===================== AYARLAR (mm, derece). Her satırın sonunda "değiştirirsen ne olur" yazar =====================
# Ortam değişkeni olanlar komut satırından da verilebilir:  EGIM=60 python3 numara_standi.py
ETIKET_G, ETIKET_Y = 58.0, 40.0   # etiket boyu. Başka etiket kullanırsan bunları değiştir, levha otomatik büyür/küçülür
PAY_YAN, PAY_ALT = 4.0, 3.0       # etiketin yanında / altında kalan çerçeve payı. Artarsa levha büyür; 2 altı kenar incelir
EGIM = float(os.environ.get('EGIM', 45.0))   # levhanın yerle açısı (90 = dik, 45 = yarı yatık). Küçültürsen daha yatık, daha çok yukarı
                                             # bakar ve daha sağlam durur; büyütürsen sürücüye daha dik bakar ama devrilmeye yatkın olur.
                                             # DEĞİŞTİRİNCE çıktıdaki "çarpışma" satırına bak: +2 civarında çarpışma başlamalı (durdurucu), 0 ve altı 0.0 olmalı.
TABAN_D = 38.0              # ayağın tabladaki ucunun levha önünden uzaklığı. Artarsa stand daha geniş/stabil ama ayak uzar; azalırsa devrilir
LEVHA_K = 2.8               # ön levha kalınlığı. 2.4 altı esner; 3.5 üstü gereksiz filament
CEP_PAYI, CEP_DERIN = 0.5, 0.6     # etiket cebi: etiketten 0.5 geniş, 0.6 derin. Pay azalırsa etiket zor oturur; derinlik artarsa etiket gömülür
PIM_R = float(os.environ.get('PIM_R', 3.5))   # pim yarıçapı (Ø7). Artarsa menteşe sağlamlaşır ama halka duvarı incelir; 3 altında yük altında kırılabilir
CLR = float(os.environ.get('CLR', 0.35))      # pim-delik boşluğu. Menteşe sıkıysa 0.40-0.45; gevşekse 0.30. 0.25 altı kaynayıp kilitlenir
HALKA_R = PIM_R + 2.5       # ayak halkası dış yarıçapı (duvar 2.15). Artarsa ayak yekpare sağlam olur ama rampa uzar
BOS = 0.4                   # eksen yönü boşluk (halka ile kulak arası). 0.3 altı kaynar, 0.6 üstü ayak kayıp gezer
EAR_ALT, EAR_UST = 8.0, 10.0 # alt / üst kulak kalınlığı (x ekseni). İncelirse pim bağlantısı zayıflar
KOL_K = 6.0                 # ayak kolunun genişliği (yan yan). Artarsa ayak sağlam, filament artar
DA = 8.0                    # menteşe ekseninin levha arkasından uzaklığı. Artarsa ayak levhadan uzak açılır (daha geniş duruş)
KUYRUK = float(os.environ.get('KUYRUK', 10.0))   # ayağın menteşe ardındaki kuyruk uzunluğu = DURDURUCU. Artarsa ayak erken durur (daha az açılır)
DURDUR_BOS = 0.15           # durdurucu boşluğu. Artarsa ayak biraz fazla açılır
TC = float(os.environ.get('TC', 14.0))   # ayak panelinin menteşeden itibaren başlangıcı. Küçültürsen ayak paneli menteşeye değer ve açılma kısıtlanır
CH = 9.0                    # üst kulak pahı (45°). Küçültürsen kulağın altı yatay kalır ve slicer destek atar

W = ETIKET_G + 2 * PAY_YAN; LF = ETIKET_Y + 2 * PAY_ALT
th = math.radians(EGIM); c, s_ = math.cos(th), math.sin(th)
def yuz(u): return np.array([u * c, u * s_])
n_ic = np.array([s_, -c]); t_yuz = np.array([c, s_])
def ic(u, d): return yuz(u) + n_ic * d
XP0, XP1 = 0.0, W
R0, R1 = EAR_ALT + BOS, XP1 - EAR_UST - BOS       # ayak halkası x aralığı
U0 = XP1 - EAR_UST                                  # üst kulak başlangıcı

def prizma(poly, x0, x1):
    from shapely.geometry import Polygon
    m = trimesh.creation.extrude_polygon(Polygon(poly), height=x1 - x0)
    v = m.vertices; r = trimesh.Trimesh(np.column_stack([v[:, 2] + x0, v[:, 0], v[:, 1]]), m.faces[:, ::-1], process=True)
    r.fix_normals(); return r
def silindir(r, x0, x1, y, z, sec=64):
    cy = cylinder(radius=r, height=x1 - x0, sections=sec)
    cy.apply_transform(tf.translation_matrix([(x0 + x1) / 2, y, z]) @ tf.rotation_matrix(math.pi / 2, [0, 1, 0])); return cy
def birlestir(*p): return trimesh.boolean.union(list(p), engine=M)
def cikar(a, *b): return trimesh.boolean.difference([a] + list(b), engine=M)
def kesisim(a, b):
    try: return abs(trimesh.boolean.intersection([a, b], engine=M).volume)
    except Exception: return 0.0
def hull(*kesitler):
    P = [(x, y, z) for x, pts in kesitler for (y, z) in pts]; return trimesh.convex.convex_hull(np.array(P))
def daire(A, r, n=48): return [(A[0] + r * math.cos(a), A[1] + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]

# ---------------------------------------------------------------- levha
u0 = c * LEVHA_K / s_
levha = prizma([(0, 0), (float(ic(u0, LEVHA_K)[0]), 0), tuple(ic(LF, LEVHA_K)), tuple(yuz(LF))], XP0, XP1)
# etiket cebi (çukur)
Tm = np.eye(4); Tm[:3, :3] = np.array([[1, 0, 0], [0, c, -s_], [0, s_, c]])
mrk = yuz(PAY_ALT + ETIKET_Y / 2); Tm[:3, 3] = [(XP0 + XP1) / 2, mrk[0], mrk[1]]
_a, _b = (ETIKET_G + CEP_PAYI) / 2, (ETIKET_Y + CEP_PAYI) / 2     # üst duvar 45° pahlı: çukurun tavanı destek istemez
_P = [(x, y, 1.0) for x in (-_a, _a + 1.5) for y in (-_b, _b)] + [(x, y, -CEP_DERIN) for x in (-_a, _a - 0.9) for y in (-_b, _b)]   # +x (baskıda üst) duvar ~34°
cep = trimesh.convex.convex_hull(np.array(_P)); cep.apply_transform(Tm)
levha = cikar(levha, cep)

A = ic(LF - 8, LEVHA_K + DA)                                   # menteşe ekseni (y, z)
yuva_a, yuva_b = ic(LF - 14, LEVHA_K - 0.3), ic(LF - 2, LEVHA_K - 0.3)
kul_tam = [tuple(yuva_a), tuple(yuva_b)] + daire(A, HALKA_R)
kul_kucuk = daire(A, PIM_R, 32)            # yalnız pimin üstünde: levhaya 45° rampayla bağlanır, havada köprü yok
kulak_alt = hull((XP0, kul_tam), (EAR_ALT, kul_tam))            # tablada: pah gerekmez
kulak_ust = hull((U0, kul_kucuk), (U0 + CH, kul_tam), (XP1, kul_tam))
pim = silindir(PIM_R, XP0, XP1, A[0], A[1], 48)                 # iki kulağı bağlayan kalın pim
levha = birlestir(levha, kulak_alt, kulak_ust, pim)

# ---------------------------------------------------------------- ayak
G = np.array([TABAN_D, 0.0]); L = float(np.linalg.norm(G - A)); d = (G - A) / L; nrm = np.array([-d[1], d[0]])
def nokta(t, k): return tuple(A + d * t + nrm * k)
def serit(t0, t1, k=KOL_K / 2): return [nokta(t0, k), nokta(t1, k), nokta(t1, -k), nokta(t0, -k)]
panel = prizma(serit(TC, L + 20), XP0, XP1)
ring = daire(A, HALKA_R)
kol_tam = serit(-max(KUYRUK, HALKA_R), TC + 3) + ring
kol_kucuk = serit(TC, TC + 3)
RAMPA = 1.15 * (TC + max(KUYRUK, HALKA_R))                         # ~36° rampa (45°'ye yakın yüzlere Bambu destek atıyor)
kol = hull((R0, kol_kucuk), (R0 + RAMPA, kol_tam), (R1, kol_tam))
ayak = birlestir(panel, kol)
zemin = trimesh.creation.box(extents=[W + 60, 300, 100]); zemin.apply_transform(tf.translation_matrix([(XP0 + XP1) / 2, 0, 50]))
ayak = trimesh.boolean.intersection([ayak, zemin], engine=M)
_po = yuz(0) + n_ic * (LEVHA_K + DURDUR_BOS)
_Rk = np.eye(4); _Rk[:3, :3] = np.array([[1, 0, 0], [0, t_yuz[0], -n_ic[0]], [0, t_yuz[1], -n_ic[1]]])
_Rk[:3, 3] = [(XP0 + XP1) / 2, _po[0] - n_ic[0] * 150, _po[1] - n_ic[1] * 150]
_kes = trimesh.creation.box(extents=[W + 60, 300, 300]); _kes.apply_transform(_Rk)
ayak = cikar(ayak, _kes)
ayak = cikar(ayak, silindir(PIM_R + CLR, R0 - 1, R1 + 1, A[0], A[1], 64))

def poz(parca, alfa):
    T = tf.translation_matrix([0, A[0], A[1]]) @ tf.rotation_matrix(math.radians(alfa), [1, 0, 0]) @ tf.translation_matrix([0, -A[0], -A[1]])
    k = parca.copy(); k.apply_transform(T); return k
def baski():
    m = trimesh.util.concatenate([levha, ayak])
    T = np.eye(4); T[:3, :3] = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]])
    m.apply_transform(T); m.apply_translation(-m.bounds[0]); return m

if __name__ == '__main__':
    baski().export(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'numara-standi.stl'))
    print(f'A={A.round(1)} L={L:.1f} halka x[{R0:.1f},{R1:.1f}] rampa {RAMPA:.1f}  levha={levha.volume/1000:.1f} ayak={ayak.volume/1000:.1f} cm3 suyolu {levha.is_watertight} {ayak.is_watertight}')
    print('açı:çarpışma ' + ' '.join(f'{a:+d}:{kesisim(levha, poz(ayak, a)):.1f}' for a in (8, 6, 4, 3, 2, 0, -10, -25, -40, -45, -50)))
