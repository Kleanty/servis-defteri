"""Sözleşme testleri: ayar dosyası, kod, şablonlar ve kurulum betikleri birbiriyle çelişmesin."""
import glob, os, re, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def oku(*p):
    with open(os.path.join(KOK, *p), encoding='utf-8-sig') as f: return f.read()


def anahtarlar(metin):
    return set(re.findall(r'^\s*#?\s*([A-Z][A-Z0-9_]{2,})=', metin, re.M))


def belgeli():
    """Belgelenen ayarlar: .env.example (gizli/teknik) + isletme.env.example (işletme bilgileri; "Özelleştir" yazar)."""
    return anahtarlar(oku('.env.example')) | anahtarlar(oku('isletme.env.example'))


# Her iki işletim sisteminin .env.example dosyasında belgelenmesi gereken ortak anahtarlar
ORTAK = {'ISLETME_ADI', 'TELIF_SAHIBI', 'ISLETME_TEL', 'PUBLIC_BASE_URL', 'ETIKET_BASLIK', 'ETIKET_USB_ID', 'ETIKET_AYGIT', 'ETIKET_YAZICI_ADI',
         'YEDEK_LIMIT_GB', 'YEDEK_KLASORU', 'USB_YEDEK_ADI', 'FORCE_HTTPS_COOKIE', 'TRUSTED_PROXY_IPS', 'ALLOWED_HOSTS',
         'SAAT_DILIMI', 'SECRET_KEY', 'APP_PASSWORD_HASH', 'DINLE_ADRES', 'DINLE_PORT', 'ENTEGRASYON_API_ANAHTARI'}
# Kodda okunan ama kullanıcıya yönelik olmayan (dahili/test) anahtarlar
DAHILI = {'SUDO_USER', 'USB_YEDEK_YOLU', 'DEMO_SIFRE', 'PORT', 'SERVIS_SIFRE', 'GUNCELLEME_API_TABAN'}


class EnvSozlesmesi(unittest.TestCase):
    def test_ortak_anahtarlar_belgeli(self):
        eksik = ORTAK - belgeli()
        self.assertFalse(eksik, 'her iki pakette de belgelenmeli: %s' % sorted(eksik))

    def test_koddaki_her_ayar_belgeli(self):
        kod = ''
        for f in glob.glob(os.path.join(KOK, 'app', '*.py')) + glob.glob(os.path.join(KOK, 'scripts', '*.py')):
            with open(f, encoding='utf-8') as h: kod += h.read()
        kullanilan = set(re.findall(r"environ\.get\(\s*'([A-Z][A-Z0-9_]+)'", kod)) - DAHILI
        eksik = kullanilan - belgeli()
        self.assertFalse(eksik, '.env.example içinde belgelenmemiş: %s' % sorted(eksik))

    def test_belgelenen_ayar_kodda_var(self):
        kod = ''
        for f in glob.glob(os.path.join(KOK, '**', '*'), recursive=True):
            if f.endswith(('.py', '.sh', '.ps1', '.bat', '.service.example')) and os.path.isfile(f):
                with open(f, encoding='utf-8-sig', errors='ignore') as h: kod += h.read()
        olu = [k for k in belgeli() if k not in kod]
        self.assertFalse(olu, 'belgelenmiş ama hiçbir yerde kullanılmayan ayar: %s' % olu)

    def test_port_degiskeni_dinle_port(self):
        env = anahtarlar(oku('.env.example'))
        self.assertIn('DINLE_PORT', env); self.assertNotIn('PORT', env)
        s = os.path.join(KOK, 'install', 'servis-defteri.service.example')
        if os.path.exists(s):
            self.assertNotIn('Environment=PORT=', oku('install', 'servis-defteri.service.example'))


class SqlSozlesmesi(unittest.TestCase):
    def test_sql_metin_icin_cift_tirnak_yok(self):
        """SQLite çift tırnağı yalnızca eski uyumluluk için metin sayar; DQS kapalı derlemelerde sorgu hata verir."""
        kotu = []
        for f in glob.glob(os.path.join(KOK, 'app', '*.py')) + glob.glob(os.path.join(KOK, 'scripts', '*.py')):
            with open(f, encoding='utf-8') as h:
                for no, satir in enumerate(h, 1):
                    if re.search(r'(SELECT|UPDATE|DELETE|WHERE)[^\n]*(=|<>|!=|IN \()\s*\"[^\"]*\"', satir) and 'execute' in satir and '\"\"\"' not in satir:
                        kotu.append('%s:%d' % (os.path.basename(f), no))
        self.assertFalse(kotu, 'SQL içinde çift tırnaklı metin: %s' % kotu)


