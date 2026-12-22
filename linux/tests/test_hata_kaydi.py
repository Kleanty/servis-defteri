"""Hata kaydı (data/hatalar.log): kodlu hata sayfası, gizli veri sızmaması, arka plan iş parçacığı hataları,
betik hataları, Hata raporu içeriği; ve 'N gündür serviste' uyarısının yalnız 'Devam Ediyor' işleri saymasi."""
import json, os, shutil, subprocess, sys, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SURUCU = r'''
import os, re, sys, json, sqlite3, threading, time
sys.path.insert(0, 'app'); sys.path.insert(0, 'scripts')
os.environ.update(SECRET_KEY='hata-testi', FORCE_HTTPS_COOKIE='0', APP_PASSWORD_HASH='pbkdf2_sha256$600000$'+'00'*16+'$'+'00'*32)
import app as A
A.app.config['PROPAGATE_EXCEPTIONS'] = False; A.app.config['CIHAZ_KAPISI'] = False; A.app.testing = False
def patlat(): raise ValueError('deneme hatasi')
def db_patlat(): raise sqlite3.OperationalError('database is locked')
A.app.add_url_rule('/_hata_deneme', 'hata_deneme', patlat)
A.app.add_url_rule('/_db_deneme', 'db_deneme', db_patlat)
c = A.app.test_client(); R = {'REMOTE_ADDR': '127.0.0.1'}
out = {}
r = c.get('/_hata_deneme?sifre=GIZLI-SIFRE-123&api_key=ANAHTAR-999', headers={'User-Agent': 'TestTarayici/1.0'}, environ_overrides=R)
out['s500'] = r.status_code; out['p500'] = r.get_data(as_text=True)
r = c.get('/_db_deneme', environ_overrides=R); out['sdb'] = r.status_code; out['pdb'] = r.get_data(as_text=True)
def is_parcacigi(): raise RuntimeError('arka plan patladi')
t = threading.Thread(target=is_parcacigi, name='deneme-parcacigi'); t.start(); t.join()
import _ortam; _ortam.hata_kaydet('yedek-denemesi', 'USB yedeği hata: PermissionError(13)')
# Devam Ediyor / Beklemede / eski işler
with c.session_transaction() as s: s['giris_yapildi'] = True; s['sv'] = A._oturum_imza()
def tok(y): return re.search(r'name="csrf_token" value="([^"]+)"', c.get(y, environ_overrides=R).get_data(as_text=True)).group(1)
for plaka in ('35AAA111', '35BBB222', '35CCC333'):
    c.post('/is-emirleri/hizli', data={'csrf_token': tok('/is-emirleri'), 'plaka': plaka, 'giris_km': '10', 'gelis_nedeni': 'Bakim'}, environ_overrides=R)
con = sqlite3.connect(A.DB_PATH)
ids = [r[0] for r in con.execute('select id from is_emirleri order by id')]
con.execute("update is_emirleri set gelis_at='2020-01-01 10:00:00', durum='Devam Ediyor' where id=?", (ids[0],))
con.execute("update is_emirleri set gelis_at='2020-01-01 10:00:00', durum='Beklemede' where id=?", (ids[1],))
con.commit(); con.close()
out['panel'] = c.get('/panel', environ_overrides=R).get_data(as_text=True)
out['liste'] = c.get('/is-emirleri', environ_overrides=R).get_data(as_text=True)
out['istatistik'] = c.get('/istatistik', environ_overrides=R).get_data(as_text=True)
for h in A.app.logger.handlers: h.flush()
out['log'] = open('data/hatalar.log', encoding='utf-8').read()
print('@@' + json.dumps(out))
'''


class HataKaydi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='hata-kaydi-'); cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        for d in ('app', 'scripts'): shutil.copytree(os.path.join(KOK, d), os.path.join(cls.dir, d), ignore=shutil.ignore_patterns('__pycache__'))
        r = subprocess.run([sys.executable, '-c', SURUCU], cwd=cls.dir, capture_output=True, text=True, timeout=180)
        satir = [x for x in r.stdout.splitlines() if x.startswith('@@')]
        if not satir: raise AssertionError('sürücü çalışmadı: ' + r.stderr[-1500:])
        cls.o = json.loads(satir[0][2:])

    def test_500_sayfasi_kod_gosterir_ve_logda_ayni_kod_var(self):
        import re
        self.assertEqual(self.o['s500'], 500)
        m = re.search(r'Hata kodu: <b[^>]*>([0-9A-F]{8})</b>', self.o['p500']); self.assertTrue(m, 'sayfada hata kodu yok')
        self.assertIn('[%s] Beklenmeyen hata' % m.group(1), self.o['log'])
        self.assertIn('ValueError: deneme hatasi', self.o['log']); self.assertIn('uç=hata_deneme', self.o['log'])

    def test_veritabani_hatasi_kodlanir(self):
        import re
        self.assertEqual(self.o['sdb'], 500)
        m = re.search(r'Hata kodu: <b[^>]*>([0-9A-F]{8})</b>', self.o['pdb']); self.assertTrue(m)
        self.assertIn('[%s] Veritabanı hatası' % m.group(1), self.o['log']); self.assertIn('database is locked', self.o['log'])

    def test_gizli_veri_loga_yazilmaz(self):
        for gizli in ('GIZLI-SIFRE-123', 'ANAHTAR-999'): self.assertNotIn(gizli, self.o['log'])
        self.assertNotIn('sifre=', self.o['log'])

    def test_arka_plan_is_parcacigi_hatasi_kaydedilir(self):
        self.assertIn('ARKA PLAN İŞ PARÇACIĞI HATASI (deneme-parcacigi)', self.o['log']); self.assertIn('arka plan patladi', self.o['log'])

    def test_betik_hatasi_ayni_dosyaya_yazilir(self):
        self.assertIn('[yedek-denemesi] USB yedeği hata', self.o['log'])

    def test_hata_sayfasinda_kod_yoksa_satir_gorunmez(self):
        # 404 gibi beklenen hatalarda 'Hata kodu' satırı çıkmaz (yalnız beklenmeyen hatalarda)
        with open(os.path.join(KOK, 'app', 'templates', 'hata.html'), encoding='utf-8') as f: t = f.read()
        self.assertIn('{% if hata_kodu %}', t)

    def test_gundur_uyarisi_yalniz_devam_ediyor(self):
        # Eski 2 iş: biri 'Devam Ediyor', biri 'Beklemede' → panelde yalnız 1 iş sayılır; listede kırmızı yazı yalnız Devam Ediyor'da
        self.assertIn('1 iş emri', self.o['panel']); self.assertNotIn('2 iş emri', self.o['panel'])
        import re
        kirmizi = re.findall(r'text-danger fw-semibold">\s*⏳', self.o['liste'])
        self.assertEqual(len(kirmizi), 1, 'kırmızı "gündür serviste" yazısı yalnız Devam Ediyor işte olmalı')
        self.assertIn('süredir açık işler (1)', self.o['istatistik'])

    def test_hata_raporu_hatalar_logunu_icerir(self):
        with open(os.path.join(KOK, 'servis') if os.path.exists(os.path.join(KOK, 'servis')) else os.path.join(KOK, 'install', 'hata-raporu.ps1'), encoding='utf-8') as f: t = f.read()
        self.assertIn('hatalar.log', t)


if __name__ == '__main__': unittest.main()
