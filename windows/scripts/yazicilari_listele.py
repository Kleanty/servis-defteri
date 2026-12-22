#!/usr/bin/env python3
"""Windows'taki yazıcıları listeler ve uygulamanın etiket için hangisini seçeceğini gösterir.
  python scripts/yazicilari_listele.py          yalnızca listeler
  python scripts/yazicilari_listele.py --sec    listeler, numara ile etiket yazıcısını seçtirir ve .env'e (ETIKET_YAZICI_ADI) yazar
Çıkış kodu: 10 = yeni yazıcı seçildi (uygulama yeniden başlatılmalı), 0 = değişiklik yok."""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, env_yaz, env_yukle, utf8_cikti
utf8_cikti(); env_yukle(); sys.path.insert(0, os.path.join(KOK, 'app'))
import etiket_yazici as EY

IPUCU_ANAHTAR = ('xp-470', 'xp470', 'xp-dt', 'xprinter', 'etiket', 'label')


def temel_ad(ad):
    """'Xprinter XP-470B (Kopya 1)' -> 'Xprinter XP-470B' (Windows ayni yaziciyi ikinci kez kurunca ' (Kopya N)' ekler)."""
    return re.sub(r'\s*\((?:kopya|copy)\s*\d+\)\s*$', '', ad, flags=re.I)


def ayrintilar(w):
    """{ad: (port, cevrimdisi_mi)}; alinamazsa bos (yalniz bilgi amacli)."""
    sonuc = {}
    try:
        for p in w.EnumPrinters(w.PRINTER_ENUM_LOCAL | w.PRINTER_ENUM_CONNECTIONS, None, 2):
            durum = p.get('Status', 0) & (w.PRINTER_STATUS_OFFLINE | w.PRINTER_STATUS_NOT_AVAILABLE)
            sonuc[p['pPrinterName']] = (p.get('pPortName', ''), bool(durum or (p.get('Attributes', 0) & w.PRINTER_ATTRIBUTE_WORK_OFFLINE)))
    except Exception:                        # noqa: BLE001
        pass
    return sonuc


def listele(w, liste, secilen):
    ay = ayrintilar(w); kopyalar = {}
    for p in liste: kopyalar.setdefault(temel_ad(p).lower(), []).append(p)
    print('Bu bilgisayardaki yazicilar:')
    for i, p in enumerate(liste, 1):
        port, kapali = ay.get(p, ('', False))
        notlar = [n for n in (('port ' + port) if port else '', 'CEVRIMDISI' if kapali else '', 'etiket yazicisi olabilir' if any(a in p.lower() for a in IPUCU_ANAHTAR) else '') if n]
        print('  %s %2d) %s%s' % ('>>' if p == secilen else '  ', i, p, ('   [' + ', '.join(notlar) + ']') if notlar else ''))
    if any(len(v) > 1 for v in kopyalar.values()):
        print('\nNOT: Ayni yazicinin birden fazla kaydi var ("Kopya N"). Hangisi dogru bilmiyorsan: CEVRIMDISI olmayani ve kablonun takili oldugu porta (USB...) bagli olani sec;')
        print('     kullanilmayan kaydi Windows Ayarlar > Yazicilar ve tarayicilar bolumunden kaldirabilirsin.')


def sec(liste):
    try: c = input('\nEtiket (barkod) yazicisinin NUMARASI (Enter = degistirme): ').strip()
    except EOFError: return 0
    if not c: return 0
    if not (c.isdigit() and 1 <= int(c) <= len(liste)): print('Gecersiz numara; hicbir sey degismedi.'); return 0
    ad = liste[int(c) - 1]; env_yaz('ETIKET_YAZICI_ADI', ad); os.environ['ETIKET_YAZICI_ADI'] = ad
    print('Etiket yazicisi kaydedildi: ' + ad); return 10


def main():
    w = EY._win_modul()
    if w is None: sys.exit('Bu arac Windows icindir (pywin32 gerekir).')
    liste = EY._win_yazicilar(w); hedef, hata = EY._win_ara()
    listele(w, liste, hedef)
    if hedef: print('\nEtiketler su yaziciya gidecek: ' + hedef)
    elif hata: print('\nETIKET YAZICISI BELIRSIZ: ' + hata)
    else: print('\nEtiket yazicisi BULUNAMADI (yazici adinda XP-470, Xprinter, Etiket veya Label gecmiyor).')
    return sec(liste) if '--sec' in sys.argv else 0


if __name__ == '__main__':
    sys.exit(main())
