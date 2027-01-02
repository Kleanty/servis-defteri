#!/usr/bin/env python3
"""SQLite yedeği (Windows ve Linux). Elle:  python scripts/yedek.py
Her yedek şu yerlere gider (hangisi varsa):
  1) data/yedekler/servis_YYYYMMDD_HHMMSS.db   (her zaman; klasör 4 GB'ı aşarsa en eskiler silinir, en yeni 30 gün korunur)
  2) USB bellek: birim adı servisyedek olan bellek takılıysa  <sürücü>:\\ServisDefteriYedek\\  (başka USB belleğe yazılmaz)   (ad .env'de USB_YEDEK_ADI ile değişir)
  3) Google Drive: SERVIS-DEFTERI.bat > Google Drive yedeği kur (Linux: ./servis bulut-yedek-kur) ile kurulduysa  Drive > ServisDefteriYedek  (rclone; yalnızca yeni dosyalar yüklenir)
  4) .env'de YEDEK_KLASORU=D:\\Yedek verilmişse o klasör
Yedek, uygulama çalışırken de güvenle alınır (SQLite yedekleme arayüzü) ve bütünlüğü doğrulanır.
Seçenekler:  --duzenli  (15 dakikada bir çalışan görev: USB takıldıysa / Drive'a gitmemiş yedek varsa gerekeni yapar)"""
import glob, math, os, shutil, sqlite3, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, env_yukle, utf8_cikti

SAKLAMA_GUN = 30
LOKAL_SAAT = 12                       # yerel yedek bu kadar saatten eskiyse 15 dk'lık kontrol yenisini alır
YENILE_SAAT = 6                       # USB/Drive için en geç bu kadar saatte bir taze yedek
USB_ADI = 'servisyedek'
BULUT_UZAK = 'servisdrive:ServisDefteriYedek'


