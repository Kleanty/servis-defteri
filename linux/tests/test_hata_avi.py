"""Hata avında bulunan sorunların kalıcı testleri."""
import importlib, os, shutil, sys, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, 'scripts'))


class EnvYazKesme(unittest.TestCase):
    def test_kesme_isareti_cift_tirnakla_yazilir_ve_geri_okunur(self):
        import _ortam
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        open(os.path.join(d, '.env'), 'w').write('DINLE_PORT=5001\n')
        _ortam.env_yaz('ISLETME_ADI', "Ali'nin Garajı", d)
        _ortam.env_yaz('ISLETME_TEL', '0532 111 22 33', d)
        metin = open(os.path.join(d, '.env'), encoding='utf-8').read()
        self.assertIn('ISLETME_ADI="Ali\'nin Garajı"\n', metin)          # tek tırnaklı değer systemd'de sonraki satırları yutabilir
        self.assertIn('ISLETME_TEL=0532 111 22 33\n', metin)             # kesme yoksa tırnak eklenmez
        self.assertEqual(_ortam.env_oku('ISLETME_ADI', d), "Ali'nin Garajı")
        self.assertIn('DINLE_PORT=5001\n', metin)


class GuncelleSaglikUrl(unittest.TestCase):
    def url(self, **env):
        import guncelle
        importlib.reload(guncelle)
        eski = {k: os.environ.pop(k, None) for k in ('DINLE_PORT', 'PORT', 'DINLE_ADRES')}
        os.environ.update(env); gorulen = []
        class Y:
            status = 200
            def __enter__(s): return s
            def __exit__(s, *a): return False
        def sahte(url, timeout=0): gorulen.append(url); return Y()
        guncelle.urllib.request.urlopen = sahte
        try: self.assertTrue(guncelle.saglik_bekle(5))
        finally:
            for k in ('DINLE_PORT', 'PORT', 'DINLE_ADRES'): os.environ.pop(k, None)
            for k, v in eski.items():
                if v is not None: os.environ[k] = v
            importlib.reload(guncelle)
        return gorulen[0]

    def test_varsayilan(self): self.assertEqual(self.url(), 'http://127.0.0.1:5000/saglik')
    def test_dinle_port(self): self.assertEqual(self.url(DINLE_PORT='5001'), 'http://127.0.0.1:5001/saglik')
    def test_port_takma_adi(self): self.assertEqual(self.url(PORT='8080'), 'http://127.0.0.1:8080/saglik')
    def test_dinle_port_oncelikli(self): self.assertEqual(self.url(DINLE_PORT='5002', PORT='8080'), 'http://127.0.0.1:5002/saglik')
    def test_ozel_adres(self): self.assertEqual(self.url(DINLE_ADRES='192.168.1.20'), 'http://192.168.1.20:5000/saglik')
    def test_her_arayuz_adresi_yerelden_denenir(self): self.assertEqual(self.url(DINLE_ADRES='0.0.0.0'), 'http://127.0.0.1:5000/saglik')


class KurulumBetikleri(unittest.TestCase):
    def oku(self, *y):
        with open(os.path.join(KOK, *y), encoding='utf-8') as f: return f.read()

    @unittest.skipUnless(os.path.exists(os.path.join(KOK, 'install', 'kaldir.sh')), 'Linux paketi')
    def test_kaldir_uyku_maskesini_geri_alir(self):
        self.assertIn('systemctl unmask sleep.target', self.oku('install', 'kaldir.sh'))
        self.assertIn('systemctl mask sleep.target', self.oku('install', 'kurulum.sh'))


if __name__ == '__main__': unittest.main()
