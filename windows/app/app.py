import os, re, json, sqlite3, hashlib, secrets, time, unicodedata
from io import BytesIO
from datetime import datetime, timedelta
from functools import wraps
from urllib.parse import quote
from flask import Flask, make_response, render_template, request, redirect, url_for, session, flash, g, abort, Response, jsonify, has_request_context
from itsdangerous import URLSafeSerializer, BadSignature
import listeler as LISTE
from config import APP_PASSWORD_HASH, BACKUP_DIR, BASE_DIR, DB_PATH, SECRET_KEY, env_sayi, port_oku
from database import close_db, get_db, init_db
from security import clear_failed_attempts, client_ip, csrf_protect, csrf_token, limit_anahtari, request_scheme, reserve_login_attempt
from services import istatistik_verileri
from time_utils import app_timezone, local_now, to_local_naive
os.umask(0o077)      # veritabanı, log ve yedek dosyaları yalnız çalıştıran kullanıcıya açık (0600/0700)
import qrcode
import etiket_yazici as EY

# QR kodlarındaki herkese açık adres (alan adın). .env ile PUBLIC_BASE_URL=https://alanadiniz.com verilir.
# Boşsa o anki istek adresi kullanılır (yerel denemede çalışır; telefondan okutulacak QR için gerçek adres şart).
PUBLIC_BASE_URL=os.environ.get('PUBLIC_BASE_URL','').rstrip('/')
# ---- İşletme bilgileri (hepsi .env'den; koda dokunmadan değişir) ----
ISLETME_ADI=os.environ.get('ISLETME_ADI','Servis Defteri').strip() or 'Servis Defteri'
ISLETME_TEL=re.sub(r'[^0-9+ ]','',os.environ.get('ISLETME_TEL','')).strip()          # vitrinde arama/WhatsApp düğmeleri; boşsa gizlenir
ISLETME_ADRES=os.environ.get('ISLETME_ADRES','').strip()
ISLETME_TEL2=re.sub(r'[^0-9+ ]','',os.environ.get('ISLETME_TEL2','')).strip()      # ikinci (sabit) telefon, isteğe bağlı
ISLETME_KISA_AD=os.environ.get('ISLETME_KISA_AD','').strip()[:30]                    # panel üst çubuğundaki kısa ad (örn. Servis); boşsa ISLETME_ADI
ISLETME_YETKILI=os.environ.get('ISLETME_YETKILI','').strip()[:40]                      # "Ustayı Ara" düğmesinde görünen usta adı (örn. Usta Adı), boşsa sadece "Ara"
ISLETME_EPOSTA=re.sub(r'[^A-Za-z0-9@._+-]','',os.environ.get('ISLETME_EPOSTA','')).strip()
ISLETME_ACIKLAMA=os.environ.get('ISLETME_ACIKLAMA','Arıza tespiti, periyodik bakım ve onarım. Sorunun kaynağını ilk seferde bulur, yaptığımız işi şeffafça gösteririz.').strip()
HARITA_EMBED_URL=os.environ.get('HARITA_EMBED_URL','').strip()                        # Google Haritalar > Paylaş > Harita yerleştir > src="..." adresi
HARITA_LINK=os.environ.get('HARITA_LINK','').strip()                                  # "Yol tarifi" düğmesi
if not HARITA_EMBED_URL and ISLETME_ADRES:                                           # gömme adresi yoksa: işletme adı + adresle harita (API anahtarı gerekmez)
    HARITA_EMBED_URL='https://www.google.com/maps?q=%s&z=16&hl=tr&output=embed'%quote((ISLETME_ADI+' '+ISLETME_ADRES)[:200])
ISLETME_PUAN=re.sub(r'[^0-9.,]','',os.environ.get('ISLETME_PUAN','')).strip()           # Google puanı (örn. 5,0); boşsa rozet gösterilmez
ISLETME_YORUM_SAYISI=re.sub(r'\D','',os.environ.get('ISLETME_YORUM_SAYISI','')).strip()
TELIF_SAHIBI=os.environ.get('TELIF_SAHIBI','').strip()[:60] or 'tanermuhendislik'      # vitrin alt bilgisi: © yıl TELIF_SAHIBI (boşsa program yapımcısı; dükkana göre .env'den değişir)
ISLETME_YORUM_LINK=os.environ.get('ISLETME_YORUM_LINK','').strip()                    # puan rozetinin gideceği Google Haritalar adresi
ISLETME_INSTAGRAM=os.environ.get('ISLETME_INSTAGRAM','').strip().rstrip('/')               # isteğe bağlı: vitrinde Instagram bölümü; geçersizse boş sayılır
if not re.match(r'^https?://[\x21-\x7e]+$',ISLETME_INSTAGRAM): ISLETME_INSTAGRAM=''
_m=re.match(r'^https?://(?:www\.)?instagram\.com/([A-Za-z0-9._]+)',ISLETME_INSTAGRAM,re.I)
ISLETME_INSTAGRAM_AD=('@'+_m.group(1)) if _m else 'Instagram'
ACILIS_SAATI=os.environ.get('ACILIS_SAATI','09:00').strip()
KAPANIS_SAATI=os.environ.get('KAPANIS_SAATI','19:00').strip()
SAAT_DILIMI=os.environ.get('SAAT_DILIMI','Europe/Istanbul').strip()
# ---- Vitrin içeriği (.env'den; hepsi isteğe bağlı) ----
def _saat_gecerli(v,varsayilan):
    m=re.match(r'^([01]?\d|2[0-3]):([0-5]\d)$',v or '')
    return '%02d:%s'%(int(m.group(1)),m.group(2)) if m else varsayilan      # "9:00" -> "09:00"; bozuk değer varsayılana döner (vitrindeki "Açık mı?" bozulmasın)
ACILIS_SAATI=_saat_gecerli(ACILIS_SAATI,'09:00'); KAPANIS_SAATI=_saat_gecerli(KAPANIS_SAATI,'19:00')
_GUN_TR=['Pazar','Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi']; _GUN_EN=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday']      # JS getDay() sırası
def _gun_anahtar(s): return s.translate(str.maketrans('İIıÇçĞğÖöŞşÜü','iiiccggoossuu')).lower().strip()
_GUN_IDX={_gun_anahtar(g):i for i,g in enumerate(_GUN_TR)}
# ISLETME_KAPALI_GUNLER=Pazar  (virgülle birden çok gün: Cumartesi,Pazar). Boşsa her gün açık sayılır.
KAPALI_GUNLER=sorted({_GUN_IDX[_gun_anahtar(x)] for x in os.environ.get('ISLETME_KAPALI_GUNLER','').split(',') if _gun_anahtar(x) in _GUN_IDX})
_HIZMET_VARSAYILAN=[('Araç arıza tespiti ve motor','Bilgisayarlı cihazla nokta atışı arıza tespiti. Motor onarımı, triger seti, turbo, enjektör.'),('Direksiyon ve süspansiyon','Rot-rotil, amortisör, salıncak, alt takım ve direksiyon sistemi onarımı.'),('Elektrik','Akü, marş, şarj, sensör ve araç elektriği arızalarının tespiti ve onarımı.'),('Fren sistemi','Balata, disk, kaliper, hidrolik. Güvenliğiniz için ilk seferde doğru teşhis.'),('Periyodik bakım','Yağ, hava ve kabin filtresi değişimi, sıvı kontrolleri, yol güvenliği için genel kontrol.'),('Şanzıman ve debriyaj','Debriyaj seti, şanzıman bakımı ve onarımı.'),('Yedek parça','Aracınız için gereken yedek parçayı temin eder, yerinde takarız.'),('Teslim öncesi kontrol','Araç teslim edilmeden önce yapılan işlemler tekrar kontrol edilir.')]
def _hizmetleri_oku(ham):
    # ISLETME_HIZMETLER=Başlık|Açıklama;;Başlık|Açıklama   (en çok 12 hizmet; boşsa/geçersizse varsayılan liste)
    liste=[]
    for parca in (ham or '').split(';;'):
        baslik,_,aciklama=parca.partition('|'); baslik=baslik.strip()[:60]; aciklama=aciklama.strip()[:220]
        if baslik: liste.append((baslik,aciklama))
    return liste[:12] or list(_HIZMET_VARSAYILAN)
ISLETME_HIZMETLER=_hizmetleri_oku(os.environ.get('ISLETME_HIZMETLER',''))
# ISLETME_MARKALAR=Renault,Fiat,Ford   (virgülle; boşsa "Hizmet verdiğimiz markalar" bölümü gizlenir; en çok 30 marka)
ISLETME_MARKALAR=[m for m in dict.fromkeys(x.strip()[:30] for x in os.environ.get('ISLETME_MARKALAR','').split(',')) if m][:30]
# PRINT_BRIDGE_URL kaldırıldı: artık Android Print Bridge yerine hazır
# 'ESC POS Bluetooth Print Service' uygulaması + Android'in yerleşik
# 'Telefon Yazdır' menüsü kullanılıyordu; bu seçenek ekrandan kaldırıldı (yalnızca USB etiket yazıcısı).

DURUM_SECENEKLERI=['Beklemede','Devam Ediyor','Tamamlandı']
DURUM_RENK={'Beklemede':'warning','Devam Ediyor':'primary','Tamamlandı':'success'}
app=Flask(__name__); app.config['SECRET_KEY']=SECRET_KEY
app.config['DATABASE']=DB_PATH
app.teardown_appcontext(close_db)
app.before_request(csrf_protect)
app.jinja_env.globals['csrf_token']=csrf_token
# Cookie güvenliği: Cloudflare Tunnel HTTPS sağladığı için Secure=True varsayılan.
# Sadece yerel ağda http:// ile test ederken sorun çıkarsa, ortam değişkeniyle kapatılabilir:
#   FORCE_HTTPS_COOKIE=0 python3 app.py
app.config['SESSION_COOKIE_SECURE']=os.environ.get('FORCE_HTTPS_COOKIE','1')=='1'
app.config['SESSION_COOKIE_HTTPONLY']=True
app.config['SESSION_COOKIE_SAMESITE']='Lax'
app.config['PERMANENT_SESSION_LIFETIME']=60*60*24*14   # 14 gün (9 günlük bayram tatili aşılsın); her istekte süre yenilenir (REFRESH_EACH_REQUEST) -> usta her sabah şifre girmez, ancak 14 gün hiç açmazsa/çıkış yaparsa girer
app.config['SESSION_REFRESH_EACH_REQUEST']=True
app.config['MAX_CONTENT_LENGTH']=256*1024           # formlar küçük; büyük istekleri baştan reddet

# --- LOGLAMA: data/uygulama.log (1 MB x 3 dosya, sonra eskisi silinir; SD kartı doldurmaz) ---
import logging
from logging.handlers import RotatingFileHandler
def _log_kur():
    try:
        os.makedirs(os.path.join(BASE_DIR,'data'),exist_ok=True)
        h=RotatingFileHandler(os.path.join(BASE_DIR,'data','uygulama.log'),maxBytes=1_000_000,backupCount=3,encoding='utf-8')
        h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s')); h.setLevel(logging.INFO)
        app.logger.addHandler(h); app.logger.setLevel(logging.INFO)
    except OSError: pass
_log_kur()

# --- HATA KAYDI: data/hatalar.log (yalnızca UYARI ve üstü; 1 MB x 5 dosya). Sorun çıktığında bakılacak tek yer. ---
# Her beklenmeyen hataya 8 haneli HATA KODU verilir: ekranda görünür, aynı kod burada geçer; hangi isteğin hata verdiği bulunur.
# Şifre, API anahtarı, form DEĞERLERİ ve QR/oturum anahtarı ASLA yazılmaz; yalnızca form alan ADLARI yazılır.
import sys, uuid, threading, traceback
def _yol_maskele(yol): return '/'.join('…' if len(p)>20 else p for p in (yol or '').split('/'))
def hata_baglami():
    try:
        r=request
        alanlar=','.join(sorted(k for k in r.form.keys() if k!='csrf_token'))[:200]
        return 'istek=%s %s | uç=%s | ip=%s | alanlar=[%s] | tarayıcı=%s'%(r.method,_yol_maskele(r.path),r.endpoint,client_ip(),alanlar,(r.headers.get('User-Agent') or '')[:100])
    except Exception: return 'istek bağlamı alınamadı'   # noqa: BLE001
def hata_isle(baslik,e):
    """Hatayı kodla birlikte kaydeder, kodu döndürür (hata sayfasında gösterilir)."""
    kod=uuid.uuid4().hex[:8].upper()
    ex=getattr(e,'original_exception',None) or e
    try: iz=''.join(traceback.format_exception(type(ex),ex,ex.__traceback__)).rstrip()
    except Exception: iz=repr(ex)                          # noqa: BLE001
    app.logger.error('[%s] %s | %s\n%s',kod,baslik,hata_baglami(),iz)
    return kod
def _hata_log_kur():
    try:
        h=RotatingFileHandler(os.path.join(BASE_DIR,'data','hatalar.log'),maxBytes=1_000_000,backupCount=5,encoding='utf-8')
        h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s')); h.setLevel(logging.WARNING)
        app.logger.addHandler(h)
        for ad in ('waitress','waitress.queue'): logging.getLogger(ad).addHandler(h)   # sunucu uyarıları (kuyruk dolması vb.)
    except OSError: pass
_hata_log_kur()
app.log_exception=lambda exc_info: None                    # Flask'ın kendi kaydı yerine hata_isle kodlu kayıt yazar (çift kayıt olmasın)
_eski_excepthook=sys.excepthook
def _excepthook(t,v,tb):
    app.logger.error('YAKALANMAYAN HATA (süreç): %s',''.join(traceback.format_exception(t,v,tb)).rstrip()); _eski_excepthook(t,v,tb)
sys.excepthook=_excepthook
def _is_parcacigi_hatasi(a):
    app.logger.error('ARKA PLAN İŞ PARÇACIĞI HATASI (%s): %s',a.thread.name if a.thread else '?',''.join(traceback.format_exception(a.exc_type,a.exc_value,a.exc_traceback)).rstrip())
threading.excepthook=_is_parcacigi_hatasi
@app.before_request
def _sure_basla(): g._t0=time.perf_counter()
@app.after_request
def _yavas_istek(r):
    try:
        sn=time.perf_counter()-g._t0
        if sn>3 and request.endpoint!='static': app.logger.warning('YAVAŞ İSTEK %.1f sn | %s %s | uç=%s',sn,request.method,_yol_maskele(request.path),request.endpoint)
    except Exception: pass                                 # noqa: BLE001
    return r
if not app_timezone()[1]:
    app.logger.warning('SAAT_DILIMI kullanılamadı; sistemin yerel saat dilimi kullanılacak.')
def log_olay(mesaj):
    app.logger.info('%s | ip=%s',mesaj,client_ip())
    _hareket_kuyruk(mesaj)

@app.errorhandler(400)
def hata400(e):
    mesaj='Sayfa uzun süre açık kaldığı için oturum doğrulaması süresi dolmuş olabilir. Sayfayı yenileyip tekrar dene.'
    host=(request.host or '').split(':')[0].lower()
    if request_scheme()=='http' and host not in ('localhost','127.0.0.1') and app.config.get('SESSION_COOKIE_SECURE'):
        # Güvenli (Secure) çerez, IP adresi üzerinden http ile açılan sayfada tarayıcı tarafından saklanmaz -> giriş hep 400 verir
        mesaj='Bu sayfayı IP adresi ile (http://'+(request.host or '')+') açtın; güvenlik gereği tarayıcı oturum çerezini saklamıyor. Bu bilgisayarda http://localhost:5000 adresini kullan, dışarıdan alan adını (https://) kullan. Yerel ağdan IP ile girmen gerekiyorsa .env dosyasına FORCE_HTTPS_COOKIE=0 yazıp sistemi yeniden başlat.'
    return render_template('hata.html',kod=400,baslik='İstek reddedildi',mesaj=mesaj),400
@app.errorhandler(404)
def hata404(e): return render_template('hata.html',kod=404,baslik='Sayfa bulunamadı',mesaj='Aradığın sayfa yok ya da taşınmış.'),404
@app.errorhandler(413)
def hata413(e): return render_template('hata.html',kod=413,baslik='İstek çok büyük',mesaj='Gönderilen veri çok büyük.'),413
@app.errorhandler(500)
def hata500(e):
    kod=hata_isle('Beklenmeyen hata',e)
    return render_template('hata.html',kod=500,baslik='Bir hata oluştu',mesaj='Beklenmeyen bir sorun oldu. Tekrar dene; sürerse yukarıdaki hata kodunu usta/yetkiliye söyle (ayrıntı: data/hatalar.log).',hata_kodu=kod),500

@app.errorhandler(OverflowError)
def hata_tasma(e):
    # Adres satırına çok büyük bir sayı yazılırsa (/araclar/99999999999999999999) SQLite'a sığmaz; bu bir "kayıt yok" durumudur, 500 değil 404 verilir
    if 'SQLite' in str(e): return hata404(e)
    return hata500(e)

@app.errorhandler(sqlite3.Error)
def hata_db(e):
    kod=hata_isle('Veritabanı hatası',e)
    return render_template('hata.html',kod=500,baslik='Veritabanı hatası',mesaj='Kayıt yapılamadı. Tekrar dene; sürerse servisi yeniden başlat, olmazsa yedekten dön (data/yedekler).',hata_kodu=kod),500
# Logo: static/logo.png (veya .svg/.webp/.jpg) dosyası varsa web sitesi, panel, giriş ve müşteri sayfasında otomatik görünür.
STATIC_DIR=os.path.join(os.path.dirname(os.path.abspath(__file__)),'static')
@app.context_processor
def logo_bagla():
    # Marka bilgileri tüm şablonlara gelir. static/logo.(png|svg|webp|jpg) varsa üst çubukta o gösterilir,
    # yoksa işletme adı yazıyla gösterilir (ilk kelime beyaz, kalanı sarı).
    from markupsafe import Markup, escape
    p=ISLETME_ADI.split(' ',1)
    ad_html=Markup(escape(p[0])+(Markup(' <span class="amb">')+escape(p[1])+Markup('</span>') if len(p)>1 else Markup('')))
    kp=(ISLETME_KISA_AD or ISLETME_ADI).split(' ',1)
    kisa_html=Markup(escape(kp[0])+(Markup(' <span class="amb">')+escape(kp[1])+Markup('</span>') if len(kp)>1 else Markup('')))
    ctx={'logo':'','now_yil':local_now().year,'public_base':PUBLIC_BASE_URL,'isletme':{'ad':ISLETME_ADI,'telif':TELIF_SAHIBI,'kisa_html':kisa_html,'ad_html':ad_html,'tel':ISLETME_TEL,'tel_uluslararasi':_tel_uluslararasi(ISLETME_TEL),'tel2':ISLETME_TEL2,'tel2_uluslararasi':_tel_uluslararasi(ISLETME_TEL2),'eposta':ISLETME_EPOSTA,'yetkili':ISLETME_YETKILI,'puan':ISLETME_PUAN,'yorum_sayisi':ISLETME_YORUM_SAYISI,'yorum_link':ISLETME_YORUM_LINK or HARITA_LINK,'instagram':ISLETME_INSTAGRAM,'instagram_ad':ISLETME_INSTAGRAM_AD,
         'adres':ISLETME_ADRES,'aciklama':ISLETME_ACIKLAMA,'harita_embed':HARITA_EMBED_URL,'harita_link':HARITA_LINK,'acilis':ACILIS_SAATI,'kapanis':KAPANIS_SAATI,'saat_dilimi':SAAT_DILIMI,'hizmetler':ISLETME_HIZMETLER,'markalar':ISLETME_MARKALAR,'kapali_idx':','.join(str(i) for i in KAPALI_GUNLER),'kapali_metin':', '.join(_GUN_TR[i] for i in KAPALI_GUNLER),'acik_gunler_en':[_GUN_EN[i] for i in range(7) if i not in KAPALI_GUNLER]}}
    for uz in ('png','svg','webp','jpg','jpeg'):
        y=os.path.join(STATIC_DIR,'logo.'+uz)
        if os.path.exists(y): ctx['logo']=f'/static/logo.{uz}?v={int(os.path.getmtime(y))}'; break
    return ctx
def _tel_uluslararasi(t):
    d=re.sub(r'\D','',t or '')
    if not d: return ''
    if d.startswith('00'): d=d[2:]
    elif d.startswith('0'): d='90'+d[1:]
    return d
@app.route('/saglik')
def saglik():
    # Uptime servisleri için: veritabanı cevap veriyorsa "ok", yoksa 503. Veri döndürmez.
    try: get_db().execute('SELECT 1').fetchone(); return 'ok',200,{'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store'}
    except Exception: app.logger.exception('Sağlık kontrolü başarısız'); return 'db hata',503

