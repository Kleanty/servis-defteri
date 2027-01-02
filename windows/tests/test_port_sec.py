"""Kurulumda port seçimi (scripts/port_sec.py): .env'deki / varsayılan port doluysa boş port seçilir ve .env'e yazılır."""
import importlib, os, shutil, socket, sys, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def dinle(port):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) if os.name != 'nt' else None
    s.bind(('127.0.0.1', port)); s.listen(); return s


class PortSec(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); os.makedirs(os.path.join(self.d, 'scripts'))
        for f in ('_ortam.py', 'port_sec.py'): shutil.copy(os.path.join(KOK, 'scripts', f), os.path.join(self.d, 'scripts'))
        self.env = os.path.join(self.d, '.env'); open(self.env, 'w').write('ISLETME_ADI=Dükkan A\n')
        self._eski = {k: os.environ.pop(k, None) for k in ('DINLE_PORT', 'PORT', 'DINLE_ADRES')}
        sys.path.insert(0, os.path.join(self.d, 'scripts'))
        for m in ('port_sec', '_ortam'): sys.modules.pop(m, None)
        self.p = importlib.import_module('port_sec'); self.sock = []

    def tearDown(self):
        for s in self.sock: s.close()
        sys.path.remove(os.path.join(self.d, 'scripts'))
        for m in ('port_sec', '_ortam'): sys.modules.pop(m, None)
        for k, v in self._eski.items():
            if v is not None: os.environ[k] = v
        shutil.rmtree(self.d, ignore_errors=True)

    def bos_port(self):
        s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

    def test_bos_port_degismez(self):
        p = self.bos_port(); open(self.env, 'a').write('DINLE_PORT=%d\n' % p)
        self.assertEqual(self.p.sec(), (p, None))
        self.assertEqual(open(self.env).read(), 'ISLETME_ADI=Dükkan A\nDINLE_PORT=%d\n' % p)

    def test_dolu_port_baska_porta_gecer_ve_env_yazilir(self):
        p = self.bos_port(); self.sock.append(dinle(p)); open(self.env, 'a').write('DINLE_PORT=%d\n' % p)
        yeni, sebep = self.p.sec()
        self.assertNotEqual(yeni, p); self.assertIn('kullanılıyor', sebep); self.assertTrue(self.p.port_bos_mu(yeni))
        self.assertEqual(self.p.main(['--sadece-bak']), 0)
        self.assertIn('DINLE_PORT=%d' % p, open(self.env).read())                   # --sadece-bak: .env'e dokunmaz
        self.assertEqual(self.p.main([]), 0)
        yazilan = open(self.env).read()
        self.assertIn('ISLETME_ADI=Dükkan A', yazilan); self.assertNotIn('DINLE_PORT=%d\n' % p, yazilan)
        self.assertEqual(yazilan.count('DINLE_PORT='), 1)

    def test_ardisik_dolu_portlar_atlanir(self):
        yeni0 = self.p.ARALIK[0]
        try: self.sock += [dinle(5000), dinle(yeni0)]
        except OSError: self.skipTest('5000/5001 bu makinede başka programda dolu')
        yeni, _ = self.p.sec()
        self.assertTrue(yeni not in (5000, yeni0) and self.p.port_bos_mu(yeni))

    def test_gecersiz_port_duzeltilir(self):
        for ham in ('abc', '0', '70000', '50.5'):
            open(self.env, 'w').write('DINLE_PORT=%s\n' % ham)
            yeni, sebep = self.p.sec()
            self.assertIn('geçerli değil', sebep, ham); self.assertTrue(1 <= yeni <= 65535)

    def test_cikti_son_satir_port(self):
        import io, contextlib
        p = self.bos_port(); open(self.env, 'a').write('DINLE_PORT=%d\n' % p)
        o = io.StringIO()
        with contextlib.redirect_stdout(o): self.p.main(['--sadece-bak'])
        self.assertEqual(o.getvalue().strip().splitlines()[-1], 'PORT=%d' % p)

    def test_kurulum_betikleri_baglanmis(self):
        def oku(*y):
            with open(os.path.join(KOK, *y), encoding='utf-8') as f: return f.read()
        if os.path.isdir(os.path.join(KOK, 'install')) and os.path.exists(os.path.join(KOK, 'install', 'kurulum.sh')):
            sh = oku('install', 'kurulum.sh'); self.assertIn('scripts/port_sec.py', sh)
            self.assertLess(sh.index('scripts/port_sec.py'), sh.index('adim "5/6'))            # servis başlamadan önce
            self.assertIn('SERVIS_DURDURULDU', sh)
        else:
            kur = oku('install', 'kur.ps1'); self.assertIn("scripts\\port_sec.py", kur)
            self.assertLess(kur.index("scripts\\port_sec.py"), kur.index("Adim '4/8"))
            for yasak in ("127.0.0.1:5000/saglik", "'Uygulama calisiyor: http://localhost:5000'"): self.assertNotIn(yasak, kur)


if __name__ == '__main__': unittest.main()
