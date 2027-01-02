#!/bin/bash
# ./servis kaldir (ya da menü 12): kurulumun yaptıklarının tersini yapar. Windows'taki kaldir.ps1 ile aynı mantık.
#  1) servis + yedek zamanlayıcısı + USB servisini durdurup siler  2) udev/logind ayarlarını siler  3) cron satırını siler
#  4) kayıtların (data) ne olacağını SORAR  5) program klasörünü siler (isteğe bağlı)
# Dokunmaz: Cloudflare tüneli, yazıcı, sistem paketleri (python3, rclone...), .env içindeki dış yedek klasörü.
# Soru sormadan:  ./servis kaldir --evet [--veri-sil | --veri-sakla | --programi-sakla]
set -u
DIZIN="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
SUDO="${SERVIS_SUDO:-sudo}"; ETC="${SERVIS_ETC:-/etc}"; [ "$(id -u)" = 0 ] && [ -z "${SERVIS_SUDO:-}" ] && SUDO=""
EVET=0; SECIM=""
for a in "$@"; do case "$a" in --evet) EVET=1;; --veri-sil) SECIM=2;; --veri-sakla) SECIM=1;; --programi-sakla) SECIM=3;; esac; done
adim() { echo; echo ">> $*"; }; tamam() { echo "   OK  $*"; }; uyari() { echo "   !!  $*"; }

main() {
cd "$HOME" 2>/dev/null || cd /
echo "============================================="
echo "   SERVİS DEFTERİ KALDIRMA"
echo "============================================="
echo " Bu işlem şunları yapar:"
echo "   - servis-defteri servisini, gece yedeği zamanlayıcısını ve USB yedek servisini durdurup siler"
echo "   - USB yazıcı/yedek izin kurallarını ve uyku-kapatma ayarını siler, cron yedek satırını siler"
echo "   - $DIZIN klasörünü siler (kayıtların ne olacağını birazdan sorarım)"
echo " Dokunmaz: Cloudflare tüneli, yazıcı, sistem paketleri, .env içindeki dış yedek klasörü."
if [ "$EVET" != 1 ]; then
  read -r -p " Devam etmek için E yaz (vazgeçmek için sadece Enter): " c
  [[ "$c" =~ ^[eE] ]] || { echo " Vazgeçildi, hiçbir şey değişmedi."; return 0; }
fi
DATA="$DIZIN/data"; DIS=""
[ -f "$DIZIN/.env" ] && DIS="$(grep -E '^YEDEK_KLASORU=' "$DIZIN/.env" | tail -1 | cut -d= -f2- | tr -d '\r"' )"

adim "1/5 Servisler durduruluyor ve siliniyor"
for u in servis-defteri.service servis-defteri-yedek.timer servis-defteri-yedek.service servis-defteri-usb.service servis-defteri-guncelle.timer servis-defteri-guncelle.service; do
  if [ -f "$ETC/systemd/system/$u" ]; then
    $SUDO systemctl disable --now "$u" >/dev/null 2>&1
    if $SUDO rm -f "$ETC/systemd/system/$u"; then tamam "$u silindi."; else uyari "$u silinemedi."; fi
  else tamam "$u zaten yok."; fi
done
$SUDO systemctl daemon-reload >/dev/null 2>&1
adim "2/5 USB yazıcı/yedek kuralları ve uyku ayarı siliniyor"
for f in "$ETC/udev/rules.d/99-etiket.rules" "$ETC/udev/rules.d/99-etiket-secili.rules" "$ETC/udev/rules.d/99-servis-usb-yedek.rules" "$ETC/systemd/logind.conf.d/servis-defteri.conf"; do
  [ -f "$f" ] && { $SUDO rm -f "$f" && tamam "$(basename "$f") silindi." || uyari "$f silinemedi."; }
done
$SUDO udevadm control --reload-rules >/dev/null 2>&1
$SUDO systemctl kill -s HUP systemd-logind >/dev/null 2>&1 || true      # silinen logind ayarı hemen devreden çıksın
$SUDO systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null 2>&1 && tamam "Uyku / askıya alma ayarı geri açıldı."
adim "3/5 Cron yedek satırı"
if command -v crontab >/dev/null && crontab -l 2>/dev/null | grep -q 'servis-defteri-yedek'; then
  if crontab -l 2>/dev/null | grep -v 'servis-defteri-yedek' | crontab - 2>/dev/null; then tamam "cron satırı silindi."; else uyari "cron satırı silinemedi: crontab -e ile 'servis-defteri-yedek' satırını sil."; fi
else tamam "cron satırı yok."; fi

adim "4/5 Kayıtların (müşteri, araç, iş emri, yedekler) durumu"
SIL_KLASOR=1; YEDEK_KLASOR=""
if [ -z "$SECIM" ]; then
  if [ "$EVET" = 1 ]; then SECIM=1
  else
    [ -f "$DATA/servis.db" ] && echo "   Veritabanı bulundu: $(du -k "$DATA/servis.db" | cut -f1) KB, son değişiklik $(date -r "$DATA/servis.db" '+%d.%m.%Y %H:%M')" || echo "   Veritabanı yok (uygulama hiç çalışmamış olabilir)."
    echo "   [1] KAYITLARI SAKLA (önerilen): data klasörü ~/ServisDefteriYedek-<tarih> altına kopyalanır, sonra program silinir"
    echo "   [2] HEPSİNİ SİL: kayıtlar ve yedekler dahil her şey silinir, GERİ DÖNÜŞÜ YOKTUR"
    echo "   [3] SİLME: sadece servisleri kaldır; $DIZIN olduğu gibi kalır"
    read -r -p "   Seçiminiz [1/2/3] (Enter = 1): " c; SECIM=1
    if [ "$c" = 2 ]; then read -r -p "   Emin misin? Silmek için SIL yaz: " o; if [ "$o" = SIL ]; then SECIM=2; else uyari "Onaylanmadı, kayıtlar SAKLANACAK (seçenek 1)."; fi
    elif [ "$c" = 3 ]; then SECIM=3; fi
  fi
fi
if [ "$SECIM" = 1 ] && [ ! -d "$DATA" ]; then tamam "Saklanacak kayıt yok."; SECIM=2; fi
# Uygulama hâlâ çalışıyor mu? Tam yollu süreç pgrep ile, "python scripts/calistir.py" gibi GÖRELİ yolla başlatılan ise çalışma klasöründen bulunur.
uygulama_calisiyor() {
  command -v pgrep >/dev/null 2>&1 && pgrep -f "$DIZIN/scripts/calistir\.py|$DIZIN/app/app\.py|waitress.*$DIZIN" >/dev/null 2>&1 && return 0
  local p kok; kok=$(readlink -f "$DIZIN") || return 1
  for p in /proc/[0-9]*; do
    case "$(readlink "$p/cwd" 2>/dev/null)" in "$kok"|"$kok/app") ;; *) continue ;; esac
    tr '\0' '\n' < "$p/cmdline" 2>/dev/null | grep -qE '^(\./)?(scripts/calistir\.py|app/app\.py|app\.py)$' && return 0
  done
  return 1
}
if { [ "$SECIM" = 1 ] || [ "$SECIM" = 2 ]; } && uygulama_calisiyor; then
  uyari "Uygulama hâlâ çalışıyor (elle başlatılmış bir süreç var). Çalışırken veri tutarlı kopyalanamaz/silinemez; önce uygulamayı kapat. Klasör SİLİNMEYECEK."; SECIM=3
