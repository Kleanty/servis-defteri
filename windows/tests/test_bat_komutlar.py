"""SERVIS-DEFTERI.bat: komut dağıtıcısı doğru etikete gider ve hiçbir goto eksik etikete gitmez
(daha önce güncelleme bölümü dağıtıcının ortasına girmiş, api-test/yazici-test/domain/konum yanlış çalışıyordu)."""
import os, re, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAT = os.path.join(KOK, 'SERVIS-DEFTERI.bat')


class BatKomutlar(unittest.TestCase):
    def setUp(self):
        with open(BAT, 'rb') as f: self.ham = f.read()
        self.s = self.ham.decode('ascii')

    def test_crlf_ascii(self):
        self.assertNotIn(b'\n', self.ham.replace(b'\r\n', b''))

    def test_her_goto_etiketi_var(self):
        etiket = {e.lower() for e in re.findall(r'^:(\w+)', self.s, re.M)}
        gidilen = {e.lower() for e in re.findall(r'goto :(\w+)', self.s, re.I)}
        self.assertEqual(gidilen - etiket - {'eof'}, set())

    def test_komut_dogru_etikete_gider(self):
        beklenen = {'baslat': 'baslat', 'durdur': 'durdur', 'yeniden': 'yeniden', 'yedek': 'yedek', 'geri-yukle': 'geriyukle', 'sifre': 'sifre',
                    'api-test': 'apitest', 'yazici-test': 'yazicitest', 'domain': 'domain', 'konum': 'konum', 'guncelle': 'guncelle',
                    'arac-kontrol': 'arackontrol', 'kur': 'kur', 'kaldir': 'kaldir', 'drive': 'drive', 'rapor': 'rapor'}
        for komut, etiket in beklenen.items():
            self.assertRegex(self.s, r'if "%%KOMUT%%"=="%s" goto :%s\r\n' % (re.escape(komut), etiket), komut)

    def test_komut_blogu_kesintisiz(self):
        # dağıtıcı satırları arasına başka kod girmemeli: ilk 'if "%KOMUT%"==... goto' ile "Bilinmeyen komut" arası yalnızca bu tür satırlar
        i = self.s.index('if "%KOMUT%"=="baslat" goto'); j = self.s.index('echo Bilinmeyen komut')
        for satir in self.s[i:j].split('\r\n'):
            if satir.strip(): self.assertTrue(satir.startswith('if "%KOMUT%"=='), satir)

    def test_menu_secimleri(self):
        for n, k in (('7', 'api-test'), ('15', 'guncelle'), ('16', 'arac-kontrol')):
            self.assertIn('if "%%SEC%%"=="%s" set "KOMUT=%s"' % (n, k), self.s)


if __name__ == '__main__': unittest.main()
