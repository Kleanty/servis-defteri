import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock


APP_ROOT = Path(__file__).resolve().parents[1]
MODULLER = ("app", "config", "database", "security", "services", "time_utils", "etiket_yazici")


class QrCikar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package_dir = Path(tempfile.mkdtemp(prefix="servis-defteri-qrcikar-"))
        cls.addClassCleanup(shutil.rmtree, cls.package_dir, ignore_errors=True)
        (cls.package_dir / "app").mkdir()
        for module in ("app.py", "config.py", "database.py", "security.py", "services.py", "time_utils.py", "etiket_yazici.py"):
            shutil.copy2(APP_ROOT / "app" / module, cls.package_dir / "app" / module)
        shutil.copytree(APP_ROOT / "app" / "templates", cls.package_dir / "app" / "templates")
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

    def linkler(self):
        with closing(sqlite3.connect(self.db_path)) as c:
            return c.execute("SELECT id, ad, url FROM qr_link ORDER BY id").fetchall()

    def test_sayfa_web_ve_instagram_adreslerini_gosterir(self):
        r = self.client.get("/qr-cikar")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("QR Çıkar", html)
        self.assertIn("Web sitesi", html)
        self.assertIn("https://ornek-servis.com", html)
        self.assertIn("Instagram", html)
        self.assertIn("https://www.instagram.com/test.servis", html)
        self.assertEqual([(a, u) for _, a, u in self.linkler()],
                         [("Web sitesi", "https://ornek-servis.com"), ("Instagram", "https://www.instagram.com/test.servis")])
        # önizleme resimleri sayfada hazır yüklenmez: yalnızca data-src, "Önizle" düğmesiyle açılır
        self.assertNotIn(' src="/qr-cikar/', html)
        self.assertIn("Önizle", html)

    def test_tohum_bir_kez_silinince_geri_gelmez(self):
        self.client.get("/qr-cikar")
        ilk = self.linkler()
        self.assertEqual(len(ilk), 2)
        self.assertEqual(self.post(f"/qr-cikar/sil/{ilk[1][0]}").status_code, 302)
        self.client.get("/qr-cikar")
        self.assertEqual([a for _, a, _ in self.linkler()], ["Web sitesi"])

    def test_link_ekle_ve_sil(self):
        r = self.post("/qr-cikar/ekle", {"ad": "  Konum  ", "url": "https://maps.app.goo.gl/abc123"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.linkler()[-1][1:], ("Konum", "https://maps.app.goo.gl/abc123"))
        lid = self.linkler()[-1][0]
        self.assertEqual(self.post(f"/qr-cikar/sil/{lid}").status_code, 302)
        self.assertNotIn(lid, [x[0] for x in self.linkler()])
        self.assertEqual(self.post("/qr-cikar/sil/99999").status_code, 404)

    def test_gecersiz_girisler_eklenmez(self):
        gecersiz = [
            ("K", "https://ornek.com/a"),                                  # 1 harfli ad
            ("A" * 15, "https://ornek.com/a"),                             # çok uzun ad
            ("Konum", "javascript:alert(1)"),
            ("Konum", "www.site.com"),
            ("Konum", "https://ornek.com/çay"),                            # Türkçe harf
            ("Konum", "https://ornek.com/a b"),                            # boşluk
            ("Konum", "https://" + "a" * 250),                             # çok uzun adres
            ("", "https://ornek.com/a"),
        ]
        for ad, url in gecersiz:
            r = self.post("/qr-cikar/ekle", {"ad": ad, "url": url})
            self.assertEqual(r.status_code, 302, (ad, url))
        # tohum satırları (sayfa açılınca) dışında hiçbir şey eklenmemiş olmalı
        self.assertEqual([x for x in self.linkler() if x[1] == "Konum" or len(x[1]) < 2 or len(x[1]) > 14], [])

    def test_onizleme_png_ve_bilinmeyen_404(self):
        self.client.get("/qr-cikar")
        lid = self.linkler()[0][0]
        r = self.client.get(f"/qr-cikar/{lid}/onizleme.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/png")
        self.assertTrue(r.data.startswith(b"\x89PNG"))
        self.assertEqual(self.client.get("/qr-cikar/99999/onizleme.png").status_code, 404)
        self.assertEqual(self.post("/qr-cikar/99999/yazdir", {"adet": "1"}).status_code, 404)

    def test_yazdir_etiket_basi_dogru_cagirir(self):
        self.client.get("/qr-cikar")
        lid, ad, url = self.linkler()[1]
        with mock.patch.object(self.application.EY, "etiket_bas", return_value=(True, "Etiket yazıcıya gönderildi.")) as m:
            r = self.client.post(f"/qr-cikar/{lid}/yazdir", data={"adet": "3"},
                                 headers={"X-CSRF-Token": self.csrf_token, "X-Requested-With": "fetch", "Accept": "application/json"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])
        m.assert_called_once_with(ad, url, adet=3)
        with mock.patch.object(self.application.EY, "etiket_bas", return_value=(True, "ok")) as m:
            self.post(f"/qr-cikar/{lid}/yazdir", {"adet": "99"})
            m.assert_called_once_with(ad, url, adet=20)
        with mock.patch.object(self.application.EY, "etiket_bas", return_value=(False, "Yazıcı bağlı değil")):
            r = self.client.post(f"/qr-cikar/{lid}/yazdir", data={"adet": "1"},
                                 headers={"X-CSRF-Token": self.csrf_token, "X-Requested-With": "fetch", "Accept": "application/json"})
        self.assertEqual(r.status_code, 503)
        self.assertFalse(r.get_json()["ok"])

    def test_girissiz_erisim_yonlendirilir(self):
        anon = self.application.app.test_client()
        for yol in ("/qr-cikar", "/qr-cikar/1/onizleme.png"):
            r = anon.get(yol)
            self.assertEqual(r.status_code, 302, yol)
            self.assertIn("/login", r.headers["Location"])
        r = anon.post("/qr-cikar/ekle", data={"ad": "Konum", "url": "https://ornek.com/a"})
        self.assertIn(r.status_code, (302, 400, 403))
        self.assertEqual(self.linkler(), [])

    def test_menude_qr_cikar_dugmesi(self):
        html = self.client.get("/panel").get_data(as_text=True)
        self.assertIn('href="/qr-cikar"', html)

    def test_anasayfa_instagram_ve_teslim_oncesi_kontrol(self):
        html = self.application.app.test_client().get("/").get_data(as_text=True)
        self.assertIn('id="instagram"', html)
        self.assertIn("@test.servis", html)
        self.assertIn("https://www.instagram.com/test.servis", html)
        self.assertIn("Teslim öncesi kontrol", html)
        self.assertIn("Araç teslim edilmeden önce yapılan işlemler tekrar kontrol edilir.", html)
        if 'id="yorumlar"' in html:        # Instagram bölümü Google yorumlarının üstünde
            self.assertLess(html.index('id="instagram"'), html.index('id="yorumlar"'))
        if 'id="iletisim"' in html:        # ve iletişim/konumun altında
            self.assertGreater(html.index('id="instagram"'), html.index('id="iletisim"'))


    # ---- Numara etiketi (QR yok, kayıt yok)
    def test_numara_satirlara_bolunur(self):
        EY = self.application.EY
        for girdi in ("0532 111 22 33", "+90 532 111 22 33", "5321112233", "0 (532) 111-22-33"):
            self.assertEqual(EY.numara_duzenle(girdi), (["0532", "111", "22 33"], 2), girdi)
        satirlar, m = EY.numara_duzenle("+49 170 1234567")
        self.assertEqual((satirlar, m), (["+49 170", "1234567"], 1))
        for kotu in ("", "abc", "123", "0532 111 22 3x", "1" * 16, "0532;DROP", "1231231231231", "1234567", "05321112233 5"):
            with self.assertRaises(ValueError, msg=kotu):
                EY.numara_duzenle(kotu)

    def test_numara_etiketi_yalniz_yazi_ve_qr_yok(self):
        kom = self.application.EY.tspl_numara("0532 111 22 33")
        self.assertFalse([k for k in kom if k.startswith("QRCODE")])
        self.assertEqual(len([k for k in kom if k.startswith("TEXT")]), 6)        # 3 satır x sahte kalın
        self.assertTrue(all(k.isascii() and "\n" not in k for k in kom))
        r = self.client.get("/qr-cikar/numara/onizleme.png?n=0532+111+22+33")
        self.assertEqual((r.status_code, r.mimetype), (200, "image/png"))
        self.assertEqual(self.client.get("/qr-cikar/numara/onizleme.png?n=abc").status_code, 400)

    def test_numara_onizleme_ortali_ve_ofset_onizlemeyi_kaydirmaz(self):
        """Yazıcı kaymasını telafi eden ofset yalnız komutlarda olur; önizleme etiketin kendisini (kağıtta görünecek hâli) ortalı gösterir."""
        import io
        from PIL import Image
        EY = self.application.EY
        for xo, yo in (("-4", "-9"), ("0", "0"), ("24", "-16"), ("-20", "12")):
            with mock.patch.dict(os.environ, {"NUMARA_X_OFFSET": xo, "NUMARA_Y_OFFSET": yo, "ETIKET_X_OFFSET": "24"}):
                kom = EY.tspl_numara("0532 111 22 33")
                im = Image.open(io.BytesIO(EY.onizleme_png(kom, EY.numara_ofset()))).convert("L")
                kutu = im.point(lambda v: 255 if v < 128 else 0).getbbox()
                w, h = im.size
                self.assertLess(abs((kutu[0] + kutu[2]) / 2 - w / 2), 12, f"ofset {xo},{yo}: yatayda ortalı değil {kutu}")
                self.assertLess(abs((kutu[1] + kutu[3]) / 2 - h / 2), 14, f"ofset {xo},{yo}: düşeyde ortalı değil {kutu}")
                ilk = next(k for k in kom if k.startswith("TEXT"))
                self.assertTrue(ilk.startswith("TEXT %d," % (((w - 4 * 64) // 2) + int(xo))), "komutlarda ofset korunmalı: " + ilk)

    def test_numara_etiketi_qr_ofsetinden_etkilenmez_ve_kenara_dayanmaz(self):
        EY = self.application.EY
        with mock.patch.dict(os.environ, {"ETIKET_X_OFFSET": "24", "ETIKET_Y_OFFSET": "8"}):
            a = EY.tspl_numara("0532 111 22 33")
        with mock.patch.dict(os.environ, {"ETIKET_X_OFFSET": "-40", "ETIKET_Y_OFFSET": "-8"}):
            self.assertEqual(a, EY.tspl_numara("0532 111 22 33"))
        # varsayılan ofsetle bile alt/üst kenarda 8 noktadan (1 mm) fazla pay kalmalı; yazı 3 satır x 96 nokta
        satirlar_y = [int(k.split(",")[1]) for k in a if k.startswith("TEXT")]
        self.assertGreaterEqual(min(satirlar_y), 0); self.assertLessEqual(max(satirlar_y) + 96, 320 - 4)

    def test_numara_yazdir_kaydetmez_ve_adeti_sinirlar(self):
        with mock.patch.object(self.application.EY, "numara_bas", return_value=(True, "ok")) as m:
            r = self.client.post("/qr-cikar/numara/yazdir", data={"numara": "0532 111 22 33", "adet": "99"},
                                 headers={"X-CSRF-Token": self.csrf_token, "X-Requested-With": "fetch", "Accept": "application/json"})
        self.assertEqual(r.status_code, 200)
        m.assert_called_once_with("0532 111 22 33", adet=20)
        with closing(sqlite3.connect(self.application.DB_PATH)) as c:             # numara hiçbir tabloya yazılmadı
            self.assertEqual(c.execute("SELECT COUNT(*) FROM qr_link WHERE url LIKE '%532%' OR ad LIKE '%532%'").fetchone()[0], 0)
        self.assertNotIn("111 22 33", Path(self.application.LOG_DOSYA).read_text(encoding="utf-8") if getattr(self.application, "LOG_DOSYA", None) and os.path.exists(self.application.LOG_DOSYA) else "")

    def test_numara_yazdir_gecersizde_basmaz_ve_giris_ister(self):
        r = self.client.post("/qr-cikar/numara/yazdir", data={"numara": "abc", "adet": "1"},
                             headers={"X-CSRF-Token": self.csrf_token, "X-Requested-With": "fetch", "Accept": "application/json"})
        self.assertNotEqual(r.status_code, 200); self.assertFalse(r.get_json()["ok"])
        anon = self.application.app.test_client()
        self.assertEqual(anon.get("/qr-cikar/numara/onizleme.png?n=05321112233").status_code, 302)

    def test_sayfada_numara_sekmesi_var(self):
        html = self.client.get("/qr-cikar").get_data(as_text=True)
        for parca in ('id="sk-no"', 'id="no-giris"', "/qr-cikar/numara/yazdir", "Numara kaydedilmez"):
            self.assertIn(parca, html)


if __name__ == "__main__":
    unittest.main()
