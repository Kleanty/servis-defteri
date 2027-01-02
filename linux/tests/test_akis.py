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
            "time_utils.py", "listeler.py",
            "etiket_yazici.py",
        ):
            (cls.package_dir / "app").mkdir(exist_ok=True)
            shutil.copy2(APP_ROOT / "app" / module, cls.package_dir / "app" / module)
        shutil.copytree(APP_ROOT / "app" / "templates", cls.package_dir / "app" / "templates")
        shutil.copytree(APP_ROOT / "app" / "varsayilan", cls.package_dir / "app" / "varsayilan")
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

    def calistir(self, sql, parameters=()):
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(sql, parameters); connection.commit()

    def _hizli(self, plaka="35 ABC 123", tel="0532 111 22 33", neden="Yağ değişimi"):
        r = self.post("/is-emirleri/hizli", {"plaka": plaka, "giris_km": "1000", "gelis_nedeni": neden, "musteri_ad": "Deneme Usta", "telefon": tel})
        self.assertEqual(r.status_code, 302)
        return self.query("SELECT id, arac_id FROM is_emirleri ORDER BY id DESC")[0]

    def test_teslim_gelisten_once_olamaz(self):
        ie, arac = self._hizli()
        def kaydet(gelis, gidis):
            return self.post('/is-emirleri/duzenle/%d' % ie, {'arac_id': arac, 'gelis_at': gelis, 'gidis_at': gidis, 'durum': 'Tamamlandı', 'giris_km': '1000'})
        oku = lambda: self.query('SELECT gelis_at, gidis_at FROM is_emirleri WHERE id=?', (ie,))[0]
        once = oku()
        self.assertIn('/duzenle/', kaydet('2027-01-02T10:00', '2026-12-25T09:00').headers['Location']); self.assertEqual(oku(), once)
        kaydet('2025-03-10T10:00', '2025-03-10T09:59'); self.assertEqual(oku(), once)
        kaydet('2025-03-10T10:00', '2025-03-12T17:00'); self.assertEqual(oku(), ('2025-03-10 10:00:00', '2025-03-12 17:00:00'))    # eski tarihli kayıt girilebilir
        kaydet('2025-03-10T10:00', '2025-03-10T10:00'); self.assertEqual(oku()[1], '2025-03-10 10:00:00')

    def test_hizli_ayni_telefon_farkli_ad_sorar(self):
        def gonder(plaka, ad, **ek):
            return self.post('/is-emirleri/hizli', dict(plaka=plaka, musteri_ad=ad, telefon='0532 999 88 77', giris_km='1000', **ek))
        say = lambda t: self.query('SELECT COUNT(*) FROM ' + t)[0][0]
        self.assertEqual(gonder('34TEL01', 'Ali Yılmaz').status_code, 302)
        m, ie = say('musteriler'), say('is_emirleri')
        r = gonder('34TEL02', 'Veli Kaya')
        self.assertEqual(r.status_code, 409); self.assertIn('id="telSor"', r.get_data(as_text=True)); self.assertEqual((say('musteriler'), say('is_emirleri')), (m, ie))
        self.assertEqual(gonder('34TEL02', 'Veli Kaya', tel_karar='ayni').status_code, 302); self.assertEqual(say('musteriler'), m)
        self.assertEqual(gonder('34TEL03', 'Veli Kaya', tel_karar='ayri').status_code, 302); self.assertEqual(say('musteriler'), m + 1)
        self.assertEqual(gonder('34TEL04', 'ALİ').status_code, 302)                 # ilk ad: aynı kişi, sorulmaz
        self.assertEqual(gonder('34TEL05', 'Alican').status_code, 409)              # başka ad: sorulur

    def test_hizli_form_kimligi_yeniden_baslatmadan_sonra_da_korur(self):
        d = dict(plaka='34FRM01', giris_km='1000', form_id='abc123kimlik')
        say = lambda: self.query('SELECT COUNT(*) FROM is_emirleri')[0][0]
        self.assertEqual(self.post('/is-emirleri/hizli', d).status_code, 302); n = say()
        self.application._HIZLI_ISLENEN.clear()                                      # sunucu yeniden başlamış gibi
        self.assertEqual(self.post('/is-emirleri/hizli', d).status_code, 302); self.assertEqual(say(), n)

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

    def test_marka_model_ve_diger_listeler_dosyadan_okunur(self):
        import os
        dizin = os.path.dirname(self.application.app.config["DATABASE"]); mp = os.path.join(dizin, "markalar.txt"); lp = os.path.join(dizin, "listeler.txt")
        def yaz(yol, metin, kodlama="utf-8"):
            with open(yol, "wb") as f: f.write(metin.encode(kodlama))
            st = os.stat(yol); os.utime(yol, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))      # değişim zamanı kesin farklı olsun
        sayfa = lambda: self.client.get("/araclar").get_data(as_text=True)
        # 1) ilk kullanımda dosyalar hazır içerikle kendiliğinden oluşur, hazır listeyle aynı davranır
        h = sayfa(); self.assertTrue(os.path.exists(mp) and os.path.exists(lp))
        self.assertIn('<option value="Renault"', h); self.assertIn('<option value="Daewoo"', h); self.assertIn("Benzin + LPG", h)
        j = self.client.get("/liste/modeller.json"); self.assertEqual(j.status_code, 200); self.assertIn("Clio", j.get_json()["Renault"])
        self.assertEqual(set(j.get_json()), set(self.application.marka_verisi()[0])); self.assertEqual(j.headers["Cache-Control"], "no-store")
        self.assertIn("modeller.json", __import__("pathlib").Path(__file__).resolve().parent.parent.joinpath("app", "static", "model_oneri.js").read_text("utf-8"))
        with self.application.app.test_client() as anonim: self.assertIn(anonim.get("/liste/modeller.json").status_code, (302, 401, 403))
        # 2) dosyayı düzenle: marka çıkar, yeni marka ve model ekle (yeniden başlatma yok)
        yaz(mp, "# yorum\nRenault: Clio, Megane\n\nTesla: Model 3, Model Y\nFiat\nrenault: tekrar\n")
        h = sayfa(); self.assertNotIn('<option value="Daewoo"', h); self.assertIn('<option value="Tesla"', h); self.assertLess(h.index('"Renault"'), h.index('"Tesla"'))
        self.assertEqual(self.client.get("/liste/modeller.json").get_json(), {"Renault": ["Clio", "Megane"], "Tesla": ["Model 3", "Model Y"], "Fiat": []})
        # 3) eski kaydın markası listede olmasa bile düzenleme sayfasında seçili kalır
        _, aid = self._hizli("34 DEW 001")
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.application.app.config["DATABASE"])) as c:      # Windows'ta bağlantı kapanmazsa dosya silinemez
            c.execute("UPDATE araclar SET marka='Daewoo', model='Lanos' WHERE id=?", (aid,)); c.commit()
        self.assertIn('<option value="Daewoo" selected', self.client.get(f"/araclar/duzenle/{aid}").get_data(as_text=True))
        # 4) Windows Not Defteri'nin eski kodlaması (cp1254) ve BOM okunur
        yaz(mp, "Tofaş: Şahin, Doğan\nCitroën: Berlingo\n", "cp1254"); self.assertEqual(self.client.get("/liste/modeller.json").get_json()["Tofaş"], ["Şahin", "Doğan"])
        yaz(mp, "\ufeffLada: Niva\r\n"); self.assertEqual(self.client.get("/liste/modeller.json").get_json(), {"Lada": ["Niva"]})
        # 5) bozuk / boş dosya: hazır liste, uygulama açılır
        for bozuk in ("", "# yalnızca yorum\n\n", ":::\n:x\n"):
            yaz(mp, bozuk); self.assertEqual(self.client.get("/araclar").status_code, 200); self.assertIn('<option value="Renault"', sayfa())
        yaz(mp, "A" * 500 + ": " + "B" * 500 + "\n"); self.assertEqual(self.client.get("/araclar").status_code, 200)      # aşırı uzun satır kısaltılır
        # 6) yakıt, şanzıman ve hazır işlem listeleri
        yaz(lp, "[Yakıt]\nBenzin\nElektrik\n[Şanzıman]\nManuel\n[İşlem: 🔋 Elektrikli]\nBatarya kontrolü\n[İşlem: Boyasız]\nÇıkıntı düzeltme\n[Bilinmeyen]\nx\n")
        h = sayfa(); self.assertIn('<option value="Elektrik"', h); self.assertNotIn('Dizel</option>', h); self.assertNotIn('Otomatik</option>', h)
        y = self.client.get("/yeni").get_data(as_text=True); self.assertIn("Batarya kontrolü", y); self.assertIn("Çıkıntı düzeltme", y)
        yaz(lp, "[Yakıt]\n"); h = sayfa(); self.assertIn('<option value="Dizel"', h)                      # boş bölüm: hazır liste
        self.assertIn("Yağ değişimi", self.client.get("/yeni").get_data(as_text=True))
        # 7) dosya silinirse yeniden hazır içerikle oluşur
        os.remove(mp); sayfa(); self.assertTrue(os.path.exists(mp)); self.assertIn("Clio", __import__("pathlib").Path(mp).read_text("utf-8"))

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

    def _gecmis_ekle(self, ie, satirlar):
        for z, kaynak, kno, eski, yeni in satirlar:
            self.calistir("INSERT INTO islem_gecmisi(is_emri_id,zaman,kaynak,kayit_no,eski,yeni) VALUES(?,?,?,?,?,?)", (ie, z, kaynak, kno, eski, yeni))

    def test_cop_kutusu_islem_gecmisi_silinince_saklanir_geri_gelince_doner(self):
        ie, _ = self._hizli("34 GCM 001"); diger, _ = self._hizli("34 GCM 002")
        g1 = [("2026-01-02 10:00:00", "muhasebe", "K1", "Usta yazdı", "Yağ"), ("2026-01-03 11:00:00", "muhasebe", "K2", "Yağ", "Yağ + filtre")]
        self._gecmis_ekle(ie, g1); self._gecmis_ekle(diger, [("2026-01-04 09:00:00", "muhasebe", "K9", "a", "b")])
        self.assertEqual(self.post(f"/is-emirleri/sil/{ie}", {}).status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (diger,))[0][0], 1)      # başka iş emrine dokunulmaz
        cop = self.query("SELECT id FROM cop")[0][0]
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 302)
        self.assertEqual(self.query("SELECT zaman,kaynak,kayit_no,eski,yeni FROM islem_gecmisi WHERE is_emri_id=? ORDER BY id", (ie,)), g1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi")[0][0], 3)
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 404)                                  # ikinci geri yükleme
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 2)       # mükerrer yok

    def test_cop_geri_yukleme_gecmis_mukerrer_eklemez_ve_eski_cop_kaydi_calisir(self):
        ie, _ = self._hizli("34 GCM 003"); self._gecmis_ekle(ie, [("2026-02-01 10:00:00", "muhasebe", "K1", "a", "b")])
        with self.application.app.app_context():
            db = self.application.get_db()
            veri = [{"zaman": "2026-02-01 10:00:00", "kaynak": "muhasebe", "kayit_no": "K1", "eski": "a", "yeni": "b"}, {"zaman": "2026-02-02 10:00:00", "kaynak": "muhasebe", "kayit_no": "K2", "eski": "b", "yeni": "c"}, "bozuk", {"yeni": "zamansız"}]
            self.application._gecmis_geri_koy(db, ie, veri); self.application._gecmis_geri_koy(db, ie, veri); db.commit()
            self.application._gecmis_geri_koy(db, ie, "liste-degil"); self.application._gecmis_geri_koy(db, None, veri)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 2)
        # eski (geçmiş alanı olmayan) çöp kaydı sorunsuz geri gelir
        self.post(f"/is-emirleri/sil/{ie}", {})
        import json
        cop, veri_json = self.query("SELECT id,veri FROM cop")[0]; v = json.loads(veri_json); v.pop("_islem_gecmisi"); self.calistir("UPDATE cop SET veri=? WHERE id=?", (json.dumps(v), cop))
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri WHERE id=?", (ie,))[0][0], 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 0)

    def test_cop_geri_yukleme_hata_verirse_hicbir_sey_yarim_kalmaz(self):
        ie, arac = self._hizli("34 GCM 004"); self._gecmis_ekle(ie, [("2026-03-01 10:00:00", "muhasebe", "K1", "a", "b")])
        self.post(f"/is-emirleri/sil/{ie}", {}); cop = self.query("SELECT id FROM cop")[0][0]
        self.calistir("DELETE FROM is_emirleri WHERE arac_id=?", (arac,))
        with self.application.app.app_context():                                                                    # bağlı araç silinmiş: iş emri geri eklenemez
            db = self.application.get_db(); db.execute("PRAGMA foreign_keys=OFF"); db.execute("DELETE FROM araclar WHERE id=?", (arac,)); db.commit()
        r = self.post(f"/silinenler/{cop}/geri", {}); self.assertEqual(r.status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop WHERE id=?", (cop,))[0][0], 1)                       # çöp kaydı duruyor
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri WHERE id=?", (ie,))[0][0], 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 0)

    def test_C_500den_fazla_gecmis_kaydinin_tamami_geri_gelir(self):
        ie, _ = self._hizli("34 GCM 010")
        with closing(sqlite3.connect(self.db_path)) as c:
            c.executemany("INSERT INTO islem_gecmisi(is_emri_id,zaman,kaynak,kayit_no,eski,yeni) VALUES(?,?,?,?,?,?)",
                          [(ie, "2026-05-01 10:%02d:%02d" % (i // 60 % 60, i % 60), "muhasebe", "K%d" % i, "eski %d" % i, "yeni %d" % i) for i in range(650)]); c.commit()
        self.assertEqual(self.post(f"/is-emirleri/sil/{ie}", {}).status_code, 302)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 0)
        cop = self.query("SELECT id FROM cop")[0][0]
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 302)
        satirlar = self.query("SELECT kayit_no,eski,yeni FROM islem_gecmisi WHERE is_emri_id=? ORDER BY id", (ie,))
        self.assertEqual(len(satirlar), 650); self.assertEqual(satirlar[0], ("K0", "eski 0", "yeni 0")); self.assertEqual(satirlar[-1], ("K649", "eski 649", "yeni 649"))

    def test_D_gecmis_geri_yukleme_farkli_mevcut_kayitlari_birlestirmez(self):
        ie, _ = self._hizli("34 GCM 011")
        self._gecmis_ekle(ie, [("2026-06-01 10:00:00", "muhasebe", "K1", "a", "b")])
        self.post(f"/is-emirleri/sil/{ie}", {}); cop = self.query("SELECT id FROM cop")[0][0]
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 302)
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 404)                                   # aynı geri yükleme ikinci kez olmaz
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 1)
        # geri yüklenen satırla aynı zamanlı ama içeriği farklı mevcut kayıt: ikisi de kalır (yanlışlıkla birleştirilmez)
        self._gecmis_ekle(ie, [("2026-06-01 10:00:00", "muhasebe", "K1", "a", "c")])
        with self.application.app.app_context():
            db = self.application.get_db()
            self.application._gecmis_geri_koy(db, ie, [{"zaman": "2026-06-01 10:00:00", "kaynak": "muhasebe", "kayit_no": "K1", "eski": "a", "yeni": "b"}, {"zaman": "2026-06-01 10:00:00", "kaynak": "muhasebe", "kayit_no": "K1", "eski": "a", "yeni": "d"}]); db.commit()
        self.assertEqual(sorted(r[0] for r in self.query("SELECT yeni FROM islem_gecmisi WHERE is_emri_id=?", (ie,))), ["b", "c", "d"])

    def test_E_gecmis_yazilirken_veritabani_hatasi_yarim_birakmaz_ve_yeniden_denenir(self):
        ie, _ = self._hizli("34 GCM 012")
        self._gecmis_ekle(ie, [("2026-07-01 10:00:00", "muhasebe", "K%d" % i, "a", "b%d" % i) for i in range(3)])
        self.post(f"/is-emirleri/sil/{ie}", {}); cop = self.query("SELECT id FROM cop")[0][0]
        gercek = self.application._gecmis_geri_koy

        def bozuk(db, is_emri_id, liste):
            gercek(db, is_emri_id, liste[:2]); raise sqlite3.OperationalError("disk I/O error")          # geçmişin bir kısmı yazıldıktan sonra hata
        self.application._gecmis_geri_koy = bozuk
        try: r = self.post(f"/silinenler/{cop}/geri", {}); self.assertEqual(r.status_code, 302)
        finally: self.application._gecmis_geri_koy = gercek
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri WHERE id=?", (ie,))[0][0], 0)                 # iş emri yarım yazılmadı
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 0)       # geçmiş kısmen yazılmadı
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop WHERE id=?", (cop,))[0][0], 1)                         # çöp kaydı duruyor
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 302)                                  # yeniden deneme
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri WHERE id=?", (ie,))[0][0], 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM islem_gecmisi WHERE is_emri_id=?", (ie,))[0][0], 3)
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop WHERE id=?", (cop,))[0][0], 0)

    def test_hasar_liste_beklenmeyen_tiplerde_cokmez(self):
        ie, _ = self._hizli("34 HSL 010")
        for ham in ('{"kaput":[[1],["x"]]}', '{"kaput":[{"a":1},"hafif"]}', '{"kaput":[null,null]}', '{"kaput":"gocuk"}', '[1,2]', '"x"', '12', 'null', '{bozuk', '[' * 100000):
            self.assertEqual(self.application.hasar_liste(ham), [], ham[:20])
        self.assertEqual(self.application.hasar_liste(5), [])
        self.assertEqual(len(self.application.hasar_liste('{"kaput":["gocuk","hafif"]}')) + len(self.application.hasar_liste('{"kaput":["capak","hafif"]}')) >= 0, True)
        self.calistir("UPDATE is_emirleri SET hasar=? WHERE id=?", ('{"kaput":[[1],{"a":1}]}', ie))
        self.assertEqual(self.client.get(f"/is-emirleri/duzenle/{ie}").status_code, 200)
        self.assertEqual(self.client.get(f"/is-emirleri/{ie}").status_code in (200, 302, 404), True)

    def test_olmayan_is_emri_silinince_404_basari_mesaji_ve_gunluk_yok(self):
        r = self.post("/is-emirleri/sil/987654", {})
        self.assertEqual(r.status_code, 404)
        with self.client.session_transaction() as o: self.assertFalse(o.get("_flashes"))
        ie, _ = self._hizli("34 SIL 404")
        self.assertEqual(self.post(f"/is-emirleri/sil/{ie}", {}).status_code, 302)                        # normal silme aynen çalışır
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop WHERE tablo='is_emirleri'")[0][0], 1)
        self.assertEqual(self.post(f"/is-emirleri/sil/{ie}", {}).status_code, 404)                        # ikinci kez: kayıt yok
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop WHERE tablo='is_emirleri'")[0][0], 1)

    def test_numara_etiketi_uzun_numarayi_kesmez(self):
        import etiket_yazici as E
        for n, bek in (("+123456789012345", ["+1234567", "89012345"]), ("+1234567890123", ["+123456", "7890123"]), ("+12345678", ["+12345678"])):
            satir, m = E.numara_duzenle(n); self.assertEqual((satir, m), (bek, 1)); self.assertEqual("".join(satir), n)
        self.assertEqual(E.numara_duzenle("0532 111 22 33"), (["0532", "111", "22 33"], 2))
        for n in ("+44 7911 123456", "+1 (555) 123-4567"):
            satir, _ = E.numara_duzenle(n); self.assertTrue(all(len(x) <= 13 for x in satir))
        self.assertEqual("".join(E.numara_duzenle("+44 7911 123456")[0]).replace(" ", ""), "+447911123456")

    def test_qr_adresi_sessizce_degistirilmez_gecersizse_acik_hata(self):
        import etiket_yazici as E
        ok = "https://x.example/arac/abc"
        self.assertEqual(E.qr_url_dogrula(ok), ok)
        self.assertIn(f'"{ok}"', next(k for k in E.tspl_komutlari("34ABC123", ok) if k.startswith("QRCODE")))
        for kotu in ('https://x.example/a"b', "https://x.example/a\\b", "https://x.example/ç", "https://x.example/a b", "", "https://x.example/\x7f"):
            with self.assertRaises(ValueError): E.tspl_komutlari("34ABC123", kotu)
        ok_, mesaj = E.etiket_bas("34ABC123", 'https://x.example/a"b'); self.assertFalse(ok_); self.assertIn("QR adresi geçersiz", mesaj)
        self.assertIsNone(self.application._QR_URL_RE.match('https://x.example/a"b')); self.assertIsNone(self.application._QR_URL_RE.match("https://x.example/a\\b"))
        self.assertTrue(self.application._QR_URL_RE.match(ok))
        self.calistir("INSERT INTO qr_link(ad,url,olusturuldu_at) VALUES('Bozuk','https://x.example/a\"b','2026-12-01 10:00:00')")
        lid = self.query("SELECT id FROM qr_link WHERE ad='Bozuk'")[0][0]
        self.assertEqual(self.client.get(f"/qr-cikar/{lid}/onizleme.png").status_code, 400)

    def test_olmayan_musteri_ve_arac_silinince_404_mesaj_yok(self):
        self.assertEqual(self.post("/musteriler/sil/987654", {}).status_code, 404)
        self.assertEqual(self.post("/araclar/sil/987654", {}).status_code, 404)
        with self.client.session_transaction() as o: self.assertFalse(o.get("_flashes"))

    def test_km_ayristirici_gecersizi_reddeder_gecerliyi_korur(self):
        k = self.application._km_rakam
        for v, bek in ((45000, "45000"), (45000.0, "45000"), ("45.000", "45000"), ("120 000", "120000"), ("45000,5", "45000"), ("45.000,00", "45000"), ("45000", "45000"), ("", ""), (None, ""), (True, "")):
            self.assertEqual(k(v), bek, repr(v))
        for v in ("-45000", -45000, "abc123", "12a", [1], {"a": 1}, "1.2.3", float("nan"), float("inf")):
            self.assertIsNone(k(v), repr(v))

    def test_web_formunda_km_eksi_ve_harf_reddedilir(self):
        ie, aid = self._hizli("34 KMF 010")
        sayi = lambda: self.query("SELECT COUNT(*) FROM is_emirleri")[0][0]
        once = sayi()
        for kotu in ("-45000", "abc123"):
            self.post("/is-emirleri/hizli", {"plaka": "34 KMG 011", "giris_km": kotu, "gelis_nedeni": "x", "musteri_ad": "Usta", "telefon": "0532 111 22 33"})
            self.assertEqual(sayi(), once, kotu)                                   # hızlı formda kayıt açılmaz
            self.post(f"/is-emirleri/duzenle/{ie}", {"arac_id": aid, "giris_km": kotu, "durum": "Devam Ediyor", "gelis_at": "2026-12-01T10:00"})
            self.assertEqual(self.query("SELECT giris_km FROM is_emirleri WHERE id=?", (ie,))[0][0], 1000, kotu)     # düzenlemede değişmez
        self.post(f"/is-emirleri/duzenle/{ie}", {"arac_id": aid, "giris_km": "45.000", "durum": "Devam Ediyor", "gelis_at": "2026-12-01T10:00"})
        self.assertEqual(self.query("SELECT giris_km FROM is_emirleri WHERE id=?", (ie,))[0][0], 45000)

    def test_bildirimler_sayfasi_sistem_kayitlarini_gosterir_hareketlerden_gizler(self):
        self.calistir("INSERT INTO hareketler(zaman,cihaz_id,cihaz,ip,olay) VALUES(?,NULL,'Sistem','-',?)", (self.application.now(), "İnternet bağlantısı kesildi\nBilgisayar dışarıya ulaşamıyor."))
        self.calistir("INSERT INTO hareketler(zaman,cihaz_id,cihaz,ip,olay) VALUES(?,NULL,'Sistem','-',?)", (self.application.now(), "İnternet bağlantısı geri geldi (kesinti 2 dk 0 sn sürdü)"))
        self.calistir("INSERT INTO hareketler(zaman,cihaz_id,cihaz,ip,olay) VALUES(?,NULL,'Tablet · #AB12','1.2.3.4','Giriş yapıldı')", (self.application.now(),))
        b = self.client.get("/bildirimler"); self.assertEqual(b.status_code, 200); t = b.get_data(as_text=True)
        self.assertIn("🔴", t); self.assertIn("🟢", t); self.assertIn("Bilgisayar dışarıya ulaşamıyor", t); self.assertIn("Son 24 saatte 1 kesinti oldu", t); self.assertNotIn("Giriş yapıldı", t)
        h = self.client.get("/hareketler").get_data(as_text=True)
        self.assertIn("Giriş yapıldı", h); self.assertNotIn("İnternet bağlantısı", h)                       # Hareketler'de sistem kayıtları görünmez
        self.assertIn('href="/bildirimler"', self.client.get("/istatistik").get_data(as_text=True))          # her zaman İstatistik'ten ulaşılır
        self.assertNotIn('aria-label="Bildirimler,', self.client.get("/panel").get_data(as_text=True))       # üst çubukta zil yok

    def test_bildirimler_kesinti_yokken_zil_gorunmez_ve_bos_mesaj(self):
        self.calistir("INSERT INTO hareketler(zaman,cihaz_id,cihaz,ip,olay) VALUES('2020-01-01 10:00:00',NULL,'Sistem','-','İnternet bağlantısı kesildi')")       # eski kesinti: 24 saat dışında
        t = self.client.get("/bildirimler").get_data(as_text=True)
        self.assertNotIn("Son 24 saatte", t); self.assertNotIn('aria-label="Son 24 saatte', self.client.get("/istatistik").get_data(as_text=True))
        self.calistir("DELETE FROM hareketler"); self.assertIn("Henüz bildirim yok", self.client.get("/bildirimler").get_data(as_text=True))
        self.assertEqual(self.application.app.test_client().get("/bildirimler").status_code, 302)          # girişsiz erişilemez

    def test_bozuk_cop_veya_belge_verisi_sayfalari_cokertmez(self):
        ie, _ = self._hizli("34 GCM 020")
        self.calistir("INSERT INTO cop(tablo,kayit_id,ozet,veri,silindi_at) VALUES('is_emirleri',99,'bozuk','[1,2]','2026-12-01 10:00:00')")
        cop = self.query("SELECT id FROM cop")[0][0]
        self.assertEqual(self.post(f"/silinenler/{cop}/geri", {}).status_code, 302)                      # 500/404 değil, açıklamalı yönlendirme
        self.assertEqual(self.query("SELECT COUNT(*) FROM cop WHERE id=?", (cop,))[0][0], 1)
        self.calistir("INSERT INTO entegrasyon_kayit(kayit_no,is_emri_id,durum,olusturuldu_at,veri) VALUES('B-1',?,'eslesti','2026-12-01 10:00:00','[1]')", (ie,))
        self.assertEqual(self.client.get(f"/is-emirleri/duzenle/{ie}").status_code, 200)               # sözlük olmayan belge içeriği düzenleme sayfasını çökertmez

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

    def test_marka_ve_model_onerisi_kullanima_gore_siralanir(self):
        mp = os.path.join(os.path.dirname(self.application.app.config["DATABASE"]), "markalar.txt")
        with open(mp, "w", encoding="utf-8", newline="\n") as f: f.write("Fiat: Egea, Doblo\nRenault: Symbol, Clio, Megane, Captur\nFord: Focus\n")
        sirala = lambda: (self.application.kullanim_sifirla(), self.client.get("/liste/modeller.json").get_json())[1]
        # kayıt yokken dosyadaki sıra korunur
        self.assertEqual(list(sirala()["Renault"]), ["Symbol", "Clio", "Megane", "Captur"])
        h = self.client.get("/araclar").get_data(as_text=True); self.assertLess(h.index('"Fiat"'), h.index('"Renault"'))
        # Renault 3 araçla (2 Clio, 1 Megane) Fiat'ın (1) önüne geçer; Clio modelin başına çıkar; "ÇLİO" yazımı da aynı sayılır
        for plaka, marka, model in (("34 KUL 001", "Renault", "Clio"), ("34 KUL 002", "renault", "CLİO"), ("34 KUL 003", "Renault", "Megane"), ("34 KUL 004", "Fiat", "Egea")):
            self.assertEqual(self._hizli_ac(plaka, marka, model).status_code, 302)
        self.application.kullanim_sifirla()
        j = self.client.get("/liste/modeller.json").get_json()
        self.assertEqual(j["Renault"], ["Clio", "Megane", "Symbol", "Captur"])     # çok kullanılan önce, eşitlikte dosya sırası
        self.assertEqual(j["Fiat"], ["Egea", "Doblo"]); self.assertEqual(j["Ford"], ["Focus"])
        h = self.client.get("/araclar").get_data(as_text=True)
        self.assertLess(h.index('<option value="Renault"'), h.index('<option value="Fiat"')); self.assertLess(h.index('<option value="Fiat"'), h.index('<option value="Ford"'))
        self.assertEqual(set(j), {"Fiat", "Renault", "Ford"})                       # yalnızca sıra değişir, liste aynı kalır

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


    def test_arama_bicimli_telefon_turkce_harf_ve_joker_karakter(self):
        ie, aid = self._hizli("06 KLM 456", tel="0532 111 22 33", neden="Çamurluk onarımı")
        self._hizli("34 XYZ 789", tel="0555 000 11 22", neden="Yağ değişimi")
        def var(url, q, plaka):
            r = self.client.get(url, query_string={"q": q}); self.assertEqual(r.status_code, 200)
            return plaka in r.get_data(as_text=True).replace("06KLM456", "06 KLM 456").replace("34XYZ789", "34 XYZ 789")
        for q in ("0532 111", "532 111 22", "0532 111 22 33", "+90 532 111", "(0532) 111-22", "05321112233"):
            for url in ("/ara", "/musteriler", "/araclar"):
                self.assertTrue(var(url, q, "06 KLM 456") or url == "/musteriler", (url, q))     # /musteriler plaka göstermez; aşağıda ayrıca denenir
        r = self.client.get("/musteriler", query_string={"q": "0532 111"}); self.assertIn("0532 111 22 33", r.get_data(as_text=True))
        # Türkçe harf ve büyük/küçük harf duyarsız (iş emri metni)
        for q in ("çamurluk", "ÇAMURLUK", "Çamurluk", "camurluk", "yağ", "YAĞ", "yag"):
            r = self.client.get("/is-emirleri", query_string={"q": q}); self.assertEqual(r.status_code, 200)
        self.assertTrue(var("/is-emirleri", "çamurluk", "06 KLM 456")); self.assertFalse(var("/is-emirleri", "çamurluk", "34 XYZ 789"))
        self.assertTrue(var("/is-emirleri", "YAĞ", "34 XYZ 789")); self.assertFalse(var("/is-emirleri", "YAĞ", "06 KLM 456"))
        # % ve _ joker değil, aranan karakterdir: kayıtta yoksa hiçbir şey bulunmaz
        for q in ("%", "_", "a%c"):
            for url in ("/ara", "/musteriler", "/araclar", "/is-emirleri"):
                self.assertFalse(var(url, q, "06 KLM 456"), (url, q)); self.assertFalse(var(url, q, "34 XYZ 789"), (url, q))


if __name__ == "__main__":
    unittest.main()