CSP=("default-src 'self'; script-src 'self' 'unsafe-inline'; "
     "style-src 'self' 'unsafe-inline'; "
     "font-src 'self' data:; img-src 'self' data: https:; frame-src https://www.google.com; "
     "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
@app.after_request
def guvenlik_basliklari(r):
    r.headers.setdefault('X-Content-Type-Options','nosniff')
    r.headers.setdefault('X-Frame-Options','DENY')
    r.headers.setdefault('Referrer-Policy','strict-origin-when-cross-origin')
    r.headers.setdefault('Permissions-Policy','camera=(), geolocation=(), payment=()')
    r.headers.setdefault('Content-Security-Policy',CSP)
    if request.path!='/': r.headers.setdefault('X-Robots-Tag','noindex, nofollow')   # panel ve müşteri QR sayfaları aramada çıkmasın
    if giris_var() and request.endpoint!='static': r.headers['Cache-Control']='no-store'          # çıkıştan sonra geri tuşuyla veri görünmesin
    elif request.endpoint=='static' and request.path.startswith(('/static/vendor/','/static/fonts/')) and r.status_code==200: r.headers['Cache-Control']='public, max-age=86400'      # değişmeyen Bootstrap/yazı tipi dosyaları: telefon her sayfada yeniden sormasın (arayuz.css/js sürüm numarasıyla ve her seferinde sorularak gelir)
    return r

def now(): return local_now().strftime('%Y-%m-%d %H:%M:%S')

# --- TÜRKİYE PLAKA / TELEFON YARDIMCILARI ---
# Plaka standardı: il kodu (01-81) + 1-3 harf + 2-4 rakam, örn. "35 ABC 123".
# Veritabanında boşluksuz ve büyük harf saklanır (35ABC123); ekranda boşluklu gösterilir.
def tr_upper(t):
    # Türkçe büyük harf: i->İ, ı->I (Python'un upper()'ı i'yi I yapar, bu yanlış). Fazla boşlukları da temizler.
    return ' '.join(str(t or '').split()).replace('i','İ').replace('ı','I').upper()
_TR_HARF=str.maketrans('İıŞşÇçĞğÖöÜü','IiSsCcGgOoUu')
PLAKA_RE=re.compile(r'^(0[1-9]|[1-7][0-9]|8[01])[A-Z]{1,3}[0-9]{2,4}$')
TEL_RE=re.compile(r'^0[0-9]{10}$')
def temiz_plaka(p):
    return re.sub(r'[^0-9A-Z]','',str(p or '').translate(_TR_HARF).upper())
# --- Araç kimliği çelişkisi: kayıtlı plakaya başka bir araç (marka/model) yazılmasın ---
# Yalnızca iki tarafta da DOLU alanlar karşılaştırılır; boş alan çelişki sayılmaz.
def _kimlik_norm(s):
    s=unicodedata.normalize('NFKD',str(s or '').translate(_TR_HARF))
    return re.sub(r'[^a-z0-9]','',s.lower())
_MARKA_TAKMA={'vw':'volkswagen','merc':'mercedesbenz','mercedes':'mercedesbenz','mb':'mercedesbenz','chevy':'chevrolet','alfa':'alfaromeo','landrover':'landrover'}
def _marka_norm(s):
    k=_kimlik_norm(s); return _MARKA_TAKMA.get(k,k)
def _iliskili(a,b): return a==b or a in b or b in a      # "Clio" ~ "Clio 1.5 dCi"
def kimlik_celiskisi(k_marka,k_model,g_marka,g_model):
    """Kayıtlı (k_) ile gelen (g_) marka/model çelişiyorsa açıklama metni, yoksa None."""
    km,gm=_marka_norm(k_marka),_marka_norm(g_marka)
    if km and gm and not _iliskili(km,gm): return f'marka uyuşmuyor (kayıtlı: {k_marka}, gelen: {g_marka})'
    ko,go=_kimlik_norm(k_model),_kimlik_norm(g_model)
    if ko and go and not _iliskili(ko,go): return f'model uyuşmuyor (kayıtlı: {k_model}, gelen: {g_model})'
    return None
def temiz_tel(t):
    d=re.sub(r'\D','',str(t or ''))
    if d.startswith('90') and len(d)==12: d='0'+d[2:]
    elif len(d)==10 and d[0]!='0': d='0'+d
    return d
EPOSTA_RE=re.compile(r'^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]{2,}$')
def musteri_form_oku(f,eski=None):
    """Müşteri ekle/düzenle formu: (değerler, hata). Telefon 11 haneli TR numarası olmalı (boş olabilir); fazla/eksik hane, harf, iki numara reddedilir.
    Kayıtlı eski numara hiç değiştirilmediyse olduğu gibi kabul edilir (eski biçimli kayıt başka alanı düzenlemeyi engellemesin)."""
    ham=f.get('telefon','').strip(); tel=''
    if ham:
        if eski is not None and ham in (str(eski['telefon'] or ''),tel_goster(eski['telefon'])): tel=str(eski['telefon'] or '')
        else:
            tel=temiz_tel(ham)
            if re.search(r'[A-Za-zÇĞİÖŞÜçğıöşü]',ham) or not TEL_RE.match(tel):
                n=len(re.sub(r'\D','',ham))
                return None,('Telefon geçersiz'+(f': {n} hane girdin. ' if n else '. ')+'11 haneli tek numara olmalı (örn. 0532 111 22 33).')
    ep=f.get('eposta','').strip()
    if ep and (len(ep)>120 or not EPOSTA_RE.match(ep)): return None,'E-posta geçersiz. Örnek: ad@ornek.com (boş bırakabilirsin).'
    return {'ad_soyad':tr_upper(f.get('ad_soyad',''))[:100] or ISIMSIZ_ON_EK,'telefon':tel,'eposta':ep,'adres':f.get('adres','').strip()[:250],'notlar':f.get('notlar','').strip()[:1000]},None
# --- ARAÇ FORMU LİSTELERİ ---
# Marka/model, yakıt, şanzıman ve hazır işlem listeleri data/markalar.txt ve data/listeler.txt dosyalarından okunur
# (ilk açılışta paketle gelen app/varsayilan/ dosyalarından kendiliğinden oluşur; elle düzenlenir, yeniden başlatma gerekmez).
def _liste_yolu(ad): return os.path.join(os.path.dirname(app.config.get('DATABASE') or DB_PATH),ad)
def marka_verisi(): return LISTE.markalar(_liste_yolu('markalar.txt'))
def genel_listeler(): return LISTE.listeler(_liste_yolu('listeler.txt'))
try: marka_verisi(); genel_listeler()      # ilk açılışta data/markalar.txt ve data/listeler.txt hazır içerikle oluşsun
except Exception: pass
# Kullanıma göre sıra: dükkânda en çok kayıtlı marka listede en üstte, seçilen markanın en çok kayıtlı modeli öneride en üstte çıkar.
# Sayım kısa süre önbelleğe alınır (her sayfada tüm araç tablosu taranmasın); sıra yalnızca görünümü etkiler, kayıtlara dokunmaz.
_KULLANIM={'zaman':0.0,'veri':None}; _KULLANIM_SURE=45
def kullanim_sayilari():
    """({marka_ad: sayı}, {marka_ad: {model_ad: sayı}}) — adlar Türkçe harf/büyük-küçük duyarsız; hata olursa boş döner."""
    simdi=time.monotonic()
    if _KULLANIM['veri'] is not None and simdi-_KULLANIM['zaman']<_KULLANIM_SURE: return _KULLANIM['veri']
    marka,model={},{}
    try:
        for m,mo,n in get_db().execute("SELECT COALESCE(marka,''),COALESCE(model,''),COUNT(*) FROM araclar GROUP BY 1,2"):
            km=LISTE._ad(m)
            if not km: continue
            marka[km]=marka.get(km,0)+n
            kmo=LISTE._ad(mo)
            if kmo: model.setdefault(km,{}); model[km][kmo]=model[km].get(kmo,0)+n
    except Exception: marka,model={},{}
    _KULLANIM.update(zaman=simdi,veri=(marka,model)); return _KULLANIM['veri']
def kullanim_sifirla(): _KULLANIM.update(zaman=0.0,veri=None)
def markalar_sirali():
    sira=marka_verisi()[0]; sayi=kullanim_sayilari()[0]
    return sorted(sira,key=lambda m:-sayi.get(LISTE._ad(m),0))      # sıralama kararlıdır: eşitlikte dosyadaki sıra korunur
def modeller_sirali():
    """{marka: [modeller]} — önce dükkânda en çok kayıtlı olanlar, sonra dosyadaki sıra."""
    _,dosya=marka_verisi(); sayi=kullanim_sayilari()[1]; cikti={}
    for marka,liste in dosya.items():
        s=sayi.get(LISTE._ad(marka),{})
        cikti[marka]=sorted(liste,key=lambda x:-s.get(LISTE._ad(x),0))
    return cikti
app.jinja_env.globals.update(markalar=lambda: markalar_sirali(),yakitlar=lambda: genel_listeler()['yakit'],sanzimanlar=lambda: genel_listeler()['sanziman'],yillar=lambda: list(range(local_now().year+1,1979,-1)))
def arac_km_guncelle(db,arac_id):
    # Aracın km'si ayrıca girilmez: her zaman EN SON iş emrinin giriş km'sidir (iş emri eklenince/düzenlenince/silinince yenilenir).
    r=db.execute("SELECT giris_km FROM is_emirleri WHERE arac_id=? AND giris_km IS NOT NULL ORDER BY substr(COALESCE(gelis_at,tarih),1,16) DESC,id DESC LIMIT 1",(arac_id,)).fetchone()
    if r: db.execute('UPDATE araclar SET kilometre=? WHERE id=?',(r[0],arac_id))   # km'li iş emri kalmadıysa aracın mevcut km'sine dokunma
def marka_al(f):
    m=(f.get('marka') or '').strip()
    if m=='__diger__': m=(f.get('marka_diger') or '').strip()
    return m[:40]
def yil_al(v):
    try:
        y=int(v); return y if 1950<=y<=local_now().year+1 else None
    except (TypeError,ValueError): return None
def _kac(q): return q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')       # LIKE joker karakterleri (% _) aranan metin sayılır
def ara_desen(q): return '%'+_kac(fold(q))+'%'          # TRF(sütun) LIKE ? ESCAPE '\\' ile kullanılır: büyük/küçük ve Türkçe harf fark etmez
def tel_desen(q):
    """Telefon aranırken "0532 111", "+90 532 111", "(0532) 111-22" gibi biçimli girişler rakama çevrilir (telefon rakam olarak saklanır)."""
    q=q.strip()
    if re.fullmatch(r'[0-9\s().+-]*[0-9][0-9\s().+-]*',q):
        d=re.sub(r'\D','',q)
        if q.startswith('+90'): d='0'+d[2:]
        elif q.startswith('0090'): d='0'+d[4:]
        return '%'+d+'%'
    return '%'+_kac(q)+'%'
def plaka_like(q):
    t=temiz_plaka(q); return f'%{t}%' if t else '%'+_kac(q)+'%'
# --- İSTATİSTİK / HATIRLATMA AYARLARI (istersen sayıları değiştir) ---
BEKLEYEN_GUN=3          # en az bu kadar gündür açık duran iş emri "bekleyen" sayılır
BAKIM_GUN=182           # son periyodik bakımdan bu kadar gün (≈6 ay) geçen araçlar hatırlatma listesine girer
HATIRLATMA_BEKLEME=30   # "Hatırlattım" denen araç bu kadar gün listede çıkmaz
BAKIM_ANAHTAR=('periyodik','yag degisimi','yag filtresi')   # iş emrinde (harf/aksan duyarsız) bunlar geçiyorsa bakım sayılır: "Periyodik bakım", "Yağ değişimi", "Yağ filtresi"
def tr_baslik(t):
    # AHMET YILMAZ -> Ahmet Yılmaz (WhatsApp mesajı bağıran harflerle gitmesin)
    out=[]
    for w in str(t or '').split():
        low=w.replace('İ','i').replace('I','ı').lower()
        out.append((low[0].replace('i','İ').replace('ı','I').upper()+low[1:]) if low else w)
    return ' '.join(out)
def fold(t): return str(t or '').translate(_TR_HARF).lower()
def _wa(tel,mesaj):
    d=temiz_tel(tel)
    return ('https://wa.me/90'+d[1:]+'?text='+quote(mesaj)) if TEL_RE.match(d) else ''
@app.template_filter('plaka_goster')
def plaka_goster(p):
    s=temiz_plaka(p); m=re.match(r'^(\d{2})([A-Z]{1,3})(\d{2,4})$',s)
    return ' '.join(m.groups()) if m else (p or '')
@app.template_filter('zaman')
def zaman_filtre(v):
    # 2026-10-04 14:30:00 -> "04.10.2026 14:30" (her yerde aynı biçim)
    try: d=datetime.strptime(str(v)[:16],'%Y-%m-%d %H:%M')
    except ValueError: return v or '-'
    return d.strftime('%d.%m.%Y %H:%M')
@app.template_filter('gun_once')
def gun_once(v):
    try: return (local_now().date()-datetime.strptime(str(v)[:10],'%Y-%m-%d').date()).days
    except ValueError: return 0
@app.template_filter('wa_hazir')
def wa_hazir(r):
    return _wa(r['telefon'],f"Merhaba {tr_baslik(r['ad_soyad'])}, {plaka_goster(r['plaka'])} plakalı aracınız hazır, teslim alabilirsiniz. {ISLETME_ADI}")
@app.template_filter('wa_bakim')
def wa_bakim(r):
    return _wa(r['telefon'],f"Merhaba {tr_baslik(r['ad_soyad'])}, {plaka_goster(r['plaka'])} plakalı aracınızın son bakımının üzerinden {r['ay']} aydan fazla zaman geçti. Periyodik bakım için randevu almak isterseniz bu mesaja yazabilirsiniz. {ISLETME_ADI}")
@app.template_filter('tarih')
def f_tarih(v):
    try: return datetime.strptime(str(v)[:10],'%Y-%m-%d').strftime('%d.%m.%Y')
    except ValueError: return v or ''
@app.template_filter('ad_kisalt')
def f_ad_kisalt(ad):   # müşteri sayfasında isim maskelenir: Ahmet Yılmaz -> A***t Y****z (her kelimenin ilk ve son harfi açık)
    out=[]
    for w in tr_baslik(ad or '').split():
        out.append(w if len(w)==1 else w[0]+'*' if len(w)==2 else w[0]+'*'*(len(w)-2)+w[-1])
    return ' '.join(out)
@app.template_filter('wa_tel')
def f_wa_tel(tel): return _wa(tel,'')
@app.template_filter('tel_ara')
def f_tel_ara(tel):
    d=temiz_tel(tel); return ('tel:+90'+d[1:]) if TEL_RE.match(d) else ''
@app.template_filter('tel_goster')
def tel_goster(t):
    d=temiz_tel(t)
    return f'{d[:4]} {d[4:7]} {d[7:9]} {d[9:]}' if TEL_RE.match(d) else (t or '')
# ===================== HASAR HARİTASI =====================
# Her iş emrinde araç şeması: parça başına tür + şiddet. Veri is_emirleri.hasar içinde JSON: {"kaput":["gocuk","orta"],...}
HASAR_TUR={'cizik':('Çizik','Ç'),'gocuk':('Göçük','G'),'kirik':('Kırık / Çatlak','K')}
HASAR_SIDDET={'hafif':'Hafif','orta':'Orta','agir':'Ağır'}
def _rr(x,y,w,h,r): return f'M{x+r} {y}H{x+w-r}Q{x+w} {y} {x+w} {y+r}V{y+h-r}Q{x+w} {y+h} {x+w-r} {y+h}H{x+r}Q{x} {y+h} {x} {y+h-r}V{y+r}Q{x} {y} {x+r} {y}Z'
def _poly(*p): return 'M'+'L'.join(f'{x} {y}' for x,y in p)+'Z'
# (anahtar, etiket, yol, etiket_x, etiket_y) — üstten görünüm, ön yukarıda; görünümde SOL sol tarafta
HASAR_PARCALAR=[
 ('on_tampon','Ön tampon',_rr(96,20,128,36,14),160,38),
 ('kaput','Kaput',_poly((100,62),(220,62),(228,162),(92,162)),160,112),
 ('on_cam','Ön cam',_poly((94,168),(226,168),(214,216),(106,216)),160,192),
 ('tavan','Tavan',_rr(106,222,108,158,10),160,301),
 ('arka_cam','Arka cam',_poly((106,386),(214,386),(226,432),(94,432)),160,409),
 ('bagaj','Bagaj',_poly((92,438),(228,438),(220,536),(100,536)),160,487),
 ('arka_tampon','Arka tampon',_rr(96,542,128,36,14),160,560),
 ('sol_on_camurluk','Sol ön çamurluk',_rr(36,64,52,98,12),62,113),
 ('sol_on_kapi','Sol ön kapı',_rr(44,168,50,106,8),69,221),
 ('sol_arka_kapi','Sol arka kapı',_rr(44,280,50,106,8),69,333),
 ('sol_arka_camurluk','Sol arka çamurluk',_rr(36,392,52,144,12),62,464),
 ('sag_on_camurluk','Sağ ön çamurluk',_rr(232,64,52,98,12),258,113),
 ('sag_on_kapi','Sağ ön kapı',_rr(226,168,50,106,8),251,221),
 ('sag_arka_kapi','Sağ arka kapı',_rr(226,280,50,106,8),251,333),
 ('sag_arka_camurluk','Sağ arka çamurluk',_rr(232,392,52,144,12),258,464),
 ('sol_on_far','Sol ön far',_rr(48,28,44,28,10),70,43),
 ('sag_on_far','Sağ ön far',_rr(228,28,44,28,10),250,43),
 ('sol_arka_far','Sol arka far (stop)',_rr(48,540,44,28,10),70,555),
 ('sag_arka_far','Sağ arka far (stop)',_rr(228,540,44,28,10),250,555),
]
HASAR_ETIKET={p[0]:p[1] for p in HASAR_PARCALAR}
app.jinja_env.globals.update(hasar_parcalar=HASAR_PARCALAR,hasar_tur=HASAR_TUR,hasar_siddet=HASAR_SIDDET)
def hasar_temizle(ham):
    """Formdan gelen JSON -> temiz JSON metni (bilinmeyen parça/tür/şiddet atılır, sıra sabit); hasar yoksa None."""
    try: v=json.loads(ham) if isinstance(ham,str) and ham.strip() and len(ham)<4000 else {}
    except ValueError: return None
    if not isinstance(v,dict): return None
    c={k:[v[k][0],v[k][1]] for k in HASAR_ETIKET if isinstance(v.get(k),(list,tuple)) and len(v[k])==2 and isinstance(v[k][0],str) and isinstance(v[k][1],str) and v[k][0] in HASAR_TUR and v[k][1] in HASAR_SIDDET}
    return json.dumps(c,ensure_ascii=False,separators=(',',':')) if c else None
@app.template_filter('hasar_liste')
def hasar_liste(ham):
    try: v=json.loads(ham) if ham else {}
    except (ValueError,TypeError,RecursionError): return []
    if not isinstance(v,dict): return []
    return [{'k':k,'etiket':HASAR_ETIKET[k],'tur':HASAR_TUR[v[k][0]][0],'harf':HASAR_TUR[v[k][0]][1],'sid':v[k][1],'sid_ad':HASAR_SIDDET[v[k][1]]}
            for k in HASAR_ETIKET if isinstance(v.get(k),list) and len(v[k])==2 and isinstance(v[k][0],str) and isinstance(v[k][1],str)      # liste/sözlük gibi hashlenemeyen değerler sayfayı çökertmesin
            and v[k][0] in HASAR_TUR and v[k][1] in HASAR_SIDDET]
@app.template_filter('hasar_ozet')
def hasar_ozet(ham): return ', '.join(f"{x['etiket']} ({x['tur'].split(' /')[0].lower()}, {x['sid_ad'].lower()})" for x in hasar_liste(ham))
def verify_password(p):
    try:
        alg,it,salt_hex,dh=APP_PASSWORD_HASH.split('$'); salt=bytes.fromhex(salt_hex)
        got=hashlib.pbkdf2_hmac('sha256',p.encode(),salt,int(it)).hex()
        return secrets.compare_digest(got,dh)
    except Exception: return False

COP_GUN=30   # silinen kayıtlar bu kadar gün çöp kutusunda saklanır
def _oturum_imza():
    # Şifre değişince VEYA "tüm cihazlardan çıkış" basılınca değişir -> eski oturumların hepsi geçersiz olur
    return hashlib.sha256((APP_PASSWORD_HASH+str(ayar_oku().get('oturum_surum',0))).encode()).hexdigest()[:16]
def giris_var(): return bool(session.get('giris_yapildi')) and session.get('sv')==_oturum_imza()
def login_required(v):
    @wraps(v)
    def w(*a,**kw):
        if not giris_var(): return redirect(url_for('login'))
        return v(*a,**kw)
    return w
@app.route('/login',methods=['GET','POST'])
def login():
    ip=client_ip()
    if request.method=='GET' and giris_var(): return redirect(url_for('dashboard'))
    if request.method=='POST':
        if not reserve_login_attempt(get_db(),limit_anahtari(ip)):
            flash('Çok fazla yanlış deneme yaptın. 1 dakika bekleyip tekrar dene.','danger')
            return render_template('login.html')
        if verify_password(request.form.get('sifre','')):
            clear_failed_attempts(get_db(),limit_anahtari(ip))
            session.clear(); session.permanent=True; session['giris_yapildi']=True; session['sv']=_oturum_imza()   # eski oturum içeriğini at (session fixation)
            log_olay('Giriş başarılı')
            return redirect(url_for('dashboard'))
        log_olay('Giriş başarısız')
        flash('Şifre hatalı.','danger')
    return render_template('login.html')
@app.route('/cikis-hepsi',methods=['POST'])
@login_required
def cikis_hepsi():
    log_olay('TÜM CİHAZLARDAN ÇIKIŞ'); ayar_yaz(oturum_surum=int(ayar_oku().get('oturum_surum',0))+1); session.clear()
    flash('Tüm cihazlardan çıkış yapıldı. Tekrar giriş yapabilirsin.','success'); return redirect(url_for('login'))
@app.route('/logout',methods=['GET','POST'])
def logout():
    # Çıkış yalnızca POST (CSRF'li) ile yapılır; eski sayfalardan/yer imlerinden gelen GET durum değiştirmez, panele yönlendirir.
    if request.method!='POST': return redirect(url_for('login'))
    log_olay('Çıkış'); session.clear(); return redirect(url_for('login'))
@app.route('/')
def anasayfa():
    # Herkese açık müşteri vitrini. Yönetim paneli artık /panel, giriş /login.
    return render_template('anasayfa.html')
_BAKIM_ONBELLEK={}      # {veritabanı yolu: (zaman, araç id listesi)}: panel her açılışta tüm iş emirlerini taramasın (Raspberry Pi'yi yormasın)
def _bakim_idleri(db):
    """Paneldeki "bakımı gelen araçlar"ın id listesi; en fazla 10 dakikada bir hesaplanır. Hata olursa panel yine açılır (boş liste)."""
    anahtar=app.config.get('DATABASE') or DB_PATH; z,n=_BAKIM_ONBELLEK.get(anahtar,(0,[]))
    if time.time()-z<600: return n
    try: n=[x['id'] for x in istatistik_verileri(db,local_now(),BEKLEYEN_GUN,BAKIM_GUN,HATIRLATMA_BEKLEME,BAKIM_ANAHTAR,fold,'7')['bakim']]
    except Exception: n=[]
    _BAKIM_ONBELLEK[anahtar]=(time.time(),n); return n
@app.route('/panel')
@login_required
def dashboard():
    db=get_db(); bugun=local_now().strftime('%Y-%m-%d')+'%'
    acik,bugun_gelen,bugun_teslim=db.execute("SELECT COALESCE(SUM(durum!='Tamamlandı'),0),COALESCE(SUM(gelis_at LIKE ?),0),COALESCE(SUM(gidis_at LIKE ?),0) FROM is_emirleri",(bugun,bugun)).fetchone()
    toplam=[db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('musteriler','araclar','is_emirleri')]
    bugun_listesi=db.execute('''SELECT i.*,a.plaka,m.ad_soyad FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id JOIN musteriler m ON m.id=a.musteri_id WHERE i.gelis_at LIKE ? ORDER BY i.gelis_at DESC''',(bugun,)).fetchall()
    bekleyen_sayi=db.execute("SELECT COUNT(*) FROM is_emirleri WHERE durum='Devam Ediyor' AND substr(gelis_at,1,10)<=?",((local_now()-timedelta(days=BEKLEYEN_GUN)).strftime('%Y-%m-%d'),)).fetchone()[0]
    return render_template('dashboard.html',acik=acik,bugun_gelen=bugun_gelen,bugun_teslim=bugun_teslim,toplam=toplam,bugun_listesi=bugun_listesi,bekleyen_sayi=bekleyen_sayi,bekleyen_gun=BEKLEYEN_GUN,durum_renk=DURUM_RENK,bakim_idler=_bakim_idleri(db))
@app.route('/ara')
@login_required
def ara():
    q=request.args.get('q','').strip(); fl=ara_desen(q); tl=tel_desen(q); db=get_db()
    ms=db.execute(r"SELECT * FROM musteriler WHERE TRF(ad_soyad) LIKE ? ESCAPE '\' OR telefon LIKE ? ESCAPE '\' OR TRF(eposta) LIKE ? ESCAPE '\' ORDER BY id DESC LIMIT 30",(fl,tl,fl)).fetchall()
    ars=db.execute('''SELECT a.*,m.ad_soyad,m.telefon FROM araclar a JOIN musteriler m ON m.id=a.musteri_id WHERE REPLACE(a.plaka,' ','') LIKE ? ESCAPE '\\' OR TRF(a.marka) LIKE ? ESCAPE '\\' OR TRF(a.model) LIKE ? ESCAPE '\\' OR TRF(m.ad_soyad) LIKE ? ESCAPE '\\' OR m.telefon LIKE ? ESCAPE '\\' ORDER BY a.id DESC LIMIT 30''',(plaka_like(q),fl,fl,fl,tl)).fetchall()
    return render_template('search.html',q=q,ms=ms,ars=ars,plaka_gibi=bool(PLAKA_RE.match(temiz_plaka(q))))
def _sayfa_no(): return min(100000,max(1,request.args.get('s',1,type=int) or 1))      # liste sayfası (?s=2), sayfa başına 100 kayıt
@app.route('/musteriler')
@login_required
def musteriler():
    q=request.args.get('q','').strip(); db=get_db(); fl=ara_desen(q); tl=tel_desen(q)
    s=_sayfa_no(); ofs=(s-1)*100
    rows=db.execute(r"SELECT * FROM musteriler WHERE TRF(ad_soyad) LIKE ? ESCAPE '\' OR telefon LIKE ? ESCAPE '\' OR TRF(eposta) LIKE ? ESCAPE '\' ORDER BY id DESC LIMIT 101 OFFSET ?",(fl,tl,fl,ofs)).fetchall() if q else db.execute('SELECT * FROM musteriler ORDER BY id DESC LIMIT 101 OFFSET ?',(ofs,)).fetchall()
    sonra=len(rows)>100; rows=rows[:100]; plakalar={}; ids=[r['id'] for r in rows]
    if ids:
        for r in db.execute('SELECT musteri_id,plaka FROM araclar WHERE musteri_id IN (%s) ORDER BY id'%','.join('?'*len(ids)),ids): plakalar.setdefault(r['musteri_id'],[]).append(r['plaka'])
    return render_template('musteriler.html',kayitlar=rows,q=q,plakalar=plakalar,sayfa=s,sonra=sonra,sayfa_ucu='musteriler')
@app.route('/musteriler/<int:musteri_id>')
@login_required
def musteri_detay(musteri_id):
    # Ayrı müşteri sayfası kaldırıldı: eski bağlantılar müşterinin araçları listesine gider (Düzenle / İş Emri Aç / Etiket orada).
    if not get_db().execute('SELECT 1 FROM musteriler WHERE id=?',(musteri_id,)).fetchone(): abort(404)
    return redirect(url_for('araclar',musteri=musteri_id))
# ===================== DIŞA AKTARMA (CSV — Excel'de çift tıkla açılır) =====================
import csv
from io import StringIO
def _csv_hucre(v):
    if v is None: return ''
    v=str(v)
    return "'"+v if (v[:1] in ('\t','\r','\n') or v.lstrip(' \t\r\n\x00')[:1] in ('=','+','-','@')) else v    # Excel'de formül gibi çalışmasın (baştaki boşluk/sekme dahil)
def _csv_yanit(ad,baslik,satirlar):
    o=StringIO(); w=csv.writer(o,delimiter=';',lineterminator='\r\n'); w.writerow(baslik)
    for r in satirlar: w.writerow([_csv_hucre(x) for x in r])
    veri=('\ufeff'+o.getvalue()).encode('utf-8')                # BOM: Türkçe karakterler Excel'de bozulmaz
    return Response(veri,mimetype='text/csv; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="{ad}_{local_now().strftime("%Y-%m-%d")}.csv"','Cache-Control':'no-store'})
