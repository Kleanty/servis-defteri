#!/usr/bin/env python3
"""Linux: etiketi `servisyedek` olan USB belleği bağlar, yedeği kopyalatır, güvenle çıkarır. ROOT olarak çalışır
(udev bellek takılınca ve gece yedeği sonrası systemd başlatır). Başka etiketli hiçbir belleğe dokunmaz.

  usb_yedek.py --kullanici ad [--hazir]   bağla -> (yeni yedek al) -> kopyala -> eşitle -> çıkar
        --hazir : yeni yedek ALMA, en yeni yerel yedeği kopyala (gece zamanlayıcısı kendi yedeğini zaten aldı)
  usb_yedek.py --baglan                   belleği /run/servis-yedek-usb altına bağlar (geri yükleme için), yolu yazar
  usb_yedek.py --ayir                     --baglan ile bağlanan belleği çıkarır
  usb_yedek.py --bekleyen                 etiketi tutan bellek TAKILI ama bağlı DEĞİLSE çıkış kodu 0, değilse 1"""
import argparse, fcntl, os, pwd, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, env_yukle, utf8_cikti
import yedek

NOKTA = '/run/servis-yedek-usb'
KILIT = '/run/servis-yedek-usb.lock'
OZEL_SAHIPLI = ('vfat', 'exfat', 'ntfs', 'ntfs3', 'fuseblk')       # bu dosya sistemlerinde sahip bağlama anında verilir


KUL = ''


def _log(m):
    yedek._log(KOK, 'USB: ' + m); print(m)
    try:
        u = pwd.getpwnam(KUL); os.chown(os.path.join(KOK, 'data', 'yedek.log'), u.pw_uid, u.pw_gid)       # root yazdı: dosya kullanıcıya ait kalsın
    except (KeyError, OSError): pass


def _calistir(kmd, **kw):
    return subprocess.run(kmd, capture_output=True, text=True, timeout=kw.pop('timeout', 120), **kw)


def _fstype(dev):
    p = _calistir(['lsblk', '-no', 'FSTYPE', dev]); return (p.stdout or '').strip().split('\n')[0]


def baglan(kullanici=None):
    """(aygıt, bağlantı_yolu, biz_bağladık_mı) ya da None."""
    dev, mp = yedek.linux_usb()
    if not dev: return None
    if mp: return dev, mp, False
    os.makedirs(NOKTA, exist_ok=True)
    secenek = 'nosuid,nodev,noexec'
    if kullanici and _fstype(dev) in OZEL_SAHIPLI:
        u = pwd.getpwnam(kullanici); secenek += ',uid=%d,gid=%d' % (u.pw_uid, u.pw_gid)
    p = _calistir(['mount', '-o', secenek, dev, NOKTA])
    if p.returncode != 0: _log('bağlanamadı (%s): %s' % (dev, (p.stderr or '').strip()[-200:])); return None
    return dev, NOKTA, True


def ayir(mp):
    _calistir(['sync'])
    p = _calistir(['umount', mp])
    if p.returncode != 0: _log('UYARI: bellek çıkarılamadı, sökmeden önce masaüstünden "Güvenle çıkar" kullan: ' + (p.stderr or '').strip()[-150:])
    else:
        try: os.rmdir(mp)
        except OSError: pass


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--kullanici'); ap.add_argument('--hazir', action='store_true')
    ap.add_argument('--baglan', action='store_true'); ap.add_argument('--ayir', action='store_true'); ap.add_argument('--bekleyen', action='store_true')
    a = ap.parse_args()
    env_yukle()
    if a.bekleyen:
        dev, mp = yedek.linux_usb(); return 0 if dev and not mp else 1
    if os.geteuid() != 0: print('Bu komut root ister (sudo ile çalıştır).'); return 2
    if a.ayir:
        if os.path.ismount(NOKTA): ayir(NOKTA)
        return 0
    global KUL
    kul = KUL = a.kullanici or os.environ.get('SUDO_USER') or ''
    kilit = open(KILIT, 'w'); fcntl.flock(kilit, fcntl.LOCK_EX)               # aynı anda tek iş (udev birden çok olay yollayabilir)
    r = baglan(kul or None)
    if not r:
        if not a.baglan: print('servisyedek etiketli USB bellek takılı değil (ya da bağlanamadı): atlandı.')
        return 0 if not yedek.linux_usb()[0] else 1
    dev, mp, biz = r
    if a.baglan: print(mp); return 0
    try:
        hedef = os.path.join(mp, 'ServisDefteriYedek'); os.makedirs(hedef, exist_ok=True)
        if kul:
            try: u = pwd.getpwnam(kul); os.chown(hedef, u.pw_uid, u.pw_gid)
            except (KeyError, OSError): pass
        py = sys.executable
        kmd = [py, os.path.join(KOK, 'scripts', 'yedek.py')] + (['--usb-kopya'] if a.hazir else [])
        ortam = dict(os.environ, USB_YEDEK_YOLU=mp)
        if kul: kmd = ['runuser', '-u', kul, '--', 'env', 'USB_YEDEK_YOLU=' + mp] + kmd       # dosyalar kullanıcıya ait kalsın
        p = subprocess.run(kmd, cwd=KOK, env=ortam, capture_output=True, text=True, timeout=1800)
        if p.returncode != 0: _log('yedek betiği hata verdi: ' + (p.stderr or p.stdout or '').strip()[-300:]); return 1
        _log('tamam: ' + dev)
    finally:
        if biz: ayir(mp)
    return 0


if __name__ == '__main__':
    utf8_cikti(); sys.exit(main())
