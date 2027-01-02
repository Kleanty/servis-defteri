"""Düzenlenebilir listeler: data/markalar.txt (marka + model önerileri) ve data/listeler.txt (yakıt, şanzıman, hazır işlemler).

- Dosyalar ilk açılışta hazır içerikle KENDİLİĞİNDEN oluşturulur; sonra elle düzenlenir (güncelleme data klasörüne dokunmaz).
- Değişiklik yeniden başlatma gerekmeden geçerli olur (dosya değişim zamanı kontrol edilir).
- Bozuk satır atlanır; dosya hiç okunamıyorsa hazır liste kullanılır. Uygulama bu yüzden açılmaz hâle gelmez.
"""
import os, re, threading

MAX_MARKA, MAX_MODEL, MAX_KISA, MAX_ISLEM_KATEGORI, MAX_ISLEM = 200, 150, 40, 40, 400
_KILIT = threading.Lock()
_ONBELLEK = {}      # yol -> (değişim zamanı, boyut, değer)

# Hazır listeler kodun içinde değil, paketle gelen app/varsayilan/ klasöründedir.
PAKET_DIZIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'varsayilan')
# Paket dosyası da okunamazsa (silinmişse) uygulamanın açılabilmesi için asgari liste.
SON_CARE = {'yakit': ['Benzin', 'Dizel', 'Benzin + LPG'], 'sanziman': ['Manuel', 'Otomatik', 'Yarı otomatik'], 'islem': []}

def _oku_metin(yol):
    with open(yol, 'rb') as k: ham = k.read(2_000_000)
    if ham[:2] in (b'\xff\xfe', b'\xfe\xff'):                      # Not Defteri'nde "Unicode" kaydedilmiş (UTF-16)
        try: return ham.decode('utf-16')
        except UnicodeDecodeError: pass
    try: return ham.decode('utf-8-sig')
    except UnicodeDecodeError: return ham.decode('cp1254', errors='replace')   # Windows Not Defteri'nin eski kodlaması

def _paket_yolu(ad): return os.path.join(PAKET_DIZIN, ad)

def _yaz_yoksa(yol, paket_ad):
    """Dosya yoksa paketle gelen hazır dosyayı kopyala (yarım dosya kalmasın diye geçici dosya + yeniden adlandırma). Yazılamazsa sessizce geç."""
    if os.path.exists(yol): return
    try:
        os.makedirs(os.path.dirname(yol), exist_ok=True)
        gecici = yol + '.tmp'
        with open(_paket_yolu(paket_ad), 'rb') as k, open(gecici, 'wb') as f: f.write(k.read())
        os.replace(gecici, yol)
    except OSError: pass

def _paketten(cozumle, paket_ad, son_care):
    try: deger = cozumle(_oku_metin(_paket_yolu(paket_ad)))
    except Exception: deger = None
    return deger or son_care

def _onbellekli(yol, cozumle, paket_ad, son_care):
    _yaz_yoksa(yol, paket_ad)
    try:
        st = os.stat(yol); anahtar = (st.st_mtime_ns, st.st_size)
    except OSError:
        return _paketten(cozumle, paket_ad, son_care)
    with _KILIT:
        eski = _ONBELLEK.get(yol)
        if eski and eski[0] == anahtar: return eski[1]
    try:
        deger = cozumle(_oku_metin(yol))
    except Exception:
        deger = None
    if not deger: deger = _paketten(cozumle, paket_ad, son_care)
    with _KILIT: _ONBELLEK[yol] = (anahtar, deger)
    return deger

# ---------------- marka + model ----------------
def _marka_cozumle(metin):
    sira, modeller, goruldu = [], {}, set()
    for satir in metin.splitlines():
        satir = satir.strip()
        if not satir or satir.startswith('#'): continue
        marka, _, geri = satir.partition(':')
        marka = marka.strip()[:MAX_KISA]
        if not marka or marka.casefold() in goruldu or len(sira) >= MAX_MARKA: continue
        goruldu.add(marka.casefold()); sira.append(marka)
        md, mg = [], set()
        for x in geri.split(','):
            x = x.strip()[:MAX_KISA]
            if x and x.casefold() not in mg and len(md) < MAX_MODEL: mg.add(x.casefold()); md.append(x)
        modeller[marka] = md
    return (sira, modeller) if sira else None

def markalar(yol):
    """(marka listesi, {marka: [modeller]}) döndürür."""
    return _onbellekli(yol, _marka_cozumle, 'markalar.txt', ([], {}))

# ---------------- yakıt, şanzıman, hazır işlemler ----------------
_TR = str.maketrans('ıİşŞğĞüÜöÖçÇ', 'iisSgGuUoOcC')
def _ad(s): return s.translate(_TR).casefold().strip()

def _liste_cozumle(metin):
    yakit, sanziman, kat, bolum = [], [], [], None
    for satir in metin.splitlines():
        satir = satir.strip()
        if not satir or satir.startswith('#'): continue
        m = re.match(r'^\[(.+)\]$', satir)
        if m:
            ad = m.group(1).strip(); k = _ad(ad)
            if k.startswith('yak'): bolum = yakit
            elif k.startswith('sanziman'): bolum = sanziman
            elif k.startswith('islem'):
                _, _, rest = ad.partition(':'); rest = rest.strip(); simge = '🔧'
                ilk, _, kalan = rest.partition(' ')
                if kalan and not any(c.isalnum() for c in ilk): simge, rest = ilk, kalan.strip()
                if rest and len(kat) < MAX_ISLEM_KATEGORI: kat.append((simge[:8], rest[:50], [])); bolum = kat[-1][2]
                else: bolum = None
            else: bolum = None
            continue
        if bolum is None: continue
        kisa = bolum is yakit or bolum is sanziman
        deger = satir[:MAX_KISA] if kisa else satir[:80]
        if len(bolum) < (20 if kisa else MAX_ISLEM) and deger not in bolum: bolum.append(deger)
    return {'yakit': yakit, 'sanziman': sanziman, 'islem': [k for k in kat if k[2]]}

def listeler(yol):
    """{'yakit': [...], 'sanziman': [...], 'islem': [(simge, ad, [işlemler])]}; dosyada eksik bölüm paketle gelen hazır listeden tamamlanır."""
    def coz(metin):
        d = _liste_cozumle(metin)
        if all(d[k] for k in d): return d
        hazir = _paketten(_liste_cozumle, 'listeler.txt', SON_CARE)
        return {k: (d[k] or hazir[k]) for k in d} if any(d.values()) else None
    return _onbellekli(yol, coz, 'listeler.txt', dict(SON_CARE))
