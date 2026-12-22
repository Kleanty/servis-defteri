"""Hata 1 (geçersiz sayısal .env) ve Hata 2 (geçersiz/kullanımdaki port) regresyon testleri."""
import os, shutil, socket, subprocess, sys, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_GECICI = tempfile.mkdtemp(prefix='ayar-cfg-')          # config.py'yi geçici klasöre kopyala: içe aktarma paket içinde data/ oluşturmasın
os.makedirs(os.path.join(_GECICI, 'app')); shutil.copy(os.path.join(KOK, 'app', 'config.py'), os.path.join(_GECICI, 'app', 'config.py'))
import importlib.util   # noqa: E402
_spec = importlib.util.spec_from_file_location('ayar_test_config', os.path.join(_GECICI, 'app', 'config.py'))
config = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(config)      # sys.modules'a girmez: diğer testlerin 'config' modülünü bozmaz


def gecici_proje():
    d = tempfile.mkdtemp(prefix='ayar-test-')
    p = os.path.join(d, 'p'); shutil.copytree(KOK, p, ignore=shutil.ignore_patterns('data', '__pycache__', 'tests', '.env'))
    return d, p


def calistir(proje, env_ek, betik='scripts/calistir.py', sure=60):
    env = {k: v for k, v in os.environ.items() if k not in ('DINLE_PORT', 'PORT')}; env.update(env_ek)
    return subprocess.run([sys.executable, betik], cwd=proje, env=env, capture_output=True, text=True, timeout=sure)


class EnvSayi(unittest.TestCase):
    def al(self, ham, **kw):
        os.environ['X_TEST_SAYI'] = ham
        try: return config.env_sayi('X_TEST_SAYI', kw.pop('v', 50), **kw)
        finally: del os.environ['X_TEST_SAYI']

    def test_bos_ve_yok_varsayilan_uyarisiz(self):
        n = len(config.AYAR_UYARILARI)
        self.assertEqual(self.al('', tam=True), 50); self.assertEqual(self.al('   ', tam=True), 50)
        self.assertEqual(config.env_sayi('X_YOK_YOK', 7), 7); self.assertEqual(len(config.AYAR_UYARILARI), n)

    def test_gecersiz_degerler_varsayilana_doner_ve_uyarir(self):
        for ham in ('abc', '5x', 'inf', 'nan', '-inf', '1e999', '5.5', '--3'):
            n = len(config.AYAR_UYARILARI)
            self.assertEqual(self.al(ham, alt=0, ust=100000, tam=True), 50, ham)
            self.assertEqual(len(config.AYAR_UYARILARI), n + 1, 'uyarı sessizce yutulmamalı: ' + ham)

    def test_sinirlar(self):
        self.assertEqual(self.al('-1', alt=0, ust=100, tam=True), 50)       # negatif
        self.assertEqual(self.al('0', alt=0, ust=100, tam=True), 0)         # sıfır, aralıkta: kabul
        self.assertEqual(self.al('0', alt=1, ust=100, tam=True), 50)        # sıfır, aralık dışı
        self.assertEqual(self.al('99999999999999999999', alt=0, ust=100000, tam=True), 50)   # aşırı büyük
        self.assertEqual(self.al('100000', alt=0, ust=100000, tam=True), 100000)

    def test_ondalik_ve_normal(self):
        self.assertEqual(self.al('7', alt=0, ust=100, tam=True), 7)
        self.assertEqual(self.al('7.0', alt=0, ust=100, tam=True), 7)
        self.assertEqual(self.al(' 12 ', alt=0, ust=100, tam=True), 12)
        self.assertEqual(self.al('2.5', v=5.0, alt=0, ust=3650), 2.5)
        self.assertEqual(self.al('2,5', v=5.0, alt=0, ust=3650), 2.5)       # virgüllü ondalık


