"""Ortak yardımcılar: klasör yolu ve .env okuma (Windows'ta systemd'nin EnvironmentFile işini yapar)."""
import os, re, sys

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def env_yukle(yol=None):
    """KOK/.env dosyasını okuyup ortam değişkeni yapar. Gerçek ortam değişkenleri önceliklidir.
    Biçim: ANAHTAR=değer (satır başı # yorumdur; değerin yanına yorum yazma)."""
    yol = yol or os.path.join(KOK, '.env')
    try:
        with open(yol, encoding='utf-8-sig') as f: satirlar = f.read().splitlines()
    except OSError:
        return 0
    n = 0
    for s in satirlar:
        s = s.strip()
        if not s or s.startswith('#') or '=' not in s: continue
        k, v = s.split('=', 1); k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'': v = v[1:-1]
        if k and k not in os.environ: os.environ[k] = v; n += 1
    return n


def utf8_cikti():
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding='utf-8', errors='replace')
        except Exception: pass              # noqa: BLE001 - pythonw'de stdout yoktur


def env_oku(anahtar, kok=None):
    """KOK/.env içindeki ANAHTAR değerini döndürür (yoksa boş metin)."""
    try:
        with open(os.path.join(kok or KOK, '.env'), encoding='utf-8-sig') as f: metin = f.read()
    except OSError:
        return ''
    m = re.search(r'(?m)^[ \t]*' + re.escape(anahtar) + r'[ \t]*=(.*)$', metin)
    d = m.group(1).strip() if m else ''
    return d[1:-1] if len(d) >= 2 and d[0] == d[-1] and d[0] in '"\'' else d


def env_yaz(anahtar, deger, kok=None):
    """KOK/.env içinde ANAHTAR=değer satırını günceller; yoksa sona ekler. Dosya YERİNDE yazılır (Windows'ta erişim izinleri korunur),
    satır sonu stili (LF/CRLF) korunur. Değerdeki satır sonları temizlenir."""
    if not re.fullmatch(r'[A-Z][A-Z0-9_]{2,}', anahtar): raise ValueError('geçersiz ayar adı: %r' % anahtar)
    yol = os.path.join(kok or KOK, '.env'); d = re.sub(r'[\r\n]+', ' ', str(deger)).strip()
    try:
        with open(yol, encoding='utf-8-sig', newline='') as f: metin = f.read()
    except FileNotFoundError:
        metin = ''
    nl = '\r\n' if '\r\n' in metin else '\n'
    kalip = re.compile(r'^[ \t]*' + re.escape(anahtar) + r'[ \t]*=[^\r\n]*', re.M)
    satir = anahtar + '=' + d
    yeni = kalip.sub(lambda m: satir, metin, count=1) if kalip.search(metin) else (metin.rstrip('\r\n') + nl if metin.strip() else '') + satir + nl
    with open(yol, 'w', encoding='utf-8', newline='') as f: f.write(yeni)


def hata_kaydet(kaynak, mesaj):
    """Arka plan betiklerinin (yedek, USB, sunucu başlatıcı) hatalarını data/hatalar.log'a yazar; uygulama ile aynı dosya.
    Kayıt yazılamazsa sessizce geçer (asıl işi bozmaz). Şifre/anahtar yazma."""
    import time
    try:
        yol = os.path.join(KOK, 'data', 'hatalar.log'); os.makedirs(os.path.dirname(yol), exist_ok=True)
        if os.path.exists(yol) and os.path.getsize(yol) > 1_000_000: os.replace(yol, yol + '.1')
        with open(yol, 'a', encoding='utf-8') as f: f.write('%s ERROR [%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), kaynak, str(mesaj).rstrip()))
    except OSError: pass
