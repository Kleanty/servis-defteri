import os, sys, sqlite3, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import geri_yukle


def _yap(yol, deger):
    c = sqlite3.connect(yol)
    c.execute('CREATE TABLE is_emirleri(x)'); c.execute('INSERT INTO is_emirleri VALUES(?)', (deger,)); c.commit(); c.close()


class GeriYukleTest(unittest.TestCase):
    def setUp(self):
        self.k = tempfile.mkdtemp(); os.makedirs(os.path.join(self.k, 'data'))
        self.db = os.path.join(self.k, 'data', 'servis.db')
        self.yedek = os.path.join(self.k, 'yedek.db'); _yap(self.yedek, 'YEDEK')

    def _canli(self):
        c = sqlite3.connect(self.db, isolation_level=None)
        c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA wal_autocheckpoint=0')
        c.execute('CREATE TABLE is_emirleri(x)'); c.execute("INSERT INTO is_emirleri VALUES('WAL_ICINDE')")
        return c

    @unittest.skipIf(sys.platform == 'win32', "Windows'ta açık bağlantı varken dosya değiştirilemez; gerçek kullanımda servis önce durdurulur")
    def test_wal_icindeki_kayit_onceki_kopyada_kalir(self):
        c = self._canli()  # boşta ama açık bağlantı: kayıt henüz yalnızca -wal içinde
        self.assertTrue(os.path.getsize(self.db + '-wal') > 0)
        eski = geri_yukle.yukle(self.yedek, self.k)
        d = sqlite3.connect(eski); self.assertEqual(d.execute('select x from is_emirleri').fetchone()[0], 'WAL_ICINDE'); d.close()
        d = sqlite3.connect(self.db); self.assertEqual(d.execute('select x from is_emirleri').fetchone()[0], 'YEDEK'); d.close()
        self.assertFalse(os.path.exists(self.db + '-wal'))
        try: c.close()
        except sqlite3.Error: pass

    def test_uygulama_calisirken_reddeder(self):
        c = self._canli(); c.execute('BEGIN IMMEDIATE')
        try:
            with self.assertRaises(RuntimeError): geri_yukle.yukle(self.yedek, self.k)
        finally: c.execute('ROLLBACK'); c.close()
        d = sqlite3.connect(self.db); self.assertEqual(d.execute('select x from is_emirleri').fetchone()[0], 'WAL_ICINDE'); d.close()
        self.assertFalse(os.path.exists(self.db + '.geri_yukle.tmp'))


if __name__ == '__main__':
    unittest.main()
