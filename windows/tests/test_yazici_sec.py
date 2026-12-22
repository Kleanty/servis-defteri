import builtins, importlib, io, os, sys, tempfile, types, unittest
from contextlib import redirect_stdout

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, 'scripts')); sys.path.insert(0, os.path.join(KOK, 'app'))


def _sahte_win32(adlar):
    w = types.ModuleType('win32print')
    w.PRINTER_ENUM_LOCAL, w.PRINTER_ENUM_CONNECTIONS = 2, 4
    w.PRINTER_STATUS_OFFLINE, w.PRINTER_STATUS_NOT_AVAILABLE, w.PRINTER_ATTRIBUTE_WORK_OFFLINE = 0x80, 0x1000, 0x400
    def enum(bayrak, ad=None, seviye=1):
        if seviye == 2: return [{'pPrinterName': a, 'pPortName': 'USB00%d' % i, 'Status': 0x80 if 'Kopya' in a else 0, 'Attributes': 0} for i, a in enumerate(adlar, 1)]
        return [(0, '', a, '') for a in adlar]
    w.EnumPrinters = enum
    return w


class YaziciSecTest(unittest.TestCase):
    def setUp(self):
        self.k = tempfile.mkdtemp(); open(os.path.join(self.k, '.env'), 'w').write('ETIKET_YAZICI_ADI=\n')
        self._env = dict(os.environ); os.environ.pop('ETIKET_YAZICI_ADI', None)
        import _ortam; self._kok = _ortam.KOK; _ortam.KOK = self.k
        import etiket_yazici as EY; self.EY = EY; self._wm = EY._win_modul
        EY._win_modul = lambda: _sahte_win32(['Microsoft Print to PDF', 'Xprinter XP-470B (Kopya 1)', 'Xprinter XP-470B', 'Kagit Yazicisi'])
        import yazicilari_listele as YL; self.YL = importlib.reload(YL)
        self._input = builtins.input

    def tearDown(self):
        builtins.input = self._input; self.EY._win_modul = self._wm
        import _ortam; _ortam.KOK = self._kok; os.environ.clear(); os.environ.update(self._env)

    def _calistir(self, *args, cevap=''):
        builtins.input = lambda *_: cevap; cikti = io.StringIO(); eski = sys.argv; sys.argv = ['x'] + list(args)
        try:
            with redirect_stdout(cikti): kod = self.YL.main()
        finally: sys.argv = eski
        return kod, cikti.getvalue()

    def test_kopya_belirsiz_ve_listede_uyari(self):
        kod, cikti = self._calistir()
        self.assertEqual(kod, 0); self.assertIn('BELIRSIZ', cikti); self.assertIn('Kopya N', cikti); self.assertIn('CEVRIMDISI', cikti)

    def test_sec_env_yazar_ve_10_doner(self):
        kod, cikti = self._calistir('--sec', cevap='3')
        self.assertEqual(kod, 10)
        import _ortam; self.assertEqual(_ortam.env_oku('ETIKET_YAZICI_ADI', self.k), 'Xprinter XP-470B')
        self.EY._win_modul = lambda: _sahte_win32(['Microsoft Print to PDF', 'Xprinter XP-470B (Kopya 1)', 'Xprinter XP-470B'])
        self.assertEqual(self.EY._win_ara()[0], 'Xprinter XP-470B')              # artik kesin eslesme: belirsizlik biter

    def test_bos_ve_gecersiz_secim_degistirmez(self):
        for c in ('', '99', 'abc'):
            kod, _ = self._calistir('--sec', cevap=c); self.assertEqual(kod, 0)
        import _ortam; self.assertEqual(_ortam.env_oku('ETIKET_YAZICI_ADI', self.k), '')


if __name__ == '__main__':
    unittest.main()
