import os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import _ortam, konum_coz as K, domain_bagla as D


class _Yanit:
    def __init__(self, url='', govde=b'ok', kod=200): self._u, self._g, self.status = url, govde, kod
    def geturl(self): return self._u
    def read(self, n=-1): return self._g
    def __enter__(self): return self
    def __exit__(self, *a): return False


class EnvYazTest(unittest.TestCase):
    def setUp(self): self.k = tempfile.mkdtemp()
    def _env(self, metin, nl=None):
        with open(os.path.join(self.k, '.env'), 'w', encoding='utf-8', newline='') as f: f.write(metin)
    def _oku(self):
        with open(os.path.join(self.k, '.env'), encoding='utf-8', newline='') as f: return f.read()

    def test_gunceller_ekler_ve_yorumu_korur(self):
        self._env('# not\nA_ANAHTAR=1\n# YENI_AYAR=\nB_AYAR=eski\n')
        _ortam.env_yaz('B_AYAR', 'yeni', self.k); _ortam.env_yaz('C_AYAR', 'x', self.k)
        self.assertEqual(self._oku(), '# not\nA_ANAHTAR=1\n# YENI_AYAR=\nB_AYAR=yeni\nC_AYAR=x\n')
        self.assertEqual(_ortam.env_oku('B_AYAR', self.k), 'yeni')

    def test_crlf_korunur_ve_satir_sonu_temizlenir(self):
        self._env('A_ANAHTAR=1\r\nB_AYAR=2\r\n')
        _ortam.env_yaz('B_AYAR', 'iki\nSATIR=3', self.k)
        self.assertEqual(self._oku(), 'A_ANAHTAR=1\r\nB_AYAR=iki SATIR=3\r\n')

    def test_gecersiz_ad_reddedilir(self):
        with self.assertRaises(ValueError): _ortam.env_yaz('kucuk', 'x', self.k)


class KonumTest(unittest.TestCase):
    def test_uzun_place_linki(self):
        u = 'https://www.google.com/maps/place/Taner+M%C3%BChendislik/@37.0123,35.3211,17z/data=!3m1!4b1!4m6!3m5!1s0x0:0x1!8m2!3d37.0100!4d35.3200'
        b = K.cozumle(K.link_temizle(u))
        self.assertEqual((b['ad'], b['enlem'], b['boylam']), ('Taner Mühendislik', '37.0100', '35.3200'))    # !3d!4d (yer) @ (görünüm) merkezinden önce gelir

    def test_at_ve_q_koordinati(self):
        self.assertEqual(K.cozumle('https://www.google.com/maps/@37.1,35.2,15z')['enlem'], '37.1')
        b = K.cozumle('https://www.google.com/maps?q=37.1,35.2'); self.assertEqual((b['ad'], b['enlem']), (None, '37.1'))
        self.assertEqual(K.cozumle('https://www.google.com/maps/search/Oto+Servis+Adana/')['ad'], 'Oto Servis Adana')

    def test_gecersiz_koordinat_ve_yabanci_alan_reddedilir(self):
        self.assertIsNone(K.cozumle('https://www.google.com/maps/@137.1,235.2,15z')['enlem'])
        for kotu in ('https://evil.example.com/maps/place/X', 'https://google.com.evil.com/maps', 'https://user@www.google.com/maps', 'javascript:alert(1)', ''):
            with self.assertRaises(ValueError, msg=kotu): K.link_temizle(kotu)
        self.assertEqual(K.link_temizle('maps.app.goo.gl/abc123'), 'https://maps.app.goo.gl/abc123')

    def test_kisa_link_acilir_ve_consent_ara_sayfasi_asilir(self):
        hedef = 'https://www.google.com/maps/place/Servis+X/@37.5,35.5,17z'
        self.assertEqual(K.kisa_ac('https://maps.app.goo.gl/x', acici=lambda i, timeout: _Yanit(hedef)), hedef)
        consent = 'https://consent.google.com/m?continue=' + hedef.replace(':', '%3A').replace('/', '%2F') + '&gl=DE'
        self.assertEqual(K.cozumle(K.kisa_ac('https://maps.app.goo.gl/x', acici=lambda i, timeout: _Yanit(consent)))['ad'], 'Servis X')
        with self.assertRaises(ValueError): K.kisa_ac('https://maps.app.goo.gl/x', acici=lambda i, timeout: _Yanit('https://evil.example.com/'))

    def test_uygula_env_yazar(self):
        k = tempfile.mkdtemp(); open(os.path.join(k, '.env'), 'w').write('ISLETME_ADI=Servis Defteri\n')
        y = K.uygula('https://maps.app.goo.gl/x', {'ad': 'Taner Mühendislik', 'enlem': '37.1', 'boylam': '35.2'}, True, k)
        self.assertEqual(y, ['HARITA_LINK', 'HARITA_EMBED_URL', 'ISLETME_ADI', 'ETIKET_BASLIK'])
        self.assertEqual(_ortam.env_oku('ETIKET_BASLIK', k, _ortam.ISLETME), 'TANER MÜHENDİSLİK')      # işletme bilgileri data/isletme.env'e yazılır, .env'e değil
        self.assertEqual(_ortam.env_oku('ETIKET_BASLIK', k), '')
        self.assertTrue(_ortam.env_oku('HARITA_EMBED_URL', k, _ortam.ISLETME).startswith('https://www.google.com/maps?q=37.1,35.2'))     # CSP frame-src https://www.google.com


