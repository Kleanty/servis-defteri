import hashlib
import math
import re
import sys
import os
import secrets
import time

os.umask(0o077)

APP_DIR = os.path.dirname(os.path.abspath(__file__))          # <proje>/app (kod, şablon, statik dosyalar)
BASE_DIR = os.path.dirname(APP_DIR)                           # <proje> (.env ve data/ burada)


ISLETME_ANAHTARLARI = ('ISLETME_', 'ETIKET_', 'TELIF_', 'ACILIS_', 'KAPANIS_', 'HARITA_')


def _load_env():
    # data/isletme.env: işletme bilgileri ("Özelleştir" yazar); .env'deki aynı anahtarın üstüne geçer. .env: gizli/teknik ayarlar.
    _load_file(os.path.join(BASE_DIR, 'data', 'isletme.env'), True, ISLETME_ANAHTARLARI)      # yalnız işletme bilgisi anahtarları (PATH, GUNCELLEME_* vb. buradan girmez)
    _load_file(os.path.join(BASE_DIR, '.env'), False)


def _load_file(path, override, allowed=None):
    try:
        with open(path, encoding='utf-8-sig') as env_file:
            lines = env_file.read().splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
            value = value[1:-1]
        if allowed and not key.startswith(allowed):
            continue
        if key and (override or key not in os.environ):
            os.environ[key] = value


_load_env()

DB_PATH = os.path.join(BASE_DIR, 'data', 'servis.db')
BACKUP_DIR = os.path.join(BASE_DIR, 'data', 'yedekler')


def _load_secret_key():
    key = os.environ.get('SECRET_KEY', '').strip()
    if key:
        return key
    path = os.path.join(BASE_DIR, 'data', '.secret_key')
    try:
        if os.path.exists(path):
            for _ in range(10):
                with open(path) as secret_file:
                    key = secret_file.read().strip()
                if key:
                    return key
                time.sleep(0.1)
            os.remove(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        key = secrets.token_hex(32)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, key.encode())
        finally:
            os.close(fd)
        return key
    except FileExistsError:
        for _ in range(20):
            try:
                with open(path) as secret_file:
                    key = secret_file.read().strip()
                if key:
                    return key
            except OSError:
                pass
            time.sleep(0.1)
        return secrets.token_hex(32)
    except OSError:
        return secrets.token_hex(32)


SECRET_KEY = _load_secret_key()


def _hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600000)
    return f'pbkdf2_sha256$600000${salt.hex()}${digest.hex()}'


def _load_password_hash():
    path = os.path.join(BASE_DIR, 'data', '.password_hash')
    try:
        if os.path.exists(path):
            with open(path) as hash_file:
                password_hash = hash_file.read().strip()
            if password_hash.count('$') == 3:
                return password_hash
    except OSError:
        pass
    password_hash = os.environ.get('APP_PASSWORD_HASH', '').strip()
    if password_hash.count('$') == 3:
        return password_hash
    password = secrets.token_urlsafe(12)
    password_hash = _hash_password(password)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        for target, content in (
            (path, password_hash),
            (
                os.path.join(BASE_DIR, 'data', 'ILK_SIFRE.txt'),
                'İlk giriş şifresi: ' + password + '\nGirdikten sonra şifreni değiştir (python sifre_degistir.py) ve bu dosyayı sil.\n',
            ),
        ):
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                os.write(fd, content.encode())
            finally:
                os.close(fd)
    except OSError:
        pass
    try:
        print(
            f'\n*** İLK KURULUM: yönetici şifresi (bir kez gösterilir): {password}\n'
            '*** Değiştirmek için: python scripts/sifre_degistir.py\n',
            flush=True,
        )
    except UnicodeEncodeError:      # konsol UTF-8 değilse (ör. eski kod sayfası) başlatma çökmesin; şifre ILK_SIFRE.txt'de
        print('\n*** ILK KURULUM: yonetici sifresi (bir kez gosterilir): %s\n' % password, flush=True)
    return password_hash


APP_PASSWORD_HASH = _load_password_hash()

# ---- Güvenli sayısal ayarlar: .env'e yanlış değer yazılınca uygulama AÇILMAMALI; açık uyarı verip varsayılana döner ----
AYAR_UYARILARI = []          # açılışta toplanan uyarılar (ayar_kontrol.py ve günlük bunları gösterir)


def _ayar_uyar(mesaj):
    AYAR_UYARILARI.append(mesaj)
    try: print('AYAR UYARISI: ' + mesaj, file=sys.stderr, flush=True)
    except (OSError, ValueError): pass


def env_sayi(ad, varsayilan, alt=None, ust=None, tam=False):
    """Ortam değişkenini sayıya çevirir. Boşsa varsayılan (uyarısız). Metin, inf/nan, ondalıklı (tam=True iken) ya da
    [alt, ust] dışı değerde UYARI yazıp varsayılanı döner; asla exception atmaz. Virgül ondalık ayracı kabul edilir."""
    ham = os.environ.get(ad)
    if ham is None or not ham.strip(): return varsayilan
    try:
        try: d = float(ham.strip().replace(',', '.'))
        except ValueError: raise ValueError('sayı değil') from None
        if not math.isfinite(d): raise ValueError('sonlu sayı değil')
        if tam:
            if d != int(d): raise ValueError('tam sayı olmalı')
            d = int(d)
        if (alt is not None and d < alt) or (ust is not None and d > ust): raise ValueError('izin verilen aralık dışında')
    except (ValueError, OverflowError) as e:
        aralik = '' if alt is None and ust is None else ' (geçerli aralık: %s-%s)' % (alt if alt is not None else '', ust if ust is not None else '')
        _ayar_uyar('%s=%r geçersiz (%s)%s; varsayılan kullanılıyor: %s' % (ad, ham.strip()[:40], e, aralik, varsayilan))
        return varsayilan
    return d


def port_oku(ortam=None):
    """(port, hata): DINLE_PORT, yoksa PORT, yoksa 5000. Değer yazılmış ama 1-65535 tam sayı değilse hata metni döner
    (sessizce 5000'e düşülmez: yanlış porttan açılan servis, tünelin/vekilin baktığı yerden farklı olurdu)."""
    ortam = os.environ if ortam is None else ortam
    ad, ham = next(((a, ortam.get(a)) for a in ('DINLE_PORT', 'PORT') if (ortam.get(a) or '').strip()), (None, None))
    if ad is None: return 5000, None
    ham = ham.strip()
    if not re.fullmatch(r'[0-9]{1,5}', ham) or not 1 <= int(ham) <= 65535:
        return None, '%s=%r geçersiz: port 1 ile 65535 arasında bir TAM SAYI olmalı (örnek: 5000). .env dosyasını düzeltip tekrar başlat.' % (ad, ham[:40])
    return int(ham), None

