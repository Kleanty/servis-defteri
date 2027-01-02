#!/bin/bash
# Raspberry Pi / Debian / Ubuntu için TEK KOMUTLA kurulum. Kendi kullanıcınla çalıştır (sudo ile DEĞİL):
#     bash install/kurulum.sh            (sorulara E/h yanıtla)      bash install/kurulum.sh --evet   (hepsine evet, soru sormaz)
# Yaptıkları: eksik paketler (apt), sanal ortam + bağımlılıklar, .env + işletme bilgileri, API anahtarı, ilk şifre,
# systemd servisi (açılışta başlar), sunucu ayarları (uyku/askıya alma kapalı, kapak kapanınca açık, saat senkronu),
# USB yazıcı izni, gece 02:00 yedeği. Yönetici (sudo) gerektiren kısım tek blokta yapılır; sudo şifresi bir kez sorulur.
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
EVET=0; for a in "$@"; do [ "$a" = "--evet" ] && EVET=1; done
SUDO="${SERVIS_SUDO:-sudo}"; ETC="${SERVIS_ETC:-/etc}"      # (SERVIS_* yalnızca testler içindir)
onay() { [ "$EVET" = 1 ] && return 0; [ -t 0 ] || return 1; local c; read -r -p "$1 [E/h] " c; [[ -z "$c" || "$c" =~ ^[eE] ]]; }
sor() { { [ "$EVET" = 1 ] || [ ! -t 0 ]; } && return 1; local v; read -r -p "   $1: " v; printf '%s' "$v"; }
DIZIN="$(pwd)"; KULLANICI="$(id -un)"
[ "$KULLANICI" = "root" ] && { echo "root ile çalıştırma; normal kullanıcınla çalıştır."; exit 1; }
# Klasör yolunda boşluk/özel karakter olursa systemd ve cron yolu ikiye böler; baştan engelle.
case "$DIZIN" in
  *[[:space:]%\$\`\"\'\\\#\;\&\(\)\<\>\|\*\?\!]*)
    echo "Klasör yolunda boşluk veya özel karakter var: $DIZIN"
    echo "Klasörü boşluksuz bir yola taşıyıp tekrar çalıştır, örn.:  mv \"$DIZIN\" ~/ServisDefteri && cd ~/ServisDefteri && bash install/kurulum.sh"
    exit 1 ;;
esac

# ---- Hata yakalama: herhangi bir adim başarısız olursa data/kurulum-hata.txt dosyasına adım, satır, neden ve bilgisayar bilgisi yazılır.
mkdir -p data && chmod 700 data
LOG="$DIZIN/data/kurulum.log"; PIPLOG="$DIZIN/data/kurulum-pip.log"; RAPOR="$DIZIN/data/kurulum-hata.txt"
: > "$PIPLOG"; rm -f "$RAPOR"      # önceki başarısız denemenin raporu kalmasın
yaz() { printf '%s\n' "$*" | tee -a "$LOG"; }
ADIM="Başlangıç"; HATA_SATIR=""; HATA_KOMUT=""
adim() { ADIM="$*"; yaz "$*"; }
trap 'HATA_SATIR=$LINENO; HATA_KOMUT=$BASH_COMMAND' ERR
rapor_yaz() {
  local kod="$1" ipucu=() son
  son="$(tail -n 40 "$PIPLOG" 2>/dev/null || true)"
  local ham="$ADIM $HATA_KOMUT $son"
  grep -qiE 'ensurepip|python3-venv|venv kurulamad' <<<"$ham" && ipucu+=("python3-venv paketi eksik: sudo apt install -y python3-venv   (sonra betiği tekrar çalıştır)")
  grep -qiE 'Could not find a version|No matching distribution|Max retries|Connection|timed out|Temporary failure|SSL|certificate|ProxyError|Name or service not known' <<<"$ham" && ipucu+=("İnternet/bağlantı sorunu: sunucunun internete çıktığını kontrol et (ping -c1 pypi.org). Proxy varsa HTTPS_PROXY ayarla. Biraz bekleyip tekrar dene.")
  grep -qiE 'Failed building wheel|error: command .gcc|Python\.h|jpeg|zlib|Microsoft Visual|subprocess-exited-with-error' <<<"$ham" && ipucu+=("Paket derlenemedi (Pillow vb. için hazır paket yok): sudo apt install -y python3-dev build-essential libjpeg-dev zlib1g-dev   ya da Python 3.11/3.12 kullan.")
  grep -qiE 'No space left' <<<"$ham" && ipucu+=("Diskte yer yok: df -h ile bak, yer aç, tekrar dene.")
  grep -qiE 'Permission denied|PermissionError|Operation not permitted' <<<"$ham" && ipucu+=("İzin sorunu: klasör senin kullanıcına ait olmalı (ls -ld .). Daha önce sudo ile çalıştırıldıysa: sudo chown -R \$USER: . ve venv klasörünü silip tekrar dene.")
  grep -qiE 'python3 yok|Python 3.1[0-9] veya|sürüm' <<<"$ham" && ipucu+=("Python 3.10+ gerekir (3.11/3.12 önerilir): sudo apt install -y python3 python3-venv")
  [ ${#ipucu[@]} -eq 0 ] && ipucu+=("Otomatik bir neden bulunamadı. Bu raporun TAMAMINI gönder; adım, satır ve kayıt sonu çözümü bulmayı sağlar.")
  {
    echo "====================================================="
    echo " Servis Defteri kurulum hatası ($(basename "$0"))"
    echo "====================================================="
    echo "Zaman        : $(date '+%F %T')"
    echo "Çıkış kodu   : $kod"
    echo "Hata adımı   : $ADIM"
    [ -n "$HATA_SATIR" ] && echo "Betikte satır: $HATA_SATIR   komut: $HATA_KOMUT"
    echo; echo "--- OLASI NEDEN VE ÇÖZÜM ---"; printf ' * %s\n' "${ipucu[@]}"
    [ -n "$son" ] && { echo; echo "--- pip/python çıktısının sonu ---"; echo "$son"; }
    echo; echo "--- BİLGİSAYAR BİLGİSİ ---"
    echo "Sistem       : $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-?}") ($(uname -m), çekirdek $(uname -r))"
    echo "Kullanıcı    : $(id -un)   Klasör: $DIZIN"
    echo "python3      : $(python3 -V 2>&1 || echo yok)  ($(command -v python3 || echo -))"
    echo "venv/ensurepip: $(python3 -c 'import venv, ensurepip; print("var")' 2>&1 | tail -n1)"
    echo "Disk (klasör): $(df -h "$DIZIN" 2>/dev/null | awk 'NR==2{print $4" boş / "$2" ("$5" dolu)"}')"
    echo "Bellek       : $(free -m 2>/dev/null | awk '/Mem:/{print $7" MB kullanılabilir / "$2" MB"}')"
    echo "Proxy        : ${HTTPS_PROXY:-${https_proxy:-yok}}"
    python3 - <<'PY' 2>&1
import urllib.request, urllib.error
for u in ("https://pypi.org", "https://files.pythonhosted.org"):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=8); print("İnternet     :", u, "-> OK", r.status)
    except urllib.error.HTTPError as e: print("İnternet     :", u, "-> ulaşıldı (HTTP %s)" % e.code)
    except Exception as e: print("İnternet     :", u, "-> ULAŞILAMADI", str(e)[:120])
PY
    echo; echo "--- KURULUM KAYDININ SONU ($LOG) ---"; tail -n 40 "$LOG" 2>/dev/null
    echo "====================================================="
  } > "$RAPOR" 2>&1
  echo
  echo "KURULUM TAMAMLANAMADI (çıkış kodu $kod) — hata adımı: $ADIM" | tee -a "$LOG"
  echo "Olası neden / çözüm:" | tee -a "$LOG"; printf ' * %s\n' "${ipucu[@]}" | tee -a "$LOG"
  echo "Tam rapor: $RAPOR   (çözemezsen bu dosyayı gönder)" | tee -a "$LOG"
}
trap 'k=$?; if [ $k -ne 0 ]; then rapor_yaz $k; fi' EXIT
yaz "=== Kurulum başladı $(date '+%F %T') ==="

adim "1/6  Gerekli paketler (python3-venv, libusb)"
EKSIK=()
command -v python3 >/dev/null || EKSIK+=(python3)
python3 -c 'import venv, ensurepip' >/dev/null 2>&1 || EKSIK+=(python3-venv)
command -v crontab >/dev/null || EKSIK+=(cron)      # systemd zamanlayıcı kurulamazsa yedek için yedek yol
PATH="$PATH:/sbin:/usr/sbin" ldconfig -p 2>/dev/null | grep -q 'libusb-1.0' || EKSIK+=(libusb-1.0-0)
if [ ${#EKSIK[@]} -gt 0 ]; then
  yaz "     Eksik paketler: ${EKSIK[*]}"
  if command -v apt-get >/dev/null && onay "     Şimdi kurayım mı? (sudo şifresi sorulabilir)"; then
    $SUDO apt-get update -qq >>"$PIPLOG" 2>&1 || true
    $SUDO apt-get install -y "${EKSIK[@]}" >>"$PIPLOG" 2>&1 || yaz "     UYARI: paketler kurulamadı. Elle: sudo apt install -y ${EKSIK[*]}"
  else yaz "     Elle kur: sudo apt install -y ${EKSIK[*]}"; fi
fi
command -v python3 >/dev/null || { yaz "python3 yok. Çalıştır: sudo apt install -y python3 python3-venv"; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || { yaz "Python 3.10 veya daha yenisi gerekir (bulunan: $(python3 -V 2>&1))."; exit 1; }
python3 -c 'import sys; sys.exit(1 if sys.version_info >= (3, 13) else 0)' || yaz "     UYARI: Python 3.13+: Pillow için hazır paket yoksa derleme gerekebilir -> sudo apt install -y python3-dev libjpeg-dev zlib1g-dev. Önerilen: Python 3.11/3.12."

adim "2/6  Sanal ortam ve bağımlılıklar"
# yarım kalmış (python3-venv eksikken oluşan) venv'i yeniden kur
[ -x venv/bin/python ] || { rm -rf venv; python3 -m venv venv >>"$PIPLOG" 2>&1 || { yaz "venv kurulamadı. Çalıştır: sudo apt install -y python3-venv   sonra bu betiği tekrar çalıştır."; rm -rf venv; exit 1; }; }
venv/bin/pip install --disable-pip-version-check --quiet --upgrade pip >>"$PIPLOG" 2>&1 || yaz "     (pip güncellenemedi, önemli değil)"
if ! venv/bin/pip install --disable-pip-version-check -r requirements.txt -c constraints.txt >>"$PIPLOG" 2>&1; then
  yaz "     İlk deneme başarısız, 3 sn sonra tekrar deneniyor (ayrıntı: data/kurulum-pip.log)..."; tail -n 6 "$PIPLOG" | tee -a "$LOG"; sleep 3
  venv/bin/pip install --disable-pip-version-check -r requirements.txt -c constraints.txt >>"$PIPLOG" 2>&1
fi
venv/bin/python -c "import flask, waitress, qrcode, PIL" >>"$PIPLOG" 2>&1 || { ADIM="2/6  Paket doğrulaması (flask/waitress/qrcode/PIL yüklenemedi)"; exit 1; }

adim "3/6  Ayarlar (.env), işletme adı, API anahtarı, ilk şifre"
YENI_ENV=0
[ -f .env ] && chmod 600 .env            # eskiden kalan .env geniş izinli olsa da kapat
if [ ! -f .env ]; then cp .env.example .env; chmod 600 .env; YENI_ENV=1; yaz "     .env oluşturuldu"; else yaz "     .env zaten var, dokunulmadı"; fi
[ -O .env ] || yaz "     UYARI: .env dosyasının sahibi sen değilsin ($(stat -c %U .env)); servis okuyamayabilir. Düzelt: sudo chown $KULLANICI .env"
env_yaz() { venv/bin/python -I - "$1" "$2" <<'PY'
import re, sys
k, v = sys.argv[1], ' '.join(sys.argv[2].split())
s = open('.env', encoding='utf-8').read()
kalip = re.compile(r'(?m)^[ \t]*' + re.escape(k) + r'[ \t]*=.*$')
if "'" in v and '"' not in v and '\\' not in v: v = '"' + v + '"'      # kesme işareti: systemd EnvironmentFile için çift tırnak
s = kalip.sub(lambda m: k + '=' + v, s, count=1) if kalip.search(s) else s.rstrip('\n') + '\n' + k + '=' + v + '\n'
open('.env', 'w', encoding='utf-8').write(s)
PY
}
ISL_AD="$(venv/bin/python -I -c 'import sys; sys.path.insert(0, "scripts"); from _ortam import ISLETME, env_oku; print(env_oku("ISLETME_ADI", None, ISLETME))')"
if [ -z "$ISL_AD" ] && [ "$EVET" != 1 ] && [ -t 0 ]; then
  echo "   İşletme adı ve konum (vitrin sayfası ve etiket için). Telefon, adres, saatler, hizmet kartları gibi diğer bilgileri sonra ./servis ozellestir ile girersin."
  echo "   Google Haritalar linki: işletmeni Haritalar'da aç > Paylaş > Bağlantıyı kopyala; aşağıya yapıştır (işletme adı ve harita buradan alınır; boş bırakılabilir)."
  venv/bin/python scripts/konum_coz.py --kurulum || true
  ISL_AD="$(venv/bin/python -I -c 'import sys; sys.path.insert(0, "scripts"); from _ortam import ISLETME, env_oku; print(env_oku("ISLETME_ADI", None, ISLETME))')"
  for _d in 1 2 3; do
    [ -n "$ISL_AD" ] && break
    v="$(sor 'İşletme adı (zorunlu)')"; echo
    if [ -n "${v// /}" ]; then venv/bin/python -I - "$v" <<'PY'
import sys
sys.path.insert(0, 'scripts')
from _ortam import ISLETME, env_yaz
ad = ' '.join(sys.argv[1].split())
env_yaz('ISLETME_ADI', ad, None, ISLETME)
env_yaz('ETIKET_BASLIK', ad.replace('i', 'İ').replace('ı', 'I').upper()[:18], None, ISLETME)
PY
      ISL_AD="$v"
    fi
  done
  [ -n "$ISL_AD" ] || yaz "     İşletme adı girilmedi; sonra ./servis ozellestir ile girebilirsin"
fi

# Sürekli güncel kalma (E/h): GitHub'dan gece güncelleme. Daha önce karar verilmişse (.env'de GUNCELLEME_DEPO satırı) sorulmaz.
if [ "$EVET" = 1 ]; then venv/bin/python scripts/guncelle.py --soru --evet || true; else venv/bin/python scripts/guncelle.py --soru || true; fi

# Etiket yazıcısı: birden fazla USB yazıcı (ör. kâğıt yazıcısı) varsa yanlışına gönderilmesin diye KİMLİĞİ burada seçilir.
if ! grep -qE '^[[:space:]]*ETIKET_USB_ID=[^[:space:]]' .env && [ "$EVET" != 1 ] && [ -t 0 ]; then
  mapfile -t YZ < <(python3 scripts/yazicilari_listele.py --satirlar 2>/dev/null || true)
  if [ "${#YZ[@]}" -gt 0 ]; then
    echo "   Takılı USB yazıcılar:"; ONER=""
    for i in "${!YZ[@]}"; do echo "     $((i+1))) ${YZ[$i]#*$'\t'}  (USB ${YZ[$i]%%$'\t'*})"; [ -z "$ONER" ] && echo "${YZ[$i]}" | grep -qiE 'xprinter|xp-|label|etiket|barcode|barkod' && ONER=$((i+1)); done
    v="$(sor "Etiket (barkod) yazıcısının numarası [Enter = ${ONER:-şimdilik geç}]")"; echo; v="${v:-$ONER}"
    if [[ "$v" =~ ^[0-9]+$ ]] && [ "$v" -ge 1 ] && [ "$v" -le "${#YZ[@]}" ]; then env_yaz ETIKET_USB_ID "${YZ[$((v-1))]%%$'\t'*}"; yaz "     OK  Etiket yazıcısı seçildi: ${YZ[$((v-1))]#*$'\t'}"; else yaz "     Yazıcı seçilmedi (sonra: ./servis yazicilar, sonra .env içine ETIKET_USB_ID=... yaz)"; fi
  else yaz "     Takılı USB yazıcı görünmüyor (yazıcıyı sonra tak: ./servis yazicilar ile kimliğini bul, .env içine ETIKET_USB_ID=... yaz)"; fi
fi

# Dış sistem (muhasebe vb.) API anahtarı: yoksa üretilir; varsa ve .env'deki diğer ayarlar KORUNUR. Anahtar kayda (log) yazılmaz.
API_YENI=0
if ! grep -qE '^[[:space:]]*ENTEGRASYON_API_ANAHTARI=[^[:space:]]' .env; then
  API_ANAHTAR="$(venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')"
  { printf '\n# Dış sistem API entegrasyonu (docs/ENTEGRASYON-API.md). Bu anahtarı yalnızca entegrasyonu kuracak firmaya ver.\n'; printf 'ENTEGRASYON_API_ANAHTARI=%s\n' "$API_ANAHTAR"; } >> .env
  ( umask 077; printf 'API anahtarı (gizli tut, yalnızca entegrasyonu kuracak firmaya ver):\n%s\nAdres: https://(sitenin alan adı)/api/v1/is-emirleri\nBelge: %s/docs/Servis-Defteri-Entegrasyon-API.pdf\n' "$API_ANAHTAR" "$DIZIN" > data/ENTEGRASYON-ANAHTARI.txt )
  API_YENI=1; yaz "     Dış sistem API anahtarı üretildi (kurulum sonunda ekranda gösterilecek)"
fi

# Eski yedek var mı? (yalnızca veritabanı YOKSA: format/sıfırdan kurulumda eski kayıtları geri getirmeyi sorar; güncellemede dokunmaz)
if [ ! -f data/servis.db ] && [ "$EVET" != 1 ] && [ -t 0 ]; then
  echo "   Eski yedek aranıyor (bu bilgisayar, 'servisyedek' USB bellek, Google Drive)..."
  YB="$(venv/bin/python scripts/kurulum_yedek.py bul 2>/dev/null | tail -n1 || true)"
  if [[ "$YB" == *"|"* ]]; then
    IFS='|' read -r YE YZ YM YI <<<"$YB"
    echo "   Bulundu: $YE - $YZ  ($YM müşteri, $YI iş emri)"
    read -r -p "   Bu yedekten devam edilsin mi? Eski kayıtlar geri gelir. [e/H] " YC
    if [[ "$YC" =~ ^[eE] ]]; then
      if venv/bin/python scripts/kurulum_yedek.py yukle; then yaz "     Yedek yüklendi: eski müşteri ve iş emirleri geri geldi."; else yaz "     UYARI: yedek yüklenemedi, boş veritabanıyla devam. Sonra ./servis geri-yukle ile tekrar dene."; fi
    else echo "   Yedek kullanılmadı, boş veritabanıyla kurulacak (yedekler silinmez)."; fi
  else echo "   Yedek bulunamadı (yeni kurulum). Google Drive yedeğin varsa kurulumdan sonra: ./servis bulut-yedek-kur, ardından ./servis geri-yukle."; fi
fi

# Panel şifresi: yalnızca ilk kurulumda sorulur (güncellemede mevcut şifre korunur). Boş bırakılırsa rastgele şifre üretilir.
SIFRE_BELIRLENDI=0
if [ ! -f data/.password_hash ] && [ "$EVET" != 1 ] && [ -t 0 ]; then
  echo "   Panel giriş şifresi: en az 10 karakter. Doğru girene kadar tekrar sorulur. Boş bırakıp Enter'a basarsan rastgele şifre üretilir ve kurulum sonunda gösterilir."
  while true; do
    read -r -s -p "   Şifre: " P1; echo
    if [ -z "$P1" ]; then echo "   Boş bırakıldı: rastgele şifre üretilecek (sonra ./servis sifre ile değiştirebilirsin)."; break; fi
    if [ "${#P1}" -lt 10 ]; then echo "   !!  Şifre en az 10 karakter olmalı. Tekrar dene."; continue; fi
    read -r -s -p "   Şifre (tekrar): " P2; echo
    if [ "$P1" != "$P2" ]; then echo "   !!  Şifreler uyuşmadı. Baştan tekrar dene."; continue; fi
    if SERVIS_SIFRE="$P1" venv/bin/python scripts/sifre_ayarla.py >/dev/null; then SIFRE_BELIRLENDI=1; yaz "     Panel şifresi kaydedildi."; break; fi
    echo "   !!  Şifre kaydedilemedi. Tekrar dene (boş bırakırsan rastgele şifre üretilir)."
  done
  unset P1 P2
fi

# Şifre belirlenmediyse: ilk giriş şifresi şimdi üretilir (data/ILK_SIFRE.txt), kurulum sonunda ekranda gösterilir; servisi başlatınca ayrıca aramana gerek kalmaz.
if [ ! -f data/.password_hash ]; then
  venv/bin/python -I -c "import sys; sys.path.insert(0, 'app'); import config" >>"$PIPLOG" 2>&1 || yaz "     UYARI: ilk şifre şimdi üretilemedi; servis ilk açılışta üretir (journalctl / data/ILK_SIFRE.txt)."
fi

adim "4/6  systemd servis dosyası üretiliyor: install/servis-defteri.service"
ZD="$( { grep -E '^SAAT_DILIMI=' .env 2>/dev/null || true; } | head -1 | cut -d= -f2- | tr -d ' \r\"')"
case "$ZD" in ""|*[!A-Za-z0-9_/+-]*) ZD="Europe/Istanbul";; esac
[ -e "/usr/share/zoneinfo/$ZD" ] || ZD="Europe/Istanbul"
uret() { while IFS= read -r satir; do
  satir="${satir//KULLANICI/$KULLANICI}"; satir="${satir//DIZIN/$DIZIN}"; satir="${satir//ZAMAN_DILIMI/$ZD}"; printf '%s\n' "$satir"
done < "install/$1.example" > "install/$2"; }
uret servis-defteri.service servis-defteri.service
uret servis-defteri-yedek.service servis-defteri-yedek.service
uret servis-defteri-yedek.timer servis-defteri-yedek.timer
uret servis-defteri-usb.service servis-defteri-usb.service
uret servis-defteri-guncelle.service servis-defteri-guncelle.service
uret servis-defteri-guncelle.timer servis-defteri-guncelle.timer

# ---- 5/6  Sunucu olarak kur: tek sudo bloğu (servis, açılışta başlatma, uyku kapatma, saat senkronu, USB yazıcı izni, yedek zamanlayıcısı)
# Port seçimi: .env'deki port (yoksa 5000) başka bir programda doluysa boş bir port seçilip .env'e yazılır.
# Eski kopyanın kendi portunu tuttuğu yeniden kurulumda önce o durdurulur (aşağıda kurulum onaylanmazsa geri başlatılır).
SERVIS_DURDURULDU=0
if command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet servis-defteri.service 2>/dev/null; then
  if $SUDO systemctl stop servis-defteri.service 2>/dev/null; then SERVIS_DURDURULDU=1; fi
fi
if command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet servis-defteri.service 2>/dev/null; then
  yaz "     UYARI: çalışan servis durdurulamadı; port seçimi atlandı (mevcut port korunur)."      # kendi portunu 'dolu' sanıp yanlış porta geçmesin
else
  venv/bin/python scripts/port_sec.py >/dev/null || yaz "     UYARI: port seçilemedi; .env'deki/varsayılan port kullanılacak."
fi
adim "5/6  Servisi kur, açılışta başlat, bilgisayarı sunucu olarak ayarla (sudo)"
BASARISIZ=0; SERVIS_KURULDU=0; TIMER_KURULDU=0; SERVIS_ATLANDI=0
if onay "     Şimdi yapayım mı? (sudo şifresi bir kez sorulur)"; then
  # Çıkış kodu: 0 = servis çalışıyor + yedek zamanlayıcı kurulu; 10 = servis çalışıyor, zamanlayıcı yok; 1 = servis hatalı, zamanlayıcı yok; 11 = servis hatalı, zamanlayıcı kurulu
  set +e
  $SUDO bash -s -- "$DIZIN" "$ETC" <<'SUDO' 2>&1 | tee -a "$LOG"
set -u
DIZIN="$1"; ETC="$2"; KRITIK=0; TIMER=0
ok() { echo "     OK  $*"; }; uy() { echo "     !!  $*  (önemli değil, elle yapabilirsin)"; }; kritik() { echo "     XX  $*"; KRITIK=1; }
mkdir -p "$ETC/systemd/system" "$ETC/systemd/logind.conf.d" "$ETC/udev/rules.d" || kritik "Dizinler oluşturulamadı"
if cp "$DIZIN/install/servis-defteri.service" "$ETC/systemd/system/" && systemctl daemon-reload && systemctl enable --now servis-defteri.service; then
  AKTIF=0; for _ in $(seq 1 15); do if systemctl is-active --quiet servis-defteri.service; then AKTIF=1; break; fi; sleep 1; done
  if [ "$AKTIF" = 1 ]; then ok "Servis kuruldu, başlatıldı ve çalışıyor (bilgisayar açılınca kendiliğinden başlar)"; else kritik "Servis kuruldu ama çalışmıyor. Nedeni: journalctl -u servis-defteri -n 30 --no-pager"; fi
else kritik "Servis kurulamadı (dosya kopyalama / daemon-reload / enable)"; fi
if cp "$DIZIN/install/servis-defteri-yedek.service" "$DIZIN/install/servis-defteri-yedek.timer" "$DIZIN/install/servis-defteri-usb.service" "$ETC/systemd/system/" && systemctl daemon-reload && systemctl enable --now servis-defteri-yedek.timer; then
  if systemctl is-enabled --quiet servis-defteri-yedek.timer; then ok "Gece 02:00 yedeği (systemd zamanlayıcı) kuruldu; bilgisayar o saatte kapalıysa açılınca alınır"; TIMER=1; fi
fi
[ "$TIMER" = 1 ] || uy "Yedek zamanlayıcı kurulamadı (kurulum cron ile deneyecek)"
# Gece güncelleme kontrolü: .env'de GUNCELLEME_DEPO boşsa betik hiçbir şey yapmaz (varsayılan: kapalı)
if cp "$DIZIN/install/servis-defteri-guncelle.service" "$DIZIN/install/servis-defteri-guncelle.timer" "$ETC/systemd/system/" && systemctl daemon-reload && systemctl enable --now servis-defteri-guncelle.timer; then ok "Gece güncelleme kontrolü kuruldu (GUNCELLEME_DEPO ayarlanmadıkça hiçbir şey yapmaz)"; else uy "Güncelleme zamanlayıcısı kurulamadı"; fi
if systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null 2>&1; then ok "Uyku / askıya alma / hazırda bekletme kapatıldı"; else uy "Uyku kapatılamadı"; fi
if cat > "$ETC/systemd/logind.conf.d/servis-defteri.conf" <<'EOC'
# Servis Defteri: bu bilgisayar sunucudur, uyumamalı
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
HandleSuspendKey=ignore
HandleHibernateKey=ignore
IdleAction=ignore
EOC
then ok "Kapak kapanınca ve boşta kalınca bilgisayar açık kalır"; else uy "logind ayarı yazılamadı"; fi
systemctl kill -s HUP systemd-logind >/dev/null 2>&1 || true
if timedatectl set-ntp true >/dev/null 2>&1; then ok "Saat otomatik eşitlenir (NTP)"; else uy "NTP açılamadı"; fi
if [ -f "$DIZIN/install/99-etiket.rules" ]; then
  EID="$({ grep -E '^[[:space:]]*ETIKET_USB_ID=' "$DIZIN/.env" 2>/dev/null || true; } | tail -1 | cut -d= -f2- | tr -d ' \r"' | tr 'A-F' 'a-f')"
  if [[ "$EID" =~ ^[0-9a-f]{4}:[0-9a-f]{4}$ ]]; then printf 'SUBSYSTEM=="usb", ATTR{idVendor}=="%s", ATTR{idProduct}=="%s", GROUP="lp", MODE="0660"\n' "${EID%%:*}" "${EID##*:}" > "$ETC/udev/rules.d/99-etiket-secili.rules"; fi
  if cp "$DIZIN/install/99-etiket.rules" "$ETC/udev/rules.d/"; then { udevadm control --reload-rules; udevadm trigger; } >/dev/null 2>&1; ok "USB etiket yazıcısı izni verildi"; else uy "Yazıcı izni verilemedi"; fi
fi
if [ -f "$DIZIN/install/99-servis-usb-yedek.rules" ]; then
  if cp "$DIZIN/install/99-servis-usb-yedek.rules" "$ETC/udev/rules.d/"; then { udevadm control --reload-rules; udevadm trigger; } >/dev/null 2>&1; ok "Etiketi 'servisyedek' olan USB bellek takılınca yedek otomatik alınır (başka bellekler etkilenmez)"; else uy "USB yedek kuralı yazılamadı"; fi
fi
if [ "$KRITIK" = 1 ]; then [ "$TIMER" = 1 ] && exit 11; exit 1; fi
[ "$TIMER" = 1 ] && exit 0
exit 10
SUDO
  RC=${PIPESTATUS[0]}; set -e
  case "$RC" in
    0)  SERVIS_KURULDU=1; TIMER_KURULDU=1 ;;
    10) SERVIS_KURULDU=1 ;;
    11) BASARISIZ=1; TIMER_KURULDU=1; yaz "     HATA: servis kurulamadı veya başlamadı (çıkış kodu $RC). Ayrıntı: journalctl -u servis-defteri -n 30 --no-pager" ;;
    *)  BASARISIZ=1; yaz "     HATA: servis kurulamadı veya başlamadı (çıkış kodu $RC). Ayrıntı: journalctl -u servis-defteri -n 30 --no-pager ; sistem günlüğü: data/kurulum.log" ;;
  esac
else
  cat <<ATLA | tee -a "$LOG"
     Atlandı. Sonra elle yapmak için:
       sudo cp $DIZIN/install/servis-defteri.service $DIZIN/install/servis-defteri-yedek.service $DIZIN/install/servis-defteri-yedek.timer $DIZIN/install/servis-defteri-usb.service /etc/systemd/system/
       sudo systemctl daemon-reload && sudo systemctl enable --now servis-defteri.service servis-defteri-yedek.timer
       sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target     # uyumasın
       sudo cp $DIZIN/install/99-etiket.rules $DIZIN/install/99-servis-usb-yedek.rules /etc/udev/rules.d/ && sudo udevadm control --reload-rules && sudo udevadm trigger
ATLA
  SERVIS_ATLANDI=1
  [ "$SERVIS_DURDURULDU" = 1 ] && $SUDO systemctl start servis-defteri.service 2>/dev/null     # eski kopya portu bırakmak için durdurulmuştu: geri başlat
  yaz "     !!  SERVİS KURULMADI: uygulama bu hâliyle kendiliğinden çalışmaz (açılışta başlamaz, ./servis baslat çalışmaz)."
  yaz "         Kurmak için ./servis kur komutunu tekrar çalıştır ve bu adımda E yaz. Yalnızca denemek için: ./servis calistir"
fi

# ---- 6/6  Yedek zamanlaması: systemd zamanlayıcı kurulduysa o; değilse kullanıcı cron'u (sudo gerekmez, tekrar çalıştırınca çoğalmaz)
adim "6/6  Günlük yedek (her gece 02:00) ve açılış kontrolü"
mkdir -p data/yedekler
if [ "$TIMER_KURULDU" = 1 ]; then
  command -v crontab >/dev/null && { crontab -l 2>/dev/null | grep -v 'servis-defteri-yedek' | crontab - 2>/dev/null || true; }   # eski cron satırı varsa çift yedek olmasın
  yaz "     Yedek: systemd zamanlayıcı (durum: systemctl list-timers servis-defteri-yedek; kayıt: journalctl -u servis-defteri-yedek)"
elif command -v crontab >/dev/null; then
  if ( crontab -l 2>/dev/null | grep -v 'servis-defteri-yedek' || true; echo "0 2 * * * $DIZIN/venv/bin/python $DIZIN/scripts/yedek.py >> $DIZIN/data/yedekler/backup.log 2>&1 # servis-defteri-yedek" ) | crontab -; then
    yaz "     Gece 02:00 yedeği cron ile ayarlandı (cron bilgisayarın saat dilimine göre çalışır; data/yedekler/)"
    pgrep -x cron >/dev/null || pgrep -x crond >/dev/null || yaz "     UYARI: cron hizmeti çalışmıyor görünüyor: sudo systemctl enable --now cron"
  else BASARISIZ=1; yaz "     HATA: cron satırı eklenemedi; yedek zamanlanmadı. Elle çalıştır: ./servis yedek"; fi
else BASARISIZ=1; yaz "     HATA: yedek zamanlanamadı (systemd zamanlayıcı kurulmadı, cron da yok). Çözüm: sudo apt install -y cron ve kurulumu tekrar çalıştır."; fi
if [ "$SERVIS_KURULDU" = 1 ]; then
  SAGLIK=0
env_oku() { { grep -E "^$1=" .env 2>/dev/null || true; } | tail -1 | cut -d= -f2- | tr -d ' \r"'"'"; }
SH_ADRES="$(env_oku DINLE_ADRES)"; case "$SH_ADRES" in ""|0.0.0.0|::) SH_ADRES=127.0.0.1;; esac
SH_PORT="$(env_oku DINLE_PORT)"; [ -n "$SH_PORT" ] || SH_PORT="$(env_oku PORT)"; SH_PORT="${SH_PORT:-5000}"; SAGLIK_URL="http://$SH_ADRES:$SH_PORT/saglik"
  for _ in $(seq 1 30); do
    if venv/bin/python -I -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('$SAGLIK_URL', timeout=2).status == 200 else 1)" >/dev/null 2>&1; then SAGLIK=1; break; fi
    sleep 1
  done
  if [ "$SAGLIK" = 1 ]; then yaz "     Uygulama çalışıyor: ${SAGLIK_URL%/saglik}"
  else BASARISIZ=1; yaz "     HATA: servis başladı ama 30 saniyede cevap vermedi ($SAGLIK_URL). Nedeni: journalctl -u servis-defteri -n 30 --no-pager. .env içinde DINLE_ADRES/DINLE_PORT'u değiştirdiysen adresi ona göre kontrol et."; fi
fi
echo | tee -a "$LOG"
if [ "$BASARISIZ" = 0 ] && [ "$SERVIS_ATLANDI" = 1 ]; then yaz "KURULUM YARIM KALDI: dosyalar ve ayarlar hazır ama servis kurulmadı, uygulama çalışmıyor. ./servis kur ile tekrar çalıştır (5. adımda E) ya da denemek için ./servis calistir."
elif [ "$BASARISIZ" = 0 ]; then yaz "Kurulum tamam. İnternete açmak için ters vekil/tünel gerekir (docs/LINUX-KURULUM.md ve docs/DOMAIN-BAGLAMA.txt; tünel hazır olunca ./servis domain)."
else yaz "KURULUM TAMAMLANAMADI: yukarıdaki HATA satırlarına bak, düzelttikten sonra betiği tekrar çalıştır (güvenle tekrarlanabilir)."; fi
yaz "Ayrıntılı kayıt: data/kurulum.log"
yaz "Günlük kullanım: ./servis  (Windows'taki SERVIS-DEFTERI.bat menüsüyle aynı numaralar: 1 başlat ... 11 kur, 12 kaldır, 13 alan adı, 14 konum)"

# Gizli bilgiler yalnızca ekrana yazılır, kurulum kaydına (log) girmez.
echo
echo "================ BU BİLGİLERİ ŞİMDİ KAYDET ================"
if [ -f data/ILK_SIFRE.txt ]; then echo " Panel girişi:"; sed 's/^/   /' data/ILK_SIFRE.txt | head -n1
elif [ "$SIFRE_BELIRLENDI" = 1 ]; then echo " Panel girişi: kurulum sırasında belirlediğin şifre (unutursan ./servis sifre)."; fi
if [ "$API_YENI" = "1" ]; then echo " Dış sistem API anahtarı (yalnızca entegrasyonu kuracak firmaya ver):"; echo "   $API_ANAHTAR"; echo "   (data/ENTEGRASYON-ANAHTARI.txt dosyasında da durur)"; fi
if [ "$API_YENI" != "1" ] && [ -f data/ENTEGRASYON-ANAHTARI.txt ]; then echo " Dış sistem API anahtarı daha önce üretilmişti: data/ENTEGRASYON-ANAHTARI.txt"; fi
echo "============================================================"
[ "$BASARISIZ" = 0 ] || exit 1
