#!/usr/bin/env python3
"""Google Haritalar linkinden işletme adı ve konumu okur, .env dosyasına yazar (vitrin sayfasında "Yol tarifi" düğmesi + harita).

Kullanım:
  python scripts/konum_coz.py             link sorar (Haritalar'da işletmeni aç > Paylaş > Bağlantıyı kopyala; buraya yapıştır)
  python scripts/konum_coz.py LINK        linki argüman olarak alır
  python scripts/konum_coz.py --kurulum   ilk kurulumda: boş geçilebilir
Çıkış kodu: 0 = ayar yazıldı (uygulama yeniden başlatılmalı), 3 = değişiklik yok, 1 = hata.
Not: Linkten yalnızca işletme ADI ve KONUM okunur. Telefon, adres ve Google puanı linkte bulunmaz (Google Places API anahtarı gerekir)."""
import os, re, sys, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import ISLETME, env_oku, env_yaz, env_yukle, utf8_cikti

IZINLI = re.compile(r'^(?:[a-z0-9-]+\.)*google\.[a-z]{2,3}(?:\.[a-z]{2})?$|^maps\.app\.goo\.gl$|^goo\.gl$|^g\.co$|^share\.google$')
KISA = ('maps.app.goo.gl', 'goo.gl', 'g.co', 'share.google')
SAYI = r'(-?\d{1,3}(?:\.\d+)?)'


def link_temizle(ham):
    """Yapıştırılan metni güvenli bir https Google Haritalar adresine çevirir; değilse ValueError."""
    s = (ham or '').strip().strip('"\'<>')
    if not s: raise ValueError('Link bos.')
    if not re.match(r'^[a-z][a-z0-9+.-]*://', s, re.I): s = 'https://' + s
    u = urllib.parse.urlsplit(s)
    host = (u.hostname or '').lower()
    if u.scheme.lower() not in ('http', 'https') or u.username or u.port or not IZINLI.match(host):
        raise ValueError('Bu bir Google Haritalar linki gibi gorunmuyor (google.com/maps, maps.app.goo.gl ya da share.google ile baslamali).')
    return urllib.parse.urlunsplit(('https', host, u.path, u.query, ''))


def _gercek_adres(url):
    """consent.google.com gibi ara sayfalar varsa asıl adresi (continue=...) çıkarır."""
    u = urllib.parse.urlsplit(url)
    if (u.hostname or '').startswith('consent.'):
        devam = urllib.parse.parse_qs(u.query).get('continue', [''])[0]
        if devam: return devam
    return url


def kisa_ac(url, acici=None):
    """maps.app.goo.gl gibi kısa linkleri açıp yönlendirmeyi izler; son adres yine Google olmalı."""
    if (urllib.parse.urlsplit(url).hostname or '') not in KISA: return url
    istek = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) ServisDefteri', 'Accept-Language': 'tr'})
    with (acici or urllib.request.urlopen)(istek, timeout=12) as r: son = _gercek_adres(r.geturl())
    return link_temizle(son)


def _koordinat_gecerli(a, b):
    return -90 <= float(a) <= 90 and -180 <= float(b) <= 180


def cozumle(url):
    """URL'den {'ad', 'enlem', 'boylam'} çıkarır (bulunamayan alan None). Ağa gitmez."""
    u = urllib.parse.urlsplit(url); yol = urllib.parse.unquote(u.path + ('?' + u.query if u.query else '')); sorgu = urllib.parse.parse_qs(u.query)
    ad = enlem = boylam = None
    m = re.search(r'/maps/(?:place|search)/([^/@?]+)', u.path)
    if m: ad = urllib.parse.unquote_plus(m.group(1))
    if not ad:
        for k in ('q', 'query'):
            if sorgu.get(k): ad = sorgu[k][0]; break
    if ad and re.match(r'^\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*$', ad): ad = None          # "37.1,35.2" bir ad degildir
    ad = re.sub(r'\s+', ' ', ad or '').strip()[:60] or None
    for kalip in (r'!3d' + SAYI + r'!4d' + SAYI, r'@' + SAYI + r',' + SAYI, r'(?:[?&](?:ll|q|query|destination)=)' + SAYI + r',\s*' + SAYI):
        m = re.search(kalip, yol)
        if m and _koordinat_gecerli(m.group(1), m.group(2)): enlem, boylam = m.group(1), m.group(2); break
    return {'ad': ad, 'enlem': enlem, 'boylam': boylam}


