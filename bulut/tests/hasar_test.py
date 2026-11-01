# Hasar haritası testleri.
import os,re,sys,json,shutil,tempfile
os.environ['FORCE_HTTPS_COOKIE']='0'
d=tempfile.mkdtemp(); shutil.copytree(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),d+'/a',ignore=shutil.ignore_patterns('data','__pycache__')); os.chdir(d+'/a'); sys.path.insert(0,'.'); sys.path.insert(0,'yazdirma_ajani')
import app as A; A.app.config['CIHAZ_KAPISI']=False
ok=fail=0
def k(ad,c):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print('BAŞARISIZ:',ad)
R={'REMOTE_ADDR':'127.0.0.1'}; c=A.app.test_client()
def tok(y='/login'): return re.search(r'name="csrf_token" value="([^"]+)"',c.get(y,environ_overrides=R).get_data(as_text=True)).group(1)
IDD,_=A.dukkan_olustur('deneme-oto','Deneme Oto',sifre='Hasar-Sifre-12',gecici=False)
c.post('/login',data={'csrf_token':tok(),'kullanici':'deneme-oto','sifre':'Hasar-Sifre-12'},environ_overrides=R)
def db():
    x=A.sqlite3.connect(A.db_yolu(IDD)); x.row_factory=A.sqlite3.Row; return x
# Hasar haritası: doğrulama, kaydetme, düzenleme, görünürlük (usta görür, herkese açık QR sayfası görmez), CSV, XSS.
def hizli(plaka,km,hasar=None):
    v={'csrf_token':tok('/panel'),'plaka':plaka,'giris_km':str(km),'gelis_nedeni':'Bakım'}
    if hasar is not None: v['hasar']=hasar
    return c.post('/is-emirleri/hizli',data=v,environ_overrides=R)
def satir(plaka): return db().execute("SELECT i.id,i.hasar FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE a.plaka=? ORDER BY i.id DESC",(plaka,)).fetchone()
def js(x): return json.dumps(x,ensure_ascii=False)
# 1) parça listesi ve doğrulama
k('19 parça tanımlı (15 gövde + 4 far)',len(A.HASAR_PARCALAR)==19 and len({p[0] for p in A.HASAR_PARCALAR})==19)
k('far parçaları var',all(x in A.HASAR_ETIKET for x in ('sol_on_far','sag_on_far','sol_arka_far','sag_arka_far')))
T=A.hasar_temizle
k('geçerli kayıt korunur',json.loads(T(js({'kaput':['gocuk','orta']})))=={'kaput':['gocuk','orta']})
k('bilinmeyen parça atılır',T(js({'uzay':['gocuk','orta']})) is None)
k('bilinmeyen tür/şiddet atılır',T(js({'kaput':['yanik','orta'],'tavan':['cizik','felaket']})) is None)
k('bozuk biçim atılır',T(js({'kaput':'gocuk'})) is None and T(js({'kaput':['gocuk']})) is None and T('[1,2]') is None and T('{bozuk') is None)
k('boş ve None hasarsız sayılır',T('') is None and T(None) is None and T('{}') is None)
k('aşırı büyük girdi reddedilir',T(js({'kaput':['gocuk','orta']})+' '*5000) is None)
k('sıra sabit (anahtar sırası parça sırasıdır)',list(json.loads(T(js({'tavan':['cizik','hafif'],'kaput':['gocuk','agir']}))))==['kaput','tavan'])
k('hasar_liste: bozuk veritabanı değeri hata vermez',A.hasar_liste('{bozuk')==[] and A.hasar_liste(None)==[] and A.hasar_liste('[1]')==[])
k('hasar_ozet okunur metin üretir','Kaput' in A.hasar_ozet(js({'kaput':['gocuk','orta']})) and 'göçük' in A.hasar_ozet(js({'kaput':['gocuk','orta']})))
# 2) veritabanı sütunu
k('is_emirleri.hasar sütunu var',any(r[1]=='hasar' for r in db().execute('PRAGMA table_info(is_emirleri)')))
x=db(); x.execute('ALTER TABLE is_emirleri DROP COLUMN hasar'); x.commit(); x.close(); A.init_db(A.db_yolu(IDD),A.dukkan_getir(IDD)['kod'])
k('eski veritabanına hasar sütunu açılışta kendiliğinden eklenir',any(r[1]=='hasar' for r in db().execute('PRAGMA table_info(is_emirleri)')))
# 3) yeni iş emri: hasarlı / hasarsız / geçersiz
hizli('06HAS001',1000,js({'kaput':['gocuk','orta'],'sol_on_far':['kirik','agir']}))
r=satir('06HAS001'); k('iş emri hasarla kaydedilir',r and json.loads(r['hasar'])=={'kaput':['gocuk','orta'],'sol_on_far':['kirik','agir']})
hizli('06HAS002',1000)
r=satir('06HAS002'); k('hasar girilmezse boş kalır (zorunlu değil)',r and r['hasar'] is None)
hizli('06HAS003',1000,js({'<script>alert(1)</script>':['gocuk','orta'],'kaput':['<b>','orta']}))
r=satir('06HAS003'); k('kötü niyetli içerik kaydedilmez',r and r['hasar'] is None)
# 4) düzenleme: sonradan eklenir, değiştirilir, silinir
ie=satir('06HAS002')['id']
def duzenle(ie,hasar):
    sayfa=c.get(f'/is-emirleri/duzenle/{ie}',environ_overrides=R).get_data(as_text=True)
    v={'csrf_token':re.search(r'name="csrf_token" value="([^"]+)"',sayfa).group(1),'arac_id':re.search(r'<option value="(\d+)" selected',sayfa).group(1),'giris_km':'1000','durum':'Devam Ediyor','gelis_nedeni':'Bakım','hasar':hasar}
    return c.post(f'/is-emirleri/duzenle/{ie}',data=v,environ_overrides=R)
