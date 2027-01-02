@echo off
rem Servis Defteri - TEK GIRIS NOKTASI. Cift tikla: numarali menu acilir (yonetici izni sorarsa "Evet" de).
rem Menusuz kullanim: SERVIS-DEFTERI.bat kur ^| baslat ^| durdur ^| yeniden ^| yedek ^| geri-yukle ^| sifre ^| api-test ^| yazici-test ^| rapor ^| drive ^| domain ^| konum ^| guncelle ^| arac-kontrol ^| ozellestir ^| kaldir
rem CMD TUZAGI: parantezli bloklarin icinde echo metninde kapanis parantezi yazma; blok erken kapanir, betik hata verip pencere kapanir.
rem Bu dosyada parantezli blok KULLANILMAZ (goto/etiket ile yazildi); degisirken tests/test_sozlesme.py bunu denetler.
setlocal EnableExtensions
chcp 65001 >nul
set PYTHONUTF8=1
set "PAKET=%~dp0"
if "%PAKET:~-1%"=="\" set "PAKET=%PAKET:~0,-1%"

rem --- Yonetici izni (gorev zamanlayici, yedek, kurulum icin gerekli); komut satiri argumanlari korunur ---
fltmc >nul 2>&1
if not errorlevel 1 goto :yonetici_var
if "%~1"=="elev" goto :yonetici_yok
echo Yonetici izni isteniyor...
set "BU_DOSYA=%~f0"
set "BU_ARG=elev %*"
powershell -NoProfile -Command "try { Start-Process -FilePath $env:BU_DOSYA -ArgumentList $env:BU_ARG -Verb RunAs -ErrorAction Stop } catch { Write-Host 'Yonetici izni verilmedi ya da pencere acilamadi.'; exit 1 }"
if errorlevel 1 pause
exit /b

:yonetici_yok
echo Yonetici izni alinamadi. Dosyaya sag tikla - "Yonetici olarak calistir".
pause
exit /b 1

:yonetici_var
if "%~1"=="elev" shift
set "KOMUT=%~1"
set "ILK=1"
set "BOS=0"

:dongu
rem Kurulu klasor (C:\ServisDefteri) varsa onu kullan, yoksa bu paket klasorunu (her turda yeniden bakilir)
set "KOK=%PAKET%"
if exist "C:\ServisDefteri\venv\Scripts\python.exe" set "KOK=C:\ServisDefteri"
set "PY=%KOK%\venv\Scripts\python.exe"
if not "%KOMUT%"=="" goto :komut_calistir

:menu_goster
if "%ILK%"=="1" cls
set "ILK=0"
echo.
echo   ===== SERVIS DEFTERI =====
if exist "%PY%" echo   Kurulu: %KOK%
if not exist "%PY%" echo   UYARI: kurulum yapilmamis. Once 11 ile kur.
echo.
echo    1^) Baslat              2^) Durdur            3^) Yeniden baslat
echo    4^) Yedek al
echo    5^) Yedekten geri yukle
echo    6^) Sifre degistir
echo    7^) API testi
echo    8^) Yazici testi / yazici sec
echo    9^) Hata raporu olustur
echo   10^) Google Drive yedegi kur  ^(istege bagli^)
echo   11^) Kur / guncelle
echo   12^) Kaldir
echo   13^) Alan adi ^(domain^) bagla
echo   14^) Konum: Google Haritalar linki
echo   15^) Guncelleme: surekli guncel kalsin ac/kapat, simdi kur, geri al
echo   16^) Arac kayitlari denetimi ^(salt okunur; karisma izi arar^)
echo   17^) Ozellestir: isletme adi, telefon, adres, saatler, harita, hizmet kartlari...
echo    0^) Cikis
echo.
set "SEC="
set /p "SEC=  Secim: "
if defined SEC set "SEC=%SEC:"=%"
if "%SEC%"=="0" exit /b 0
if /i "%SEC%"=="q" exit /b 0
if "%SEC%"=="" goto :bos_secim
set "BOS=0"
set "KOMUT="
if "%SEC%"=="1" set "KOMUT=baslat"
if "%SEC%"=="2" set "KOMUT=durdur"
if "%SEC%"=="3" set "KOMUT=yeniden"
if "%SEC%"=="4" set "KOMUT=yedek"
if "%SEC%"=="5" set "KOMUT=geri-yukle"
if "%SEC%"=="6" set "KOMUT=sifre"
if "%SEC%"=="7" set "KOMUT=api-test"
if "%SEC%"=="8" set "KOMUT=yazici-test"
if "%SEC%"=="9" set "KOMUT=rapor"
if "%SEC%"=="10" set "KOMUT=drive"
if "%SEC%"=="11" set "KOMUT=kur"
if "%SEC%"=="12" set "KOMUT=kaldir"
if "%SEC%"=="13" set "KOMUT=domain"
if "%SEC%"=="14" set "KOMUT=konum"
if "%SEC%"=="15" set "KOMUT=guncelle"
if "%SEC%"=="16" set "KOMUT=arac-kontrol"
if "%SEC%"=="17" set "KOMUT=ozellestir"
if not "%KOMUT%"=="" goto :komut_calistir
echo Gecersiz secim. Cikmak icin 0 yaz.
goto :dongu

