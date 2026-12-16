from datetime import datetime, timedelta

GUN_AD = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz']


def istatistik_verileri(db, simdi, bekleyen_gun, bakim_gun, hatirlatma_bekleme, bakim_anahtar, fold, donem='7'):
    bugun = simdi.strftime('%Y-%m-%d')
    yarin = (simdi.date() + timedelta(days=1)).strftime('%Y-%m-%d')
    gelen = db.execute(
        'SELECT COUNT(*) FROM is_emirleri WHERE gelis_at>=? AND gelis_at<?',
        (bugun, yarin),
    ).fetchone()[0]
    tamam = db.execute(
        "SELECT COUNT(*) FROM is_emirleri WHERE durum='Tamamlandı' AND gidis_at>=? AND gidis_at<?",
        (bugun, yarin),
    ).fetchone()[0]
    acik = {
        row['durum']: row['n']
        for row in db.execute(
            "SELECT durum,COUNT(*) n FROM is_emirleri WHERE durum!='Tamamlandı' GROUP BY durum"
        )
    }

    if donem not in ('bugun', '7', '30', 'ay'):
        donem = '7'
    bas = {
        'bugun': simdi,
        '7': simdi - timedelta(days=6),
        '30': simdi - timedelta(days=29),
        'ay': simdi.replace(day=1),
    }[donem]
    bas_s = bas.strftime('%Y-%m-%d')
    gelen_gun = {
        row['d']: row['n']
        for row in db.execute(
            'SELECT substr(gelis_at,1,10) d,COUNT(*) n FROM is_emirleri '
            'WHERE gelis_at>=? AND gelis_at<? GROUP BY d',
            (bas_s, yarin),
        )
    }
    tamam_gun = {
        row['d']: row['n']
        for row in db.execute(
            "SELECT substr(gidis_at,1,10) d,COUNT(*) n FROM is_emirleri "
            "WHERE durum='Tamamlandı' AND gidis_at>=? AND gidis_at<? GROUP BY d",
            (bas_s, yarin),
        )
    }
    gunler = []
    date = simdi.date()
    while date >= bas.date():
        key = date.strftime('%Y-%m-%d')
        gunler.append({
            'tarih': date.strftime('%d.%m'),
            'gun': GUN_AD[date.weekday()],
            'gelen': gelen_gun.get(key, 0),
            'tamam': tamam_gun.get(key, 0),
            'bugun': key == bugun,
        })
        date -= timedelta(days=1)
    max_count = max([row['gelen'] for row in gunler] + [row['tamam'] for row in gunler] + [1])

    bekleyen_son_tarih = (simdi - timedelta(days=bekleyen_gun - 1)).strftime('%Y-%m-%d')
    bekleyen = [
        dict(row, gun=(simdi.date() - datetime.strptime(row['gelis_at'][:10], '%Y-%m-%d').date()).days)
        for row in db.execute(
            "SELECT i.id,i.durum,i.gelis_at,i.gelis_nedeni,i.yapilan_islem,a.plaka,m.ad_soyad,m.telefon "
            "FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id "
            "JOIN musteriler m ON m.id=a.musteri_id "
            "WHERE i.durum='Devam Ediyor' AND i.gelis_at<? ORDER BY i.gelis_at",
            (bekleyen_son_tarih,),
        )
    ]

    last_maintenance = {}
    maintenance_text = {}      # aynı işlem metni binlerce iş emrinde tekrar eder: katlama/anahtar taraması metin başına bir kez yapılır (sonuç aynı, çok daha hızlı)
    for row in db.execute(
        'SELECT arac_id,gelis_at,gelis_nedeni,yapilan_islem '
        'FROM is_emirleri WHERE gelis_at IS NOT NULL'
    ):
        raw = (row['gelis_nedeni'] or '') + ' ' + (row['yapilan_islem'] or '')
        is_maintenance = maintenance_text.get(raw)
        if is_maintenance is None:
            text = fold(raw)
            is_maintenance = maintenance_text[raw] = any(keyword in text for keyword in bakim_anahtar)
        if is_maintenance and row['gelis_at'] > last_maintenance.get(row['arac_id'], ''):
            last_maintenance[row['arac_id']] = row['gelis_at']

    maintenance_threshold = (simdi - timedelta(days=bakim_gun)).strftime('%Y-%m-%d %H:%M:%S')
    reminder_threshold = (simdi - timedelta(days=hatirlatma_bekleme)).strftime('%Y-%m-%d %H:%M:%S')
    open_vehicles = {
        row[0]
        for row in db.execute("SELECT DISTINCT arac_id FROM is_emirleri WHERE durum!='Tamamlandı'")
    }
    candidates = sorted(
        (
            (vehicle_id, date)
            for vehicle_id, date in last_maintenance.items()
            if date < maintenance_threshold and vehicle_id not in open_vehicles
        ),
        key=lambda item: item[1],
    )
    vehicle_info = {}
    for offset in range(0, len(candidates), 500):
        ids = [vehicle_id for vehicle_id, _ in candidates[offset:offset + 500]]
        if not ids:
            continue
        placeholders = ','.join('?' for _ in ids)
        rows = db.execute(
            'SELECT a.id,a.plaka,a.marka,a.model,a.hatirlatma_at,m.ad_soyad,m.telefon '
            'FROM araclar a JOIN musteriler m ON m.id=a.musteri_id '
            f'WHERE a.id IN ({placeholders})',
            ids,
        )
        vehicle_info.update((row['id'], row) for row in rows)

    maintenance = []
    for vehicle_id, date in candidates:
        vehicle = vehicle_info.get(vehicle_id)
        if not vehicle or (vehicle['hatirlatma_at'] and vehicle['hatirlatma_at'] >= reminder_threshold):
            continue
        days = (simdi.date() - datetime.strptime(date[:10], '%Y-%m-%d').date()).days
        maintenance.append(dict(vehicle, son=date[:10], ay=days // 30))

    totals = [
        db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
        for table in ('musteriler', 'araclar', 'is_emirleri')
    ]
    return {
        'toplam': totals,
        'gelen': gelen,
        'tamam': tamam,
        'acik': acik,
        'acik_toplam': sum(acik.values()),
        'donem': donem,
        'gunler': gunler,
        'mx': max_count,
        'd_gelen': sum(row['gelen'] for row in gunler),
        'd_tamam': sum(row['tamam'] for row in gunler),
        'bekleyen': bekleyen,
        'bekleyen_gun': bekleyen_gun,
        'bakim': maintenance[:100],
        'bakim_ay': bakim_gun // 30,
    }
