import os
import secrets
import sqlite3
import time
from datetime import timedelta

from flask import current_app, g

from time_utils import local_now

_TR_KATLA=str.maketrans('İıŞşÇçĞğÖöÜü','IiSsCcGgOoUu')
def _trf(t): return str(t or '').translate(_TR_KATLA).lower()

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DATABASE'], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
        g.db.execute('PRAGMA synchronous=FULL')
        g.db.create_function('TRF',1,_trf,deterministic=True)     # arama için: küçük harf + Türkçe harf duyarsız (Ç=c, İ=i...)
    return g.db


def close_db(error=None):
    db = g.pop('db', None)
    if db:
        db.close()


def _add_column(connection, table, column):
    try:
        connection.execute(f'ALTER TABLE {table} ADD COLUMN {column}')
    except sqlite3.OperationalError as error:
        if 'duplicate column' not in str(error).lower():
            raise


def _script(connection, text):
    """executescript yerine: açık bir transaction'ı sessizce COMMIT etmesin diye ifadeleri tek tek çalıştırır."""
    tampon = ''
    for satir in text.splitlines(True):
        tampon += satir
        if sqlite3.complete_statement(tampon):
            connection.execute(tampon); tampon = ''
    if tampon.strip():
        connection.execute(tampon)


# Şema sürümü (PRAGMA user_version). KURAL: bir sürüm tabloya sütun/tablo/indeks ekliyor ya da mevcut kayıtları UPDATE ile değiştiriyorsa
# bu sayıyı 1 artır. Otomatik güncelleyici, güncelleme başarısız olup geri alınırken bu sayı değişmişse veritabanını da
# güncelleme öncesi yedeğe döndürür; sayı artmazsa eski kod yeni şemayla çalışmaya devam eder.
SEMA_SURUMU = 3


