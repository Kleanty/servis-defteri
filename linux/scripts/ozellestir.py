#!/usr/bin/env python3
"""Ozellestir: isletme bilgilerini (vitrin, QR sayfasi, etiket, WhatsApp mesajlari) menuden degistirir.

Linux: ./servis ozellestir        Windows: SERVIS-DEFTERI.bat ozellestir (menu 17)
Bilgiler gizli olmayan data/isletme.env dosyasina yazilir (.env'e DOKUNULMAZ; orada yalniz sifre/anahtar/teknik ayarlar kalir).
Menude: numara sec > mevcut deger gorunur > yeni degeri yaz (Enter = degistirme, "-" = sil/varsayilana don).
Cikis kodu: 0 = bir sey degisti (sarmalayici uygulamayi yeniden baslatir), 3 = degisiklik yok, 1 = hata."""
import ast, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ortam import ISLETME, KOK, env_oku, env_yaz, env_yukle, utf8_cikti

TR_GUN = {'pazartesi': 'Pazartesi', 'sali': 'Salı', 'carsamba': 'Çarşamba', 'persembe': 'Perşembe', 'cuma': 'Cuma', 'cumartesi': 'Cumartesi', 'pazar': 'Pazar'}


def _ascii(s):
    return s.translate(str.maketrans('İIıÇçĞğÖöŞşÜü', 'iiiccggoossuu')).lower().strip()


def buyuk(s):
    return s.replace('i', 'İ').replace('ı', 'I').upper()


# ---- alanlarin degeri kaydedilmeden once duzeltilir (hatali yazim uygulamayi bozmasin; uygulama zaten ikinci kez suzer)
def saat(v):
    m = re.fullmatch(r'([01]?\d|2[0-3])[:.]([0-5]\d)', v.strip())
    if not m: raise ValueError('Saat 09:00 gibi yazılmalı.')
    return '%02d:%s' % (int(m.group(1)), m.group(2))


def telefon(v):
    t = re.sub(r'[^0-9+ ]', '', v).strip()
    if len(re.sub(r'\D', '', t)) < 7: raise ValueError('Telefon numarası çok kısa.')
    return t


def instagram(v):
    v = v.strip().replace(' ', '').lstrip('@')
    if re.fullmatch(r'https?://\S+', v): return v.rstrip('/')
    if re.fullmatch(r'[A-Za-z0-9._]{1,30}', v): return 'https://www.instagram.com/' + v
    raise ValueError('Instagram yazımı anlaşılamadı (@kullanici ya da tam adres yaz).')


def eposta(v):
    v = v.strip()
    if not re.fullmatch(r'[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', v): raise ValueError('E-posta adresi geçersiz.')
    return v


def kapali_gunler(v):
    out = []
    for p in re.split(r'[,;]', v):
        if not p.strip(): continue
        g = TR_GUN.get(_ascii(p))
        if not g: raise ValueError('Gün adı anlaşılamadı: %r (örnek: Pazar  ya da  Cumartesi,Pazar)' % p.strip())
        if g not in out: out.append(g)
    return ','.join(out)


def sayi(v):
    t = re.sub(r'[^0-9.,]', '', v)
    if not t: raise ValueError('Sayı yaz (örnek: 4,9).')
    return t


def tam_sayi(v):
    t = re.sub(r'\D', '', v)
    if not t: raise ValueError('Sayı yaz (örnek: 120).')
    return t


def url(v):
    v = v.strip()
    if not re.fullmatch(r'https://\S+', v): raise ValueError('Adres https:// ile başlamalı.')
    return v


def markalar(v):
    l = list(dict.fromkeys(x.strip()[:30] for x in v.split(',') if x.strip()))[:30]
    if not l: raise ValueError('En az bir marka yaz (virgulle ayir: Renault, Fiat, Ford).')
    return ', '.join(l)


def metin(n):
    def f(v):
        v = ' '.join(v.split())
        if not v: raise ValueError('Boş olamaz ("-" yazarsan silinir).')
        return v[:n]
    return f


