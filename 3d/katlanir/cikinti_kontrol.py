"""Katman katman havada kalan (destek isteyecek) bölgeleri arar. Kullanım: python3 cikinti_kontrol.py"""
import numpy as np, trimesh, sys
from shapely.ops import unary_union
import numara_standi as t
m = trimesh.util.concatenate([t.levha, t.ayak])
T = np.array([[0,1,0,0],[0,0,1,0],[1,0,0,0],[0,0,0,1]], float)
def kesit(x):
    s = m.section(plane_origin=[x,0,0], plane_normal=[1,0,0])
    if s is None: return None
    p,_ = s.to_planar(to_2D=T, check=False)
    from shapely.geometry import Polygon
    g = None
    for loop in p.discrete:
        if len(loop) < 3: continue
        q = Polygon(loop).buffer(0)
        g = q if g is None else g.symmetric_difference(q)
    return g
H = 0.4; D = H*1.0 + 0.05
prev = None; rows = []
xs = np.arange(0.2, t.XP1-0.1, H)
for x in xs:
    cur = kesit(x)
    if cur is None: prev=None; continue
    if prev is not None:
        asma = cur.difference(prev.buffer(D))
        if asma.area > 0.3: rows.append((round(x,1), round(asma.area,1), tuple(round(v,1) for v in asma.bounds)))
    else:
        rows.append((round(x,1),'ilk katman',cur.area))
    prev = cur
print('havada kalan bölge olan katmanlar:')
for r in rows: print(r)
