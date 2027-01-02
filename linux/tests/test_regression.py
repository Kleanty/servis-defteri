import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]


class ServisDefteriRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package_dir = Path(tempfile.mkdtemp(prefix="servis-defteri-tests-"))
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

    def test_work_order_create_update_delete_and_restore(self):
        form = {
            "plaka": "34 ABC 123",
            "marka": "Renault",
            "model": "Clio",
            "giris_km": "100000",
            "gelis_nedeni": "Yağ değişimi",
            "musteri_ad": "Test Müşteri",
            "telefon": "0532 111 22 33",
        }
        response = self.post("/is-emirleri/hizli", form)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/arac/", response.headers["Location"])
        vehicle = self.query("SELECT id, kilometre FROM araclar")
        self.assertEqual(len(vehicle), 1)
        self.assertEqual(vehicle[0][1], 100000)
        first_order = self.query("SELECT id FROM is_emirleri")[0][0]

        updated_form = dict(form, giris_km="100500", gelis_nedeni="Fren kontrolü")
        response = self.post("/is-emirleri/hizli", updated_form)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/is-emirleri", response.headers["Location"])
        self.assertEqual(self.query("SELECT COUNT(*) FROM araclar")[0][0], 1)
        orders = self.query("SELECT id, giris_km FROM is_emirleri ORDER BY id")
        self.assertEqual(len(orders), 2)
        self.assertEqual(orders[-1][1], 100500)
        second_order = orders[-1][0]
        vehicle_id = vehicle[0][0]

        edit_time = self.query(
            "SELECT gelis_at FROM is_emirleri WHERE id=?",
            (second_order,),
        )[0][0]
        response = self.post(
            f"/is-emirleri/duzenle/{second_order}",
            {
                "arac_id": str(vehicle_id),
                "gelis_at": edit_time,
                "gidis_at": "",
                "giris_km": "100550",
                "gelis_nedeni": "Fren kontrolü",
                "yapilan_islem": "Balata kontrolü",
                "durum": "Devam Ediyor",
                "notlar": "",
                "hasar": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.query(
                "SELECT giris_km, yapilan_islem FROM is_emirleri WHERE id=?",
                (second_order,),
            )[0],
            (100550, "Balata kontrolü"),
        )
        self.assertEqual(self.query("SELECT kilometre FROM araclar")[0][0], 100550)

        response = self.post(
            f"/is-emirleri/durum/{second_order}",
            {"durum": "Tamamlandı"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(
            self.query(
                "SELECT gidis_at FROM is_emirleri WHERE id=?",
                (second_order,),
            )[0][0]
        )

        response = self.post(f"/is-emirleri/sil/{second_order}", {})
        self.assertEqual(response.status_code, 302)
        deleted = self.query(
            "SELECT id FROM cop WHERE tablo='is_emirleri' AND kayit_id=?",
            (second_order,),
        )
        self.assertEqual(len(deleted), 1)
        response = self.post(f"/silinenler/{deleted[0][0]}/geri", {})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.query(
                "SELECT giris_km, durum FROM is_emirleri WHERE id=?",
                (second_order,),
            )[0],
            (100550, "Tamamlandı"),
        )
        self.assertEqual(self.query("SELECT kilometre FROM araclar")[0][0], 100550)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 2)
        self.assertEqual(
            self.query("SELECT giris_km FROM is_emirleri WHERE id=?", (first_order,))[0][0],
            100000,
        )

    def test_invalid_work_order_does_not_create_records(self):
        response = self.post(
            "/is-emirleri/hizli",
            {"plaka": "34 ABC 123", "giris_km": "", "gelis_nedeni": "Kontrol"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.query("SELECT COUNT(*) FROM musteriler")[0][0], 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM araclar")[0][0], 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 0)

    def test_cross_origin_post_is_rejected(self):
        response = self.client.post(
            "/is-emirleri/hizli",
            data={"plaka": "34 ABC 123", "giris_km": "100"},
            headers={
                "X-CSRF-Token": self.csrf_token,
                "Origin": "https://attacker.example",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.query("SELECT COUNT(*) FROM is_emirleri")[0][0], 0)

    def test_origin_null_and_rewritten_host_are_handled(self):
        import security

        def eslesir(headers, **kw):
            with self.application.app.test_request_context(
                "/musteriler/ekle", method="POST", headers=headers, **kw
            ):
                return security.request_origin_matches()

        self.assertTrue(eslesir({"Origin": "null"}))
        self.assertTrue(eslesir({"Origin": "http://localhost"}))
        self.assertFalse(eslesir({"Origin": "https://attacker.example"}))
        # Host'u yeniden yazan vekil (127.0.0.1 -> ic adres): alan adi tanitilmadikca reddedilir
        host = {"Origin": "https://servis.example", "Host": "127.0.0.1:5000"}
        self.assertFalse(eslesir(host, environ_overrides={"REMOTE_ADDR": "203.0.113.9"}))
        # X-Forwarded-Host yalniz guvenilen vekilden kabul edilir
        host_fwd = dict(host, **{"X-Forwarded-Host": "servis.example"})
        self.assertTrue(eslesir(host_fwd, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}))
        self.assertFalse(eslesir(host_fwd, environ_overrides={"REMOTE_ADDR": "203.0.113.9"}))
        os.environ["ALLOWED_HOSTS"] = "servis.example"
        self.addCleanup(os.environ.pop, "ALLOWED_HOSTS", None)
        self.assertTrue(eslesir(host, environ_overrides={"REMOTE_ADDR": "203.0.113.9"}))

    def test_client_ip_from_forwarded_for_only_via_trusted_proxy(self):
        import security
        os.environ.pop("TRUSTED_PROXY_IPS", None)

        def ip(remote, headers):
            with self.application.app.test_request_context(
                "/", headers=headers, environ_overrides={"REMOTE_ADDR": remote}
            ):
                return security.client_ip()

        # nginx/Caddy: istemcinin yazdigi sahte deger solda kalir, vekilin ekledigi gercek adres sagdadir
        self.assertEqual(ip("127.0.0.1", {"X-Forwarded-For": "6.6.6.6, 198.51.100.7"}), "198.51.100.7")
        self.assertEqual(ip("127.0.0.1", {"X-Forwarded-For": "198.51.100.7"}), "198.51.100.7")
        # Cloudflare Tunnel basligi: XFF yoksa kullanilir
        self.assertEqual(ip("127.0.0.1", {"CF-Connecting-IP": "198.51.100.8"}), "198.51.100.8")
        # Guvenilmeyen kaynaktan gelen basliklar yok sayilir
        self.assertEqual(ip("203.0.113.9", {"X-Forwarded-For": "198.51.100.7", "CF-Connecting-IP": "198.51.100.8"}), "203.0.113.9")
        # Bozuk deger: vekil adresine duser
        self.assertEqual(ip("127.0.0.1", {"X-Forwarded-For": "garbage"}), "127.0.0.1")

    def test_loopback_proxy_trusted_by_default(self):
        import security
        os.environ.pop("TRUSTED_PROXY_IPS", None)
        self.assertTrue(security._trusted_proxy("127.0.0.1"))
        self.assertFalse(security._trusted_proxy("203.0.113.9"))
        os.environ["TRUSTED_PROXY_IPS"] = ""
        self.addCleanup(os.environ.pop, "TRUSTED_PROXY_IPS", None)
        self.assertFalse(security._trusted_proxy("127.0.0.1"))

    def test_km_kept_when_no_work_order_has_km(self):
        with closing(sqlite3.connect(self.db_path)) as c:
            c.execute("INSERT INTO musteriler(ad_soyad) VALUES('m')")
            c.execute("INSERT INTO araclar(musteri_id,plaka,kilometre,lpg_durumu,qr_token) VALUES(1,'34KM001',50000,0,'tk')")
            c.execute("INSERT INTO is_emirleri(arac_id,gelis_at,tarih,giris_km,gelis_nedeni,durum) VALUES(1,'2024-01-01 10:00:00','2024-01-01',NULL,'x','Beklemede')")
            c.commit()
        self.post("/is-emirleri/sil/1", {})
        self.assertEqual(self.query("SELECT kilometre FROM araclar WHERE id=1")[0][0], 50000)

    def test_rejected_integration_payload_drops_unknown_fields(self):
        import json
        from urllib.parse import parse_qs

        payload = self.application._ent_maskele(json.dumps({
            "plaka": "34ABC123",
            "telefon": "05321112233",
            "mobile_number": "05329998877",
            "secret_note": "customer@example.com",
            "not": "Kontrol edildi",
        }))
        self.assertEqual(json.loads(payload), {
            "plaka": "34ABC123",
            "telefon": "***",
            "not": "Kontrol edildi",
        })

        form_payload = self.application._ent_maskele(
            "plaka=34ABC123&address_line=Ev%20adresi"
            "&email=customer%40example.com&km=120000"
        )
        self.assertEqual(parse_qs(form_payload), {
            "plaka": ["34ABC123"],
            "email": ["***"],
            "km": ["120000"],
        })

    def test_rejected_integration_payload_keeps_document_fields_safely(self):
        import json
        from urllib.parse import parse_qs, quote

        payload = json.loads(self.application._ent_maskele(json.dumps({
            "plaka": "34ABC123", "ziyaret_no": "Z1", "belge_turu": "fatura", "belge_durumu": "aktif", "belge_tarihi": "2026-12-10",
            "belge_surumu": 2, "belge_temizle": True, "authorization": "Bearer SIRRI", "token": "SIRRI",
            "kalemler": [{"aciklama": "Yag", "tutar": 10, "telefon": "0532", "ic": {"x": "SIRRI"}}, "SIRRI"],
        })))
        self.assertEqual(payload["kalemler"], [{"aciklama": "Yag", "tutar": 10}])
        self.assertEqual((payload["ziyaret_no"], payload["belge_surumu"], payload["belge_temizle"]), ("Z1", 2, True))
        self.assertNotIn("SIRRI", json.dumps(payload))
        form = self.application._ent_maskele("plaka=34ABC123&ziyaret_no=Z1&belge_surumu=2&api_key=SIRRI&kalemler=" + quote(json.dumps([{"aciklama": "Yag", "token": "SIRRI"}])))
        q = parse_qs(form)
        self.assertEqual((q["ziyaret_no"], q["belge_surumu"]), (["Z1"], ["2"]))
        self.assertEqual(json.loads(q["kalemler"][0]), [{"aciklama": "Yag"}]); self.assertNotIn("SIRRI", form)
        self.assertIn("içerik güvenlik için kaydedilmedi", self.application._ent_maskele("[" * 100000))          # çok derin JSON çökertmez

    def test_statistics_cover_daily_orders_and_maintenance(self):
        now = datetime(2026, 11, 7, 12, 0, 0)
        with closing(sqlite3.connect(self.db_path)) as connection:
            customer_id = connection.execute(
                "INSERT INTO musteriler(ad_soyad) VALUES(?)",
                ("TEST MÜŞTERİ",),
            ).lastrowid
            vehicle_id = connection.execute(
                "INSERT INTO araclar(musteri_id,plaka) VALUES(?,?)",
                (customer_id, "34ABC123"),
            ).lastrowid
            connection.execute(
                "INSERT INTO is_emirleri(arac_id,tarih,gelis_at,giris_km,"
                "gelis_nedeni,durum,yapilan_islem) VALUES(?,?,?,?,?,?,?)",
                (
                    vehicle_id,
                    "2026-01-01",
                    "2026-01-01 09:00:00",
                    90000,
                    "Periyodik bakım",
                    "Tamamlandı",
                    "Yağ değişimi",
                ),
            )
            connection.commit()

        with self.application.app.app_context():
            db = self.application.get_db()
            result = type(self).istatistik_verileri(
                db,
                now,
                3,
                182,
                30,
                self.application.BAKIM_ANAHTAR,
                self.application.fold,
                "7",
            )
        self.assertEqual(result["toplam"], [1, 1, 1])
        self.assertEqual(result["d_gelen"], 0)
        self.assertEqual(result["d_tamam"], 0)
        self.assertEqual(len(result["bakim"]), 1)
        self.assertEqual(result["bakim"][0]["id"], vehicle_id)

    def test_sqlite_backup_can_restore_valid_data(self):
        with closing(sqlite3.connect(self.db_path)) as live:
            customer_id = live.execute(
                "INSERT INTO musteriler(ad_soyad) VALUES(?)",
                ("YEDEK TESTİ",),
            ).lastrowid
            live.commit()

        backup_path = os.path.join(self.backup_dir, "servis_test.db")
        with closing(sqlite3.connect(self.db_path)) as source, closing(
            sqlite3.connect(backup_path)
        ) as backup:
            source.backup(backup)

        with closing(sqlite3.connect(self.db_path)) as live:
            live.execute("DELETE FROM musteriler WHERE id=?", (customer_id,))
            live.commit()
        with closing(sqlite3.connect(backup_path)) as backup, closing(
            sqlite3.connect(self.db_path)
        ) as live:
            backup.backup(live)
            self.assertEqual(live.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(
                live.execute(
                    "SELECT ad_soyad FROM musteriler WHERE id=?",
                    (customer_id,),
                ).fetchone()[0],
                "YEDEK TESTİ",
            )

    def test_backup_script_creates_restorable_snapshot(self):
        with closing(sqlite3.connect(self.application.DB_PATH)) as live:
            live.execute(
                "INSERT INTO musteriler(ad_soyad) VALUES(?)",
                ("YEDEK BETİĞİ TESTİ",),
            )
            live.commit()

        environment = os.environ.copy()
        environment.pop("USB_YEDEK_YOLU", None)
        result = subprocess.run(
            [sys.executable, str(self.package_dir / "scripts" / "yedek.py")],
            cwd=self.package_dir,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("Yedek alındı:", result.stdout)
        backup_files = list(
            (self.package_dir / "data" / "yedekler").glob("servis_20*.db")
        )
        self.assertEqual(len(backup_files), 1)
        with closing(sqlite3.connect(backup_files[0])) as backup:
            self.assertEqual(
                backup.execute("PRAGMA integrity_check").fetchone()[0],
                "ok",
            )
            self.assertEqual(
                backup.execute(
                    "SELECT ad_soyad FROM musteriler WHERE ad_soyad=?",
                    ("YEDEK BETİĞİ TESTİ",),
                ).fetchone()[0],
                "YEDEK BETİĞİ TESTİ",
            )

    def test_only_stick_with_matching_label_is_used_for_usb_backup(self):
        import json
        import types
        betikler = str(self.package_dir / "scripts")
        sys.path.insert(0, betikler)
        self.addCleanup(sys.path.remove, betikler)
        import yedek
        foto = tempfile.mkdtemp(prefix="foto-"); dogru = tempfile.mkdtemp(prefix="servisyedek-")
        self.addCleanup(shutil.rmtree, foto, ignore_errors=True)
        self.addCleanup(shutil.rmtree, dogru, ignore_errors=True)

        def sahte(durum):
            def calistir(*a, **k):
                return types.SimpleNamespace(returncode=0, stdout=json.dumps({"blockdevices": durum}), stderr="")
            return calistir

        orijinal = yedek.subprocess.run
        self.addCleanup(setattr, yedek.subprocess, "run", orijinal)
        os.environ.pop("USB_YEDEK_YOLU", None)
        # Başka etiketli bellek tek başına: ASLA seçilmez
        yedek.subprocess.run = sahte([{"name": "/dev/sdb1", "label": "FOTOGRAFLAR", "fstype": "vfat", "mountpoint": foto}])
        self.assertIsNone(yedek.usb_bul())
        # Etiket büyük/küçük harf ve boşluktan bağımsız eşleşir; yanındaki diğer bellek yok sayılır
        yedek.subprocess.run = sahte([
            {"name": "/dev/sdb", "label": None, "fstype": None, "mountpoint": None,
             "children": [{"name": "/dev/sdb1", "label": "Servis Yedek", "fstype": "ext4", "mountpoint": dogru}]},
            {"name": "/dev/sdc1", "label": "FOTOGRAFLAR", "fstype": "vfat", "mountpoint": foto}])
        self.assertEqual(yedek.usb_bul(), dogru)
        # Etiketli bellek takılı ama bağlı değil: (aygıt, None)
        yedek.subprocess.run = sahte([{"name": "/dev/sdd1", "label": "servisyedek", "fstype": "ext4", "mountpoint": None}])
        self.assertEqual(yedek.linux_usb(), ("/dev/sdd1", None))
        self.assertIsNone(yedek.usb_bul())

    def test_service_template_starts_through_calistir(self):
        # Açılış yedeği ve bağlantı izleyici yalnız calistir.py'de başlar; vekil başlıkları da orada korunur.
        sablon = (APP_ROOT / "install" / "servis-defteri.service.example").read_text(encoding="utf-8")
        self.assertIn("ExecStart=DIZIN/venv/bin/python DIZIN/scripts/calistir.py", sablon)
        calistir = (APP_ROOT / "scripts" / "calistir.py").read_text(encoding="utf-8")
        self.assertIn("clear_untrusted_proxy_headers=False", calistir)
        self.assertIn("baglanti_izle.baslat(", calistir)

    def test_database_migrations_are_idempotent(self):
        self.application.init_db(
            self.db_path,
            self.backup_dir,
            self.application.COP_GUN,
            self.application.now,
            self.application.tr_upper,
            self.application.temiz_plaka,
        )
        self.application.init_db(
            self.db_path,
            self.backup_dir,
            self.application.COP_GUN,
            self.application.now,
            self.application.tr_upper,
            self.application.temiz_plaka,
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 3)
            indexes = {
                row[1] for row in connection.execute("PRAGMA index_list('is_emirleri')")
            }
        self.assertIn("ix_is_arac", indexes)
        self.assertIn("ix_is_gelis", indexes)


if __name__ == "__main__":
    unittest.main()
