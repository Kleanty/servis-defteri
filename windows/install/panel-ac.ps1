# Masaustundeki "Servis Defteri" kisayolu bunu calistirir: servis calisiyorsa paneli tarayicida acar,
# calismiyorsa baslatmayi dener ve en fazla 30 sn bekler; olmazsa ne yapilacagini soyler.
param([int]$Port = 5000)
$ErrorActionPreference = 'SilentlyContinue'
function Acik { try { $c = New-Object Net.Sockets.TcpClient; $r = $c.BeginConnect('127.0.0.1', $Port, $null, $null); $ok = $r.AsyncWaitHandle.WaitOne(800) -and $c.Connected; $c.Close(); return $ok } catch { return $false } }
if (-not (Acik)) {
  & schtasks.exe /run /tn 'ServisDefteri' 2>&1 | Out-Null
  for ($i = 0; $i -lt 30 -and -not (Acik); $i++) { Start-Sleep -Seconds 1 }
}
if (Acik) { Start-Process ('http://localhost:{0}/login' -f $Port); exit 0 }
Add-Type -AssemblyName System.Windows.Forms
[void][System.Windows.Forms.MessageBox]::Show("Servis Defteri su an calismiyor.`n`nMasaustundeki 'Servis Defteri - Yeniden Baslat' kisayolunu calistir (Evet de), 10 saniye bekle, tekrar dene.`nOlmazsa SERVIS-DEFTERI.bat > Hata raporu olustur.", 'Servis Defteri')
exit 1
