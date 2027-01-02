"""Bağlantı izleyici (scripts/baglanti_izle.py) testleri: ağ, systemd ve Windows hizmetleri KULLANILMAZ."""
import os, sqlite3, sys, tempfile, threading, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, 'scripts'))
import baglanti_izle as B


class BaglantiIzle(unittest.TestCase):
    def test_kesinti_iki_turda_dogrulanir_suresiyle_geri_gelir(self):
        iz = B.Izleyici()
        self.assertEqual(iz.adim(True, None, 0), [])                       # açılışta internet var: sessiz
        self.assertEqual(iz.adim(False, None, 30), [])                     # tek başarısız tur: dalgalanma sayılır
        self.assertEqual(iz.adim(True, None, 60), [])
        self.assertEqual(iz.adim(False, None, 90), []); o = iz.adim(False, None, 120)
        self.assertEqual(len(o), 1); self.assertIn('kesildi', o[0]); self.assertIn('alan adıyla', o[0])
        self.assertEqual(iz.adim(False, None, 150), [])                    # aynı kesinti tekrar yazılmaz
        o = iz.adim(True, None, 390); self.assertEqual(len(o), 1); self.assertIn('geri geldi', o[0]); self.assertIn('5 dk 0 sn', o[0])   # 90 -> 390 sn

    def test_acilista_internet_yoksa_ve_tunel_durdu_kaydi(self):
        iz = B.Izleyici()
        iz.adim(False, False, 0); o = iz.adim(False, False, 30)
        self.assertEqual(len(o), 2); self.assertIn('kesildi', o[0]); self.assertIn('1033', o[1]); self.assertIn('açıldığında', o[1])
        o = iz.adim(True, True, 60); self.assertEqual(len(o), 2); self.assertIn('geri geldi', o[0]); self.assertIn('tekrar çalışıyor', o[1])

    def test_tunel_kurulu_degilse_hic_olay_yok(self):
        iz = B.Izleyici()
        for t in range(5): self.assertEqual(iz.adim(True, None, t * 30), [])

    def test_tunel_calisirken_durursa_yazar(self):
        iz = B.Izleyici(); iz.adim(True, True, 0); iz.adim(True, False, 30); o = iz.adim(True, False, 60)
        self.assertEqual(len(o), 1); self.assertIn('çalışmıyor', o[0]); self.assertNotIn('açıldığında', o[0])

    def test_internet_var_hedeflerden_biri_yeterli(self):
        cagri = []
        def bagla(h, timeout=0):
            cagri.append(h)
            if h[0] != '9.9.9.9': raise OSError('yok')
            class K:
                def close(s): pass
            return K()
        self.assertTrue(B.internet_var(bagla)); self.assertEqual(len(cagri), 3)
        self.assertFalse(B.internet_var(lambda h, timeout=0: (_ for _ in ()).throw(OSError('yok'))))

    def test_tunel_durumu_yorumlama(self):
        class R:
            def __init__(s, rc, out): s.returncode = rc; s.stdout = out
        if os.name == 'nt':
            self.assertIsNone(B.tunel_durumu(lambda *a, **k: R(1060, '')))
            self.assertTrue(B.tunel_durumu(lambda *a, **k: R(0, 'STATE : 4  RUNNING')))
            self.assertFalse(B.tunel_durumu(lambda *a, **k: R(0, 'STATE : 1  STOPPED')))
        else:
            self.assertIsNone(B.tunel_durumu(lambda *a, **k: R(0, 'LoadState=not-found\nActiveState=inactive')))
            self.assertTrue(B.tunel_durumu(lambda *a, **k: R(0, 'LoadState=loaded\nActiveState=active')))
            self.assertFalse(B.tunel_durumu(lambda *a, **k: R(0, 'LoadState=loaded\nActiveState=failed')))
        def yok(*a, **k): raise FileNotFoundError('systemctl')
        self.assertIsNone(B.tunel_durumu(yok))

    def test_dongu_olaylari_hareketler_tablosuna_yazar_ve_hatada_calismaya_devam_eder(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 's.db'); c = sqlite3.connect(db)
            c.execute('CREATE TABLE hareketler(id INTEGER PRIMARY KEY AUTOINCREMENT,zaman TEXT,cihaz_id INTEGER,cihaz TEXT,ip TEXT,olay TEXT)'); c.commit(); c.close()
            dur = threading.Event(); sonuc = iter([True, False, False, None, True, True]); turlar = []
            def internet():
                v = next(sonuc)
                if v is None: raise RuntimeError('beklenmedik')           # döngü çökmemeli
                return v
            def bekle(s):
                turlar.append(s)
                if len(turlar) >= 6: dur.set()
            B.dongu(lambda: '2027-01-01 10:00:00', db, 30, dur=dur, internet=internet, tunel=lambda: None, bekle=bekle, saat=lambda: len(turlar) * 30.0)
            c = sqlite3.connect(db); satir = c.execute('SELECT zaman,cihaz_id,cihaz,ip,olay FROM hareketler ORDER BY id').fetchall(); c.close()
            self.assertEqual(len(satir), 2, satir); self.assertEqual(satir[0][:4], ('2027-01-01 10:00:00', None, 'Sistem', '-'))
            self.assertIn('kesildi', satir[0][4]); self.assertIn('geri geldi', satir[1][4])

    def test_kapali_kalma_acilista_kaydedilir_kisa_yeniden_baslatma_kaydedilmez(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 's.db')
            self.assertIsNone(B.kapali_kaldi_mi(db, lambda: '2027-01-01 07:45:00', saat=lambda: 1000.0))          # ilk kurulum: kalp atışı dosyası yok
            B.kalp_yaz(db, lambda: '2027-01-01 02:10:00', saat=lambda: 1000.0)
            self.assertIsNone(B.kapali_kaldi_mi(db, lambda: '2027-01-01 02:10:40', saat=lambda: 1040.0))          # 40 sn: yeniden başlatma
            o = B.kapali_kaldi_mi(db, lambda: '2027-01-01 07:45:00', saat=lambda: 1000.0 + 5 * 3600 + 35 * 60)
            baslik, _, aciklama = o.partition('\n')
            self.assertEqual(baslik, 'Uygulama kapalıydı: 02:10 ile 07:45 arası (5 sa 35 dk 0 sn)'); self.assertIn('elektrik', aciklama)
            o = B.kapali_kaldi_mi(db, lambda: '2027-01-02 07:45:00', saat=lambda: 1000.0 + 30 * 3600)
            self.assertIn('01.01 02:10 ile 02.01 07:45 arası', o)                                                       # gün değişince tarih de yazılır
            with open(os.path.join(d, B.KALP_DOSYASI), 'w') as f: f.write('bozuk')
            self.assertIsNone(B.kapali_kaldi_mi(db, lambda: 'x', saat=lambda: 1.0))                              # bozuk dosya sessiz geçilir

    def test_dongu_acilista_kapali_kalmayi_yazar(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 's.db'); c = sqlite3.connect(db)
            c.execute('CREATE TABLE hareketler(id INTEGER PRIMARY KEY AUTOINCREMENT,zaman TEXT,cihaz_id INTEGER,cihaz TEXT,ip TEXT,olay TEXT)'); c.commit(); c.close()
            B.kalp_yaz(db, lambda: '2027-01-01 02:10:00', saat=lambda: 1000.0)
            dur = threading.Event()
            B.dongu(lambda: '2027-01-01 07:45:00', db, 30, dur=dur, internet=lambda: True, tunel=lambda: None, bekle=lambda s: dur.set(), saat=lambda: 20000.0)
            c = sqlite3.connect(db); satir = c.execute('SELECT cihaz,olay FROM hareketler').fetchall(); c.close()
            self.assertEqual(len(satir), 1); self.assertEqual(satir[0][0], 'Sistem'); self.assertTrue(satir[0][1].startswith('Uygulama kapalıydı'))

    def test_kapali_ayarda_hic_calismaz(self):
        self.assertIsNone(B.dongu(lambda: 'x', 'yok.db', 0, internet=lambda: (_ for _ in ()).throw(AssertionError('çağrılmamalı'))))

    def test_sure_yaz(self):
        self.assertEqual(B.sure_yaz(45), '45 sn'); self.assertEqual(B.sure_yaz(125), '2 dk 5 sn'); self.assertEqual(B.sure_yaz(3725), '1 sa 2 dk 5 sn')

    def test_uyku_sonrasi_uyaninca_kapali_kaydi_yazar(self):
        import shutil
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        anlar = [1000, 1030, 8000, 8030]; tur = [0]; yazilan = []; dur = threading.Event()
        def bekle(_):
            tur[0] += 1
            if tur[0] >= len(anlar): dur.set()
        saat = lambda: anlar[min(tur[0], len(anlar) - 1)]
        now = lambda: '2027-01-02 %02d:%02d:00' % (saat() // 3600, saat() % 3600 // 60)
        B.dongu(now, os.path.join(d, 'servis.db'), 30, dur=dur, internet=lambda: True, tunel=lambda: None, bekle=bekle, saat=saat, yaz=lambda y, z, o: yazilan.append(o))
        self.assertEqual(len(yazilan), 1, yazilan); self.assertIn('Uygulama kapalıydı: 00:17 ile 02:13 arası', yazilan[0])


if __name__ == '__main__':
    unittest.main()
