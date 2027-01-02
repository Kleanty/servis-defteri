#!/usr/bin/env python3
"""Servis Defteri otomatik güncelleme (GitHub Releases'ten). Windows ve Linux/Raspberry Pi'da aynı dosya.

Her dükkanın KENDİ verisi (data/ klasörü, .env) güncellemede ASLA ezilmez; yalnızca program dosyaları yenilenir.
Dükkana özel her şey .env ve data/ içindedir; dükkan başına ayrı kod kopyası tutulmaz.

Kullanım:
  guncelle.py                 yalnızca bakar: yeni sürüm var mı? (hiçbir şeyi değiştirmez)
  guncelle.py --uygula        yeni sürüm varsa kurar (yedek -> kopyala -> yeniden başlat -> sağlık kontrolü; olmazsa otomatik geri alır)
  guncelle.py --otomatik      zamanlayıcının kullandığı mod: .env'de GUNCELLEME_OTOMATIK=1 ise --uygula, değilse yalnızca bakar
  guncelle.py --geri-al       son güncellemeyi elle geri alır (program dosyaları; veri için bkz. ekrandaki not)
  guncelle.py --durum         son kontrol/güncelleme sonucunu gösterir
  guncelle.py --ac / --kapat  "sürekli güncel kalsın" ayarını .env'e yazar (açık/kapalı)
  guncelle.py --soru          kurulumda sorar (e/H; Enter = hayır); .env'de bu ayar daha önce yazılmışsa sormaz. --evet: sormadan açar

.env ayarları:
  GUNCELLEME_DEPO=sahip/depo  (ör. ahmettaner/servis-defteri). Boşsa güncelleme KAPALI.
  GUNCELLEME_OTOMATIK=1       (varsayılan 1) 0 ise zamanlayıcı yalnızca kontrol eder, kurmaz.
  GUNCELLEME_SURUM=1.2.0      (isteğe bağlı) bu dükkanı belirli bir sürümde SABİTLER; boşsa her zaman en yeni sürüm.
"""
import http.client, json, os, re, shutil, signal, sqlite3, subprocess, sys, tempfile, time, urllib.error, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, env_yukle, env_yaz, env_oku, utf8_cikti

PAKET = 'windows' if os.name == 'nt' else 'linux'            # zip içinde hangi alt klasör bu makineye uygun
API_TABAN = os.environ.get('GUNCELLEME_API_TABAN', 'https://api.github.com')   # yalnızca testte değiştirilir
VARSAYILAN_DEPO = 'Kleanty/servis-defteri'                      # kurulumda "sürekli güncel kalsın" denince yazılan depo
DOKUNMA = {'data', 'venv', '.git', '.env'}                   # kök seviyesinde asla yazılmayan/silinmeyen öğeler
MAX_ZIP = 120 * 1024 * 1024                                  # indirilecek zip için üst sınır (bozuk/kötü niyetli dosyaya karşı)
GUNCELLEME_DIZIN = os.path.join(KOK, 'data', 'guncelleme')
DURUM_DOSYA = os.path.join(GUNCELLEME_DIZIN, 'durum.json')
SON_DOSYA = os.path.join(GUNCELLEME_DIZIN, 'son_guncelleme.json')
BASARISIZ_DOSYA = os.path.join(GUNCELLEME_DIZIN, 'basarisiz_surum.txt')       # geri alınan sürüm: otomatik güncelleme aynı sürümü her gece yeniden denemesin
LOG_DOSYA = os.path.join(GUNCELLEME_DIZIN, 'guncelleme.log')
KILIT = os.path.join(GUNCELLEME_DIZIN, 'kilit')


class GuncellemeHata(Exception):
    pass


def log(mesaj):
    satir = '%s  %s' % (time.strftime('%Y-%m-%d %H:%M:%S'), mesaj)
    print(satir, flush=True)
    try:
        os.makedirs(GUNCELLEME_DIZIN, exist_ok=True)
        if os.path.exists(LOG_DOSYA) and os.path.getsize(LOG_DOSYA) > 500_000: os.replace(LOG_DOSYA, LOG_DOSYA + '.eski')
        with open(LOG_DOSYA, 'a', encoding='utf-8') as f: f.write(satir + '\n')
    except OSError:
        pass


