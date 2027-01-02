"""Usta iş emri düzenleme sayfası: "Yapılan işlem" etiket seçici, Giriş KM yalnız doluyken zorunlu, uzun işlem metni kesilmez."""
import importlib, os, shutil, sqlite3, sys, tempfile, unittest
from contextlib import closing
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
MODULLER = ("app", "config", "database", "security", "services", "time_utils", "etiket_yazici")


class IsEmriDuzenle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dizin = Path(tempfile.mkdtemp(prefix="servis-defteri-duzenle-")); cls.addClassCleanup(shutil.rmtree, cls.dizin, ignore_errors=True)
        (cls.dizin / "app").mkdir()
        for m in ("app.py", "config.py", "database.py", "security.py", "services.py", "time_utils.py", "listeler.py", "etiket_yazici.py"): shutil.copy2(APP_ROOT / "app" / m, cls.dizin / "app" / m)
        shutil.copytree(APP_ROOT / "app" / "templates", cls.dizin / "app" / "templates")
        shutil.copytree(APP_ROOT / "app" / "varsayilan", cls.dizin / "app" / "varsayilan")
        shutil.copytree(APP_ROOT / "app" / "static", cls.dizin / "app" / "static")      # statik dosya önbellek başlığı testi için
        (cls.dizin / "scripts").mkdir()
        for b in ("_ortam.py", "yedek.py"): shutil.copy2(APP_ROOT / "scripts" / b, cls.dizin / "scripts" / b)
        sys.path.insert(0, str(cls.dizin / "app")); cls.addClassCleanup(sys.path.remove, str(cls.dizin / "app"))
        eski = {k: os.environ.get(k) for k in ("SECRET_KEY", "APP_PASSWORD_HASH", "FORCE_HTTPS_COOKIE", "ENTEGRASYON_API_ANAHTARI")}
        os.environ.update(SECRET_KEY="duzenle-test", FORCE_HTTPS_COOKIE="0", APP_PASSWORD_HASH="pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32)
        def geri():
            for k, v in eski.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v
            for ad in MODULLER: sys.modules.pop(ad, None)
        cls.addClassCleanup(geri)
        for ad in MODULLER: sys.modules.pop(ad, None)
        cls.application = importlib.import_module("app")

    def setUp(self):
        a = self.application
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db_path = os.path.join(self.tmp.name, "servis.db")
        a.app.config.update(TESTING=True, DATABASE=self.db_path, CIHAZ_KAPISI=False)
        a.init_db(self.db_path, os.path.join(self.tmp.name, "yedek"), a.COP_GUN, a.now, a.tr_upper, a.temiz_plaka)
        self.client = a.app.test_client(); self.csrf = "t"
        with self.client.session_transaction() as s:
            s["giris_yapildi"] = True; s["sv"] = a._oturum_imza(); s["csrf_token"] = self.csrf

    def tearDown(self): self.application.app.config["DATABASE"] = self.application.DB_PATH
    def sql(self, q, p=()):
        with closing(sqlite3.connect(self.db_path)) as c:
            r = c.execute(q, p).fetchall(); c.commit(); return r
    def ac(self, km="1000"):
        self.client.post("/is-emirleri/hizli", data={"plaka": "35 ABC 123", "giris_km": km, "gelis_nedeni": "Bakım", "musteri_ad": "Deneme", "telefon": "0532 111 22 33"}, headers={"X-CSRF-Token": self.csrf})
        return self.sql("SELECT id,arac_id FROM is_emirleri ORDER BY id DESC")[0]
    def kaydet(self, ie, arac, **ek):
        f = {"arac_id": arac, "gelis_at": "2026-12-01T10:00", "giris_km": "1000", "gelis_nedeni": "Bakım", "yapilan_islem": "", "durum": "Devam Ediyor", "notlar": ""}; f.update(ek)
        return self.client.post(f"/is-emirleri/duzenle/{ie}", data=f, headers={"X-CSRF-Token": self.csrf})

    def test_yapilan_islem_etiket_secici_ve_deger(self):
        ie, _ = self.ac(); self.sql("UPDATE is_emirleri SET yapilan_islem=? WHERE id=?", ("Yağ (5W-30,4 lt), Balata", ie))
        h = self.client.get(f"/is-emirleri/duzenle/{ie}").get_data(as_text=True)
        self.assertIn('id="yapilan_islem_ara"', h); self.assertIn('name="yapilan_islem"', h)
        self.assertIn('value="Yağ (5W-30,4 lt), Balata"', h)
        self.assertEqual(h.count("<div class=\"islem-secici\" data-islem-secici"), 1)      # yalnızca yapılan işlem (geliş nedeni alanı kalktı)

    def test_uzun_islem_metni_kesilmez(self):
        ie, ar = self.ac(); uzun = ", ".join(f"İşlem {n}" for n in range(1, 90))
        self.assertGreater(len(uzun), 500); self.assertLessEqual(len(uzun), 1000)
        self.assertEqual(self.kaydet(ie, ar, yapilan_islem=uzun).status_code, 302)
        self.assertEqual(self.sql("SELECT yapilan_islem FROM is_emirleri WHERE id=?", (ie,))[0][0], uzun)

    def test_cok_buyuk_kimlik_500_degil_404_verir(self):
        for yol in ("/araclar/99999999999999999999", "/musteriler/duzenle/99999999999999999999", "/is-emirleri/duzenle/99999999999999999999"):
            self.assertEqual(self.client.get(yol).status_code, 404, yol)

    def test_degismeyen_vendor_dosyalari_onbellege_alinir_uygulama_dosyalari_alinmaz(self):
        """Bootstrap/yazı tipi bir gün önbellekte kalır (telefon her sayfada yeniden sormasın); arayuz.css her seferinde sürüm denetimiyle gelir."""
        v = self.client.get("/static/vendor/bootstrap.min.css"); self.assertEqual(v.status_code, 200); self.assertIn("max-age=86400", v.headers.get("Cache-Control", ""))
        a = self.client.get("/static/arayuz.css"); self.assertEqual(a.status_code, 200); self.assertNotIn("max-age=86400", a.headers.get("Cache-Control", ""))

    def test_km_dolu_iken_bos_birakilamaz(self):
        ie, ar = self.ac("1000"); self.kaydet(ie, ar, giris_km="")
        self.assertEqual(self.sql("SELECT giris_km FROM is_emirleri WHERE id=?", (ie,))[0][0], 1000)
        self.assertIn("required", self.client.get(f"/is-emirleri/duzenle/{ie}").get_data(as_text=True).split('id="giris_km"')[1].split(">")[0])

    def test_km_bos_iken_kayit_gecer(self):
        ie, ar = self.ac(); self.sql("UPDATE is_emirleri SET giris_km=NULL WHERE id=?", (ie,))
        h = self.client.get(f"/is-emirleri/duzenle/{ie}").get_data(as_text=True)
        self.assertNotIn("required", h.split('id="giris_km"')[1].split(">")[0])
        r = self.kaydet(ie, ar, giris_km="", yapilan_islem="Yağ değişimi", durum="Tamamlandı")
        self.assertEqual(r.status_code, 302)
        s = self.sql("SELECT giris_km,yapilan_islem,durum FROM is_emirleri WHERE id=?", (ie,))[0]
        self.assertEqual(s, (None, "Yağ değişimi", "Tamamlandı"))
        # km sonradan yazılırsa kaydedilir; çok büyük değer yine reddedilir
        self.kaydet(ie, ar, giris_km="123 456", durum="Tamamlandı"); self.assertEqual(self.sql("SELECT giris_km FROM is_emirleri WHERE id=?", (ie,))[0][0], 123456)
        self.sql("UPDATE is_emirleri SET giris_km=NULL WHERE id=?", (ie,)); self.kaydet(ie, ar, giris_km="99999999")
        self.assertIsNone(self.sql("SELECT giris_km FROM is_emirleri WHERE id=?", (ie,))[0][0])

    def test_tarayici_dogrulamasi_bos_kmyi_yalniz_zorunluysa_reddeder(self):
        """Sunucu km boşken kaydı kabul ediyorsa tarayıcı doğrulaması (dogrula.js) da Kaydet'i kilitlememeli (gerçek tarayıcıda denendi)."""
        js = (APP_ROOT / "app" / "static" / "dogrula.js").read_text(encoding="utf-8")
        self.assertIn("if(!d) return el.hasAttribute('required')?", js)
        self.assertIn("dogrula.js') }}?v=4", (APP_ROOT / "app" / "templates" / "base.html").read_text(encoding="utf-8"))   # önbellekteki eski betik kalmasın


    def test_sayfa_basligi_ve_h1(self):
        """Her panel sayfasında ayırt edici sekme başlığı ve (ekran okuyucu için) tek bir <h1> olmalı."""
        for yol, baslik in (("/panel", "Panel"), ("/musteriler", "Müşteriler"), ("/qr-cikar", "QR Çıkar"), ("/is-emirleri", "İş emirleri")):
            h = self.client.get(yol).get_data(as_text=True)
            self.assertIn("<title>" + baslik, h, yol)
            self.assertEqual(h.count("<h1"), 1, yol)

    def test_panelde_bakimi_gelen_arac_bildirimi(self):
        """Son periyodik bakımı 6 aydan eski, açık işi olmayan araç panelde sayılır; "Hatırlattım" denince bildirim kalkar."""
        a = self.application; a._BAKIM_ONBELLEK.clear()
        self.assertNotIn("bakım zamanı", self.client.get("/panel").get_data(as_text=True))
        ie, ar = self.ac("1000"); a._BAKIM_ONBELLEK.clear()
        self.sql("UPDATE is_emirleri SET durum='Tamamlandı',gelis_nedeni='Periyodik bakım',gelis_at='2020-01-01 10:00:00' WHERE id=?", (ie,))
        h = self.client.get("/panel").get_data(as_text=True)
        self.assertIn("1 araç bakım zamanı", h); self.assertIn("/istatistik#bakim", h); self.assertIn('data-idler="%d"' % ar, h)
        r = self.client.post("/araclar/%d/hatirlatildi" % ar, data={"csrf_token": self.csrf}, headers={"X-CSRF-Token": self.csrf}); self.assertEqual(r.status_code, 302)
        self.assertNotIn("bakım zamanı", self.client.get("/panel").get_data(as_text=True))

    def test_tek_alan_acilista_yazilan_islem_olur_eski_neden_korunur_ve_aranir(self):
        """İş emri açarken de düzenlerken de tek alan var: "Yapılan işlem". Eski istemcinin gelis_nedeni'si oraya düşer, eski kayıt silinmez, aramada bulunur."""
        h = lambda **k: self.client.post("/is-emirleri/hizli", data=dict({"plaka": "35 ABC 123", "giris_km": "1000", "musteri_ad": "Deneme", "telefon": "0532 111 22 33"}, **k), headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(h(yapilan_islem="Triger seti, Balata").status_code, 302)
        ie, ar = self.sql("SELECT id,arac_id FROM is_emirleri ORDER BY id DESC")[0]
        self.assertEqual(self.sql("SELECT yapilan_islem,COALESCE(gelis_nedeni,'') FROM is_emirleri WHERE id=?", (ie,))[0], ("Triger seti, Balata", ""))
        self.assertIn("/is-emirleri/duzenle/%d" % ie, self.client.get("/is-emirleri?q=triger").get_data(as_text=True))
        self.sql("UPDATE is_emirleri SET durum='Tamamlandı' WHERE id=?", (ie,))
        self.assertEqual(h(gelis_nedeni="Akü").status_code, 302)      # eski istemci
        ie2 = self.sql("SELECT id FROM is_emirleri ORDER BY id DESC")[0][0]; self.assertEqual(self.sql("SELECT yapilan_islem FROM is_emirleri WHERE id=?", (ie2,))[0][0], "Akü")
        self.sql("UPDATE is_emirleri SET yapilan_islem=NULL,gelis_nedeni='Eski neden' WHERE id=?", (ie2,))      # eski kayıt: yalnız gelis_nedeni dolu
        sayfa = self.client.get(f"/is-emirleri/duzenle/{ie2}").get_data(as_text=True)
        self.assertNotIn('name="gelis_nedeni"', sayfa); self.assertIn('value="Eski neden"', sayfa)      # tek kutuda görünür
        f = {"arac_id": ar, "gelis_at": "2026-12-01T10:00", "giris_km": "1000", "yapilan_islem": "Eski neden, Yağ", "durum": "Devam Ediyor", "notlar": ""}
        self.assertEqual(self.client.post(f"/is-emirleri/duzenle/{ie2}", data=f, headers={"X-CSRF-Token": self.csrf}).status_code, 302)
        self.assertEqual(self.sql("SELECT gelis_nedeni,yapilan_islem FROM is_emirleri WHERE id=?", (ie2,))[0], ("Eski neden", "Eski neden, Yağ"))      # eski sütun silinmez

if __name__ == "__main__": unittest.main()
