#!/usr/bin/env python3
"""Uygulamayı .env ayarlarıyla başlatır (Windows'ta SERVIS-DEFTERI.bat ve otomatik başlatma, Linux'ta `./servis calistir` — servis kurmadan ön planda denemek için — bunu çalıştırır).
Çökerse 5 saniye sonra kendini yeniden başlatır; her açılışta bir yedek alır.
.env:  DINLE_PORT (varsayılan 5000)   DINLE_ADRES (varsayılan 127.0.0.1; yerel ağdan erişim için 0.0.0.0)"""
import os, sys, time, traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, env_yukle, utf8_cikti


def cikti_ayarla():
    os.makedirs(os.path.join(KOK, 'data'), exist_ok=True)
    if sys.stdout is None or sys.stderr is None:       # pythonw.exe (pencere yok): çıktıyı dosyaya al
        yol = os.path.join(KOK, 'data', 'sunucu.log')
        if os.path.exists(yol) and os.path.getsize(yol) > 1_000_000: os.remove(yol)
        sys.stdout = sys.stderr = open(yol, 'a', encoding='utf-8', buffering=1)
    else:
        utf8_cikti()


def main():
    os.chdir(KOK); sys.path.insert(0, os.path.join(KOK, 'app'))
    cikti_ayarla(); env_yukle()
    host = os.environ.get('DINLE_ADRES', '127.0.0.1').strip() or '127.0.0.1'
    from waitress import serve
    import sqlite3
    try:
        import app as A
    except sqlite3.DatabaseError as e:      # bozuk/okunamayan veritabanı: anlaşılmaz iz yerine çözümü söyle, tekrar deneme (78)
        print('HATA: ' + 'Veritabanı dosyası (data/servis.db) bozuk görünüyor: %s. Servis BAŞLATILMADI; dosyaya dokunulmadı. Çözüm: yedekten geri yükle (Windows: SERVIS-DEFTERI.bat > 5, Linux: ./servis geri-yukle).' % e, flush=True); sys.exit(78)
    from config import port_oku, env_sayi, DB_PATH
    port, port_hata = port_oku()
    if port_hata:                           # geçersiz port: tekrar tekrar deneme, açıkça söyle ve çık (78 = yapılandırma hatası)
        print('HATA: ' + port_hata, flush=True); sys.exit(78)
    try:
        import threading, yedek
        y = yedek.al(harici=False); print('Açılış yedeği:', y or 'veritabanı henüz yok', flush=True)
        threading.Thread(target=yedek.duzenli, daemon=True).start()      # USB/Drive kopyası açılışı yavaşlatmasın: arka planda
    except Exception as e:                  # noqa: BLE001 - yedek hatası açılışı engellemesin
        print('Açılış yedeği alınamadı:', e, flush=True)
    try:
        import baglanti_izle                # internet/Cloudflare tüneli kesintilerini Hareketler sayfasına yazar (0 = kapalı)
        baglanti_izle.baslat(A.now, DB_PATH, env_sayi('BAGLANTI_IZLE_SANIYE', 30, 0, 3600, tam=True))
    except Exception as e:                  # noqa: BLE001 - izleyici açılışı engellemesin
        print('Bağlantı izleyici başlatılamadı:', e, flush=True)
    print('Servis Defteri %s:%s adresinde çalışıyor (durdurmak: Ctrl+C)' % (host, port), flush=True)
    bekleme = env_sayi('SERVIS_BASLATMA_BEKLEME', 5, 0, 300)      # yeniden denemeler arası saniye (yalnızca testler değiştirir)
    deneme = 0
    while True:
        basla = time.time()
        try:
            if sys.platform == 'win32':     # Windows'ta SO_REUSEADDR başka programın portunu paylaşmaya izin verir: önce özel bağlanmayı dene
                import socket
                _k = socket.socket()
                try:
                    _k.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1); _k.bind((host, port))
                finally: _k.close()
            serve(A.app, host=host, port=port, threads=4, max_request_body_size=1048576, clear_untrusted_proxy_headers=False)   # vekil başlıklarını (X-Forwarded-*) uygulamaya ilet; güvenilirliği uygulama denetler
            return
        except KeyboardInterrupt:
            return
        except Exception as e:              # noqa: BLE001 - port meşgul vb.: sınırlı sayıda bekleyip yeniden dene, sonra açık hatayla çık
            traceback.print_exc()
            try:
                from _ortam import hata_kaydet; hata_kaydet('sunucu', 'Sunucu başlatılamadı/düştü: ' + traceback.format_exc())
            except Exception: pass          # noqa: BLE001
            if time.time() - basla > 60: deneme = 0          # uzun süre çalışıp sonra düştüyse sayaç sıfırlanır
            deneme += 1
            if getattr(e, 'errno', None) in (98, 10048, 10013): print('HATA: %s portu başka bir program tarafından kullanılıyor (Servis Defteri başka bir pencerede/serviste açık olabilir).' % port, flush=True)
            if deneme >= 6:
                print('HATA: sunucu 6 denemede de başlatılamadı, vazgeçildi. Nedeni yukarıdaki kayıtta. Düzeltip tekrar başlat.', flush=True); sys.exit(1)
            print('%g saniye sonra yeniden denenecek (%d/6)…' % (bekleme, deneme), flush=True); time.sleep(bekleme)


if __name__ == '__main__':
    main()