:bos_secim
set /a BOS+=1
if %BOS% GEQ 3 exit /b 0
goto :dongu

:komut_calistir
echo.
echo ---- %KOMUT% ----
call :kayit basla %KOMUT%
call :calistir
set "KOD=%errorlevel%"
call :kayit bitti %KOMUT% %KOD%
echo.
echo [Islem bitti. Cikis kodu: %KOD%]
if /i "%KOMUT%"=="kaldir" goto :kaldir_sonu
pause
set "KOMUT="
goto :dongu

:kaldir_sonu
pause
exit /b %KOD%

:kayit
rem Her adim data\menu.log dosyasina yazilir: pencere beklenmedik kapanirsa nerede kaldigi gorulur.
if exist "%KOK%\data" >>"%KOK%\data\menu.log" echo %date% %time% %1 %2 %3
exit /b 0

:calistir
if "%KOMUT%"=="kur" goto :kur
if "%KOMUT%"=="kaldir" goto :kaldir
if "%KOMUT%"=="drive" goto :drive
if "%KOMUT%"=="rapor" goto :rapor
if not exist "%PY%" goto :kurulu_degil
cd /d "%KOK%"
if "%KOMUT%"=="baslat" goto :baslat
if "%KOMUT%"=="durdur" goto :durdur
if "%KOMUT%"=="yeniden" goto :yeniden
if "%KOMUT%"=="yedek" goto :yedek
if "%KOMUT%"=="geri-yukle" goto :geriyukle
if "%KOMUT%"=="sifre" goto :sifre
if "%KOMUT%"=="api-test" goto :apitest
if "%KOMUT%"=="yazici-test" goto :yazicitest
if "%KOMUT%"=="domain" goto :domain
if "%KOMUT%"=="konum" goto :konum
if "%KOMUT%"=="guncelle" goto :guncelle
if "%KOMUT%"=="arac-kontrol" goto :arackontrol
if "%KOMUT%"=="ozellestir" goto :ozellestir
echo Bilinmeyen komut: %KOMUT%
exit /b 1

:kurulu_degil
echo Program kurulu degil. Once menuden Kur / guncelle ^(11^) sec.
exit /b 1

:yeniden_baslat
call :gorev_durdur
if errorlevel 1 (
  echo UYARI: Uygulama durdurulamadi; yeni ayarin gecerli olmasi icin uygulamayi elle yeniden baslat.
  exit /b 1
)
schtasks /run /tn "ServisDefteri" >nul 2>&1
if errorlevel 1 (
  echo UYARI: Uygulama gorevi baslatilamadi. Bilgisayari yeniden baslat ya da menuden uygulamayi baslat.
  exit /b 1
)
exit /b 0

:baslat
call :port_oku
schtasks /query /tn "ServisDefteri" >nul 2>&1
if errorlevel 1 goto :baslat_pencere
schtasks /run /tn "ServisDefteri" >nul 2>&1
if errorlevel 1 (
  echo HATA: Uygulama gorevi baslatilamadi. Bilgisayari yeniden baslat ya da Gorev Zamanlayici'dan "ServisDefteri" gorevini elle calistir.
  exit /b 1
)
echo Uygulama baslatildi. Birkac saniye sonra tarayicidan ac:  http://localhost:%PORT%
exit /b 0
:baslat_pencere
echo Otomatik baslatma gorevi kurulu degil: uygulama bu pencerede calisir. Pencereyi KAPATMA; durdurmak icin Ctrl+C.
echo Tarayicidan ac:  http://localhost:%PORT%
"%PY%" scripts\calistir.py
exit /b 0

:gorev_durdur
rem Gorevi durdurur ve gercekten durdugunu dogrular (en cok 20 sn). Gorev yoksa 0 doner. Durmadiysa 1.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t=Get-ScheduledTask -TaskName 'ServisDefteri' -ErrorAction SilentlyContinue; if(-not $t){exit 0}; Stop-ScheduledTask -TaskName 'ServisDefteri' -ErrorAction Stop; for($i=0;$i -lt 20;$i++){ if((Get-ScheduledTask -TaskName 'ServisDefteri').State -ne 'Running'){exit 0}; Start-Sleep -Seconds 1 }; exit 1" >nul 2>&1
exit /b %errorlevel%

