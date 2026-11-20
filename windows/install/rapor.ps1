# SERVIS-DEFTERI.bat (menu > Hata raporu) cagirir: sorun aninda TEK dosyada bilgisayar bilgisi + uygulama kaydinin sonu uretir.
param([string]$Kok = 'C:\ServisDefteri')
. (Join-Path $PSScriptRoot 'hata-raporu.ps1')
$log = Join-Path $Kok 'data\uygulama.log'
$null = Hata-Raporu -Hata 'Elle istenen durum raporu (menu: Hata raporu)' -Adim 'Durum raporu' -LogYol $log -RaporKlasor (Join-Path $Kok 'data') -Baslik 'Servis Defteri (Windows) durum raporu' -Kaynak $Kok
