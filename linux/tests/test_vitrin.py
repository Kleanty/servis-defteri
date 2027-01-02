"""Herkese açık vitrin (/): .env'den hizmet/marka/çalışma günü, Instagram kartı, JSON-LD, bölüm sırası."""
import importlib, json, os, re, shutil, sys, tempfile, unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
MODULLER = ("app", "config", "database", "security", "services", "time_utils", "etiket_yazici")
ENV_ANAHTARLARI = ("SECRET_KEY", "APP_PASSWORD_HASH", "ISLETME_ADI", "ISLETME_TEL", "ISLETME_ADRES", "ISLETME_INSTAGRAM", "ISLETME_HIZMETLER", "ISLETME_MARKALAR", "ISLETME_KAPALI_GUNLER", "ACILIS_SAATI", "KAPANIS_SAATI", "TELIF_SAHIBI", "ISLETME_PUAN", "HARITA_EMBED_URL")


def vitrin(**env):
    """Uygulamayı verilen .env değerleriyle geçici dizinde yükleyip / sayfasını döndürür (modül düzeyi ayarlar import anında okunur)."""
    d = Path(tempfile.mkdtemp(prefix="servis-defteri-vitrin-"))
    eski = {k: os.environ.get(k) for k in ENV_ANAHTARLARI}
    try:
        (d / "app").mkdir()
        for m in ("app.py", "config.py", "database.py", "security.py", "services.py", "time_utils.py", "listeler.py", "etiket_yazici.py"): shutil.copy2(APP_ROOT / "app" / m, d / "app" / m)
        shutil.copytree(APP_ROOT / "app" / "templates", d / "app" / "templates")
        shutil.copytree(APP_ROOT / "app" / "varsayilan", d / "app" / "varsayilan")
        (d / "scripts").mkdir()
        for b in ("_ortam.py", "yedek.py"): shutil.copy2(APP_ROOT / "scripts" / b, d / "scripts" / b)
        for k in ENV_ANAHTARLARI: os.environ.pop(k, None)
        os.environ.update(SECRET_KEY="vitrin-test", APP_PASSWORD_HASH="pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32, **env)
        for ad in MODULLER: sys.modules.pop(ad, None)
        sys.path.insert(0, str(d / "app"))
        try:
            a = importlib.import_module("app"); a.app.config.update(TESTING=True)
            return a.app.test_client().get("/").get_data(as_text=True)
        finally:
            sys.path.remove(str(d / "app"))
            for ad in MODULLER: sys.modules.pop(ad, None)
    finally:
        for k, v in eski.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        shutil.rmtree(d, ignore_errors=True)


def jsonld(h): return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', h, re.S).group(1))


class Vitrin(unittest.TestCase):
    def test_varsayilan_hizmetler_ve_telif(self):
        h = vitrin(ISLETME_ADI="Örnek Oto")
        self.assertEqual(h.count('<article class="s">'), 8)
        self.assertIn("Teslim öncesi kontrol", h); self.assertIn("Araç teslim edilmeden önce yapılan işlemler tekrar kontrol edilir.", h)
        self.assertIn("© ", h); self.assertIn("tanermuhendislik<br>", h.split("© ")[1])
        h2 = vitrin(ISLETME_ADI="Örnek Oto", TELIF_SAHIBI="Örnek Oto Ltd"); self.assertIn("Örnek Oto Ltd<br>", h2.split("© ")[1])      # .env ile dükkana göre değişir
        self.assertNotIn('id="markalar"', h)      # marka girilmediyse bölüm yok

    def test_env_hizmetleri_ve_markalari(self):
        h = vitrin(ISLETME_HIZMETLER="Kaporta|Çizik ve göçük onarımı;;Boya;;  ;;Cam filmi|<b>x</b>", ISLETME_MARKALAR="Renault, Fiat ,Ford,Fiat,")
        self.assertEqual(h.count('<article class="s">'), 3)
        self.assertIn("<h3>Kaporta</h3><p>Çizik ve göçük onarımı</p>", h); self.assertIn('<span class="no">02</span><h3>Boya</h3></article>', h)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h); self.assertNotIn("<b>x</b>", h)      # içerik kaçırılır (XSS yok)
        self.assertEqual(re.findall(r'<li>(.*?)</li>', h), ["Renault", "Fiat", "Ford"])
        self.assertLess(h.index('id="hizmetler"'), h.index('id="markalar"'))

    def test_bos_veya_bozuk_hizmet_listesi_varsayilana_doner(self):
        self.assertEqual(vitrin(ISLETME_HIZMETLER=" ;; | ;;").count('<article class="s">'), 8)
        self.assertEqual(vitrin(ISLETME_HIZMETLER=";;".join(f"H{i}|a" for i in range(30))).count('<article class="s">'), 12)

    def test_calisma_gunleri_ve_saat_dogrulama(self):
        h = vitrin(ISLETME_TEL="0532 111 22 33", ISLETME_KAPALI_GUNLER="pazar, Cumartesi", ACILIS_SAATI="9:30", KAPANIS_SAATI="bozuk")
        self.assertIn('data-kapali="0,6"', h); self.assertIn("Açık günler 09:30 – 19:00 · Pazar, Cumartesi kapalı", h)
        ld = jsonld(h)["openingHoursSpecification"][0]
        self.assertEqual(ld["dayOfWeek"], ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]); self.assertEqual((ld["opens"], ld["closes"]), ("09:30", "19:00"))
        self.assertIn("Her gün 09:00 – 19:00", vitrin(ISLETME_TEL="0532 111 22 33"))

    def test_instagram_karti_ve_sameas(self):
        h = vitrin(ISLETME_INSTAGRAM="https://www.instagram.com/ornek.servis")
        self.assertIn('class="ig-kart" href="https://www.instagram.com/ornek.servis"', h); self.assertIn("@ornek.servis", h); self.assertIn("Profili aç", h)
        self.assertEqual(jsonld(h)["sameAs"], ["https://www.instagram.com/ornek.servis"])
        self.assertNotIn('id="instagram"', vitrin()); self.assertNotIn("sameAs", jsonld(vitrin()))

    def test_telefon_tekrari_yok_ve_bolum_sirasi(self):
        h = vitrin(ISLETME_TEL="0532 111 22 33", ISLETME_ADRES="Sanayi Sitesi No:5", ISLETME_INSTAGRAM="https://www.instagram.com/x", ISLETME_PUAN="4,9")
        self.assertNotIn("<b>Telefon</b>", h)
        self.assertIn("Ara · 0532 111 22 33", h)      # numara Ara düğmesinde duruyor
        self.assertLess(h.index('id="yorumlar"'), h.index('id="iletisim"')); self.assertLess(h.index('id="iletisim"'), h.index('id="instagram"'))


if __name__ == "__main__": unittest.main()