def _log(kok, mesaj):
    """data/yedek.log: aktarım hataları burada kalır (sonraki turda yeniden denenir)."""
    try:
        yol = os.path.join(kok, 'data', 'yedek.log'); os.makedirs(os.path.dirname(yol), exist_ok=True)
        if os.path.exists(yol) and os.path.getsize(yol) > 200_000: os.replace(yol, yol + '.eski')
        with open(yol, 'a', encoding='utf-8') as f: f.write('%s  %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), mesaj))
    except OSError: pass
    try:
        from _ortam import hata_kaydet; hata_kaydet('yedek', mesaj)
    except Exception: pass                  # noqa: BLE001 - kayıt yardımcısı asıl yedeği bozmasın


def _limit_bayt():
    """Klasör başına yedek kotası (YEDEK_LIMIT_GB, varsayılan 4 GB). 0 veya geçersiz değer = varsayılan."""
    try: g = float(os.environ.get('YEDEK_LIMIT_GB', '4').replace(',', '.'))
    except ValueError: g = 4
    if not math.isfinite(g) or g <= 0 or g > 100000: g = 4           # saçma değer (inf, 0, eksi) varsayılana döner
    return int(g * 1024 ** 3)


def _eskileri_sil(klasor, limit=None, simdi=None):
    """Yerel klasör, USB ve ek klasör için kota kuralı: servis_*.db toplamı limiti aşarsa EN ESKİ yedekler
    tek tek silinir, toplam limitin %90'ının altına inene kadar. En yeni 30 günün yedekleri ve servis_SON.db
    asla silinmez. (Google Drive ayrı: orada 30 günden eskiler silinir.) Silinen dosya adlarını döner."""
    limit = _limit_bayt() if limit is None else limit; simdi = time.time() if simdi is None else simdi
    korumali = simdi - SAKLAMA_GUN * 86400; EN_AZ = 3                  # saat bozuk olsa bile en yeni 3 yedek her zaman kalır
    dosyalar = []
    for f in os.listdir(klasor):
        if f.startswith('servis_') and f.endswith('.db'):
            yol = os.path.join(klasor, f)
            try: dosyalar.append((os.path.getmtime(yol), os.path.getsize(yol), yol, f))
            except OSError: pass
    toplam = sum(x[1] for x in dosyalar); silinen = []
    if toplam <= limit: return silinen
    hedef = limit * 0.9
    en_yeni = {x[3] for x in sorted((d for d in dosyalar if d[3] != 'servis_SON.db'), reverse=True)[:EN_AZ]}
    for mt, boyut, yol, f in sorted(dosyalar):
        if toplam <= hedef: break
        if f == 'servis_SON.db' or mt >= korumali or f in en_yeni: continue
        try: os.remove(yol); toplam -= boyut; silinen.append(f)
        except OSError: pass
    return silinen


def _guvenli_kopya(kaynak, hedef):
    """Önce geçici adla yazar, bitince yerine koyar: yarım kalan kopya asla 'taze yedek' gibi görünmez."""
    gecici = hedef + '.%d.tmp' % os.getpid()
    try: shutil.copy2(kaynak, gecici); os.replace(gecici, hedef)
    except BaseException:
        try: os.remove(gecici)
        except OSError: pass
        raise


def _yas_saat(yol):
    try: return (time.time() - os.path.getmtime(yol)) / 3600
    except OSError: return 1e9


def _norm(s): return ''.join(c for c in str(s).lower() if c.isalnum())


# ----------------------------------------------------------------- USB
def usb_bul():
    """Birim adı USB_YEDEK_ADI (varsayılan servisyedek; büyük/küçük harf ve boşluk önemsiz) olan takılı sürücünün kökü, yoksa None."""
    ad = _norm(os.environ.get('USB_YEDEK_ADI') or USB_ADI)
    elle = os.environ.get('USB_YEDEK_YOLU', '').strip()                 # Linux/deneme: doğrudan klasör
    if elle: return elle if os.path.isdir(elle) else None
    if os.name == 'nt':
        try:
            import ctypes
            k32 = ctypes.windll.kernel32; k32.SetErrorMode(1)            # boş kart okuyucuda "disk tak" penceresi çıkmasın
            maske = k32.GetLogicalDrives()
            for i in range(26):
                if not (maske >> i) & 1: continue
                kok = chr(65 + i) + ':\\'
                if k32.GetDriveTypeW(kok) not in (2, 3): continue         # 2 çıkarılabilir, 3 sabit (bazı USB diskler öyle görünür)
                tampon = ctypes.create_unicode_buffer(261)
                if k32.GetVolumeInformationW(kok, tampon, 261, None, None, None, None, 0) and _norm(tampon.value) == ad: return kok
        except Exception: pass                                           # noqa: BLE001
        return None
    dev, mp = linux_usb(ad)
    return mp


def linux_usb(ad=None):
    """Linux/macOS: etiketi USB_YEDEK_ADI (varsayılan servisyedek) olan bölümü bulur -> (aygıt, bağlantı_noktası). Yoksa (None, None);
    takılı ama bağlı değilse (aygıt, None). YALNIZCA etiket eşleşen bellek sayılır; başka hiçbir USB belleğe yazılmaz."""
    import json
    ad = _norm(ad or os.environ.get('USB_YEDEK_ADI') or USB_ADI)
    try:
        p = subprocess.run(['lsblk', '-J', '-p', '-o', 'NAME,LABEL,FSTYPE,MOUNTPOINT'], capture_output=True, text=True, timeout=15)
        agac = json.loads(p.stdout or '{}').get('blockdevices', [])
    except (OSError, ValueError, subprocess.SubprocessError):
        agac = []
    bulunan = []
    def gez(dugumler):
        for d in dugumler:
            if d.get('fstype') and d.get('label') and _norm(d['label']) == ad: bulunan.append(d)
            gez(d.get('children') or [])
    gez(agac)
    for d in bulunan:
        if d.get('mountpoint') and os.path.isdir(d['mountpoint']): return d['name'], d['mountpoint']
    if bulunan: return bulunan[0]['name'], None
    for yol in glob.glob('/media/*') + glob.glob('/media/*/*') + glob.glob('/run/media/*/*') + glob.glob('/Volumes/*'):   # lsblk yoksa (macOS vb.)
        if os.path.isdir(yol) and _norm(os.path.basename(yol)) == ad: return None, yol
    return None, None


def usb_kopyala(dosya, usb, kok=KOK, ayar_zip=None):
    try: open(os.path.join(kok, 'data', 'usb_deneme.txt'), 'w').write(time.strftime('%Y-%m-%d %H:%M:%S'))
    except OSError: pass
    hedef = os.path.join(usb, 'ServisDefteriYedek'); os.makedirs(hedef, exist_ok=True)
    _eskileri_sil(hedef)                                                # önce yer aç: bellek dolmuşsa yeni yedek yine sığsın
    _guvenli_kopya(dosya, os.path.join(hedef, os.path.basename(dosya)))
    if ayar_zip and os.path.exists(ayar_zip): _guvenli_kopya(ayar_zip, os.path.join(hedef, AYAR_ZIP))
    _guvenli_kopya(dosya, os.path.join(hedef, 'servis_SON.db'))         # SON en sona yazılır: tarih damgası "bitti" demektir
    _eskileri_sil(hedef)
    return hedef


# ----------------------------------------------------------------- Google Drive (rclone)
def _rclone(kok):
    klasor = os.path.join(kok, 'data', 'rclone')
    exe = os.path.join(klasor, 'rclone.exe' if os.name == 'nt' else 'rclone')
    if not os.path.exists(exe): exe = shutil.which('rclone') or ''
    conf = os.path.join(klasor, 'rclone.conf')
    try: kurulu = '[servisdrive]' in open(conf, encoding='utf-8-sig', errors='replace').read()
    except OSError as e:
        kurulu = False
        if exe: _log(kok, 'Drive ayar dosyası okunamadı (%s): %r' % (conf, e))
    if exe and not kurulu and os.path.exists(conf): _log(kok, 'rclone.conf içinde [servisdrive] bölümü yok.')
    return (exe, conf) if exe and kurulu else None


def bulut_gonder(kok=KOK):
    """Yerel yedeklerden Drive'da olmayanları yükler (artımlı), 30 günden eskileri Drive'dan siler. True/False; kurulu değilse None."""
    r = _rclone(kok)
    if not r: return None
    exe, conf = r; yerel = os.path.join(kok, 'data', 'yedekler')
    bayrak = {'creationflags': 0x08000000} if os.name == 'nt' else {}   # pencere açma
    ortak = ['--config', conf, '--retries', '2', '--low-level-retries', '3', '--contimeout', '20s', '--timeout', '90s']
    try:
        p = subprocess.run([exe, 'copy', yerel, BULUT_UZAK, '--include', 'servis_*.db', '--include', AYAR_ZIP, '--max-age', '%dd' % SAKLAMA_GUN] + ortak,
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1500, **bayrak)
        if p.returncode != 0:
            _log(kok, 'Drive yüklemesi BAŞARISIZ (internet yok olabilir, sonraki turda denenecek): ' + (p.stderr or p.stdout or '').strip()[-300:]); return False
        d = subprocess.run([exe, 'delete', BULUT_UZAK, '--include', 'servis_*.db', '--min-age', '%dd' % SAKLAMA_GUN] + ortak, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600, **bayrak)
        if d.returncode != 0: _log(kok, 'Drive\'da eski yedekler silinemedi (yükleme başarılı): ' + (d.stderr or '').strip()[-200:])
        open(os.path.join(kok, 'data', 'bulut_son.txt'), 'w').write(time.strftime('%Y-%m-%d %H:%M:%S'))
        return True
    except Exception as e:                                               # noqa: BLE001 - Drive sorunu yedeği bozmasın
        _log(kok, 'Drive yüklemesi hata verdi: %r' % e); return False


# ----------------------------------------------------------------- ayar yedeği (veritabanı dışındaki küçük dosyalar)
AYAR_DOSYALARI = ('data/isletme.env', 'data/markalar.txt', 'data/listeler.txt', 'data/ayarlar.json')
LOGO_UZANTILAR = ('png', 'svg', 'webp', 'jpg', 'jpeg')
AYAR_ZIP = 'ayarlar_SON.zip'


def _ayar_adaylari(kok):
    """(zip içindeki ad, diskteki yol) çiftleri: yalnızca var olan, küçük dosyalar. .env (gizli anahtarlar) bilerek DAHİL DEĞİL."""
    cikti = []
    for ad in AYAR_DOSYALARI + tuple('app/static/logo.' + u for u in LOGO_UZANTILAR):
        yol = os.path.join(kok, *ad.split('/'))
        try:
            if os.path.isfile(yol) and os.path.getsize(yol) <= 2_000_000: cikti.append((ad, yol))
        except OSError: pass
    return cikti


def ayar_yedegi(kok=KOK):
    """data/yedekler/ayarlar_SON.zip: işletme bilgisi, marka/model ve işlem listeleri, panel ayarları, logo. Yoksa/boşsa None.
    Veritabanı yedeğiyle birlikte taşınır (USB, Drive, dış klasör); disk ölürse işletme ayarları yeniden sorulmasın diye."""
    import zipfile
    dosyalar = _ayar_adaylari(kok)
    if not dosyalar: return None
    klasor = os.path.join(kok, 'data', 'yedekler'); os.makedirs(klasor, exist_ok=True)
    hedef = os.path.join(klasor, AYAR_ZIP); gecici = hedef + '.%d.tmp' % os.getpid()
    try:
        with zipfile.ZipFile(gecici, 'w', zipfile.ZIP_DEFLATED) as z:
            for ad, yol in dosyalar: z.write(yol, ad)
        os.replace(gecici, hedef)
    except BaseException:
        try: os.remove(gecici)
        except OSError: pass
        raise
    return hedef


def ayar_yedegini_yukle(zip_yolu, kok=KOK, ustune_yaz=()):
    """Ayar yedeğindeki dosyalardan DİSKTE OLMAYANLARI geri koyar; var olan dosyanın üstüne yalnızca ustune_yaz içinde adı geçenler yazılır.
    Geri konan adları döner."""
    import zipfile
    izinli = set(AYAR_DOSYALARI) | {'app/static/logo.' + u for u in LOGO_UZANTILAR}
    konan = []
    with zipfile.ZipFile(zip_yolu) as z:
        for ad in z.namelist():
            if ad not in izinli: continue                       # yalnızca bilinen yollar: zip içinden başka yere yazılamaz
            hedef = os.path.join(kok, *ad.split('/'))
            if os.path.exists(hedef) and ad not in ustune_yaz: continue
            bilgi = z.getinfo(ad)
            if bilgi.file_size > 2_000_000: continue
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            gecici = hedef + '.%d.tmp' % os.getpid()
            with open(gecici, 'wb') as f: f.write(z.read(ad))
            os.replace(gecici, hedef); konan.append(ad)
    return konan


# ----------------------------------------------------------------- ana akış
def al(kok=KOK, harici=True):
    """Yedek alır, yeni yedeğin yolunu döner. Veritabanı yoksa None. harici=False: yalnızca yerel yedek (USB/Drive/dış klasör atlanır)."""
    db = os.path.join(kok, 'data', 'servis.db')
    if not os.path.exists(db): return None
    klasor = os.path.join(kok, 'data', 'yedekler'); os.makedirs(klasor, exist_ok=True)
    hedef = os.path.join(klasor, 'servis_%s.db' % time.strftime('%Y%m%d_%H%M%S'))
    gecici = hedef + '.%d.tmp' % os.getpid()                             # yarım yedek asla son adıyla görünmez
    try:
        kaynak = sqlite3.connect(db); kopya = sqlite3.connect(gecici)
        try: kaynak.backup(kopya)
        finally: kopya.close(); kaynak.close()
        kontrol = sqlite3.connect(gecici)
        try: sonuc = kontrol.execute('PRAGMA integrity_check').fetchone()[0]
        finally: kontrol.close()
        if sonuc != 'ok': raise RuntimeError('Yedek bütünlük denetiminden geçmedi: %s' % sonuc)
        os.replace(gecici, hedef)
    except BaseException:
        try: os.remove(gecici)
        except OSError: pass
        raise
    _eskileri_sil(klasor)
    try: ayar_zip = ayar_yedegi(kok)
    except Exception as e:                                               # noqa: BLE001 - ayar yedeği veritabanı yedeğini bozmasın
        ayar_zip = None; _log(kok, 'Ayar yedeği alınamadı: %r' % e)
    if not harici: return hedef
    dis = os.environ.get('YEDEK_KLASORU', '').strip()
    if dis:
        try:
            os.makedirs(dis, exist_ok=True); _eskileri_sil(dis)
            _guvenli_kopya(hedef, os.path.join(dis, os.path.basename(hedef)))
            _guvenli_kopya(hedef, os.path.join(dis, 'servis_SON.db'))
            if ayar_zip: _guvenli_kopya(ayar_zip, os.path.join(dis, AYAR_ZIP))
            h = os.path.join(kok, 'data', '.password_hash')
            if os.path.exists(h): shutil.copy2(h, os.path.join(dis, 'password_hash.txt'))
            _eskileri_sil(dis)
        except OSError as e:
            print('UYARI: dış yedek klasörüne kopyalanamadı (%s). Yerel yedek alındı.' % e); _log(kok, 'Dış klasör hatası: %r' % e)
    try:
        usb = usb_bul()
        if usb: usb_kopyala(hedef, usb, kok, ayar_zip); _log(kok, 'USB yedeği tamam: ' + usb)
    except Exception as e:                                               # noqa: BLE001 - USB sorunu yedeği bozmasın
        print('UYARI: USB yedeği alınamadı (%s).' % e); _log(kok, 'USB yedeği hata: %r' % e)
    b = bulut_gonder(kok)
    if b: _log(kok, 'Drive yedeği tamam')
    return hedef


def duzenli(kok=KOK):
    """15 dakikada bir çalışır: USB takıldıysa ve oradaki yedek eskiyse (YENILE_SAAT) ya da Drive'a gitmemiş/eski yedek varsa gereğini yapar."""
    usb = usb_bul(); bulut = _rclone(kok)
    usb_gerek = bool(usb) and _yas_saat(os.path.join(usb, 'ServisDefteriYedek', 'servis_SON.db')) >= YENILE_SAAT and _yas_saat(os.path.join(kok, 'data', 'usb_deneme.txt')) >= 0.5
    bulut_gerek = bool(bulut) and _yas_saat(os.path.join(kok, 'data', 'bulut_son.txt')) >= YENILE_SAAT
    yerel = sorted(glob.glob(os.path.join(kok, 'data', 'yedekler', 'servis_*.db')))
    yerel_gerek = not yerel or _yas_saat(yerel[-1]) >= LOKAL_SAAT      # gece 02:00 görevi kaçarsa (bilgisayar kapalı/uykuda) bu tur telafi eder
    if not (usb_gerek or bulut_gerek or yerel_gerek): return None
    if usb_gerek or yerel_gerek: return al(kok)
    bulut_gonder(kok); return 'bulut'


def usb_son_kopya(kok=KOK):
    """Yeni yedek ALMADAN, en yeni yerel yedeği USB'ye (varsa) kopyalar. Linux'ta gece zamanlayıcısı ve USB takma olayı kullanır."""
    usb = usb_bul()
    yerel = sorted(glob.glob(os.path.join(kok, 'data', 'yedekler', 'servis_2*.db')))
    if not usb or not yerel: return None
    z = os.path.join(kok, 'data', 'yedekler', AYAR_ZIP)
    usb_kopyala(yerel[-1], usb, kok, z if os.path.exists(z) else None); _log(kok, 'USB yedeği tamam: ' + usb)
    return yerel[-1]


if __name__ == '__main__':
    utf8_cikti(); env_yukle()
    try:
        if '--usb-kopya' in sys.argv: usb_son_kopya(); sys.exit(0)
        if '--duzenli' in sys.argv: duzenli(); sys.exit(0)
        y = al()
    except Exception as e:                  # noqa: BLE001
        _log(KOK, 'Yedek alınamadı: %r' % e); sys.exit('Yedek alınamadı: %s' % e)
    print('Yedek alındı: %s' % y if y else 'Veritabanı yok (uygulama henüz hiç çalışmamış).')