:durdur
call :gorev_durdur
if errorlevel 1 (
  echo HATA: Uygulama durdurulamadi. Gorev Zamanlayici'da "ServisDefteri" gorevini elle sonlandir.
  exit /b 1
)
echo Uygulama durduruldu.
exit /b 0

:yeniden
call :gorev_durdur
if errorlevel 1 (
  echo HATA: Uygulama durdurulamadi, yeniden baslatma iptal edildi.
  exit /b 1
)
schtasks /run /tn "ServisDefteri" >nul 2>&1
if errorlevel 1 (
  echo HATA: Uygulama gorevi baslatilamadi. Bilgisayari yeniden baslat ya da menuden uygulamayi baslat.
  exit /b 1
)
echo Uygulama yeniden baslatildi. Birkac saniye sonra tarayicidan acabilirsin.
exit /b 0

:yedek
"%PY%" scripts\yedek.py
exit /b %errorlevel%

:geriyukle
echo Uygulama durduruluyor...
call :gorev_durdur
if errorlevel 1 (
  echo HATA: Uygulama durdurulamadi. Geri yukleme IPTAL edildi; hicbir sey degistirilmedi.
  exit /b 1
)
"%PY%" scripts\geri_yukle.py
set "SONUC=%errorlevel%"
echo.
echo Uygulama yeniden baslatiliyor...
schtasks /run /tn "ServisDefteri" >nul 2>&1
if errorlevel 1 echo UYARI: Uygulama gorevi baslatilamadi. Bilgisayari yeniden baslat ya da menuden uygulamayi baslat.
if not "%SONUC%"=="0" echo GERI YUKLEME TAMAMLANMADI veya iptal edildi. Mevcut kayitlar yerinde. Uygulama yeniden baslatildi.
if "%SONUC%"=="0" echo Bitti. Birkac saniye sonra tarayicidan acabilirsin.
exit /b %SONUC%

:sifre
"%PY%" scripts\sifre_degistir.py
set "SONUC=%errorlevel%"
echo.
if not "%SONUC%"=="0" goto :sifre_degismedi
schtasks /query /tn "ServisDefteri" >nul 2>&1
if errorlevel 1 goto :sifre_gorevsiz
echo Sifre degisti. Yeni sifre simdi gecerli: uygulama yeniden baslatiliyor...
call :yeniden_baslat
exit /b 0
:sifre_gorevsiz
echo Sifre degisti. Uygulama gorev olarak kurulu degil: calisiyorsa kapatip menuden Baslat ile yeniden ac.
exit /b 0
:sifre_degismedi
echo Sifre DEGISMEDI. Eski sifre gecerli.
exit /b %SONUC%

:guncelle
"%PY%" scripts\guncelle.py --durum
echo.
set "GSEC="
set /p "GSEC=  [A]c: surekli guncel kalsin  [H]ayir: kapat  [K]ur (simdi)  [B]ak  [G]eri al  [Enter]=Cik: "
if defined GSEC set "GSEC=%GSEC:"=%"
if /i "%GSEC%"=="a" "%PY%" scripts\guncelle.py --ac
if /i "%GSEC%"=="h" "%PY%" scripts\guncelle.py --kapat
if /i "%GSEC%"=="k" "%PY%" scripts\guncelle.py --uygula
if /i "%GSEC%"=="b" "%PY%" scripts\guncelle.py
if /i "%GSEC%"=="g" "%PY%" scripts\guncelle.py --geri-al
exit /b 0

:arackontrol
"%PY%" scripts\arac_kontrol.py
exit /b 0

:apitest
echo === 1. YEREL deneme: demo kayitlar eklenir, API denenir ===
"%PY%" scripts\entegrasyon_deneme.py
echo.
findstr /b /i /c:"PUBLIC_BASE_URL=http" "%KOK%\.env" >nul 2>&1
if errorlevel 1 goto :apitest_domainsiz
echo === 2. INTERNET uzerinden deneme: .env icindeki PUBLIC_BASE_URL kullanilir ===
"%PY%" scripts\entegrasyon_deneme.py --internet --hafif
goto :apitest_sil
:apitest_domainsiz
echo === 2. INTERNET denemesi atlandi: domain henuz baglanmamis. Bu normal; domain baglayinca menu 13 sonrasi tekrar dene. ===
:apitest_sil
echo.
set "SIL="
set /p "SIL=Demo kayitlar silinsin mi E veya H: "
if defined SIL set "SIL=%SIL:"=%"
if /i "%SIL%"=="E" "%PY%" scripts\entegrasyon_deneme.py --temizle
exit /b 0

