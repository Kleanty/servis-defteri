"""Otomatik güncelleme (scripts/guncelle.py) testleri: sahte GitHub sunucusu + sahte servis. Gerçek systemd/Windows görevi KULLANILMAZ."""
import http.server, importlib, io, json, os, shutil, sqlite3, sys, tempfile, threading, unittest, zipfile

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def paket_zip(surum, app_py='x=1\n', version=None):
    """Sahte GitHub zipball: ust/<paket>/... biçiminde."""
    paket = 'windows' if os.name == 'nt' else 'linux'
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('depo-abc/%s/VERSION' % paket, (version or surum) + '\n')
        z.writestr('depo-abc/%s/app/app.py' % paket, app_py)
        z.writestr('depo-abc/%s/app/yeni_dosya.py' % paket, 'y=2\n')
        z.writestr('depo-abc/%s/requirements.txt' % paket, 'Flask==3.1.3\n')
        z.writestr('depo-abc/%s/data/BUNU_EZMEMELI.txt' % paket, 'kötü niyetli data dosyası')
        z.writestr('depo-abc/%s/.env' % paket, 'ISLETME_ADI=EZILDI\n')
    return b.getvalue()


class SahteGitHub:
    def __init__(self): self.surum = '1.1.0'; self.zip = paket_zip('1.1.0'); self.zip_url = None
    def baslat(self):
        d = self
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.endswith('/releases/latest') or '/releases/tags/' in self.path:
                    s = self.path.rsplit('/', 1)[-1].lstrip('v') if '/tags/' in self.path else d.surum
                    g = json.dumps({'tag_name': 'v' + s, 'zipball_url': 'http://127.0.0.1:%d/zip' % d.port}).encode()
                    self.send_response(200); self.end_headers(); self.wfile.write(g)
                elif self.path == '/zip':
                    self.send_response(200); self.end_headers(); self.wfile.write(d.zip)
                else: self.send_response(404); self.end_headers()
        self.sv = http.server.HTTPServer(('127.0.0.1', 0), H); self.port = self.sv.server_port
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
    def durdur(self): self.sv.shutdown(); self.sv.server_close()