class DomainTest(unittest.TestCase):
    def test_alan_temizle(self):
        self.assertEqual(D.alan_temizle('https://TanerMuhendislik.com/'), 'tanermuhendislik.com')
        self.assertEqual(D.alan_temizle('münchen.de'), 'xn--mnchen-3ya.de')
        for kotu in ('', 'localhost', 'a b.com', 'https://', '-x.com'):
            with self.assertRaises(ValueError, msg=kotu): D.alan_temizle(kotu)

    def test_token_ayikla_ve_gizle(self):
        tok = 'eyJhIjoi' + 'A1b2C3d4' * 12
        self.assertEqual(D.token_ayikla('cloudflared.exe service install ' + tok), tok); self.assertEqual(D.token_ayikla(tok), tok)
        self.assertIsNone(D.token_ayikla('merhaba'))
        self.assertNotIn(tok, D.gizle('hata: ' + tok, tok))

    def test_acik_mi(self):
        self.assertEqual(D.acik_mi('a.com', acici=lambda i, timeout: _Yanit(govde=b'ok\n'))[0], True)
        self.assertFalse(D.acik_mi('a.com', acici=lambda i, timeout: _Yanit(govde=b'<html>Cloudflare'))[0])
        def hata502(i, timeout): raise urllib.error.HTTPError('u', 502, 'bad', {}, None)
        ok, a = D.acik_mi('a.com', acici=hata502); self.assertFalse(ok); self.assertIn('502', a)
        def dns(i, timeout): raise urllib.error.URLError('getaddrinfo failed')
        self.assertFalse(D.acik_mi('a.com', acici=dns)[0])

    def test_bekle_ve_dogrula_zaman_asimi(self):
        cevaplar = iter([_Yanit(govde=b'x'), _Yanit(govde=b'ok')])
        ok, _ = D.bekle_ve_dogrula('a.com', sure=60, aralik=1, acici=lambda i, timeout: next(cevaplar), uyku=lambda s: None, yaz=lambda *a: None)
        self.assertTrue(ok)
        ok, _ = D.bekle_ve_dogrula('a.com', sure=0, aralik=1, acici=lambda i, timeout: _Yanit(govde=b'x'), uyku=lambda s: None, yaz=lambda *a: None)
        self.assertFalse(ok)

    def test_tunel_kur_komutlari_ve_token_gizleme(self):
        tok = 'eyJhIjoi' + 'Zz9' * 30; cagrilar = []
        class R:
            def __init__(s, kod=0, o=''): s.returncode, s.stdout, s.stderr = kod, o, ''
        def calistir(cmd, **kw):
            cagrilar.append(cmd)
            if cmd[1:3] == ['service', 'install'] and len([c for c in cagrilar if c[1:3] == ['service', 'install']]) == 1: return R(1, 'service already exists ' + tok)
            return R(0, 'ok')
        D.cloudflared_yolu = lambda: 'C:\\cf\\cloudflared.exe'
        ok, mesaj = D.tunel_kur(tok, calistir=calistir, yaz=lambda *a: None)
        self.assertTrue(ok)
        self.assertEqual([c[1:3] for c in cagrilar], [['service', 'install'], ['service', 'uninstall'], ['service', 'install']])
        D.cloudflared_yolu = lambda: 'C:\\cf\\cloudflared.exe'
        ok, mesaj = D.tunel_kur(tok, calistir=lambda cmd, **kw: R(1, 'kotu ' + tok), yaz=lambda *a: None)
        self.assertFalse(ok); self.assertNotIn(tok, mesaj)

    def test_imzasiz_msi_kurulmaz(self):
        D.cloudflared_yolu = lambda: None
        ok, mesaj = D.tunel_kur('eyJ' + 'a' * 70, calistir=lambda *a, **k: self.fail('imzasiz dosya calistirildi'), indir=lambda u, h: None, imza=lambda f: False, yaz=lambda *a: None)
        self.assertFalse(ok); self.assertIn('imza', mesaj)


if __name__ == '__main__':
    unittest.main()
