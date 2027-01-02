"""USB termal etiket yazıcısına (XP-470B ve TSPL konuşan muadilleri) doğrudan, ham TSPL ile yazdırma.

Tek etiket türü: 58 x 40 mm, yatay (solda büyük QR, sağda işletme adı + plaka). CUPS / sürücü yok. (Bu modül yalnız USB yazıcıya yazar.)
Windows: yazıcı sürücüsüyle kurulmuş yazıcıya yazıcı kuyruğu üzerinden HAM (RAW) TSPL gönderilir (pywin32).
Linux: yazıcı önce pyusb ile doğrudan bulunur (sürücü ayrılır, ham TSPL gönderilir); olmazsa /dev/usb/lp* denenir.
Flask'a bağımlı değildir.

Kısa kullanım:
    ok, mesaj = etiket_bas('35ABC123', 'https://servis.example.com/arac/XXXX')

Ortam değişkenleri (hepsi isteğe bağlı):
    ETIKET_USB_ID    yazıcının USB kimliği (kurulumda seçilir; lsusb), varsayılan 2d37:82c5. Ayarlıysa başka hiçbir yazıcıya GÖNDERİLMEZ
    ETIKET_YAZICI_ADI  (Windows) etiket yazıcısının adı; TAM ad önerilir (kurulumda seçilir). Birden fazla yazıcıyla eşleşirse yazdırma reddedilir
    ETIKET_BASLIK    etikette yazan işletme adı (varsayılan: SERVIS DEFTERI; en fazla 18 karakter, Türkçe harfler ASCII'ye çevrilir)
    ETIKET_AYGIT     yazıcı aygıtı (varsayılan: /dev/etiket varsa o, yoksa ilk /dev/usb/lp*)
    ETIKET_GAP_MM    etiketler arası boşluk, varsayılan 3
    ETIKET_YON       DIRECTION 0 veya 1, varsayılan 1  (etiket ters çıkarsa değiştir)
    ETIKET_X_OFFSET  sağa/sola kaydırma (nokta; 8 nokta = 1 mm), varsayılan 24 (3 mm sağa)
    ETIKET_Y_OFFSET  yukarı/aşağı kaydırma (nokta; eksi = yukarı), varsayılan 0 (eskisine göre 2 mm yukarı)
    ETIKET_YOGUNLUK  koyuluk 1-15, varsayılan 8
    NUMARA_X_OFFSET  yalnız Numara etiketi için sağa/sola kaydırma (nokta), varsayılan -4 (0,5 mm sola)
    NUMARA_Y_OFFSET  yalnız Numara etiketi için yukarı/aşağı kaydırma (nokta; eksi = yukarı), varsayılan -9 (yaklaşık 1 mm yukarı)
"""
import errno, glob, io, logging, os, re, select, sys, threading, time

log = logging.getLogger('etiket')

ETIKET_W_MM, ETIKET_H_MM = 58, 40      # 203 dpi = 8 nokta/mm
NOKTA_MM = 8
BILINEN_USB = (0x2d37, 0x82c5)

_WIN = sys.platform == 'win32'     # testlerde taklit edilebilsin diye modül düzeyinde
_kilit = threading.Lock()           # aynı anda tek iş: iki dokunuşta komutlar iç içe girmesin
_son_gonderim = {}                  # plaka -> zaman; art arda çift dokunuşu engeller
CIFT_DOKUNUS_SN = 3.0
WIN_ZAMAN_ASIMI_SN = 12.0           # Windows yazıcı kuyruğuna yazma süresi sınırı

_TR = str.maketrans('ÇĞİıÖŞÜçğöşüÂÎÛâîû', 'CGIIOSUcgosuAIUaiu')


def _env_int(ad, varsayilan, alt=-1000, ust=1000):
    """Geçersiz/aralık dışı .env değeri baskıyı bozmaz: uyarı yazılır, varsayılan kullanılır (config.env_sayi ile aynı kural;
    bu modül config'e bağımlı olmasın diye burada ayrıca durur)."""
    ham = os.environ.get(ad)
    if ham is None or not ham.strip(): return varsayilan
    try:
        d = float(ham.strip().replace(',', '.'))
        if d != d or d in (float('inf'), float('-inf')) or d != int(d) or not alt <= d <= ust: raise ValueError('tam sayı, %d ile %d arasında olmalı' % (alt, ust))
        return int(d)
    except (ValueError, OverflowError) as e:
        try: print('AYAR UYARISI: %s=%r geçersiz (%s); varsayılan kullanılıyor: %s' % (ad, ham.strip()[:40], e, varsayilan), file=sys.stderr, flush=True)
        except (OSError, ValueError): pass
        return varsayilan


def _ascii(s, uzun=40):
    """Etikette yalnızca ASCII: yazıcı yazı tiplerinin Türkçe karakter desteği firmware'e göre değişir."""
    s = str(s or '').translate(_TR).upper()
    return re.sub(r'[^A-Z0-9 .:/+()\-]', '', s)[:uzun].strip()


def plaka_yaz(plaka):
    """35ABC123 -> '35 ABC 123' (il kodu + harfler + rakamlar)."""
    m = re.match(r'^(\d{1,2})([A-Z]{1,3})(\d{1,4})$', str(plaka or '').upper().replace(' ', ''))
    return ' '.join(m.groups()) if m else _ascii(plaka, 14)


# ----------------------------------------------------------------- aygıt
def aygit_bul():
    e = os.environ.get('ETIKET_AYGIT', '').strip()
    if e: return e
    if os.path.exists('/dev/etiket'): return '/dev/etiket'
    bulunan = sorted(glob.glob('/dev/usb/lp*'))
    return bulunan[0] if bulunan else '/dev/usb/lp0'


# ----------------------------------------------------------------- Windows: yazıcı kuyruğuna ham gönderim
class YaziciBulunamadi(FileNotFoundError):
    """Kullanıcıya olduğu gibi gösterilecek açıklamalı 'yazıcı yok' hatası."""


