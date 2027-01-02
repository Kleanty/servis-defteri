#!/usr/bin/env python3
"""Takılı USB yazıcıları listeler (yazıcı sınıfı 07 arayüzü olan aygıtlar). Root ve ek paket gerekmez (/sys okunur).
  yazicilari_listele.py            insan okuyabilir liste
  yazicilari_listele.py --satirlar  'vid:pid<TAB>ad' satırları (kurulum betiği kullanır)"""
import glob, sys


def oku(yol):
    try:
        with open(yol, encoding='utf-8', errors='replace') as f: return f.read().strip()
    except OSError:
        return ''


def yazicilar():
    sonuc = []
    for d in sorted(glob.glob('/sys/bus/usb/devices/*')):
        vid, pid = oku(d + '/idVendor'), oku(d + '/idProduct')
        if not vid or not pid: continue
        arayuzler = glob.glob(d + '/*:*/bInterfaceClass') + glob.glob(d + '/bInterfaceClass')
        if not any(oku(a).lower() == '07' for a in arayuzler): continue
        ad = (oku(d + '/manufacturer') + ' ' + oku(d + '/product')).strip() or 'bilinmeyen yazıcı'
        sonuc.append(('%s:%s' % (vid, pid), ad))
    return sonuc


if __name__ == '__main__':
    liste = yazicilar()
    if '--satirlar' in sys.argv:
        for k, ad in liste: print('%s\t%s' % (k, ad))
    elif liste:
        print('Takılı USB yazıcılar:')
        for i, (k, ad) in enumerate(liste, 1): print('  %d) %s  (USB %s)' % (i, ad, k))
        print('Etiket yazıcısını .env içinde ETIKET_USB_ID=<vid:pid> olarak ver (kurulum bunu sorar).')
    else:
        print('Takılı USB yazıcı bulunamadı. Yazıcıyı tak, aç ve tekrar dene.')