def gomulu_harita(bilgi):
    """Vitrin sayfasındaki harita çerçevesi için adres (API anahtarı gerektirmez). Konum yoksa None."""
    if bilgi.get('enlem'): return 'https://www.google.com/maps?q=%s,%s&z=17&hl=tr&output=embed' % (bilgi['enlem'], bilgi['boylam'])
    if bilgi.get('ad'): return 'https://www.google.com/maps?q=%s&z=16&hl=tr&output=embed' % urllib.parse.quote(bilgi['ad'])
    return None


def buyuk_harf(s):
    return s.replace('i', 'İ').replace('ı', 'I').upper()


def uygula(link, bilgi, ad_kullan, kok=None):
    """Ayarları data/isletme.env'e yazar. Döndürdüğü liste: yazılan anahtarlar."""
    yazilan = []
    env_yaz('HARITA_LINK', link, kok, ISLETME); yazilan.append('HARITA_LINK')
    g = gomulu_harita(bilgi)
    if g: env_yaz('HARITA_EMBED_URL', g, kok, ISLETME); yazilan.append('HARITA_EMBED_URL')
    if ad_kullan and bilgi.get('ad'):
        env_yaz('ISLETME_ADI', bilgi['ad'], kok, ISLETME); env_yaz('ETIKET_BASLIK', buyuk_harf(bilgi['ad'])[:18], kok, ISLETME); yazilan += ['ISLETME_ADI', 'ETIKET_BASLIK']
    return yazilan


def _sor(metin, varsayilan=''):
    try: return input(metin).strip()
    except EOFError: return varsayilan


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv); utf8_cikti(); env_yukle()
    kurulum = '--kurulum' in argv; args = [a for a in argv if not a.startswith('--')]
    print('Google Haritalar konumu: Haritalar uygulamasinda isletmeni ac > Paylas > Baglantiyi kopyala, buraya yapistir (sag tik).')
    ham = args[0] if args else _sor('   Google Haritalar linki (bos birakip Enter = simdilik gec): ')
    if not ham: print('   Konum atlandi. Sonra: SERVIS-DEFTERI.bat > Konum (Windows) / ./servis konum (Linux).'); return 3
    try: link = link_temizle(ham)
    except ValueError as e: print('   !! ' + str(e)); return 3 if kurulum else 1
    bilgi = {'ad': None, 'enlem': None, 'boylam': None}
    try: bilgi = cozumle(kisa_ac(link))
    except (OSError, ValueError) as e:
        print('   !! Link acilamadi (%s). Link aynen kaydedilecek; isletme adi/konum otomatik alinamadi.' % (getattr(e, 'reason', None) or e))
    if not bilgi['ad'] and not bilgi['enlem']:
        print('   !! Linkten isletme adi/konum cikarilamadi. Link yine kaydedildi ("Yol tarifi" dugmesi calisir); harita icin adres/isletme adi kullanilir.')
        print('      Haritalar uygulamasinda isletmeni ac > Paylas > "Baglantiyi kopyala" ile alinan maps.app.goo.gl linki en iyi sonucu verir.')
    if bilgi['ad']: print('   Bulunan isletme : ' + bilgi['ad'])
    if bilgi['enlem']: print('   Konum           : %s, %s' % (bilgi['enlem'], bilgi['boylam']))
    ad_kullan = False
    if bilgi['ad']:
        mevcut = env_oku('ISLETME_ADI', None, ISLETME) or env_oku('ISLETME_ADI'); varsayilan_evet = mevcut in ('', 'Servis Defteri')
        c = _sor('   Isletme adi "%s" olarak kullanilsin mi? [%s] ' % (bilgi['ad'], 'E/h' if varsayilan_evet else 'e/H'), 'e' if varsayilan_evet else 'h').lower()
        ad_kullan = c.startswith('e') or (not c and varsayilan_evet)
    yazilan = uygula(link, bilgi, ad_kullan)
    print('   Kaydedildi: ' + ', '.join(yazilan) + '.')
    print('   (Telefon, adres ve Google puani linkten alinamaz; gerekirse Ozellestir (SERVIS-DEFTERI.bat / ./servis ozellestir) ile yaz.)')
    if not kurulum: print('   Degisikligin gorunmesi icin uygulama yeniden baslatilir.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
