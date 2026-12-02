#!/usr/bin/env python3
"""Başlatmadan önce .env ayarlarını denetler (Linux'ta systemd ExecStartPre, ayrıca elle: python scripts/ayar_kontrol.py).
Geçersiz PORT -> açık hata ve çıkış kodu 78 (systemd bunu yeniden başlatma döngüsüne sokmaz). Geçersiz sayısal ayarlar -> uyarı, varsayılan kullanılır."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import KOK, env_yukle, utf8_cikti


def main():
    utf8_cikti(); os.chdir(KOK); sys.path.insert(0, os.path.join(KOK, 'app')); env_yukle()
    import config
    port, hata = config.port_oku()
    if hata:
        print('HATA: ' + hata, flush=True); return 78
    db = os.path.join(KOK, 'data', 'servis.db')
    if os.path.exists(db):                  # bozuk veritabanı: açık mesaj, yeniden deneme döngüsü yok
        import sqlite3
        try:
            c = sqlite3.connect(db, timeout=10)
            try: sonuc = c.execute('PRAGMA quick_check(1)').fetchone()[0]
            finally: c.close()
        except sqlite3.DatabaseError as e: sonuc = str(e)
        if sonuc != 'ok':
            print('HATA: ' + 'Veritabanı dosyası (data/servis.db) bozuk görünüyor: %s. Servis BAŞLATILMADI; dosyaya dokunulmadı. Çözüm: yedekten geri yükle (Windows: SERVIS-DEFTERI.bat > 5, Linux: ./servis geri-yukle).' % sonuc, flush=True); return 78
    config.env_sayi('ENTEGRASYON_KM_TOLERANS', 50, 0, 100000, tam=True); config.env_sayi('ENTEGRASYON_GUN_ARALIGI', 5.0, 0, 3650)
    for ad in ('ETIKET_X_OFFSET', 'ETIKET_Y_OFFSET', 'ETIKET_GAP_MM', 'ETIKET_YON', 'ETIKET_YOGUNLUK', 'NUMARA_X_OFFSET', 'NUMARA_Y_OFFSET'): config.env_sayi(ad, 0, -1000, 1000, tam=True)
    print('Ayarlar tamam: port %d%s' % (port, (' (%d uyarı, yukarıda)' % len(config.AYAR_UYARILARI)) if config.AYAR_UYARILARI else ''), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