def durum_yaz(**kw):
    """Son sonucu data/guncelleme/durum.json'a yazar (panel ve --durum buradan okur)."""
    try:
        os.makedirs(GUNCELLEME_DIZIN, exist_ok=True)
        d = {}
        try:
            with open(DURUM_DOSYA, encoding='utf-8') as f: d = json.load(f)
        except (OSError, ValueError):
            pass
        d.update(kw); d['zaman'] = time.strftime('%Y-%m-%d %H:%M:%S')
        gecici = DURUM_DOSYA + '.tmp'
        with open(gecici, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(gecici, DURUM_DOSYA)
    except OSError:
        pass


# ---------- sürüm ----------
def yerel_surum():
    try:
        with open(os.path.join(KOK, 'VERSION'), encoding='utf-8-sig') as f: return f.read().strip() or '0.0.0'
    except OSError:
        return '0.0.0'


def surum_tuple(s):
    """'v1.2.3' / '1.2.3' -> (1,2,3). Geçersizse GuncellemeHata."""
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', (s or '').strip())
    if not m: raise GuncellemeHata('Sürüm numarası anlaşılamadı: %r (beklenen biçim 1.2.3)' % s)
    return tuple(int(x) for x in m.groups())


# ---------- ağ ----------
def _url_ac(url, limit):
    # Yalnızca GitHub'a (ya da testte yerel sunucuya) gidilir
    if not (url.startswith('https://') or url.startswith(API_TABAN)): raise GuncellemeHata('Güvenli olmayan adres reddedildi: ' + url)
    istek = urllib.request.Request(url, headers={'User-Agent': 'servis-defteri-guncelle', 'Accept': 'application/vnd.github+json'})
    try:
        yanit = urllib.request.urlopen(istek, timeout=30)
    except urllib.error.HTTPError as e:
        raise GuncellemeHata('GitHub %s döndü (%s). Depo adı doğru ve herkese açık mı? Sürüm yayınlanmış mı?' % (e.code, url))
    except (urllib.error.URLError, OSError) as e:
        raise GuncellemeHata('İnternete/GitHub\'a ulaşılamadı: %s' % e)
    try: veri = yanit.read(limit + 1)
    except (OSError, http.client.HTTPException) as e:
        raise GuncellemeHata('İndirme yarıda kesildi: %s' % e)
    if len(veri) > limit: raise GuncellemeHata('İndirilen dosya beklenenden büyük, iptal edildi.')
    bekle = yanit.headers.get('Content-Length', '')
    if bekle.isdigit() and len(veri) != int(bekle): raise GuncellemeHata('İndirme eksik kaldı (%d / %s bayt).' % (len(veri), bekle))
    return veri


def hedef_surum(depo, sabit):
    """GitHub'dan hedef sürümü bulur. sabit doluysa o sürüm, değilse en yeni yayın."""
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', depo or ''): raise GuncellemeHata('GUNCELLEME_DEPO "sahip/depo" biçiminde olmalı (şu an: %r)' % depo)
    yol = '/repos/%s/releases/tags/v%s' % (depo, sabit.lstrip('v')) if sabit else '/repos/%s/releases/latest' % depo
    try: j = json.loads(_url_ac(API_TABAN + yol, 2_000_000).decode('utf-8'))
    except ValueError: raise GuncellemeHata('GitHub yanıtı okunamadı (beklenmeyen biçim).')
    etiket = j.get('tag_name') or ''
    surum_tuple(etiket)
    if j.get('draft') or j.get('prerelease'): raise GuncellemeHata('%s taslak/ön sürüm, kurulmaz.' % etiket)
    if not j.get('zipball_url'): raise GuncellemeHata('Yayında indirilebilir kod yok.')
    return etiket.lstrip('v'), j['zipball_url']


# ---------- dosya işleri ----------
def _atla(rel):
    """Kök seviyesindeki korunan öğeleri ve __pycache__'i atlar."""
    parca = rel.replace('\\', '/').split('/')
    return parca[0] in DOKUNMA or '__pycache__' in parca


def satir_sonu_duzelt(klasor):
    """GitHub'dan inen dosyalarda satır sonu bozulmuş olabilir (Windows'ta commit'lenince LF'e çevrilir).
    .bat/.ps1 Windows'ta CRLF ister; .sh/servis/.service Linux'ta LF ister (CRLF "bad interpreter" hatası verir)."""
    for yol, _, adlar in os.walk(klasor):
        for a in adlar:
            ad = a.lower(); crlf = ad.endswith(('.bat', '.ps1')); lf = ad.endswith(('.sh', '.example', '.rules')) or ad == 'servis'
            if not (crlf or lf): continue
            p = os.path.join(yol, a)
            with open(p, 'rb') as f: v = f.read()
            if b'\0' in v: continue
            yeni = v.replace(b'\r\n', b'\n')
            if crlf: yeni = yeni.replace(b'\n', b'\r\n')
            if yeni != v:
                with open(p, 'wb') as f: f.write(yeni)


def zip_ac(zip_yol, hedef_klasor):
    try: return _zip_ac(zip_yol, hedef_klasor)
    except zipfile.BadZipFile: raise GuncellemeHata('İndirilen dosya bozuk (zip açılamadı); kurulmadı.')


def _zip_ac(zip_yol, hedef_klasor):
    """Zip'i güvenli açar (klasör dışına yazmayı engeller); Linux'ta çalıştırma izinlerini korur. Üst klasör adını döndürür."""
    kok_abs = os.path.abspath(hedef_klasor)
    with zipfile.ZipFile(zip_yol) as z:
        for bilgi in z.infolist():
            hedef = os.path.abspath(os.path.join(hedef_klasor, bilgi.filename))
            if hedef != kok_abs and not hedef.startswith(kok_abs + os.sep): raise GuncellemeHata('Zip içinde güvenli olmayan yol: ' + bilgi.filename)
            if bilgi.is_dir(): os.makedirs(hedef, exist_ok=True); continue
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            with z.open(bilgi) as k, open(hedef, 'wb') as h: shutil.copyfileobj(k, h)
            mod = (bilgi.external_attr >> 16) & 0o777
            if mod and os.name != 'nt':
                try: os.chmod(hedef, mod)
                except OSError: pass
    satir_sonu_duzelt(hedef_klasor)
    alt = [d for d in os.listdir(hedef_klasor) if os.path.isdir(os.path.join(hedef_klasor, d))]
    if len(alt) != 1: raise GuncellemeHata('Zip yapısı beklenenden farklı.')
    return os.path.join(hedef_klasor, alt[0])


def dosyalar(kok):
    for yol, dizinler, adlar in os.walk(kok):
        rel = os.path.relpath(yol, kok)
        if rel != '.' and _atla(rel): dizinler[:] = []; continue
        if rel == '.': dizinler[:] = [d for d in dizinler if d not in DOKUNMA and d != '__pycache__']
        for a in adlar:
            r = a if rel == '.' else os.path.join(rel, a)
            if not _atla(r): yield r


def kod_yedegi(zip_yol):
    """Şu anki program dosyalarını (data/venv/.env hariç) zip'e alır."""
    with zipfile.ZipFile(zip_yol, 'w', zipfile.ZIP_DEFLATED) as z:
        for r in dosyalar(KOK): z.write(os.path.join(KOK, r), r.replace('\\', '/'))


def db_yolu(): return os.path.join(KOK, 'data', 'servis.db')


def user_version():
    if not os.path.exists(db_yolu()): return None
    try:
        c = sqlite3.connect(db_yolu(), timeout=10)
        try: return c.execute('PRAGMA user_version').fetchone()[0]
        finally: c.close()
    except sqlite3.Error:
        return None


def db_yedegi(hedef):
    """Çalışan veritabanının tutarlı kopyasını alır (sqlite backup API; WAL'a karşı güvenli)."""
    if not os.path.exists(db_yolu()): return False
    kaynak = sqlite3.connect(db_yolu(), timeout=30); h = sqlite3.connect(hedef)
    try: kaynak.backup(h)
    finally: h.close(); kaynak.close()
    k = sqlite3.connect(hedef)
    try: ok = k.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally: k.close()
    if not ok: raise GuncellemeHata('Veritabanı yedeği doğrulanamadı; güncelleme başlatılmadı.')
    return True


def kopyala(yeni_kok, eklenen=None):
    """Yeni dosyaları yerine koyar. Daha önce olmayan dosyaların listesini döndürür (geri almada silinir).
    `eklenen` verilirse kopyalama ortada kesilse bile liste dolu kalır (geri alma hepsini temizleyebilsin).
    VERSION en SON kopyalanır: elektrik kesilir ya da süreç ölürse eski sürüm numarası kalır, ertesi gece güncelleme baştan uygulanır."""
    eklenen = [] if eklenen is None else eklenen
    st = os.stat(KOK); chown = os.name != 'nt' and hasattr(os, 'geteuid') and os.geteuid() == 0
    for r in sorted(dosyalar(yeni_kok), key=lambda x: x.replace('\\', '/') == 'VERSION'):
        kay = os.path.join(yeni_kok, r); hed = os.path.join(KOK, r)
        os.makedirs(os.path.dirname(hed), exist_ok=True)
        if not os.path.exists(hed): eklenen.append(r.replace('\\', '/'))
        gecici = hed + '.yeni'
        shutil.copy2(kay, gecici); os.replace(gecici, hed)
        if chown:
            try: os.chown(hed, st.st_uid, st.st_gid)
            except OSError: pass
    return eklenen


def kodu_geri_yukle(zip_yol, eklenen):
    with zipfile.ZipFile(zip_yol) as z:
        for bilgi in z.infolist():
            hed = os.path.join(KOK, bilgi.filename)
            os.makedirs(os.path.dirname(hed), exist_ok=True)
            with z.open(bilgi) as k, open(hed + '.geri', 'wb') as h: shutil.copyfileobj(k, h)
            mod = (bilgi.external_attr >> 16) & 0o777
            if mod and os.name != 'nt':
                try: os.chmod(hed + '.geri', mod)
                except OSError: pass
            os.replace(hed + '.geri', hed)
    for r in eklenen:                                         # güncellemenin eklediği yeni dosyalar kaldırılır
        try: os.remove(os.path.join(KOK, r))
        except OSError: pass


def pip_gerekli_mi(yeni_kok):
    def oku(p):
        try:
            with open(p, 'rb') as f: return f.read().replace(b'\r\n', b'\n').strip()
        except OSError: return b''
    return any(oku(os.path.join(KOK, d)) != oku(os.path.join(yeni_kok, d)) for d in ('requirements.txt', 'constraints.txt'))      # constraints.txt'te sabitlenen alt paketler de güncellenir


def venv_python():
    p = os.path.join(KOK, 'venv', 'Scripts' if os.name == 'nt' else 'bin', 'python.exe' if os.name == 'nt' else 'python')
    return p if os.path.exists(p) else sys.executable


def pip_kur():
    cmd = [venv_python(), '-m', 'pip', 'install', '--disable-pip-version-check', '-r', os.path.join(KOK, 'requirements.txt')]
    if os.path.exists(os.path.join(KOK, 'constraints.txt')): cmd += ['-c', os.path.join(KOK, 'constraints.txt')]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode != 0: raise GuncellemeHata('Gerekli paketler kurulamadı: ' + (r.stderr or r.stdout)[-400:])


def pip_dondur(dosya):
    """Kurulu paketlerin (pip freeze) listesini dosyaya yazar; geri almada eski paket sürümlerine dönmek için. Alınamazsa False."""
    try:
        r = subprocess.run([venv_python(), '-m', 'pip', 'freeze', '--disable-pip-version-check'], capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not r.stdout.strip(): return False
        with open(dosya, 'w', encoding='utf-8') as f: f.write(r.stdout)
        return True
    except (OSError, subprocess.SubprocessError): return False


def _pip_adlari(metin):
    """pip freeze çıktısındaki paket adları (küçük harf, '-' ile '_' aynı sayılır)."""
    adlar = set()
    for s in (metin or '').splitlines():
        s = s.strip()
        if not s or s.startswith(('#', '-')): continue
        ad = re.split(r'[=<>~!@\[;\s]', s, maxsplit=1)[0]
        if ad: adlar.add(re.sub(r'[-_.]+', '-', ad).lower())
    return adlar


def pip_geri_yukle(dosya):
    r = subprocess.run([venv_python(), '-m', 'pip', 'install', '--disable-pip-version-check', '-r', dosya], capture_output=True, text=True, timeout=900)
    if r.returncode != 0: raise GuncellemeHata('Eski paket sürümleri geri kurulamadı: ' + (r.stderr or r.stdout)[-400:])
    # Güncelleme sırasında eklenmiş, eski listede olmayan paketleri kaldır (ortam eski hâline birebir dönsün). Başarısız olursa geri alma bozulmaz.
    try:
        with open(dosya, encoding='utf-8') as fh: eski = _pip_adlari(fh.read())
        su = subprocess.run([venv_python(), '-m', 'pip', 'freeze', '--disable-pip-version-check'], capture_output=True, text=True, timeout=120)
        if su.returncode != 0 or not eski: return
        fazla = sorted(_pip_adlari(su.stdout) - eski - {'pip', 'setuptools', 'wheel'})
        if fazla: subprocess.run([venv_python(), '-m', 'pip', 'uninstall', '-y', '--disable-pip-version-check'] + fazla, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError): pass


# ---------- servis (yeniden başlatma) ----------
def _linux_servis_var():
    try: return subprocess.run(['systemctl', 'cat', 'servis-defteri'], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError): return False


def servis_var():
    if os.name == 'nt': return True
    return _linux_servis_var()


def _win_durdur_komut():
    """Görev yoksa: bu klasöre ait elle (konsolda) çalışan uygulama süreci varsa durdurma başarısız sayılır."""
    kok = str(KOK).replace("'", "''")
    elle = ("$k = '" + kok + "'; $v = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessId -ne $PID -and $_.Name -match '^pythonw?\\.exe$' "
            "-and $_.CommandLine -and $_.CommandLine.IndexOf($k, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.CommandLine -match '(^|[^A-Za-z0-9_])scripts[\\\\/]calistir\\.py|(^|[^A-Za-z0-9_])app[\\\\/]app\\.py' }); if ($v.Count -gt 0) { exit 1 }; exit 0")
    return ("$t = Get-ScheduledTask -TaskName 'ServisDefteri' -ErrorAction SilentlyContinue; if (-not $t) { " + elle + " }; "
            + _WIN_DURDUR_GOREV)


_WIN_DURDUR_GOREV = (
               "Stop-ScheduledTask -TaskName 'ServisDefteri' -ErrorAction Stop; "
               "for ($i = 0; $i -lt 20; $i++) { if ((Get-ScheduledTask -TaskName 'ServisDefteri').State -ne 'Running') { exit 0 }; Start-Sleep -Seconds 1 }; exit 1")


def _kalan_surec_var():
    """Linux: servis durduktan sonra bu kurulumun uygulama süreci hâlâ çalışıyor mu? (pgrep yoksa bilinemez -> False)"""
    kalip = '%s/scripts/calistir\\.py|%s/app/app\\.py|waitress.*%s' % (KOK, KOK, KOK)
    try:
        if subprocess.run(['pgrep', '-f', kalip], capture_output=True, timeout=20).returncode == 0: return True
    except (OSError, subprocess.SubprocessError): pass
    return _goreli_surec_var()


def _goreli_surec_var(proc='/proc'):
    """'python scripts/calistir.py' gibi GÖRELİ yolla başlatılmış süreç: komut satırında klasör yolu yoktur, çalışma klasörüne bakılır."""
    hedef = {os.path.realpath(os.path.join(KOK, 'scripts', 'calistir.py')), os.path.realpath(os.path.join(KOK, 'app', 'app.py'))}
    try: pidler = [p for p in os.listdir(proc) if p.isdigit() and int(p) != os.getpid()]
    except OSError: return False
    for p in pidler:
        try:
            with open(os.path.join(proc, p, 'cmdline'), 'rb') as fh: arg = fh.read().decode('utf-8', 'replace').split('\0')
            if not any(a.endswith(('calistir.py', 'app.py')) for a in arg): continue
            cwd = os.readlink(os.path.join(proc, p, 'cwd'))
        except OSError: continue
        if any(os.path.realpath(os.path.join(cwd, a)) in hedef for a in arg if a.endswith(('calistir.py', 'app.py'))): return True
    return False


def durdur():
    """Servisi durdurur; durdurulduğu doğrulanamazsa False döner (çağıran dosyaları değiştirmez)."""
    if os.name == 'nt':
        try: r = subprocess.run(['powershell', '-NoProfile', '-Command', _win_durdur_komut()], capture_output=True, timeout=90)
        except (OSError, subprocess.SubprocessError): return False
        time.sleep(2)
        return r.returncode == 0
    elif _linux_servis_var():
        r = subprocess.run(['systemctl', 'stop', 'servis-defteri'], capture_output=True, timeout=60)
        if r.returncode != 0: return False
        time.sleep(1)
        return not _kalan_surec_var()


def baslat():
    if os.name == 'nt':
        r = subprocess.run(['powershell', '-NoProfile', '-Command', "Start-ScheduledTask -TaskName 'ServisDefteri'"], capture_output=True, timeout=60)
        if r.returncode != 0: raise GuncellemeHata('Windows görevi başlatılamadı (ServisDefteri).')
    elif _linux_servis_var():
        r = subprocess.run(['systemctl', 'start', 'servis-defteri'], capture_output=True, timeout=60)
        if r.returncode != 0: raise GuncellemeHata('systemd servisi başlatılamadı.')


def saglik_bekle(saniye=90):
    """Yeni sürüm /saglik adresine 200 dönene kadar bekler."""
    port = (os.environ.get('DINLE_PORT') or os.environ.get('PORT') or '5000').strip()     # uygulamayla (config.port_oku) aynı öncelik
    adres = (os.environ.get('DINLE_ADRES') or '127.0.0.1').strip()
    if adres in ('', '0.0.0.0', '::'): adres = '127.0.0.1'                                  # her arayüzde dinleyen uygulamaya yerelden bakılır
    url = 'http://%s:%s/saglik' % ('[%s]' % adres if ':' in adres else adres, port)
    bitis = time.time() + saniye
    while time.time() < bitis:
        try:
            with urllib.request.urlopen(url, timeout=5) as y:
                if y.status == 200: return True
        except (urllib.error.URLError, OSError): pass
        time.sleep(2)
    return False


# ---------- ana akış ----------
class Kilit:
    def __enter__(self):
        os.makedirs(GUNCELLEME_DIZIN, exist_ok=True)
        try:
            if os.path.exists(KILIT) and time.time() - os.path.getmtime(KILIT) > 3600: os.remove(KILIT)   # eski/artık kilit
            self.fd = os.open(KILIT, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise GuncellemeHata('Başka bir güncelleme çalışıyor (ya da yarım kalmış). Bir saat sonra tekrar dene.')
        return self

    def __exit__(self, *a):
        try: os.close(self.fd); os.remove(KILIT)
        except OSError: pass


def kontrol():
    """(yerel, hedef, zip_url, yeni_var_mi). Depo ayarlı değilse None."""
    depo = (os.environ.get('GUNCELLEME_DEPO') or '').strip()
    if not depo: return None
    sabit = (os.environ.get('GUNCELLEME_SURUM') or '').strip()
    hedef, zip_url = hedef_surum(depo, sabit)
    yerel = yerel_surum()
    yeni = surum_tuple(hedef) > surum_tuple(yerel)
    if sabit and surum_tuple(hedef) < surum_tuple(yerel):
        raise GuncellemeHata('GUNCELLEME_SURUM=%s, kurulu sürümden (%s) eski. Eski sürüme otomatik dönülmez (veritabanı şeması ileri gitmiş olabilir).' % (hedef, yerel))
    return yerel, hedef, zip_url, yeni


def uygula(yerel, hedef, zip_url):
    with Kilit():
        os.makedirs(GUNCELLEME_DIZIN, exist_ok=True)
        zaman = time.strftime('%Y%m%d_%H%M%S')
        tmp = tempfile.mkdtemp(prefix='gunc_', dir=GUNCELLEME_DIZIN)
        try:
            log('Sürüm %s indiriliyor…' % hedef)
            zip_yol = os.path.join(tmp, 'yeni.zip')
            with open(zip_yol, 'wb') as f: f.write(_url_ac(zip_url, MAX_ZIP))
            ust = zip_ac(zip_yol, os.path.join(tmp, 'a'))
            yeni_kok = os.path.join(ust, PAKET)
            if not os.path.isfile(os.path.join(yeni_kok, 'app', 'app.py')): raise GuncellemeHata('İndirilen paket "%s/app/app.py" içermiyor; kurulmadı.' % PAKET)
            try:
                with open(os.path.join(yeni_kok, 'VERSION'), encoding='utf-8-sig') as f: pk_surum = f.read().strip()
            except OSError: pk_surum = ''
            if pk_surum != hedef: raise GuncellemeHata('Paketin VERSION dosyası (%r) yayın etiketiyle (%s) uyuşmuyor; kurulmadı. Yayıncı hatası olabilir.' % (pk_surum, hedef))
            for r in dosyalar(yeni_kok):                    # kaba doğrulama: yeni .py dosyaları derlenebilmeli
                if r.endswith('.py'):
                    with open(os.path.join(yeni_kok, r), 'rb') as f:
                        try: compile(f.read(), r, 'exec')
                        except SyntaxError as e: raise GuncellemeHata('Yeni sürümde sözdizimi hatası (%s): %s' % (r, e))

            kod_zip = os.path.join(GUNCELLEME_DIZIN, 'kod_%s_%s.zip' % (zaman, yerel))
            db_kopya = os.path.join(GUNCELLEME_DIZIN, 'db_%s_%s.db' % (zaman, yerel))
            uv_once = user_version()
            kod_yedegi(kod_zip); db_var = db_yedegi(db_kopya)
            log('Yedek alındı: %s%s' % (os.path.basename(kod_zip), ' + ' + os.path.basename(db_kopya) if db_var else ''))
            pip = pip_gerekli_mi(yeni_kok)
            pip_dosya = os.path.join(GUNCELLEME_DIZIN, 'pip_%s_%s.txt' % (zaman, yerel)) if pip else None
            if pip and not pip_dondur(pip_dosya): pip_dosya = None; log('UYARI: kurulu paket listesi alınamadı; geri almada paketler eski sürüme döndürülemeyecek.')
            pip_denendi = False
            var = servis_var()
            if not var and os.name != 'nt' and _kalan_surec_var(): raise GuncellemeHata('Uygulama servis (systemd) olmadan, elle çalışıyor; çalışan uygulamanın altında dosya değiştirilmez. Önce uygulamayı kapat, sonra tekrar dene.')

            eklenen = []; dosya_degisti = False
            eski_sigterm = signal.getsignal(signal.SIGTERM)
            def _sigterm(*_): raise SystemExit(143)                  # systemd/kullanıcı sonlandırırsa servis durmuş kalmasın: aşağıda geri alınır
            try: signal.signal(signal.SIGTERM, _sigterm)
            except (ValueError, OSError): pass
            try:
                if var and durdur() is False: raise GuncellemeHata('Servis durdurulamadı; dosyalar çalışan uygulamanın altında değiştirilmedi.')
                dosya_degisti = True
                kopyala(yeni_kok, eklenen)
                if pip: log('Gerekli paketler kuruluyor…'); pip_denendi = True; pip_kur()
                if var:
                    baslat()
                    if not saglik_bekle(): raise GuncellemeHata('Yeni sürüm 90 saniyede sağlıklı yanıt vermedi.')
            except (Exception, SystemExit, KeyboardInterrupt) as e:     # noqa: BLE001 - her hatada geri al
                log('HATA: %s  -> eski sürüme dönülüyor' % e)
                geri_ok = False
                try:
                    if var and durdur() is False and dosya_degisti: raise GuncellemeHata('Servis durdurulamadı; geri alma çalışan uygulamanın altında yapılmadı.')
                    kodu_geri_yukle(kod_zip, eklenen)
                    if pip_denendi and pip_dosya: log('Paketler eski sürümlerine döndürülüyor…'); pip_geri_yukle(pip_dosya)
                    uv_sonra = user_version()
                    if db_var and uv_sonra != uv_once:      # yeni sürüm şemayı değiştirmişse eski kod eski veritabanıyla çalışmalı
                        shutil.copy2(db_kopya, db_yolu())
                        for ek in ('-wal', '-shm'):
                            try: os.remove(db_yolu() + ek)
                            except OSError: pass
                        log('Veritabanı güncelleme öncesi yedeğe döndürüldü.')
                    if var: baslat(); ok = saglik_bekle(60)
                    else: ok = True
                    log('Eski sürüm geri yüklendi (%s)%s' % (yerel, '' if ok else ' ama sağlık kontrolü geçmedi: elle bakılmalı'))
                    geri_ok = bool(ok)
                except Exception as e2:                     # noqa: BLE001
                    log('GERİ ALMA da başarısız: %s. Elle müdahale gerekir. Yedekler: %s' % (e2, GUNCELLEME_DIZIN))
                basarisiz_yaz(hedef)
                if not geri_ok:                              # geri alma yapılamadı ya da eski sürüm sağlıklı değil: 'geri alındı' denmez
                    durum_yaz(durum='hata', yerel=yerel_surum(), son_surum=hedef, mesaj='Güncelleme başarısız (%s) ve eski sürüm doğrulanamadı; elle kontrol et. Yedekler: %s' % (e, GUNCELLEME_DIZIN))
                    raise GuncellemeHata('Güncelleme başarısız ve eski sürüm doğrulanamadı; elle kontrol et (%s).' % e)
                durum_yaz(durum='geri_alindi', yerel=yerel_surum(), son_surum=hedef, mesaj=str(e))
                temizle()
                raise GuncellemeHata('Güncelleme başarısız, eski sürüme dönüldü: %s' % e)
            finally:
                try: signal.signal(signal.SIGTERM, eski_sigterm)
                except (ValueError, OSError, TypeError): pass

            with open(SON_DOSYA, 'w', encoding='utf-8') as f:
                json.dump({'onceki': yerel, 'yeni': hedef, 'kod_zip': kod_zip, 'db_yedek': db_kopya if db_var else None,
                           'uv_once': uv_once, 'eklenen': eklenen, 'zaman': zaman, 'pip_once': pip_dosya}, f, ensure_ascii=False)
            temizle(); basarisiz_yaz(None)
            if not var: log('UYARI: servis kurulu görünmüyor; yeni sürümün devreye girmesi için uygulamayı elle yeniden başlat.')
            log('Güncellendi: %s -> %s' % (yerel, hedef))
            durum_yaz(durum='guncellendi', yerel=hedef, son_surum=hedef, mesaj='%s sürümünden %s sürümüne güncellendi.' % (yerel, hedef))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def basarisiz_yaz(surum):
    """Geri alınan sürümü kaydeder (None: kaydı siler). Otomatik güncelleme bu sürümü bir daha denemez; yeni bir sürüm yayınlanınca kayıt geçersiz olur."""
    try:
        if surum: 
            os.makedirs(GUNCELLEME_DIZIN, exist_ok=True)
            with open(BASARISIZ_DOSYA, 'w', encoding='utf-8') as f: f.write(str(surum))
        elif os.path.exists(BASARISIZ_DOSYA): os.remove(BASARISIZ_DOSYA)
    except OSError: pass


def basarisiz_surum():
    try:
        with open(BASARISIZ_DOSYA, encoding='utf-8') as f: return f.read().strip()
    except OSError: return ''


def temizle(tut=3):
    """En eski yedekleri siler (son 3 güncellemenin yedeği kalır)."""
    for on, uz in (('kod_', '.zip'), ('db_', '.db'), ('pip_', '.txt')):
        try:
            dl = sorted(f for f in os.listdir(GUNCELLEME_DIZIN) if f.startswith(on) and f.endswith(uz))
            for f in dl[:-tut]: os.remove(os.path.join(GUNCELLEME_DIZIN, f))
        except OSError: pass


def geri_al():
    with Kilit():
        try:
            with open(SON_DOSYA, encoding='utf-8') as f: s = json.load(f)
        except (OSError, ValueError): raise GuncellemeHata('Geri alınacak bir güncelleme kaydı yok.')
        if not os.path.exists(s['kod_zip']): raise GuncellemeHata('Yedek zip bulunamadı: ' + s['kod_zip'])
        var = servis_var()
        if not var and os.name != 'nt' and _kalan_surec_var(): raise GuncellemeHata('Uygulama servis (systemd) olmadan, elle çalışıyor; çalışan uygulamanın altında dosya değiştirilmez. Önce uygulamayı kapat, sonra tekrar dene.')
        if var and durdur() is False: raise GuncellemeHata('Servis durdurulamadı; dosyalar çalışan uygulamanın altında değiştirilmedi.')
        kodu_geri_yukle(s['kod_zip'], s.get('eklenen', []))
        if s.get('pip_once') and os.path.exists(s['pip_once']): log('Paketler eski sürümlerine döndürülüyor…'); pip_geri_yukle(s['pip_once'])
        saglikli = True
        if var: baslat(); saglikli = bool(saglik_bekle(60))
        log('Program dosyaları %s sürümüne geri alındı.' % s['onceki'])
        if not saglikli:
            log('HATA: geri alınan sürüm 60 saniyede sağlıklı yanıt vermedi.')
            durum_yaz(durum='hata', yerel=s['onceki'], mesaj='Program dosyaları geri alındı ama eski sürüm sağlıklı yanıt vermedi; elle kontrol et.')
            if s.get('yeni'): basarisiz_yaz(s['yeni'])
            raise GuncellemeHata('Program dosyaları geri alındı ama eski sürüm 60 saniyede sağlıklı yanıt vermedi; servisi elle kontrol et.')
        durum_yaz(durum='geri_alindi', yerel=s['onceki'], mesaj='Elle geri alındı.')
        if s.get('yeni'): basarisiz_yaz(s['yeni']); print('NOT: %s sürümü otomatik güncellemede bir daha denenmeyecek (yeni bir sürüm yayınlanınca ya da elle --uygula ile kurulabilir).' % s['yeni'])
        if s.get('db_yedek') and user_version() != s.get('uv_once'):
            print('NOT: Veritabanı şeması güncelleme sırasında değişmiş. Eski sürüm sorun çıkarırsa güncelleme öncesi yedeği geri yükle:\n  %s' % s['db_yedek'])
        else:
            print('Veriye dokunulmadı.')


def ayar_acik():
    return bool(env_oku('GUNCELLEME_DEPO', KOK).strip())


def ac():
    depo = env_oku('GUNCELLEME_DEPO', KOK).strip() or VARSAYILAN_DEPO
    env_yaz('GUNCELLEME_DEPO', depo, KOK); env_yaz('GUNCELLEME_OTOMATIK', '1', KOK)
    print('Sürekli güncel kalma AÇIK (%s). Her gece 03:30 civarı yeni sürüme bakılır; önce yedek alınır, veriler korunur.' % depo)


def kapat():
    env_yaz('GUNCELLEME_DEPO', '', KOK)
    print('Sürekli güncel kalma KAPALI. Elle güncellemek için önce açman gerekir (menüden ya da guncelle.py --ac).')


def soru(evet=False):
    """Kurulumda bir kez sorar. .env'de GUNCELLEME_DEPO satırı (boş bile olsa) varsa daha önce karar verilmiştir, sormaz."""
    try:
        with open(os.path.join(KOK, '.env'), encoding='utf-8-sig') as f: var = re.search(r'(?m)^[ \t]*GUNCELLEME_DEPO[ \t]*=', f.read())
    except OSError: var = None
    if var: return
    if evet: ac(); return
    if not (sys.stdin and sys.stdin.isatty()): return        # etkileşimsiz kurulum: karar verilmez, güncelleme kapalı kalır
    print('\n   Sürekli güncel kalsın mı?')
    print('   E = her gece GitHub\'daki yeni sürümü kendiliğinden kurar (önce yedek alır, kayıtların ve ayarların korunur, sorun olursa eski sürüme döner)')
    print('   H = güncelleme yapılmaz (sonra istersen menüden açarsın). Sadece Enter = H')
    try: c = input('   [e/H] ').strip().lower()
    except EOFError: return
    if c in ('e', 'evet'): ac()
    else: kapat()


def main(argv=None):
    utf8_cikti(); env_yukle()
    a = set(argv if argv is not None else sys.argv[1:])
    try:
        if '--ac' in a: ac(); return 0
        if '--kapat' in a: kapat(); return 0
        if '--soru' in a: soru('--evet' in a); return 0
        if '--geri-al' in a: geri_al(); return 0
        if '--durum' in a:
            try:
                with open(DURUM_DOSYA, encoding='utf-8') as f: print(json.dumps(json.load(f), ensure_ascii=False, indent=1))
            except (OSError, ValueError): print('Henüz kontrol yapılmadı.')
            print('Kurulu sürüm:', yerel_surum()); print('Sürekli güncel kalma:', ('AÇIK (%s)' % env_oku('GUNCELLEME_DEPO', KOK).strip()) if ayar_acik() else 'KAPALI'); return 0
        k = kontrol()
        if k is None: print('Güncelleme kapalı (.env içinde GUNCELLEME_DEPO boş).'); return 0
        yerel, hedef, zip_url, yeni = k
        if not yeni:
            log('Güncel: kurulu sürüm %s, en yeni %s.' % (yerel, hedef)); durum_yaz(durum='guncel', yerel=yerel, son_surum=hedef, mesaj='Sürüm güncel.'); return 0
        log('Yeni sürüm var: %s -> %s' % (yerel, hedef))
        durum_yaz(durum='yeni_var', yerel=yerel, son_surum=hedef, mesaj='Yeni sürüm var: %s' % hedef)
        otomatik_ok = (os.environ.get('GUNCELLEME_OTOMATIK', '1').strip() != '0')
        if '--otomatik' in a and '--uygula' not in a and hedef == basarisiz_surum():
            log('%s sürümü daha önce kurulamadı/geri alındı; otomatik denenmiyor (yeni sürüm yayınlanınca ya da elle --uygula ile).' % hedef)
            durum_yaz(durum='yeni_var', yerel=yerel, son_surum=hedef, mesaj='Yeni sürüm var (%s) ama daha önce kurulamadığı için otomatik denenmiyor.' % hedef); return 0
        if '--uygula' in a or ('--otomatik' in a and otomatik_ok):
            uygula(yerel, hedef, zip_url)
        else:
            print('Kurmak için:  guncelle.py --uygula' + ('' if '--otomatik' not in a else '   (GUNCELLEME_OTOMATIK=0 olduğu için kendiliğinden kurulmadı)'))
        return 0
    except GuncellemeHata as e:
        log('HATA: %s' % e)
        if not str(e).startswith('Güncelleme başarısız'): durum_yaz(durum='hata', mesaj=str(e))
        return 1


if __name__ == '__main__':
    sys.exit(main())