class DurumSinifi(unittest.TestCase):
    def test_her_durum_tanimli_css_sinifina_gider(self):
        import sys; sys.path.insert(0, os.path.join(KOK, 'app'))
        os.environ.setdefault('DATA_DIR', os.path.join(KOK, 'data'))
        import app as uyg
        css = oku('app', 'static', 'arayuz.css') if os.path.exists(os.path.join(KOK, 'app', 'static', 'arayuz.css')) else ''
        css += ''.join(open(f, encoding='utf-8').read() for f in glob.glob(os.path.join(KOK, 'app', 'static', '**', '*.css'), recursive=True))
        tpl = oku('app', 'templates', 'isemirleri.html') + oku('app', 'templates', 'dashboard.html')
        esle = 'replace(\'primary\',\'devam\')' in tpl.replace('"', "'").replace(' ', '')
        for durum, renk in uyg.DURUM_RENK.items():
            sinif = 'devam' if (renk == 'primary' and esle) else renk
            self.assertTrue('text-bg-' + sinif in css or sinif in ('success', 'warning', 'secondary', 'danger', 'info', 'primary', 'dark', 'light'),
                            '%s -> %s sınıfı yok' % (durum, sinif))
            if sinif == 'devam': self.assertIn('text-bg-devam', css); self.assertIn('serit-devam', css)


class KurulumBetikleri(unittest.TestCase):
    def test_windows_env_acl(self):
        p = os.path.join(KOK, 'install', 'kur.ps1')
        if not os.path.exists(p): self.skipTest('Linux paketi')
        t = oku('install', 'kur.ps1')
        self.assertRegex(t, r"Native-Calistir 'icacls' @\(\(Join-Path \$Hedef '\.env'\), '/inheritance:r'")     # icacls, 'Stop' modunda stderr yüzünden kurulumu düşürmesin diye Native-Calistir ile çağrılır
        self.assertNotRegex(t, r"(?m)^\s*(\$null|\$k) = & icacls")                                                 # çıplak 'icacls' çağrısı kalmamalı
        self.assertIn('$aclData', t)

    def test_windows_masaustu_kisayollari(self):
        if not os.path.exists(os.path.join(KOK, 'install', 'kur.ps1')): self.skipTest('Linux paketi')
        t = oku('install', 'kur.ps1'); k = oku('install', 'kaldir.ps1')
        self.assertTrue(os.path.exists(os.path.join(KOK, 'install', 'panel-ac.ps1')))
        self.assertIn("panel-ac.ps1", t); self.assertIn('-Port', t)
        self.assertNotIn('URL=http://localhost:5000', t, 'port sabit yazılmamalı')
        self.assertIn("'Servis Defteri.lnk'", k)
        self.assertTrue(os.path.exists(os.path.join(KOK, 'app', 'static', 'favicon.ico')))

    def test_linux_saglik_adresi_env_den(self):
        p = os.path.join(KOK, 'install', 'kurulum.sh')
        if not os.path.exists(p): self.skipTest('Windows paketi')
        satirlar = [s for s in oku('install', 'kurulum.sh').splitlines() if '127.0.0.1:5000' in s and not s.lstrip().startswith('#')]
        self.assertEqual(satirlar, [], 'sabit adres kalmış: %r' % [s.strip()[:80] for s in satirlar])


if __name__ == '__main__':
    unittest.main()


class Arayuz(unittest.TestCase):
    def test_pasif_silme_dugmesi_kirmizi_degil(self):
        m = oku('app', 'templates', 'musteriler.html')
        for satir in m.splitlines():
            if 'disabled' in satir and 'btn-' in satir:
                self.assertNotIn('btn-outline-danger', satir, 'silinemeyen müşteri düğmesi kırmızı olmamalı')

    def test_altbilgi_telif_ayardan_gelir(self):
        a = oku('app', 'templates', 'anasayfa.html')
        self.assertIn('isletme.telif', a)
        self.assertNotIn('deneme', a.lower().split('©')[-1][:60])
        self.assertIn("or 'tanermuhendislik'", oku('app', 'app.py'))      # TELIF_SAHIBI boşsa program yapımcısı; dükkana göre .env ile değişir


@unittest.skipUnless(os.path.exists(os.path.join(KOK, 'servis')), 'Linux paketi')
class LinuxMenu(unittest.TestCase):
    def test_menu_numaralari_windows_ile_ayni(self):
        s = oku('servis')
        for beklenen in ('1) Başlat', '4) Yedek al', '8) Yazıcı testi', '11) Kur', '12) Kaldır', '13) Alan adı', '14) Konum'):
            self.assertIn(beklenen, s)
        self.assertTrue(os.path.exists(os.path.join(KOK, 'install', 'kaldir.sh')))

    def test_servis_yoksa_baslat_acik_mesaj_verir(self):
        s = oku('servis')
        self.assertIn('servis_var()', s)
        self.assertIn('KURULU DEĞİL', s)

    def test_kurulum_atlanan_servisi_tamam_saymaz(self):
        k = oku('install', 'kurulum.sh')
        self.assertIn('SERVIS_ATLANDI=1', k)
        self.assertIn('KURULUM YARIM KALDI', k)
        self.assertIn('sifre_ayarla.py', k)


@unittest.skipUnless(os.path.exists(os.path.join(KOK, 'install', 'kaldir.ps1')), 'Windows paketi')
class WindowsKaldir(unittest.TestCase):
    def test_kilitli_klasor_pencere_kapaninca_silinir(self):
        k = oku('install', 'kaldir.ps1')
        self.assertIn('for /l %i in (1,1,600)', k)            # gizli yardımcı: klasör serbest kalınca siler
        self.assertIn('RunOnce', k)                           # olmazsa açılışta siler
        self.assertIn('silmeZamanlandi', k)
        self.assertIn('Set-Location $env:TEMP', k)
