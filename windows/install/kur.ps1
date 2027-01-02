# SERVIS-DEFTERI.bat (menu > Kur) tarafindan YONETICI olarak cagrilir. Tek seferde kurar:
#  1) dosyalari C:\ServisDefteri'ne kopyalar  2) Python 3.12 yoksa kurar  3) paketleri kurar; isletme bilgilerini, sifreyi ve API anahtarini hazirlar
#  4) bilgisayar acilinca otomatik baslatma + gece yedegi  5) bilgisayari sunucu olarak ayarlar (uyku kapali, guncelleme gece)
#  6) uygulamanin acildigini dogrular  7) yaziciyi arar, deneme etiketi basar  8) masaustu kisayollari; en sonda sifre + API anahtari
$ErrorActionPreference = 'Stop'
# Turkce harfler konsolda bozulmasin: hem PowerShell hem Python ciktisi UTF-8
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$env:PYTHONUTF8 = '1'
$Hedef  = 'C:\ServisDefteri'
$Kaynak = Split-Path -Parent $PSScriptRoot
$ProgressPreference = 'SilentlyContinue'   # PS 5.1'de Invoke-WebRequest ilerleme cubugu indirmeyi cok yavaslatir
$script:SonAdim = 'Baslangic'
$script:SonCikti = @()
# Hata raporu yardimcisi (kurulum hatasinda kurulum-hata.txt uretir). Dosya yoksa/bozuksa asagidaki yedek tanimlar gecerli kalir, kurulum yine calisir.
$yardimci = Join-Path $PSScriptRoot 'hata-raporu.ps1'
function Native-Calistir([string]$Exe, [string[]]$Arg) { $eski = $ErrorActionPreference; $ErrorActionPreference = 'Continue'; try { $c = & $Exe @Arg 2>&1 | ForEach-Object { "$_" }; $k = $LASTEXITCODE } finally { $ErrorActionPreference = $eski }; $script:SonCikti = @($c); return $k }
function Hata-Raporu { param($Hata, [string]$Adim, [string]$LogYol, [string]$RaporKlasor, [string]$Baslik, [string]$Kaynak) }
if (Test-Path $yardimci) { try { . $yardimci } catch { Write-Host 'Uyari: hata-raporu.ps1 yuklenemedi (kurulum yine de calisir).' -ForegroundColor Yellow } }
function Adim($m) { $script:SonAdim = $m; Write-Host ''; Write-Host ('>> ' + $m) -ForegroundColor Cyan }
function Tamam($m) { Write-Host ('   OK  ' + $m) -ForegroundColor Green }
function SifreDuz($g) { $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($g); try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) } }
function Env-Yaz([string]$Anahtar, [string]$Deger) {
  $yol = Join-Path $Hedef '.env'; $m = [IO.File]::ReadAllText($yol); $d = ($Deger -replace '[\r\n]', ' ').Trim()
  $kalip = '(?m)^\s*' + [regex]::Escape($Anahtar) + '\s*=.*$'
  if ($m -match $kalip) { $m = [regex]::Replace($m, $kalip, { param($x) $Anahtar + '=' + $d }) } else { $m = $m.TrimEnd() + "`n" + $Anahtar + '=' + $d + "`n" }
  [IO.File]::WriteAllText($yol, $m, (New-Object Text.UTF8Encoding($false)))
}
function Isletme-Yaz([string]$Anahtar, [string]$Deger) {
  # Gizli olmayan isletme bilgileri data\isletme.env dosyasina yazilir (.env'de yalniz sifre/anahtar/teknik ayarlar kalir)
  $yol = Join-Path $Hedef 'data\isletme.env'; $m = ''; if (Test-Path $yol) { $m = [IO.File]::ReadAllText($yol) }; $d = ($Deger -replace '[\r\n]', ' ').Trim()
  $kalip = '(?m)^\s*' + [regex]::Escape($Anahtar) + '\s*=.*$'
  if ($m -match $kalip) { $m = [regex]::Replace($m, $kalip, { param($x) $Anahtar + '=' + $d }) } else { $m = $m.TrimEnd() + "`n" + $Anahtar + '=' + $d + "`n"; $m = $m.TrimStart() }
  [IO.File]::WriteAllText($yol, $m, (New-Object Text.UTF8Encoding($false)))
}
function Uyari($m) { Write-Host ('   !!  ' + $m) -ForegroundColor Yellow }