def init_db(db_path, backup_dir, cop_days, now, tr_upper, temiz_plaka):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    os.makedirs(backup_dir, exist_ok=True)
    # isolation_level=None: transaction'ı BİZ yönetiriz. BEGIN IMMEDIATE tüm göçü tek atomik işlem yapar ve aynı anda başlayan
    # ikinci süreci (yeniden başlatma, betik) sırada bekletir (timeout=30): çakışan/yarım migration olmaz.
    connection = sqlite3.connect(db_path, timeout=30, isolation_level=None)
    try:
        # WAL'a geçiş kilit ister ve aynı anda başlayan başka süreç varsa "database is locked" ile ANINDA düşebilir
        # (SQLite bu pragma'da bekleme süresini her durumda uygulamaz). Kısa aralıklarla yeniden denenir; başka hata aynen yükselir.
        for deneme in range(120):
            try: connection.execute('PRAGMA journal_mode=WAL'); break
            except sqlite3.OperationalError as e:
                if deneme == 119 or not any(k in str(e).lower() for k in ('locked', 'busy')): raise
                time.sleep(0.25)
        connection.execute('BEGIN IMMEDIATE')
        _script(connection, '''CREATE TABLE IF NOT EXISTS musteriler(id INTEGER PRIMARY KEY AUTOINCREMENT,ad_soyad TEXT NOT NULL,telefon TEXT,eposta TEXT,adres TEXT,notlar TEXT);
        CREATE TABLE IF NOT EXISTS araclar(id INTEGER PRIMARY KEY AUTOINCREMENT,musteri_id INTEGER NOT NULL,plaka TEXT NOT NULL UNIQUE,marka TEXT,model TEXT,model_yili INTEGER,kilometre INTEGER,yakit_tipi TEXT,sanziman TEXT,renk TEXT,lpg_durumu INTEGER NOT NULL DEFAULT 0,notlar TEXT,FOREIGN KEY(musteri_id) REFERENCES musteriler(id));
        CREATE TABLE IF NOT EXISTS is_emirleri(id INTEGER PRIMARY KEY AUTOINCREMENT,arac_id INTEGER NOT NULL,tarih TEXT NOT NULL,gelis_nedeni TEXT,durum TEXT NOT NULL DEFAULT 'Beklemede',notlar TEXT,FOREIGN KEY(arac_id) REFERENCES araclar(id));''')
        connection.execute('CREATE TABLE IF NOT EXISTS cop(id INTEGER PRIMARY KEY AUTOINCREMENT,tablo TEXT NOT NULL,kayit_id INTEGER,ozet TEXT,veri TEXT NOT NULL,silindi_at TEXT NOT NULL)')
        connection.execute('CREATE TABLE IF NOT EXISTS entegrasyon_kayit(kayit_no TEXT PRIMARY KEY,is_emri_id INTEGER,arac_id INTEGER,yeni_arac INTEGER NOT NULL DEFAULT 0,durum TEXT,neden TEXT,olusturuldu_at TEXT,veri TEXT)')
        connection.execute('CREATE TABLE IF NOT EXISTS islem_gecmisi(id INTEGER PRIMARY KEY AUTOINCREMENT,is_emri_id INTEGER NOT NULL,zaman TEXT NOT NULL,kaynak TEXT,kayit_no TEXT,eski TEXT,yeni TEXT)')
        connection.execute('CREATE INDEX IF NOT EXISTS ix_islem_gecmisi_is ON islem_gecmisi(is_emri_id,id)')
        connection.execute('CREATE TABLE IF NOT EXISTS entegrasyon_hata(id INTEGER PRIMARY KEY AUTOINCREMENT,zaman TEXT,kayit_no TEXT,hata TEXT,govde TEXT)')
        connection.execute('CREATE TABLE IF NOT EXISTS qr_link(id INTEGER PRIMARY KEY AUTOINCREMENT,ad TEXT NOT NULL,url TEXT NOT NULL,olusturuldu_at TEXT)')
        connection.execute('CREATE TABLE IF NOT EXISTS ozel_islem(id INTEGER PRIMARY KEY AUTOINCREMENT,ad TEXT NOT NULL UNIQUE COLLATE NOCASE,olusturuldu_at TEXT)')
        connection.execute('CREATE TABLE IF NOT EXISTS cihazlar(id INTEGER PRIMARY KEY AUTOINCREMENT,ad TEXT NOT NULL,kod TEXT NOT NULL,olusturuldu_at TEXT,son_gorulme_at TEXT)')
        connection.execute('CREATE TABLE IF NOT EXISTS hareketler(id INTEGER PRIMARY KEY AUTOINCREMENT,zaman TEXT NOT NULL,cihaz_id INTEGER,cihaz TEXT,ip TEXT,olay TEXT NOT NULL)')
        connection.execute('CREATE INDEX IF NOT EXISTS ix_hareketler_zaman ON hareketler(zaman)')
        connection.execute('CREATE TABLE IF NOT EXISTS giris_deneme(ip TEXT NOT NULL,zaman REAL NOT NULL)')
        connection.execute('CREATE INDEX IF NOT EXISTS ix_giris_deneme ON giris_deneme(ip,zaman)')
        connection.execute('DELETE FROM cop WHERE silindi_at<?', ((local_now() - timedelta(days=cop_days)).strftime('%Y-%m-%d %H:%M:%S'),))
        for column in ('ziyaret_no TEXT', 'belge_turu TEXT', 'belge_durumu TEXT', 'belge_tarihi TEXT', 'belge_surumu INTEGER', 'guncellendi_at TEXT'):
            _add_column(connection, 'entegrasyon_kayit', column)
        connection.execute('CREATE INDEX IF NOT EXISTS ix_entegrasyon_ziyaret ON entegrasyon_kayit(ziyaret_no)')
        connection.execute('CREATE INDEX IF NOT EXISTS ix_entegrasyon_durum ON entegrasyon_kayit(durum,olusturuldu_at)')
        for column in ('olusturuldu_at TEXT', 'guncellendi_at TEXT'):
            _add_column(connection, 'musteriler', column)
        for column in ('qr_token TEXT', 'olusturuldu_at TEXT', 'guncellendi_at TEXT', 'hatirlatma_at TEXT'):
            _add_column(connection, 'araclar', column)
        for column in ('gelis_at TEXT', 'giris_km INTEGER', 'gidis_at TEXT', 'olusturuldu_at TEXT', 'guncellendi_at TEXT', 'yapilan_islem TEXT', 'kaynak TEXT', 'hasar TEXT'):
            _add_column(connection, 'is_emirleri', column)
        connection.execute("UPDATE musteriler SET olusturuldu_at=COALESCE(olusturuldu_at,?) , guncellendi_at=COALESCE(guncellendi_at,?)", (now(), now()))
        rows = connection.execute("SELECT id FROM araclar WHERE qr_token IS NULL OR qr_token=''").fetchall()
        for (row_id,) in rows:
            connection.execute('UPDATE araclar SET qr_token=?,olusturuldu_at=COALESCE(olusturuldu_at,?),guncellendi_at=COALESCE(guncellendi_at,?) WHERE id=?', (secrets.token_urlsafe(18), now(), now(), row_id))
        connection.execute("UPDATE araclar SET olusturuldu_at=COALESCE(olusturuldu_at,?),guncellendi_at=COALESCE(guncellendi_at,?)", (now(), now()))
        connection.execute("UPDATE is_emirleri SET gelis_at=COALESCE(gelis_at,tarih||' 09:00:00'),olusturuldu_at=COALESCE(olusturuldu_at,tarih||' 09:00:00'),guncellendi_at=COALESCE(guncellendi_at,olusturuldu_at)")
        connection.execute("UPDATE araclar SET yakit_tipi='Benzin + LPG' WHERE lpg_durumu=1 AND (yakit_tipi IS NULL OR yakit_tipi='' OR lower(yakit_tipi) IN ('benzin','benzinli','lpg'))")
        connection.execute("UPDATE araclar SET yakit_tipi='Dizel' WHERE lower(yakit_tipi) IN ('dizel','diesel','motorin')")
        connection.execute("UPDATE araclar SET yakit_tipi='Benzin' WHERE lower(yakit_tipi) IN ('benzin','benzinli')")
        connection.execute("UPDATE araclar SET sanziman='Manuel' WHERE lower(sanziman) IN ('manuel','düz','duz','mekanik','manual')")
        connection.execute("UPDATE araclar SET sanziman='Otomatik' WHERE lower(sanziman) IN ('otomatik','oto','automatic')")
        if connection.execute('PRAGMA user_version').fetchone()[0] < SEMA_SURUMU:
            connection.execute('PRAGMA user_version=%d' % SEMA_SURUMU)
        for row_id, name in connection.execute('SELECT id,ad_soyad FROM musteriler').fetchall():
            normalized = tr_upper(name)
            if normalized and normalized != name:
                connection.execute('UPDATE musteriler SET ad_soyad=? WHERE id=?', (normalized, row_id))
        existing_plates = {row[1] for row in connection.execute('SELECT id,plaka FROM araclar')}
        for row_id, plate in connection.execute('SELECT id,plaka FROM araclar').fetchall():
            normalized = temiz_plaka(plate)
            if normalized and normalized != plate and normalized not in existing_plates:
                connection.execute('UPDATE araclar SET plaka=? WHERE id=?', (normalized, row_id))
                existing_plates.add(normalized)
        _script(connection, '''CREATE INDEX IF NOT EXISTS ix_araclar_qr ON araclar(qr_token);
        CREATE INDEX IF NOT EXISTS ix_araclar_musteri ON araclar(musteri_id);
        CREATE INDEX IF NOT EXISTS ix_is_arac ON is_emirleri(arac_id,id);
        CREATE INDEX IF NOT EXISTS ix_is_durum ON is_emirleri(durum);
        CREATE INDEX IF NOT EXISTS ix_is_gelis ON is_emirleri(gelis_at);
        CREATE INDEX IF NOT EXISTS ix_is_gidis ON is_emirleri(gidis_at);''')
        connection.commit()
    except BaseException:
        if connection.in_transaction:
            connection.rollback()                 # yarım kalan göç hiçbir iz bırakmaz
        raise
    finally:
        connection.close()
