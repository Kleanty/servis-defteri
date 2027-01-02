#!/usr/bin/env python3
"""İnternet ve Cloudflare tüneli izleyici. Olayları 'hareketler' tablosuna cihaz='Sistem' olarak yazar (Bildirimler sayfası); yeni tablo/şema yok.
Her kayıt "Başlık\nAçıklama" biçimindedir (açıklama isteğe bağlı). Uygulama kapalı kaldıysa açılışta bu da kaydedilir (son_calisma.txt kalp atışı).
Cloudflare tüneli kullanılıyorsa internet kesilince site dışarıdan Cloudflare'in kendi hata sayfasını (ör. 1033) gösterir;
uygulama o sayfayı değiştiremez, bu yüzden kesinti ve süresi burada kayıt altına alınır. Yerel veritabanı internetsiz de yazılır.
Ayar: BAGLANTI_IZLE_SANIYE (varsayılan 30; 0 = kapalı)."""
import os, socket, sqlite3, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HEDEFLER = (('1.1.1.1', 443), ('8.8.8.8', 443), ('9.9.9.9', 443))
ESIK = 2                                   # art arda bu kadar başarısız turdan sonra "kesildi" denir (anlık dalgalanma kayda geçmesin)


def internet_var(bagla=socket.create_connection):
    """Herhangi bir hedefe 3 sn içinde TCP bağlantısı kurulabiliyorsa True."""
    for h in HEDEFLER:
        try:
            bagla(h, timeout=3).close(); return True
        except OSError: continue
    return False


def tunel_durumu(calistir=subprocess.run):
    """cloudflared hizmeti: True çalışıyor, False durmuş, None kurulu değil / belirlenemedi."""
    try:
        if os.name == 'nt':
            r = calistir(['sc', 'query', 'Cloudflared'], capture_output=True, text=True, timeout=15)
            if r.returncode == 1060: return None                    # hizmet kurulu değil
            return 'RUNNING' in (r.stdout or '') if r.returncode == 0 else None
        r = calistir(['systemctl', 'show', 'cloudflared', '--property=LoadState,ActiveState'], capture_output=True, text=True, timeout=15)
        d = dict(s.split('=', 1) for s in (r.stdout or '').splitlines() if '=' in s)
        if r.returncode != 0 or d.get('LoadState') != 'loaded': return None
        return d.get('ActiveState') == 'active'
    except (OSError, subprocess.SubprocessError): return None


def sure_yaz(sn):
    sn = int(max(0, sn)); s, d = divmod(sn, 3600); d, sn = divmod(d, 60)
    return ('%d sa ' % s if s else '') + ('%d dk ' % d if d or s else '') + '%d sn' % sn


class Izleyici:
    """Durum makinesi: adim(internet, tunel, simdi_sn) -> yazılacak olay metinleri listesi."""
    def __init__(self):
        self.net = None; self.net_kotu = 0; self.net_bas = 0.0; self.net_ilk = 0.0
        self.tunel = None; self.tunel_kotu = 0

    def adim(self, net_ok, tunel_ok, simdi):
        olay = []
        if net_ok:
            self.net_kotu = 0
            if self.net is False:
                olay.append('İnternet bağlantısı geri geldi (kesinti %s sürdü)' % sure_yaz(simdi - self.net_bas))
            self.net = True
        else:
            self.net_kotu += 1
            if self.net_kotu == 1: self.net_ilk = simdi                   # kesintinin ilk fark edildiği an (süre buradan sayılır)
            if self.net_kotu >= ESIK and self.net is not False:
                self.net = False; self.net_bas = self.net_ilk
                olay.append('İnternet bağlantısı kesildi\nBilgisayar dışarıya ulaşamıyor; alan adıyla açılan site bu sırada hata verir (ör. Cloudflare 1033).')
        if tunel_ok is None: return olay
        if tunel_ok:
            self.tunel_kotu = 0
            if self.tunel is False: olay.append('Cloudflare tüneli tekrar çalışıyor')
            self.tunel = True
        else:
            self.tunel_kotu += 1
            if self.tunel_kotu >= ESIK and self.tunel is not False:
                ilk = self.tunel is None; self.tunel = False
                olay.append('Cloudflare tüneli çalışmıyor\nAlan adıyla açılan site Cloudflare hata sayfası (ör. 1033) gösterir%s.' % ('; uygulama açıldığında da durmuştu' if ilk else ''))
        return olay