@app.route('/disa-aktar')
@login_required
def disa_aktar():
    db=get_db(); say={t:db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('musteriler','araclar','is_emirleri')}
    return render_template('disa_aktar.html',say=say)
@app.route('/disa-aktar/<tur>.csv')
@login_required
def disa_aktar_csv(tur):
    db=get_db()
    if tur=='musteriler':
        satir=[(r['id'],r['ad_soyad'],tel_goster(r['telefon']),r['eposta'],r['adres'],r['notlar'],r['olusturuldu_at']) for r in db.execute('SELECT * FROM musteriler ORDER BY ad_soyad')]
        return _csv_yanit('musteriler',['No','Ad Soyad','Telefon','E-posta','Adres','Not','Kayıt tarihi'],satir)
    if tur=='araclar':
        satir=[(r['plaka'] and plaka_goster(r['plaka']),r['ad_soyad'],tel_goster(r['telefon']),r['marka'],r['model'],r['model_yili'],r['kilometre'],r['yakit_tipi'],r['sanziman'],r['renk'],r['notlar']) for r in db.execute('SELECT a.*,m.ad_soyad,m.telefon FROM araclar a JOIN musteriler m ON m.id=a.musteri_id ORDER BY a.plaka')]
        return _csv_yanit('araclar',['Plaka','Müşteri','Telefon','Marka','Model','Model yılı','Kilometre','Yakıt','Şanzıman','Renk','Not'],satir)
    if tur=='is-emirleri':
        satir=[]
        for r in db.execute("SELECT i.*,a.plaka,m.ad_soyad,m.telefon FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id JOIN musteriler m ON m.id=a.musteri_id ORDER BY COALESCE(i.gelis_at,i.tarih),i.id"):
            satir.append((r['id'],zaman_filtre(r['gelis_at']) if r['gelis_at'] else '',zaman_filtre(r['gidis_at']) if r['gidis_at'] else '',plaka_goster(r['plaka']),r['ad_soyad'],tel_goster(r['telefon']),r['giris_km'],r['gelis_nedeni'],r['yapilan_islem'],r['durum'],r['notlar'],hasar_ozet(r['hasar'])))
        return _csv_yanit('is_emirleri',['No','Geliş','Teslim','Plaka','Müşteri','Telefon','Giriş KM','Geliş nedeni','Yapılan işlem','Durum','Not','Hasar'],satir)
    abort(404)
@app.route('/musteriler/ekle',methods=['POST'])
@login_required
def musteri_ekle():
    if not request.form.get('ad_soyad','').strip(): flash('Ad soyad boş bırakılamaz.','danger'); return redirect(url_for('musteriler'))     # yeni müşteride ad soyad zorunlu
    v,hata=musteri_form_oku(request.form)
    if hata: flash(hata,'danger'); return redirect(url_for('musteriler'))
    t=now(); db=get_db(); db.execute('INSERT INTO musteriler(ad_soyad,telefon,eposta,adres,notlar,olusturuldu_at,guncellendi_at) VALUES(?,?,?,?,?,?,?)',(v['ad_soyad'],v['telefon'],v['eposta'],v['adres'],v['notlar'],t,t)); db.commit(); log_olay('Müşteri eklendi'); flash('Müşteri eklendi.','success'); return redirect(url_for('musteriler'))
@app.route('/musteriler/duzenle/<int:musteri_id>',methods=['GET','POST'])
@login_required
def musteri_duzenle(musteri_id):
    db=get_db(); row=db.execute('SELECT * FROM musteriler WHERE id=?',(musteri_id,)).fetchone()
    if not row: abort(404)
    if request.method=='POST':
        v,hata=musteri_form_oku(request.form,row)
        if hata:
            flash(hata,'danger'); girilen=dict(row); girilen.update({k:request.form.get(k,'') for k in ('ad_soyad','telefon','eposta','adres','notlar')})
            return render_template('musteri_duzenle.html',m=girilen,arac_say=db.execute('SELECT COUNT(*) FROM araclar WHERE musteri_id=?',(musteri_id,)).fetchone()[0]),400
        db.execute('UPDATE musteriler SET ad_soyad=?,telefon=?,eposta=?,adres=?,notlar=?,guncellendi_at=? WHERE id=?',(v['ad_soyad'],v['telefon'],v['eposta'],v['adres'],v['notlar'],now(),musteri_id)); db.commit(); log_olay(f'Müşteri #{musteri_id} düzenlendi'); flash('Müşteri güncellendi.','success'); return redirect(url_for('musteriler'))
    return render_template('musteri_duzenle.html',m=row,arac_say=db.execute('SELECT COUNT(*) FROM araclar WHERE musteri_id=?',(musteri_id,)).fetchone()[0])
@app.route('/musteriler/sil/<int:musteri_id>',methods=['POST'])
@login_required
def musteri_sil(musteri_id):
    db=get_db()
    if not db.execute('SELECT 1 FROM musteriler WHERE id=?',(musteri_id,)).fetchone(): abort(404)       # olmayan kayıt: başarı mesajı/günlük yok
    log_olay(f'SİL isteği: Müşteri #{musteri_id}')
    if db.execute('SELECT COUNT(*) FROM araclar WHERE musteri_id=?',(musteri_id,)).fetchone()[0]: flash('Bu müşteriye kayıtlı araçlar var; önce araçları silme yerine müşteriyi düzenle veya araçları başka müşteriye aktar.','danger'); return redirect(url_for('musteriler'))
    m=db.execute('SELECT * FROM musteriler WHERE id=?',(musteri_id,)).fetchone()
    if m: cop_at(db,'musteriler',m,f"{m['ad_soyad']} {m['telefon'] or ''}".strip())
    db.execute('DELETE FROM musteriler WHERE id=?',(musteri_id,)); db.commit(); flash('Müşteri silindi. (Silinenler sayfasından 30 gün içinde geri getirilebilir.)','success'); return redirect(url_for('musteriler'))
@app.route('/araclar')
@login_required
def araclar():
    q=request.args.get('q','').strip(); db=get_db(); fl=ara_desen(q); tl=tel_desen(q)
    musteri=None
    if request.args.get('musteri','').isdigit():     # /araclar?musteri=5 -> yalnızca o müşterinin araçları
        musteri=db.execute('SELECT * FROM musteriler WHERE id=?',(int(request.args['musteri']),)).fetchone()
        if not musteri: abort(404)
    taban='SELECT a.*,m.ad_soyad,m.telefon FROM araclar a JOIN musteriler m ON m.id=a.musteri_id'
    s=_sayfa_no(); ofs=(s-1)*100; sonra=False
    if musteri: rows=db.execute(taban+' WHERE a.musteri_id=? ORDER BY a.id DESC',(musteri['id'],)).fetchall()      # tek müşterinin araçları: sayfalama gerekmez
    elif q: rows=db.execute(taban+''' WHERE REPLACE(a.plaka,' ','') LIKE ? ESCAPE '\\' OR TRF(a.marka) LIKE ? ESCAPE '\\' OR TRF(a.model) LIKE ? ESCAPE '\\' OR TRF(m.ad_soyad) LIKE ? ESCAPE '\\' OR m.telefon LIKE ? ESCAPE '\\' ORDER BY a.id DESC LIMIT 101 OFFSET ?''',(plaka_like(q),fl,fl,fl,tl,ofs)).fetchall()
    else: rows=db.execute(taban+' ORDER BY a.id DESC LIMIT 101 OFFSET ?',(ofs,)).fetchall()
    if not musteri: sonra=len(rows)>100; rows=rows[:100]
    isler=[]; is_say=0
    if musteri:   # müşterinin tüm araçlarının son iş emirleri
        isler=db.execute("SELECT i.id,i.durum,i.gelis_at,i.gidis_at,i.yapilan_islem,i.gelis_nedeni,i.giris_km,i.hasar,a.plaka FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE a.musteri_id=? ORDER BY COALESCE(i.gelis_at,i.tarih) DESC,i.id DESC LIMIT 15",(musteri['id'],)).fetchall()
        is_say=db.execute('SELECT COUNT(*) FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE a.musteri_id=?',(musteri['id'],)).fetchone()[0]
    ms=db.execute('SELECT id,ad_soyad FROM musteriler ORDER BY ad_soyad').fetchall(); return render_template('araclar.html',kayitlar=rows,musteri_listesi=ms,q=q,musteri=musteri,isler=isler,is_say=is_say,sayfa=s,sonra=sonra,sayfa_ucu='araclar')