class GuncelleTest(unittest.TestCase):
    def setUp(self):
        self.gh = SahteGitHub(); self.gh.baslat()
        self.dizin = tempfile.mkdtemp(); self.kok = os.path.join(self.dizin, 'dukkan')
        os.makedirs(os.path.join(self.kok, 'scripts')); os.makedirs(os.path.join(self.kok, 'app')); os.makedirs(os.path.join(self.kok, 'data'))
        shutil.copy(os.path.join(KOK, 'scripts', '_ortam.py'), os.path.join(self.kok, 'scripts'))
        shutil.copy(os.path.join(KOK, 'scripts', 'guncelle.py'), os.path.join(self.kok, 'scripts'))
        open(os.path.join(self.kok, 'VERSION'), 'w').write('1.0.0\n')
        open(os.path.join(self.kok, 'app', 'app.py'), 'w').write('x=0\n')
        open(os.path.join(self.kok, 'requirements.txt'), 'w').write('Flask==3.1.3\n')
        open(os.path.join(self.kok, '.env'), 'w').write('ISLETME_ADI=Dükkan A\n')
        open(os.path.join(self.kok, 'data', 'not.txt'), 'w').write('dükkan verisi')
        open(os.path.join(self.kok, 'data', 'isletme.env'), 'w', encoding='utf-8').write('ISLETME_ADI=Dükkan A\nISLETME_ADRES=Çarşı Mah. 5\n')      # Özelleştir'in yazdığı işletme bilgileri
        c = sqlite3.connect(os.path.join(self.kok, 'data', 'servis.db')); c.execute('CREATE TABLE t(a)'); c.execute("INSERT INTO t VALUES('kayit1')"); c.execute('PRAGMA user_version=3'); c.commit(); c.close()
        os.environ['GUNCELLEME_API_TABAN'] = 'http://127.0.0.1:%d' % self.gh.port
        os.environ['GUNCELLEME_DEPO'] = 'ahmet/servis-defteri'; os.environ.pop('GUNCELLEME_SURUM', None); os.environ.pop('GUNCELLEME_OTOMATIK', None)
        sys.path.insert(0, os.path.join(self.kok, 'scripts'))
        for m in ('guncelle', '_ortam'): sys.modules.pop(m, None)
        self.g = importlib.import_module('guncelle')
        self.olay = []
        self.g.durdur = lambda: self.olay.append('durdur'); self.g.baslat = lambda: self.olay.append('baslat')
        self.g.servis_var = lambda: True; self.g.saglik_bekle = lambda s=90: self.saglik
        self.saglik = True

    def tearDown(self):
        self.gh.durdur(); sys.path.remove(os.path.join(self.kok, 'scripts'))
        for m in ('guncelle', '_ortam'): sys.modules.pop(m, None)
        os.environ.pop('GUNCELLEME_API_TABAN', None); os.environ.pop('GUNCELLEME_DEPO', None)
        shutil.rmtree(self.dizin, ignore_errors=True)

    def oku(self, *p): return open(os.path.join(self.kok, *p), encoding='utf-8').read()

    def test_kapali_ise_hicbir_sey_yapmaz(self):
        os.environ['GUNCELLEME_DEPO'] = ''
        self.assertEqual(self.g.main(['--uygula']), 0); self.assertEqual(self.oku('VERSION').strip(), '1.0.0')

    def test_yalniz_kontrol_degistirmez(self):
        self.assertEqual(self.g.main([]), 0)
        self.assertEqual(self.oku('VERSION').strip(), '1.0.0'); self.assertEqual(self.olay, [])
        self.assertEqual(json.load(open(os.path.join(self.kok, 'data', 'guncelleme', 'durum.json')))['durum'], 'yeni_var')

    def test_guncelle_veri_ve_env_korunur(self):
        self.assertEqual(self.g.main(['--uygula']), 0)
        self.assertEqual(self.oku('VERSION').strip(), '1.1.0'); self.assertTrue(os.path.exists(os.path.join(self.kok, 'app', 'yeni_dosya.py')))
        self.assertEqual(self.oku('.env'), 'ISLETME_ADI=Dükkan A\n')                    # .env ezilmedi
        self.assertEqual(self.oku('data', 'not.txt'), 'dükkan verisi')                  # data ezilmedi
        self.assertEqual(self.oku('data', 'isletme.env'), 'ISLETME_ADI=Dükkan A\nISLETME_ADRES=Çarşı Mah. 5\n')      # işletme adı/adres/telefon güncellemede korunur
        self.assertFalse(os.path.exists(os.path.join(self.kok, 'data', 'BUNU_EZMEMELI.txt')))
        c = sqlite3.connect(os.path.join(self.kok, 'data', 'servis.db')); self.assertEqual(c.execute('SELECT a FROM t').fetchone()[0], 'kayit1'); c.close()
        self.assertEqual(self.olay, ['durdur', 'baslat'])

    def test_bozuk_zip_duzgun_hata_verir_ve_dokunmaz(self):
        self.gh.zip = b'bu bir zip degil'
        self.assertEqual(self.g.main(['--uygula']), 1)                    # traceback yerine temiz hata
        self.assertEqual(self.oku('VERSION').strip(), '1.0.0'); self.assertEqual(self.olay, [])
        self.assertEqual(json.load(open(os.path.join(self.kok, 'data', 'guncelleme', 'durum.json')))['durum'], 'hata')

    def test_kopyalamada_VERSION_en_son_ve_eklenen_artimli(self):
        yeni = os.path.join(self.dizin, 'yeni'); os.makedirs(os.path.join(yeni, 'app'))
        for ad, ic in (('VERSION', '9.9.9\n'), ('a_ilk.txt', '1'), (os.path.join('app', 'app.py'), 'y=1\n'), ('z_son.txt', '2')):
            open(os.path.join(yeni, ad), 'w').write(ic)
        sira = []; gercek = shutil.copy2
        self.g.shutil.copy2 = lambda k, h, *a, **kw: (sira.append(os.path.basename(k)), gercek(k, h, *a, **kw))[1]
        try: eklenen = []; self.g.kopyala(yeni, eklenen)
        finally: self.g.shutil.copy2 = gercek
        self.assertEqual(sira[-1], 'VERSION')                              # yarım kalırsa eski sürüm numarası kalır, ertesi gece baştan denenir
        self.assertEqual(sorted(eklenen), ['a_ilk.txt', 'z_son.txt'])

    def test_constraints_degisince_pip_gerekir(self):
        yeni = os.path.join(self.dizin, 'yeni2'); os.makedirs(yeni)
        open(os.path.join(yeni, 'requirements.txt'), 'w').write('Flask==3.1.3\n'); open(os.path.join(yeni, 'constraints.txt'), 'w').write('Werkzeug==9.9\n')
        self.assertTrue(self.g.pip_gerekli_mi(yeni))
        open(os.path.join(self.kok, 'constraints.txt'), 'w').write('Werkzeug==9.9\n')
        self.assertFalse(self.g.pip_gerekli_mi(yeni))

    def test_geri_alinan_surum_otomatik_tekrar_denenmez(self):
        self.saglik = False
        self.assertEqual(self.g.main(['--otomatik']), 1)                   # başarısız -> geri alındı
        self.assertEqual(self.oku('VERSION').strip(), '1.0.0')
        self.saglik = True; self.olay.clear()
        self.assertEqual(self.g.main(['--otomatik']), 0)                   # ertesi gece: aynı sürüm atlanır
        self.assertEqual(self.olay, []); self.assertEqual(self.oku('VERSION').strip(), '1.0.0')
        self.assertEqual(self.g.main(['--uygula']), 0)                     # elle istenirse kurulur
        self.assertEqual(self.oku('VERSION').strip(), '1.1.0')
        self.assertFalse(os.path.exists(self.g.BASARISIZ_DOSYA))           # başarıyla kurulunca kayıt silinir

    def test_servis_durdurulamazsa_dosyalara_dokunulmaz(self):
        self.g.durdur = lambda: False
        self.assertEqual(self.g.main(['--uygula']), 1)
        self.assertEqual(self.oku('VERSION').strip(), '1.0.0'); self.assertEqual(self.oku('app', 'app.py'), 'x=0\n')

    def test_guncel_ise_dokunmaz(self):
        self.gh.surum = '1.0.0'; self.g.main(['--uygula']); self.assertEqual(self.olay, [])

    def test_saglik_basarisizsa_geri_alir(self):
        self.saglik = False
        self.assertEqual(self.g.main(['--uygula']), 1)
        self.assertEqual(self.oku('VERSION').strip(), '1.0.0'); self.assertEqual(self.oku('app', 'app.py'), 'x=0\n')
        self.assertFalse(os.path.exists(os.path.join(self.kok, 'app', 'yeni_dosya.py')))   # eklenen dosya kaldırıldı
        self.assertEqual(self.oku('.env'), 'ISLETME_ADI=Dükkan A\n')

    def test_hatali_python_kurulmaz(self):
        self.gh.zip = paket_zip('1.1.0', app_py='def (:\n')
        self.assertEqual(self.g.main(['--uygula']), 1); self.assertEqual(self.oku('VERSION').strip(), '1.0.0'); self.assertEqual(self.olay, [])

    def test_version_uyusmazligi_kurulmaz(self):
        self.gh.zip = paket_zip('1.1.0', version='9.9.9')
        self.assertEqual(self.g.main(['--uygula']), 1); self.assertEqual(self.oku('VERSION').strip(), '1.0.0')

    def test_otomatik_kapaliysa_kurmaz(self):
        os.environ['GUNCELLEME_OTOMATIK'] = '0'
        self.g.main(['--otomatik']); self.assertEqual(self.oku('VERSION').strip(), '1.0.0')
        os.environ['GUNCELLEME_OTOMATIK'] = '1'
        self.g.main(['--otomatik']); self.assertEqual(self.oku('VERSION').strip(), '1.1.0')

    def test_surum_sabitleme_eskiye_inmez(self):
        os.environ['GUNCELLEME_SURUM'] = '0.9.0'
        self.assertEqual(self.g.main(['--uygula']), 1); self.assertEqual(self.oku('VERSION').strip(), '1.0.0')

    def test_elle_geri_al(self):
        self.g.main(['--uygula']); self.assertEqual(self.g.main(['--geri-al']), 0)
        self.assertEqual(self.oku('VERSION').strip(), '1.0.0'); self.assertFalse(os.path.exists(os.path.join(self.kok, 'app', 'yeni_dosya.py')))

    def test_zip_yol_kacisi_reddedilir(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z: z.writestr('a/../../kacti.txt', 'x')
        yol = os.path.join(self.dizin, 'k.zip'); open(yol, 'wb').write(b.getvalue())
        with self.assertRaises(self.g.GuncellemeHata): self.g.zip_ac(yol, os.path.join(self.dizin, 'cikti'))

    def env_oku(self, k):
        return self.g.env_oku(k, self.kok)

    def test_ac_kapat_env_yazar(self):
        os.environ['GUNCELLEME_DEPO'] = ''
        open(os.path.join(self.kok, '.env'), 'w').write('ISLETME_ADI=Dükkan A\n')
        self.g.ac(); self.assertEqual(self.env_oku('GUNCELLEME_DEPO'), 'Kleanty/servis-defteri'); self.assertEqual(self.env_oku('GUNCELLEME_OTOMATIK'), '1')
        self.assertEqual(self.env_oku('ISLETME_ADI'), 'Dükkan A')                       # diğer ayarlar korunur
        self.g.kapat(); self.assertEqual(self.env_oku('GUNCELLEME_DEPO'), ''); self.assertFalse(self.g.ayar_acik())

    def test_soru_evet_bayragi_ve_tekrar_sormama(self):
        open(os.path.join(self.kok, '.env'), 'w').write('# GUNCELLEME_DEPO=\n')       # yorum satırı = karar verilmemiş
        self.g.soru(evet=True); self.assertTrue(self.g.ayar_acik())
        self.g.kapat(); self.g.soru(evet=True)                                          # boş da olsa satır var: tekrar AÇMAZ
        self.assertFalse(self.g.ayar_acik())

    def test_soru_etkilesimsizde_karar_vermez(self):
        open(os.path.join(self.kok, '.env'), 'w').write('X=1\n')
        self.g.soru(); self.assertNotIn('GUNCELLEME_DEPO', open(os.path.join(self.kok, '.env')).read())

    def test_satir_sonlari_duzeltilir(self):
        d = os.path.join(self.dizin, 'sd'); os.makedirs(d)
        for ad, v in (('a.bat', b'echo 1\necho 2\n'), ('b.ps1', b'x\r\ny\n'), ('c.sh', b'#!/bin/bash\r\necho 1\r\n'), ('servis', b'#!/bin/bash\r\n'), ('d.py', b'x\r\n')):
            open(os.path.join(d, ad), 'wb').write(v)
        self.g.satir_sonu_duzelt(d); oku = lambda n: open(os.path.join(d, n), 'rb').read()
        self.assertEqual(oku('a.bat'), b'echo 1\r\necho 2\r\n'); self.assertEqual(oku('b.ps1'), b'x\r\ny\r\n')
        self.assertEqual(oku('c.sh'), b'#!/bin/bash\necho 1\n'); self.assertEqual(oku('servis'), b'#!/bin/bash\n'); self.assertEqual(oku('d.py'), b'x\r\n')

    def test_surum_karsilastirma(self):
        t = self.g.surum_tuple; self.assertTrue(t('v1.10.0') > t('1.9.9'))
        with self.assertRaises(self.g.GuncellemeHata): t('abc')


if __name__ == '__main__': unittest.main()
