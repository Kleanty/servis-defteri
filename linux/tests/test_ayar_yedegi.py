import os, sys, tempfile, unittest, zipfile, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import yedek


def _yaz(yol, metin):
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    with open(yol, 'w', encoding='utf-8', newline='') as f: f.write(metin)


class AyarYedegiTest(unittest.TestCase):
    def setUp(self):
        self.k = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.k, ignore_errors=True)
        _yaz(os.path.join(self.k, 'data', 'isletme.env'), 'ISLETME_ADI=Usta Garaj\n')
        _yaz(os.path.join(self.k, 'data', 'markalar.txt'), 'Tesla: Model 3\n')
        _yaz(os.path.join(self.k, 'data', '.env'), 'GIZLI=1\n'); _yaz(os.path.join(self.k, '.env'), 'ENTEGRASYON_API_ANAHTARI=gizli\n')
        _yaz(os.path.join(self.k, 'app', 'static', 'logo.png'), 'PNG')
        _yaz(os.path.join(self.k, 'app', 'static', 'logo.jpeg'), 'JPG')

    def test_zip_ayar_dosyalarini_icerir_gizli_env_icermez(self):
        z = yedek.ayar_yedegi(self.k); self.assertTrue(os.path.exists(z))
        with zipfile.ZipFile(z) as f: adlar = set(f.namelist())
        self.assertEqual(adlar, {'data/isletme.env', 'data/markalar.txt', 'app/static/logo.png', 'app/static/logo.jpeg'})
        self.assertFalse(any(a.endswith('.env') and not a.endswith('isletme.env') for a in adlar))

    def test_dosya_yoksa_none(self):
        bos = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, bos, ignore_errors=True)
        self.assertIsNone(yedek.ayar_yedegi(bos))

    def test_geri_yukleme_varolani_ezmez_eksigi_koyar(self):
        z = yedek.ayar_yedegi(self.k)
        yeni = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, yeni, ignore_errors=True)
        _yaz(os.path.join(yeni, 'data', 'isletme.env'), 'ISLETME_ADI=Yeni Ad\n')
        konan = yedek.ayar_yedegini_yukle(z, yeni)
        self.assertEqual(set(konan), {'data/markalar.txt', 'app/static/logo.png', 'app/static/logo.jpeg'})
        self.assertIn('Yeni Ad', __import__('pathlib').Path(yeni, 'data', 'isletme.env').read_text('utf-8'))     # mevcut dosya korunur
        konan = yedek.ayar_yedegini_yukle(z, yeni, ustune_yaz=('data/isletme.env',))                            # kurulum yolu: isletme.env eski dükkân bilgisiyle değişir
        self.assertEqual(konan, ['data/isletme.env']); self.assertIn('Usta Garaj', __import__('pathlib').Path(yeni, 'data', 'isletme.env').read_text('utf-8'))

    def test_zip_icinden_baska_yere_yazilamaz(self):
        kotu = os.path.join(self.k, 'kotu.zip')
        with zipfile.ZipFile(kotu, 'w') as f: f.writestr('../disari.txt', 'x'); f.writestr('data/.password_hash', 'x'); f.writestr('.env', 'x')
        yeni = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, yeni, ignore_errors=True)
        self.assertEqual(yedek.ayar_yedegini_yukle(kotu, yeni), [])
        self.assertEqual(os.listdir(yeni), [])

    def test_al_ayar_zipini_dis_klasore_de_koyar(self):
        import sqlite3
        c = sqlite3.connect(os.path.join(self.k, 'data', 'servis.db')); c.execute('CREATE TABLE t(x)'); c.commit(); c.close()
        dis = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, dis, ignore_errors=True)
        os.environ['YEDEK_KLASORU'] = dis
        os.environ['USB_YEDEK_YOLU'] = os.path.join(self.k, 'yok')
        self.addCleanup(lambda: (os.environ.pop('YEDEK_KLASORU', None), os.environ.pop('USB_YEDEK_YOLU', None)))
        yedek.al(self.k)
        self.assertTrue(os.path.exists(os.path.join(dis, yedek.AYAR_ZIP)))
        self.assertTrue(os.path.exists(os.path.join(self.k, 'data', 'yedekler', yedek.AYAR_ZIP)))


if __name__ == '__main__': unittest.main()