def _win_modul():
    if not _WIN: return None
    try:
        import win32print
        return win32print
    except Exception:                      # noqa: BLE001 - pywin32 kurulu değil
        return None


def _win_yazicilar(w):
    return [p[2] for p in w.EnumPrinters(w.PRINTER_ENUM_LOCAL | w.PRINTER_ENUM_CONNECTIONS)]


def _win_ara():
    """(yazıcı_adı, hata_mesajı). Kesin ad eşleşmesi önce gelir; kısmi eşleşme yalnızca TEK yazıcıyı gösteriyorsa kabul edilir.
    Birden fazla aday varsa tahmin yürütmez (yanlış yazıcıya TSPL gitmesin): adayları söyleyip reddeder."""
    w = _win_modul()
    if w is None: return None, None
    try:
        liste = _win_yazicilar(w); ad = os.environ.get('ETIKET_YAZICI_ADI', '').strip().lower()
        for a in ([ad] if ad else ['xp-470', 'xp470', 'xp-dt', 'xprinter', 'etiket', 'label']):
            tam = [p for p in liste if p.lower() == a]
            if tam: return tam[0], None
            kism = [p for p in liste if a in p.lower()]
            if len(kism) == 1: return kism[0], None
            if len(kism) > 1:
                return None, 'Birden fazla yazıcı eşleşti (%s). Yanlış yazıcıya göndermemek için durdu: SERVIS-DEFTERI.bat > Yazıcı testi menüsünde etiket yazıcısını numarasıyla seç (ya da .env içinde ETIKET_YAZICI_ADI=<tam yazıcı adı>).' % ', '.join(kism)
    except Exception as ex:                # noqa: BLE001
        log.warning('Windows yazıcı listesi alınamadı: %r', ex)
    return None, None


def _win_hedef():
    """Windows yazıcı adı; yoksa/belirsizse None. Varsayılan (kâğıt) yazıcıya hiçbir zaman düşmez."""
    return _win_ara()[0]


def _yaz_win(ad, veri):
    w = _win_modul()
    if w is None: raise FileNotFoundError('pywin32 yok')
    try:
        h = w.OpenPrinter(ad)
    except Exception as ex:                # noqa: BLE001 - pywintypes.error
        raise _win_hata(ex)
    try:
        try:
            st = w.GetPrinter(h, 2)
            if (st.get('Status', 0) & (w.PRINTER_STATUS_OFFLINE | w.PRINTER_STATUS_NOT_AVAILABLE)) or (st.get('Attributes', 0) & w.PRINTER_ATTRIBUTE_WORK_OFFLINE):
                raise YaziciBulunamadi('Yazıcı çevrimdışı görünüyor. USB kablosunu, yazıcının açık olduğunu kontrol et; Windows\'ta yazıcı kuyruğunda "Çevrimdışı kullan" işaretliyse kaldır.')
        except YaziciBulunamadi: raise
        except Exception: pass              # durum okunamadıysa yine de dene
        try:
            w.StartDocPrinter(h, 1, ('Servis Etiketi', None, 'RAW'))
            try:
                w.StartPagePrinter(h); yazilan = w.WritePrinter(h, veri); w.EndPagePrinter(h)
                if isinstance(yazilan, int) and yazilan != len(veri): raise OSError('Yazıcıya verinin yalnızca bir kısmı yazıldı (%d/%d bayt).' % (yazilan, len(veri)))
            finally:
                w.EndDocPrinter(h)
        except Exception as ex:             # noqa: BLE001
            raise _win_hata(ex)
    finally:
        try: w.ClosePrinter(h)
        except Exception: pass              # noqa: BLE001


def _win_hata(ex):
    kod = getattr(ex, 'winerror', None) or (ex.args[0] if getattr(ex, 'args', None) and isinstance(ex.args[0], int) else None)
    if kod == 5: return PermissionError(ex)
    if kod in (1801, 2, 3): return YaziciBulunamadi('Windows bu adda bir yazıcı bulamadı. Yazıcı adını SERVIS-DEFTERI.bat > Yazıcı testi ile kontrol et.')
    return OSError(str(ex))


def _usb_modul():
    try:
        import usb.core, usb.util          # noqa: F401
        return usb
    except Exception:                      # noqa: BLE001 - pyusb ya da libusb kurulu değil
        return None


def _usb_bul():
    """Yazıcının (vid, pid) değeri; yoksa None. Sıra: ETIKET_USB_ID (kurulumda seçilir), bilinen XP-470B. Takılı "ilk USB yazıcıyı" ASLA tahmin etmez (kâğıt yazıcısına gitmesin)."""
    usb = _usb_modul()
    if usb is None or os.environ.get('ETIKET_AYGIT', '').strip(): return None
    try:
        e = os.environ.get('ETIKET_USB_ID', '').strip().lower()
        if e:
            v, p = e.split(':'); v, p = int(v, 16), int(p, 16)
            return (v, p) if usb.core.find(idVendor=v, idProduct=p) else None
        if usb.core.find(idVendor=BILINEN_USB[0], idProduct=BILINEN_USB[1]): return BILINEN_USB
        if os.path.exists(aygit_bul()): return None                  # çekirdek yazıcı aygıtı var: onu kullan
    except Exception as ex:                # noqa: BLE001
        log.warning('USB tarama hatası: %r', ex)
    return None