# (anahtar, menu adi, dogrulayici, ipucu)
ALANLAR = [
    ('ISLETME_ADI', 'İşletme adı (vitrin + etiket başlığı)', metin(80), 'Örnek: Taner Mühendislik'),
    ('ISLETME_KISA_AD', 'Kısa ad (panelin sol üst köşesi)', metin(30), 'Boş bırakırsan işletme adı kullanılır'),
    ('ISLETME_TEL', 'Telefon (Ara / WhatsApp düğmeleri)', telefon, 'Örnek: 0532 111 22 33'),
    ('ISLETME_TEL2', 'İkinci telefon (sabit hat)', telefon, ''),
    ('ISLETME_ADRES', 'Adres', metin(250), ''),
    ('ISLETME_EPOSTA', 'E-posta', eposta, ''),
    ('ISLETME_YETKILI', 'Yetkili / usta adı ("Ustayı Ara" düğmesi)', metin(40), ''),
    ('ISLETME_ACIKLAMA', 'Kısa tanıtım yazısı (vitrinin üst kısmı)', metin(300), ''),
    ('ACILIS_SAATI', 'Açılış saati', saat, 'Örnek: 09:00'),
    ('KAPANIS_SAATI', 'Kapanış saati', saat, 'Örnek: 19:00'),
    ('ISLETME_KAPALI_GUNLER', 'Kapalı günler', kapali_gunler, 'Örnek: Pazar  ya da  Cumartesi,Pazar'),
    ('ISLETME_INSTAGRAM', 'Instagram', instagram, 'Örnek: @kullanici'),
    ('ISLETME_PUAN', 'Google puanı', sayi, 'Örnek: 4,9'),
    ('ISLETME_YORUM_SAYISI', 'Google yorum sayısı', tam_sayi, 'Örnek: 120'),
    ('ISLETME_YORUM_LINK', 'Google yorum linki (boş: harita linki)', url, ''),
    ('ISLETME_MARKALAR', 'Hizmet verilen markalar', markalar, 'Virgülle: Renault, Fiat, Ford'),
    ('ETIKET_BASLIK', 'Etiket başlığı (etikette yazan ad, en çok 18 harf)', metin(18), 'Örnek: TANER MÜHENDİSLİK'),
    ('TELIF_SAHIBI', 'Vitrin alt bilgisi (© yıl ... adı)', metin(60), 'Boş: tanermuhendislik'),
]
MENU_NO = {}      # menu numarasi -> alan; ozel maddeler asagida


def varsayilan_hizmetler():
    """app.py'deki varsayilan hizmet kartları (uygulamayi calistirmadan, kaynak koddan okunur)."""
    try:
        with open(os.path.join(KOK, 'app', 'app.py'), encoding='utf-8') as f: agac = ast.parse(f.read())
        for d in agac.body:
            if isinstance(d, ast.Assign) and any(getattr(t, 'id', '') == '_HIZMET_VARSAYILAN' for t in d.targets): return list(ast.literal_eval(d.value))
    except (OSError, SyntaxError, ValueError): pass
    return []


def hizmetleri_coz(ham):
    out = []
    for p in (ham or '').split(';;'):
        b, _, a = p.partition('|')
        if b.strip(): out.append((b.strip()[:60], a.strip()[:220]))
    return out[:12]


def hizmetleri_birlestir(liste):
    return ';;'.join('%s|%s' % (b.replace(';;', ' ').replace('|', ' '), a.replace(';;', ' ').replace('|', ' ')) for b, a in liste)


