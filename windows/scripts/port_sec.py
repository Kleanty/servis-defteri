#!/usr/bin/env python3
"""Kurulumda uygulamanın dinleyeceği portu seçer: .env'deki port (yoksa 5000) başka bir program tarafından kullanılıyorsa
boş bir port bulup .env'e DINLE_PORT olarak yazar. Başka ayarlara dokunmaz. Windows ve Linux'ta aynı dosya.

Kurulum betikleri bunu uygulama BAŞLAMADAN önce çalıştırır (eski kopya durdurulmuş olmalı; yoksa kendi eski kopyası "dolu" sayılır).
Çıktı: açıklamalar stderr'e; stdout'a yalnızca son satır:  PORT=<seçilen port>
Kullanım:  python port_sec.py [--sadece-bak]      (--sadece-bak: .env'i değiştirmez)"""
import errno, os, socket, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, env_oku, env_yaz, utf8_cikti

ARALIK = range(5001, 5100)                       # 5000 doluysa sırayla bunlar denenir; hiçbiri boş değilse işletim sisteminin verdiği boş port
_DOLU = {errno.EADDRINUSE, errno.EACCES, 10048, 10013}      # 10048/10013: Windows (kullanımda / izinsiz ya da ayrılmış aralık)


def port_bos_mu(port, adres='127.0.0.1'):
    """Port bu adreste VE yerel döngüde (127.0.0.1 ile ::1) boş mu? ::1'i de bakıyoruz: başka bir program yalnızca IPv6'da dinliyorsa
    tarayıcıdaki 'localhost' o programa gider, bizim uygulamaya değil."""
    adresler = [(socket.AF_INET, '127.0.0.1'), (socket.AF_INET6, '::1')]
    if adres not in ('127.0.0.1', 'localhost', '::1', ''): adresler.insert(0, (socket.AF_INET6 if ':' in adres else socket.AF_INET, adres))
    for aile, a in adresler:
        try: s = socket.socket(aile, socket.SOCK_STREAM)
        except OSError: continue                 # bu bilgisayarda IPv6 yok: sorun değil
        try:
            if os.name != 'nt': s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)     # Linux: yeni kapanmış port "dolu" görünmesin (Windows'ta bu ayar başkasının portunu çalar)
            s.bind((a, port))
        except OSError as e:
            if e.errno in _DOLU: return False
            if a == '127.0.0.1' or aile == socket.AF_INET: return False       # IPv4 döngüsü bağlanamıyorsa uygulama da açılamaz
        finally: s.close()
    return True


def istenen_port():
    """(port, gecerli_mi). Sıra: DINLE_PORT, PORT, 5000 (config.port_oku ile aynı)."""
    for a in ('DINLE_PORT', 'PORT'):
        ham = (os.environ.get(a) or env_oku(a)).strip()
        if ham:
            return (int(ham), True) if ham.isascii() and ham.isdigit() and 1 <= int(ham) <= 65535 else (5000, False)
    return 5000, True


def sec(yaz=True):
    adres = (os.environ.get('DINLE_ADRES') or env_oku('DINLE_ADRES') or '127.0.0.1').strip()
    adres = '' if adres in ('0.0.0.0', '::') else adres
    port, gecerli = istenen_port()
    if gecerli and port_bos_mu(port, adres): return port, None
    sebep = f'.env içindeki port ({port}) geçerli değil' if not gecerli else f'{port} numaralı port başka bir program tarafından kullanılıyor'
    for p in ARALIK:
        if p != port and port_bos_mu(p, adres):
            yeni = p; break
    else:
        s = socket.socket(); s.bind(('127.0.0.1', 0)); yeni = s.getsockname()[1]; s.close()
    return yeni, sebep


def main(argv=None):
    utf8_cikti()
    a = set(argv if argv is not None else sys.argv[1:])
    port, sebep = sec()
    if sebep:
        if '--sadece-bak' not in a: env_yaz('DINLE_PORT', str(port), KOK)
        print(f'   {sebep}; uygulama {port} portuna kuruldu. Adres: http://localhost:{port}', file=sys.stderr)
        print(f'   (Alan adı / tünel bu bilgisayardaki uygulamaya bağlanıyorsa onu da {port} portuna yönlendir.)', file=sys.stderr)
    print(f'PORT={port}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
