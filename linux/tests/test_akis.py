import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]


class AkisSayfalari(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package_dir = Path(tempfile.mkdtemp(prefix="servis-defteri-akis-"))
        cls.addClassCleanup(shutil.rmtree, cls.package_dir, ignore_errors=True)
        for module in (
            "app.py",
            "config.py",
            "database.py",
            "security.py",
            "services.py",
            "time_utils.py",
            "etiket_yazici.py",
        ):
            (cls.package_dir / "app").mkdir(exist_ok=True)
            shutil.copy2(APP_ROOT / "app" / module, cls.package_dir / "app" / module)
        shutil.copytree(APP_ROOT / "app" / "templates", cls.package_dir / "app" / "templates")
        (cls.package_dir / "scripts").mkdir()
        for betik in ("_ortam.py", "yedek.py"):
            shutil.copy2(APP_ROOT / "scripts" / betik, cls.package_dir / "scripts" / betik)
        sys.path.insert(0, str(cls.package_dir / "app"))
        cls.addClassCleanup(sys.path.remove, str(cls.package_dir / "app"))

        os.environ["SECRET_KEY"] = "regression-test-only-key"
        os.environ["APP_PASSWORD_HASH"] = (
            "pbkdf2_sha256$600000$"
            + ("00" * 16)
            + "$"
            + ("00" * 32)
        )
        os.environ["FORCE_HTTPS_COOKIE"] = "0"

        import importlib

        # Bu sınıf kendi geçici paketini yükler; bitince modülleri sys.modules'tan çıkarır ki diğer test sınıfları kendi kopyalarını yüklesin
        for ad in ("app", "config", "database", "security", "services", "time_utils", "etiket_yazici"):
            sys.modules.pop(ad, None)
        cls.addClassCleanup(lambda: [sys.modules.pop(ad, None) for ad in ("app", "config", "database", "security", "services", "time_utils", "etiket_yazici")])

        cls.application = importlib.import_module("app")
        cls.istatistik_verileri = importlib.import_module(
            "services"
        ).istatistik_verileri

    def setUp(self):
        application = self.application
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = os.path.join(self.temp_dir.name, "servis.db")
        self.backup_dir = os.path.join(self.temp_dir.name, "yedekler")
        application.app.config.update(
            TESTING=True,
            DATABASE=self.db_path,
            CIHAZ_KAPISI=False,
        )
        application.init_db(
            self.db_path,
            self.backup_dir,
            application.COP_GUN,
            application.now,
            application.tr_upper,
            application.temiz_plaka,
        )
        self.client = application.app.test_client()
        self.csrf_token = "regression-test-csrf-token"
        with self.client.session_transaction() as session:
            session["giris_yapildi"] = True
            session["sv"] = application._oturum_imza()
            session["csrf_token"] = self.csrf_token

    def tearDown(self):
        self.application.app.config["DATABASE"] = self.application.DB_PATH

    def post(self, url, data):
        return self.client.post(
            url,
            data=data,
            headers={"X-CSRF-Token": self.csrf_token},
        )

    def query(self, sql, parameters=()):
        with closing(sqlite3.connect(self.db_path)) as connection:
            return connection.execute(sql, parameters).fetchall()

    def _hizli(self, plaka="35 ABC 123", tel="0532 111 22 33", neden="Yağ değişimi"):
        r = self.post("/is-emirleri/hizli", {"plaka": plaka, "giris_km": "1000", "gelis_nedeni": neden, "musteri_ad": "Deneme Usta", "telefon": tel})
        self.assertEqual(r.status_code, 302)
        return self.query("SELECT id, arac_id FROM is_emirleri ORDER BY id DESC")[0]

    def test_ayni_form_iki_kez_gelirse_tek_is_emri_acilir(self):
        sayfa = self.client.get("/yeni").get_data(as_text=True)
        self.assertIn('name="form_id"', sayfa)
        veri = {"plaka": "35 ABC 123", "giris_km": "1000", "gelis_nedeni": "Yağ", "musteri_ad": "Deneme", "telefon": "0532 111 22 33", "form_id": "ayni-form-1"}
        r1 = self.post("/is-emirleri/hizli", veri); r2 = self.post("/is-emirleri/hizli", veri)
        self.assertEqual((r1.status_code, r2.status_code), (302, 302))
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM araclar")[0][0], 1)
        # hatalı gönderim kimliği yakmaz: düzeltip aynı kimlikle tekrar gönderilebilir
        kotu = dict(veri, form_id="ayni-form-2", giris_km=""); self.assertEqual(self.post("/is-emirleri/hizli", kotu).status_code, 400)
        self.assertEqual(self.post("/is-emirleri/hizli", dict(kotu, giris_km="1200")).status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 2)
        # kimliksiz istek (eski istemci / API dışı betik) eskisi gibi çalışır
        self.assertEqual(self.post("/is-emirleri/hizli", {k: v for k, v in veri.items() if k != "form_id"}).status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 3)

    def test_csv_disa_aktarma(self):
        self.post("/is-emirleri/hizli", {"plaka": "35 ABC 123", "giris_km": "1000", "gelis_nedeni": "=1+1", "musteri_ad": "Ayşe Çelik", "telefon": "0532 111 22 33"})
        for tur, baslik in (("musteriler", "Ad Soyad"), ("araclar", "Plaka"), ("is-emirleri", "Geliş nedeni")):
            r = self.client.get(f"/disa-aktar/{tur}.csv")
            self.assertEqual(r.status_code, 200, tur)
            self.assertIn("text/csv", r.headers["Content-Type"]); self.assertIn("attachment", r.headers["Content-Disposition"])
            self.assertEqual(r.headers["Cache-Control"], "no-store")
            govde = r.get_data()
            self.assertTrue(govde.startswith(b"\xef\xbb\xbf"), "Excel için BOM olmalı")
            metin = govde.decode("utf-8-sig"); self.assertIn(baslik, metin.split("\r\n")[0])
            self.assertGreaterEqual(len(metin.strip().split("\r\n")), 2, tur)
        self.assertIn("AYŞE ÇELİK", self.client.get("/disa-aktar/musteriler.csv").get_data(as_text=True))
        # Excel formülü olarak çalışmasın: "=1+1" başına kesme işareti alır
        self.assertIn("'=1+1", self.client.get("/disa-aktar/is-emirleri.csv").get_data(as_text=True))
        self.assertEqual(self.client.get("/disa-aktar/bilinmeyen.csv").status_code, 404)
        # girişsiz erişim yok
        with self.application.app.test_client() as anonim:
            self.assertIn(anonim.get("/disa-aktar/musteriler.csv").status_code, (302, 401, 403))

    def test_cop_kutusu_silinen_is_emri_geri_gelir(self):
        ie, arac = self._hizli()
        self.assertEqual(self.post(f"/is-emirleri/sil/{ie}", {}).status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri WHERE id=?", (ie,))[0][0], 0)
        cop = self.query("SELECT id, tablo FROM cop")
        self.assertEqual([c[1] for c in cop], ["is_emirleri"])
        self.assertEqual(self.client.get("/silinenler").status_code, 200)
        self.assertEqual(self.post(f"/silinenler/{cop[0][0]}/geri", {}).status_code, 302)
        self.assertEqual(self.query("SELECT arac_id FROM is_emirleri WHERE id=?", (ie,)), [(arac,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop")[0][0], 0)
        # olmayan çöp kaydı: 404
        self.assertEqual(self.post("/silinenler/99999/geri", {}).status_code, 404)

    def test_cop_kutusu_bagli_kayit_yokken_geri_getirmez_sonra_getirir(self):
        ie, arac = self._hizli()
        self.post(f"/is-emirleri/sil/{ie}", {}); self.post(f"/araclar/sil/{arac}", {})
        self.assertEqual(self.query("SELECT COUNT(*) FROM araclar WHERE id=?", (arac,))[0][0], 0)
        ie_cop = self.query("SELECT id FROM cop WHERE tablo='is_emirleri'")[0][0]
        arac_cop = self.query("SELECT id FROM cop WHERE tablo='araclar'")[0][0]
        # araç yokken iş emri geri gelmez, çöp kaydı korunur, veri bozulmaz
        r = self.post(f"/silinenler/{ie_cop}/geri", {}); self.assertEqual(r.status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop WHERE id=?", (ie_cop,))[0][0], 1)
        # önce araç, sonra iş emri
        self.post(f"/silinenler/{arac_cop}/geri", {}); self.post(f"/silinenler/{ie_cop}/geri", {})
        self.assertEqual(self.query("SELECT COUNT(*) FROM araclar WHERE id=?", (arac,))[0][0], 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri WHERE id=?", (ie,))[0][0], 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop")[0][0], 0)

    def test_dis_denetim_duzeltmeleri(self):
        import json as _json
        sec = sys.modules["security"]
        # IPv6: aynı /64 içindeki adresler tek sayaç anahtarı; IPv4 aynen
        self.assertEqual(sec.limit_anahtari("2001:db8:1:2::1"), sec.limit_anahtari("2001:db8:1:2:ffff::9"))
        self.assertNotEqual(sec.limit_anahtari("2001:db8:1:2::1"), sec.limit_anahtari("2001:db8:1:3::1"))
        self.assertEqual(sec.limit_anahtari("203.0.113.7"), "203.0.113.7")
        # elektrik kesintisine karşı tam senkron yazma
        with self.application.app.app_context():
            self.assertEqual(self.application.get_db().execute("PRAGMA synchronous").fetchone()[0], 2)
        # özel/yabancı plakalı kayıtlı araç: düzenleme sayfasında kutu işaretli gelir (aksi halde Kaydet kapanıyordu)
        self.post("/is-emirleri/hizli", {"plaka": "AB123", "ozel_plaka": "1", "giris_km": "10", "gelis_nedeni": "Yağ", "musteri_ad": "Ozel Plaka", "telefon": "0532 111 22 34"})
        aid = self.query("SELECT id FROM araclar WHERE plaka='AB123'")[0][0]
        self.assertIn('id="ozel-alan" checked', self.client.get(f"/araclar/duzenle/{aid}").get_data(as_text=True))
        # çok uzun plaka araç kaydında da reddedilir
        mid = self.query("SELECT musteri_id FROM araclar WHERE id=?", (aid,))[0][0]
        r = self.post("/araclar/ekle", {"plaka": "A" * 300, "ozel_plaka": "1", "musteri_id": str(mid)})
        self.assertEqual(self.query("SELECT COUNT(*) FROM araclar WHERE length(plaka)>12")[0][0], 0)
        # iş emri düzenleme: 500 yerine düzgün yanıt, 2000 karaktere kadar not kesilmeden kalır
        self._hizli("34 DNM 001")
        ie = self.query("SELECT id FROM is_emirleri ORDER BY id DESC LIMIT 1")[0][0]
        for kotu in ("1.0", "abc", "-1"):
            r = self.post(f"/is-emirleri/duzenle/{ie}", {"arac_id": kotu, "gelis_nedeni": "x", "durum": "Beklemede", "giris_km": "10"})
            self.assertEqual(r.status_code, 302, kotu)
        arac = self.query("SELECT arac_id FROM is_emirleri WHERE id=?", (ie,))[0][0]
        uzun = "n" * 1500
        r = self.post(f"/is-emirleri/duzenle/{ie}", {"arac_id": str(arac), "gelis_nedeni": "x", "durum": "Beklemede", "giris_km": "10", "notlar": uzun})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(self.query("SELECT notlar FROM is_emirleri WHERE id=?", (ie,))[0][0]), 1500)
        # geri parametresinde satır sonu 500 vermez
        r = self.post(f"/is-emirleri/duzenle/{ie}", {"arac_id": str(arac), "gelis_nedeni": "x", "durum": "Beklemede", "giris_km": "10", "geri": "/arac/x\r\nX: y"})
        self.assertEqual(r.status_code, 302); self.assertNotIn("\n", r.headers["Location"])
        # hasar JSON'unda liste değeri 500 vermez
        r = self.post("/is-emirleri/hizli", {"plaka": "34 HSR 002", "giris_km": "10", "gelis_nedeni": "x", "musteri_ad": "H", "telefon": "", "hasar": _json.dumps({"kaput": ["gocuk", []]})})
        self.assertLess(r.status_code, 500)
        # /api/islem-ekle ve -sil: nesne olmayan ya da çok derin JSON 500 vermez
        baslik = {"X-CSRF-Token": self.csrf_token, "Content-Type": "application/json"}
        for yol in ("/api/islem-ekle", "/api/islem-sil"):
            for govde in ("[1]", '"abc"', '{"ad":123}', "[" * 100000 + "]" * 100000):
                self.assertLess(self.client.post(yol, data=govde, headers=baslik).status_code, 500, (yol, govde[:10]))

    def test_yeni_is_emri_ayri_sayfa_ve_eski_baglantilar(self):
        r = self.client.get("/yeni?plaka=35ABC123")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn('id="hizliForm"', html)
        self.assertIn('value="35ABC123"', html)
        self.assertIn('name="yapilan_islem"', html); self.assertNotIn('name="gelis_nedeni"', html)      # tek alan: iş emri açılırken de "Yapılan işlem"
        liste = self.client.get("/is-emirleri").get_data(as_text=True)
        self.assertNotIn('id="hizliForm"', liste)           # liste artık formsuz ve hafif
        self.assertIn("/yeni", liste)
        eski = self.client.get("/is-emirleri?yeni=34XYZ987")
        self.assertEqual(eski.status_code, 302)
        self.assertIn("/yeni?plaka=34XYZ987", eski.headers["Location"])

    def test_hizli_kayit_hatasi_yeni_sayfada_gosterilir(self):
        r = self.post("/is-emirleri/hizli", {"plaka": "", "giris_km": "10"})
        self.assertEqual(r.status_code, 400)
        html = r.get_data(as_text=True)
        self.assertIn("Plaka gerekli", html)
        self.assertIn('id="hizliForm"', html)

    def test_arac_sayfasi_ve_kart_baglantilari(self):
        ie, arac = self._hizli()
        r = self.client.get(f"/araclar/{arac}")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        for beklenen in ("35 ABC 123", "Servis geçmişi", "/yeni?plaka=", "tel:", "Aracı düzenle", f"/is-emirleri/duzenle/{ie}"):
            self.assertIn(beklenen, html)
        self.assertEqual(self.client.get("/araclar/99999").status_code, 404)
        liste = self.client.get("/is-emirleri").get_data(as_text=True)
        self.assertIn(f"/araclar/{arac}", liste)               # plaka/müşteri dokunulur
        self.assertIn("tel:", liste)                            # kartta Ara düğmesi
        self.assertNotIn("/is-emirleri/sil/", liste)            # Sil karttan kalktı
        self.assertIn(f"/araclar/{arac}", self.client.get("/araclar").get_data(as_text=True))
        self.assertIn(f"/araclar/{arac}", self.client.get("/ara?q=35ABC").get_data(as_text=True))

    def test_duzenle_sayfasi_sil_durum_ve_yapilan_islem(self):
        ie, arac = self._hizli()
        html = self.client.get(f"/is-emirleri/duzenle/{ie}").get_data(as_text=True)
        self.assertIn('name="yapilan_islem"', html)             # API için korunur
        self.assertIn(f"/is-emirleri/sil/{ie}", html)           # Sil artık burada
        self.assertIn('type="radio"', html)
        self.assertIn("35 ABC 123", html)
        form = {"arac_id": arac, "gelis_at": "2026-11-17T10:00", "giris_km": "1000", "durum": "Tamamlandı", "gelis_nedeni": "Akü", "yapilan_islem": "Akü değişti", "notlar": ""}
        r = self.post(f"/is-emirleri/duzenle/{ie}", form)
        self.assertEqual(r.status_code, 302)
        satir = self.query("SELECT durum, yapilan_islem, gidis_at FROM is_emirleri WHERE id=?", (ie,))[0]
        self.assertEqual(satir[0], "Tamamlandı"); self.assertEqual(satir[1], "Akü değişti"); self.assertTrue(satir[2])
        self.assertEqual(self.post(f"/is-emirleri/sil/{ie}", {}).status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 0)

    def test_liste_alt_filtreleri_devam_beklemede_bugun_teslim(self):
        a, _ = self._hizli("35 AAA 111"); b, _ = self._hizli("35 BBB 222"); c, _ = self._hizli("35 CCC 333")
        self.post(f"/is-emirleri/durum/{b}", {"durum": "Beklemede", "g": "acik"})   # yeni iş emri varsayılan olarak Devam Ediyor açılır
        self.post(f"/is-emirleri/durum/{c}", {"durum": "Tamamlandı", "g": "acik"})
        devam = self.client.get("/is-emirleri?g=acik&d=devam").get_data(as_text=True)
        self.assertIn(f"/is-emirleri/duzenle/{a}", devam); self.assertNotIn(f"/is-emirleri/duzenle/{b}", devam)
        bekl = self.client.get("/is-emirleri?g=acik&d=beklemede").get_data(as_text=True)
        self.assertIn(f"/is-emirleri/duzenle/{b}", bekl); self.assertNotIn(f"/is-emirleri/duzenle/{a}", bekl)
        bugun = self.client.get("/is-emirleri?g=tamam&t=bugun").get_data(as_text=True)
        self.assertIn(f"/is-emirleri/duzenle/{c}", bugun)
        r = self.post(f"/is-emirleri/durum/{b}", {"durum": "Devam Ediyor", "g": "acik", "d": "beklemede"})
        self.assertIn("d=beklemede", r.headers["Location"])     # filtre işlemden sonra korunur

    def test_gecersiz_geri_adresi_reddedilir_gecerli_olan_kabul(self):
        ie, arac = self._hizli()
        r = self.post(f"/is-emirleri/durum/{ie}", {"durum": "Devam Ediyor", "geri": f"/araclar/{arac}"})
        self.assertTrue(r.headers["Location"].endswith(f"/araclar/{arac}"))
        r = self.post(f"/is-emirleri/durum/{ie}", {"durum": "Tamamlandı", "geri": "//evil.example/x"})
        self.assertNotIn("evil", r.headers["Location"])

    def test_musteri_silme_yalniz_duzenle_sayfasinda(self):
        self._hizli()
        self.assertNotIn("/musteriler/sil/", self.client.get("/musteriler").get_data(as_text=True))
        mid = self.query("SELECT id FROM musteriler")[0][0]
        html = self.client.get(f"/musteriler/duzenle/{mid}").get_data(as_text=True)
        self.assertNotIn("/musteriler/sil/", html)              # aracı var: silme yok, açıklama var
        self.assertIn("kayıtlı 1 araç var", html)
        self.query("SELECT 1")
        with closing(sqlite3.connect(self.db_path)) as c:
            c.execute("INSERT INTO musteriler(ad_soyad,olusturuldu_at,guncellendi_at) VALUES('BOS MUSTERI','2026-01-01 10:00:00','2026-01-01 10:00:00')"); c.commit()
        bos = self.query("SELECT id FROM musteriler WHERE ad_soyad='BOS MUSTERI'")[0][0]
        self.assertIn(f"/musteriler/sil/{bos}", self.client.get(f"/musteriler/duzenle/{bos}").get_data(as_text=True))

    def test_panel_baglantilari(self):
        ie, arac = self._hizli()
        self.post(f"/is-emirleri/durum/{ie}", {"durum": "Devam Ediyor"})
        with closing(sqlite3.connect(self.db_path)) as c:
            c.execute("UPDATE is_emirleri SET gelis_at='2020-01-01 10:00:00' WHERE id=?", (ie,)); c.commit()
        html = self.client.get("/panel").get_data(as_text=True)
        self.assertIn("d=devam", html)                           # uyarı Devam Ediyor listesine gider
        self.assertIn("t=bugun", html)
        self.assertIn('href="/yeni"', html)

    def test_kaydet_vazgec_geldigi_ekrana_doner(self):
        ie, arac = self._hizli()
        # araç sayfasından yeni iş emri: plaka dolu, Vazgeç araç sayfasına
        h = self.client.get(f"/yeni?plaka=35ABC123&geri=/araclar/{arac}").get_data(as_text=True)
        self.assertIn('value="35ABC123"', h)
        self.assertIn(f'id="vazgecLink" href="/araclar/{arac}"', h)
        # liste/panel'den: form boş
        self.assertNotIn('value="35ABC123"', self.client.get("/yeni").get_data(as_text=True))
        # yabancı adres kabul edilmez
        h = self.client.get("/yeni?geri=https://evil.example/x").get_data(as_text=True)
        self.assertNotIn("evil", h)
        # hatalı gönderimde Vazgeç hedefi korunur
        r = self.post("/is-emirleri/hizli", {"plaka": "", "giris_km": "10", "vazgec": "/panel"})
        self.assertIn('id="vazgecLink" href="/panel"', r.get_data(as_text=True))
        # iş emri düzenle: Kaydet geri adresine döner; listedeki Düzenle sekmeyi taşır
        form = {"arac_id": arac, "gelis_at": "2026-11-17T10:00", "giris_km": "1000", "durum": "Devam Ediyor", "gelis_nedeni": "Akü", "yapilan_islem": "", "notlar": ""}
        r = self.post(f"/is-emirleri/duzenle/{ie}?geri=/araclar/{arac}", dict(form, geri=f"/araclar/{arac}"))
        self.assertTrue(r.headers["Location"].endswith(f"/araclar/{arac}"))
        liste = self.client.get("/is-emirleri?g=acik&d=devam").get_data(as_text=True)
        self.assertIn(f"/is-emirleri/duzenle/{ie}?geri=", liste)
        # araç düzenle: Kaydet araç sayfasına (veya geri adresine) döner
        r = self.post(f"/araclar/duzenle/{arac}", {"plaka": "35ABC123", "musteri_id": self.query("SELECT musteri_id FROM araclar")[0][0], "marka": "Fiat", "geri": "/araclar"})
        self.assertTrue(r.headers["Location"].endswith("/araclar"))

    def test_qr_servis_karti_musteri_ve_usta_gorunumu(self):
        ie, arac = self._hizli()
        token = self.query("SELECT qr_token FROM araclar WHERE id=?", (arac,))[0][0]
        anon = self.application.app.test_client()                      # girişsiz müşteri
        r = anon.get(f"/arac/{token}")
        self.assertEqual(r.status_code, 200)
        h = r.get_data(as_text=True)
        self.assertIn("35 ABC 123", h); self.assertNotIn("Yeni İş Emri Aç", h)
        usta = self.client.get(f"/arac/{token}").get_data(as_text=True)
        self.assertIn("Yeni İş Emri Aç", usta); self.assertIn("/yeni?plaka=35ABC123", usta)
        self.assertEqual(self.client.get(f"/arac/{arac}/qr").status_code, 200)   # etiket / QR ekranı ayrı işlev

    def test_araclar_ve_musteriler_listeleri_arama_ve_ekleme(self):
        ie, arac = self._hizli()
        l = self.client.get("/araclar?q=ABC").get_data(as_text=True)
        self.assertIn(f"/araclar/{arac}", l); self.assertIn("Yeni araç kaydet", l)
        self.assertNotIn(f"/araclar/{arac}", self.client.get("/araclar?q=ZZZ").get_data(as_text=True))
        m = self.client.get("/musteriler?q=DENEME").get_data(as_text=True)
        self.assertIn("DENEME USTA", m); self.assertIn("/musteriler/ekle", m)
        r = self.post("/musteriler/ekle", {"ad_soyad": "Yeni Musteri", "telefon": "0532 000 00 00"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM musteriler WHERE ad_soyad='YENİ MUSTERI' OR ad_soyad LIKE 'YEN%'")[0][0], 1)
        onceki = self.query("SELECT COUNT(*) FROM musteriler")[0][0]                 # yeni müşteride ad soyad zorunlu: boş / yalnız boşluk kaydedilmez
        for bos in ("", "   "):
            r = self.post("/musteriler/ekle", {"ad_soyad": bos, "telefon": "0532 000 00 01"})
            self.assertEqual(r.status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM musteriler")[0][0], onceki)
        self.assertIn("AD SOYAD *", self.client.get("/musteriler").get_data(as_text=True))


    # ---- Araç kimliği koruması (plaka = araç kimliği) ----
    def test_kimlik_celiskisi_birim(self):
        k = self.application.kimlik_celiskisi
        self.assertIsNone(k("Volkswagen", "Golf", "VW", "Golf 1.6 TDI"))
        self.assertIsNone(k("Mercedes-Benz", "C180", "Mercedes", "C 180"))
        self.assertIsNone(k("Renault", "Clio", "", ""))            # boş alan çelişki değildir
        self.assertIsNone(k("", "", "Fiat", "Egea"))
        self.assertIsNone(k("Fiat", "Egea", "FİAT", "egea sedan"))  # Türkçe büyük harf + kapsama
        self.assertIn("marka uyuşmuyor", k("Fiat", "Egea", "Renault", "Clio"))
        self.assertIn("model uyuşmuyor", k("Fiat", "Egea", "Fiat", "Linea"))

    def _hizli_ac(self, plaka, marka, model, km="1000"):
        return self.post("/is-emirleri/hizli", {"plaka": plaka, "giris_km": km, "gelis_nedeni": "Bakım", "musteri_ad": "Usta", "telefon": "0532 111 22 33", "marka": marka, "model": model})

    def test_hizli_form_kayitli_plakaya_baska_arac_yazilmaz(self):
        self.assertEqual(self._hizli_ac("35 ABC 123", "Fiat", "Egea").status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 1)
        r = self._hizli_ac("35ABC123", "Renault", "Clio", "1200")          # aynı plaka, başka marka
        self.assertEqual(r.status_code, 400)
        self.assertIn("başka bir araç olarak kayıtlı", r.get_data(as_text=True))
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 1)
        self.assertEqual(self.query("SELECT marka, model FROM araclar")[0], ("Fiat", "Egea"))
        r = self._hizli_ac("35 ABC 123", "Fiat", "Linea", "1200")          # aynı marka, başka model
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 1)
        # aynı araç (takma ad / boş alan) normal şekilde açılır
        self.assertEqual(self._hizli_ac("35 ABC 123", "FIAT", "Egea", "1300").status_code, 302)
        self.assertEqual(self._hizli_ac("35 ABC 123", "", "", "1400").status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 3)

    def _duzenle(self, arac_id, plaka, onay=False):
        a = self.query("SELECT musteri_id FROM araclar WHERE id=?", (arac_id,))[0][0]
        f = {"musteri_id": a, "plaka": plaka, "marka": "Fiat", "model": "Egea"}
        if onay: f["plaka_degisim_onay"] = "1"
        return self.post(f"/araclar/duzenle/{arac_id}", f)

    def test_plaka_degisimi_gecmisi_olan_aracta_onay_ister(self):
        ie, arac = self._hizli("35 ABC 123")
        r = self._duzenle(arac, "35 ABC 124")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.query("SELECT plaka FROM araclar WHERE id=?", (arac,))[0][0], "35ABC123")      # onaysız: değişmedi
        self.assertIn("Plaka değişiyor", self.client.get(f"/araclar/duzenle/{arac}").get_data(as_text=True))
        self.assertIn('name="plaka_degisim_onay"', self.client.get(f"/araclar/duzenle/{arac}").get_data(as_text=True))
        self._duzenle(arac, "35 ABC 123")                                                                    # plaka aynı: onay gerekmez
        self.assertEqual(self.query("SELECT plaka FROM araclar WHERE id=?", (arac,))[0][0], "35ABC123")
        self.assertEqual(self._duzenle(arac, "35 ABC 124", onay=True).status_code, 302)
        self.assertEqual(self.query("SELECT plaka FROM araclar WHERE id=?", (arac,))[0][0], "35ABC124")      # onaylı: değişti
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri WHERE arac_id=?", (arac,))[0][0], 1)  # geçmiş duruyor

    def test_plaka_degisimi_gecmisi_olmayan_aracta_onay_istemez(self):
        self._hizli("35 ABC 123")
        with closing(sqlite3.connect(self.db_path)) as c:
            c.execute("INSERT INTO musteriler(ad_soyad) VALUES('BOŞ')"); mid = c.execute("SELECT MAX(id) FROM musteriler").fetchone()[0]
            c.execute("INSERT INTO araclar(musteri_id,plaka,qr_token) VALUES(?,?,?)", (mid, "35DDD444", "tok-bos")); c.commit()
        arac = self.query("SELECT id FROM araclar WHERE plaka='35DDD444'")[0][0]
        self.assertEqual(self._duzenle(arac, "35 DDD 445").status_code, 302)
        self.assertEqual(self.query("SELECT plaka FROM araclar WHERE id=?", (arac,))[0][0], "35DDD445")


if __name__ == "__main__":
    unittest.main()
