import ipaddress
import os
import secrets
import time
from urllib.parse import urlparse

from flask import abort, request, session




# Ayar hiç yazılmamışsa yalnızca aynı bilgisayardaki (loopback) vekil güvenilir kabul edilir
# (Cloudflare Tunnel / yerel nginx). İnternetten gelen istemci loopback adresiyle bağlanamaz.
# Tamamen kapatmak için .env'e boş `TRUSTED_PROXY_IPS=` yaz.
VARSAYILAN_GUVENILIR_VEKIL = '127.0.0.1,::1'


def _trusted_proxy(remote_addr):
    configured = os.environ.get('TRUSTED_PROXY_IPS')
    if configured is None:
        configured = VARSAYILAN_GUVENILIR_VEKIL
    configured = configured.strip()
    if not configured or not remote_addr:
        return False
    try:
        remote = ipaddress.ip_address(remote_addr)
        networks = [
            ipaddress.ip_network(value.strip(), strict=False)
            for value in configured.split(',')
            if value.strip()
        ]
    except ValueError:
        return False
    return any(remote in network for network in networks)


def client_ip():
    remote_addr = request.remote_addr or 'bilinmeyen'
    if not _trusted_proxy(remote_addr):
        return remote_addr

    # 1) X-Forwarded-For (nginx/Caddy/Cloudflare): sağdan başlayıp güvenilen vekil adreslerini atla;
    #    ilk güvenilmeyen adres gerçek istemcidir (istemcinin kendi yazdığı sahte değerler solda kalır).
    for part in reversed(request.headers.get('X-Forwarded-For', '').split(',')):
        part = part.strip()
        if not part:
            continue
        try:
            addr = str(ipaddress.ip_address(part))
        except ValueError:
            break
        if _trusted_proxy(addr):
            continue
        return addr
    # 2) Cloudflare Tunnel doğrudan CF-Connecting-IP veriyorsa
    forwarded_ip = request.headers.get('CF-Connecting-IP', '').strip()
    if not forwarded_ip:
        return remote_addr
    try:
        return str(ipaddress.ip_address(forwarded_ip))
    except ValueError:
        return remote_addr


def limit_anahtari(ip):
    """Deneme sınırı için sayaç anahtarı: IPv4 olduğu gibi, IPv6 /64 ağına indirgenir (aynı /64 içinde adres değiştirerek sınır aşılamasın).
    Günlük ve hareket kaydı gerçek adresi tutmaya devam eder."""
    try:
        a = ipaddress.ip_address(str(ip))
        return str(ipaddress.ip_network(f'{a}/64', strict=False)) if a.version == 6 else str(a)
    except ValueError:
        return str(ip)


def request_scheme():
    if not _trusted_proxy(request.remote_addr):
        return request.scheme
    forwarded_scheme = request.headers.get('X-Forwarded-Proto', '').split(',')[0].strip().lower()
    return forwarded_scheme if forwarded_scheme in ('http', 'https') else request.scheme


LOGIN_LIMIT, LOGIN_PENCERE_SN = 5, 60


def reserve_login_attempt(db, ip):
    """Giriş denemesi hakkını ATOMİK olarak ayırır: True = deneme yapılabilir (hak harcandı), False = sınırı aştı.
    Kayıtlar SQLite'ta tutulur: yeniden başlatmayla ya da birden çok süreçle/iş parçacığıyla sıfırlanmaz ve paralel istekler
    "önce say, sonra yaz" aralığından sızamaz. Şifre doğrulanmadan ÖNCE çağrılır; başarılı girişte clear_failed_attempts siler."""
    simdi = time.time()
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('DELETE FROM giris_deneme WHERE zaman<?', (simdi - LOGIN_PENCERE_SN,))
        if db.execute('SELECT COUNT(*) FROM giris_deneme WHERE ip=?', (ip,)).fetchone()[0] >= LOGIN_LIMIT:
            db.execute('COMMIT'); return False
        db.execute('INSERT INTO giris_deneme(ip,zaman) VALUES(?,?)', (ip, simdi))
        db.execute('COMMIT'); return True
    except BaseException:
        if db.in_transaction: db.execute('ROLLBACK')
        raise


def clear_failed_attempts(db, ip):
    db.execute('DELETE FROM giris_deneme WHERE ip=?', (ip,)); db.commit()


def request_origin_matches():
    origin = request.headers.get('Origin')
    referer = request.headers.get('Referer')
    if not origin and not referer:
        return True

    expected = {request.host.lower()}
    if _trusted_proxy(request.remote_addr):
        fwd = request.headers.get('X-Forwarded-Host', '').split(',')[0].strip().lower()
        if fwd:
            expected.add(fwd)
    expected.update(h.strip().lower() for h in os.environ.get('ALLOWED_HOSTS', '').split(',') if h.strip())
    for value in (origin, referer):
        if not value:
            continue
        # 'Origin: null' (gizlilik yönlendirmesi vb.) tek başına reddedilmez; CSRF jetonu zaten zorunludur.
        if value == origin and origin.strip().lower() == 'null':
            continue
        try:
            parsed = urlparse(value)
        except ValueError:
            return False
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            return False
        if parsed.netloc.lower() not in expected:
            return False
    return True


def csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_urlsafe(32)
    return session['csrf_token']


def csrf_protect():
    if request.method != 'POST' or request.path.startswith('/api/v1/'):
        return None
    if not request_origin_matches():
        abort(400)
    token = session.get('csrf_token')
    form_token = request.form.get('csrf_token') or request.headers.get('X-CSRF-Token')
    if not token or not form_token or not secrets.compare_digest(str(token).encode(), str(form_token).encode()):
        abort(400)
    return None