def _yaz_usb(vp, veri, zaman_asimi=8.0):
    usb = _usb_modul()
    if usb is None: raise FileNotFoundError('pyusb yok')
    dev = usb.core.find(idVendor=vp[0], idProduct=vp[1])
    if dev is None: raise FileNotFoundError('usb yazıcı yok')
    try:
        try: dev.set_configuration()
        except usb.core.USBError as ex:
            if getattr(ex, 'errno', None) == errno.EBUSY: pass      # zaten ayarlı
            else: raise
        cfg = dev.get_active_configuration(); hedef = None
        try:                                                        # önce arayüz 0 / alternatif 0, sonra diğerleri
            for ep in cfg[(0, 0)]:
                if usb.util.endpoint_direction(ep.bEndpointAddress) == usb.util.ENDPOINT_OUT: hedef = (cfg[(0, 0)], ep); break
        except (KeyError, IndexError, TypeError): pass
        if hedef is None:
            for intf in cfg:
                for ep in intf:
                    if usb.util.endpoint_direction(ep.bEndpointAddress) == usb.util.ENDPOINT_OUT: hedef = (intf, ep); break
                if hedef: break
        if hedef is None: raise OSError(errno.ENODEV, 'OUT uç noktası bulunamadı')
        intf, ep = hedef
        try:
            if dev.is_kernel_driver_active(intf.bInterfaceNumber): dev.detach_kernel_driver(intf.bInterfaceNumber)
        except (NotImplementedError, usb.core.USBError): pass
        usb.util.claim_interface(dev, intf.bInterfaceNumber)
        bitis, gidilen = time.monotonic() + zaman_asimi, 0
        while gidilen < len(veri):
            kalan = bitis - time.monotonic()
            if kalan <= 0: raise TimeoutError('yazıcı yanıt vermedi')
            try: gidilen += ep.write(veri[gidilen:gidilen + 4096], timeout=int(min(kalan, 3.0) * 1000))
            except usb.core.USBTimeoutError: raise TimeoutError('yazıcı yanıt vermedi')
    except usb.core.USBError as ex:
        en = getattr(ex, 'errno', None)
        if en == errno.EACCES: raise PermissionError(ex)
        if en in (errno.ENODEV, errno.EIO): raise FileNotFoundError(ex)
        raise
    finally:
        try: usb.util.dispose_resources(dev)
        except Exception: pass                                      # noqa: BLE001


def _yaz(aygit, veri, zaman_asimi=8.0):
    """O_NONBLOCK + select: yazıcı yanıt vermezse (kâğıt bitti, kapak açık, tampon dolu) sonsuza dek takılmaz.
    Aksi halde sunucunun tüm iş parçacıkları bu yazıda bloke olup panel donabilir."""
    fd = os.open(aygit, os.O_WRONLY | os.O_NONBLOCK)
    try:
        bitis, gidilen = time.monotonic() + zaman_asimi, 0
        while gidilen < len(veri):
            kalan = bitis - time.monotonic()
            if kalan <= 0: raise TimeoutError('yazıcı yanıt vermedi')
            _, w, _ = select.select([], [fd], [], min(kalan, 1.0))
            if not w: continue
            try: gidilen += os.write(fd, veri[gidilen:gidilen + 4096])
            except BlockingIOError: continue
    finally:
        os.close(fd)


def _hedef_coz():
    """(tur, hedef, hata). tur: 'win' | 'usb' | 'lp' | None. gonder() ve yazici_durumu() AYNI kararı kullanır ki
    durum ekranı "hazır" derken baskı başka bir aygıta gitmesin. Takılı "ilk USB yazıcıyı" asla tahmin edilmez."""
    elle = os.environ.get('ETIKET_AYGIT', '').strip()
    if elle: return 'lp', elle, None
    secili = os.environ.get('ETIKET_USB_ID', '').strip()
    if _WIN:
        ad, hata = _win_ara()
        if ad: return 'win', ad, None
        vp = _usb_bul()
        if vp: return 'usb', vp, None
        if hata: return None, None, hata
        if secili: return None, None, 'Seçili etiket yazıcısı (USB %s) bulunamadı. Takılı ve açık mı? Başka bir yazıcıya GÖNDERİLMEDİ.' % secili
        return None, None, 'Windows\'ta etiket yazıcısı bulunamadı. Yazıcı sürücüsünü kur, USB\'yi tak; adı farklıysa .env içinde ETIKET_YAZICI_ADI ver (SERVIS-DEFTERI.bat > Yazıcı testi adları listeler).'
    vp = _usb_bul()
    if vp: return 'usb', vp, None
    if secili: return None, None, 'Seçili etiket yazıcısı (USB %s) bulunamadı. Takılı ve açık mı? Başka bir yazıcıya GÖNDERİLMEDİ.' % secili
    if not os.path.exists('/dev/etiket') and len(glob.glob('/dev/usb/lp*')) > 1:
        return None, None, 'Birden fazla USB yazıcı takılı ve etiket yazıcısı seçilmemiş; yanlış yazıcıya gönderilmedi. ./servis yazicilar ile kimliği bul, .env içine ETIKET_USB_ID=... yaz.'
    return 'lp', aygit_bul(), None


def yazici_durumu():
    """Kâğıt/kapak durumunu tek yönlü TSPL'den güvenle okuyamayız; sadece bağlantıyı ve izni denetleriz (gonder ile aynı hedef kararı)."""
    tur, hedef, hata = _hedef_coz()
    if tur is None: return {'durum': 'yok', 'aygit': None, 'mesaj': hata}
    if tur == 'win': return {'durum': 'hazir', 'aygit': hedef, 'mesaj': f'Windows yazıcısı: {hedef}'}
    if tur == 'usb': return {'durum': 'hazir', 'aygit': 'usb:%04x:%04x' % hedef, 'mesaj': 'Yazıcı hazır (doğrudan USB).'}
    a = hedef
    if not os.path.exists(a):
        return {'durum': 'yok', 'aygit': a, 'mesaj': 'Yazıcı bağlı değil. USB kablosunu ve yazıcının açık olduğunu kontrol et.'}
    if not os.access(a, os.W_OK):
        return {'durum': 'izin_yok', 'aygit': a, 'mesaj': 'Yazıcı bağlı ama uygulamanın izni yok. (Kurulum notu: lp grubu / udev kuralı)'}
    return {'durum': 'hazir', 'aygit': a, 'mesaj': 'Yazıcı hazır.'}