k('düzenleme sayfası hasar bölümü içerir','hasar-kutu' in c.get(f'/is-emirleri/duzenle/{ie}',environ_overrides=R).get_data(as_text=True))
duzenle(ie,js({'tavan':['cizik','hafif']})); k('hasar sonradan eklenir',json.loads(satir('06HAS002')['hasar'])=={'tavan':['cizik','hafif']})
duzenle(ie,js({'tavan':['cizik','agir'],'bagaj':['gocuk','orta']})); k('hasar değiştirilir',json.loads(satir('06HAS002')['hasar'])=={'tavan':['cizik','agir'],'bagaj':['gocuk','orta']})
sayfa=c.get(f'/is-emirleri/duzenle/{ie}',environ_overrides=R).get_data(as_text=True)
k('kayıtlı hasar düzenleme sayfasında düğmede sayılır','Hasar · 2 parça' in sayfa)
duzenle(ie,''); k('hasar silinebilir',satir('06HAS002')['hasar'] is None)
# 5) görünürlük
hizli('06HAS004',1000,js({'kaput':['gocuk','orta']}))
liste=c.get('/is-emirleri?q=06HAS004',environ_overrides=R).get_data(as_text=True)
k('iş emri kartında "Hasar · 1 parça" düğmesi','hasar-kisa' in liste and 'data-hasar-ac' in liste)
k('hasarsız iş emrinde düğme yok','data-hasar-ac' not in c.get('/is-emirleri?q=06HAS002',environ_overrides=R).get_data(as_text=True))
tokq=db().execute("SELECT qr_token FROM araclar WHERE plaka='06HAS004'").fetchone()[0]
usta_sayfa=c.get('/arac/'+tokq,environ_overrides=R).get_data(as_text=True)
herkes_sayfa=A.app.test_client().get('/arac/'+tokq,environ_overrides=R).get_data(as_text=True)
k('usta araç sayfasında hasarı görür','hasar-goster' in usta_sayfa and 'Kaput' in usta_sayfa)
k('herkese açık QR sayfasında hasar YOK','hasar' not in herkes_sayfa.lower() and 'Göçük' not in herkes_sayfa)
# 6) CSV
csv=c.get('/disa-aktar/is-emirleri.csv',environ_overrides=R).get_data(as_text=True)
k('CSV "Hasar" sütunu ve içeriği','Hasar' in csv.splitlines()[0] and 'Kaput (göçük, orta)' in csv)
# 7) SVG parçaları tam
yeni=c.get('/is-emirleri?yeni=34ABC123',environ_overrides=R).get_data(as_text=True)
k('yeni iş emri formundaki haritada 19 parça çizilir',yeni.split('data-hasar>')[1].split('hasar-liste')[0].count('class="parca')==19 and 'Hasar işaretle' in yeni)
print(f'{ok} geçti, {fail} başarısız'); sys.exit(1 if fail else 0)
