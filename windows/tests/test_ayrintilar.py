"""share.google linkleri, harita gömme yedeği, deneme etiketi başlığı, etiket konumu, buton adları, Eklediklerim arayüzü."""
import os, re, subprocess, sys, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, 'scripts'))
import konum_coz as K   # noqa: E402


def oku(*p):
    with open(os.path.join(KOK, *p), encoding='utf-8') as f: return f.read()


class Sahte:
    def __init__(self, url): self.url = url
    def geturl(self): return self.url
    def __enter__(self): return self
    def __exit__(self, *a): return False


class ShareGoogle(unittest.TestCase):
    def test_share_google_kabul_edilir(self):
        self.assertEqual(K.link_temizle('https://share.google/61ihbzQfwCvLRi32V'), 'https://share.google/61ihbzQfwCvLRi32V')
        self.assertEqual(K.link_temizle('share.google/abc'), 'https://share.google/abc')

    def test_taklit_alan_adlari_reddedilir(self):
        for kotu in ('https://share.google.evil.com/x', 'https://evilshare.google/x', 'https://notshare.google.attacker.net/x', 'https://share.google@evil.com/x', 'https://evil.com/share.google'):
            with self.assertRaises(ValueError, msg=kotu): K.link_temizle(kotu)

    def test_yonlendirme_haritaya_cozulur(self):
        hedef = 'https://www.google.com/maps/place/Mestan+Oto/@38.4617,27.2204,17z/data=!3d38.4617!4d27.2204'
        son = K.kisa_ac('https://share.google/xyz', acici=lambda istek, timeout=0: Sahte(hedef))
        b = K.cozumle(son)
        self.assertEqual(b['ad'], 'Mestan Oto'); self.assertEqual(b['enlem'], '38.4617')

    def test_yonlendirme_aramaya_giderse_ad_alinir(self):
        hedef = 'https://www.google.com/search?q=Mestan+Oto+Bornova&hl=tr'
        b = K.cozumle(K.kisa_ac('https://share.google/xyz', acici=lambda istek, timeout=0: Sahte(hedef)))
        self.assertEqual(b['ad'], 'Mestan Oto Bornova'); self.assertIn('output=embed', K.gomulu_harita(b))

    def test_yonlendirme_google_disina_giderse_reddedilir(self):
        with self.assertRaises(ValueError): K.kisa_ac('https://share.google/xyz', acici=lambda istek, timeout=0: Sahte('https://evil.example.com/maps'))


class Ayrintilar(unittest.TestCase):
    def test_harita_gomme_adresten_uretilir(self):
        kod = "import sys; sys.path.insert(0,'app'); import app as A; print('EMBED=' + A.HARITA_EMBED_URL)"
        d = tempfile.mkdtemp(); 
        for adres, embed, bek in (('7416/1 Sk. Bornova', '', True), ('', '', False), ('7416/1 Sk.', 'https://www.google.com/maps/embed?pb=ozel', 'ozel')):
            env = dict(os.environ, ISLETME_ADI='Mestan Oto', ISLETME_ADRES=adres, HARITA_EMBED_URL=embed, FORCE_HTTPS_COOKIE='0')
            import shutil; p = os.path.join(d, 'p'); shutil.rmtree(p, ignore_errors=True); shutil.copytree(KOK, p, ignore=shutil.ignore_patterns('data', '__pycache__', 'tests', '.env'))
            r = subprocess.run([sys.executable, '-c', kod], cwd=p, env=env, capture_output=True, text=True, timeout=60)
            cikti = next((l[6:] for l in r.stdout.splitlines() if l.startswith('EMBED=')), None)
            self.assertIsNotNone(cikti, r.stdout + r.stderr[-300:])
            if bek is True: self.assertIn('output=embed', cikti); self.assertIn('Mestan', cikti); self.assertNotIn(' ', cikti)
            elif bek is False: self.assertEqual(cikti, '')
            else: self.assertIn('ozel', cikti)

    def test_deneme_etiketi_sabit_baslik(self):
        self.assertIn("'ETIKET_BASLIK'] = 'SERVIS DEFTERI'", oku('scripts', 'etiket_deneme.py'))

    def test_etiket_2mm_yukari(self):
        kod = ("import sys; sys.path.insert(0, %r); import etiket_yazici as E\n"
               "print(next(k for k in E.tspl_komutlari('34ABC123','https://x.example/q/1') if k.startswith('QRCODE')))" % os.path.join(KOK, 'app'))
        def qy(**ek):
            r = subprocess.run([sys.executable, '-c', kod], capture_output=True, text=True, env=dict(os.environ, **ek), cwd=tempfile.gettempdir(), timeout=60)
            return int(re.match(r'QRCODE \d+,(\d+),', r.stdout).group(1))
        eski = qy(ETIKET_Y_OFFSET='16'); yeni = qy()
        self.assertEqual(eski - yeni, 16)            # 16 nokta = 2 mm (203 dpi, 8 nokta/mm)

    def test_buton_adlari(self):
        h = oku('app', 'templates', 'hareketler.html')
        self.assertIn('Adı değiştir', h); self.assertNotIn('Adı kaydet', h); self.assertIn('>Ara</a>', h); self.assertNotIn('>Süz<', h)

    def test_eklediklerim_emojisiz_svg(self):
        e = oku('app', 'templates', 'eklediklerim.html')
        for emoji in ('🗑', '➕', '⭐'): self.assertNotIn(emoji, e)
        self.assertGreaterEqual(e.count('<svg'), 3)


if __name__ == '__main__':
    unittest.main()
