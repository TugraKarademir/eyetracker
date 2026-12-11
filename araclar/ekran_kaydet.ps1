# DersNabzı: bu bilgisayara takılı monitörlerin modelini ve fiziksel boyunu (EDID) sunucuya bildirir (10.12.2026).
# Öğrenci hiçbir şey ölçmez; bakış testi ekran boyunu bu kayıttan (bilgisayarın IP adresiyle) alır.
# Yönetici yetkisi gerekmez. Bir kez çalıştırmak yeter; monitör değişirse yeniden çalıştırın
# ya da Görev Zamanlayıcı ile oturum açılışına ekleyin (KOMUTLAR.md).
#
# Kullanım:  powershell -ExecutionPolicy Bypass -File ekran_kaydet.ps1 -Sunucu http://161.9.188.177:8030
param([string]$Sunucu = "http://161.9.188.177:8030", [switch]$Goster)

$ErrorActionPreference = "Stop"
# Şu an takılı monitörler (kayıt defteri eski monitörleri de tutar)
$takili = @(Get-PnpDevice -Class Monitor -PresentOnly -ErrorAction SilentlyContinue | ForEach-Object { $_.InstanceId.ToUpper() })

$monitorler = @()
foreach ($m in Get-ChildItem "HKLM:\SYSTEM\CurrentControlSet\Enum\DISPLAY" -ErrorAction SilentlyContinue) {
  foreach ($o in Get-ChildItem $m.PSPath) {
    $kimlik = ("DISPLAY\" + $m.PSChildName + "\" + $o.PSChildName).ToUpper()
    if ($takili.Count -and ($takili -notcontains $kimlik)) { continue }
    try { $e = (Get-ItemProperty (Join-Path $o.PSPath "Device Parameters") -Name EDID -ErrorAction Stop).EDID } catch { continue }
    if ($e.Length -lt 128) { continue }
    $ad = $null
    foreach ($b in 54, 72, 90, 108) {
      if ($e[$b] -eq 0 -and $e[$b + 1] -eq 0 -and $e[$b + 3] -eq 0xFC) {
        $ad = (-join ($e[($b + 5)..($b + 17)] | ForEach-Object { [char]$_ })).Trim()
      }
    }
    # ilk ayrıntılı zamanlama tanımlayıcısı (bayt 54): doğal çözünürlük ve görüntü boyu mm
    $pxW = $e[56] + (($e[58] -shr 4) * 256); $pxH = $e[59] + (($e[61] -shr 4) * 256)
    $mmW = $e[66] + (($e[68] -shr 4) * 256); $mmH = $e[67] + (($e[68] -band 0x0F) * 256)
    if ($mmW -lt 50 -or $mmH -lt 30) { $mmW = 10 * $e[21]; $mmH = 10 * $e[22] }   # yedek: temel blokta cm
    if ($mmW -lt 50 -or $mmH -lt 30) { continue }
    if (-not $ad) { $ad = $m.PSChildName }   # ad tanımlayıcısı yoksa üretici+ürün kodu (ör. GSM57A3)
    $monitorler += [ordered]@{ ad = $ad; mm = @($mmW, $mmH); px = @($pxW, $pxH); kod = $m.PSChildName }
  }
}

foreach ($x in $monitorler) {
  $inc = [math]::Round([math]::Sqrt($x.mm[0] * $x.mm[0] + $x.mm[1] * $x.mm[1]) / 25.4, 1)
  Write-Host ("{0}: {1} x {2} mm (~{3} inç), {4}x{5} piksel" -f $x.ad, $x.mm[0], $x.mm[1], $inc, $x.px[0], $x.px[1])
}
if (-not $monitorler.Count) { Write-Host "Monitör bilgisi okunamadı."; exit 1 }
if ($Goster) { exit 0 }

$govde = @{ bilgisayar = $env:COMPUTERNAME; monitorler = $monitorler } | ConvertTo-Json -Depth 4
$yanit = Invoke-RestMethod -Uri ($Sunucu.TrimEnd("/") + "/api/ekran-kayit") -Method Post -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($govde)) -TimeoutSec 10
Write-Host ("Sunucuya kaydedildi: {0} monitör" -f $yanit.kaydedilen)
