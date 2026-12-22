import os, sys, sqlite3, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import security


def _db(path):
    c = sqlite3.connect(path, timeout=30, isolation_level=None)
    return c


class GirisSiniriTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, 't.db')
        c = _db(self.p)
        c.execute('CREATE TABLE giris_deneme(ip TEXT NOT NULL,zaman REAL NOT NULL)')
        c.close()

    def test_sinir_5(self):
        c = _db(self.p)
        sonuc = [security.reserve_login_attempt(c, '1.1.1.1') for _ in range(7)]
        self.assertEqual(sonuc, [True] * 5 + [False] * 2)
        self.assertTrue(security.reserve_login_attempt(c, '2.2.2.2'))

    def test_paralel_sizmaz(self):
        sonuc = []
        def is_():
            c = _db(self.p)
            sonuc.append(security.reserve_login_attempt(c, '9.9.9.9')); c.close()
        ts = [threading.Thread(target=is_) for _ in range(20)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(sonuc), 5)

    def test_yeniden_baslatmada_kalir_ve_temizlenir(self):
        c = _db(self.p)
        for _ in range(5): security.reserve_login_attempt(c, '3.3.3.3')
        c.close()
        c = _db(self.p)
        self.assertFalse(security.reserve_login_attempt(c, '3.3.3.3'))
        security.clear_failed_attempts(c, '3.3.3.3')
        self.assertTrue(security.reserve_login_attempt(c, '3.3.3.3'))


if __name__ == '__main__':
    unittest.main()