def hareket_yaz(db_yolu, zaman, olay):
    try:
        c = sqlite3.connect(db_yolu, timeout=10)
        try:
            c.execute("INSERT INTO hareketler(zaman,cihaz_id,cihaz,ip,olay) VALUES(?,NULL,'Sistem','-',?)", (zaman, olay[:300])); c.commit()
        finally: c.close()
    except sqlite3.Error as e:
        print('Bağlantı izleyici kayıt yazamadı:', e, file=sys.stderr, flush=True)


KALP_DOSYASI = 'son_calisma.txt'
KAPALI_ESIK = 180                          # bu kadar saniyeden uzun süre hiç kalp atışı yoksa "kapalıydı" yazılır (kısa yeniden başlatmalar sayılmaz)


def kalp_yaz(db_yolu, now_fn, saat=time.time):
    """Çalıştığını dosyaya yazar: 'epoch|yerel zaman'. Yazılamazsa sessiz geçer."""
    yol = os.path.join(os.path.dirname(db_yolu), KALP_DOSYASI)
    try:
        gecici = yol + '.tmp'
        with open(gecici, 'w', encoding='utf-8') as f: f.write('%.0f|%s' % (saat(), now_fn()))
        os.replace(gecici, yol)
    except OSError: pass


def _kisa(z, ref):
    """'2027-01-01 07:45:10' -> '07:45' (ref ile aynı günse) ya da '31.12 23:50'."""
    return z[11:16] if z[:10] == ref[:10] else '%s.%s %s' % (z[8:10], z[5:7], z[11:16])


def kapali_kaldi_mi(db_yolu, now_fn, saat=time.time, esik=KAPALI_ESIK):
    """Açılışta önceki kalp atışına bakar; uzun boşluk varsa yazılacak olay metnini, yoksa None döner."""
    yol = os.path.join(os.path.dirname(db_yolu), KALP_DOSYASI)
    try:
        with open(yol, encoding='utf-8') as f: ep, z = f.read().strip().split('|', 1)
        fark = saat() - float(ep)
    except (OSError, ValueError): return None                   # ilk kurulum / dosya yok / bozuk
    if fark <= esik: return None
    return kapali_metni(z, now_fn(), fark)


def kapali_metni(z, simdi, fark):
    return 'Uygulama kapalıydı: %s ile %s arası (%s)\nBilgisayar kapanmış ya da uykuya geçmiş, elektrik gitmiş veya uygulama durmuş olabilir.' % (_kisa(z, simdi), _kisa(simdi, z), sure_yaz(fark))


def dongu(now_fn, db_yolu, aralik=30, dur=None, internet=internet_var, tunel=tunel_durumu, bekle=time.sleep, saat=time.time, yaz=hareket_yaz):
    """Sonsuz döngü (daemon thread); aralik<=0 ise hiç çalışmaz. dur: threading.Event (testler için)."""
    if aralik <= 0: return
    iz = Izleyici()
    esik = max(KAPALI_ESIK, 3 * aralik)
    son = None                    # son turun (saat, yerel zaman) değeri; bellekte tutulur (kalp dosyası yazılamasa da yanlış kayıt birikmez)
    try:
        o = kapali_kaldi_mi(db_yolu, now_fn, saat, esik)
        if o: yaz(db_yolu, now_fn(), o)
    except Exception as e:                              # noqa: BLE001
        print('Bağlantı izleyici hatası:', e, file=sys.stderr, flush=True)
    while not (dur and dur.is_set()):
        try:
            simdi, z = saat(), now_fn()
            if son and simdi - son[0] > esik: yaz(db_yolu, z, kapali_metni(son[1], z, simdi - son[0]))     # uyku / hazırda bekletme sonrası uyanış
            son = (simdi, z)
            kalp_yaz(db_yolu, now_fn, saat)
            for o in iz.adim(internet(), tunel(), saat()): yaz(db_yolu, now_fn(), o)
        except Exception as e:                          # noqa: BLE001 - izleyici hiçbir durumda uygulamayı etkilemesin
            print('Bağlantı izleyici hatası:', e, file=sys.stderr, flush=True)
        bekle(aralik)


def baslat(now_fn, db_yolu, aralik):
    t = threading.Thread(target=dongu, args=(now_fn, db_yolu, aralik), daemon=True); t.start(); return t
