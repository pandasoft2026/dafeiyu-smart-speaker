# Scan LAN for hosts with TCP 5555 (ADB over network) open.
# Pure ASCII. Uses Write-Host for UI so function return values stay clean.

$ErrorActionPreference = 'SilentlyContinue'

$myIPs = @()
Write-Host "===== Local IPv4 interfaces ====="
Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } |
  ForEach-Object {
    $myIPs += [pscustomobject]@{ IP = $_.IPAddress; Prefix = $_.PrefixLength }
    Write-Host ("  " + $_.IPAddress + "/" + $_.PrefixLength)
  }

if ($myIPs.Count -eq 0) { Write-Host "no usable IPv4 interface"; exit }

$script:AllHits = @()

function Scan-Port {
    param([string]$NetBase, [int]$Port = 5555, [int]$TimeoutMs = 400)
    Write-Host ""
    Write-Host ("===== Scanning " + $NetBase + ".0/24 port " + $Port + " =====")

    $tasks = @()
    foreach ($h in 1..254) {
        $target = $NetBase + '.' + $h
        $c = New-Object System.Net.Sockets.TcpClient
        $t = $c.ConnectAsync($target, $Port)
        $tasks += [pscustomobject]@{ IP = $target; Client = $c; Task = $t }
    }

    $found = 0
    foreach ($t in $tasks) {
        $ok = $false
        try { $ok = $t.Task.Wait($TimeoutMs) } catch { $ok = $false }
        if ($ok) {
            Write-Host ("  [OPEN] " + $t.IP + ":" + $Port)
            $script:AllHits += $t.IP
            $found++
        }
        try { $t.Client.Close(); $t.Client.Dispose() } catch { }
    }
    if ($found -eq 0) { Write-Host "  none" }
}

foreach ($m in $myIPs) {
    $p = $m.IP.Split('.')
    Scan-Port -NetBase ($p[0] + '.' + $p[1] + '.' + $p[2]) -Port 5555
}

Write-Host ""
Write-Host "===== Summary ====="
$uniq = @($script:AllHits | Sort-Object -Unique)
if ($uniq.Count -eq 0) {
    Write-Host "NO host with port 5555 open on the LAN."
} else {
    Write-Host ("Candidates: " + ($uniq -join ', '))
    $adb = 'D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe'
    foreach ($h in $uniq) {
        Write-Host ""
        Write-Host ("--- adb connect " + $h + ":5555 ---")
        & $adb connect ($h + ':5555') 2>&1 | ForEach-Object { Write-Host ("    " + $_) }
    }
    Write-Host ""
    Write-Host "===== adb devices ====="
    & $adb devices -l 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
}
