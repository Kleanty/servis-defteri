"""Yazıcı modülü regresyon testleri (gerçek yazıcı/Windows gerekmez; pywin32 ve pyusb taklit edilir)."""
import os
import sys
import threading
import time
import types
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT / "app"))
import etiket_yazici as EY  # noqa: E402

ENV_ANAHTARLARI = ("ETIKET_YAZICI_ADI", "ETIKET_USB_ID", "ETIKET_AYGIT")


class FakeWin:
    PRINTER_ENUM_LOCAL = 2
    PRINTER_ENUM_CONNECTIONS = 4

    def __init__(self, adlar):
        self.adlar = adlar

    def EnumPrinters(self, _flags):
        return [(0, "", ad, "") for ad in self.adlar]


class PrinterTestBase(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.pop(k, None) for k in ENV_ANAHTARLARI}
        self._orig = {n: getattr(EY, n) for n in ("_WIN", "_win_modul", "_usb_modul", "_yaz", "_yaz_usb", "_yaz_win", "WIN_ZAMAN_ASIMI_SN", "_arka", "gonder")}
        EY._son_gonderim.clear()
        self.addCleanup(self._geri)

    def _geri(self):
        for k, v in self._env.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        for n, v in self._orig.items(): setattr(EY, n, v)

    def windows(self, adlar):
        EY._WIN = True
        EY._win_modul = lambda: FakeWin(adlar)
        EY._usb_modul = lambda: None


class WindowsTargetTests(PrinterTestBase):
    def test_exact_name_wins_over_partial_matches(self):
        self.windows(["Xprinter XP-DT325B", "Xprinter XP-DT325B (Copy 1)"])
        os.environ["ETIKET_YAZICI_ADI"] = "Xprinter XP-DT325B"
        self.assertEqual(EY._win_hedef(), "Xprinter XP-DT325B")

    def test_ambiguous_partial_match_is_refused_not_guessed(self):
        self.windows(["Xprinter Kasa Yazicisi", "Xprinter Mutfak Yazicisi"])
        tur, hedef, hata = EY._hedef_coz()
        self.assertIsNone(tur)
        self.assertIn("Birden fazla", hata)
        gonderilen = []
        EY._yaz_win = lambda *a: gonderilen.append(a)
        ok, mesaj = EY.gonder(b"X")
        self.assertFalse(ok)
        self.assertEqual(gonderilen, [])
        self.assertIn("Birden fazla", mesaj)

    def test_paper_printer_is_never_chosen(self):
        self.windows(["HP LaserJet 1020", "Microsoft Print to PDF"])
        tur, _, hata = EY._hedef_coz()
        self.assertIsNone(tur)
        self.assertIn("bulunamadı", hata)

    def test_status_and_send_use_the_same_decision(self):
        self.windows(["HP LaserJet 1020", "Xprinter XP-DT325B"])
        os.environ["ETIKET_YAZICI_ADI"] = "dt325"
        gonderilen = []
        EY._yaz_win = lambda ad, veri: gonderilen.append(ad)
        self.assertEqual(EY.yazici_durumu()["aygit"], "Xprinter XP-DT325B")
        ok, _ = EY.gonder(b"X")
        self.assertTrue(ok)
        self.assertEqual(gonderilen, ["Xprinter XP-DT325B"])

    def test_no_printer_status_says_missing_and_nothing_is_sent(self):
        self.windows(["HP LaserJet 1020"])
        self.assertEqual(EY.yazici_durumu()["durum"], "yok")
        EY._yaz_win = lambda *a: self.fail("yanlış yazıcıya gönderildi")
        self.assertFalse(EY.gonder(b"X")[0])