@app.route('/araclar/ekle',methods=['POST'])
@login_required
def arac_ekle():
    f=request.form; p=temiz_plaka(f.get('plaka','')); mid=f.get('musteri_id','')
    if not p or not mid: flash('Plaka ve müşteri zorunludur.','danger'); return redirect(url_for('araclar'))
    if len(p)>12: flash('Plaka çok uzun.','danger'); return redirect(url_for('araclar'))
    if not get_db().execute('SELECT 1 FROM musteriler WHERE id=?',(mid,)).fetchone(): flash('Seçilen müşteri bulunamadı.','danger'); return redirect(url_for('araclar'))
    if not f.get('ozel_plaka') and not PLAKA_RE.match(p): flash('Plaka biçimi geçersiz. Örnek: 35 ABC 123. Özel/yabancı plakaysa kutuyu işaretle.','danger'); return redirect(url_for('araclar'))
    yakit=f.get('yakit_tipi','').strip(); t=now(); db=get_db()
    try:
        db.execute('''INSERT INTO araclar(musteri_id,plaka,marka,model,model_yili,yakit_tipi,sanziman,renk,lpg_durumu,notlar,qr_token,olusturuldu_at,guncellendi_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',(mid,p,marka_al(f),f.get('model','').strip()[:40],yil_al(f.get('model_yili')),yakit,f.get('sanziman','').strip(),f.get('renk','').strip()[:30],1 if 'LPG' in yakit.upper() else 0,f.get('notlar','').strip()[:1000],secrets.token_urlsafe(18),t,t)); db.commit(); log_olay(f'Araç eklendi: {plaka_goster(p)}'); flash(f'Araç eklendi: {plaka_goster(p)}','success')
    except sqlite3.IntegrityError: flash(f'{plaka_goster(p)} plakası zaten kayıtlı.','danger')
    return redirect(url_for('araclar'))
@app.route('/araclar/<int:arac_id>')
@login_required
def arac_detay(arac_id):
    # Araç kartı: kim, ne zaman geldi, ne yapıldı; buradan yeni iş emri / etiket / müşteri. Düzenleme ve silme en altta.
    db=get_db(); a=db.execute('SELECT a.*,m.ad_soyad,m.telefon FROM araclar a JOIN musteriler m ON m.id=a.musteri_id WHERE a.id=?',(arac_id,)).fetchone()
    if not a: abort(404)
    kayitlar=db.execute("SELECT id,durum,gelis_at,gidis_at,giris_km,hasar,COALESCE(NULLIF(yapilan_islem,''),NULLIF(gelis_nedeni,''),'-') islem FROM is_emirleri WHERE arac_id=? ORDER BY gelis_at DESC,id DESC LIMIT 100",(arac_id,)).fetchall()
    toplam=db.execute('SELECT COUNT(*) FROM is_emirleri WHERE arac_id=?',(arac_id,)).fetchone()[0]
    return render_template('arac_detay.html',a=a,kayitlar=kayitlar,toplam=toplam,durum_renk=DURUM_RENK,qr_url=url_for('qr_arac',token=a['qr_token']))
@app.route('/araclar/duzenle/<int:arac_id>',methods=['GET','POST'])
@login_required
def arac_duzenle(arac_id):
    db=get_db(); a=db.execute('SELECT * FROM araclar WHERE id=?',(arac_id,)).fetchone()
    if not a: abort(404)
    if request.method=='POST':
        f=request.form; p=temiz_plaka(f.get('plaka','')); yakit=f.get('yakit_tipi','').strip()
        if not p: flash('Plaka zorunludur.','danger'); return redirect(url_for('arac_duzenle',arac_id=arac_id))
        if len(p)>12: flash('Plaka çok uzun.','danger'); return redirect(url_for('arac_duzenle',arac_id=arac_id))
        if not db.execute('SELECT 1 FROM musteriler WHERE id=?',(f.get('musteri_id'),)).fetchone(): flash('Seçilen müşteri bulunamadı.','danger'); return redirect(url_for('arac_duzenle',arac_id=arac_id))
        if not f.get('ozel_plaka') and not PLAKA_RE.match(p): flash('Plaka biçimi geçersiz. Örnek: 35 ABC 123. Özel/yabancı plakaysa kutuyu işaretle.','danger'); return redirect(url_for('arac_duzenle',arac_id=arac_id))
        eski_p=temiz_plaka(a['plaka'])
        if p!=eski_p and not f.get('plaka_degisim_onay') and db.execute('SELECT 1 FROM is_emirleri WHERE arac_id=? LIMIT 1',(arac_id,)).fetchone():
            flash(f'Plaka değişiyor ({plaka_goster(eski_p)} → {plaka_goster(p)}) ve bu aracın iş emri geçmişi var. Geçmiş ve etiketteki QR yeni plakaya ait olur. Gerçekten aynı araçsa (yazım düzeltmesi) "Plakayı değiştiriyorum" kutusunu işaretleyip tekrar kaydet; başka araçsa bu kaydı değiştirme, yeni araç aç.','danger')
            return redirect(url_for('arac_duzenle',arac_id=arac_id))
        try:
            db.execute('''UPDATE araclar SET musteri_id=?,plaka=?,marka=?,model=?,model_yili=?,yakit_tipi=?,sanziman=?,renk=?,lpg_durumu=?,notlar=?,guncellendi_at=? WHERE id=?''',(f.get('musteri_id'),p,marka_al(f),f.get('model','').strip()[:40],yil_al(f.get('model_yili')),yakit,f.get('sanziman','').strip(),f.get('renk','').strip()[:30],1 if 'LPG' in yakit.upper() else 0,f.get('notlar','').strip()[:1000],now(),arac_id)); db.commit(); log_olay(f'Araç #{arac_id} düzenlendi: {plaka_goster(p)}')
            if p!=eski_p: log_olay(f'PLAKA DEĞİŞTİ: {plaka_goster(eski_p)} -> {plaka_goster(p)} (araç #{arac_id})')
            flash('Araç güncellendi.','success'); return redirect(_geri_url(request.values.get('geri')) or url_for('arac_detay',arac_id=arac_id))
        except sqlite3.IntegrityError: flash(f'{plaka_goster(p)} plakası başka bir araçta kayıtlı.','danger'); return redirect(url_for('arac_duzenle',arac_id=arac_id))
    kayitlar=db.execute('SELECT id,durum,gelis_at,gidis_at,giris_km,COALESCE(NULLIF(yapilan_islem,\'\'),NULLIF(gelis_nedeni,\'\'),\'-\') islem FROM is_emirleri WHERE arac_id=? ORDER BY gelis_at DESC,id DESC',(arac_id,)).fetchall()
    return render_template('arac_duzenle.html',ozel_plaka=not PLAKA_RE.match(temiz_plaka(a['plaka'])),kayitlar=kayitlar,a=a,geri=_geri_url(request.values.get('geri')),musteri_listesi=db.execute('SELECT id,ad_soyad FROM musteriler ORDER BY ad_soyad').fetchall())
@app.route('/araclar/sil/<int:arac_id>',methods=['POST'])
@login_required
def arac_sil(arac_id):
    db=get_db()
    if not db.execute('SELECT 1 FROM araclar WHERE id=?',(arac_id,)).fetchone(): abort(404)
    log_olay(f'SİL isteği: Araç #{arac_id}')
    if db.execute('SELECT COUNT(*) FROM is_emirleri WHERE arac_id=?',(arac_id,)).fetchone()[0]: flash('Bu araca ait iş emirleri var; silmek yerine düzenleyebilirsin.','danger'); return redirect(url_for('araclar'))
    a=db.execute('SELECT * FROM araclar WHERE id=?',(arac_id,)).fetchone()
    if a: cop_at(db,'araclar',a,plaka_goster(a['plaka']))
    db.execute('DELETE FROM araclar WHERE id=?',(arac_id,)); db.commit(); flash('Araç silindi. (Silinenler sayfasından 30 gün içinde geri getirilebilir.)','success'); return redirect(url_for('araclar'))
@app.route('/arac/<token>')
def qr_arac(token):
    # Herkese açık servis karnesi. Giriş yok; telefon, iç not GÖSTERİLMEZ (sadece güvenli alanlar seçilir).
    db=get_db(); usta=giris_var()    # telefon yalnızca giriş yapmış usta için çekilir; herkese açık sorguda yok
    a=db.execute('''SELECT a.id,a.plaka,a.marka,a.model,a.model_yili,a.yakit_tipi,a.sanziman,a.kilometre,m.ad_soyad'''+(',m.telefon' if usta else '')+''' FROM araclar a JOIN musteriler m ON m.id=a.musteri_id WHERE a.qr_token=?''',(token,)).fetchone()
    if not a: abort(404)
    toplam=db.execute('SELECT COUNT(*) FROM is_emirleri WHERE arac_id=?',(a['id'],)).fetchone()[0]
    hs=db.execute('SELECT id,durum,gelis_at,gidis_at,yapilan_islem,gelis_nedeni,giris_km'+(',hasar' if usta else '')+' FROM is_emirleri WHERE arac_id=? ORDER BY gelis_at DESC,id DESC LIMIT 300',(a['id'],)).fetchall()
    sinir=(local_now()-timedelta(days=3)).strftime('%Y-%m-%d %H:%M:%S')     # usta için "Tamamlandı" bildirimi 3 gün görünür, sonra kalkar (kayıt geçmişte durur)
    yeni_tamam={h['id'] for h in hs if h['durum']=='Tamamlandı' and (h['gidis_at'] or '')>=sinir} if usta else set()
    # giriş yapmış usta kendi telefonuyla okutursa müşteriyi arama/haber verme düğmelerini görür; herkese açık sayfada telefon HİÇ yok
    musteri_wa=_wa(a['telefon'],f"Merhaba {tr_baslik(a['ad_soyad'])}, {plaka_goster(a['plaka'])} plakalı aracınız hazır, teslim alabilirsiniz. {ISLETME_ADI}") if usta else ''
    return render_template('qr_arac.html',a=a,hs=hs,usta=usta,yeni_tamam=yeni_tamam,
        yeni_url=url_for('yeni_is_emri',plaka=a['plaka']) if usta else '',geri=url_for('qr_arac',token=token) if usta else '',musteri_tel=f_tel_ara(a['telefon']) if usta else '',musteri_wa=musteri_wa,toplam=toplam,site=(PUBLIC_BASE_URL or request.host_url.rstrip('/')).replace('https://','').replace('http://',''))
def public_url(a): return (PUBLIC_BASE_URL or request.url_root.rstrip('/'))+'/arac/'+a['qr_token']
@app.route('/arac/<int:arac_id>/qr')
@login_required
def arac_qr(arac_id):
    a=get_db().execute('SELECT a.*,m.ad_soyad FROM araclar a JOIN musteriler m ON m.id=a.musteri_id WHERE a.id=?',(arac_id,)).fetchone()
    if not a: abort(404)
    return render_template('qr_print.html',a=a,yeni=bool(request.args.get('yeni')))

# YENİ: QR'ı sunucu tarafında gerçek bir PNG olarak üretip döndürür.
# Önceki sürüm istemci tarafında (JavaScript ile) qrcodejs kütüphanesinin
# oluşturduğu <img>/<canvas>'ı "kazımaya" çalışıyordu; bu kırılgandı ve
# bazı durumlarda PNG yerine sayfanın kendisini indiriyordu. Artık QR
# görüntüsü doğrudan sunucudan gerçek image/png baytları olarak geliyor,
# hem sayfada gösterim hem indirme için aynı URL kullanılıyor.
@app.route('/araclar/<int:arac_id>/qr.png')
@login_required
def arac_qr_png(arac_id):
    a=get_db().execute('SELECT * FROM araclar WHERE id=?',(arac_id,)).fetchone()
    if not a: abort(404)
    img=qrcode.make(public_url(a), box_size=10, border=4)
    buf=BytesIO(); img.save(buf, format='PNG'); buf.seek(0)
    return Response(buf.getvalue(), mimetype='image/png')
# ===================== QR ETİKETİ =====================
# Etiket üretimi ve yazdırma etiket_yazici.py içinde (TSPL; tek tür: 58x40 yatay).
# Etikette telefon YOK. Etiket başlığı ETIKET_BASLIK (yoksa SERVIS DEFTERI) ile değişir.
SEKMELER=('acik','tamam','hepsi')
def _sekme(v=None):
    v=v if v is not None else (request.form.get('g') or request.args.get('g'))
    return v if v in SEKMELER else 'acik'
VARSAYILAN_SIK=['Periyodik bakım','Yağ değişimi','Yağ filtresi','Fren balatası','Lastik değişimi','Akü','Klima bakımı','Arıza tespiti']
def tum_islemler(db):
    liste=[c for _,_,l in genel_listeler()['islem'] for c in l]
    return liste+[r[0] for r in db.execute('SELECT ad FROM ozel_islem ORDER BY id')]
def sik_islemler(db,n=8):
    # Son 180 günün iş emirlerinden en çok yapılan işlemler; yetmezse varsayılanlarla tamamlanır.
    kanon={x.lower():x for x in tum_islemler(db)}; sayac={}
    esik=(local_now()-timedelta(days=180)).strftime('%Y-%m-%d')
    for (gx,) in db.execute("SELECT COALESCE(NULLIF(yapilan_islem,''),gelis_nedeni) FROM is_emirleri WHERE COALESCE(NULLIF(yapilan_islem,''),gelis_nedeni) IS NOT NULL AND COALESCE(gelis_at,tarih)>=?",(esik,)):
        for p in gx.split(','):
            p=p.strip().lower()
            if p in kanon: sayac[kanon[p]]=sayac.get(kanon[p],0)+1
    sik=[a for a,_ in sorted(sayac.items(),key=lambda x:(-x[1],x[0]))][:n]
    for v in VARSAYILAN_SIK:
        if len(sik)>=n: break
        if v not in sik: sik.append(v)
    return sik
def yeni_render(form=None,hata=None,status=200,tel_sor=None):
    # Yeni iş emri formu ayrı sayfadır (liste hafif kalır). /yeni?plaka=35ABC123 -> plaka dolu gelir.
    db=get_db()
    if form is None:
        form={}
        if request.args.get('plaka'): form['plaka']=request.args.get('plaka','')[:14]
        if request.args.get('musteri_ad'): form['musteri_ad']=request.args.get('musteri_ad','')[:80]     # aramada isim yazılıp kayıt bulunamadıysa isim müşteri alanına gelir
    return render_template('yeni_is_emri.html',islem_kategorileri=genel_listeler()['islem'],sik_islemler=sik_islemler(db),ozel_islemler=[r[0] for r in db.execute('SELECT ad FROM ozel_islem ORDER BY id')],form=form,hata=hata,form_id=secrets.token_urlsafe(12),geri=_geri_url(request.values.get('geri') or request.form.get('vazgec')),tel_sor=tel_sor),status
@app.route('/yeni')
@login_required
def yeni_is_emri(): return yeni_render()
def is_emirleri_render():
    db=get_db(); q=request.args.get('q','').strip(); sekme=_sekme(); alt=request.args.get('d') if request.args.get('d') in ('devam','beklemede') else ''; bugun_teslim=(request.args.get('t')=='bugun'); fl=ara_desen(q); likep=plaka_like(q)
    base='''SELECT i.*,a.plaka,m.ad_soyad,m.telefon FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id JOIN musteriler m ON m.id=a.musteri_id'''
    if q:   # arama her zaman tüm kayıtlarda yapılır
        rows=db.execute(base+" WHERE REPLACE(a.plaka,' ','') LIKE ? ESCAPE '\\' OR TRF(m.ad_soyad) LIKE ? ESCAPE '\\' OR TRF(i.gelis_nedeni) LIKE ? ESCAPE '\\' OR TRF(i.yapilan_islem) LIKE ? ESCAPE '\\' ORDER BY i.id DESC LIMIT 200",(likep,fl,fl,fl)).fetchall()
    elif sekme=='acik':   # çalışılan işler en üstte, sonra bekleyenler; d=devam / d=beklemede ile tek duruma daraltılır
        kos={'devam':" AND i.durum='Devam Ediyor'",'beklemede':" AND i.durum='Beklemede'"}.get(alt,'')
        rows=db.execute(base+" WHERE i.durum!='Tamamlandı'"+kos+" ORDER BY CASE i.durum WHEN 'Devam Ediyor' THEN 0 ELSE 1 END, i.id DESC").fetchall()
    elif sekme=='tamam':
        if bugun_teslim: rows=db.execute(base+" WHERE i.durum='Tamamlandı' AND i.gidis_at LIKE ? ORDER BY i.gidis_at DESC, i.id DESC",(local_now().strftime('%Y-%m-%d')+'%',)).fetchall()
        else: rows=db.execute(base+" WHERE i.durum='Tamamlandı' ORDER BY i.gidis_at DESC, i.id DESC LIMIT 100").fetchall()
    else:
        rows=db.execute(base+' ORDER BY i.id DESC LIMIT 200').fetchall()
    devam_sayi,bekleyen_sayi_=db.execute("SELECT COALESCE(SUM(durum='Devam Ediyor'),0),COALESCE(SUM(durum='Beklemede'),0) FROM is_emirleri").fetchone()
    return render_template('isemirleri.html',kayitlar=rows,durum_renk=DURUM_RENK,q=q,sekme=sekme,alt=alt,bugun_teslim=bugun_teslim,acik_sayi=devam_sayi+bekleyen_sayi_,devam_sayi=devam_sayi,beklemede_sayi=bekleyen_sayi_,bekleyen_gun=BEKLEYEN_GUN)
@app.route('/is-emirleri')
@login_required
def is_emirleri():
    if request.args.get('yeni'): return redirect(url_for('yeni_is_emri',plaka=request.args['yeni'][:14]))   # eski bağlantılar (?yeni=plaka) yeni sayfaya
    return is_emirleri_render()
def _zaman_duzelt(v):
    # 'YYYY-MM-DDTHH:MM' / 'YYYY-MM-DD HH:MM[:SS]' -> 'YYYY-MM-DD HH:MM:SS'; geçersizse None
    v=str(v or '').strip().replace('T',' ')
    for bicim in ('%Y-%m-%d %H:%M:%S','%Y-%m-%d %H:%M'):
        try: return datetime.strptime(v,bicim).strftime('%Y-%m-%d %H:%M:%S')
        except ValueError: pass
    return None
_GERI_RE=re.compile(r'/(panel|musteriler(\?q=[\w%.+\-]{1,60})?|araclar(\?(musteri=\d{1,9}|q=[\w%.+\-]{1,60}))?|araclar/\d{1,9}|ara\?q=[\w%.+\-]{1,60}|is-emirleri(\?(g=(acik|tamam|hepsi)(&d=(devam|beklemede))?(&t=bugun)?|q=[\w%.+\-]{1,60}))?)(#liste)?')
def _not_sigdir(n,sinir=2000):
    """İş emri notu sınıra sığmıyorsa en ESKİ ' | ' parçaları atılır (yeni gelen bilgi kaybolmasın); tek parça büyükse sondan kısaltılır."""
    while len(n)>sinir and ' | ' in n: n=n.split(' | ',1)[1]
    return n[:sinir]
def _json_ham():
    """İstek gövdesini JSON olarak oku; bozuk ya da çok derin iç içe (RecursionError) ise None döner, çökmez."""
    try: return request.get_json(silent=True)
    except RecursionError: return None
def _json_govde():
    d=_json_ham(); return d if isinstance(d,dict) else {}
def _geri_url(v):
    # Kaydet/Vazgeç sonrası "geldiği ekrana dön": yalnız bilinen iç adresler kabul edilir (açık yönlendirme olmasın)
    if not isinstance(v,str) or len(v)>100 or '//' in v or re.search(r'[\x00-\x1f\x7f]',v): return None
    return v if (v.startswith('/arac/') or _GERI_RE.fullmatch(v)) else None
def _ent_belgeler(db,is_emri_id):
    """İş emrine bağlı muhasebe belgeleri (yalnızca gösterim): eşleşmiş/açılmış kayıtlar, belge tarihine göre."""
    liste=[]
    try: satirlar=db.execute("SELECT kayit_no,belge_turu,belge_durumu,belge_tarihi,olusturuldu_at,veri FROM entegrasyon_kayit WHERE is_emri_id=? AND durum IN ('eslesti','yeni_acildi') ORDER BY COALESCE(belge_tarihi,olusturuldu_at),kayit_no",(is_emri_id,)).fetchall()
    except sqlite3.Error: return liste
    for r in satirlar:
        v=_ent_veri_oku(r['veri']) or {}          # bozuk ya da sözlük olmayan içerik iş emri sayfasını çökertmesin
        liste.append({'kayit_no':r['kayit_no'],'tur':(r['belge_turu'] or '').replace('_',' '),'tarih':r['belge_tarihi'] or r['olusturuldu_at'],'durum':r['belge_durumu'] or 'aktif','kalemler':v.get('kalemler') or []})
    return liste
@app.route('/is-emirleri/duzenle/<int:is_emri_id>',methods=['GET','POST'])
@login_required
def is_emri_duzenle(is_emri_id):
    geri=_geri_url(request.values.get('geri'))
    db=get_db(); i=db.execute('SELECT * FROM is_emirleri WHERE id=?',(is_emri_id,)).fetchone()
    if not i: abort(404)
    araclar_=lambda: db.execute('SELECT a.id,a.plaka,m.ad_soyad FROM araclar a JOIN musteriler m ON m.id=a.musteri_id ORDER BY a.plaka').fetchall()
    if request.method=='POST':
        f=request.form; ga=f.get('gelis_at') or i['gelis_at']; gi=f.get('gidis_at') or None; durum=f.get('durum')
        if durum not in DURUM_SECENEKLERI: flash('Geçersiz durum.','danger'); return redirect(url_for('is_emri_duzenle',is_emri_id=is_emri_id,geri=geri))
        if not str(f.get('arac_id','')).isdigit() or not db.execute('SELECT 1 FROM araclar WHERE id=?',(f.get('arac_id'),)).fetchone(): flash('Geçersiz araç.','danger'); return redirect(url_for('is_emri_duzenle',is_emri_id=is_emri_id,geri=geri))
        ga=_zaman_duzelt(ga); gi=_zaman_duzelt(gi) if gi else None
        if not ga or (f.get('gidis_at') and not gi): flash('Tarih/saat biçimi geçersiz.','danger'); return redirect(url_for('is_emri_duzenle',is_emri_id=is_emri_id,geri=geri))
        if durum=='Tamamlandı' and not gi: gi=now()      # tamamlandıysa teslim zamanı boş kalmasın
        if durum!='Tamamlandı': gi=None                   # yeniden açılan iş emrinde eski teslim zamanı kalmasın
        if gi and gi<ga: flash('Teslim, gelişten önce olamaz.','danger'); return redirect(url_for('is_emri_duzenle',is_emri_id=is_emri_id,geri=geri))
        km=_km_rakam(f.get('giris_km',''))
        if km is None: flash('Giriş KM geçersiz: yalnızca rakam gir (eksi işareti ve harf kabul edilmez).','danger'); return redirect(url_for('is_emri_duzenle',is_emri_id=is_emri_id,geri=geri))
        km=km or None
        if not km and i['giris_km'] not in (None,''): flash('Giriş KM zorunludur.','danger'); return redirect(url_for('is_emri_duzenle',is_emri_id=is_emri_id,geri=geri))   # km yalnız iş emrinde zaten boşsa boş bırakılabilir (ör. muhasebeden km'siz gelen kayıt)
        if km and len(str(int(km)))>7: flash('Giriş KM çok büyük görünüyor, kontrol et.','danger'); return redirect(url_for('is_emri_duzenle',is_emri_id=is_emri_id,geri=geri))
        km=str(int(km)) if km else None
        db.execute('''UPDATE is_emirleri SET arac_id=?,gelis_at=?,giris_km=?,gidis_at=?,gelis_nedeni=?,yapilan_islem=?,durum=?,notlar=?,guncellendi_at=?,tarih=?,hasar=? WHERE id=?''',(f.get('arac_id'),ga,km,gi,(f['gelis_nedeni'] if 'gelis_nedeni' in f else (i['gelis_nedeni'] or '')).strip()[:500],f.get('yapilan_islem','').strip()[:1000] or None,durum,f.get('notlar','').strip()[:2000],now(),ga[:10],hasar_temizle(f.get('hasar')),is_emri_id))
        if int(f.get('arac_id'))!=i['arac_id']: db.execute('UPDATE entegrasyon_kayit SET arac_id=? WHERE is_emri_id=?',(int(f.get('arac_id')),is_emri_id))      # belge kaydı yeni araca bağlı kalsın
        for aid_ in {i['arac_id'],int(f.get('arac_id'))}: arac_km_guncelle(db,aid_)
        db.commit(); log_olay(f'İş emri #{is_emri_id} düzenlendi'); flash('İş emri güncellendi.','success'); return redirect(geri or url_for('is_emirleri'))
    ust=db.execute('SELECT a.id,a.plaka,a.marka,a.model,m.ad_soyad,m.telefon FROM araclar a JOIN musteriler m ON m.id=a.musteri_id WHERE a.id=?',(i['arac_id'],)).fetchone()
    return render_template('is_emri_duzenle.html',i=i,ust=ust,geri=geri,gecmis=db.execute('SELECT zaman,kaynak,kayit_no,eski,yeni FROM islem_gecmisi WHERE is_emri_id=? ORDER BY id DESC LIMIT 50',(is_emri_id,)).fetchall(),belgeler=_ent_belgeler(db,is_emri_id),sik_islemler=sik_islemler(db),ozel_islemler=[r[0] for r in db.execute('SELECT ad FROM ozel_islem ORDER BY id')],islem_kategorileri=genel_listeler()['islem'],arac_listesi=araclar_(),durum_secenekleri=DURUM_SECENEKLERI)
@app.route('/is-emirleri/durum/<int:is_emri_id>',methods=['POST'])
@login_required
def is_emri_durum_guncelle(is_emri_id):
    f=request.form; d=f.get('durum'); db=get_db()
    sk=_sekme(); geri=_geri_url(f.get('geri'))
    if d not in DURUM_SECENEKLERI: flash('Geçersiz durum.','danger'); return redirect(url_for('is_emirleri',g=sk))
    pl=db.execute('SELECT a.plaka FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE i.id=?',(is_emri_id,)).fetchone()
    if not pl: abort(404)
    t=now()
    # Tamamlandı'ya geçince teslim zamanı yazılır (varsa korunur); başka duruma dönülürse teslim zamanı temizlenir.
    db.execute("UPDATE is_emirleri SET durum=?,gidis_at=CASE WHEN ?='Tamamlandı' THEN COALESCE(gidis_at,?) ELSE NULL END,guncellendi_at=? WHERE id=?",(d,d,t,t,is_emri_id))
    log_olay(f'İş emri #{is_emri_id} durumu: {d}')
    db.commit()
    flash(f"{plaka_goster(pl['plaka'])}: {({'Beklemede':'beklemeye alındı','Devam Ediyor':'işe başlandı','Tamamlandı':'teslim edildi'})[d]}",'success')
    alt=f.get('d') if f.get('d') in ('devam','beklemede') and sk=='acik' else None
    return redirect(geri or (url_for('is_emirleri',g=sk,d=alt)+'#liste'))
@app.route('/is-emirleri/sil/<int:is_emri_id>',methods=['POST'])
@login_required
def is_emri_sil(is_emri_id):
    db=get_db()
    i=db.execute('SELECT i.*,a.plaka FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE i.id=?',(is_emri_id,)).fetchone()
    if not i: abort(404)                                  # olmayan kayıt için başarı mesajı/günlük yazılmaz
    log_olay(f'SİL: İş emri #{is_emri_id}')
    if i:
        v={k:i[k] for k in i.keys() if k!='plaka'}
        # İşlem metni geçmişi çöp kaydının içinde saklanır (silinenlerden geri getirilince birlikte döner; 30 gün sonra çöp kaydıyla birlikte gider)
        v['_islem_gecmisi']=[dict(r) for r in db.execute('SELECT zaman,kaynak,kayit_no,eski,yeni FROM islem_gecmisi WHERE is_emri_id=? ORDER BY id',(is_emri_id,))]
        cop_at(db,'is_emirleri',v,f"{plaka_goster(i['plaka'])} · {(i['yapilan_islem'] or i['gelis_nedeni'] or 'İşlem belirtilmemiş')[:60]} · {(i['gelis_at'] or '')[:10]}")
    db.execute('DELETE FROM is_emirleri WHERE id=?',(is_emri_id,)); db.execute('DELETE FROM islem_gecmisi WHERE is_emri_id=?',(is_emri_id,))
    if i: arac_km_guncelle(db,i['arac_id'])
    db.commit(); flash('İş emri silindi. (Silinenler sayfasından 30 gün içinde geri getirilebilir.)','success'); return redirect(url_for('is_emirleri'))

# ===================== USB ETİKET YAZICI (ham TSPL, bkz. etiket_yazici.py) =====================
AYAR_DOSYA=os.path.join(BASE_DIR,'data','ayarlar.json')
def ayar_oku():
    try:
        with open(AYAR_DOSYA,encoding='utf-8') as f: return json.load(f)
    except (OSError,ValueError): return {}
_AYAR_KILIT=threading.Lock()
def ayar_yaz(**kv):
    with _AYAR_KILIT:                   # aynı anda iki istek: oku-değiştir-yaz sırayla, geçici dosya adı da tekil
        a=ayar_oku(); a.update(kv); gecici='%s.%d.%d.tmp'%(AYAR_DOSYA,os.getpid(),threading.get_ident())
        with open(gecici,'w',encoding='utf-8') as f: json.dump(a,f)
        os.replace(gecici,AYAR_DOSYA)   # yarım dosya kalmasın
def _yazdir_cevap(ok,mesaj,**ek):
    if request.headers.get('X-Requested-With')=='fetch' or request.is_json or 'application/json' in request.headers.get('Accept',''):
        return jsonify(ok=ok,mesaj=mesaj,**ek),(200 if ok else 503)
    flash(mesaj,'success' if ok else 'danger'); return redirect(request.referrer or url_for('araclar'))
@app.route('/araclar/<int:arac_id>/yazdir',methods=['POST'])
@login_required
def arac_yazdir(arac_id):
    a=get_db().execute('SELECT a.plaka,a.qr_token FROM araclar a WHERE a.id=?',(arac_id,)).fetchone()
    if not a: abort(404)
    try: adet=int(request.form.get('adet','1') or 1)
    except ValueError: adet=1
    ok,mesaj=EY.etiket_bas(a['plaka'],public_url(a),adet=adet)
    log_olay(f'Etiket {"basıldı" if ok else "BASILAMADI"}: {a["plaka"]} – {mesaj}')
    return _yazdir_cevap(ok,mesaj,plaka=plaka_goster(a['plaka']))
@app.route('/yazici/durum')
@login_required
def yazici_durum(): return jsonify(**EY.yazici_durumu())
@app.route('/araclar/<int:arac_id>/etiket_onizleme.png')
@login_required
def arac_etiket_onizleme(arac_id):
    a=get_db().execute('SELECT plaka,qr_token FROM araclar WHERE id=?',(arac_id,)).fetchone()
    if not a: abort(404)
    try: kom=EY.tspl_komutlari(a['plaka'],public_url(a))
    except ValueError as e: return Response(str(e),status=400,mimetype='text/plain')
    return Response(EY.onizleme_png(kom),mimetype='image/png')

# ===================== QR ÇIKAR (web sitesi, Instagram ve eklenen linkler için USB etiketi) =====================
_QR_URL_RE=re.compile(r'^https?://[\x21\x23-\x5b\x5d-\x7e]{4,200}$')      # yalnızca ASCII: TSPL komutu ASCII dışı karakteri siler, QR sessizce yanlış olurdu
def _qr_tohum(db):
    # Web sitesi ve (kurulumda yazıldıysa) Instagram listeye BİR KEZ eklenir; sonra silinebilir, silinince geri gelmez.
    a=ayar_oku(); yeni={}
    for anahtar,ad,url in (('qr_tohum_web','Web sitesi',PUBLIC_BASE_URL),('qr_tohum_insta','Instagram',ISLETME_INSTAGRAM)):
        if a.get(anahtar) or not url or not _QR_URL_RE.match(url): continue
        db.execute('INSERT INTO qr_link(ad,url,olusturuldu_at) VALUES(?,?,?)',(ad,url,now())); yeni[anahtar]=1
    if yeni: db.commit(); ayar_yaz(**yeni)
def qr_hedef_bul(link_id):
    r=get_db().execute('SELECT id,ad,url FROM qr_link WHERE id=?',(link_id,)).fetchone()
    if not r or not r['url']: abort(404)
    return r
@app.route('/qr-cikar')
@login_required
def qr_cikar():
    db=get_db(); _qr_tohum(db)
    return render_template('qr_cikar.html',linkler=db.execute('SELECT id,ad,url FROM qr_link ORDER BY id').fetchall(),public_tanimli=bool(PUBLIC_BASE_URL))
@app.route('/qr-cikar/ekle',methods=['POST'])
@login_required
def qr_cikar_ekle():
    ad=' '.join(request.form.get('ad','').split()); url=request.form.get('url','').strip()
    if not 2<=len(ad)<=14: flash('Ad 2 ile 14 karakter arasında olmalı.','danger')
    elif not _QR_URL_RE.match(url): flash('Adres http:// veya https:// ile başlamalı; Türkçe harf, boşluk ve www ile başlayan kısa yazım olmaz. Linkin kodlu (yapıştırılmış) hâlini kullan.','danger')
    else:
        get_db().execute('INSERT INTO qr_link(ad,url,olusturuldu_at) VALUES(?,?,?)',(ad,url,now())); get_db().commit()
        log_olay(f'QR linki eklendi: {ad}'); flash(f'Eklendi: {ad}','success')
    return redirect(url_for('qr_cikar'))
@app.route('/qr-cikar/sil/<int:link_id>',methods=['POST'])
@login_required
def qr_cikar_sil(link_id):
    r=qr_hedef_bul(link_id); get_db().execute('DELETE FROM qr_link WHERE id=?',(link_id,)); get_db().commit()
    log_olay(f'QR linki silindi: {r["ad"]}'); flash(f'Silindi: {r["ad"]}','success')
    return redirect(url_for('qr_cikar'))
@app.route('/qr-cikar/<int:link_id>/onizleme.png')
@login_required
def qr_cikar_onizleme(link_id):
    r=qr_hedef_bul(link_id)
    try: kom=EY.tspl_komutlari(r['ad'],r['url'])
    except ValueError as e: return Response(str(e),status=400,mimetype='text/plain')
    return Response(EY.onizleme_png(kom),mimetype='image/png')
@app.route('/qr-cikar/<int:link_id>/yazdir',methods=['POST'])
@login_required
def qr_cikar_yazdir(link_id):
    r=qr_hedef_bul(link_id)
    try: adet=max(1,min(20,int(request.form.get('adet','1') or 1)))
    except ValueError: adet=1
    ok,mesaj=EY.etiket_bas(r['ad'],r['url'],adet=adet)
    log_olay(f'QR etiketi {"basıldı" if ok else "BASILAMADI"}: {r["ad"]} – {mesaj}')
    return _yazdir_cevap(ok,mesaj,ad=r['ad'])

@app.route('/qr-cikar/numara/onizleme.png',methods=['POST'])      # POST: telefon/IBAN/yazı adres çubuğuna, erişim günlüğüne ve tarayıcı geçmişine girmesin
@login_required
def qr_cikar_numara_onizleme():
    try: kom=EY.tspl_numara(request.form.get('n',''))
    except ValueError as e: return Response(str(e),status=400,mimetype='text/plain')
    return Response(EY.onizleme_png(kom,EY.numara_ofset()),mimetype='image/png')
@app.route('/qr-cikar/numara/yazdir',methods=['POST'])
@login_required
def qr_cikar_numara_yazdir():
    # Numara KAYDEDİLMEZ (müşteriye hediye parça için tek seferlik etiket); günlüğe yalnız son 4 hane yazılır.
    try: adet=max(1,min(20,int(request.form.get('adet','1') or 1)))
    except ValueError: adet=1
    n=request.form.get('numara','')
    ok,mesaj=EY.numara_bas(n,adet=adet)
    log_olay(f'Numara etiketi {"basıldı" if ok else "BASILAMADI"}: …{re.sub(chr(92)+"D","",n)[-4:]} – {mesaj}')
    return _yazdir_cevap(ok,mesaj)

def _yazi_girdi(kaynak):
    """Yazı sekmesi: satırlar (en çok 3) ve boyut. Yazı bir yere KAYDEDİLMEZ."""
    return kaynak.getlist('s')[:6], (kaynak.get('boyut') or 'otomatik').strip()
@app.route('/qr-cikar/yazi/onizleme.png',methods=['POST'])
@login_required
def qr_cikar_yazi_onizleme():
    satirlar,boyut=_yazi_girdi(request.form)
    try: kom=EY.tspl_yazi(satirlar,boyut)
    except ValueError as e: return Response(str(e),status=400,mimetype='text/plain')
    return Response(EY.onizleme_png(kom,EY.numara_ofset()),mimetype='image/png')
@app.route('/qr-cikar/yazi/yazdir',methods=['POST'])
@login_required
def qr_cikar_yazi_yazdir():
    # Yazı (ör. IBAN) KAYDEDİLMEZ ve günlüğe yazılmaz; günlüğe yalnız satır sayısı gider.
    try: adet=max(1,min(20,int(request.form.get('adet','1') or 1)))
    except ValueError: adet=1
    satirlar,boyut=_yazi_girdi(request.form)
    ok,mesaj=EY.yazi_bas(satirlar,boyut,adet=adet)
    log_olay(f'Yazı etiketi {"basıldı" if ok else "BASILAMADI"} ({len([x for x in satirlar if x.strip()])} satır) – {mesaj}')
    return _yazdir_cevap(ok,mesaj)

@app.route('/qr-cikar/iban/onizleme.png',methods=['POST'])
@login_required
def qr_cikar_iban_onizleme():
    try: kom=EY.tspl_iban(request.form.get('iban',''),request.form.get('ad',''))
    except ValueError as e: return Response(str(e),status=400,mimetype='text/plain')
    return Response(EY.onizleme_png(kom,EY.numara_ofset()),mimetype='image/png')
@app.route('/qr-cikar/iban/yazdir',methods=['POST'])
@login_required
def qr_cikar_iban_yazdir():
    # IBAN ve ad soyad KAYDEDİLMEZ ve günlüğe yazılmaz.
    try: adet=max(1,min(20,int(request.form.get('adet','1') or 1)))
    except ValueError: adet=1
    ok,mesaj=EY.iban_bas(request.form.get('iban',''),request.form.get('ad',''),adet=adet)
    log_olay(f'IBAN etiketi {"basıldı" if ok else "BASILAMADI"} – {mesaj}')
    return _yazdir_cevap(ok,mesaj)

# ===================== YARDIMCILAR (API) =====================
def api_login_required(v):
    # Sayfa yönlendirmesi yerine JSON 401 döner (fetch ile çağrıldığı için).
    @wraps(v)
    def w(*a,**kw):
        if not giris_var(): return jsonify(ok=False,hata='Oturum süresi dolmuş. Sayfayı yenileyip tekrar giriş yap.'),401
        return v(*a,**kw)
    return w

# ===================== HIZLI İŞ EMRİ (tek ekran) =====================
def arac_bul(db,plaka):
    sel="SELECT a.*,m.ad_soyad,m.telefon FROM araclar a JOIN musteriler m ON m.id=a.musteri_id WHERE "
    r=db.execute(sel+"a.plaka=?",(plaka,)).fetchone()       # plakalar normalize saklanır -> UNIQUE indeksle anında
    return r or db.execute(sel+"REPLACE(REPLACE(a.plaka,' ',''),'-','')=?",(plaka,)).fetchone()   # normalize edilememiş eski kayıt için
def musteri_bul_tel(db,tel):
    for m in db.execute("SELECT id,ad_soyad,telefon FROM musteriler WHERE telefon IS NOT NULL AND telefon!=''"):
        if temiz_tel(m['telefon'])==tel: return m
    return None

def islem_ekle_kaydet(db,ham):
    """Eklediklerim listesine işlem ekler. (hata_metni|None, ad, yeni_mi) döner; iş emri sayfası ve Eklediklerim sayfası aynı kuralı kullanır."""
    ad=re.sub(r'\s+',' ',str(ham or '')).strip().strip(',')[:40]
    if len(ad)<2: return 'En az 2 harf yaz.',ad,False
    ad=ad[:1].replace('i','İ').upper()+ad[1:]
    var={fold(x):x for x in tum_islemler(db)}          # Türkçe harf/büyük-küçük duyarsız: "LPG TANK DEĞİŞİMİ" = "Lpg tank değişimi"
    if fold(ad) in var: return None,var[fold(ad)],False
    db.execute('INSERT OR IGNORE INTO ozel_islem(ad,olusturuldu_at) VALUES(?,?)',(ad,now())); db.commit(); log_olay(f'Yeni işlem eklendi: {ad}')
    return None,ad,True
@app.route('/api/islem-ekle',methods=['POST'])
@api_login_required
def api_islem_ekle():
    hata,ad,yeni=islem_ekle_kaydet(get_db(),_json_govde().get('ad'))
    if hata: return jsonify(ok=False,hata=hata),400
    return jsonify(ok=True,ad=ad,yeni=yeni)
@app.route('/api/islem-sil',methods=['POST'])
@api_login_required
def api_islem_sil():
    ad=_json_govde().get('ad'); ad=re.sub(r'\s+',' ',ad).strip() if isinstance(ad,str) else ''
    if not ad: return jsonify(ok=False,hata='Geçersiz işlem.'),400
    db=get_db(); c=db.execute('DELETE FROM ozel_islem WHERE ad=? COLLATE NOCASE',(ad,))
    db.commit()
    if c.rowcount: log_olay(f'Eklenen işlem silindi: {ad}')
    return jsonify(ok=True,silindi=bool(c.rowcount))
@app.route('/api/plaka/<plaka>')
@api_login_required
def api_plaka(plaka):
    p=temiz_plaka(plaka); db=get_db(); a=arac_bul(db,p) if p else None
    if not a: return jsonify(bulundu=False,plaka=p)
    acik=db.execute("SELECT COUNT(*) FROM is_emirleri WHERE arac_id=? AND durum!='Tamamlandı'",(a['id'],)).fetchone()[0]
    son=db.execute("SELECT gelis_at,COALESCE(NULLIF(yapilan_islem,''),NULLIF(gelis_nedeni,'')) islem,giris_km FROM is_emirleri WHERE arac_id=? ORDER BY id DESC LIMIT 1",(a['id'],)).fetchone()
    return jsonify(bulundu=True,plaka=p,musteri_adi=a['ad_soyad'],telefon=tel_goster(a['telefon']),marka=a['marka'] or '',model=a['model'] or '',acik_is_emri=acik,
        son_gelis=(datetime.strptime(son['gelis_at'][:10],'%Y-%m-%d').strftime('%d.%m.%Y') if son and son['gelis_at'] else None),
        son_islem=(son['islem'] if son else None),son_km=(son['giris_km'] if son else None) or a['kilometre'])

# ===================== CİHAZ ADI + HAREKET KAYDI (hangi cihaz ne yaptı) =====================
# Telefon/bilgisayar ilk girişte kendine ad verir ("Usta telefonu"). Ad sunucuda durur; telefonda yalnızca imzalı bir kimlik (cihaz kartı, 400 gün) bulunur.
# Aynı ad birden çok cihazda kullanılabilir; ayırt etmek için adın yanında kısa kod (#7F3A) görünür. Kayıtlar HAREKET_GUN gün saklanır, sonra silinir.
# Hareket kaydında müşteri adı ve telefon YOKTUR; yalnızca plaka, kayıt numarası, cihaz, IP ve ne yapıldığı yazılır.
CIHAZ_COOKIE='cihaz'; CIHAZ_OMUR=400*24*3600; HAREKET_GUN=180      # tarayıcılar çerez ömrünü en fazla ~400 güne indirir
HAREKET_ATLA=('Giriş başarısız','ENTEGRASYON geçersiz')                # saldırı denemeleri veritabanını şişirmesin (dosya günlüğünde kalır)
_cihaz_ser=URLSafeSerializer(SECRET_KEY,salt='servis-cihaz-v1')
_hareket_temizlendi={}
def _cihaz_dukkan(): return 0                       # tek dükkân (kendi bilgisayarı)
def _cihaz_cookie_yaz(r,cid):
    k=get_db().execute('SELECT kod FROM cihazlar WHERE id=?',(cid,)).fetchone()      # kod da imzalanır: veritabanı yedekten dönse bile kart başka cihazın adını almaz
    r.set_cookie(CIHAZ_COOKIE,_cihaz_ser.dumps({'i':cid,'d':_cihaz_dukkan(),'k':k['kod'] if k else ''}),max_age=CIHAZ_OMUR,httponly=True,samesite='Lax',secure=bool(app.config.get('SESSION_COOKIE_SECURE')))
def _cihaz_oku():
    """Cihaz kartından (imzalı çerez) bu cihazın kaydını döner; kart yoksa/bozuksa None."""
    if '_cihaz' in g: return g._cihaz
    c=None; v=request.cookies.get(CIHAZ_COOKIE)
    if v:
        try:
            p=_cihaz_ser.loads(v)
            if isinstance(p,dict) and p.get('d')==_cihaz_dukkan():
                c=get_db().execute('SELECT id,ad,kod,son_gorulme_at FROM cihazlar WHERE id=?',(int(p.get('i')),)).fetchone()
                if c and p.get('k',c['kod'])!=c['kod']: c=None
        except (BadSignature,ValueError,TypeError): c=None
    g._cihaz=c; return c
def _cihaz_etiket(c): return f"{c['ad']} · #{c['kod']}"
def _cihaz_ad_temiz(v):
    ad=re.sub(r'\s+',' ',str(v or '')).strip()
    return ad if 2<=len(ad)<=30 and ad.isprintable() else None
def _cihaz_geri(v):
    v=str(v or ''); return v if v.startswith('/') and not v.startswith('//') and '\\' not in v and len(v)<200 and v.isprintable() else url_for('dashboard')
def _hareket_kuyruk(mesaj):
    """log_olay'dan çağrılır: olayı cihaz bilgisiyle sıraya alır; yanıt başarıyla bitince hareket_yaz veritabanına yazar."""
    if not has_request_context() or str(mesaj).startswith(HAREKET_ATLA): return
    try:
        if request.path.startswith('/api/v1/'): cid,et=None,'Dış sistem (API)'
        else:
            c=_cihaz_oku()      # imzalı cihaz kartı yeterli: giriş anında da (oturum henüz açılmadan) cihaz adı yazılır
            cid,et=(c['id'],_cihaz_etiket(c)) if c else (None,'—')
        g.setdefault('_hareket',[]).append((now(),cid,et,str(client_ip())[:45],str(mesaj)[:300]))
    except Exception: app.logger.exception('Hareket sıraya alınamadı')
@app.after_request
def hareket_yaz(r):
    try:
        olaylar=g.pop('_hareket',None); c=g.get('_cihaz'); yaz=bool(olaylar) and r.status_code<400
        yenile=bool(c) and (c['son_gorulme_at'] or '')[:10]!=now()[:10]       # günde bir: son görülme + kartın ömrünü yenile
        if yaz or yenile:
            db=get_db()
            if not db.in_transaction:
                if yaz: db.executemany('INSERT INTO hareketler(zaman,cihaz_id,cihaz,ip,olay) VALUES(?,?,?,?,?)',olaylar)
                if yenile: db.execute('UPDATE cihazlar SET son_gorulme_at=? WHERE id=?',(now(),c['id'])); _cihaz_cookie_yaz(r,c['id'])
                gun=now()[:10]; anahtar=_cihaz_dukkan()
                if _hareket_temizlendi.get(anahtar)!=gun:
                    sinir=(local_now()-timedelta(days=HAREKET_GUN)).strftime('%Y-%m-%d %H:%M:%S'); db.execute('DELETE FROM hareketler WHERE zaman<?',(sinir,))
                    db.execute('DELETE FROM cihazlar WHERE son_gorulme_at<? AND id NOT IN (SELECT DISTINCT cihaz_id FROM hareketler WHERE cihaz_id IS NOT NULL)',(sinir,)); _hareket_temizlendi[anahtar]=gun      # kullanılmayan eski cihaz kartları da temizlenir
                db.commit()
    except Exception: app.logger.exception('Hareket kaydı yazılamadı')
    return r
_CIHAZ_MUAF=('static','login','logout','saglik','qr_arac','anasayfa','cihaz_adi','cihaz_adi_kaydet','sifre_degistir')
@app.before_request
def cihaz_kapisi():
    """Giriş yapmış ama adı olmayan cihazı 'Bu cihaza ad ver' sayfasına yönlendirir (atlanamaz)."""
    if not app.config.get('CIHAZ_KAPISI',True): return
    ep=request.endpoint or ''
    if ep in _CIHAZ_MUAF or ep.startswith(('yonetici','ent_')) or request.path.startswith('/api/v1/'): return
    if not giris_var() or _cihaz_oku(): return
    if request.path.startswith('/api/'): return jsonify(ok=False,hata='Önce bu cihaza ad ver: sayfayı yenile.'),403
    if request.method!='GET': flash('Önce bu cihaza bir ad ver, sonra işlemi tekrarla.','warning'); return redirect(url_for('cihaz_adi'))
    return redirect(url_for('cihaz_adi',geri=request.full_path.rstrip('?')))
@app.route('/cihaz-adi')
@login_required
def cihaz_adi():
    if _cihaz_oku(): return redirect(url_for('dashboard'))
    return render_template('cihaz_adi.html',geri=_cihaz_geri(request.args.get('geri')) if request.args.get('geri') else '')
@app.route('/cihaz-adi',methods=['POST'])
@login_required
def cihaz_adi_kaydet():
    if _cihaz_oku(): return redirect(url_for('dashboard'))
    ad=_cihaz_ad_temiz(request.form.get('ad'))
    if not ad: flash('Cihaz adı 2-30 karakter olmalı.','danger'); return redirect(url_for('cihaz_adi'))
    db=get_db()
    for _ in range(20):
        kod=secrets.token_hex(2).upper()
        if not db.execute('SELECT 1 FROM cihazlar WHERE kod=?',(kod,)).fetchone(): break
    cid=db.execute('INSERT INTO cihazlar(ad,kod,olusturuldu_at,son_gorulme_at) VALUES(?,?,?,?)',(ad,kod,now(),now())).lastrowid; db.commit()
    g._cihaz={'id':cid,'ad':ad,'kod':kod,'son_gorulme_at':now()}
    log_olay(f'Cihaz adı verildi: {ad} #{kod}')
    r=redirect(_cihaz_geri(request.form.get('geri'))); _cihaz_cookie_yaz(r,cid); return r
@app.route('/hareketler')
@login_required
def hareketler():
    db=get_db(); s=min(100000,max(1,request.args.get('s',1,type=int) or 1)); cid=request.args.get('cihaz',type=int)
    w=" WHERE COALESCE(h.cihaz,'')<>'Sistem'"+(' AND h.cihaz_id=?' if cid else ''); par=([cid] if cid else [])+[(s-1)*100]
    satir=db.execute("""SELECT h.zaman,COALESCE(c.ad||' · #'||c.kod,h.cihaz) cihaz,h.ip,h.olay FROM hareketler h LEFT JOIN cihazlar c ON c.id=h.cihaz_id"""+w+' ORDER BY h.id DESC LIMIT 101 OFFSET ?',par).fetchall()
    cihazlar=db.execute('SELECT c.id,c.ad,c.kod,c.son_gorulme_at son,(SELECT COUNT(*) FROM hareketler h WHERE h.cihaz_id=c.id) n FROM cihazlar c ORDER BY c.son_gorulme_at DESC').fetchall()
    return render_template('hareketler.html',satir=satir[:100],sonra=len(satir)>100,sayfa=s,cihazlar=cihazlar,cid=cid,ben=_cihaz_oku(),gun=HAREKET_GUN)
_BILDIRIM_KOTU=re.compile(r'^(İnternet bağlantısı kesildi|Cloudflare tüneli çalışmıyor|Uygulama kapalıydı)')
def bildirim_kotu_say():
    """Son 24 saatteki kesinti bildirimi sayısı (üst çubuktaki zil düğmesi ve sayfa uyarısı için). Bildirimler: scripts/baglanti_izle.py 'Sistem' olarak yazar."""
    try:
        sinir=(local_now()-timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
        return sum(1 for r in get_db().execute("SELECT olay FROM hareketler WHERE cihaz='Sistem' AND zaman>=?",(sinir,)) if _BILDIRIM_KOTU.match(r['olay'] or ''))
    except sqlite3.Error: return 0
@app.route('/bildirimler')
@login_required
def bildirimler():
    db=get_db(); s=min(100000,max(1,request.args.get('s',1,type=int) or 1))
    ham=db.execute("SELECT zaman,olay FROM hareketler WHERE cihaz='Sistem' ORDER BY id DESC LIMIT 101 OFFSET ?",((s-1)*100,)).fetchall()
    satir=[]
    for r in ham[:100]:
        baslik,_,aciklama=(r['olay'] or '').partition('\n')
        satir.append({'zaman':r['zaman'],'baslik':baslik,'aciklama':aciklama,'kotu':bool(_BILDIRIM_KOTU.match(baslik))})
    return render_template('bildirimler.html',satir=satir,sonra=len(ham)>100,sayfa=s,kotu24=bildirim_kotu_say())
@app.route('/hareketler/cihaz/<int:cid>',methods=['POST'])
@login_required
def hareketler_cihaz_ad(cid):
    db=get_db(); c=db.execute('SELECT id,ad,kod FROM cihazlar WHERE id=?',(cid,)).fetchone()
    if not c: abort(404)
    ad=_cihaz_ad_temiz(request.form.get('ad'))
    if not ad: flash('Cihaz adı 2-30 karakter olmalı.','danger'); return redirect(url_for('hareketler'))
    db.execute('UPDATE cihazlar SET ad=? WHERE id=?',(ad,cid)); db.commit(); log_olay(f'Cihaz yeniden adlandırıldı: {c["ad"]} → {ad} #{c["kod"]}')
    flash('Cihaz adı güncellendi.','success'); return redirect(url_for('hareketler'))

# ===================== EKLEDİKLERİM (kendi işlem listem) =====================
@app.route('/eklediklerim')
@login_required
def eklediklerim():
    return render_template('eklediklerim.html',liste=get_db().execute('SELECT id,ad FROM ozel_islem ORDER BY ad COLLATE NOCASE').fetchall())
@app.route('/eklediklerim/ekle',methods=['POST'])
@login_required
def eklediklerim_ekle():
    # virgülle ayrılmış birden çok işlem aynı anda eklenebilir: "Lpg tank, Egzoz kaynağı"
    eklenen=[]; var=[]
    for parca in request.form.get('ad','').split(','):
        if not parca.strip(): continue
        hata,ad,yeni=islem_ekle_kaydet(get_db(),parca)
        if hata: flash(f'“{parca.strip()}”: {hata}','danger'); continue
        (eklenen if yeni else var).append(ad)
    if eklenen: flash('Eklendi: '+', '.join(eklenen),'success')
    if var: flash('Zaten listede var: '+', '.join(var),'warning')
    if not eklenen and not var and not request.form.get('ad','').strip(): flash('Eklemek için bir işlem yaz.','danger')
    return redirect(url_for('eklediklerim'))
@app.route('/eklediklerim/sil/<int:islem_id>',methods=['POST'])
@login_required
def eklediklerim_sil(islem_id):
    db=get_db(); r=db.execute('SELECT ad FROM ozel_islem WHERE id=?',(islem_id,)).fetchone()
    if not r: abort(404)
    db.execute('DELETE FROM ozel_islem WHERE id=?',(islem_id,)); db.commit(); log_olay(f'Eklenen işlem silindi: {r["ad"]}')
    flash(f'Silindi: {r["ad"]} (eski iş emirleri değişmez).','success'); return redirect(url_for('eklediklerim'))

ISIMSIZ_ON_EK='İSİMSİZ'   # isim girilmeden açılan kayıtlarda müşteri adı: "İSİMSİZ"
_HIZLI_ISLENEN={}                          # form kimliği -> [zaman, yönlendirme adresi]; çift gönderimde ikinci iş emri açılmasın
_HIZLI_KILIT=threading.Lock(); _HIZLI_SURE=600
@app.route('/is-emirleri/hizli',methods=['POST'])
@login_required
def is_emri_hizli():
    """Aynı form iki kez gelirse (yavaş bağlantıda çift dokunma / tarayıcının yeniden göndermesi) ikinci iş emri açılmaz.
    Form her açılışta rastgele bir kimlik taşır; kimlik başarıyla kullanıldıysa (veya şu an işleniyorsa) ikinci istek ilkinin sonucuna yönlenir.
    Hatalı/başarısız gönderimde kimlik serbest bırakılır, düzeltip tekrar gönderebilirsin. Kimlik yoksa eski davranış aynen sürer."""
    fid=request.form.get('form_id','').strip()[:40]
    if not fid: return _hizli_isle()
    with _HIZLI_KILIT:
        simdi=time.time()
        for k in [k for k,v in _HIZLI_ISLENEN.items() if simdi-v[0]>_HIZLI_SURE]: _HIZLI_ISLENEN.pop(k,None)
        var=_HIZLI_ISLENEN.get(fid)
        if var is None: _HIZLI_ISLENEN[fid]=[simdi,None]
    if var is None:      # bellekte yoksa kalıcı kayda bak (sunucu yeniden başladıysa): iş emri zaten açılmışsa ikincisi açılmaz
        try: kalici=get_db().execute("SELECT 1 FROM entegrasyon_kayit WHERE kayit_no=? AND durum='form'",('form:'+fid,)).fetchone()
        except sqlite3.Error: kalici=None
        if kalici:
            with _HIZLI_KILIT: _HIZLI_ISLENEN.pop(fid,None)
            flash('Bu iş emri zaten açıldı; ikinci kez kaydedilmedi.','info')
            return redirect(url_for('is_emirleri'))
    if var is not None:
        flash('Bu iş emri zaten açıldı; ikinci kez kaydedilmedi.','info')
        return redirect(var[1] or url_for('is_emirleri'))
    try: r=make_response(_hizli_isle())       # hata sayfası (gövde, durum) çifti dönebilir; yanıt nesnesine çevrilir
    except BaseException:
        with _HIZLI_KILIT: _HIZLI_ISLENEN.pop(fid,None)
        raise
    with _HIZLI_KILIT:
        if r.status_code==302 and fid in _HIZLI_ISLENEN: _HIZLI_ISLENEN[fid][1]=r.headers.get('Location')
        else: _HIZLI_ISLENEN.pop(fid,None)
    return r
def _ad_farkli(yazilan,kayitli):
    """Hızlı iş emrinde yazılan ad, telefondaki müşterinin adından gerçekten farklı mı? Boş/İSİMSİZ adlar ve biri diğerinin başı olan adlar (Ali / Ali Yılmaz) aynı sayılır."""
    a=fold(yazilan or '').strip(); b=fold(kayitli or '').strip()
    if not a or not b or a.startswith(fold(ISIMSIZ_ON_EK)) or b.startswith(fold(ISIMSIZ_ON_EK)): return False
    return not (a==b or a.startswith(b+' ') or b.startswith(a+' '))
def _hizli_isle():
    f=request.form
    form={k:f.get(k,'').strip() for k in ['plaka','musteri_ad','telefon','yapilan_islem','gelis_nedeni','marka','marka_diger','model','giris_km','notlar','hasar','tel_karar']}
    ozel=bool(f.get('ozel_plaka')); form['ozel_plaka']=ozel
    def hata(m): return yeni_render(form,m,400)
    plaka=temiz_plaka(form['plaka'])
    if not plaka: return hata('Plaka gerekli.')
    if not ozel and not PLAKA_RE.match(plaka): return hata('Plaka biçimi geçersiz. Örnek: 35 ABC 123 (il kodu 01-81, 1-3 harf, 2-4 rakam). Özel/yabancı plakaysa kutuyu işaretle.')
    if len(plaka)>12: return hata('Plaka çok uzun.')
    km=_km_rakam(form['giris_km'])
    if km is None: return hata('Giriş KM geçersiz: yalnızca rakam gir (eksi işareti ve harf kabul edilmez).')
    km=km or None
    if not km: return hata('Giriş KM zorunludur.')
    if len(km)>7: return hata('Giriş KM çok büyük görünüyor, kontrol et.')
    km=str(int(km))
    marka=marka_al(form); model=form['model'][:40].strip()
    db=get_db(); t=now(); yeni_arac=False; notu=''
    try:
        a=arac_bul(db,plaka)
        if a:
            arac_id=a['id']; ad=a['ad_soyad']
            c=kimlik_celiskisi(a['marka'],a['model'],marka,model)     # sunucu tarafı savunma: kayıtlı plakaya başka araç yazılmaz
            if c: return hata(f'Bu plaka ({plaka_goster(plaka)}) başka bir araç olarak kayıtlı: {c}. Plakayı kontrol et; yanlış plaka başka aracın kaydına yazılır.')
            if not ((a['marka'] or '').strip() and (a['model'] or '').strip()):      # kayıtlı ama marka/model eksik araç: şimdi tamamlanır
                marka=marka or (a['marka'] or '').strip(); model=model or (a['model'] or '').strip()
                if marka or model: db.execute('UPDATE araclar SET marka=?,model=?,guncellendi_at=? WHERE id=?',(marka,model,t,arac_id))
            if not (a['telefon'] or '').strip():       # kayıtlı telefon varsa form değeri yok sayılır (salt okunur alan; eski biçimli numara kaydı engellemesin)
                tel=temiz_tel(form['telefon'])
                if tel and not TEL_RE.match(tel): return hata('Telefon geçersiz. Örnek: 0532 111 22 33 (boş bırakabilirsin).')
                if tel: db.execute('UPDATE musteriler SET telefon=?,guncellendi_at=? WHERE id=?',(tel,t,a['musteri_id']))
            yeni_ad=tr_upper(form['musteri_ad'])[:100]
            if yeni_ad and (a['ad_soyad'] or '').startswith(ISIMSIZ_ON_EK):   # önceden isimsiz açılmış araç: isim şimdi girildiyse güncelle
                db.execute('UPDATE musteriler SET ad_soyad=?,guncellendi_at=? WHERE id=?',(yeni_ad,t,a['musteri_id'])); ad=yeni_ad
        else:
            # İsim, telefon, marka ve model zorunlu DEĞİL. Girildiyse telefon biçimi doğrulanır; isim boşsa plakadan geçici bir ad verilir.
            ad=tr_upper(form['musteri_ad'])[:100]; tel=temiz_tel(form['telefon'])
            if tel and not TEL_RE.match(tel): return hata('Telefon geçersiz. Örnek: 0532 111 22 33 (boş bırakabilirsin).')
            m=musteri_bul_tel(db,tel) if tel else None
            if m and form.get('tel_karar')!='ayri' and form.get('tel_karar')!='ayni' and _ad_farkli(ad,m['ad_soyad']):
                return yeni_render(form,None,409,tel_sor=dict(ad=m['ad_soyad'],yazilan=ad))      # ikisini de kullanıcı seçer: aynı kişi / ayrı müşteri
            if m and form.get('tel_karar')!='ayri': mid=m['id']; notu=f' (telefon {m["ad_soyad"]} adına kayıtlıydı, araç ona eklendi)'; ad=m['ad_soyad']
            else:
                if not ad: ad=ISIMSIZ_ON_EK        # isim boşsa yalnızca "İSİMSİZ" yazılır; plaka AYRI alanda tutulur, isme karışmaz
                mid=db.execute('INSERT INTO musteriler(ad_soyad,telefon,olusturuldu_at,guncellendi_at) VALUES(?,?,?,?)',(ad,tel or None,t,t)).lastrowid
            arac_id=db.execute('INSERT INTO araclar(musteri_id,plaka,marka,model,kilometre,lpg_durumu,qr_token,olusturuldu_at,guncellendi_at) VALUES(?,?,?,?,?,0,?,?,?)',(mid,plaka,marka,model,km,secrets.token_urlsafe(18),t,t)).lastrowid; yeni_arac=True
        ie_id=db.execute('INSERT INTO is_emirleri(arac_id,tarih,yapilan_islem,durum,notlar,gelis_at,giris_km,olusturuldu_at,guncellendi_at,kaynak,hasar) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (arac_id,t[:10],(form['yapilan_islem'] or form['gelis_nedeni'])[:1000] or None,'Devam Ediyor',form['notlar'][:1000],t,km,t,t,'form',hasar_temizle(form['hasar']))).lastrowid
        arac_km_guncelle(db,arac_id)
        fid=request.form.get('form_id','').strip()[:40]
        if fid:      # form kimliği iş emriyle AYNI işlemde kalıcı yazılır (yeni tablo yok; durum='form' satırları hiçbir listede görünmez)
            db.execute("DELETE FROM entegrasyon_kayit WHERE durum='form' AND olusturuldu_at<?",((local_now()-timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'),))
            if db.execute("INSERT OR IGNORE INTO entegrasyon_kayit(kayit_no,is_emri_id,arac_id,yeni_arac,durum,olusturuldu_at) VALUES(?,?,?,?,'form',?)",('form:'+fid,ie_id,arac_id,int(yeni_arac),t)).rowcount==0:
                db.rollback(); flash('Bu iş emri zaten açıldı; ikinci kez kaydedilmedi.','info'); return redirect(url_for('is_emirleri'))
        db.commit()
    except sqlite3.Error:
        db.rollback(); app.logger.exception('Hızlı iş emri DB hatası')
        return hata('Kaydedilemedi (veritabanı hatası). Tekrar dene.')
    log_olay(f'İş emri açıldı: {plaka_goster(plaka)}'+(' (yeni araç)' if yeni_arac else ''))
    if yeni_arac:    # yeni araç: doğrudan "Etiketi çıkar" ekranı (usta tek dokunuşla etiketi basar)
        return redirect(url_for('arac_qr',arac_id=arac_id,yeni=1))
    flash(f'İş emri açıldı: {plaka_goster(plaka)} — {ad}'+notu,'success')
    return redirect(url_for('is_emirleri'))

# ===================== DIŞ SİSTEM ENTEGRASYONU (muhasebe/servis yazılımı -> Servis Defteri) =====================
# Akış: usta Servis Defteri'nde plaka+km ile iş emrini açar; karşı sistem (ör. muhasebe programı) kayıt açınca POST /api/v1/is-emirleri çağırır.
# Varsayılan olarak yeni iş emri açmaz; ENTEGRASYON_YENI_KAYIT=1 ise yalnızca araç/açık iş emri yokken açabilir.
# Tek güvenilir eşleşme yoksa (plaka kayıtsız / açık iş emri yok / birden fazla açık / km tutmuyor / iş emri çok eski) kayıt
# "Dış sistem" sayfasındaki Karar bekleyen sekmesine düşer (kalıcı olarak saklanır); kimse rastgele seçilmez.
# İŞLEM: karşı sistem (muhasebe) son karardır -> gelen "yapilan_islem" mevcut "Yapılan işlem" alanının YERİNE yazılır; ustanın yazdığı eski metin saklanmaz (nota da yazılmaz).
# Eski "gelis_nedeni" sütununa dokunulmaz (uygulamada artık yalnız "İşlemler" alanı kullanılır).
# Kimlik: API anahtarı (.env: ENTEGRASYON_API_ANAHTARI), "Authorization: Bearer <anahtar>" veya "X-API-Key". Anahtar yoksa uç nokta KAPALIDIR (404).
ENT_API_ANAHTARI=os.environ.get('ENTEGRASYON_API_ANAHTARI','').strip()
ENT_KM_TOLERANS=env_sayi('ENTEGRASYON_KM_TOLERANS',50,0,100000,tam=True)        # ustanın km'si ile gelen km en çok bu kadar farklı olabilir
ENT_GUN_ARALIGI=env_sayi('ENTEGRASYON_GUN_ARALIGI',5.0,0,3650)        # açık iş emri bundan eskiyse (gün) otomatik bağlanmaz
ENT_KAYIT_NO_ZORUNLU=os.environ.get('ENTEGRASYON_KAYIT_NO_ZORUNLU','0').strip()=='1'
ENT_HTTPS_ZORUNLU=os.environ.get('ENTEGRASYON_HTTPS_ZORUNLU','1').strip()!='0'   # düz http gelirse anahtar kabul edilmez (HTTPS_REQUIRED)
ENT_YENI_KAYIT=os.environ.get('ENTEGRASYON_YENI_KAYIT','0').strip()=='1'         # 1: eşleşme yoksa yeni iş emri açılır (varsayılan 0: incelemeye alınır)
_ent_hatali={}
EMAIL_RE=re.compile(r'^[^@\s]{1,64}@[^@\s]{1,200}\.[^@\s]{2,}$')
_ENT_GIZLI_ALAN={'telefon','tel','adres','eposta','e-posta','email','phone','address','musteri_ad'}
_ENT_KAYDEDILEBILIR_ALAN={
    'kayit_no','plaka','ozel_plaka','km','marka','model','musteri_ad',
    'telefon','tel','phone','adres','address','eposta','e-posta','email',
    'yapilan_islem','durum','gelis_zamani','gidis_zamani','not','notlar',
    'ziyaret_no','belge_turu','belge_durumu','belge_tarihi','belge_surumu','belge_temizle','kalemler',
}
_ENT_KALEM_ALAN={'aciklama','miktar','birim','birim_fiyat','tutar'}       # kalemler içinde saklanabilen alanlar (başka anahtar kaydedilmez)
def _ent_kalem_maskele(o):
    """kalemler listesi: yalnızca bilinen kalem alanları ve yalnızca düz değerler (iç içe nesne/liste saklanmaz); en çok 100 kalem.
    Form isteğinde kalemler JSON metni olarak gelir: metinse çözülür. Liste değilse/çözülemezse None (hiçbir şey saklanmaz)."""
    if isinstance(o,str):
        try: o=json.loads(o)
        except (ValueError,RecursionError): return None
    if not isinstance(o,list): return None
    return [{k:x[k] for k in x if str(k).strip().lower() in _ENT_KALEM_ALAN and (x[k] is None or isinstance(x[k],(str,int,float,bool)))} for x in o[:100] if isinstance(x,dict)]
def _ent_maskele(govde):
    """Hata kaydında yalnızca bilinen API alanlarını tutar; kişisel ve bilinmeyen alanları saklamaz."""
    govde=str(govde or '')
    def temizle(o):
        if isinstance(o,dict):
            r={}
            for k in o:
                ad=str(k).strip().lower()
                if ad not in _ENT_KAYDEDILEBILIR_ALAN: continue
                if ad=='kalemler':
                    kl=_ent_kalem_maskele(o[k])
                    if kl is not None: r[k]=kl
                else: r[k]='***' if ad in _ENT_GIZLI_ALAN and o[k] not in (None,'') else temizle(o[k])
            return r
        if isinstance(o,list): return [temizle(x) for x in o]
        return o
    try:
        parsed=json.loads(govde)
        return json.dumps(temizle(parsed),ensure_ascii=False) if isinstance(parsed,dict) else '[İstek gövdesi çözümlenemedi; içerik güvenlik için kaydedilmedi.]'
    except (ValueError,RecursionError):
        if '=' in govde:
            from urllib.parse import parse_qsl
            q=parse_qsl(govde,keep_blank_values=True)
            izinli=[]
            for k,v in q:
                ad=k.strip().lower()
                if ad not in _ENT_KAYDEDILEBILIR_ALAN: continue
                if ad=='kalemler':          # JSON metni: çözülüp süzülür, çözülemiyorsa saklanmaz
                    kl=_ent_kalem_maskele(v)
                    if kl is not None: izinli.append((k,json.dumps(kl,ensure_ascii=False)))
                else: izinli.append((k,'***' if ad in _ENT_GIZLI_ALAN and v else v))
            if izinli: return '&'.join(quote(str(k),safe='')+'='+quote(str(v),safe='') for k,v in izinli)
        return '[İstek gövdesi çözümlenemedi; içerik güvenlik için kaydedilmedi.]'
def _ent_hata_kaydet(kayit_no,hata):
    try:
        db=get_db(); db.execute('INSERT INTO entegrasyon_hata(zaman,kayit_no,hata,govde) VALUES(?,?,?,?)',(now(),str(kayit_no or '')[:64],hata[:300],_ent_maskele(request.get_data(as_text=True) or (json.dumps(request.form.to_dict(),ensure_ascii=False) if request.form else ''))[:2000])); db.commit()
        db.execute('DELETE FROM entegrasyon_hata WHERE id NOT IN (SELECT id FROM entegrasyon_hata ORDER BY id DESC LIMIT 500)'); db.commit()
    except Exception: app.logger.exception('entegrasyon_hata yazılamadı')      # maskeleme/yazma hatası asıl hata yanıtını bozmasın
    log_olay(f'ENTEGRASYON reddedildi ({kayit_no}): {hata}')
def _ent_zaman(x):
    """ISO 8601 (saat dilimli olabilir: 2026-10-22T14:30:00+03:00 / ...Z) veya 'YYYY-MM-DD HH:MM' -> yerel 'YYYY-MM-DD HH:MM:SS'; geçersizse None."""
    x=str(x or '').strip()
    if not x: return None
    try:
        dt=datetime.fromisoformat(x.replace('Z','+00:00'))
        if dt.tzinfo is not None:
            dt=to_local_naive(dt)
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    except (ValueError, OverflowError): return _zaman_duzelt(x)
def _km_rakam(v):
    """API'den gelen km'yi rakam dizisine çevirir: 45000.0 -> '45000'; '45.000' (binlik nokta) -> '45000'; '45000,5' -> '45000'."""
    if v is None or isinstance(v,bool): return ''
    if isinstance(v,(int,float)):
        try: return str(int(round(v))) if v>=0 else None         # negatif / NaN / sonsuz: geçersiz
        except (ValueError,OverflowError): return None
    s=str(v).strip()
    if not s: return ''
    if not re.fullmatch(r'[0-9\s.,]+',s): return None            # harf, eksi işareti, liste/sözlük gibi değerler sessizce rakama çevrilmez
    m=re.fullmatch(r'(\d+)[.,]\d{1,2}',s)
    if m: return m.group(1)
    m=re.fullmatch(r'(\d{1,3}(?:[.\s]\d{3})+)(?:,\d{1,2})?',s)         # 45.000 / 120 000 / 45.000,50 (binlik ayraçlı)
    if m: return re.sub(r'\D','',m.group(1))
    return s if s.isdigit() else None                              # '1.2.3' gibi belirsiz biçimler reddedilir
def _dogru(v):
    """JSON/form değerini doğru/yanlış yapar: true, 1, 'true', 'evet' -> True; false, 0, 'false', '' -> False."""
    if isinstance(v,str): return v.strip().lower() in ('1','true','evet','on','yes')
    return bool(v)
def _ent_acik_isemirleri(db,arac_id):
    return db.execute("SELECT id,gelis_nedeni,yapilan_islem,notlar,giris_km,gelis_at,durum FROM is_emirleri WHERE arac_id=? AND durum!='Tamamlandı' ORDER BY COALESCE(gelis_at,tarih) DESC,id DESC",(arac_id,)).fetchall()
def _ent_aday_isemirleri(db,arac_id):
    """Elle bağlama seçenekleri: açık iş emirleri + aynı aracın son 5 tamamlanmışı (sonradan gelen fatura için). Otomatik eşleşmede KULLANILMAZ."""
    return list(_ent_acik_isemirleri(db,arac_id))+db.execute("SELECT id,gelis_nedeni,yapilan_islem,notlar,giris_km,gelis_at,durum FROM is_emirleri WHERE arac_id=? AND durum='Tamamlandı' ORDER BY COALESCE(gidis_at,gelis_at,tarih) DESC,id DESC LIMIT 5",(arac_id,)).fetchall()
def _ent_isle(db,ie,v,t,onceki=None,kayit_no=None):
    """Gelen kaydı MEVCUT iş emrine işler. İşlem: muhasebe son karar (yerine yazılır; eski metin islem_gecmisi tablosuna kaydedilir, nota yazılmaz).
    Marka/model: API ne derse o (eski değer notta kalır). Müşteri: yalnızca BOŞ alanlar tamamlanır. Tamamlanmış iş emri bu yoldan yeniden AÇILMAZ."""
    r=db.execute('SELECT i.yapilan_islem,i.notlar,i.giris_km,i.durum,i.gidis_at,i.arac_id,a.musteri_id,a.marka,a.model,m.ad_soyad,m.telefon,m.eposta,m.adres FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id JOIN musteriler m ON m.id=a.musteri_id WHERE i.id=?',(ie,)).fetchone()
    yap=(r['yapilan_islem'] or '').strip(); notu=(r['notlar'] or '').strip(); ek=[]
    yeni=(v.get('yapilan') or '').strip()
    if yeni and yeni.lower()!=yap.lower():
        if yap: db.execute('INSERT INTO islem_gecmisi(is_emri_id,zaman,kaynak,kayit_no,eski,yeni) VALUES(?,?,?,?,?,?)',(ie,t,'muhasebe',(kayit_no or '')[:80],yap[:1000],yeni[:1000]))   # eski metin kaybolmaz
        yap=yeni      # muhasebe son karar verir; önceki metin islem_gecmisi'nde durur
    degisen=[]
    for alan,sut,ad in (('marka','marka','Marka'),('model','model','Model')):
        y=(v.get(alan) or '').strip(); e=(r[sut] or '').strip()
        if y and y!=e:
            db.execute(f'UPDATE araclar SET {sut}=?,guncellendi_at=? WHERE id=?',(y,t,r['arac_id']))
            if e and y.lower()!=e.lower(): degisen.append(f'{ad}: {e} → {y}')
    if degisen:
        ek.append('Araç bilgisi muhasebeden güncellendi ('+', '.join(degisen)+')')
        if not getattr(g,'ent_dene',False): log_olay(f'ENTEGRASYON araç bilgisi güncellendi (araç #{r["arac_id"]}): '+', '.join(degisen))
    if v.get('notlar'): ek.append(v['notlar'])
    for e in ek:
        if e.lower() not in notu.lower(): notu=(notu+' | '+e if notu else e)
    durum=r['durum']; gidis=r['gidis_at']
    if v.get('durum') in DURUM_SECENEKLERI and not (durum=='Tamamlandı' and v['durum']!='Tamamlandı'):      # kapanmış iş emrini yeniden açmayı ustaya bırak
        durum=v['durum']; gidis=(v.get('gidis') or gidis or t) if durum=='Tamamlandı' else None
    db.execute("UPDATE is_emirleri SET yapilan_islem=?,notlar=?,giris_km=COALESCE(giris_km,?),durum=?,gidis_at=?,guncellendi_at=? WHERE id=?",(yap[:1000],_not_sigdir(notu),v.get('km'),durum,gidis,t,ie))
    for alan,sut in (('tel','telefon'),('eposta','eposta'),('adres','adres')):
        if v.get(alan) and not (r[sut] or '').strip(): db.execute(f'UPDATE musteriler SET {sut}=?,guncellendi_at=? WHERE id=?',(v[alan],t,r['musteri_id']))
    if v.get('ad') and (r['ad_soyad'] or '').startswith(ISIMSIZ_ON_EK): db.execute('UPDATE musteriler SET ad_soyad=?,guncellendi_at=? WHERE id=?',(v['ad'],t,r['musteri_id']))
    arac_km_guncelle(db,r['arac_id'])
def _ent_yeni_kayit(db,v,t):
    """Araç/iş emri açar (yalnızca incelemeden 'Yeni iş emri aç' denince ya da ENTEGRASYON_YENI_KAYIT=1 ile). (is_emri_id,arac_id,yeni_arac) döner. Etiket otomatik basılmaz."""
    plaka=v['plaka']; a=arac_bul(db,plaka); yeni=False
    if a: arac_id=a['id']
    else:
        m=musteri_bul_tel(db,v['tel']) if v.get('tel') else None
        mid=m['id'] if m else db.execute('INSERT INTO musteriler(ad_soyad,telefon,eposta,adres,olusturuldu_at,guncellendi_at) VALUES(?,?,?,?,?,?)',(v.get('ad') or ISIMSIZ_ON_EK,v.get('tel') or None,v.get('eposta') or None,v.get('adres') or None,t,t)).lastrowid
        arac_id=db.execute('INSERT INTO araclar(musteri_id,plaka,marka,model,kilometre,lpg_durumu,qr_token,olusturuldu_at,guncellendi_at) VALUES(?,?,?,?,?,0,?,?,?)',(mid,plaka,v.get('marka',''),v.get('model',''),v.get('km'),secrets.token_urlsafe(18),t,t)).lastrowid; yeni=True
    durum=v.get('durum') if v.get('durum') in DURUM_SECENEKLERI else 'Devam Ediyor'; gelis=v.get('gelis') or t
    ie=db.execute('INSERT INTO is_emirleri(arac_id,tarih,gelis_nedeni,yapilan_islem,durum,notlar,gelis_at,gidis_at,giris_km,olusturuldu_at,guncellendi_at,kaynak) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
        (arac_id,gelis[:10],'',v.get('yapilan',''),durum,v.get('notlar',''),gelis,(v.get('gidis') or t) if durum=='Tamamlandı' else None,v.get('km'),t,t,'entegrasyon')).lastrowid
    arac_km_guncelle(db,arac_id); return ie,arac_id,yeni
@app.route('/api/v1/saglik',methods=['GET'])
def ent_saglik():
    if not ENT_API_ANAHTARI: abort(404)
    return jsonify(ok=True,hizmet='servis-defteri',surum=1)
ENT_BELGE_DURUM={'aktif':'aktif','active':'aktif','iptal':'iptal','iptal edildi':'iptal','cancelled':'iptal','canceled':'iptal','iade':'iade','returned':'iade','return':'iade'}
def _ent_kalemler(x):
    """Belge satırları (yalnızca gösterim için saklanır, iş emrine yazılmaz). Geçersiz biçimde None döner."""
    if x is None or x=='' or x==[]: return []
    if not isinstance(x,list) or len(x)>100: return None
    cikti=[]
    for k in x:
        if not isinstance(k,dict): return None
        al=lambda a,n: re.sub(r'\s+',' ',str(k.get(a) if k.get(a) is not None else '')).strip()[:n]
        o={a:al(a,n) for a,n in (('aciklama',200),('miktar',20),('birim',10),('birim_fiyat',20),('tutar',20))}
        o={a:b for a,b in o.items() if b}
        if o: cikti.append(o)
    return cikti
def _ent_belge_sutun(v):
    """entegrasyon_kayit'taki belge sütunları (ziyaret_no, belge_turu, belge_durumu, belge_tarihi, belge_surumu)."""
    return (v.get('ziyaret_no') or None,v.get('belge_turu') or None,v.get('belge_durumu') or None,v.get('belge_tarihi') or None,v.get('belge_surumu'))
def _ent_cid():
    c=re.sub(r'[^A-Za-z0-9._-]','',request.headers.get('X-Request-Id','') or '')[:64]
    return c or secrets.token_hex(6)
ENT_METIN_SINIRI=1000       # yapilan_islem ve not/notlar için API'de saklanan en çok karakter
def _ent_cevap(govde,http=200,ek_baslik=None):
    """Tüm API yanıtları: correlation_id (X-Request-Id ile aynı) + hatalarda retryable eklenir; mevcut alanlar değişmez."""
    cid=getattr(g,'ent_cid',None) or _ent_cid(); g.ent_cid=cid
    govde['correlation_id']=cid
    if govde.get('ok') is False and 'retryable' not in govde: govde['retryable']=http in (429,500,502,503) or govde.get('kod')=='CONFLICT'
    if getattr(g,'ent_dene',False) and govde.get('ok') is not False: govde['dene']=True
    kes=getattr(g,'ent_kesilen',None)
    if kes and govde.get('ok') is not False:      # sessiz veri kaybı olmasın: istek kabul edildi ama metin sınırı aşıldı
        govde['kesilen_alanlar']=kes; govde['uyari']=', '.join(kes)+f' alanı {ENT_METIN_SINIRI} karakterden uzun olduğu için kesilerek kaydedildi.'
    b={'X-Request-Id':cid}; b.update(ek_baslik or {})
    return jsonify(govde),http,b
def _ent_giris():
    """Ortak kapı: API kapalıysa 404, düz http 400, hatalı anahtar 401, sıklık sınırı 429. Geçerliyse None döner."""
    if not ENT_API_ANAHTARI: abort(404)
    g.ent_cid=_ent_cid()
    sema=request_scheme()
    if ENT_HTTPS_ZORUNLU and sema=='http': return _ent_cevap(dict(ok=False,kod='HTTPS_REQUIRED',hata='Bu API yalnızca HTTPS ile kullanılır. https://… adresini kullanın (API anahtarı düz http ile gönderilmemelidir). Tünel/vekil arkasındaysanız vekil X-Forwarded-Proto: https göndermeli ve vekil adresi .env içindeki TRUSTED_PROXY_IPS ile güvenilmelidir (aynı bilgisayardaki vekil varsayılan olarak güvenilir).'),400)
    ip=limit_anahtari(client_ip()); simdi=time.time()      # IPv6 /64'e indirgenir
    if len(_ent_hatali)>500:                                   # eski IP kayıtları birikmesin (bellek sınırı)
        for _k in [k for k,t in _ent_hatali.items() if not t or simdi-t[-1]>=300]: _ent_hatali.pop(_k,None)
    if len(_ent_hatali)>5000:                                  # kesin üst sınır: en eski kayıtlar atılır
        for _k in sorted(_ent_hatali,key=lambda k:(_ent_hatali[k] or [0])[-1])[:len(_ent_hatali)-4000]: _ent_hatali.pop(_k,None)
    _ent_hatali[ip]=[t for t in _ent_hatali.get(ip,[]) if simdi-t<300]
    if len(_ent_hatali[ip])>=10: return _ent_cevap(dict(ok=False,kod='RATE_LIMITED',hata='Çok fazla hatalı anahtar denemesi, 5 dakika sonra tekrar dene.'),429,{'Retry-After':'300'})
    verilen=(request.headers.get('X-API-Key') or '').strip()
    yet=request.headers.get('Authorization','')
    if not verilen and yet.lower().startswith('bearer '): verilen=yet[7:].strip()
    if not verilen or not secrets.compare_digest(verilen.encode(),ENT_API_ANAHTARI.encode()):
        _ent_hatali[ip].append(simdi); log_olay('ENTEGRASYON geçersiz API anahtarı'); return _ent_cevap(dict(ok=False,kod='INVALID_API_KEY',hata='Geçersiz API anahtarı.'),401)
    return None
def _ent_ayni_plaka(db,ie,plaka):
    """İş emrinin aracı gelen plakayla aynı mı? (iki taraf da temiz_plaka ile normalize edilir). (satır|None, aynı_mı)"""
    r=db.execute('SELECT i.id,i.arac_id,a.plaka FROM is_emirleri i JOIN araclar a ON a.id=i.arac_id WHERE i.id=?',(ie,)).fetchone()
    return r,bool(r and temiz_plaka(r['plaka'])==plaka)
ENT_BELGE_ALANLARI=('ziyaret_no','belge_turu','belge_durumu','belge_tarihi','belge_surumu','kalemler')
def _ent_veri_oku(ham):
    """Saklı JSON -> sözlük; boş = {}, bozuk ya da sözlük değilse None."""
    try: x=json.loads(ham or '{}')
    except (ValueError,TypeError): return None
    return x if isinstance(x,dict) else None
def _ent_kayit_birlestir(eski,v,belge_sifirla=False,kalemler_bos=False):
    """Aynı kayit_no ile gelen KISMİ güncellemede saklanan kaydı korur: istekte gönderilmeyen (boş/yok) alanlar eski kayıttan taşınır,
    gönderilenler yenisiyle değişir (kalemler listesi bütünüyle yenisiyle değişir, satır bazında birleştirme yok).
    Açık temizleme: "belge_temizle": true tüm belge alanlarını, "kalemler": [] yalnızca kalemleri siler. Yalnızca SAKLANAN kaydı etkiler;
    iş emrine yazılan değerler isteğin kendisinden hesaplanır (eksik alan iş emrinde değişiklik yapmaz)."""
    s=dict(v)
    for a,x in eski.items():
        if s.get(a) not in (None,'',[]): continue
        if belge_sifirla and a in ENT_BELGE_ALANLARI: continue
        if kalemler_bos and a=='kalemler': continue
        if x in (None,'',[]): continue
        s[a]=x
    return s
def _ent_belge_yaz(db,kayit_no,v,t,temizle=False):
    """Belge sütunlarını ve saklanan içeriği günceller. v, _ent_kayit_birlestir ile birleştirilmiş TAM kayıt olmalı
    (kısmi istek doğrudan verilirse gönderilmeyen belge alanları silinirdi). Eski içerik iş emri notunda zaten korunur.
    temizle=True (belge_temizle): ziyaret_no sütunu da boşaltılır; değilse gelmeyen ziyaret_no sütunda korunur."""
    zn,bt,bd,btar,bs=_ent_belge_sutun(v)
    db.execute('UPDATE entegrasyon_kayit SET veri=?,ziyaret_no='+('?' if temizle else 'COALESCE(?,ziyaret_no)')+',belge_turu=?,belge_durumu=?,belge_tarihi=?,belge_surumu=?,guncellendi_at=? WHERE kayit_no=?',(json.dumps(v,ensure_ascii=False),zn,bt,bd,btar,bs,t,kayit_no))
def _ent_var_olan(db,var,v,t,eski_yol=True,belge_sifirla=False,kalemler_bos=False):
    """Aynı kayit_no ikinci kez geldi (muhasebe belgeyi düzeltmiş olabilir). (govde,http) döner; yazma yaptıysa çağıran commit eder.
    Birebir aynı içerik: tekrar. Plaka aynı: bağlı iş emri güncellenir (409 YOK). Plaka farklı: otomatik taşınmaz, onay bekler."""
    kn=var['kayit_no']; durum=var['durum']; ie=var['is_emri_id']
    eski=_ent_veri_oku(var['veri']); bozuk=eski is None
    v_ham=v                                   # iş emrine işlenecek değerler: isteğin kendisi (eksik alan iş emrinde değişiklik yapmaz)
    if not bozuk:
        v=_ent_kayit_birlestir(eski,v_ham,belge_sifirla,kalemler_bos)      # saklanacak kayıt: gönderilmeyen alanlar eskisinden korunur
        if eski==v:
            return {'ok':True,'tekrar':True,'durum':durum,'is_emri_id':ie,'mesaj':'Bu kayit_no daha önce işlendi, tekrar işlem yapılmadı.'},200
    sv_e,sv_y=(eski or {}).get('belge_surumu'),v_ham.get('belge_surumu')
    if isinstance(sv_e,int) and isinstance(sv_y,int) and sv_y<sv_e:
        return {'ok':True,'tekrar':False,'guncellendi':False,'eski_surum':True,'durum':durum,'is_emri_id':ie,'mesaj':f'Gelen belge sürümü ({sv_y}) kayıtlı sürümden ({sv_e}) eski; değişiklik uygulanmadı.'},200
    if durum in ('yoksayildi','isleniyor'):
        return {'ok':True,'tekrar':True,'durum':durum,'is_emri_id':ie,'mesaj':'Bu kayıt Servis Defteri\'nde yoksayılmış/işleniyor; değişiklik uygulanmadı.'},200
    if durum=='beklemede':
        _ent_belge_yaz(db,kn,v,t,belge_sifirla)
        if bozuk: return {'ok':True,'tekrar':False,'eslesti':False,'durum':'beklemede','neden':var['neden'] or '','guncellendi':True,'mesaj':'Kayıtlı içerik okunamıyordu (bozuk); yeni gönderimle yeniden yazıldı.'},202
        neden=var['neden'] or ''
        if 'ilk gönderime göre' not in neden:      # içerik düzeltildi ama eşleşme nedeni ilk gönderime göre yazılmıştı: karar verirken yanıltmasın
            neden=(neden+' ' if neden else '')+'(Kayıt sonradan düzeltilmiş olarak yeniden geldi; bu neden ilk gönderime göre.)'
            db.execute('UPDATE entegrasyon_kayit SET neden=? WHERE kayit_no=?',(neden,kn))
        return {'ok':True,'tekrar':False,'eslesti':False,'durum':'beklemede','neden':neden,'guncellendi':True,'mesaj':'Bekleyen kaydın içeriği yeni gönderimle güncellendi.'},202
    # eslesti / yeni_acildi: bağlı iş emri
    r,ayni=_ent_ayni_plaka(db,ie,v['plaka']) if ie and not bozuk else (None,False)     # bozuk kayıtta önceki durum doğrulanamaz: otomatik işleme yok
    if ayni:
        _ent_isle(db,ie,v_ham,t,onceki=eski,kayit_no=kn); _ent_belge_yaz(db,kn,v,t,belge_sifirla)
        if not getattr(g,'ent_dene',False): log_olay(f'ENTEGRASYON belge düzeltildi: {kn} · {v["plaka"]} -> iş emri #{ie}')
        return {'ok':True,'tekrar':False,'eslesti':True,'durum':'guncellendi','is_emri_id':ie,'arac_id':r['arac_id'],'yeni_arac':False,'etiket':'gerekmez'},200
    # plaka değişmiş (ya da bağlı iş emri silinmiş): yanlış araca yazmamak için otomatik taşıma yok
    anahtar=kn+'~D'+hashlib.sha1(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:8]
    x=db.execute('SELECT durum,is_emri_id,neden FROM entegrasyon_kayit WHERE kayit_no=?',(anahtar,)).fetchone()
    if x and x['durum']!='beklemede': return {'ok':True,'tekrar':True,'durum':x['durum'],'is_emri_id':x['is_emri_id'],'mesaj':'Bu düzeltme daha önce incelenip karara bağlandı.'},200
    neden=(x['neden'] if x else None) or ('Bu kayit_no\'nun kayıtlı içeriği okunamıyor (bozuk). Önceki durum doğrulanamadığı için otomatik işlenmedi; yeni gönderim onay bekliyor.' if bozuk else f'Aynı kayit_no farklı plakayla düzeltilmiş (kayıtlı: {plaka_goster(r["plaka"])}, gelen: {plaka_goster(v["plaka"])}). Yanlış araca yazmamak için onay bekliyor.' if r else 'Bu kayit_no\'nun bağlı iş emri bulunamadı (silinmiş olabilir). Onay bekliyor.')
    if not x:
        zn,bt,bd,btar,bs=_ent_belge_sutun(v)
        db.execute('INSERT OR IGNORE INTO entegrasyon_kayit(kayit_no,durum,neden,olusturuldu_at,veri,ziyaret_no,belge_turu,belge_durumu,belge_tarihi,belge_surumu) VALUES(?,?,?,?,?,?,?,?,?,?)',(anahtar,'beklemede',neden,t,json.dumps(v,ensure_ascii=False),zn,bt,bd,btar,bs))
        if not getattr(g,'ent_dene',False): log_olay(f'ENTEGRASYON düzeltme incelemeye alındı: {kn} · {neden}')
    return {'ok':True,'tekrar':False,'eslesti':False,'durum':'beklemede','neden':neden,'duzeltme':True},202
@app.route('/api/v1/is-emirleri',methods=['POST'])
def ent_is_emri():
    kapi=_ent_giris()
    if kapi is not None: return kapi
    d=_json_ham()
    if not isinstance(d,dict): d=request.values.to_dict()      # JSON yoksa düz form alanları da kabul
    dene=_dogru(request.args.get('dene')) or _dogru(d.get('dene')); d.pop('dene',None)
    g.ent_dene=dene                                            # deneme modu: tüm karar mantığı çalışır, hiçbir şey yazılmaz (en sonda geri alınır)
    if isinstance(d.get('yapilan_islem'),list): d['yapilan_islem']=', '.join(str(x) for x in d['yapilan_islem'])
    metin=lambda k,n: re.sub(r'\s+',' ',str(d.get(k) if d.get(k) is not None else '')).strip()[:n]
    plaka=temiz_plaka(metin('plaka',20)); km_ham=_km_rakam(d.get('km'))
    kayit_no=metin('kayit_no',64)
    g.ent_kesilen=[k for k in ('yapilan_islem','not','notlar') if len(metin(k,10**7))>ENT_METIN_SINIRI]       # sınırı aşan metin alanları (yanıtta uyarı olarak bildirilir)
    if not kayit_no and plaka and not ENT_KAYIT_NO_ZORUNLU:      # numara gelmezse: YALNIZCA birebir aynı içerikli istek tekrar sayılır
        kayit_no='oto:'+hashlib.sha1(json.dumps({k:d[k] for k in sorted(d)},sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()[:24]
    def red(m,http=422,kod='VALIDATION_ERROR'):
        if not dene: _ent_hata_kaydet(kayit_no,m)
        return _ent_cevap(dict(ok=False,kod=kod,hata=m),http)
    if not plaka: return red('plaka zorunlu.')
    if not kayit_no: return red('kayit_no zorunlu (bu sunucuda ENTEGRASYON_KAYIT_NO_ZORUNLU=1).')
    if not PLAKA_RE.match(plaka) and not _dogru(d.get('ozel_plaka')): return red('Plaka biçimi geçersiz (örn. 35ABC123). Özel/yabancı plaka için "ozel_plaka": true gönder.')
    if len(plaka)>12: return red('Plaka çok uzun.')
    for _ad in ('kayit_no','ziyaret_no'):
        if len(metin(_ad,10**4))>64: return red(f'{_ad} en çok 64 karakter olabilir (kesilmez, reddedilir).')
    if km_ham is None: return red('km geçersiz: yalnızca rakam (örn. 45000) gönder; eksi değer ve harf kabul edilmez.')
    if len(km_ham)>7: return red('km çok büyük görünüyor.')
    durum=metin('durum',20)
    if durum and durum not in DURUM_SECENEKLERI: return red('durum geçersiz. Geçerli değerler: '+', '.join(DURUM_SECENEKLERI))
    gelis=_ent_zaman(d.get('gelis_zamani')); gidis=_ent_zaman(d.get('gidis_zamani'))
    if (d.get('gelis_zamani') and not gelis) or (d.get('gidis_zamani') and not gidis): return red('gelis_zamani/gidis_zamani geçersiz (ISO 8601, örn. 2026-10-22T14:30:00+03:00).')
    belge_durumu=''
    if metin('belge_durumu',20):
        belge_durumu=ENT_BELGE_DURUM.get(metin('belge_durumu',20).replace('İ','i').lower(),'')
        if not belge_durumu: return red('belge_durumu geçersiz. Geçerli değerler: aktif, iptal, iade.')
    belge_tarihi=_ent_zaman(d.get('belge_tarihi'))
    if d.get('belge_tarihi') and not belge_tarihi: return red('belge_tarihi geçersiz (ISO 8601, örn. 2026-10-22).')
    belge_surumu=None
    if d.get('belge_surumu') not in (None,''):
        try: belge_surumu=int(str(d.get('belge_surumu')).strip())
        except ValueError: belge_surumu=-1
        if isinstance(d.get('belge_surumu'),bool) or belge_surumu<0 or belge_surumu>10**9: return red('belge_surumu 0 veya daha büyük bir tam sayı olmalı.')
    kalemler=_ent_kalemler(d.get('kalemler'))
    if kalemler is None: return red('kalemler en çok 100 satırlık bir liste olmalı; her satır {"aciklama","miktar","birim","birim_fiyat","tutar"} alanlı bir nesnedir.')
    km=str(int(km_ham)) if km_ham else None
    tel=temiz_tel(metin('telefon',20)); tel=tel if TEL_RE.match(tel) else ''           # geçersiz telefon/e-posta yok sayılır
    eposta=metin('eposta',120); eposta=eposta if EMAIL_RE.match(eposta) else ''
    t=now(); v={'plaka':plaka,'km':km,'tel':tel,'eposta':eposta,'adres':metin('adres',300),'ad':tr_upper(metin('musteri_ad',100)),'marka':metin('marka',40),'model':metin('model',40),
        'yapilan':metin('yapilan_islem',ENT_METIN_SINIRI),'notlar':(metin('not',ENT_METIN_SINIRI) or metin('notlar',ENT_METIN_SINIRI)),'durum':durum,'gelis':gelis,'gidis':gidis}
    for k,x in (('ziyaret_no',metin('ziyaret_no',64)),('belge_turu',metin('belge_turu',30)),('belge_durumu',belge_durumu),('belge_tarihi',belge_tarihi),('belge_surumu',belge_surumu),('kalemler',kalemler)):
        if x not in (None,'',[]): v[k]=x        # yalnızca gönderilenler saklanır: eski istemcilerin içerik karşılaştırması (tekrar) etkilenmez
    belge_sifirla=_dogru(d.get('belge_temizle')); kalemler_bos=('kalemler' in d and d.get('kalemler')==[])     # açık temizleme istekleri (bkz. _ent_kayit_birlestir)
    db=get_db()
    try:
        if not db.in_transaction: db.execute('BEGIN IMMEDIATE')      # kayit_no/ziyaret_no kontrolü, eşleştirme kararı ve yazma tek kilitli işlemde: eşzamanlı istekler sırayla işlenir (çift iş emri olmaz)
    except sqlite3.Error:
        app.logger.exception('Entegrasyon yazma kilidi alınamadı'); return red('Veritabanı meşgul, tekrar dene.',500,'SERVER_ERROR')
    def bitir(): db.rollback() if dene else db.commit()
    def iz(m):
        if not dene: log_olay(m)
    var=db.execute('SELECT kayit_no,is_emri_id,durum,neden,veri FROM entegrasyon_kayit WHERE kayit_no=?',(kayit_no,)).fetchone()
    if var:
        try: govde,http=_ent_var_olan(db,var,v,t,belge_sifirla=belge_sifirla,kalemler_bos=kalemler_bos)
        except sqlite3.Error:
            db.rollback(); app.logger.exception('Entegrasyon düzeltme DB hatası'); return red('Veritabanı hatası, tekrar dene.',500,'SERVER_ERROR')
        bitir(); return _ent_cevap(govde,http)
    try:
        a=arac_bul(db,plaka); neden=None; ie=None; acik=[]; zr=None
        if v.get('ziyaret_no'):       # aynı ziyaretin daha önce eşleşmiş bir belgesi varsa: AYNI iş emri (kimlik kesin; tahmin yok)
            zr=db.execute("SELECT i.id,i.arac_id,i.durum FROM entegrasyon_kayit k JOIN is_emirleri i ON i.id=k.is_emri_id WHERE k.ziyaret_no=? AND k.durum IN ('eslesti','yeni_acildi') ORDER BY k.olusturuldu_at DESC LIMIT 1",(v['ziyaret_no'],)).fetchone()
        if zr:
            _,ayni=_ent_ayni_plaka(db,zr['id'],plaka)
            if ayni: ie=zr['id']; a=a or db.execute('SELECT * FROM araclar WHERE id=?',(zr['arac_id'],)).fetchone()
            else: neden=f'Aynı ziyaret_no ({v["ziyaret_no"]}) daha önce başka bir plakayla işlenmiş. Yanlış araca yazmamak için onay bekliyor.'
        elif not a: neden='Bu plaka Servis Defteri\'nde kayıtlı değil.'
        else:
            acik=_ent_acik_isemirleri(db,a['id'])
            if not acik: neden='Bu plakanın açık iş emri yok.'
            elif len(acik)>1: neden=f'Bu plakada {len(acik)} açık iş emri var, hangisi olduğu belli değil.'
            elif km and acik[0]['giris_km'] and abs(int(acik[0]['giris_km'])-int(km))>ENT_KM_TOLERANS: neden=f'Km uyuşmuyor (Servis Defteri: {acik[0]["giris_km"]}, gelen: {km}).'
            else:
                try: yas=(local_now()-datetime.strptime((acik[0]['gelis_at'] or '')[:19],'%Y-%m-%d %H:%M:%S')).total_seconds()/86400
                except ValueError: yas=None
                if yas is None or yas>ENT_GUN_ARALIGI: neden=f'Açık iş emri çok eski ({"tarihsiz" if yas is None else int(yas)} gün; sınır {ENT_GUN_ARALIGI:g} gün).'
        zn,bt,bd,btar,bs=_ent_belge_sutun(v)
        if neden is None:
            if ie is None: ie=acik[0]['id']
            _ent_isle(db,ie,v,t,kayit_no=kayit_no)
            db.execute('INSERT INTO entegrasyon_kayit(kayit_no,is_emri_id,arac_id,durum,olusturuldu_at,veri,ziyaret_no,belge_turu,belge_durumu,belge_tarihi,belge_surumu) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(kayit_no,ie,a['id'],'eslesti',t,json.dumps(v,ensure_ascii=False),zn,bt,bd,btar,bs))
            bitir(); iz(f'ENTEGRASYON eşleşti: {kayit_no} · {plaka} -> iş emri #{ie}')
            return _ent_cevap(dict(ok=True,tekrar=False,eslesti=True,durum='eslesti',is_emri_id=ie,arac_id=a['id']),200)
        if ENT_YENI_KAYIT and not zr and (not a or not acik):    # yalnızca "araç yok / açık iş emri yok" durumunda ve ayar açıksa
            ie,arac_id,yeni=_ent_yeni_kayit(db,v,t)
            db.execute('INSERT INTO entegrasyon_kayit(kayit_no,is_emri_id,arac_id,yeni_arac,durum,olusturuldu_at,veri,ziyaret_no,belge_turu,belge_durumu,belge_tarihi,belge_surumu) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(kayit_no,ie,arac_id,int(yeni),'yeni_acildi',t,json.dumps(v,ensure_ascii=False),zn,bt,bd,btar,bs))
            bitir(); iz(f'ENTEGRASYON yeni iş emri açıldı: {kayit_no} · {plaka} #{ie}')
            return _ent_cevap(dict(ok=True,tekrar=False,eslesti=False,durum='yeni_acildi',is_emri_id=ie),201)
        db.execute('INSERT INTO entegrasyon_kayit(kayit_no,durum,neden,olusturuldu_at,veri,ziyaret_no,belge_turu,belge_durumu,belge_tarihi,belge_surumu) VALUES(?,?,?,?,?,?,?,?,?,?)',(kayit_no,'beklemede',neden,t,json.dumps(v,ensure_ascii=False),zn,bt,bd,btar,bs))
        bitir(); iz(f'ENTEGRASYON incelemeye alındı: {kayit_no} · {plaka} · {neden}')
        return _ent_cevap(dict(ok=True,tekrar=False,eslesti=False,durum='beklemede',neden=neden),202)
    except sqlite3.IntegrityError:
        db.rollback(); var=db.execute('SELECT kayit_no,is_emri_id,durum,neden,veri FROM entegrasyon_kayit WHERE kayit_no=?',(kayit_no,)).fetchone()
        if var:    # eş zamanlı yarışı kaybeden istek: ilk yolla aynı mantık (aynıysa tekrar, farklıysa düzeltme)
            try: govde,http=_ent_var_olan(db,var,v,t,belge_sifirla=belge_sifirla,kalemler_bos=kalemler_bos)
            except sqlite3.Error:
                db.rollback(); app.logger.exception('Entegrasyon düzeltme DB hatası'); return red('Veritabanı hatası, tekrar dene.',500,'SERVER_ERROR')
            bitir(); return _ent_cevap(govde,http)
        return red('Eş zamanlı aynı kayıt işleniyor; birkaç saniye sonra aynı isteği tekrar gönderin.',409,'CONFLICT')
    except sqlite3.Error:
        db.rollback(); app.logger.exception('Entegrasyon DB hatası'); return red('Veritabanı hatası, tekrar dene.',500,'SERVER_ERROR')
@app.route('/api/v1/kayitlar/<path:kayit_no>',methods=['GET'])
def ent_kayit_sorgu(kayit_no):
    kapi=_ent_giris()
    if kapi is not None: return kapi
    db=get_db(); r=db.execute('SELECT kayit_no,is_emri_id,arac_id,yeni_arac,durum,neden,olusturuldu_at,guncellendi_at,ziyaret_no,belge_turu,belge_durumu,belge_tarihi,belge_surumu FROM entegrasyon_kayit WHERE kayit_no=?',(kayit_no[:80],)).fetchone()
    if not r: return _ent_cevap(dict(ok=False,kod='NOT_FOUND',hata='Bu kayit_no için kayıt yok.'),404)
    govde=dict(ok=True,**{k:r[k] for k in r.keys() if r[k] is not None})
    govde['bekleyen_duzeltme']=db.execute("SELECT COUNT(*) FROM entegrasyon_kayit WHERE kayit_no LIKE ? ESCAPE '\\' AND durum='beklemede'",(r['kayit_no'].replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'~D%',)).fetchone()[0]
    return _ent_cevap(govde,200)
@app.route('/api/v1/durum',methods=['GET'])
def ent_durum():
    kapi=_ent_giris()
    if kapi is not None: return kapi
    db=get_db()
    return _ent_cevap(dict(ok=True,hizmet='servis-defteri',surum=1,bekleyen=db.execute("SELECT COUNT(*) FROM entegrasyon_kayit WHERE durum='beklemede'").fetchone()[0],son_kayit=db.execute("SELECT MAX(olusturuldu_at) FROM entegrasyon_kayit WHERE COALESCE(durum,'')<>'form'").fetchone()[0],sunucu_zamani=now()),200)
# --- Dış sistem sayfası (Karar bekleyen + Reddedilen): usta/muhasebe görüp karar verir ---
def eslesmeyen_say():
    try: return get_db().execute("SELECT COUNT(*) FROM entegrasyon_kayit WHERE durum='beklemede'").fetchone()[0] if ENT_API_ANAHTARI else 0
    except sqlite3.Error: return 0
def ent_red_say():
    """Son 7 günde dış sistemden reddedilen istek sayısı (üst çubuktaki 'Dış sistem' düğmesinin görünmesi için)."""
    if not ENT_API_ANAHTARI: return 0
    try: return get_db().execute("SELECT COUNT(*) FROM entegrasyon_hata WHERE zaman>=?",((local_now()-timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'),)).fetchone()[0]
    except sqlite3.Error: return 0
def _ent_red_ozet(govde):
    """Maskelenmiş hata gövdesinden ekranda gösterilecek güvenli özet alanlarını çıkarır."""
    d={}
    try:
        j=json.loads(govde or '')
        if isinstance(j,dict): d=j
    except (ValueError,RecursionError):
        try:
            from urllib.parse import parse_qsl
            s=(govde or '').strip()
            d=dict(parse_qsl(s,keep_blank_values=True)) if s and ' ' not in s else {}
        except ValueError: d={}
    def al(k):
        x=d.get(k)
        if isinstance(x,list): x=', '.join(str(i) for i in x)
        return re.sub(r'\s+',' ',str(x if x is not None else '')).strip()[:300]
    gizli=[ad for ad,anahtarlar in (('Telefon',('telefon','tel','phone')),('E-posta',('eposta','e-posta','email')),('Adres',('adres','address'))) if any(str(d.get(k) or '').strip() for k in anahtarlar)]
    return {'plaka':al('plaka'),'km':al('km'),'ad':al('musteri_ad'),'islem':al('yapilan_islem'),'not':al('not'),'durum':al('durum'),'gizli':gizli}
# Her panel sayfasının sekme başlığı ve ekran okuyucu için ana başlığı (<h1>) uç noktadan türetilir.
_SAYFA_BASLIK={'dashboard':'Panel','bildirimler':'Bildirimler','musteriler':'Müşteriler','musteri_detay':'Müşteri','musteri_duzenle':'Müşteri düzenle','araclar':'Araçlar','arac_detay':'Araç','arac_duzenle':'Araç düzenle','arac_qr':'Araç etiketi','yeni_is_emri':'Yeni iş emri','is_emirleri':'İş emirleri','is_emri_duzenle':'İş emri düzenle','qr_cikar':'QR Çıkar','eklediklerim':'Eklediklerim','hareketler':'Hareketler','istatistik':'İstatistik','disa_aktar':'Verileri dışa aktar','eslesmeyen_kayitlar':'Dış sistemden gelenler','silinenler':'Silinenler','ara':'Arama','cihaz_adi':'Cihaz adı'}
@app.context_processor
def sayfa_baslik_bagla():
    return {'sayfa_baslik':_SAYFA_BASLIK.get(request.endpoint or '','')}
@app.context_processor
def ent_bagla():
    return {'eslesmeyen':eslesmeyen_say() if giris_var() else 0,'ent_red7':ent_red_say() if giris_var() else 0}
@app.route('/liste/modeller.json')
@login_required
def liste_modeller():
    """Marka -> model önerileri (data/markalar.txt). Model kutusu bunu yalnızca öneri olarak kullanır."""
    r=jsonify(modeller_sirali()); r.headers['Cache-Control']='no-store'; return r
@app.route('/eslesmeyen-kayitlar')
@login_required
def eslesmeyen_kayitlar():
    db=get_db(); liste=[]; q=(request.args.get('q') or '').strip()[:60]; sayfa=max(1,min(request.args.get('sayfa',1,type=int) or 1,100000)); BOY=50
    kos="durum='beklemede'"; par=[]
    if q:
        kal='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'; kos+=" AND (kayit_no LIKE ? ESCAPE '\\' OR COALESCE(neden,'') LIKE ? ESCAPE '\\' OR COALESCE(veri,'') LIKE ? ESCAPE '\\')"; par=[kal,kal,kal]
    toplam=db.execute('SELECT COUNT(*) FROM entegrasyon_kayit WHERE '+kos,par).fetchone()[0]; sayfa_say=max(1,-(-toplam//BOY)); sayfa=min(sayfa,sayfa_say)
    for r in db.execute('SELECT * FROM entegrasyon_kayit WHERE '+kos+' ORDER BY olusturuldu_at DESC,kayit_no LIMIT ? OFFSET ?',par+[BOY,(sayfa-1)*BOY]).fetchall():
        v=_ent_veri_oku(r['veri']); bozuk=v is None; v=v or {}; a=arac_bul(db,v.get('plaka','')) if v.get('plaka') else None
        adaylar=[dict(x) for x in _ent_aday_isemirleri(db,a['id'])] if a else []
        liste.append({'kayit_no':r['kayit_no'],'neden':('⚠ Kayıtlı içerik okunamıyor (bozuk). Yalnızca "yoksay" yapılabilir; aynı kayit_no yeniden gönderilirse düzelir. '+(r['neden'] or '')) if bozuk else r['neden'],'zaman':r['olusturuldu_at'],'v':v,'bozuk':bozuk,'adaylar':adaylar,'plaka_goster':plaka_goster(v.get('plaka','')),'arac_var':bool(a)})
    red=[]
    for r in db.execute("SELECT zaman,kayit_no,hata,govde FROM entegrasyon_hata ORDER BY id DESC LIMIT 100").fetchall():
        o=_ent_red_ozet(r['govde']); o.update(zaman=r['zaman'],kayit_no=r['kayit_no'],hata=r['hata'],plaka_goster=plaka_goster(o['plaka']) if o['plaka'] else ''); red.append(o)
    sekme=request.args.get('sekme')
    if sekme not in ('bekleyen','red'): sekme='red' if (red and not liste) else 'bekleyen'      # bekleyen yoksa ve reddedilen varsa doğrudan reddedilenler açılır
    return render_template('eslesmeyen_kayitlar.html',liste=liste,red=red,sekme=sekme,toplam=toplam,sayfa=sayfa,sayfa_say=sayfa_say,q=q)
@app.route('/eslesmeyen-kayitlar/<path:kayit_no>/<eylem>',methods=['POST'])
@login_required
def eslesmeyen_islem(kayit_no,eylem):
    db=get_db(); r=db.execute("SELECT * FROM entegrasyon_kayit WHERE kayit_no=? AND durum='beklemede'",(kayit_no,)).fetchone()
    if not r: flash('Kayıt bulunamadı ya da zaten işlendi.','warning'); return redirect(url_for('eslesmeyen_kayitlar'))
    v=_ent_veri_oku(r['veri']); t=now()
    if v is None and eylem!='yoksay': flash('Bu kaydın içeriği bozuk; işlenemez. Yoksayabilir ya da muhasebe sisteminden aynı kayit_no ile yeniden gönderebilirsin.','danger'); return redirect(url_for('eslesmeyen_kayitlar'))
    v=v or {}
    try:
        if db.execute("UPDATE entegrasyon_kayit SET durum='isleniyor' WHERE kayit_no=? AND durum='beklemede'",(kayit_no,)).rowcount==0:   # çift tıklama: ikinci istek işlemi tekrarlamaz
            db.rollback(); flash('Kayıt bulunamadı ya da zaten işlendi.','warning'); return redirect(url_for('eslesmeyen_kayitlar'))
        if eylem=='bagla':
            ie=request.form.get('is_emri_id',type=int); x=db.execute('SELECT id,arac_id,durum FROM is_emirleri WHERE id=?',(ie,)).fetchone() if ie else None
            if not x: flash('Geçerli bir iş emri seç.','danger'); db.rollback(); return redirect(url_for('eslesmeyen_kayitlar'))
            a=arac_bul(db,v.get('plaka','')) if v.get('plaka') else None
            if not a or a['id']!=x['arac_id']: flash('Bu iş emri, kaydın plakasındaki araca ait değil; bağlanmadı.','danger'); db.rollback(); return redirect(url_for('eslesmeyen_kayitlar'))   # başka aracın iş emrinin verisi ezilmesin
            _ent_isle(db,x['id'],v,t,kayit_no=kayit_no); db.execute("UPDATE entegrasyon_kayit SET durum='eslesti',is_emri_id=?,arac_id=? WHERE kayit_no=?",(x['id'],x['arac_id'],kayit_no)); flash('İş emrine bağlandı.','success')
        elif eylem=='yeni':
            ie,arac_id,yeni=_ent_yeni_kayit(db,v,t); db.execute("UPDATE entegrasyon_kayit SET durum='yeni_acildi',is_emri_id=?,arac_id=?,yeni_arac=? WHERE kayit_no=?",(ie,arac_id,int(yeni),kayit_no)); flash('Yeni iş emri açıldı (etiket otomatik basılmadı; araç sayfasından basabilirsin).','success')
        elif eylem=='yoksay':
            db.execute("UPDATE entegrasyon_kayit SET durum='yoksayildi' WHERE kayit_no=?",(kayit_no,)); flash('Yoksayıldı.','info')
        else: abort(404)
        db.commit()
    except sqlite3.Error:
        db.rollback(); app.logger.exception('Dış sistem kaydı işlem hatası'); flash('Kaydedilemedi, tekrar dene.','danger')
    return redirect(url_for('eslesmeyen_kayitlar'))

# ===================== ÇÖP KUTUSU (silinenleri geri getir) =====================
TABLO_AD={'is_emirleri':'📋 İş emri','araclar':'🚗 Araç','musteriler':'👤 Müşteri'}
def cop_at(db,tablo,satir,ozet):
    d=dict(satir) if not isinstance(satir,dict) else satir
    db.execute('INSERT INTO cop(tablo,kayit_id,ozet,veri,silindi_at) VALUES(?,?,?,?,?)',(tablo,d.get('id'),ozet,json.dumps(d,ensure_ascii=False),now()))
@app.route('/silinenler')
@login_required
def silinenler():
    db=get_db(); db.execute("DELETE FROM cop WHERE silindi_at<?",((local_now()-timedelta(days=COP_GUN)).strftime('%Y-%m-%d %H:%M:%S'),)); db.commit()
    return render_template('silinenler.html',satirlar=db.execute('SELECT * FROM cop ORDER BY id DESC LIMIT 200').fetchall(),tablo_ad=TABLO_AD,cop_gun=COP_GUN)
@app.route('/silinenler/<int:cop_id>/geri',methods=['POST'])
@login_required
def cop_geri(cop_id):
    db=get_db(); r=db.execute('SELECT * FROM cop WHERE id=?',(cop_id,)).fetchone()
    if not r or r['tablo'] not in TABLO_AD: abort(404)
    veri=_ent_veri_oku(r['veri'])
    if not veri: flash('Bu çöp kaydının içeriği okunamıyor (bozuk); geri getirilemez. 30 gün sonra kendiliğinden silinir.','danger'); return redirect(url_for('silinenler'))
    kolonlar=[x[1] for x in db.execute(f'PRAGMA table_info({r["tablo"]})')]; k=[c for c in kolonlar if c in veri]
    try:
        db.execute(f'INSERT INTO {r["tablo"]}({",".join(k)}) VALUES({",".join("?"*len(k))})',[veri[c] for c in k])
        db.execute('DELETE FROM cop WHERE id=?',(cop_id,))
        if r['tablo']=='is_emirleri':
            if veri.get('arac_id'): arac_km_guncelle(db,veri['arac_id'])
            _gecmis_geri_koy(db,veri.get('id'),veri.get('_islem_gecmisi'))      # eski çöp kayıtlarında bu alan yoktur: sorun değil
        db.commit(); log_olay(f'GERİ GETİRİLDİ: {r["tablo"]} #{r["kayit_id"]}'); flash(f'Geri getirildi: {r["ozet"]}','success')
    except sqlite3.IntegrityError:
        db.rollback()
        flash('Geri getirilemedi: bağlı kayıt (araç/müşteri) silinmiş veya aynı plaka/numara başka kayıtta var. Önce bağlı kaydı geri getir.','danger')
    except sqlite3.Error:
        db.rollback(); app.logger.exception('Çöp kutusundan geri getirme hatası'); flash('Geri getirilemedi, tekrar dene. Kayıt çöp kutusunda duruyor.','danger')
    return redirect(url_for('silinenler'))
def _gecmis_geri_koy(db,is_emri_id,liste):
    """Silinen iş emrinin işlem metni geçmişini TAMAMEN geri yazar (adet sınırı yok); aynı satır zaten varsa tekrar eklemez.
    Çağıran transaction'ı commit/rollback eder: hata olursa iş emri ve geçmişin hiçbiri yazılmış sayılmaz."""
    if not is_emri_id or not isinstance(liste,list): return
    var={tuple(r) for r in db.execute("SELECT zaman,COALESCE(kaynak,''),COALESCE(kayit_no,''),COALESCE(eski,''),COALESCE(yeni,'') FROM islem_gecmisi WHERE is_emri_id=?",(is_emri_id,))}
    yeniler=[]
    for satir in liste:
        if not isinstance(satir,dict): continue
        d=tuple(str(satir.get(a) or '')[:1000] for a in ('zaman','kaynak','kayit_no','eski','yeni'))
        if not d[0] or d in var: continue
        var.add(d); yeniler.append((is_emri_id,)+d)
    if yeniler: db.executemany('INSERT INTO islem_gecmisi(is_emri_id,zaman,kaynak,kayit_no,eski,yeni) VALUES(?,?,?,?,?,?)',yeniler)

# ===================== İSTATİSTİK =====================
@app.route('/istatistik')
@login_required
def istatistik():
    data=istatistik_verileri(
        get_db(), local_now(), BEKLEYEN_GUN, BAKIM_GUN,
        HATIRLATMA_BEKLEME, BAKIM_ANAHTAR, fold,
        request.args.get('donem','7'),
    )
    try:
        with open(os.path.join(BASE_DIR,'VERSION'),encoding='utf-8') as f: surum=f.read().strip()[:20]
    except OSError: surum=''
    return render_template('istatistik.html',surum=surum,**data)
@app.route('/araclar/<int:arac_id>/hatirlatildi',methods=['POST'])
@login_required
def arac_hatirlatildi(arac_id):
    db=get_db()
    if not db.execute('SELECT 1 FROM araclar WHERE id=?',(arac_id,)).fetchone(): abort(404)
    db.execute('UPDATE araclar SET hatirlatma_at=? WHERE id=?',(now(),arac_id)); db.commit(); _BAKIM_ONBELLEK.clear(); log_olay(f'Bakım hatırlatıldı: araç #{arac_id}')
    flash(f'Hatırlatıldı olarak işaretlendi; {HATIRLATMA_BEKLEME} gün listede çıkmaz.','success'); return redirect(url_for('istatistik')+'#bakim')

# --- VERİ GÜVENCESİ: veritabanı boş açıldıysa ama yedek doluysa panelde kırmızı uyarı çıkar ---
_veri_uyari={'metin':None}
def _say(yol,tablo='musteriler'):
    try:
        c=sqlite3.connect(f'file:{yol}?mode=ro',uri=True,timeout=5)
        try: return c.execute(f'SELECT COUNT(*) FROM {tablo}').fetchone()[0]
        finally: c.close()
    except sqlite3.Error: return -1
def veri_kontrol():
    simdi=_say(DB_PATH); yedekler=sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith('servis_') and f.endswith('.db')) if os.path.isdir(BACKUP_DIR) else []
    app.logger.info('Veritabanı: %s | müşteri=%s | iş emri=%s | yedek sayısı=%s',DB_PATH,simdi,_say(DB_PATH,'is_emirleri'),len(yedekler))
    if simdi==0 and yedekler:
        eski=_say(os.path.join(BACKUP_DIR,yedekler[-1]))
        if eski>0:
            _veri_uyari['metin']=f'Veritabanı BOŞ görünüyor ama son yedekte ({yedekler[-1]}) {eski} müşteri var. Yanlış klasörden mi açıldı? Yedekten dön: sistemi durdurup data/yedekler içindeki en yeni dosyayı data/servis.db adıyla kopyala.'
            app.logger.error(_veri_uyari['metin'])
def yedek_bilgi():
    try: t=[os.path.getmtime(os.path.join(BACKUP_DIR,f)) for f in os.listdir(BACKUP_DIR) if f.startswith('servis_') and f.endswith('.db')]
    except OSError: t=[]
    if not t: return {'metin':'Henüz hiç yedek alınmamış.','kotu':True}
    sn=max(0,time.time()-max(t)); sa=int(sn//3600)
    metin='az önce' if sn<3600 else f'{sa} saat önce' if sa<48 else f'{sa//24} gün önce'
    kotu=sn>48*3600
    return {'metin':f'Son yedek: {metin}'+('.' if kotu else ''),'kotu':kotu}
@app.context_processor
def yedek_bagla(): return {'yedek':yedek_bilgi()}
@app.context_processor
def veri_uyari_bagla():
    if _veri_uyari['metin'] and _say(DB_PATH)>0: _veri_uyari['metin']=None     # veri geldi, uyarı kalksın
    return {'veri_uyari':_veri_uyari['metin']}
init_db(DB_PATH, BACKUP_DIR, COP_GUN, now, tr_upper, temiz_plaka)
veri_kontrol()
if __name__=='__main__':
    # Elle başlatmada varsayılan yalnızca bu bilgisayar (127.0.0.1); yerel ağ için .env: DINLE_ADRES=0.0.0.0
    import sys
    _port,_port_hata=port_oku()
    if _port_hata: sys.exit('HATA: '+_port_hata)
    app.run(host=os.environ.get('DINLE_ADRES','127.0.0.1').strip() or '127.0.0.1',port=_port,debug=False)