# ----------------------------------------------------------------- TSPL şablonu (58 x 40 yatay)
def _qr_bilgi(url):
    """URL için QR sürümü ve modül sayısı (yerleşimi önceden bilmek için)."""
    import qrcode
    q = qrcode.QRCode(error_correction=0, border=0)       # 0 = M
    q.add_data(url); q.make(fit=True)
    return q.version, 17 + 4 * q.version


def _baslik():
    """Etiket başlığı: ETIKET_BASLIK (yoksa SERVIS DEFTERI), ASCII, büyük harf, en fazla 18 karakter."""
    return _ascii(os.environ.get('ETIKET_BASLIK', '') or 'SERVIS DEFTERI', 18).upper().strip() or 'SERVIS'


def qr_url_dogrula(url):
    """QR'a yazılacak adresi doğrular; kayıtlı adres ile basılan QR AYNI olsun diye sessizce düzeltmez, geçersizse ValueError verir."""
    u = str(url or '')
    if not re.fullmatch(r'[\x21-\x7e]{1,2000}', u) or '"' in u or '\\' in u:
        raise ValueError('QR adresi geçersiz: yalnızca ASCII karakter içermeli; boşluk, Türkçe harf, tırnak ve ters bölü olamaz (adres/PUBLIC_BASE_URL ayarını kontrol et).')
    return u