class UsbSelectionTests(PrinterTestBase):
    def test_generic_printer_class_device_is_not_auto_selected(self):
        EY._WIN = False
        yazici = types.SimpleNamespace(idVendor=0x03F0, idProduct=0x0017, bDeviceClass=0)
        usb = types.SimpleNamespace(core=types.SimpleNamespace(
            find=lambda find_all=False, **kw: ([yazici] if find_all else None)))
        EY._usb_modul = lambda: usb
        self.assertIsNone(EY._usb_bul())

    def test_selected_usb_id_missing_refuses_instead_of_falling_back_to_lp(self):
        EY._WIN = False
        EY._usb_modul = lambda: types.SimpleNamespace(core=types.SimpleNamespace(find=lambda **kw: None))
        os.environ["ETIKET_USB_ID"] = "dead:beef"
        self.assertEqual(EY.yazici_durumu()["durum"], "yok")
        EY._yaz = lambda *a: self.fail("seçili yazıcı yokken lp aygıtına yazıldı")
        ok, mesaj = EY.gonder(b"X")
        self.assertFalse(ok)
        self.assertIn("GÖNDERİLMEDİ", mesaj)

    def test_multiple_lp_devices_without_selection_refuses(self):
        EY._WIN = False
        EY._usb_modul = lambda: None
        os.environ.pop("ETIKET_USB_ID", None); os.environ.pop("ETIKET_AYGIT", None)
        gercek_glob, gercek_var = EY.glob.glob, EY.os.path.exists
        EY.glob.glob = lambda p: ["/dev/usb/lp0", "/dev/usb/lp1"] if "lp" in p else gercek_glob(p)
        EY.os.path.exists = lambda p: False if p == "/dev/etiket" else gercek_var(p)
        try:
            EY._yaz = lambda *a: self.fail("belirsiz yazıcıya yazıldı")
            self.assertEqual(EY.yazici_durumu()["durum"], "yok")
            ok, mesaj = EY.gonder(b"X")
            self.assertFalse(ok); self.assertIn("gönderilmedi", mesaj)
        finally:
            EY.glob.glob, EY.os.path.exists = gercek_glob, gercek_var

class TimeoutAndDoubleTapTests(PrinterTestBase):
    def test_timeout_blocks_new_prints_until_background_job_ends(self):
        self.windows(["Xprinter XP-DT325B"])
        EY.WIN_ZAMAN_ASIMI_SN = 0.2
        serbest = threading.Event()
        yazilan = []

        def takili(ad, veri):
            serbest.wait(5); yazilan.append(veri)

        EY._yaz_win = takili
        ok, mesaj = EY.gonder(b"BIR")
        self.assertFalse(ok)
        self.assertIn("GECİKMELİ", mesaj)
        ok2, mesaj2 = EY.gonder(b"IKI")                     # takılı iş sürerken yeni baskı başlamamalı
        self.assertFalse(ok2)
        self.assertIn("kuyruğunda takılı", mesaj2)
        serbest.set(); EY._arka.join(2)
        EY._yaz_win = lambda ad, veri: yazilan.append(veri)
        self.assertTrue(EY.gonder(b"UC")[0])
        self.assertEqual(yazilan, [b"BIR", b"UC"])          # "IKI" hiç gönderilmedi

    def test_concurrent_double_tap_prints_once(self):
        gonderilen = []

        def yavas(veri):
            time.sleep(0.3); gonderilen.append(veri); return True, "ok"

        EY.gonder = yavas
        sonuclar = []
        kapi = threading.Barrier(2)

        def tikla():
            kapi.wait(); sonuclar.append(EY.etiket_bas("34ABC123", "https://x.example/a/1")[0])

        is_parcaciklari = [threading.Thread(target=tikla) for _ in range(2)]
        for t in is_parcaciklari: t.start()
        for t in is_parcaciklari: t.join()
        self.assertEqual(sorted(sonuclar), [False, True])
        self.assertEqual(len(gonderilen), 1)

    def test_failed_print_does_not_block_retry(self):
        EY.gonder = lambda veri: (False, "yazıcı yok")
        self.assertFalse(EY.etiket_bas("34ABC123", "https://x.example/a/1")[0])
        EY.gonder = lambda veri: (True, "ok")
        self.assertTrue(EY.etiket_bas("34ABC123", "https://x.example/a/1")[0])


if __name__ == "__main__":
    unittest.main()
