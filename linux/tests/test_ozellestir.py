"""Özelleştir betiği: işletme bilgileri data/isletme.env'e yazılır, .env'e dokunulmaz; uygulama bu dosyayı .env'in üstüne okur."""
import os, shutil, subprocess, sys, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, 'scripts'))
import _ortam, ozellestir as O   # noqa: E402


def yaz(yol, metin):
    with open(yol, 'w', encoding='utf-8') as f: f.write(metin)


def calistir(girdiler, kok):
    """Menüyü verilen cevaplarla çalıştırır; (çıkış kodu, ekran metni, dosya) döndürür."""
    it = iter(girdiler); ekran = []
    def girdi(_): 
        try: return next(it)
        except StopIteration: raise EOFError
    o = O.Ozellestir(girdi, ekran.append, kok)
    kod = o.menu()
    return kod, '\n'.join(ekran)


class OzellestirTest(unittest.TestCase):
    def setUp(self):
        self.kok = tempfile.mkdtemp(); os.makedirs(os.path.join(self.kok, 'app'))
        shutil.copy(os.path.join(KOK, 'app', 'app.py'), os.path.join(self.kok, 'app', 'app.py'))     # varsayılan hizmet kartları buradan okunur
        self.env = os.path.join(self.kok, '.env'); yaz(self.env, 'PUBLIC_BASE_URL=https://ornek.com\nSECRET_KEY=gizli\n')
        self.isl = os.path.join(self.kok, 'data', 'isletme.env')
        self._eski = os.getcwd(); self.addCleanup(lambda: shutil.rmtree(self.kok, ignore_errors=True))

    def oku_isl(self): return open(self.isl, encoding='utf-8').read() if os.path.exists(self.isl) else ''

    def test_degerler_isletme_dosyasina_yazilir_env_degismez(self):
        kod, _ = calistir(['1', 'Taner Mühendislik', '3', '0532 111 22 33', '9', '9.30', '11', 'pazar, cumartesi', '12', '@ornek.servis', '0'], self.kok)
        self.assertEqual(kod, 0)
        d = self.oku_isl()
        for s in ('ISLETME_ADI=Taner Mühendislik', 'ETIKET_BASLIK=TANER MÜHENDİSLİK', 'ISLETME_TEL=0532 111 22 33', 'ACILIS_SAATI=09:30',
                  'ISLETME_KAPALI_GUNLER=Pazar,Cumartesi', 'ISLETME_INSTAGRAM=https://www.instagram.com/ornek.servis'): self.assertIn(s, d)
        with open(self.env, encoding='utf-8') as f: env_metin = f.read()
        self.assertEqual(env_metin, 'PUBLIC_BASE_URL=https://ornek.com\nSECRET_KEY=gizli\n')      # gizli/teknik dosya aynen kalır

    def test_degisiklik_yoksa_kod_3_ve_dosya_olusmaz(self):
        kod, _ = calistir(['3', '', '0'], self.kok); self.assertEqual(kod, 3); self.assertFalse(os.path.exists(self.isl))

    def test_hatali_deger_kaydedilmez_ve_tire_siler(self):
        kod, ekran = calistir(['9', '25:99', '3', '12', '0'], self.kok); self.assertEqual(kod, 3); self.assertIn('Saat', ekran); self.assertFalse(os.path.exists(self.isl))
        kod, ekran = calistir(['3', '0532 111 22 33', '3', '-', '0'], self.kok); self.assertEqual(kod, 0); self.assertIn('ISLETME_TEL=\n', self.oku_isl())
        kod, ekran = calistir(['11', 'Pazarsa', '0'], self.kok); self.assertIn('anlaşılamadı', ekran.lower()); self.assertNotIn('Pazarsa', self.oku_isl())

    def test_hizmet_kartlari_ekle_sil_ve_hazir_listeye_don(self):
        kod, ekran = calistir(['h', 'e', 'Cam filmi', 'Çizilmez cam', '0', '0'], self.kok); self.assertEqual(kod, 0)
        liste = O.hizmetleri_coz(_ortam.env_oku('ISLETME_HIZMETLER', self.kok, _ortam.ISLETME))
        self.assertEqual(liste[-1], ('Cam filmi', 'Çizilmez cam')); self.assertEqual(len(liste), len(O.varsayilan_hizmetler()) + 1); self.assertGreaterEqual(len(O.varsayilan_hizmetler()), 8)
        calistir(['h', 's1', '0', '0'], self.kok); self.assertEqual(len(O.hizmetleri_coz(_ortam.env_oku('ISLETME_HIZMETLER', self.kok, _ortam.ISLETME))), len(liste) - 1)
        calistir(['h', 'v', '0', '0'], self.kok); self.assertEqual(_ortam.env_oku('ISLETME_HIZMETLER', self.kok, _ortam.ISLETME), '')

    def test_ayrac_iceren_baslik_listeyi_bozmaz(self):
        calistir(['h', 'e', 'A;;B|C', 'x|y;;z', '0', '0'], self.kok)
        liste = O.hizmetleri_coz(_ortam.env_oku('ISLETME_HIZMETLER', self.kok, _ortam.ISLETME)); self.assertEqual(liste[-1], ('A B C', 'x y z'))

    def test_isletme_dosyasi_yalniz_isletme_anahtarlarini_yukler(self):
        """data/isletme.env uygulamanın (ve root çalışan güncelleyicinin) ortamına PATH, GUNCELLEME_* gibi teknik anahtar sokamaz."""
        yaz(self.isl if os.path.isdir(os.path.dirname(self.isl)) or os.makedirs(os.path.dirname(self.isl)) is None else self.isl,
            'ISLETME_ADI=Iyi Ad\nPATH=/tmp/kotu\nGUNCELLEME_DEPO=kotu/depo\nSECRET_KEY=calindi\nHARITA_LINK=https://ornek.com/h\n')
        for k in ('ISLETME_ADI', 'GUNCELLEME_DEPO', 'SECRET_KEY', 'HARITA_LINK'): os.environ.pop(k, None)
        eski_path = os.environ['PATH']
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ('ISLETME_ADI', 'GUNCELLEME_DEPO', 'SECRET_KEY', 'HARITA_LINK')])
        _ortam._yukle(self.isl, True, _ortam.ISLETME_ANAHTARLARI)
        self.assertEqual(os.environ.get('ISLETME_ADI'), 'Iyi Ad'); self.assertEqual(os.environ.get('HARITA_LINK'), 'https://ornek.com/h')
        self.assertEqual(os.environ['PATH'], eski_path); self.assertNotIn('GUNCELLEME_DEPO', os.environ); self.assertNotIn('SECRET_KEY', os.environ)
        # uygulama tarafı (config.py) da aynı süzgeci uygular
        k = os.path.join(self.kok, 'p2'); shutil.copytree(KOK, k, ignore=shutil.ignore_patterns('data', '__pycache__', 'tests', '.env'))
        os.makedirs(os.path.join(k, 'data')); shutil.copy(self.isl, os.path.join(k, 'data', 'isletme.env'))
        kod = "import sys, os; sys.path.insert(0,'app'); import config; print('SONUC=%s|%s|%s' % (os.environ.get('ISLETME_ADI'), os.environ.get('GUNCELLEME_DEPO'), os.environ.get('SECRET_KEY')))"
        env = {a: b for a, b in os.environ.items() if a not in ('ISLETME_ADI', 'GUNCELLEME_DEPO', 'SECRET_KEY')}
        r = subprocess.run([sys.executable, '-c', kod], cwd=k, env=env, capture_output=True, text=True, timeout=60)
        s = next((l[6:] for l in r.stdout.splitlines() if l.startswith('SONUC=')), None); self.assertIsNotNone(s, r.stdout + r.stderr[-400:])
        self.assertEqual(s, 'Iyi Ad|None|None')

    def test_env_yaz_yinelenen_anahtari_teke_indirir(self):
        yol = os.path.join(self.kok, 'dup.env'); yaz(yol, 'A_ANAHTAR=1\nGUNCELLEME_DEPO=a/b\nB_ANAHTAR=2\nGUNCELLEME_DEPO=c/d\n')
        _ortam.env_yaz('GUNCELLEME_DEPO', '', self.kok, 'dup.env')
        with open(yol, encoding='utf-8') as f: icerik = f.read()
        self.assertEqual(icerik, 'A_ANAHTAR=1\nGUNCELLEME_DEPO=\nB_ANAHTAR=2\n')

    def test_uygulama_isletme_dosyasini_env_ustune_okur(self):
        """data/isletme.env, .env'deki aynı anahtarı ezer; ortam değişkeni olarak ayarlanmış değeri de (kurulum sonrası tek doğru kaynak)."""
        k = os.path.join(self.kok, 'p'); shutil.copytree(KOK, k, ignore=shutil.ignore_patterns('data', '__pycache__', 'tests', '.env'))
        yaz(os.path.join(k, '.env'), 'ISLETME_ADI=Eski Ad\nISLETME_TEL=0555 000 00 00\nSECRET_KEY=abc\nISLETME_ADRES=Eski adres\n')
        os.makedirs(os.path.join(k, 'data')); yaz(os.path.join(k, 'data', 'isletme.env'), '# not\nISLETME_ADI=Yeni Ad\nISLETME_ADRES=\n')
        kod = "import sys; sys.path.insert(0,'app'); import app as A; print('SONUC=%s|%s|%s' % (A.ISLETME_ADI, A.ISLETME_TEL, A.ISLETME_ADRES))"
        env = {k_: v for k_, v in os.environ.items() if not k_.startswith('ISLETME_')}; env['FORCE_HTTPS_COOKIE'] = '0'; env['ISLETME_ADI'] = 'Servisin Ortam Degiskeni'      # systemd EnvironmentFile .env'yi ortama yükler; işletme dosyası yine de kazanmalı
        r = subprocess.run([sys.executable, '-c', kod], cwd=k, env=env, capture_output=True, text=True, timeout=60)
        s = next((l[6:] for l in r.stdout.splitlines() if l.startswith('SONUC=')), None); self.assertIsNotNone(s, r.stdout + r.stderr[-400:])
        self.assertEqual(s, 'Yeni Ad|0555 000 00 00|')      # ad işletme dosyasından, telefon (dosyada yok) .env'den, adres dosyada boş olduğu için boş

    def test_kurulum_betigi_telefon_adres_sormaz_ad_isletme_dosyasina_gider(self):
        ad = 'kurulum.sh' if os.path.exists(os.path.join(KOK, 'install', 'kurulum.sh')) else 'kur.ps1'
        with open(os.path.join(KOK, 'install', ad), encoding='utf-8-sig') as f: kur = f.read()
        for yasak in ("env_yaz ISLETME_TEL", "env_yaz ISLETME_ADRES", "Env-Yaz 'ISLETME_", "Read-Host '   Telefon'", "sor 'Telefon'"): self.assertNotIn(yasak, kur)
        self.assertIn('ISLETME', kur); self.assertIn('ISLETME_ADI', kur)

if __name__ == '__main__':
    unittest.main()