def tspl_komutlari(plaka, url):
    """Etiketin TSPL komut satırları (liste). Gönderirken \\r\\n ile birleştirilir."""
    url = qr_url_dogrula(url)
    W, H = ETIKET_W_MM * NOKTA_MM, ETIKET_H_MM * NOKTA_MM
    xo, yo = _env_int('ETIKET_X_OFFSET', 24), _env_int('ETIKET_Y_OFFSET', 0)
    pl = plaka_yaz(plaka)
    kom = [f'SIZE {ETIKET_W_MM} mm,{ETIKET_H_MM} mm', f'GAP {min(max(_env_int("ETIKET_GAP_MM", 3), 0), 20)} mm,0 mm',
           f'DIRECTION {_env_int("ETIKET_YON", 1)}', 'REFERENCE 0,0',
           f'DENSITY {min(max(_env_int("ETIKET_YOGUNLUK", 8), 1), 15)}', 'SPEED 4', 'CLS']

    def yazi(x, y, font, metin):
        kom.append(f'TEXT {x + xo},{y + yo},"{font}",0,1,1,"{metin}"')
        kom.append(f'TEXT {x + xo + 1},{y + yo},"{font}",0,1,1,"{metin}"')      # 1 nokta kaydırıp tekrar: sahte kalın

    v, mod = _qr_bilgi(url)
    hucre = max(min((H - 20) // (17 + 4 * (v + 1)), 10), 3)    # yazıcı bir üst sürüm seçse bile taşmasın
    qr_w = mod * hucre
    qy = max(min((H - qr_w) // 2, H - (mod + 4) * hucre - 4), 8)
    kom.append(f'QRCODE {12 + xo},{qy + yo},M,{hucre},A,0,"{url}"')          # url doğrulandı (tırnak/boşluk/ASCII dışı yok): QR ile kayıtlı adres aynı
    sx = 12 + qr_w + 14
    sag = W - (sx + xo) - 6
    parcalar = pl.split(' ')                                  # '35','ABC','123' -> her biri kendi satırında, büyük
    uzun = max(len(p) for p in parcalar)                      # uzun/yabancı plakalarda yazı tipi küçülür, taşmaz
    font, yuk = next((f, h) for f, cw, h in (('5', 32, 48), ('4', 24, 32), ('3', 16, 24), ('2', 12, 20), ('1', 8, 12)) if uzun * cw + 1 <= sag or f == '1')
    govde = 24 + 4 + 24 + 14 + len(parcalar) * (yuk + 6)
    y = max((H - govde) // 2, 8)
    kelimeler = _baslik().split(' ', 1)                       # ilk kelime 1. satır, kalanı 2. satır (satır başına en fazla 9 karakter)
    satirlar = [k[:9] for k in kelimeler]
    mf = '3' if max(len(k) for k in satirlar) * 16 <= sag else '2'
    for i, k in enumerate(satirlar): yazi(sx, y + 28 * i, mf, k)
    y += 24 + 4 + 24 + 14
    for p in parcalar:
        yazi(sx, y, font, p); y += yuk + 6
    return kom


def tspl_bayt(komutlar, adet=1):
    adet = min(max(int(adet or 1), 1), 20)
    return ('\r\n' + '\r\n'.join(komutlar + [f'PRINT 1,{adet}']) + '\r\n').encode('ascii', 'replace')


# ----------------------------------------------------------------- gönderme
class YaziciZamanAsimi(TimeoutError):
    """Windows kuyruğuna yazma süresinde bitmedi; iş arka planda sürüyor olabilir."""


def _hata_mesaji(e):
    if isinstance(e, (YaziciBulunamadi, YaziciZamanAsimi)): return str(e)
    if isinstance(e, TimeoutError):
        return 'Yazıcı yanıt vermiyor. Kapağı, kâğıdı ve yazıcının açık olduğunu kontrol et.'
    if isinstance(e, FileNotFoundError) or getattr(e, 'errno', None) in (errno.ENOENT, errno.ENODEV, errno.ENXIO):
        return 'Yazıcı bağlı değil. USB kablosunu ve yazıcının açık olduğunu kontrol et.'
    if isinstance(e, PermissionError):
        return 'Yazıcı portuna izin yok. Kurulum notundaki "lp grubu" / udev adımını uygula.'
    if getattr(e, 'errno', None) == errno.EBUSY:
        return 'Yazıcı başka bir program tarafından kullanılıyor (CUPS kurulu olabilir). 10 sn sonra tekrar dene.'
    return 'Yazıcıya gönderilemedi. Yazıcıyı kapatıp açıp tekrar dene.'


_arka = None                         # zaman aşımına uğrayıp hâlâ çalışan yazdırma iş parçacığı


def _arka_suruyor():
    return _arka is not None and _arka.is_alive()


def _sinirli(fn, *args, sn=None):
    """fn'i ayrı iş parçacığında çalıştırır; sn içinde bitmezse YaziciZamanAsimi. Python iş parçacığını durduramaz:
    bu yüzden takılan iş _arka olarak izlenir ve BİTENE KADAR yeni baskı başlatılmaz (çift etiket çıkmasın)."""
    global _arka
    sn = WIN_ZAMAN_ASIMI_SN if sn is None else sn
    sonuc = {}
    def is_():
        try: fn(*args)
        except BaseException as ex: sonuc['hata'] = ex      # noqa: BLE001
    t = threading.Thread(target=is_, daemon=True); t.start(); t.join(sn)
    if t.is_alive():
        _arka = t
        raise YaziciZamanAsimi('Yazıcı süresinde yanıt vermedi; etiket GECİKMELİ basılabilir. Tekrar basmadan önce yazıcıya ve yazıcı kuyruğuna bak (kuyruk boşalana dek yeni baskı reddedilir).')
    if 'hata' in sonuc: raise sonuc['hata']


def gonder(veri):
    """Ham baytları yazıcıya yolla. (ok, mesaj) döner; asla istisna fırlatmaz."""
    tur, hedef, hata = _hedef_coz()
    if not _kilit.acquire(timeout=3):
        return False, 'Yazıcı şu an meşgul. Birkaç saniye sonra tekrar bas.'
    try:
        if _arka_suruyor():
            return False, 'Önceki yazdırma isteği hâlâ yazıcı kuyruğunda takılı. Etiket gecikmeli basılabilir; yazıcıyı kontrol et, kuyruk boşalınca tekrar dene.'
        if tur is None: raise YaziciBulunamadi(hata)
        if tur == 'win': _sinirli(_yaz_win, hedef, veri)
        elif tur == 'usb' and _WIN: _sinirli(_yaz_usb, hedef, veri)
        elif tur == 'usb':
            try: _yaz_usb(hedef, veri)
            except (PermissionError, FileNotFoundError):
                a = aygit_bul()
                if not os.path.exists(a) or os.environ.get('ETIKET_USB_ID', '').strip(): raise   # seçili yazıcı varsa başka aygıta düşme
                log.warning('Doğrudan USB olmadı, %s deneniyor', a); _yaz(a, veri)
        else: _yaz(hedef, veri)
        return True, 'Etiket yazıcıya gönderildi.'
    except Exception as e:                    # noqa: BLE001 - kullanıcıya anlaşılır mesaj, ayrıntı log'a
        log.warning('Etiket yazdırılamadı (%s): %r', hedef, e)
        return False, _hata_mesaji(e)
    finally:
        _kilit.release()


_cift_kilit = threading.Lock()


def etiket_bas(plaka, url, adet=1):
    """Araç etiketini yazdır. (ok, mesaj) döner. Çift dokunuş denetimi ATOMİKTİR: iki istek aynı anda gelse bile yalnızca biri geçer."""
    simdi = time.monotonic()
    with _cift_kilit:
        for k in [k for k, v in _son_gonderim.items() if simdi - v > 60]: del _son_gonderim[k]     # sözlük şişmesin
        if simdi - _son_gonderim.get(plaka, -99) < CIFT_DOKUNUS_SN:
            return False, 'Etiket az önce gönderildi. Çift basmamak için 3 saniye bekle.'
        onceki = _son_gonderim.get(plaka); _son_gonderim[plaka] = simdi          # yer ayır: gönderim bitmeden ikinci istek geçemesin
    try:
        ok, mesaj = gonder(tspl_bayt(tspl_komutlari(plaka, url), adet))
    except ValueError as e:                   # geçersiz QR adresi: kullanıcıya açık mesaj
        ok, mesaj = False, str(e)
    except Exception as e:                    # noqa: BLE001 - şablon/QR hatası da işi çökertmesin
        ok, mesaj = False, None; log.exception('Etiket hazırlanamadı: %r', e)
    if not ok:
        with _cift_kilit:                     # başarısız baskı yeniden denemeyi engellemesin
            if onceki is None: _son_gonderim.pop(plaka, None)
            else: _son_gonderim[plaka] = onceki
    return (ok, mesaj) if mesaj else (False, 'Etiket hazırlanamadı (iç hata). Kayıtlar data/uygulama.log dosyasında.')


# ----------------------------------------------------------------- yalnız telefon numarası etiketi (QR yok; araç torpidosuna konan hediye parça için)
def numara_duzenle(ham):
    """Numarayı etikette okunur satırlara böler. (satırlar, çarpan) döner; geçersizse ValueError.
    Türkiye numarası tam 11 hane olmalı (0532 111 22 33 / +90 532... / 532...): 3 satır, 2 kat büyük. Yabancı numara '+' ile başlamalı (8-15 hane), olduğu gibi 1 kat. Başka her şey (13 haneli rastgele sayı, 7 haneli kısa numara) reddedilir."""
    ham = ' '.join(str(ham or '').split())
    if not re.fullmatch(r'[0-9+() \-]{1,24}', ham): raise ValueError('Numara yalnızca rakam, boşluk, +, ( ) ve - içerebilir.')
    r = re.sub(r'\D', '', ham)
    yabanci = ham.startswith('+') or ham.startswith('00')        # yabancı numara yalnız + (veya 00) ile başlarsa kabul
    if len(r) == 12 and r.startswith('90'): r = '0' + r[2:]
    elif len(r) == 10 and r[0] == '5': r = '0' + r
    if not (len(r) == 11 and r[0] == '0') and not (yabanci and 8 <= len(r) <= 15):
        raise ValueError(f'Numara geçersiz: {len(r)} hane girdin. 11 haneli numara yaz (örn. 0532 111 22 33); yabancı numara + ile başlamalı.')
    if len(r) == 11 and r[0] == '0': return [r[:4], r[4:7], r[7:9] + ' ' + r[9:]], 2
    satirlar, su = [], ''
    for k in re.sub(r'[^0-9+() \-]', '', ham).split(' '):
        if len(k) > 13:                                   # boşluksuz uzun numara: dengeli parçalara böl (kesip atma)
            n = -(-len(k) // 13); b = -(-len(k) // n)
            if su: satirlar.append(su)
            satirlar.extend(k[i:i + b] for i in range(0, len(k) - b, b)); su = k[((len(k) - 1) // b) * b:]
        elif su and len(su) + 1 + len(k) > 13: satirlar.append(su); su = k
        else: su = (su + ' ' + k).strip()
    satirlar = [x for x in satirlar + [su] if x]
    if len(satirlar) > 4: raise ValueError('Numara etikete sığmıyor; daha kısa yaz.')
    return satirlar, 1


def numara_ofset():
    """Numara etiketinin kaydırması (x, y nokta). QR etiketinin ofsetinden bağımsızdır: gerçek baskıda yazı ~3,5 mm sağa kayıyor ve alt satır kenara değiyordu."""
    return _env_int('NUMARA_X_OFFSET', -4), _env_int('NUMARA_Y_OFFSET', -9)


def tspl_numara(numara):
    """Yalnız büyük, kalın numara yazan etiketin TSPL komutları (58 x 40 mm, ortalı)."""
    W, H = ETIKET_W_MM * NOKTA_MM, ETIKET_H_MM * NOKTA_MM
    xo, yo = numara_ofset()
    satirlar, m = numara_duzenle(numara)
    kom = [f'SIZE {ETIKET_W_MM} mm,{ETIKET_H_MM} mm', f'GAP {min(max(_env_int("ETIKET_GAP_MM", 3), 0), 20)} mm,0 mm',
           f'DIRECTION {_env_int("ETIKET_YON", 1)}', 'REFERENCE 0,0',
           f'DENSITY {min(max(_env_int("ETIKET_YOGUNLUK", 8), 1), 15)}', 'SPEED 4', 'CLS']
    cw, ch, ara = 32 * m, 48 * m, 6
    y = max((H - (len(satirlar) * ch + (len(satirlar) - 1) * ara)) // 2, 4)
    for t in satirlar:
        x = max((W - len(t) * cw) // 2, 0) + xo
        for kayma in (0, m):                                         # 1-2 nokta kaydırıp tekrar: sahte kalın
            kom.append(f'TEXT {x + kayma},{y + yo},"5",0,{m},{m},"{t}"')
        y += ch + ara
    return kom


def _cift_dokunus_gonder(anahtar, komut, adet, ad):
    """Komutu yazıcıya yollar; aynı içeriğin 3 sn içinde ikinci kez basılmasını engeller. (ok, mesaj) döner."""
    simdi = time.monotonic()
    with _cift_kilit:
        for k in [k for k, v in _son_gonderim.items() if simdi - v > 60]: del _son_gonderim[k]
        if simdi - _son_gonderim.get(anahtar, -99) < CIFT_DOKUNUS_SN:
            return False, 'Etiket az önce gönderildi. Çift basmamak için 3 saniye bekle.'
        onceki = _son_gonderim.get(anahtar); _son_gonderim[anahtar] = simdi
    try: ok, mesaj = gonder(tspl_bayt(komut, adet))
    except Exception as e:                    # noqa: BLE001
        ok, mesaj = False, None; log.exception('%s etiketi hazırlanamadı: %r', ad, e)
    if not ok:
        with _cift_kilit:
            if onceki is None: _son_gonderim.pop(anahtar, None)
            else: _son_gonderim[anahtar] = onceki
    return (ok, mesaj) if mesaj else (False, 'Etiket hazırlanamadı (iç hata). Kayıtlar data/uygulama.log dosyasında.')


def numara_bas(numara, adet=1):
    """Numara etiketini yazdır. (ok, mesaj) döner. Çift dokunuş denetimi etiket_bas ile aynı."""
    try: komut = tspl_numara(numara)
    except ValueError as e: return False, str(e)
    return _cift_dokunus_gonder('numara:' + re.sub(r'\D', '', str(numara)), komut, adet, 'Numara')


# ----------------------------------------------------------------- serbest yazı etiketi (QR Çıkar > Yazı sekmesi)
YAZI_MAX_SATIR = 3
YAZI_MAX_KARAKTER = 40                       # bir satıra yazılabilecek en çok karakter (yazılandan sonra boyuta sığıp sığmadığına bakılır)
YAZI_BOYUTLAR = {'kucuk': ('2', 1), 'orta': ('4', 1), 'buyuk': ('5', 1)}      # yazıcının kendi yazı tipi ve katı
_YAZI_OTO = (('5', 2), ('5', 1), ('4', 1), ('3', 1), ('2', 1), ('1', 1))      # "otomatik": sığan EN BÜYÜK boyut
_YAZI_KENAR = 8                                                                  # her kenarda 1 mm boşluk
_YAZI_ARA = 6


def _yazi_ascii(s):
    """Yazıcı Türkçe harfleri basamaz: ç→C, ş→S… Büyük harfe çevrilir. Tırnak ve ters bölü komutu bozacağından atılır."""
    s = str(s or '').translate(_TR).upper()
    return ' '.join(re.sub(r'[^A-Z0-9 .,:;!?/+()\-_@#%&=*]', '', s).split())


def _yazi_sigar(satirlar, font, m):
    cw, ch = _FONT[font][0] * m, _FONT[font][1] * m
    gen = (ETIKET_W_MM * NOKTA_MM - 2 * _YAZI_KENAR) // cw
    yuk = ETIKET_H_MM * NOKTA_MM - 2 * _YAZI_KENAR
    return max(len(t) for t in satirlar) <= gen and len(satirlar) * ch + (len(satirlar) - 1) * _YAZI_ARA <= yuk, gen


def yazi_duzenle(satirlar, boyut='otomatik'):
    """(temiz satırlar, font, kat) döner; geçersizse ValueError (kullanıcıya gösterilecek Türkçe mesajla)."""
    temiz = [_yazi_ascii(x) for x in (satirlar or [])]
    temiz = [x for x in temiz if x]
    if not temiz: raise ValueError('Etikete basılacak bir yazı yaz.')
    if len(temiz) > YAZI_MAX_SATIR: raise ValueError(f'En çok {YAZI_MAX_SATIR} satır yazabilirsin.')
    if max(len(x) for x in temiz) > YAZI_MAX_KARAKTER: raise ValueError(f'Bir satıra en çok {YAZI_MAX_KARAKTER} karakter yazılabilir.')
    if boyut == 'otomatik':
        for font, m in _YAZI_OTO:
            if _yazi_sigar(temiz, font, m)[0]: return temiz, font, m
        raise ValueError('Yazı en küçük boyuta bile sığmıyor; satırları kısalt veya böl.')
    if boyut not in YAZI_BOYUTLAR: raise ValueError('Geçersiz boyut.')
    font, m = YAZI_BOYUTLAR[boyut]
    ok, gen = _yazi_sigar(temiz, font, m)
    if not ok:
        raise ValueError(f'Bu boyutta bir satıra en çok {gen} karakter sığar (en uzun satır {max(len(x) for x in temiz)}). Boyutu küçült ya da "Otomatik" seç.')
    return temiz, font, m


def tspl_yazi(satirlar, boyut='otomatik'):
    """Serbest yazı etiketinin TSPL komutları (58 x 40 mm, yatay ve dikey ortalı, QR yok)."""
    temiz, font, m = yazi_duzenle(satirlar, boyut)
    W, H = ETIKET_W_MM * NOKTA_MM, ETIKET_H_MM * NOKTA_MM
    xo, yo = numara_ofset()                                   # QR etiketinden bağımsız, yalnız-yazı etiketlerinin kayması
    cw, ch = _FONT[font][0] * m, _FONT[font][1] * m
    kom = [f'SIZE {ETIKET_W_MM} mm,{ETIKET_H_MM} mm', f'GAP {min(max(_env_int("ETIKET_GAP_MM", 3), 0), 20)} mm,0 mm',
           f'DIRECTION {_env_int("ETIKET_YON", 1)}', 'REFERENCE 0,0',
           f'DENSITY {min(max(_env_int("ETIKET_YOGUNLUK", 8), 1), 15)}', 'SPEED 4', 'CLS']
    y = max((H - (len(temiz) * ch + (len(temiz) - 1) * _YAZI_ARA)) // 2, 4)
    kalin = (0, m) if font in ('4', '5') else (0,)             # büyük yazıda 1-2 nokta kaydırıp tekrar: sahte kalın (küçükte harfler birleşir)
    for t in temiz:
        x = max((W - len(t) * cw) // 2, 0) + xo
        for kayma in kalin: kom.append(f'TEXT {x + kayma},{y + yo},"{font}",0,{m},{m},"{t}"')
        y += ch + _YAZI_ARA
    return kom


def yazi_bas(satirlar, boyut='otomatik', adet=1):
    """Serbest yazı etiketini yazdır. (ok, mesaj) döner. İçerik günlüğe/belleğe düz yazılmaz (anahtar özetlenir)."""
    try: komut = tspl_yazi(satirlar, boyut)
    except ValueError as e: return False, str(e)
    import hashlib
    ozet = hashlib.sha256('\n'.join(komut[7:]).encode()).hexdigest()[:16]
    return _cift_dokunus_gonder('yazi:' + ozet, komut, adet, 'Yazı')


# ----------------------------------------------------------------- IBAN etiketi (QR Çıkar > Yazı > IBAN)
IBAN_AD_MAX = 30


def iban_duzenle(iban):
    """IBAN'ı boşluksuz büyük harfe çevirir ve doğrular (yalnız TR: 'TR' + 24 rakam, mod 97 sağlaması). Geçersizse ValueError."""
    t = re.sub(r'\s', '', str(iban or '')).upper()
    if not t: raise ValueError('IBAN yaz.')
    if not re.fullmatch(r'[A-Z0-9]+', t): raise ValueError('IBAN yalnızca harf ve rakam içerebilir (boşluk serbest).')
    if not t.startswith('TR'): raise ValueError('Türkiye IBAN\'ı TR ile başlamalı.')
    if len(t) != 26 or not t[2:].isdigit(): raise ValueError(f'IBAN "TR" + 24 rakam olmalı (26 karakter); şu an {len(t)} karakter.')
    if int(''.join(str(int(c, 36)) for c in t[4:] + t[:4])) % 97 != 1:
        raise ValueError('IBAN doğrulama sağlaması tutmuyor: bir hane yanlış yazılmış olabilir. Tekrar kontrol et.')
    return t


def _iban_satirlari(t):
    """Tek satır: TR33 0006 1005 1978 6457 8413 26 (32 karakter, 4'lü gruplar; font 2'de 384 nokta = etiket genişliğine sığar)."""
    g = [t[:4]] + [t[i:i + 4] for i in range(4, 26, 4)]
    return (' '.join(g),)


def tspl_iban(iban, ad=''):
    """İsteğe bağlı ad-soyad satırı + tek satır IBAN; 58 x 40 mm, ortalı, QR yok."""
    t = iban_duzenle(iban)
    ad = _yazi_ascii(ad)
    if len(ad) > IBAN_AD_MAX: raise ValueError(f'Ad soyad en çok {IBAN_AD_MAX} karakter olabilir.')
    W, H = ETIKET_W_MM * NOKTA_MM, ETIKET_H_MM * NOKTA_MM
    xo, yo = numara_ofset()
    satirlar = []                                              # (yazı, font, ...)
    if ad: satirlar.append((ad, '4' if len(ad) <= 18 else '3' if len(ad) <= 28 else '2'))
    satirlar += [(x, '2') for x in _iban_satirlari(t)]                 # tek satır: 32 karakter ancak font 2 ile sığar
    kom = [f'SIZE {ETIKET_W_MM} mm,{ETIKET_H_MM} mm', f'GAP {min(max(_env_int("ETIKET_GAP_MM", 3), 0), 20)} mm,0 mm',
           f'DIRECTION {_env_int("ETIKET_YON", 1)}', 'REFERENCE 0,0',
           f'DENSITY {min(max(_env_int("ETIKET_YOGUNLUK", 8), 1), 15)}', 'SPEED 4', 'CLS']
    ara_ad = 18                                                # ad ile IBAN arası biraz daha açık
    toplam = sum(_FONT[f][1] for _, f in satirlar) + _YAZI_ARA * (len(satirlar) - 1) + (ara_ad - _YAZI_ARA if ad else 0)
    y = max((H - toplam) // 2, 4)
    for i, (txt, f) in enumerate(satirlar):
        cw, ch = _FONT[f]
        x = max((W - len(txt) * cw) // 2, 0) + xo
        for kayma in ((0, 1) if f in ('2', '4') else (0,)): kom.append(f'TEXT {x + kayma},{y + yo},"{f}",0,1,1,"{txt}"')
        y += ch + (ara_ad if (ad and i == 0) else _YAZI_ARA)
    return kom


def iban_bas(iban, ad='', adet=1):
    """IBAN etiketini yazdır. (ok, mesaj) döner. İçerik günlüğe düz yazılmaz."""
    try: komut = tspl_iban(iban, ad)
    except ValueError as e: return False, str(e)
    import hashlib
    ozet = hashlib.sha256('\n'.join(komut[7:]).encode()).hexdigest()[:16]
    return _cift_dokunus_gonder('iban:' + ozet, komut, adet, 'IBAN')


# ----------------------------------------------------------------- önizleme (yaklaşık; gerçek yazı tipleri biraz farklıdır)
_FONT = {'1': (8, 12), '2': (12, 20), '3': (16, 24), '4': (24, 32), '5': (32, 48)}


def onizleme_png(komutlar, ofset=None):
    """TSPL komutlarından kabaca bir PNG üretir: yerleşimin sığıp sığmadığını yazıcı olmadan görmek için."""
    from PIL import Image, ImageDraw, ImageFont
    import qrcode
    w = h = 0
    for k in komutlar:
        m = re.match(r'SIZE (\d+) mm,(\d+) mm', k)
        if m: w, h = int(m.group(1)) * NOKTA_MM, int(m.group(2)) * NOKTA_MM
    im = Image.new('L', (w, h), 255); d = ImageDraw.Draw(im)
    # ETIKET_X/Y_OFFSET yazıcının kağıda kaymasını telafi eder; önizleme kağıtta görünecek hâli gösterir, o yüzden ofset geri çıkarılır
    xo, yo = ofset if ofset is not None else (_env_int('ETIKET_X_OFFSET', 24), _env_int('ETIKET_Y_OFFSET', 0))
    kok = os.path.dirname(os.path.abspath(__file__))     # app/ (static/fonts burada)
    # Önce pakete eklenen yazı tipi (Windows/Linux fark etmez), yoksa sistemdekiler; hiçbiri yoksa küçük varsayılan yazı tipi
    yol = next((p for p in (os.path.join(kok, 'static', 'fonts', 'DejaVuSansMono-Bold.ttf'),
                            r'C:\Windows\Fonts\consolab.ttf', r'C:\Windows\Fonts\courbd.ttf',
                            '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf') if os.path.exists(p)), None)
    fontlar = {}
    for k in komutlar:
        m = re.match(r'TEXT (-?\d+),(-?\d+),"(\w)",0,(\d+),(\d+),"(.*)"$', k)
        if m:
            x, y, f, xm, ym, t = int(m[1]) - xo, int(m[2]) - yo, m[3], int(m[4]), int(m[5]), m[6]
            cw, ch = _FONT.get(f, (16, 24))
            for i, c in enumerate(t):
                g = Image.new('L', (cw, ch), 255); gd = ImageDraw.Draw(g)
                if ch not in fontlar: fontlar[ch] = ImageFont.truetype(yol, int(ch * 0.85)) if yol else ImageFont.load_default()
                fnt = fontlar[ch]
                gd.text((cw // 2, ch // 2), c, font=fnt, fill=0, anchor='mm')
                g = g.resize((cw * xm, ch * ym)); im.paste(g, (x + i * cw * xm, y))
            continue
        m = re.match(r'QRCODE (-?\d+),(-?\d+),(\w),(\d+),\w,0,"(.*)"$', k)
        if m:
            x, y, hc, url = int(m[1]) - xo, int(m[2]) - yo, int(m[4]), m[5]
            q = qrcode.QRCode(error_correction=0, border=0); q.add_data(url); q.make(fit=True)
            for r_, satir in enumerate(q.get_matrix()):
                for c_, v in enumerate(satir):
                    if v: d.rectangle((x + c_ * hc, y + r_ * hc, x + (c_ + 1) * hc - 1, y + (r_ + 1) * hc - 1), fill=0)
            continue
        m = re.match(r'BOX (\d+),(\d+),(\d+),(\d+),(\d+)', k)
        if m:
            x1, y1, x2, y2, t = map(int, m.groups())
            for i in range(t): d.rectangle((x1 + i, y1 + i, x2 - i, y2 - i), outline=0)
    b = io.BytesIO(); im.convert('1').save(b, 'PNG', dpi=(203, 203)); return b.getvalue()
