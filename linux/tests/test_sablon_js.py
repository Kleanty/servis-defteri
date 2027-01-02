"""Şablonlardaki satır içi <script> blokları sözdizimi hatası içermemeli (tek hata tüm sayfayı çalışmaz yapar:
ör. tek tırnaklı dize içinde kesme işareti). Jinja işaretleri atılıp `node` ile denetlenir; node yoksa atlanır."""
import glob, os, re, shutil, subprocess, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(shutil.which('node'), 'node yok')
class SablonJs(unittest.TestCase):
    def test_tum_satir_ici_betikler_gecerli(self):
        hatalar = []
        for yol in sorted(glob.glob(os.path.join(KOK, 'app', 'templates', '*.html'))):
            with open(yol, encoding='utf-8') as f: h = f.read()
            for i, m in enumerate(re.finditer(r'<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>', h, re.S | re.I)):
                if 'json' in m.group(1).lower(): continue                      # type="application/json" vb.
                js = re.sub(r'\{#.*?#\}', '', m.group(2), flags=re.S)
                js = re.sub(r'\{%.*?%\}', '', js, flags=re.S)
                js = re.sub(r'\{\{.*?\}\}', '0', js, flags=re.S)
                with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as t: t.write(js)
                try:
                    r = subprocess.run(['node', '--check', t.name], capture_output=True, text=True, timeout=30)
                    if r.returncode: hatalar.append('%s (betik %d): %s' % (os.path.basename(yol), i, (r.stderr.strip().splitlines() or ['?'])[-1]))
                finally: os.unlink(t.name)
        self.assertEqual(hatalar, [], '\n'.join(hatalar))


if __name__ == '__main__': unittest.main()