:yazicitest
"%PY%" scripts\yazicilari_listele.py --sec
set "SONUC=%errorlevel%"
if not "%SONUC%"=="10" goto :yazici_etiket
echo Yazici secimi kaydedildi. Uygulama yeniden baslatiliyor...
call :yeniden_baslat
:yazici_etiket
echo.
echo Yazicidan ornek bir etiket cikarilacak...
"%PY%" scripts\etiket_deneme.py
exit /b %errorlevel%

:domain
"%PY%" scripts\domain_bagla.py
set "SONUC=%errorlevel%"
if not "%SONUC%"=="0" exit /b %SONUC%
echo Uygulama yeniden baslatiliyor...
call :yeniden_baslat
exit /b 0

:ozellestir
"%PY%" scripts\ozellestir.py
set "SONUC=%errorlevel%"
if "%SONUC%"=="3" exit /b 0
if not "%SONUC%"=="0" exit /b %SONUC%
echo Uygulama yeniden baslatiliyor...
call :yeniden_baslat
exit /b 0

:konum
"%PY%" scripts\konum_coz.py
set "SONUC=%errorlevel%"
if "%SONUC%"=="3" exit /b 0
if not "%SONUC%"=="0" exit /b %SONUC%
echo Uygulama yeniden baslatiliyor...
call :yeniden_baslat
exit /b 0

:rapor
powershell -NoProfile -ExecutionPolicy Bypass -File "%PAKET%\install\rapor.ps1" -Kok "%KOK%"
exit /b 0

:drive
if not exist "%PAKET%\install\drive-yedek-kur.ps1" goto :drive_yok
copy /y "%PAKET%\install\drive-yedek-kur.ps1" "%TEMP%\drive-yedek-kur.ps1" >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%TEMP%\drive-yedek-kur.ps1"
exit /b 0
:drive_yok
echo install\drive-yedek-kur.ps1 bulunamadi.
exit /b 1

:kur
rem Zip'in icinden calistirildiysa (gecici klasor) kurulum yarida kalir: once uyar.
echo "%PAKET%" | findstr /i /c:"\AppData\Local\Temp" >nul
if not errorlevel 1 goto :kur_zip
if not exist "%PAKET%\install\kur.ps1" goto :kur_yok
powershell -NoProfile -ExecutionPolicy Bypass -File "%PAKET%\install\kur.ps1"
set "SONUC=%errorlevel%"
echo.
if "%SONUC%"=="0" exit /b 0
echo ==============================================
echo   KURULUM TAMAMLANAMADI  ^(kod %SONUC%^)
echo ==============================================
echo Hata raporu masaustunde: SERVIS-DEFTERI-KURULUM-HATASI.txt
echo ^(ayrica C:\ServisDefteri\data\kurulum-hata.txt^). Cozum bulamazsan bu dosyayi gonder.
echo Rapor yoksa ekranda gorunen kirmizi hata mesajini fotografla gonder.
exit /b %SONUC%
:kur_zip
echo.
echo UYARI: Bu dosya zip'in icinden calistiriliyor gibi gorunuyor.
echo Once zip dosyasina sag tikla - "Tumunu ayikla" de, cikan KLASORUN icinden tekrar calistir.
exit /b 1
:kur_yok
echo HATA: install\kur.ps1 bulunamadi. Zip eksik ayiklanmis olabilir; "Tumunu ayikla" ile yeniden cikar.
exit /b 1

:kaldir
if not exist "%PAKET%\install\kaldir.ps1" goto :kaldir_yok
rem Betik, silinecek klasorun DISINDA (TEMP) calisir: kendi bulundugu klasoru silerken takilmasin.
copy /y "%PAKET%\install\kaldir.ps1" "%TEMP%\servis-defteri-kaldir.ps1" >nul
cd /d "%TEMP%"
powershell -NoProfile -ExecutionPolicy Bypass -File "%TEMP%\servis-defteri-kaldir.ps1"
exit /b %errorlevel%
:kaldir_yok
echo install\kaldir.ps1 bulunamadi.
exit /b 1

:port_oku
rem .env'deki DINLE_PORT (kurulum 5000 doluysa baska port secer); yoksa 5000
set "PORT=5000"
if not exist "%KOK%\.env" exit /b 0
set "PORT_DINLE="
for /f "usebackq tokens=2 delims==" %%p in (`findstr /b /c:"DINLE_PORT=" "%KOK%\.env"`) do set "PORT=%%p" & set "PORT_DINLE=1"
if not defined PORT_DINLE for /f "usebackq tokens=2 delims==" %%p in (`findstr /b /c:"PORT=" "%KOK%\.env"`) do set "PORT=%%p"
set "PORT=%PORT: =%"
exit /b 0