class PortOku(unittest.TestCase):
    def test_gecerli(self):
        for ham, bek in (('5000', 5000), ('1', 1), ('65535', 65535), (' 8080 ', 8080)):
            self.assertEqual(config.port_oku({'DINLE_PORT': ham}), (bek, None), ham)
        self.assertEqual(config.port_oku({}), (5000, None))
        self.assertEqual(config.port_oku({'DINLE_PORT': '', 'PORT': ''}), (5000, None))   # boş = varsayılan
        self.assertEqual(config.port_oku({'PORT': '8081'}), (8081, None))

    def test_gecersiz_hata_metni_doner(self):
        for ham in ('0', '-1', '65536', '99999', '123456', 'abc', '50.5', '5000x', '+5000', '٥٠٠٠'):
            port, hata = config.port_oku({'DINLE_PORT': ham})
            self.assertIsNone(port, ham); self.assertIn('1 ile 65535', hata, ham)


class UygulamaBaslatma(unittest.TestCase):
    def test_bozuk_sayisal_ayarlarla_uygulama_acilir(self):
        d, p = gecici_proje()
        try:
            r = calistir(p, {'ENTEGRASYON_KM_TOLERANS': 'abc', 'ENTEGRASYON_GUN_ARALIGI': '-4', 'ETIKET_X_OFFSET': 'x', 'FORCE_HTTPS_COOKIE': '0'}, betik='scripts/ayar_kontrol.py')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn('ENTEGRASYON_KM_TOLERANS', r.stderr); self.assertIn('ENTEGRASYON_GUN_ARALIGI', r.stderr)
            r = subprocess.run([sys.executable, '-c', "import sys; sys.path.insert(0,'app'); import app as A; print(A.ENT_KM_TOLERANS, A.ENT_GUN_ARALIGI)"], cwd=p, capture_output=True, text=True, timeout=60,
                               env=dict(os.environ, ENTEGRASYON_KM_TOLERANS='abc', ENTEGRASYON_GUN_ARALIGI='-4', FORCE_HTTPS_COOKIE='0'))
            self.assertEqual(r.returncode, 0, r.stderr[-600:]); self.assertEqual(r.stdout.split()[-2:], ['50', '5.0'])
        finally: shutil.rmtree(d, ignore_errors=True)

    def test_gecerli_degerler_aynen_kullanilir(self):
        d, p = gecici_proje()
        try:
            r = subprocess.run([sys.executable, '-c', "import sys; sys.path.insert(0,'app'); import app as A; print(A.ENT_KM_TOLERANS, A.ENT_GUN_ARALIGI)"], cwd=p, capture_output=True, text=True, timeout=60,
                               env=dict(os.environ, ENTEGRASYON_KM_TOLERANS='120', ENTEGRASYON_GUN_ARALIGI='2.5', FORCE_HTTPS_COOKIE='0'))
            self.assertEqual(r.stdout.split()[-2:], ['120', '2.5'], r.stderr[-400:])
        finally: shutil.rmtree(d, ignore_errors=True)

    def test_gecersiz_portta_baslatici_dongu_kurmaz(self):
        d, p = gecici_proje()
        try:
            for ham in ('0', '-5', '65536', 'abc', '50.5'):
                r = calistir(p, {'DINLE_PORT': ham, 'FORCE_HTTPS_COOKIE': '0'}, sure=40)       # 40 sn içinde bitmeli: döngü yok
                self.assertEqual(r.returncode, 78, (ham, r.stdout, r.stderr[-300:]))
                self.assertIn('HATA', r.stdout); self.assertIn('1 ile 65535', r.stdout)
                self.assertNotIn('yeniden denenecek', r.stdout)
                k = calistir(p, {'DINLE_PORT': ham}, betik='scripts/ayar_kontrol.py', sure=40); self.assertEqual(k.returncode, 78, ham)
        finally: shutil.rmtree(d, ignore_errors=True)

    def test_kullanimdaki_portta_sinirli_deneme_sonra_acik_hata(self):
        d, p = gecici_proje(); s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(1)
        try:
            r = calistir(p, {'DINLE_PORT': str(s.getsockname()[1]), 'DINLE_ADRES': '127.0.0.1', 'FORCE_HTTPS_COOKIE': '0', 'SERVIS_BASLATMA_BEKLEME': '0'}, sure=90)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr[-300:])
            self.assertEqual(r.stdout.count('yeniden denenecek'), 5)             # 6 deneme: 5 bekleme + vazgeçme
            self.assertIn('kullanılıyor', r.stdout); self.assertIn('vazgeçildi', r.stdout)
        finally: s.close(); shutil.rmtree(d, ignore_errors=True)

    def test_bozuk_veritabaninda_acik_mesaj_ve_tekrar_denemesiz_cikis(self):
        d, pr = gecici_proje()
        try:
            os.makedirs(os.path.join(pr, 'data'))
            ilk = calistir(pr, {'FORCE_HTTPS_COOKIE': '0'}, betik='scripts/ayar_kontrol.py')
            self.assertEqual(ilk.returncode, 0, ilk.stdout + ilk.stderr)                  # veritabanı yok: normal (ilk kurulum)
            with open(os.path.join(pr, 'data', 'servis.db'), 'wb') as f: f.write(b'SQLite format 3\x00' + os.urandom(8000))
            for betik in ('scripts/ayar_kontrol.py', 'scripts/calistir.py'):
                r = calistir(pr, {'FORCE_HTTPS_COOKIE': '0'}, betik=betik, sure=60)
                self.assertEqual(r.returncode, 78, (betik, r.stdout, r.stderr[-300:]))
                self.assertIn('bozuk', r.stdout); self.assertIn('geri', r.stdout.lower()); self.assertNotIn('Traceback', r.stdout)
            self.assertGreater(os.path.getsize(os.path.join(pr, 'data', 'servis.db')), 8000)   # dosyaya dokunulmadı
        finally: shutil.rmtree(d, ignore_errors=True)

    def test_gecerli_portta_baslar_ve_saglik_cevaplar(self):
        import time, urllib.request
        d, p = gecici_proje(); s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
        env = dict(os.environ, DINLE_PORT=str(port), FORCE_HTTPS_COOKIE='0'); env.pop('PORT', None)
        pr = subprocess.Popen([sys.executable, 'scripts/calistir.py'], cwd=p, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            ok = False
            for _ in range(60):
                try: ok = urllib.request.urlopen('http://127.0.0.1:%d/saglik' % port, timeout=1).read().strip() == b'ok'
                except Exception: time.sleep(0.5)
                if ok: break
            self.assertTrue(ok, 'sunucu geçerli portta açılmadı')
        finally:
            pr.terminate()
            try: pr.wait(10)
            except subprocess.TimeoutExpired: pr.kill()
            shutil.rmtree(d, ignore_errors=True)


class EtiketSayilari(unittest.TestCase):
    def test_bozuk_etiket_ayarlari_baskiyi_bozmaz(self):
        kod = ("import sys; sys.path.insert(0, %r); import etiket_yazici as E\n"
               "k = E.tspl_komutlari('34ABC123', 'https://x.example/q/abc')\n"
               "print('|'.join(k[:5]))" % os.path.join(KOK, 'app'))
        env = dict(os.environ, ETIKET_X_OFFSET='abc', ETIKET_Y_OFFSET='1e999', ETIKET_GAP_MM='', ETIKET_YON='x', ETIKET_YOGUNLUK='-3')
        r = subprocess.run([sys.executable, '-c', kod], capture_output=True, text=True, env=env, timeout=60, cwd=tempfile.gettempdir())
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        self.assertIn('SIZE 58 mm,40 mm', r.stdout); self.assertIn('DENSITY 1', r.stdout)      # -3 eskisi gibi 1'e kenetlenir
        self.assertIn('AYAR UYARISI: ETIKET_X_OFFSET', r.stderr); self.assertIn('AYAR UYARISI: ETIKET_Y_OFFSET', r.stderr)


def tearDownModule():
    shutil.rmtree(_GECICI, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