class Ozellestir:
    def __init__(self, girdi=input, cikti=print, kok=None):
        self.girdi, self.p, self.kok = girdi, cikti, kok
        self.degisti = False

    def oku(self, anahtar):
        return env_oku(anahtar, self.kok, ISLETME) or ''

    def yaz(self, anahtar, deger):
        env_yaz(anahtar, deger, self.kok, ISLETME); self.degisti = True

    def sor(self, metni):
        try: return self.girdi(metni).strip()
        except EOFError: return ''

    # ---- tek alan
    def alan_duzenle(self, alan):
        anahtar, ad, dogrula, ipucu = alan
        self.p('\n  %s' % ad)
        self.p('  Şimdiki : %s' % (self.oku(anahtar) or '(boş)'))
        if ipucu: self.p('  %s' % ipucu)
        ham = self.sor('  Yeni değer (Enter = değiştirme, - = sil): ')
        if not ham: self.p('  Değişmedi.'); return
        if ham == '-': self.yaz(anahtar, ''); self.p('  Silindi (varsayılan kullanılır).'); return
        try: v = dogrula(ham)
        except ValueError as e: self.p('  !! ' + str(e)); return
        if anahtar == 'ETIKET_BASLIK': v = buyuk(v)[:18]
        self.yaz(anahtar, v)
        if anahtar == 'ISLETME_ADI' and not self.oku('ETIKET_BASLIK'): self.yaz('ETIKET_BASLIK', buyuk(v)[:18]); self.p('  (Etiket başlığı da aynı ada ayarlandı; ayrı değiştirebilirsin.)')
        self.p('  Kaydedildi: %s' % v)

    # ---- hizmet kartları
    def hizmetler(self):
        while True:
            liste = hizmetleri_coz(self.oku('ISLETME_HIZMETLER')); varsayilan = not liste
            if varsayilan: liste = varsayilan_hizmetler()
            self.p('\n  HIZMET KARTLARI (vitrindeki "Neler yapıyoruz?")%s' % ('  -- şu an hazır liste gösteriliyor' if varsayilan else ''))
            for i, (b, a) in enumerate(liste, 1): self.p('   %2d) %s%s' % (i, b, ('  -  ' + a) if a else ''))
            self.p('  e) ekle    d) değiştir (numara)    s) sil (numara)    v) hazır listeye dön    0) geri')
            c = self.sor('  Seçim: ').lower()
            if c in ('0', ''): return
            if c == 'v': self.yaz('ISLETME_HIZMETLER', ''); self.p('  Hazır liste geri geldi.'); continue
            if c == 'e':
                if len(liste) >= 12: self.p('  !! En çok 12 hizmet olur.'); continue
                b = self.sor('  Başlık: ')
                if not b: continue
                a = self.sor('  Açıklama (boş olabilir): '); liste.append((b[:60], a[:220]))
            elif c[:1] in ('d', 's') and c[1:].strip().isdigit() or (c in ('d', 's')):
                n = c[1:].strip() or self.sor('  Numara: ')
                if not n.isdigit() or not 1 <= int(n) <= len(liste): self.p('  !! Geçersiz numara.'); continue
                i = int(n) - 1
                if c[0] == 's': liste.pop(i)
                else:
                    b = self.sor('  Başlık [%s]: ' % liste[i][0]) or liste[i][0]
                    a = self.sor('  Açıklama [%s]: ' % liste[i][1]) or liste[i][1]; liste[i] = (b[:60], a[:220])
            else: self.p('  !! Anlaşılamadı.'); continue
            self.yaz('ISLETME_HIZMETLER', hizmetleri_birlestir(liste))

    # ---- harita (Google Haritalar linki)
    def harita(self):
        import konum_coz
        self.p('\n  Google Haritalar konumu')
        self.p('  Şimdiki harita linki: %s' % (self.oku('HARITA_LINK') or '(yok)'))
        c = self.sor('  Yeni linki yapıştır (Enter = değiştirme): ')
        if not c: self.p('  Değişmedi.'); return
        kod = konum_coz.main([c])
        if kod == 0: self.degisti = True

    def menu(self):
        ozel = {'h': ('Hizmet kartları', self.hizmetler), 'm': ('Harita linki (Google Haritalar)', self.harita)}
        while True:
            self.p('\n  ===== ÖZELLEŞTİR: işletme bilgileri =====  (dosya: data/isletme.env)')
            for i, a in enumerate(ALANLAR, 1):
                v = self.oku(a[0]); v = (v[:42] + '...') if len(v) > 45 else v
                self.p('  %2d) %-52s %s' % (i, a[1], v or '-'))
            self.p('   h) Hizmet kartları          m) Harita linki          0) Bitir')
            c = self.sor('  Seçim: ').lower()
            if c in ('0', 'q', ''): break
            if c in ozel: ozel[c][1](); continue
            if c.isdigit() and 1 <= int(c) <= len(ALANLAR): self.alan_duzenle(ALANLAR[int(c) - 1]); continue
            self.p('  !! Geçersiz seçim.')
        return 0 if self.degisti else 3


def main(argv=None):
    utf8_cikti(); env_yukle()
    try: return Ozellestir().menu()
    except KeyboardInterrupt: print(); return 3


if __name__ == '__main__':
    sys.exit(main())