try {
  New-Item -ItemType Directory -Force -Path (Join-Path $Hedef 'data') | Out-Null
  try { Start-Transcript -Path (Join-Path $Hedef 'data\kurulum.log') -Append | Out-Null } catch {}
  Write-Host '=============================================' -ForegroundColor Cyan
  Write-Host '   SERVIS DEFTERI Kurulumu' -ForegroundColor Cyan
  Write-Host '=============================================' -ForegroundColor Cyan

  # ---- 1) Dosyalari yerlestir
  Adim '1/8 Dosyalar C:\ServisDefteri klasorune yerlestiriliyor'
  # Onceki bir kaldirmadan kalan "klasoru sil" kaydi (RunOnce) yeni kurulumu silmesin
  try { Remove-ItemProperty -Path 'HKLM:\Software\Microsoft\Windows\CurrentVersion\RunOnce' -Name 'ServisDefteriSil' -ErrorAction SilentlyContinue } catch {}
  # Guncelleme: calisan eski surum dursun, yeni dosyalar yerlessin, sonra yeniden baslasin (veriler yerinde kalir)
  try { Stop-ScheduledTask -TaskName 'ServisDefteri' -ErrorAction SilentlyContinue } catch {}
  Start-Sleep -Seconds 2
  if ($Kaynak.TrimEnd('\') -ine $Hedef) {
    New-Item -ItemType Directory -Force -Path $Hedef | Out-Null
    # data (kayitlar), venv ve mevcut .env ASLA ezilmez: guncelleme yaparken verilerin silinmez
    robocopy $Kaynak $Hedef /E /XD data venv __pycache__ .git /XF .env /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw 'Dosyalar kopyalanamadi (robocopy hatasi).' }
    $global:LASTEXITCODE = 0
    if (-not (Test-Path (Join-Path $Hedef '.env')) -and (Test-Path (Join-Path $Kaynak '.env'))) { Copy-Item (Join-Path $Kaynak '.env') (Join-Path $Hedef '.env') }
    Tamam 'Dosyalar kopyalandi.'
  } else { Tamam 'Zaten C:\ServisDefteri icindesin.' }
  $yeniEnv = $false
  if (-not (Test-Path (Join-Path $Hedef '.env'))) { Copy-Item (Join-Path $Hedef '.env.example') (Join-Path $Hedef '.env'); $yeniEnv = $true; Tamam '.env ayar dosyasi olusturuldu.' }
  New-Item -ItemType Directory -Force -Path (Join-Path $Hedef 'data') | Out-Null
  # data klasoru (kayitlar, sifre ozeti, gizli anahtar): yalnizca SYSTEM ve Yoneticiler okuyabilsin (dil bagimsiz SID'lerle)
  $null = Native-Calistir 'icacls' @((Join-Path $Hedef 'data'), '/reset', '/T', '/C')
  $aclData = Native-Calistir 'icacls' @((Join-Path $Hedef 'data'), '/inheritance:r', '/grant:r', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F')
  $aclEnv = Native-Calistir 'icacls' @((Join-Path $Hedef '.env'), '/inheritance:r', '/grant:r', '*S-1-5-18:F', '*S-1-5-32-544:F')   # API anahtari .env icinde: standart kullanicilar okuyamasin
  if ($aclData -eq 0 -and $aclEnv -eq 0) { Tamam 'data klasoru ve .env yalnizca Yonetici/SYSTEM erisimine kisitlandi.' } else { Uyari 'data klasorunun izinleri kisitlanamadi (icacls hata verdi). Bilgisayarda baska Windows kullanicilari varsa C:\ServisDefteri\data klasorunu elle kisitla.' }

  # ---- 2) Python 3.12 (3.10-3.12 kabul; daha yeni surumlerde paket uyumsuzlugu olabilir)
  Adim '2/8 Python kontrol ediliyor'
  function Python-Bul {
    $adaylar = @()
    try { $p = & py -3.12 -c 'import sys;print(sys.executable)' 2>$null; if ($LASTEXITCODE -eq 0 -and $p) { $adaylar += $p.Trim() } } catch {}
    $adaylar += @("$env:ProgramFiles\Python312\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
                  "$env:ProgramFiles\Python311\python.exe", "$env:ProgramFiles\Python310\python.exe")
    foreach ($a in $adaylar) {
      if ($a -and (Test-Path $a)) {
        try { $v = & $a --version 2>&1; if ("$v" -match 'Python 3\.(10|11|12)\.') { return $a } } catch {}
      }
    }
    try { $v = & python --version 2>&1; if ("$v" -match 'Python 3\.(10|11|12)\.') { return (Get-Command python).Source } } catch {}
    return $null
  }
  $py = Python-Bul
  $pyKurduk = $false
  if (-not $py) {
    $pyKurduk = $true
    Uyari 'Python bulunamadi, kuruluyor (internet gerekir, birkac dakika surer)...'
    try { & winget install -e --id Python.Python.3.12 --scope machine --silent --accept-package-agreements --accept-source-agreements | Out-Host } catch { Uyari 'winget kullanilamadi.' }
    $py = Python-Bul
    if (-not $py) {
      Uyari 'python.org uzerinden indiriliyor...'
      $exe = Join-Path $env:TEMP 'python-3.12.8-amd64.exe'
      [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
      Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile $exe
      $imza = Get-AuthenticodeSignature -FilePath $exe
      if ($imza.Status -ne 'Valid' -or "$($imza.SignerCertificate.Subject)" -notmatch 'Python Software Foundation') { Remove-Item $exe -Force -ErrorAction SilentlyContinue; throw 'Indirilen Python kurulum dosyasinin dijital imzasi dogrulanamadi (indirme bozuk ya da degistirilmis olabilir). Python 3.12 u python.org adresinden elle kur.' }
      Start-Process -FilePath $exe -ArgumentList '/quiet','InstallAllUsers=1','PrependPath=1','Include_launcher=1' -Wait
      $py = Python-Bul
    }
    if (-not $py) { throw 'Python kurulamadi. https://www.python.org/downloads/ adresinden Python 3.12 kur ("Add python.exe to PATH" isaretli), sonra SERVIS-DEFTERI.bat dosyasini tekrar calistir (menu: Kur).' }
  }
  Tamam ("Python: $py")
  # Python'u BU kurulum yuklediyse iz birak: SERVIS-DEFTERI.bat > Kaldir yalnizca o durumda (ve sorarak) Python'u da kaldirir
  if ($pyKurduk) { Set-Content -Path (Join-Path $Hedef 'data\python_kuruldu.txt') -Encoding ASCII -Value ("Python bu kurulum tarafindan yuklendi: " + (Get-Date -Format s)) }

  # ---- 3) Sanal ortam + paketler
  Adim '3/8 Gerekli paketler kuruluyor (internet gerekir, birkac dakika surebilir)'
  Set-Location $Hedef
  $vpy = Join-Path $Hedef 'venv\Scripts\python.exe'
  if (-not (Test-Path $vpy)) { & $py -m venv venv; if ($LASTEXITCODE -ne 0) { throw 'Sanal ortam olusturulamadi.' } }
  $kod = Native-Calistir $vpy @('-m','pip','install','--disable-pip-version-check','--quiet','--upgrade','pip')
  if ($kod -ne 0) { Uyari 'pip guncellenemedi (onemli degil, eski surumle devam ediliyor).' }
  $kod = Native-Calistir $vpy @('-m','pip','install','--disable-pip-version-check','--quiet','-r','requirements.txt','-c','constraints.txt')
  if ($kod -ne 0) {
    Uyari ('Ilk deneme basarisiz (pip cikis kodu ' + $kod + '), tekrar deneniyor...')
    $script:SonCikti | Select-Object -Last 15 | ForEach-Object { Write-Host ('      ' + $_) -ForegroundColor DarkYellow }
    Start-Sleep -Seconds 3
    $kod = Native-Calistir $vpy @('-m','pip','install','--disable-pip-version-check','-r','requirements.txt','-c','constraints.txt')
    $script:SonCikti | ForEach-Object { Write-Host ('      ' + $_) }
    if ($kod -ne 0) { throw ('Paketler kurulamadi (pip cikis kodu ' + $kod + '). Internet baglantisini kontrol edip SERVIS-DEFTERI.bat dosyasini tekrar calistir (menu: Kur).') }
  }
  $kod = Native-Calistir $vpy @('-c','import flask, waitress, qrcode, PIL; print(1)')
  if ($kod -ne 0) { throw 'Paket dogrulamasi basarisiz (flask/waitress/qrcode/PIL yuklenemedi).' }
  $kod = Native-Calistir $vpy @('-c','import win32print; print(1)')
  if ($kod -ne 0) { Uyari 'pywin32 (yazici modulu) yuklenemedi: etiket yazdirma calismayabilir (kurulum devam ediyor). Microsoft Visual C++ Redistributable (x64) kurulu olmayabilir.' }
  Tamam 'Paketler kuruldu ve dogrulandi.'

  # ---- Yedek var mi? (yalnizca veritabani YOKSA: format/sifirdan kurulumda eski kayitlari geri getirmeyi sorar; guncellemede dokunmaz)
  if (-not (Test-Path (Join-Path $Hedef 'data\servis.db'))) {
    Adim 'Eski yedek araniyor (bu bilgisayar, SERVISYEDEK USB bellek, Google Drive)'
    $ErrorActionPreference = 'Continue'
    $yb = (& $vpy (Join-Path $Hedef 'scripts\kurulum_yedek.py') bul 2>$null | Select-Object -Last 1)
    $ybKod = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($ybKod -eq 0 -and $yb -match '\|') {
      $pp = "$yb".Split('|')
      Write-Host ('   Bulundu: ' + $pp[0] + ' - ' + $pp[1] + '  (' + $pp[2] + ' musteri, ' + $pp[3] + ' is emri)') -ForegroundColor Yellow
      $cv = Read-Host '   Bu yedekten devam edilsin mi? Eski kayitlar geri gelir. [E = evet / H = hayir, bos yeni kurulum]'
      if ($cv -match '^[eE]') {
        $ErrorActionPreference = 'Continue'
        & $vpy (Join-Path $Hedef 'scripts\kurulum_yedek.py') yukle | Out-Host
        $yk = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($yk -eq 0) { Tamam 'Yedek yuklendi: eski musteri ve is emirleri geri geldi.'; $yedekYuklendi = $true } else { Uyari 'Yedek yuklenemedi, bos veritabaniyla devam ediliyor. Sonra SERVIS-DEFTERI.bat > Yedekten geri yukle ile tekrar deneyebilirsin.' }
      } else { Write-Host '   Yedek kullanilmadi, bos veritabaniyla kurulacak (yedekler silinmez).' }
    } else { Write-Host '   Yedek bulunamadi (yeni kurulum). Google Drive yedegin varsa: kurulumdan sonra SERVIS-DEFTERI.bat > Google Drive yedegi kur, ardindan Yedekten geri yukle.' }
  }

  # ---- Dis sistem (muhasebe vb.) API anahtari (yoksa uretilir; mevcut anahtar ve .env'deki diger ayarlar KORUNUR)
  $envYol = Join-Path $Hedef '.env'
  $envMetin = if (Test-Path $envYol) { [IO.File]::ReadAllText($envYol) } else { '' }
  if ($envMetin -notmatch '(?m)^[ \t]*ENTEGRASYON_API_ANAHTARI[ \t]*=[ \t]*\S') {
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create(); $bayt = New-Object byte[] 30; $rng.GetBytes($bayt)
    $apiAnahtar = ([Convert]::ToBase64String($bayt)).Replace('+','A').Replace('/','B').Replace('=','')
    $yeniSatir = "`r`n# Dis sistem API entegrasyonu (docs\ENTEGRASYON-API.md). Bu anahtari yalnizca entegrasyonu kuracak firmaya ver.`r`nENTEGRASYON_API_ANAHTARI=$apiAnahtar`r`n"
    [IO.File]::AppendAllText($envYol, $yeniSatir, (New-Object Text.UTF8Encoding($false)))
    Set-Content -Path (Join-Path $Hedef 'data\ENTEGRASYON-ANAHTARI.txt') -Encoding ASCII -Value @("API anahtari (gizli tut, yalnizca entegrasyonu kuracak firmaya ver):", $apiAnahtar, "Adres: (sitenin alan adi)/api/v1/is-emirleri", "Belge: C:\ServisDefteri\docs\Servis-Defteri-Entegrasyon-API.pdf")
    $apiYeni = $true
  }

  # ---- Panel sifresi (yalnizca ilk kurulumda sorulur; guncellemede mevcut sifre korunur)
  $hashDosya = Join-Path $Hedef 'data\.password_hash'
  if (-not (Test-Path $hashDosya)) {
    Adim 'Panel giris sifresi belirle'
    Write-Host '   En az 10 karakter. Dogru girene kadar tekrar sorulur. Bos birakip Enter''a basarsan rastgele bir sifre uretilir ve kurulum sonunda ekranda gosterilir.'
    while ($true) {
      $sec = Read-Host '   Sifre' -AsSecureString
      $duz = SifreDuz $sec
      if (-not $duz) { Uyari 'Bos birakildi: rastgele sifre uretilecek (sonra SERVIS-DEFTERI.bat > Sifre degistir ile degistirebilirsin).'; break }
      if ($duz.Length -lt 10) { Uyari 'Sifre en az 10 karakter olmali. Tekrar dene.'; continue }
      $sec2 = Read-Host '   Sifre (tekrar)' -AsSecureString
      $duz2 = SifreDuz $sec2
      if ($duz -ne $duz2) { Uyari 'Sifreler uyusmadi. Bastan tekrar dene.'; continue }
      $env:SERVIS_SIFRE = $duz
      & $vpy (Join-Path $Hedef 'scripts\sifre_ayarla.py') | Out-Host
      $sifreKod = $LASTEXITCODE
      Remove-Item Env:\SERVIS_SIFRE -ErrorAction SilentlyContinue
      if ($sifreKod -eq 0) { $sifreBelirlendi = $true; break }
      Uyari 'Sifre kaydedilemedi. Tekrar dene (bos birakirsan rastgele sifre uretilir).'
    }
  }

  # ---- Isletme adi (ilk kurulumda zorunlu); telefon, adres, saatler, hizmet kartlari vb. sonra "Ozellestir" menusunden girilir
  $islDosya = Join-Path $Hedef 'data\isletme.env'
  $adVar = $false; try { if (([IO.File]::ReadAllText($islDosya)) -match '(?m)^[ \t]*ISLETME_ADI[ \t]*=[ \t]*(\S.*)$') { $adVar = $true } } catch {}
  if (-not $adVar) {
    Adim 'Isletme adi ve konum (vitrin sayfasi ve etiket icin). Telefon, adres, saatler, hizmet kartlari gibi digerlerini sonra SERVIS-DEFTERI.bat > 17 (Ozellestir) ile girersin'
    # Google Haritalar linki: isletme adi + konum (vitrinde harita ve "Yol tarifi") otomatik alinir; bos birakilabilir
    & $vpy (Join-Path $Hedef 'scripts\konum_coz.py') --kurulum
    $global:LASTEXITCODE = 0
    try { if (([IO.File]::ReadAllText($islDosya)) -match '(?m)^[ \t]*ISLETME_ADI[ \t]*=[ \t]*(\S.*)$') { $adVar = $true } } catch {}
    for ($deneme = 0; (-not $adVar) -and $deneme -lt 3; $deneme++) {
      $v = Read-Host '   Isletme adi (zorunlu)'
      if ($v.Trim()) { Isletme-Yaz 'ISLETME_ADI' $v; Isletme-Yaz 'ETIKET_BASLIK' ($v.Trim().ToUpper().Substring(0, [Math]::Min(18, $v.Trim().Length))); $adVar = $true }
    }
    if (-not $adVar) { Uyari 'Isletme adi girilmedi; sonra SERVIS-DEFTERI.bat > 17 (Ozellestir) ile girebilirsin' }
  }

  # ---- Surekli guncel kalma (E/H): GitHub'dan gece guncelleme. Daha once karar verildiyse (.env'de GUNCELLEME_DEPO satiri) sorulmaz.
  & $vpy (Join-Path $Hedef 'scripts\guncelle.py') --soru
  $global:LASTEXITCODE = 0

  # ---- Port secimi: .env'deki port (yoksa 5000) baska bir programda doluysa bos bir port secilip .env'e yazilir.
  # Eski kopya adim 1'de durduruldu; yani 'dolu' ise baska bir program kullaniyordur.
  $portCikti = & $vpy (Join-Path $Hedef 'scripts\port_sec.py')
  $global:LASTEXITCODE = 0
  $Port = 5000; if ((($portCikti | Select-Object -Last 1) -as [string]) -match 'PORT=(\d{1,5})') { $Port = [int]$Matches[1] }

  # ---- 3b) Program klasorleri: standart kullanicilar yalniz OKUYABILSIN. Zamanlanmis gorevler SYSTEM olarak buradaki kodu calistirir;
  # yazma izni olan siradan bir kullanici bu dosyalari degistirip yonetici yetkisi kazanmasin. (data ve .env yukarida ayrica kisitli)
  # Dizin duzeyinde ayar yeter: alt dosyalar izni miras alir, bu yuzden venv gibi buyuk klasorlerde /T gerekmez.
  $aclSorun = $false
  foreach ($d in 'app', 'scripts', 'venv', 'install', 'tools') {
    $yol = Join-Path $Hedef $d
    if (Test-Path $yol) {
      $k = Native-Calistir 'icacls' @($yol, '/inheritance:r', '/grant:r', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F', '*S-1-5-32-545:(OI)(CI)RX')
      if ($k -ne 0) { $aclSorun = $true }
    }
  }
  # Kok klasordeki dosyalar (ornegin SERVIS-DEFTERI.bat yonetici olarak calistirilir): .env ayri kisitli, data zaten kisitli
  foreach ($f in (Get-ChildItem -LiteralPath $Hedef -File -Force | Where-Object { $_.Name -ne '.env' })) {
    $k = Native-Calistir 'icacls' @($f.FullName, '/inheritance:r', '/grant:r', '*S-1-5-18:F', '*S-1-5-32-544:F', '*S-1-5-32-545:RX')
    if ($k -ne 0) { $aclSorun = $true }
  }
  if ($aclSorun) { Uyari 'Program klasorlerinin izinleri kisitlanamadi (icacls hata verdi). Uygulama yine calisir; bilgisayarda baska Windows kullanicilari varsa C:\ServisDefteri klasorunu elle salt okunur yap.' } else { Tamam 'Program klasorleri standart kullanicilar icin salt okunur yapildi.' }

  # ---- 4) Otomatik baslatma
  Adim '4/8 Bilgisayar acilinca otomatik baslatma ayarlaniyor'
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Hedef 'install\otomatik-baslat.ps1') -Kok $Hedef
  if ($LASTEXITCODE -ne 0) { throw 'Otomatik baslatma gorevi olusturulamadi.' }
  Tamam 'Sistem bilgisayar her acildiginda kendiliginden baslayacak, gece 02:00 yedek alinacak.'

  # ---- 5) Bilgisayari sunucu olarak ayarla (her satir ayri denenir; biri olmazsa digerleri devam eder)
  Adim '5/8 Bilgisayar sunucu olarak ayarlaniyor (uyku kapali, guncelleme gece, saat senkronu)'
  $ErrorActionPreference = 'Continue'
  function Ayar([string]$Ad, [scriptblock]$Is) { try { & $Is | Out-Null; if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw 'kod ' + $LASTEXITCODE }; Tamam $Ad } catch { Uyari ($Ad + ' ayarlanamadi (onemli degil, elle yapabilirsin): ' + $_.Exception.Message) }; $global:LASTEXITCODE = 0 }
  Ayar 'Uyku ve ekran/disk kapanmasi: bilgisayar hic uyumaz (ekran kapanabilir)' { foreach ($a in 'standby-timeout-ac','standby-timeout-dc','hibernate-timeout-ac','hibernate-timeout-dc','disk-timeout-ac','disk-timeout-dc') { & powercfg /change $a 0 | Out-Null } }
  Ayar 'Hazirda bekletme ve Hizli Baslatma kapali (acilista servis temiz baslar)' { & powercfg /hibernate off | Out-Null }
  Ayar 'Dizustu kapagi kapaninca bilgisayar acik kalir; USB gucu kesilmez (yazici icin)' {
    & powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0 | Out-Null
    & powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0 | Out-Null
    & powercfg /setacvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0 | Out-Null
    & powercfg /setdcvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0 | Out-Null
    & powercfg /setactive SCHEME_CURRENT | Out-Null }
  Ayar 'Windows Update en gec gece yeniden baslatsin (etkin saatler 07:00-01:00); acilista uygulama kendiliginden doner' {
    $u = 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings'; New-Item -Path $u -Force | Out-Null
    Set-ItemProperty -Path $u -Name 'ActiveHoursStart' -Value 7 -Type DWord; Set-ItemProperty -Path $u -Name 'ActiveHoursEnd' -Value 1 -Type DWord
    Set-ItemProperty -Path $u -Name 'SmartActiveHoursState' -Value 2 -Type DWord }
  Ayar 'Saat otomatik esitlenir (Windows Time hizmeti)' { Set-Service -Name w32time -StartupType Automatic; Start-Service -Name w32time -ErrorAction SilentlyContinue; & w32tm /resync 2>&1 | Out-Null; $global:LASTEXITCODE = 0 }
  Ayar 'Yazdirma Biriktiricisi (Print Spooler) otomatik baslar (etiket icin gerekli)' { Set-Service -Name Spooler -StartupType Automatic; Start-Service -Name Spooler -ErrorAction SilentlyContinue }
  $ErrorActionPreference = 'Stop'

  # ---- 6) Uygulama ayakta mi
  Adim '6/8 Uygulamanin acilmasi bekleniyor'
  $calisiyor = $false
  for ($i = 0; $i -lt 45; $i++) {
    try { $r = Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:' + $Port + '/saglik') -TimeoutSec 3; if ($r.StatusCode -eq 200) { $calisiyor = $true; break } } catch {}
    Start-Sleep -Seconds 1
  }
  if ($calisiyor) {
    Tamam ('Uygulama calisiyor: http://localhost:' + $Port)
    $tablo = & $vpy -c "import sqlite3; c=sqlite3.connect('data/servis.db'); print(c.execute('select count(*) from sqlite_master').fetchone()[0])" 2>&1
    if ($LASTEXITCODE -eq 0 -and [int]$tablo -gt 0) { Tamam ('Veritabani baglantisi dogrulandi (' + $tablo + ' tablo/indeks).') } else { Uyari 'Veritabani dogrulanamadi: data\servis.db' }
  } else { $script:Acilmadi = $true; Uyari 'Uygulama 45 saniyede acilmadi. data\sunucu.log dosyasina bak veya bilgisayari yeniden baslat.' }

  # ---- 6) Etiket yazicisi
  Adim '7/8 Etiket yazicisi araniyor'
  $env:PYTHONUTF8 = '1'
  $ErrorActionPreference = 'Continue'   # yazici betikleri stderr'e yazsa bile kurulum durmasin
  # Birden fazla yazici (or. kagit yazicisi) olabilir: etiket yazicisini KULLANICI secer; program yalnizca onu kullanir.
  $yazSecildi = $false
  $mevcutAd = ''; try { if (([IO.File]::ReadAllText((Join-Path $Hedef '.env'))) -match '(?m)^[ \t]*ETIKET_YAZICI_ADI[ \t]*=[ \t]*(\S.*)$') { $mevcutAd = $Matches[1].Trim() } } catch {}
  if (-not $mevcutAd) {
    $yz = @(); try { $yz = @(Get-Printer -ErrorAction Stop | Select-Object -ExpandProperty Name) } catch { try { $yz = @(Get-CimInstance Win32_Printer -ErrorAction Stop | Select-Object -ExpandProperty Name) } catch {} }
    $yz = @($yz | Where-Object { $_ -notmatch '(?i)^(Microsoft|OneNote|Fax|Root Print|Send To|Adobe PDF)' })
    if ($yz.Count -gt 0) {
      Write-Host '   Bilgisayardaki yazicilar:'
      $oner = 0
      for ($i = 0; $i -lt $yz.Count; $i++) { Write-Host ('     ' + ($i + 1) + ') ' + $yz[$i]); if (-not $oner -and $yz[$i] -match '(?i)xprinter|xp-|etiket|label|barkod|barcode') { $oner = $i + 1 } }
      $soru = '   Etiket (barkod) yazicisinin numarasi' + $(if ($oner) { " [Enter = $oner]" } else { ' [Enter = simdilik gec]' }) + ': '
      $c = (Read-Host $soru).Trim(); if (-not $c -and $oner) { $c = "$oner" }
      if ($c -match '^\d+$' -and [int]$c -ge 1 -and [int]$c -le $yz.Count) { Env-Yaz 'ETIKET_YAZICI_ADI' $yz[[int]$c - 1]; $yazSecildi = $true; Tamam ('Etiket yazicisi secildi: ' + $yz[[int]$c - 1]) }
      else { Uyari 'Etiket yazicisi SECILMEDI: secilmezse etiket CIKMAZ. Sonra: SERVIS-DEFTERI.bat > 8 (Yazici testi / yazici sec), listeden numarasini sec.' }
    } else { Uyari 'Windows''ta kurulu yazici gorunmuyor. Yazici surucusunu kurunca .env icine ETIKET_YAZICI_ADI=yazici adi yaz.' }
  } else { Tamam ('Etiket yazicisi (.env): ' + $mevcutAd) }
  $liste = (& $vpy (Join-Path $Hedef 'scripts\yazicilari_listele.py') 2>&1 | ForEach-Object { "$_" }) -join "`n"
  Write-Host $liste
  if ($liste -match 'gidecek') {
    Tamam 'Etiket yazicisi bulundu. Deneme etiketi basiliyor...'
    $deneme = (& $vpy (Join-Path $Hedef 'scripts\etiket_deneme.py') 2>&1 | ForEach-Object { "$_" }) -join "`n"
    Write-Host $deneme
    if ($LASTEXITCODE -ne 0) { Uyari 'Deneme etiketi basilamadi (kurulum bundan etkilenmez). Yaziciyi ac, USB kablosunu tak, sonra SERVIS-DEFTERI.bat > Yazici testi.'; $global:LASTEXITCODE = 0 }
  } else {
    Uyari 'Etiket yazicisi bulunamadi. XP-470B USB ile takili, acik ve surucusu kurulu mu? Sonra SERVIS-DEFTERI.bat > Yazici testi calistir. Adi farkliysa .env icine ETIKET_YAZICI_ADI=... yaz.'
  }

  # Yazici adi uygulama baslatildiktan SONRA .env'e yazildi: calisan uygulama yeni adi gorsun diye yeniden baslatilir
  if ($yazSecildi) { try { Stop-ScheduledTask -TaskName 'ServisDefteri' -ErrorAction SilentlyContinue; Start-Sleep -Seconds 3; Start-ScheduledTask -TaskName 'ServisDefteri' -ErrorAction SilentlyContinue } catch {} }
  $ErrorActionPreference = 'Stop'
  # ---- 7) Masaustu kisayolu + ilk sifre
  Adim '8/8 Masaustu kisayolu olusturuluyor'
  try {
    $masa = [Environment]::GetFolderPath('CommonDesktopDirectory')
    $ikon = Join-Path $Hedef 'app\static\favicon.ico'
    $port = 5000; try { if (([IO.File]::ReadAllText((Join-Path $Hedef '.env'))) -match '(?m)^\s*(?:DINLE_PORT|PORT)\s*=\s*(\d{1,5})\s*$') { $port = [int]$Matches[1] } } catch {}
    Remove-Item (Join-Path $masa 'Servis Defteri.url') -Force -ErrorAction SilentlyContinue   # eski surumden kalan
    $ws = New-Object -ComObject WScript.Shell
    $pn = $ws.CreateShortcut((Join-Path $masa 'Servis Defteri.lnk'))
    $pn.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $pn.Arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + (Join-Path $Hedef 'install\panel-ac.ps1') + '" -Port ' + $port
    $pn.WorkingDirectory = $Hedef; $pn.IconLocation = $ikon + ',0'; $pn.WindowStyle = 7; $pn.Description = 'Servis Defteri panelini acar'; $pn.Save()
    $lnk = $ws.CreateShortcut((Join-Path $masa 'Servis Defteri - Yeniden Baslat.lnk'))
    $lnk.TargetPath = Join-Path $Hedef 'SERVIS-DEFTERI.bat'; $lnk.Arguments = 'yeniden'; $lnk.WorkingDirectory = $Hedef; $lnk.IconLocation = $ikon + ',0'; $lnk.Description = 'Servis Defteri sistemini yeniden baslatir'; $lnk.Save()
    Tamam 'Masaustune "Servis Defteri" ve "Servis Defteri - Yeniden Baslat" kisayollari konuldu.'
  } catch { Uyari ('Kisayol olusturulamadi (onemli degil): tarayicida http://localhost:' + $Port + '/login adresini ac.') }

  Write-Host ''
  Write-Host '=============================================' -ForegroundColor Green
  if ($script:Acilmadi) { Write-Host '   KURULUM BITTI AMA UYGULAMA ACILMADI (yukaridaki uyariya bak)' -ForegroundColor Red } else { Write-Host '   KURULUM TAMAMLANDI' -ForegroundColor Green }
  Write-Host '=============================================' -ForegroundColor Green
  Write-Host (' Panel : http://localhost:' + $Port + '/login   (masaustundeki "Servis Defteri" kisayolu)')
  Write-Host (' Site  : http://localhost:' + $Port)
  if ($yedekYuklendi) { Write-Host ' Eski yedek yuklendi: musteri ve is emri kayitlarin geri geldi (sifre yedekle gelmez, yukarida belirledigin sifreyi kullan).' -ForegroundColor Green }
  Write-Host ' Domain baglamak icin (alanadiniz.com): C:\ServisDefteri\docs\DOMAIN-BAGLAMA.txt dosyasini oku; Cloudflare tunelini kurunca SERVIS-DEFTERI.bat > 13 (Alan adi bagla).'
  try { Stop-Transcript | Out-Null } catch {}      # asagida gosterilen ilk sifre kurulum kaydina (log) yazilmasin
  Write-Host ''
  Write-Host ' Bilgisayari kapatip acinca sistem kendiliginden baslar; baska bir sey yapmana gerek yok.'
  Write-Host ' Kurulum kaydi: C:\ServisDefteri\data\kurulum.log'
  Write-Host ' Sistemi yeniden baslatmak gerekirse: masaustundeki "Servis Defteri - Yeniden Baslat" kisayolu.'
  Write-Host ' Not: bilgisayarin uykuya gecmemesi icin Ayarlar > Sistem > Guc > Uyku: "Hicbir zaman" sec.'
  # Gizli bilgiler EN SONDA ve yalnizca ekrana yazilir (kurulum kaydina girmez).
  $sf = Join-Path $Hedef 'data\ILK_SIFRE.txt'
  Write-Host ''
  Write-Host '=============== BU BILGILERI SIMDI KAYDET ===============' -ForegroundColor Yellow
  if ($sifreBelirlendi) { Write-Host ' Panel giris sifresi: kurulumda belirledigin sifre.' -ForegroundColor Yellow }
  elseif (Test-Path $sf) {
    Write-Host ' Panel giris sifresi (girince degistir: SERVIS-DEFTERI.bat > Sifre degistir):' -ForegroundColor Yellow
    Get-Content $sf | Select-Object -First 1 | ForEach-Object { Write-Host ('   ' + $_) -ForegroundColor Yellow }
  }
  if ($apiYeni) {
    Write-Host ' Dis sistem API anahtari (yalnizca entegrasyonu kuracak firmaya ver):' -ForegroundColor Yellow
    Write-Host ('   ' + $apiAnahtar) -ForegroundColor Yellow
    Write-Host '   (C:\ServisDefteri\data\ENTEGRASYON-ANAHTARI.txt dosyasinda da durur)' -ForegroundColor Yellow
  } elseif (Test-Path (Join-Path $Hedef 'data\ENTEGRASYON-ANAHTARI.txt')) {
    Write-Host ' Dis sistem API anahtari daha once uretilmisti: C:\ServisDefteri\data\ENTEGRASYON-ANAHTARI.txt' -ForegroundColor Yellow
  }
  Write-Host '=========================================================' -ForegroundColor Yellow
  try { Stop-Transcript | Out-Null } catch {}
  if ($script:Acilmadi) { exit 2 }
  exit 0
}
catch {
  $hataKaydi = $_
  Write-Host ''
  Write-Host ('HATA: ' + $hataKaydi.Exception.Message) -ForegroundColor Red
  Write-Host ('Hatanin oldugu adim: ' + $script:SonAdim) -ForegroundColor Red
  try { Stop-Transcript | Out-Null } catch {}
  $rk = Join-Path $Hedef 'data'
  $null = Hata-Raporu -Hata $hataKaydi -Adim $script:SonAdim -LogYol (Join-Path $Hedef 'data\kurulum.log') -RaporKlasor $rk -Baslik 'Servis Defteri (Windows) kurulum hatasi' -Kaynak $Kaynak
  exit 1
}
