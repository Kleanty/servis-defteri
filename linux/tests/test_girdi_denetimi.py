"""Düzenle/ekle formlarında hatalı girdi (fazla haneli telefon, geçersiz e-posta, aşırı uzun metin) kaydedilmez."""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]
MODULLER = ("app", "config", "database", "security", "services", "time_utils", "etiket_yazici")


class GirdiDenetimi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package_dir = Path(tempfile.mkdtemp(prefix="servis-defteri-girdi-"))
        cls.addClassCleanup(shutil.rmtree, cls.package_dir, ignore_errors=True)
        (cls.package_dir / "app").mkdir()
        for module in ("app.py", "config.py", "database.py", "security.py", "services.py", "time_utils.py", "listeler.py", "etiket_yazici.py"):
            shutil.copy2(APP_ROOT / "app" / module, cls.package_dir / "app" / module)
        shutil.copytree(APP_ROOT / "app" / "templates", cls.package_dir / "app" / "templates")
        shutil.copytree(APP_ROOT / "app" / "varsayilan", cls.package_dir / "app" / "varsayilan")
        (cls.package_dir / "scripts").mkdir()
        for betik in ("_ortam.py", "yedek.py"):
            shutil.copy2(APP_ROOT / "scripts" / betik, cls.package_dir / "scripts" / betik)
        sys.path.insert(0, str(cls.package_dir / "app"))
        cls.addClassCleanup(sys.path.remove, str(cls.package_dir / "app"))

        cls.eski_env = {k: os.environ.get(k) for k in ("ISLETME_INSTAGRAM", "PUBLIC_BASE_URL", "SECRET_KEY", "APP_PASSWORD_HASH", "FORCE_HTTPS_COOKIE")}
        cls.addClassCleanup(cls._env_geri)
        os.environ["SECRET_KEY"] = "regression-test-only-key"
        os.environ["APP_PASSWORD_HASH"] = "pbkdf2_sha256$600000$" + ("00" * 16) + "$" + ("00" * 32)
        os.environ["FORCE_HTTPS_COOKIE"] = "0"
        os.environ["ISLETME_INSTAGRAM"] = "https://www.instagram.com/test.servis"
        os.environ["PUBLIC_BASE_URL"] = "https://ornek-servis.com"

        import importlib
        for ad in MODULLER:
            sys.modules.pop(ad, None)
        cls.addClassCleanup(lambda: [sys.modules.pop(ad, None) for ad in MODULLER])
        cls.application = importlib.import_module("app")

    @classmethod
    def _env_geri(cls):
        for k, v in cls.eski_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def setUp(self):
        application = self.application
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = os.path.join(self.temp_dir.name, "servis.db")
        application.app.config.update(TESTING=True, DATABASE=self.db_path, CIHAZ_KAPISI=False)
        application.init_db(self.db_path, os.path.join(self.temp_dir.name, "yedekler"), application.COP_GUN,
                            application.now, application.tr_upper, application.temiz_plaka)
        # tohumlama bayrakları ayarlar.json'da tutulur: her testte sıfırdan başla
        self.ayar_yedek = None
        if os.path.exists(application.AYAR_DOSYA):
            with open(application.AYAR_DOSYA, "rb") as f:
                self.ayar_yedek = f.read()
            os.remove(application.AYAR_DOSYA)
        self.addCleanup(self._ayar_geri)
        self.client = application.app.test_client()
        self.csrf_token = "regression-test-csrf-token"
        with self.client.session_transaction() as session:
            session["giris_yapildi"] = True
            session["sv"] = application._oturum_imza()
            session["csrf_token"] = self.csrf_token

    def _ayar_geri(self):
        self.application.app.config["DATABASE"] = self.application.DB_PATH
        yol = self.application.AYAR_DOSYA
        if os.path.exists(yol):
            os.remove(yol)
        if self.ayar_yedek is not None:
            with open(yol, "wb") as f:
                f.write(self.ayar_yedek)

    def post(self, url, data=None):
        return self.client.post(url, data=data or {}, headers={"X-CSRF-Token": self.csrf_token})


    def _musteri(self, **alan):
        with closing(sqlite3.connect(self.db_path)) as c:
            k = {"ad_soyad": "DENEME USTA", "telefon": "05321112233", "eposta": "", "adres": "", "notlar": ""}; k.update(alan)
            cur = c.execute("INSERT INTO musteriler(ad_soyad,telefon,eposta,adres,notlar,olusturuldu_at,guncellendi_at) VALUES(?,?,?,?,?,'2026-01-01 00:00:00','2026-01-01 00:00:00')",
                            (k["ad_soyad"], k["telefon"], k["eposta"], k["adres"], k["notlar"])); c.commit(); return cur.lastrowid

    def _satir(self, mid):
        with closing(sqlite3.connect(self.db_path)) as c:
            return c.execute("SELECT ad_soyad,telefon,eposta,adres,notlar FROM musteriler WHERE id=?", (mid,)).fetchone()

    def _sayi(self):
        with closing(sqlite3.connect(self.db_path)) as c:
            return c.execute("SELECT COUNT(*) FROM musteriler").fetchone()[0]

    def test_ekle_gecerli_telefon_normallesir_bos_olabilir(self):
        for girdi, bek in (("0532 111 22 33", "05321112233"), ("+90 532 111 22 33", "05321112233"), ("532-111-22-33", "05321112233"), ("", "")):
            once = self._sayi()
            self.post("/musteriler/ekle", {"ad_soyad": "ali", "telefon": girdi})
            self.assertEqual(self._sayi(), once + 1, girdi)
            with closing(sqlite3.connect(self.db_path)) as c:
                self.assertEqual(c.execute("SELECT telefon FROM musteriler ORDER BY id DESC LIMIT 1").fetchone()[0], bek, girdi)

    def test_ekle_hatali_telefon_kaydedilmez(self):
        for kotu in ("0532 111 22 33 4", "053211122334455", "0532 111 22 3", "0532 111", "abc", "0532 111 22 33 / 0212 333 44 55", "0532 111 22 3x", "0532 111 22 33 dahili 5"):
            once = self._sayi()
            r = self.post("/musteriler/ekle", {"ad_soyad": "veli", "telefon": kotu})
            self.assertEqual(self._sayi(), once, kotu)
            self.assertEqual(r.status_code, 302)

    def test_duzenle_fazla_hane_reddedilir_ve_girilen_korunur(self):
        mid = self._musteri()
        r = self.post(f"/musteriler/duzenle/{mid}", {"ad_soyad": "yeni ad", "telefon": "0532 111 22 33 44", "adres": "yeni adres"})
        self.assertEqual(r.status_code, 400)
        html = r.get_data(as_text=True)
        self.assertIn("Telefon geçersiz", html); self.assertIn("13 hane", html)
        self.assertIn("0532 111 22 33 44", html); self.assertIn("yeni adres", html)     # yazdıkların silinmesin
        self.assertEqual(self._satir(mid)[:2], ("DENEME USTA", "05321112233"))             # veritabanı değişmedi

    def test_duzenle_gecerli_kaydeder_ve_eski_bicimli_numara_engellemez(self):
        mid = self._musteri()
        r = self.post(f"/musteriler/duzenle/{mid}", {"ad_soyad": "yeni ad", "telefon": "0533 222 33 44", "eposta": "a@b.com"})
        self.assertEqual(r.status_code, 302); self.assertEqual(self._satir(mid)[:3], ("YENİ AD", "05332223344", "a@b.com"))
        eski = self._musteri(telefon="0532-111-22-33 / 0212 333")          # eskiden doğrulamasız kaydedilmiş kötü kayıt
        goster = self.application.tel_goster("0532-111-22-33 / 0212 333")
        r = self.post(f"/musteriler/duzenle/{eski}", {"ad_soyad": "usta", "telefon": goster, "adres": "sadece adres değişti"})
        self.assertEqual(r.status_code, 302)                                  # telefona dokunulmadıysa başka alan düzenlenebilir
        self.assertEqual(self._satir(eski)[3], "sadece adres değişti")

    def test_eposta_ve_uzun_metinler(self):
        mid = self._musteri()
        for kotu in ("abc", "a@b", "a b@c.com", "a@b.com,c@d.com", "x" * 121 + "@b.com"):
            r = self.post(f"/musteriler/duzenle/{mid}", {"ad_soyad": "x", "eposta": kotu})
            self.assertEqual(r.status_code, 400, kotu); self.assertIn("E-posta geçersiz", r.get_data(as_text=True))
        self.post(f"/musteriler/duzenle/{mid}", {"ad_soyad": "x", "adres": "a" * 400, "notlar": "n" * 2000})
        s = self._satir(mid); self.assertEqual((len(s[3]), len(s[4])), (250, 1000))

    def test_formlarda_istemci_sinirlari_var(self):
        mid = self._musteri()
        for url in ("/musteriler", f"/musteriler/duzenle/{mid}"):
            html = self.client.get(url).get_data(as_text=True)
            self.assertIn('maxlength="17"', html, url); self.assertIn('type="email"', html, url)

    def test_canli_dogrulama_formlara_bagli(self):
        """Hatalı girdide Kaydet butonu canlı kapanır (static/dogrula.js): form ve alanlar işaretli, betik sayfada ve dosya yerinde."""
        mid = self._musteri()
        beklenen = {"/musteriler": ('data-dogrula', 'data-kural="tel"', 'data-kural="eposta"'),
                    f"/musteriler/duzenle/{mid}": ('data-dogrula', 'data-kural="tel"', 'data-kural="eposta"'),
                    "/araclar": ('data-dogrula', 'data-kural="plaka"'),
                    "/eklediklerim": ('data-dogrula', 'data-kural="dolu"')}
        for url, parcalar in beklenen.items():
            html = self.client.get(url).get_data(as_text=True)
            self.assertIn("dogrula.js", html, url)
            for p in parcalar: self.assertIn(p, html, f"{url}: {p}")
        self.assertTrue((APP_ROOT / "app" / "static" / "dogrula.js").is_file())
