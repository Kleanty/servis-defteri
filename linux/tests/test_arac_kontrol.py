"""scripts/arac_kontrol.py: karışma izlerini bulur, veritabanını DEĞİŞTİRMEZ (mode=ro)."""
import hashlib, os, shutil, sqlite3, sys, tempfile, unittest
from contextlib import closing

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, 'scripts'))
import arac_kontrol as AK  # noqa: E402

SEMA = '''CREATE TABLE musteriler(id INTEGER PRIMARY KEY, ad_soyad TEXT, telefon TEXT);
CREATE TABLE araclar(id INTEGER PRIMARY KEY, musteri_id INTEGER, plaka TEXT, qr_token TEXT, kilometre INTEGER);
CREATE TABLE is_emirleri(id INTEGER PRIMARY KEY, arac_id INTEGER, giris_km INTEGER, gelis_at TEXT, durum TEXT, notlar TEXT);'''


def sha(p):
    with open(p, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()


class AracKontrol(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, 'servis.db')
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        with closing(sqlite3.connect(self.db)) as c: c.executescript(SEMA); c.commit()

    def sql(self, *komutlar):
        with closing(sqlite3.connect(self.db)) as c:
            for k in komutlar: c.execute(*k) if isinstance(k, tuple) else c.execute(k)
            c.commit()

    def calistir(self):
        import io, contextlib
        o = io.StringIO()
        with contextlib.redirect_stdout(o): kod = AK.main([self.db])
        return kod, o.getvalue()

    def test_temiz_veri(self):
        self.sql("INSERT INTO musteriler VALUES(1,'A','05321112233')", "INSERT INTO araclar VALUES(1,1,'35ABC123','t1',1000)",
                 "INSERT INTO is_emirleri VALUES(1,1,1000,'2026-01-01 10:00:00','Tamamlandı','')")
        kod, cikti = self.calistir()
        self.assertEqual(kod, 0); self.assertIn('Karışma izi bulunmadı', cikti)

    def test_karisma_izleri_bulunur_ve_veri_degismez(self):
        self.sql("INSERT INTO musteriler VALUES(1,'A','0532'),(2,'B','0532')",
                 "INSERT INTO araclar VALUES(1,1,'35ABC123','AYNI',9000),(2,2,'35 ABC 123','AYNI',500),(3,1,'XYZ','',10)",
                 "INSERT INTO is_emirleri VALUES(1,1,9000,'2026-01-01 10:00:00','Tamamlandı','Önceki işlem: yağ'),(2,1,100,'2026-02-01 10:00:00','Devam Ediyor',''),(3,1,NULL,'2026-03-01','Beklemede','')")
        onceki = sha(self.db); mt = os.stat(self.db).st_mtime_ns
        kod, cikti = self.calistir()
        self.assertEqual(kod, 1)
        for beklenen in ('Aynı QR kimliği', 'QR kimliği BOŞ', 'Aynı plaka farklı yazımlarla', 'Standart dışı plaka', '9000 km', 'Önceki işlem', 'Aynı telefona'):
            self.assertIn(beklenen, cikti)
        self.assertEqual(sha(self.db), onceki); self.assertEqual(os.stat(self.db).st_mtime_ns, mt)
        self.assertFalse([f for f in os.listdir(self.d) if f != 'servis.db'])     # -wal/-journal gibi yan dosya da oluşmaz

    def test_baglanti_salt_okunur(self):
        c = AK.ac(self.db)
        try:
            with self.assertRaises(sqlite3.OperationalError): c.execute("INSERT INTO musteriler VALUES(9,'X','1')")
        finally: c.close()

    def test_veritabani_yoksa_kod_2(self):
        self.assertEqual(AK.main([os.path.join(self.d, 'yok.db')]), 2)


if __name__ == '__main__': unittest.main()
