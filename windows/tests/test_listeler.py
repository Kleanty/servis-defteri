import os, sys, tempfile, shutil, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import listeler


class ListelerKodlamaTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)

    def _oku(self, ham):
        yol = os.path.join(self.d, 'markalar.txt')
        with open(yol, 'wb') as f: f.write(ham)
        return listeler.markalar(yol)

    def test_kodlamalar_ayni_sonucu_verir(self):
        metin = 'Şişli Motor: Çöl, Ğ Model\n'
        sonuc = (['Şişli Motor'], {'Şişli Motor': ['Çöl', 'Ğ Model']})
        for ham in (metin.encode('utf-8'), b'\xef\xbb\xbf' + metin.encode('utf-8'), metin.encode('utf-16'), metin.encode('cp1254'), metin.replace('\n', '\r\n').encode('utf-8')):
            self.assertEqual(self._oku(ham), sonuc, ham[:12])

    def test_bozuk_dosya_paketteki_hazir_listeye_doner(self):
        marka, modeller = self._oku(b'')
        self.assertIn('Renault', marka); self.assertIn('Clio', modeller['Renault'])


if __name__ == '__main__': unittest.main()
