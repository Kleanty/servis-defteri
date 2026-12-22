#!/usr/bin/env python3
"""Araç kayıtlarında "karışma izi" arayan SALT OKUNUR denetim (veritabanı mode=ro açılır, hiçbir şey değiştirmez).

Kullanım: python scripts/arac_kontrol.py [veritabani_yolu]
Çıkış kodu: 0 = karışma izi yok, 1 = incelenmesi gereken konu var, 2 = veritabanı açılamadı."""
import os, re, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, utf8_cikti

KM_GERI = 50           # son iş emri km'si bundan fazla geri giderse "km geriye gitmiş" sayılır
PLAKA_RE = re.compile(r'^(0[1-9]|[1-7][0-9]|8[01])[A-Z]{1,3}[0-9]{2,4}$')
_TR = str.maketrans('İıŞşÇçĞğÖöÜü', 'IiSsCcGgOoUu')


def _norm(p): return re.sub(r'[^0-9A-Z]', '', str(p or '').translate(_TR).upper())
def _goster(p): return str(p or '')


def ac(yol):
    c = sqlite3.connect('file:%s?mode=ro' % yol.replace('\\', '/').replace('?', '%3F').replace('#', '%23'), uri=True, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def tara(c):
    """[(baslik, [satırlar], inceleme_mi)] döndürür. inceleme_mi=False -> yalnızca bilgi."""
    r = []
    araclar = c.execute('SELECT id,plaka,qr_token,kilometre FROM araclar').fetchall()

    tek = {}
    for a in araclar: tek.setdefault((a['qr_token'] or '').strip(), []).append(a)
    bos = tek.pop('', [])
    satir = ['QR kimliği BOŞ: %s' % ', '.join(_goster(a['plaka']) for a in bos)] if bos else []
    satir += ['Aynı QR kimliği: %s' % ', '.join(_goster(a['plaka']) for a in v) for v in tek.values() if len(v) > 1]
    r.append(('1) Aynı veya boş QR kimliği', satir, True))

    grup = {}
    for a in araclar: grup.setdefault(_norm(a['plaka']), []).append(a['plaka'])
    satir = ['Aynı plaka farklı yazımlarla: %s' % ' | '.join(map(_goster, v)) for v in grup.values() if len(v) > 1]
    r.append(('2a) Aynı plakanın farklı yazımları', satir, True))
    r.append(('2b) Standart dışı plaka biçimi (özel/yabancı olabilir)',
              ['%s' % _goster(a['plaka']) for a in araclar if not PLAKA_RE.match(_norm(a['plaka']))], False))

    satir = []
    sira = {}
    for i in c.execute("SELECT arac_id,giris_km,gelis_at,id FROM is_emirleri WHERE giris_km IS NOT NULL ORDER BY gelis_at,id"):
        sira.setdefault(i['arac_id'], []).append(i)
    plaka = {a['id']: a['plaka'] for a in araclar}
    for aid, liste in sira.items():
        for onceki, sonraki in zip(liste, liste[1:]):
            if onceki['giris_km'] - sonraki['giris_km'] > KM_GERI:
                satir.append('%s: %s km (%s) -> %s km (%s)' % (_goster(plaka.get(aid)), onceki['giris_km'], (onceki['gelis_at'] or '')[:10], sonraki['giris_km'], (sonraki['gelis_at'] or '')[:10]))
    r.append(('3) Km\'si %d\'den fazla geriye giden araçlar' % KM_GERI, satir, True))

    satir = ['%s: %d açık iş emri' % (_goster(a['plaka']), a['n']) for a in c.execute(
        "SELECT a.plaka,COUNT(*) n FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE i.durum!='Tamamlandı' GROUP BY i.arac_id HAVING n>1")]
    r.append(('4) Birden çok açık iş emri olan araçlar (bilgi)', satir, False))

    satir = ['İş emri #%s (%s)' % (i['id'], _goster(i['plaka'])) for i in c.execute(
        "SELECT i.id,a.plaka FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE i.notlar LIKE '%Önceki işlem:%'")]
    r.append(('5) "Önceki işlem:" notu olan iş emirleri (eski sürümlerden kalan kayıt; yeni sürüm bu notu yazmaz)', satir, True))

    satir = ['%s: %s' % (t['telefon'], ' | '.join(t['adlar'].split('\x1f'))) for t in c.execute(
        "SELECT telefon,COUNT(*) n,GROUP_CONCAT(ad_soyad,char(31)) adlar FROM musteriler WHERE COALESCE(telefon,'')!='' GROUP BY telefon HAVING n>1")]
    r.append(('6) Aynı telefona bağlı birden çok müşteri', satir, True))
    return r


def main(argv=None):
    utf8_cikti()
    argv = sys.argv[1:] if argv is None else argv
    yol = argv[0] if argv else os.path.join(KOK, 'data', 'servis.db')
    if not os.path.exists(yol):
        print('Veritabanı bulunamadı: %s' % yol); return 2
    try:
        c = ac(yol)
        try: sonuc = tara(c)
        finally: c.close()
    except sqlite3.Error as e:
        print('Veritabanı okunamadı: %s' % e); return 2
    incelenecek = 0
    print('Araç kayıtları denetimi (salt okunur; hiçbir şey değiştirilmez)\n')
    for baslik, satirlar, inceleme in sonuc:
        print(('[!] ' if satirlar and inceleme else '[ ] ' if not satirlar else '[i] ') + baslik + (': temiz' if not satirlar else ' (%d)' % len(satirlar)))
        for s in satirlar[:30]: print('      ' + s)
        if len(satirlar) > 30: print('      ... ve %d tane daha' % (len(satirlar) - 30))
        if satirlar and inceleme: incelenecek += 1
    print()
    if incelenecek: print('%d konu incelenmeli.' % incelenecek); return 1
    print('Karışma izi bulunmadı.'); return 0


if __name__ == '__main__': sys.exit(main())