fi
if [ "$SECIM" = 1 ]; then
  YEDEK_KLASOR="$HOME/ServisDefteriYedek-$(date +%Y%m%d-%H%M)"
  if mkdir -p "$YEDEK_KLASOR" && cp -a "$DATA" "$YEDEK_KLASOR/data" && { [ ! -f "$DIZIN/.env" ] || cp -a "$DIZIN/.env" "$YEDEK_KLASOR/.env"; } \
     && { [ ! -f "$DATA/servis.db" ] || cmp -s "$DATA/servis.db" "$YEDEK_KLASOR/data/servis.db"; }; then tamam "Kayıtlar kopyalandı: $YEDEK_KLASOR"
  else uyari "Kayıtlar tam kopyalanamadı! Güvenlik için klasör SİLİNMEYECEK."; SIL_KLASOR=0; YEDEK_KLASOR=""; fi
elif [ "$SECIM" = 2 ]; then uyari "Kayıtlar ve yedekler silinecek."
else tamam "$DIZIN olduğu gibi bırakıldı."; SIL_KLASOR=0; fi

adim "5/5 Program klasörü"
if [ "$SIL_KLASOR" = 1 ]; then
  case "$DIZIN" in ""|/|"$HOME") uyari "Güvenli olmayan yol, silinmedi: $DIZIN";; *) if rm -rf "$DIZIN"; then tamam "$DIZIN silindi."; else uyari "$DIZIN tamamen silinemedi."; fi;; esac
else tamam "Klasör silinmedi (seçimin gereği)."; fi

echo; echo "============================================="; echo "   KONTROL"; echo "============================================="
kalan=0; for u in servis-defteri.service servis-defteri-yedek.timer; do [ -f "$ETC/systemd/system/$u" ] && { uyari "$u duruyor."; kalan=1; }; done
[ "$kalan" = 0 ] && tamam "Servisler kaldırıldı."
[ "$SIL_KLASOR" = 1 ] && { [ -e "$DIZIN" ] && uyari "$DIZIN duruyor." || tamam "$DIZIN silindi."; }
[ -n "$YEDEK_KLASOR" ] && echo " Kayıtların burada: $YEDEK_KLASOR"
[ -n "$DIS" ] && echo " Dış yedek klasörü SİLİNMEDİ: $DIS"
command -v cloudflared >/dev/null && echo " Bu bilgisayarda cloudflared var; ayrı bir programdır, DOKUNULMADI (kaldırmak: sudo cloudflared service uninstall)."
echo " Yazıcı ve sistem paketleri değiştirilmedi."
return 0
}
main
exit $?
