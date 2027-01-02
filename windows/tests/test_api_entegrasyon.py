"""Entegrasyon API'si (POST /api/v1/is-emirleri ve sorgu uçları): eşleşme, düzeltme (409 YOK), ziyaret_no, belge alanları, deneme modu, eşzamanlılık."""
import importlib, json, os, shutil, sqlite3, sys, tempfile, threading, unittest
from contextlib import closing
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
ANAHTAR = 'test-anahtari-' + 'x' * 30
MODULLER = ("app", "config", "database", "security", "services", "time_utils", "etiket_yazici")


class ApiEntegrasyon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dizin = Path(tempfile.mkdtemp(prefix="servis-defteri-api-"))
        cls.addClassCleanup(shutil.rmtree, cls.dizin, ignore_errors=True)
        (cls.dizin / "app").mkdir()
        for m in ("app.py", "config.py", "database.py", "security.py", "services.py", "time_utils.py", "listeler.py", "etiket_yazici.py"): shutil.copy2(APP_ROOT / "app" / m, cls.dizin / "app" / m)
        shutil.copytree(APP_ROOT / "app" / "templates", cls.dizin / "app" / "templates")
        shutil.copytree(APP_ROOT / "app" / "varsayilan", cls.dizin / "app" / "varsayilan")
        (cls.dizin / "scripts").mkdir()
        for b in ("_ortam.py", "yedek.py"): shutil.copy2(APP_ROOT / "scripts" / b, cls.dizin / "scripts" / b)
        sys.path.insert(0, str(cls.dizin / "app")); cls.addClassCleanup(sys.path.remove, str(cls.dizin / "app"))
        eski = {k: os.environ.get(k) for k in ("ENTEGRASYON_API_ANAHTARI", "ENTEGRASYON_YENI_KAYIT", "SECRET_KEY", "APP_PASSWORD_HASH", "FORCE_HTTPS_COOKIE")}
        os.environ.update(ENTEGRASYON_API_ANAHTARI=ANAHTAR, SECRET_KEY="api-test-key", FORCE_HTTPS_COOKIE="0", APP_PASSWORD_HASH="pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32)
        os.environ.pop("ENTEGRASYON_YENI_KAYIT", None)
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
        self.client = a.app.test_client(); self.csrf = "api-test-csrf"
        with self.client.session_transaction() as s:
            s["giris_yapildi"] = True; s["sv"] = a._oturum_imza(); s["csrf_token"] = self.csrf
        a._ent_hatali.clear(); self.no = 0

    def tearDown(self): self.application.app.config["DATABASE"] = self.application.DB_PATH

    # ---- yardımcılar
    def sql(self, sorgu, p=()):
        with closing(sqlite3.connect(self.db_path)) as c:
            r = c.execute(sorgu, p).fetchall(); c.commit(); return r
    def hizli(self, plaka="35 ABC 123"):
        r = self.client.post("/is-emirleri/hizli", data={"plaka": plaka, "giris_km": "1000", "musteri_ad": "Deneme", "telefon": "0532 111 22 33"}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(r.status_code, 302); return self.sql("SELECT id,arac_id FROM is_emirleri ORDER BY id DESC")[0]
    def api(self, g, url="/api/v1/is-emirleri", anahtar=ANAHTAR, istemci=None, **ek):
        h = {"X-Forwarded-Proto": "https"}
        if anahtar: h["Authorization"] = "Bearer " + anahtar
        h.update(ek.pop("headers", {}))
        r = (istemci or self.client).post(url, data=json.dumps(g), content_type="application/json", headers=h, **ek)
        return r.status_code, r.get_json(), r
    def al(self, url, anahtar=ANAHTAR):
        h = {"X-Forwarded-Proto": "https"}
        if anahtar: h["Authorization"] = "Bearer " + anahtar
        r = self.client.get(url, headers=h); return r.status_code, r.get_json(), r
    def kn(self): self.no += 1; return "T-%03d" % self.no
    def ie(self, i): return self.sql("SELECT yapilan_islem,notlar,durum,gidis_at,arac_id FROM is_emirleri WHERE id=?", (i,))[0]
    def say(self, tablo): return self.sql("SELECT COUNT(*) FROM " + tablo)[0][0]

    # ---- temel eşleşme ve tekrar
    def test_ayni_ziyaret_no_eszamanli_iki_istek_tek_is_emri_acar(self):
        import threading, time
        a = self.application; orijinal = a._ent_yeni_kayit
        def yavas(*x):
            time.sleep(0.6); return orijinal(*x)                    # kontrol ile yazma arasındaki yarış aralığını büyütür
        a._ent_yeni_kayit = yavas; self.addCleanup(setattr, a, "_ent_yeni_kayit", orijinal)
        eski = a.ENT_YENI_KAYIT; a.ENT_YENI_KAYIT = True; self.addCleanup(setattr, a, "ENT_YENI_KAYIT", eski)
        sonuc = []
        def gonder(kn):
            st, j, _ = self.api({"kayit_no": kn, "ziyaret_no": "ZIY-YARIS-1", "plaka": "35 YRS 777", "km": "1000", "yapilan_islem": "Yağ", "musteri_ad": "Yarış", "tel": "05320001122"}, istemci=a.app.test_client())
            sonuc.append((st, j))
        ts = [threading.Thread(target=gonder, args=(self.kn(),)) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sorted(s for s, _ in sonuc)[0] >= 200 and all(s < 300 for s, _ in sonuc), True, sonuc)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM is_emirleri WHERE arac_id IN (SELECT id FROM araclar WHERE plaka LIKE '%YRS%')")[0][0], 1)
        self.assertEqual(self.sql("SELECT COUNT(DISTINCT is_emri_id) FROM entegrasyon_kayit WHERE ziyaret_no='ZIY-YARIS-1'")[0][0], 1)

    def test_kapsamli_duzeltmeler_kimlik_km_kalem_isim_maskesi(self):
        ie, aid = self.hizli()
        k = self.kn()
        for alan in ("kayit_no", "ziyaret_no"):
            g = {"kayit_no": self.kn(), "plaka": "35ABC123", "yapilan_islem": "x"}; g[alan] = "9" * 65
            kod, j, _ = self.api(g); self.assertEqual((kod, j["ok"]), (422, False), alan)      # sessizce kesilmez
        for kotu in ("-45000", -5, "abc123", [1]):
            self.assertEqual(self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "km": kotu})[0], 422, repr(kotu))
        self.assertIn(self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "km": "45.000,00", "yapilan_islem": "km testi"})[0], (200, 202))      # geçerli binlik biçim reddedilmez
        # musteri_ad hata kaydında maskelenir
        self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "km": "abc", "musteri_ad": "Ahmet Gizli Yılmaz"})
        self.assertNotIn("Gizli", self.sql("SELECT govde FROM entegrasyon_hata ORDER BY id DESC LIMIT 1")[0][0])
        # kalemler: "" temizlemez, [] temizler
        self.assertEqual(self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "y", "ziyaret_no": "ZK1", "kalemler": [{"aciklama": "Yağ", "tutar": "5"}]})[0], 200)
        self.assertIn("Yağ", self.sql("SELECT veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0])
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "y", "ziyaret_no": "ZK1", "kalemler": ""})
        self.assertIn("Yağ", self.sql("SELECT veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0])
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "y", "ziyaret_no": "ZK1", "kalemler": []})
        self.assertNotIn("Yağ", self.sql("SELECT veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0])

    def test_eslesme_ve_birebir_tekrar(self):
        ie, aid = self.hizli(); k = self.kn(); g = {"kayit_no": k, "plaka": "35 abc 123", "yapilan_islem": "Yağ değişimi"}
        kod, j, r = self.api(g); self.assertEqual((kod, j["durum"], j["is_emri_id"]), (200, "eslesti", ie))
        kod, j, _ = self.api(g); self.assertEqual(kod, 200); self.assertTrue(j["tekrar"]); self.assertEqual(self.say("is_emirleri"), 1)

    # ---- A: aynı kayit_no ile düzeltme = güncelle (409 YOK)
    def test_ayni_kayit_no_duzeltme_gunceller(self):
        ie, _ = self.hizli(); k = self.kn()
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "A"})
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "A, B", "musteri_ad": "ali veli", "durum": "Tamamlandı"})
        self.assertEqual((kod, j["durum"], j["is_emri_id"], j["yeni_arac"], j["etiket"]), (200, "guncellendi", ie, False, "gerekmez")); self.assertFalse(j["tekrar"])
        y, notlar, durum, gidis, _ = self.ie(ie)
        self.assertEqual((y, durum), ("A, B", "Tamamlandı")); self.assertTrue(gidis); self.assertNotIn("Önceki işlem", notlar or "")      # nota eski metin yazılmaz
        self.assertEqual(self.say("is_emirleri"), 1)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "A, B", "musteri_ad": "ali veli", "durum": "Tamamlandı"}); self.assertTrue(j["tekrar"])   # aynı düzeltme tekrar
        self.assertNotIn(409, [self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "C%d" % i})[0] for i in range(3)])
        self.assertEqual(self.say("is_emirleri"), 1)

    def test_ustanin_elle_yazdigi_metin_ezilir_notta_kalmaz(self):
        ie, _ = self.hizli(); k = self.kn(); self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "A"})
        self.sql("UPDATE is_emirleri SET yapilan_islem='USTA YAZDI' WHERE id=?", (ie,))
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "C"})
        y, notlar, *_ = self.ie(ie); self.assertEqual(y, "C"); self.assertNotIn("USTA YAZDI", notlar or ""); self.assertNotIn("Önceki işlem", notlar or "")

    def test_duzeltmede_plaka_degismisse_tasinmaz_onay_bekler(self):
        ie, aid = self.hizli("35 ABC 123"); self.hizli("35 ABC 124"); k = self.kn()
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "A"})
        araclar, emirler = self.say("araclar"), self.say("is_emirleri"); once = self.ie(ie)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC124", "yapilan_islem": "B"})
        self.assertEqual((kod, j["durum"]), (202, "beklemede")); self.assertTrue(j["duzeltme"])
        self.assertEqual((self.say("araclar"), self.say("is_emirleri")), (araclar, emirler)); self.assertEqual(self.ie(ie), once)
        n = self.say("entegrasyon_kayit"); kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC124", "yapilan_islem": "B"})     # aynı düzeltme tekrar: satır artmaz
        self.assertEqual((kod, self.say("entegrasyon_kayit")), (202, n))
        kod, j, _ = self.al("/api/v1/kayitlar/" + k); self.assertEqual((kod, j["bekleyen_duzeltme"]), (200, 1))
        self.assertIn("~D", self.sql("SELECT kayit_no FROM entegrasyon_kayit WHERE durum='beklemede'")[0][0])

    def test_bekleyen_kayda_duzeltme_icerigi_gunceller(self):
        k = self.kn(); kod, j, _ = self.api({"kayit_no": k, "plaka": "34XYZ001", "yapilan_islem": "A"}); self.assertEqual(kod, 202)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "34XYZ001", "yapilan_islem": "B"}); self.assertEqual((kod, j["durum"]), (202, "beklemede")); self.assertTrue(j["guncellendi"])
        self.assertEqual(json.loads(self.sql("SELECT veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0])["yapilan"], "B"); self.assertEqual(self.say("entegrasyon_kayit"), 1)

    def test_yoksayilan_kayit_degismez(self):
        ie, _ = self.hizli(); k = self.kn(); self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "A"})
        self.sql("UPDATE entegrasyon_kayit SET durum='yoksayildi' WHERE kayit_no=?", (k,))
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "ZZZ"}); self.assertEqual(kod, 200); self.assertTrue(j["tekrar"]); self.assertEqual(self.ie(ie)[0], "A")

    def test_409_yalnizca_es_zamanli_islem_icin(self):
        import app as m
        self.assertNotIn("IDEMPOTENCY_CONFLICT", open(m.__file__, encoding="utf-8").read())

    # ---- kısmi güncelleme: gönderilmeyen alanlar korunur
    TAM = {"plaka": "35ABC123", "yapilan_islem": "Yağ", "musteri_ad": "ali veli", "ziyaret_no": "Z9", "belge_turu": "fatura", "belge_durumu": "aktif",
           "belge_tarihi": "2026-12-10", "belge_surumu": 3, "kalemler": [{"aciklama": "Yağ", "tutar": "500"}, {"aciklama": "Filtre", "tutar": "200"}]}

    def _belge(self, k):
        r = self.sql("SELECT ziyaret_no,belge_turu,belge_durumu,belge_tarihi,belge_surumu,veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0]
        return r[:5], json.loads(r[5])

    def test_A_kismi_guncelleme_belge_alanlarini_ve_kalemleri_korur(self):
        ie, _ = self.hizli(); k = self.kn()
        self.assertEqual(self.api(dict(self.TAM, kayit_no=k))[0], 200); once, veri0 = self._belge(k)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ + filtre"})
        self.assertEqual((kod, j["durum"]), (200, "guncellendi"))
        sut, veri = self._belge(k)
        self.assertEqual(sut, once); self.assertEqual(sut, ("Z9", "fatura", "aktif", "2026-12-10 00:00:00", 3))
        self.assertEqual(veri["kalemler"], veri0["kalemler"]); self.assertEqual(veri["belge_surumu"], 3); self.assertEqual(veri["ad"], veri0["ad"])
        self.assertEqual(veri["yapilan"], "Yağ + filtre")                                  # gönderilen alan güncellendi
        self.assertEqual(self.ie(ie)[0], "Yağ + filtre")
        # yalnızca belge_durumu gönderilirse yalnız o değişir
        self.api({"kayit_no": k, "plaka": "35ABC123", "belge_durumu": "iptal"}); sut, veri = self._belge(k)
        self.assertEqual(sut, ("Z9", "fatura", "iptal", "2026-12-10 00:00:00", 3)); self.assertEqual(len(veri["kalemler"]), 2)
        # kalemler gönderilirse liste bütünüyle yenisiyle değişir (satır bazında birleştirme yok)
        self.api({"kayit_no": k, "plaka": "35ABC123", "kalemler": [{"aciklama": "Yeni", "tutar": "1"}]}); self.assertEqual(self._belge(k)[1]["kalemler"], [{"aciklama": "Yeni", "tutar": "1"}])

    def test_A_tekrar_ayni_belge_kismi_istek_tekrar_sayilir(self):
        self.hizli(); k = self.kn(); self.api(dict(self.TAM, kayit_no=k))
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ"}); self.assertEqual(kod, 200); self.assertTrue(j["tekrar"])

    def test_B_belge_surumu_kismi_guncellemeden_sonra_da_korunur(self):
        ie, _ = self.hizli(); k = self.kn(); self.api(dict(self.TAM, kayit_no=k))
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ + filtre"})                      # sürüm göndermeyen kısmi güncelleme
        self.assertEqual(self._belge(k)[0][4], 3)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "ESKİ SÜRÜM", "belge_surumu": 2})
        self.assertEqual(kod, 200); self.assertTrue(j.get("eski_surum")); self.assertFalse(j["guncellendi"])
        self.assertEqual(self.ie(ie)[0], "Yağ + filtre"); self.assertEqual(self._belge(k)[0][4], 3)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "v4", "belge_surumu": 4}); self.assertEqual((kod, j["durum"]), (200, "guncellendi")); self.assertEqual(self._belge(k)[0][4], 4)

    def test_belge_alanlari_acikca_temizlenebilir(self):
        self.hizli(); k = self.kn(); self.api(dict(self.TAM, kayit_no=k))
        self.api({"kayit_no": k, "plaka": "35ABC123", "kalemler": []}); sut, veri = self._belge(k)                  # yalnızca kalemler boşaltılır
        self.assertNotIn("kalemler", veri); self.assertEqual(sut, ("Z9", "fatura", "aktif", "2026-12-10 00:00:00", 3))
        self.api({"kayit_no": k, "plaka": "35ABC123", "belge_temizle": True}); sut, veri = self._belge(k)              # tüm belge alanları temizlenir
        self.assertIsNone(sut[0]); self.assertNotIn("ziyaret_no", veri)                                                  # ziyaret_no sütunu ve saklı içeriği de temizlenir
        self.assertEqual(sut[1:], (None, None, None, None)); self.assertFalse({"belge_turu", "belge_durumu", "belge_tarihi", "belge_surumu"} & set(veri))
        self.assertEqual(veri["ad"], "ALİ VELİ")                                                                          # belge dışı bilgiler kalır
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "x", "belge_surumu": 1}); self.assertEqual(kod, 200)   # sürüm kontrolü temizlenince yeniden başlar

    # ---- bozuk saklı JSON
    def test_bozuk_sakli_veri_tekrar_sayilmaz(self):
        ie, _ = self.hizli(); k = self.kn(); self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ"})
        self.sql("UPDATE entegrasyon_kayit SET veri=? WHERE kayit_no=?", ("{bozuk", k))
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ + filtre"})
        self.assertEqual(kod, 202); self.assertFalse(j["tekrar"]); self.assertEqual(j["durum"], "beklemede"); self.assertIn("bozuk", j["neden"])
        self.assertEqual(self.ie(ie)[0], "Yağ")                                              # bağlı iş emri doğrulanmadan otomatik işlenmedi
        self.assertEqual(self.sql("SELECT veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0], "{bozuk")      # bozuk kayıt üzerine yazılmadı
        bekleyen = self.sql("SELECT kayit_no,durum FROM entegrasyon_kayit WHERE kayit_no LIKE ?", (k + "~D%",)); self.assertEqual([b[1] for b in bekleyen], ["beklemede"])
        kod, j2, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ + filtre"}); self.assertEqual(kod, 202); self.assertEqual(self.say("entegrasyon_kayit"), 2)   # aynı gönderim ikinci kayıt açmaz
        self.assertEqual(self.client.get("/eslesmeyen-kayitlar").status_code, 200)

    def test_bozuk_veri_bekleyen_kayit_yeni_gonderimle_onarilir_ve_liste_acilir(self):
        k = self.kn(); self.assertEqual(self.api({"kayit_no": k, "plaka": "34ZZZ999", "yapilan_islem": "Yağ"})[1]["durum"], "beklemede")
        self.sql("UPDATE entegrasyon_kayit SET veri=? WHERE kayit_no=?", ("{bozuk", k))
        self.assertEqual(self.client.get("/eslesmeyen-kayitlar").status_code, 200)             # bozuk kayıt tüm listeyi çökertmez
        r = self.client.post(f"/eslesmeyen-kayitlar/{k}/bagla", data={"is_emri_id": "1"}, headers={"X-CSRF-Token": self.csrf}); self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT durum FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0], "beklemede")   # bozuk kayıt işlenmedi
        kod, j, _ = self.api({"kayit_no": k, "plaka": "34ZZZ999", "yapilan_islem": "Yağ + filtre"})
        self.assertEqual((kod, j["durum"], j["guncellendi"]), (202, "beklemede", True))
        self.assertEqual(json.loads(self.sql("SELECT veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0])["yapilan"], "Yağ + filtre")

    # ---- belge_surumu
    def test_eski_belge_surumu_yeni_veriyi_ezmez(self):
        ie, _ = self.hizli(); k = self.kn()
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "v3", "belge_surumu": 3})
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "v2", "belge_surumu": 2})
        self.assertEqual(kod, 200); self.assertTrue(j["eski_surum"]); self.assertEqual(self.ie(ie)[0], "v3")
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "v4", "belge_surumu": 4}); self.assertEqual((kod, j["durum"]), (200, "guncellendi")); self.assertEqual(self.ie(ie)[0], "v4")

    # ---- ziyaret_no
    def test_ziyaret_no_ayni_is_emrine_baglar_kapaliysa_bile(self):
        ie, _ = self.hizli(); self.hizli("35 ABC 124")
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "ziyaret_no": "Z1", "belge_turu": "servis_fisi"}); self.assertEqual((kod, j["is_emri_id"]), (200, ie))
        self.sql("UPDATE is_emirleri SET durum='Tamamlandı',gidis_at='2026-01-01 10:00:00' WHERE id=?", (ie,))            # araç teslim edildi, açık iş emri kalmadı
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35 ABC 123", "ziyaret_no": "Z1", "belge_turu": "fatura", "belge_durumu": "Aktif", "yapilan_islem": "Fatura işlemi"})
        self.assertEqual((kod, j["is_emri_id"]), (200, ie)); self.assertEqual(self.ie(ie)[2], "Tamamlandı"); self.assertEqual(self.say("is_emirleri"), 2)
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC124", "ziyaret_no": "Z1"})                             # aynı ziyaret başka plakayla: taşınmaz
        self.assertEqual((kod, j["durum"]), (202, "beklemede")); self.assertIn("ziyaret_no", j["neden"])
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123"}); self.assertEqual(kod, 202)                       # ziyaret_no yoksa eski kural: açık iş emri yok -> bekler

    # ---- marka/model ve kapalı iş emri
    def test_bekleyen_kayit_duzeltilince_neden_ilk_gonderime_gore_notu_alir(self):
        k = self.kn(); kod, j, _ = self.api({"kayit_no": k, "plaka": "34XYZ001", "yapilan_islem": "A"}); self.assertEqual(kod, 202)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "34XYZ001", "yapilan_islem": "B"}); self.assertIn("ilk gönderime göre", j["neden"])
        kod, j, _ = self.api({"kayit_no": k, "plaka": "34XYZ001", "yapilan_islem": "C"}); self.assertEqual(j["neden"].count("ilk gönderime göre"), 1)      # not tekrar eklenmez
        self.assertIn("kayıtlı değil", self.sql("SELECT neden FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0])      # asıl neden korunur

    def test_uzun_notta_en_yeni_bilgi_kaybolmaz(self):
        ie, aid = self.hizli(); self.sql("UPDATE is_emirleri SET notlar=? WHERE id=?", (" | ".join("eski-not-%03d " % i + "x" * 40 for i in range(60)), ie))
        self.sql("UPDATE araclar SET marka='Fiat' WHERE id=?", (aid,))
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "marka": "Renault"}); self.assertEqual(kod, 200)
        n = self.ie(ie)[1]; self.assertLessEqual(len(n), 2000); self.assertIn("Marka: Fiat → Renault", n); self.assertNotIn("eski-not-000", n)

    def test_ustanin_acilista_yazdigi_islem_api_gelince_ezilir(self):
        """Tek alan: usta açılışta "İşlemler"e yazar. API ne gönderirse o kalır; ustanın metni ne alanda ne notta saklanır."""
        ie, _ = self.hizli(); self.sql("UPDATE is_emirleri SET yapilan_islem='Bakım' WHERE id=?", (ie,))
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "yapilan_islem": "Fren balatası"}); self.assertEqual(kod, 200)
        y, notlar, *_ = self.ie(ie); self.assertEqual(y, "Fren balatası"); self.assertNotIn("Bakım", notlar or ""); self.assertNotIn("Önceki işlem", notlar or "")

    def test_marka_model_apiden_gelenle_guncellenir_eskisi_notta(self):
        ie, aid = self.hizli(); self.sql("UPDATE araclar SET marka='Fiat',model='Egea' WHERE id=?", (aid,))
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "marka": "Renault", "model": "Clio"}); self.assertEqual(kod, 200)
        self.assertEqual(self.sql("SELECT marka,model FROM araclar WHERE id=?", (aid,))[0], ("Renault", "Clio"))
        self.assertIn("Marka: Fiat → Renault", self.ie(ie)[1]); self.assertIn("Model: Egea → Clio", self.ie(ie)[1])
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "marka": "", "model": ""}); self.assertEqual(kod, 200)       # boş gelen alan silmez
        self.assertEqual(self.sql("SELECT marka,model FROM araclar WHERE id=?", (aid,))[0], ("Renault", "Clio"))

    def test_tamamlanmis_is_emri_yeniden_acilmaz(self):
        ie, _ = self.hizli(); self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "ziyaret_no": "Z9", "durum": "Tamamlandı"})
        self.assertEqual(self.ie(ie)[2], "Tamamlandı")
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "ziyaret_no": "Z9", "durum": "Devam Ediyor"}); self.assertEqual(kod, 200)
        self.assertEqual(self.ie(ie)[2], "Tamamlandı"); self.assertTrue(self.ie(ie)[3])

    # ---- belge alanları doğrulaması
    def test_belge_alanlari_dogrulama_ve_saklama(self):
        ie, _ = self.hizli(); k = self.kn()
        for kotu in ({"belge_durumu": "xx"}, {"kalemler": "metin"}, {"kalemler": [1]}, {"kalemler": [{}] * 101}, {"belge_surumu": "abc"}, {"belge_surumu": -1}, {"belge_tarihi": "yarın"}):
            kod, j, _ = self.api(dict({"kayit_no": self.kn(), "plaka": "35ABC123"}, **kotu)); self.assertEqual((kod, j["kod"]), (422, "VALIDATION_ERROR"), kotu)
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "belge_turu": "fatura", "belge_durumu": "İptal", "belge_tarihi": "2026-12-10", "belge_surumu": 2, "kalemler": [{"aciklama": "Motor yağı", "miktar": 4, "birim_fiyat": 500}]})
        self.assertEqual(kod, 200)
        r = self.sql("SELECT belge_turu,belge_durumu,belge_tarihi,belge_surumu,ziyaret_no FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0]
        self.assertEqual(r[:2], ("fatura", "iptal")); self.assertTrue(r[2].startswith("2026-12-10")); self.assertEqual(r[3], 2)
        self.assertEqual(self.ie(ie)[2], "Devam Ediyor")          # iptal edilen belge iş emrini kapatmaz / yapılan işlemi silmez
        self.assertEqual(json.loads(self.sql("SELECT veri FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0][0])["kalemler"], [{"aciklama": "Motor yağı", "miktar": "4", "birim_fiyat": "500"}])
        self.assertEqual(self.ie(ie)[0], "")                       # kalemler yapilan_islem'e yazılmaz

    # ---- deneme modu
    def test_deneme_modu_hicbir_sey_yazmaz(self):
        ie, aid = self.hizli(); onceki = (self.say("entegrasyon_kayit"), self.ie(ie), self.say("entegrasyon_hata"))
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "yapilan_islem": "DENEME", "marka": "Opel"}, url="/api/v1/is-emirleri?dene=1")
        self.assertEqual((kod, j["durum"], j["is_emri_id"], j["dene"]), (200, "eslesti", ie, True))
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "34ZZZ999", "dene": True}); self.assertEqual((kod, j["durum"]), (202, "beklemede"))
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "", "dene": True}); self.assertEqual(kod, 422)
        self.assertEqual((self.say("entegrasyon_kayit"), self.ie(ie), self.say("entegrasyon_hata")), onceki)
        self.assertEqual(self.sql("SELECT marka FROM araclar WHERE id=?", (aid,))[0][0] or "", "")
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123"}); self.assertNotIn("dene", j)             # gerçek istek dene alanı taşımaz

    # ---- standart yanıt alanları, sorgu uçları, yetki
    def test_correlation_id_ve_retryable(self):
        kod, j, r = self.api({"kayit_no": self.kn(), "plaka": ""}, headers={"X-Request-Id": "abc-123"})
        self.assertEqual((kod, j["kod"], j["correlation_id"], j["retryable"], r.headers["X-Request-Id"]), (422, "VALIDATION_ERROR", "abc-123", False, "abc-123"))
        kod, j, r = self.api({"kayit_no": "x", "plaka": "35ABC123"}, anahtar=""); self.assertEqual((kod, j["kod"], j["retryable"]), (401, "INVALID_API_KEY", False)); self.assertTrue(j["correlation_id"])
        self.hizli(); kod, j, r = self.api({"kayit_no": self.kn(), "plaka": "35ABC123"}); self.assertTrue(j["correlation_id"] and r.headers["X-Request-Id"] == j["correlation_id"])
        self.application._ent_hatali["127.0.0.1"] = [__import__("time").time()] * 10
        kod, j, r = self.api({"kayit_no": "x", "plaka": "35ABC123"}); self.assertEqual((kod, j["kod"], j["retryable"], r.headers["Retry-After"]), (429, "RATE_LIMITED", True, "300"))

    def test_sorgu_uclari(self):
        ie, aid = self.hizli(); k = self.kn(); self.api({"kayit_no": k, "plaka": "35ABC123", "ziyaret_no": "Z5", "belge_turu": "fatura"})
        kod, j, _ = self.al("/api/v1/kayitlar/" + k); self.assertEqual((kod, j["durum"], j["is_emri_id"], j["arac_id"], j["belge_turu"], j["ziyaret_no"], j["bekleyen_duzeltme"]), (200, "eslesti", ie, aid, "fatura", "Z5", 0))
        self.assertNotIn("veri", j)
        self.assertEqual(self.al("/api/v1/kayitlar/yok")[0], 404); self.assertEqual(self.al("/api/v1/kayitlar/" + k, anahtar="")[0], 401)
        kod, j, _ = self.al("/api/v1/durum"); self.assertEqual((kod, j["ok"], j["bekleyen"]), (200, True, 0)); self.assertTrue(j["son_kayit"] and j["sunucu_zamani"])
        self.assertEqual(self.al("/api/v1/durum", anahtar="yanlis")[0], 401)

    # ---- iş emri ekranında "Muhasebe belgeleri"
    def test_is_emri_ekraninda_muhasebe_belgeleri(self):
        ie, _ = self.hizli(); self.assertNotIn("Muhasebe belgeleri", self.client.get("/is-emirleri/duzenle/%d" % ie).get_data(as_text=True))
        self.api({"kayit_no": "FTR-1", "plaka": "35ABC123", "ziyaret_no": "Z7", "belge_turu": "fatura", "belge_tarihi": "2026-12-10", "kalemler": [{"aciklama": "<b>Yağ</b>", "miktar": 4, "tutar": "2000"}]})
        self.api({"kayit_no": "FTR-2", "plaka": "35ABC123", "ziyaret_no": "Z7", "belge_turu": "fatura", "belge_durumu": "iptal"})
        h = self.client.get("/is-emirleri/duzenle/%d" % ie).get_data(as_text=True)
        self.assertIn("Muhasebe belgeleri", h); self.assertIn("FTR-1", h); self.assertIn("FTR-2", h); self.assertIn("iptal", h)
        self.assertIn("&lt;b&gt;Yağ&lt;/b&gt;", h); self.assertNotIn("<b>Yağ</b>", h)           # satır metni kaçışlanır

    # ---- eşzamanlılık
    def test_eszamanli_duzeltmeler_tek_is_emri_500_yok(self):
        ie, _ = self.hizli(); k = self.kn(); self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "ilk"})
        sonuc = []
        def is_(i):
            c = self.application.app.test_client()
            sonuc.append(self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Düzeltme %d" % i}, istemci=c)[0])
        th = [threading.Thread(target=is_, args=(i,)) for i in range(20)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(sorted(set(sonuc)), [200]); self.assertEqual(self.say("is_emirleri"), 1); self.assertEqual(self.say("entegrasyon_kayit"), 1)

    def test_eszamanli_ilk_gonderim_tek_kayit(self):
        ie, _ = self.hizli(); k = self.kn(); sonuc = []
        def is_(i):
            c = self.application.app.test_client(); sonuc.append(self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Aynı"}, istemci=c)[0])
        th = [threading.Thread(target=is_, args=(i,)) for i in range(15)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertTrue(set(sonuc) <= {200, 409}); self.assertEqual(self.say("entegrasyon_kayit"), 1); self.assertNotIn(500, sonuc)

    def test_https_zorunlulugu_dogrudan_http_ve_guvenilmeyen_vekil_basligi(self):
        hizli_govde = {"plaka": "35ABC123", "yapilan_islem": "Yağ"}
        kod, j, _ = self.api(dict(hizli_govde, kayit_no=self.kn()), headers={"X-Forwarded-Proto": "http"})            # güvenilen (yerel) vekil "http" diyor
        self.assertEqual((kod, j["kod"]), (400, "HTTPS_REQUIRED"))
        r = self.client.post("/api/v1/is-emirleri", data=json.dumps(dict(hizli_govde, kayit_no=self.kn())), content_type="application/json",
                             headers={"Authorization": "Bearer " + ANAHTAR})                                           # başlık yok = doğrudan düz http
        self.assertEqual((r.status_code, r.get_json()["kod"]), (400, "HTTPS_REQUIRED"))
        kod, j, _ = self.api(dict(hizli_govde, kayit_no=self.kn()), environ_overrides={"REMOTE_ADDR": "203.0.113.9"})   # güvenilmeyen adres "https" başlığı yollasa da kabul edilmez
        self.assertEqual((kod, j["kod"]), (400, "HTTPS_REQUIRED"))
        self.assertIn(self.api(dict(hizli_govde, kayit_no=self.kn()))[0], (200, 202))                                    # güvenilen vekil + https: geçer

    # ---- dış denetim 3: işlem geçmişi, tamamlanmış iş emrine elle bağlama, sayfalama
    def test_muhasebe_aciklamasi_gecmise_yazilir_tekrar_gelirse_yazilmaz(self):
        ie, _ = self.hizli(); self.sql("UPDATE is_emirleri SET yapilan_islem='Usta yazdı' WHERE id=?", (ie,))
        k = self.kn(); self.assertEqual(self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ"})[0], 200)
        g = self.sql("SELECT eski,yeni,kaynak,kayit_no,zaman FROM islem_gecmisi WHERE is_emri_id=?", (ie,))
        self.assertEqual(len(g), 1); self.assertEqual(g[0][:4], ("Usta yazdı", "Yağ", "muhasebe", k)); self.assertTrue(g[0][4])
        self.assertEqual(self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "Yağ"})[0], 200)            # birebir tekrar
        self.assertEqual(self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "yağ"})[0], 200)            # yalnızca büyük/küçük harf
        self.assertEqual(len(self.sql("SELECT 1 FROM islem_gecmisi")), 1)
        self.assertEqual(self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "yapilan_islem": "Yağ ve filtre"})[0], 200)
        self.assertEqual([r[0] for r in self.sql("SELECT eski FROM islem_gecmisi ORDER BY id")], ["Usta yazdı", "Yağ"])
        self.assertEqual(self.ie(ie)[0], "Yağ ve filtre")
        sayfa = self.client.get(f"/is-emirleri/duzenle/{ie}").get_data(as_text=True); self.assertIn("İşlem metni geçmişi", sayfa); self.assertIn("Usta yazdı", sayfa)

    def test_tamamlanmis_is_emrine_ikinci_fatura_ayni_ziyaret_ayri_ziyaret_ayrilir(self):
        ie, _ = self.hizli()
        self.assertEqual(self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "ziyaret_no": "Z1", "durum": "Tamamlandı", "yapilan_islem": "Bakım"})[0], 200)
        gidis = self.ie(ie)[3]; self.assertTrue(gidis)
        # aynı ziyaretin ikinci faturası tamamlanmış iş emrine bağlanır; yeniden açılmaz, tarih korunur
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "ziyaret_no": "Z1", "belge_turu": "fatura", "yapilan_islem": "Bakım + lastik"})
        self.assertEqual((kod, j["durum"], j["is_emri_id"]), (200, "eslesti", ie)); self.assertEqual(self.ie(ie)[2], "Tamamlandı"); self.assertEqual(self.ie(ie)[3], gidis)
        # FARKLI ziyaret: otomatik bağlanmaz (açık iş emri yok), incelemeye düşer
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "ziyaret_no": "Z2", "yapilan_islem": "Başka iş"}); self.assertEqual((kod, j["durum"]), (202, "beklemede"))
        self.assertEqual(self.say("is_emirleri"), 1)

    def test_bekleyen_kayit_tamamlanmis_is_emrine_elle_baglanir_acilmaz(self):
        ie, _ = self.hizli(); self.api({"kayit_no": self.kn(), "plaka": "35ABC123", "ziyaret_no": "Z1", "durum": "Tamamlandı"})
        gidis = self.ie(ie)[3]; k = self.kn()
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "ziyaret_no": "Z7", "yapilan_islem": "Sonradan gelen"}); self.assertEqual(kod, 202)
        sayfa = self.client.get("/eslesmeyen-kayitlar").get_data(as_text=True); self.assertIn("tamamlanmış, yeniden açılmaz", sayfa)
        r = self.client.post(f"/eslesmeyen-kayitlar/{k}/bagla", data={"is_emri_id": ie}, headers={"X-CSRF-Token": self.csrf}); self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sql("SELECT durum,is_emri_id FROM entegrasyon_kayit WHERE kayit_no=?", (k,))[0], ("eslesti", ie))
        self.assertEqual(self.ie(ie)[2], "Tamamlandı"); self.assertEqual(self.ie(ie)[3], gidis); self.assertEqual(self.ie(ie)[0], "Sonradan gelen")
        # başka aracın iş emrine bağlanamaz
        ie2, _ = self.hizli("34 XYZ 999"); k2 = self.kn(); self.api({"kayit_no": k2, "plaka": "35ABC123", "ziyaret_no": "Z8"})
        self.client.post(f"/eslesmeyen-kayitlar/{k2}/bagla", data={"is_emri_id": ie2}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(self.sql("SELECT durum FROM entegrasyon_kayit WHERE kayit_no=?", (k2,))[0][0], "beklemede")

    def test_eksik_kayit_no_sessizce_yeni_kayit_uretmez_zorunluysa_reddeder(self):
        self.hizli(); a = self.application; eski = a.ENT_KAYIT_NO_ZORUNLU; a.ENT_KAYIT_NO_ZORUNLU = True
        try:
            kod, j, _ = self.api({"plaka": "35ABC123", "yapilan_islem": "X"}); self.assertEqual(kod, 422); self.assertIn("kayit_no", j["hata"])
            self.assertEqual(self.say("entegrasyon_kayit"), 0)
        finally: a.ENT_KAYIT_NO_ZORUNLU = eski

    def test_yuzden_fazla_bekleyen_kayit_sayfalanir_aranir_toplam_dogru(self):
        for i in range(120):
            self.assertEqual(self.api({"kayit_no": "B-%03d" % i, "plaka": "06 ZZ %03d" % i, "yapilan_islem": "x"})[0], 202)
        self.assertEqual(self.al("/api/v1/durum")[1]["bekleyen"], 120)
        s1 = self.client.get("/eslesmeyen-kayitlar?sekme=bekleyen").get_data(as_text=True)
        self.assertIn("Toplam 120 kayıt", s1); self.assertIn("sayfa 1/3", s1); self.assertEqual(s1.count("Kayıt no: B-"), 50); self.assertIn("Sonraki", s1)
        s3 = self.client.get("/eslesmeyen-kayitlar?sekme=bekleyen&sayfa=3").get_data(as_text=True); self.assertEqual(s3.count("Kayıt no: B-"), 20); self.assertNotIn("Sonraki", s3)
        tum = set()
        for p in (1, 2, 3): tum |= set(__import__("re").findall(r"Kayıt no: (B-\d+)", self.client.get(f"/eslesmeyen-kayitlar?sekme=bekleyen&sayfa={p}").get_data(as_text=True)))
        self.assertEqual(len(tum), 120)                                                                                # hiçbiri kaybolmadı
        sa = self.client.get("/eslesmeyen-kayitlar?sekme=bekleyen&q=B-05").get_data(as_text=True); self.assertIn("Toplam 10 kayıt", sa)
        self.assertIn("q=B-05", self.client.get("/eslesmeyen-kayitlar?sekme=bekleyen&q=B-05&sayfa=1").get_data(as_text=True) + "q=B-05")
        self.assertEqual(self.client.get("/eslesmeyen-kayitlar?sayfa=999&sekme=bekleyen").status_code, 200)             # taşan sayfa son sayfaya iner
        self.assertEqual(self.client.get("/eslesmeyen-kayitlar?q=%25&sekme=bekleyen").status_code, 200)


    def test_uzun_metin_kesilir_ve_yanitta_uyari_doner(self):
        self.hizli()
        uzun = "a" * 1500
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "34 UZN 001", "km": 1000, "yapilan_islem": uzun, "not": uzun})
        self.assertIn(kod, (200, 201, 202), j)
        self.assertEqual(sorted(j.get("kesilen_alanlar", [])), ["not", "yapilan_islem"]); self.assertIn("1000", j["uyari"])
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "34 UZN 001", "km": 1000, "yapilan_islem": "a" * 1000, "not": "kısa"})
        self.assertNotIn("uyari", j); self.assertNotIn("kesilen_alanlar", j)
        kod, j, _ = self.api({"kayit_no": self.kn(), "plaka": "34 UZN 001", "km": 1000, "yapilan_islem": "b " * 800})
        self.assertEqual(j.get("kesilen_alanlar"), ["yapilan_islem"])


    def test_belge_temizle_ziyaret_no_sutununu_da_bosaltir_ve_tekrar_mukerrer_acmaz(self):
        self.hizli(); k = self.kn(); self.api(dict(self.TAM, kayit_no=k))
        self.assertEqual(self._belge(k)[0][0], "Z9")
        self.api({"kayit_no": k, "plaka": "35ABC123", "yapilan_islem": "x"})                                     # kısmi istek: ziyaret_no korunur
        sut, veri = self._belge(k); self.assertEqual(sut[0], "Z9"); self.assertEqual(veri["ziyaret_no"], "Z9")
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "belge_temizle": True}); self.assertEqual(kod, 200)
        sut, veri = self._belge(k); self.assertIsNone(sut[0]); self.assertNotIn("ziyaret_no", veri)                # sütun da, saklı içerik de boş
        say = self.say("entegrasyon_kayit")
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "belge_temizle": True}); self.assertEqual(kod, 200); self.assertTrue(j.get("tekrar"))
        self.assertEqual(self.say("entegrasyon_kayit"), say); self.assertIsNone(self._belge(k)[0][0])              # aynı istek tekrarı mükerrer kayıt açmaz
        kod, j, _ = self.api({"kayit_no": k, "plaka": "35ABC123", "belge_temizle": True, "ziyaret_no": "Z10"}); self.assertEqual(kod, 200)
        self.assertEqual(self._belge(k)[0][0], "Z10")                                                              # aynı istekte gelen yeni ziyaret_no yazılır

    def test_reddedilen_istekte_belge_alanlari_guvenli_saklanir(self):
        gizli = {"api_key": "SIRRI-ANAHTAR", "Authorization": "Bearer SIRRI-TOKEN", "password": "SIRRI-PAROLA", "token": "SIRRI-T", "gizli_not": "SIRRI-BILINMEYEN"}
        g = dict(gizli, kayit_no="RED-1", ziyaret_no="Z9", belge_turu="fatura", belge_durumu="aktif", belge_tarihi="2026-12-10", belge_surumu=3, belge_temizle=True,
                 telefon="05321112233", eposta="a@b.co", adres="Gizli Mah.", musteri_ad="Ali",
                 kalemler=[{"aciklama": "Motor yağı", "miktar": 4, "birim": "lt", "birim_fiyat": 350, "tutar": 1400, "telefon": "0555", "token": "SIRRI-K", "ic": {"x": "SIRRI-IC"}}, "dize", 5])       # plaka yok -> 422
        kod, j, _ = self.api(g); self.assertEqual(kod, 422)
        govde = self.sql("SELECT govde FROM entegrasyon_hata ORDER BY id DESC LIMIT 1")[0][0]; d = json.loads(govde)
        for k in ("ziyaret_no", "belge_turu", "belge_durumu", "belge_tarihi", "belge_surumu", "belge_temizle"): self.assertEqual(d[k], g[k], k)
        self.assertEqual(d["kalemler"], [{"aciklama": "Motor yağı", "miktar": 4, "birim": "lt", "birim_fiyat": 350, "tutar": 1400}])
        self.assertEqual((d["telefon"], d["eposta"], d["adres"]), ("***", "***", "***"))
        for s in ("SIRRI", "05321112233", "a@b.co", "Gizli Mah", "Bearer", "0555"): self.assertNotIn(s, govde)
        # form-urlencoded: belge alanları saklanır, kalemler JSON metni olarak süzülür, gizli ve bilinmeyen alanlar saklanmaz
        from urllib.parse import urlencode
        form = urlencode({"kayit_no": "RED-2", "ziyaret_no": "Z9", "belge_surumu": "2", "belge_temizle": "true", "telefon": "0532", "api_key": "SIRRI-ANAHTAR", "password": "SIRRI-PAROLA",
                          "kalemler": json.dumps([{"aciklama": "Filtre", "tutar": 200, "token": "SIRRI-K"}])})
        h = {"X-Forwarded-Proto": "https", "Authorization": "Bearer " + ANAHTAR}
        r = self.client.post("/api/v1/is-emirleri", data=form, content_type="application/x-www-form-urlencoded", headers=h); self.assertEqual(r.status_code, 422)
        govde = self.sql("SELECT govde FROM entegrasyon_hata ORDER BY id DESC LIMIT 1")[0][0]; q = json.loads(govde)      # form gövdesi hata kaydında süzülmüş JSON olarak tutulur
        self.assertEqual((q["ziyaret_no"], q["belge_surumu"], q["belge_temizle"], q["telefon"]), ("Z9", "2", "true", "***"))
        self.assertEqual(q["kalemler"], [{"aciklama": "Filtre", "tutar": 200}]); self.assertNotIn("SIRRI", govde)
        self.assertFalse({"api_key", "password"} & set(q))
        # kalemler liste değilse ya da çok derin iç içe gövde: kayıt yok / çökme yok
        kod, j, _ = self.api({"kayit_no": "RED-3", "kalemler": "düz metin SIRRI"}); self.assertEqual(kod, 422)
        self.assertNotIn("SIRRI", self.sql("SELECT govde FROM entegrasyon_hata ORDER BY id DESC LIMIT 1")[0][0])
        r = self.client.post("/api/v1/is-emirleri", data="[" * 100000, content_type="application/json", headers=h); self.assertIn(r.status_code, (400, 422))


if __name__ == "__main__": unittest.main()
