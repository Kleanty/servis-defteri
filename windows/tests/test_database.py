"""Veritabanı göçü (migration) regresyon testleri: atomiklik ve eşzamanlı başlangıç."""
import multiprocessing
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT / "app"))
import database  # noqa: E402


def _simdi():
    return "2026-01-01 00:00:00"


def _baslat(db_yolu, yedek_klasoru, tr_upper=str.upper):
    database.init_db(db_yolu, yedek_klasoru, 30, _simdi, tr_upper, lambda s: s)


def _surec(db_yolu, yedek_klasoru, kuyruk):
    try:
        _baslat(db_yolu, yedek_klasoru); kuyruk.put("ok")
    except Exception as ex:  # noqa: BLE001
        kuyruk.put(repr(ex))


def _eski_sema(db_yolu):
    """Göçten önceki (sütunsuz) eski şema + bir müşteri ve araç."""
    with closing(sqlite3.connect(db_yolu)) as c:
        c.executescript("""
        CREATE TABLE musteriler(id INTEGER PRIMARY KEY AUTOINCREMENT, ad_soyad TEXT NOT NULL, telefon TEXT, eposta TEXT, adres TEXT, notlar TEXT);
        CREATE TABLE araclar(id INTEGER PRIMARY KEY AUTOINCREMENT, musteri_id INTEGER NOT NULL, plaka TEXT NOT NULL UNIQUE, marka TEXT, model TEXT, model_yili INTEGER, kilometre INTEGER, yakit_tipi TEXT, sanziman TEXT, lpg_durumu INTEGER DEFAULT 0);
        CREATE TABLE is_emirleri(id INTEGER PRIMARY KEY AUTOINCREMENT, arac_id INTEGER NOT NULL, tarih TEXT NOT NULL, durum TEXT NOT NULL DEFAULT 'Beklemede');
        INSERT INTO musteriler(ad_soyad) VALUES ('ali veli');
        INSERT INTO araclar(musteri_id, plaka) VALUES (1, '34ABC123');
        INSERT INTO is_emirleri(arac_id, tarih) VALUES (1, '2025-05-05');
        """)
        c.commit()


def _kolonlar(db_yolu, tablo):
    with closing(sqlite3.connect(db_yolu)) as c:
        return {r[1] for r in c.execute(f"PRAGMA table_info({tablo})")}


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.dizin = tempfile.TemporaryDirectory(); self.addCleanup(self.dizin.cleanup)
        self.db = str(Path(self.dizin.name) / "data" / "servis.db"); self.yedek = str(Path(self.dizin.name) / "y")
        (Path(self.dizin.name) / "data").mkdir()

    def test_old_database_is_upgraded_and_data_is_kept(self):
        _eski_sema(self.db)
        _baslat(self.db, self.yedek)
        self.assertIn("qr_token", _kolonlar(self.db, "araclar"))
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT ad_soyad FROM musteriler").fetchone()[0], "ALI VELI")
            self.assertTrue(c.execute("SELECT qr_token FROM araclar").fetchone()[0])
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], database.SEMA_SURUMU)

    def test_islem_gecmisi_ve_indeksler_eski_veritabaninda_eklenir_veri_korunur(self):
        _eski_sema(self.db); _baslat(self.db, self.yedek)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT ad_soyad FROM musteriler").fetchone()[0], "ALI VELI")
            c.execute("INSERT INTO islem_gecmisi(is_emri_id,zaman,kaynak,kayit_no,eski,yeni) VALUES(1,'2026-01-01 00:00:00','muhasebe','K1','a','b')"); c.commit()
            idx = {r[1] for r in c.execute("SELECT * FROM sqlite_master WHERE type='index'")}
            self.assertTrue({"ix_islem_gecmisi_is", "ix_entegrasyon_durum"} <= idx)
        _baslat(self.db, self.yedek)        # ikinci açılış: geçmiş satırı silinmez
        with closing(sqlite3.connect(self.db)) as c: self.assertEqual(c.execute("SELECT COUNT(*) FROM islem_gecmisi").fetchone()[0], 1)

    def test_sema_surumu_yeni_veritabaninda_ve_eskisinde_yukselir_asla_dusmez(self):
        _baslat(self.db, self.yedek)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], database.SEMA_SURUMU)
            c.execute("PRAGMA user_version=2"); c.commit()
        _baslat(self.db, self.yedek)                      # eski sürümden gelen veritabanı: sayı yükselir
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], database.SEMA_SURUMU)
            c.execute("PRAGMA user_version=%d" % (database.SEMA_SURUMU + 5)); c.commit()
        _baslat(self.db, self.yedek)                      # daha yeni sürümün veritabanı: sayı düşürülmez
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], database.SEMA_SURUMU + 5)

    def test_migration_is_idempotent(self):
        _eski_sema(self.db); _baslat(self.db, self.yedek)
        with closing(sqlite3.connect(self.db)) as c:
            once = c.execute("SELECT qr_token FROM araclar").fetchone()[0]
        _baslat(self.db, self.yedek)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT qr_token FROM araclar").fetchone()[0], once)

    def test_failure_in_the_middle_leaves_no_partial_migration(self):
        _eski_sema(self.db)
        onceki = {t: _kolonlar(self.db, t) for t in ("musteriler", "araclar", "is_emirleri")}

        def bozuk(_ad):
            raise RuntimeError("göç ortasında hata")

        with self.assertRaises(RuntimeError):
            _baslat(self.db, self.yedek, tr_upper=bozuk)
        for tablo, kolonlar in onceki.items():
            self.assertEqual(_kolonlar(self.db, tablo), kolonlar, f"{tablo} yarım göç izi taşıyor")
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 0)
            tablolar = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertNotIn("hareketler", tablolar)          # yeni tablolar da geri alındı
        _baslat(self.db, self.yedek)                           # sonra düzgün çalışınca göç tamamlanır
        self.assertIn("qr_token", _kolonlar(self.db, "araclar"))

    def test_concurrent_starts_do_not_race(self):
        _eski_sema(self.db)
        ctx = multiprocessing.get_context("spawn")
        kuyruk = ctx.Queue()
        surecler = [ctx.Process(target=_surec, args=(self.db, self.yedek, kuyruk)) for _ in range(4)]
        for s in surecler: s.start()
        for s in surecler: s.join(60)
        sonuclar = [kuyruk.get(timeout=5) for _ in surecler]
        self.assertEqual(sonuclar, ["ok"] * 4, sonuclar)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM araclar").fetchone()[0], 1)
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")


if __name__ == "__main__":
    unittest.main()
