# Connect to the speaker over WiFi ADB and run first-boot diagnostics.
# Usage: powershell -ExecutionPolicy Bypass -File connect_speaker.ps1 192.168.43.10
# Pure ASCII to avoid PS 5.1 codepage parsing issues.

param([Parameter(Mandatory=$true)][string]$IP)

$ErrorActionPreference = 'SilentlyContinue'
$adb = 'D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe'
$log = 'D:\workbuddy\2026-11-19-10-59-25\tools\speaker_diag.txt'
$target = $IP + ':5555'

function W($s) { Write-Host $s; $s | Out-File $log -Append -Encoding utf8 }

"===== Speaker connect + diag  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') =====" | Out-File $log -Encoding utf8

Write-Host ("Target: " + $target)
Write-Host ""

# 0. Local network sanity check
$localIPs = @(Get-NetIPAddress -AddressFamily IPv4 |
              Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } |
              Select-Object -ExpandProperty IPAddress)
W ("Local IPs: " + ($localIPs -join ', '))
$ipParts = $IP.Split('.')
$sameSubnet = $false
foreach ($l in $localIPs) {
    if ($l.StartsWith($ipParts[0] + '.' + $ipParts[1] + '.' + $ipParts[2] + '.')) { $sameSubnet = $true }
}
if (-not $sameSubnet) {
    W "WARNING: speaker IP is NOT in the same subnet as this PC."
    W "WiFi ADB will not work until the PC joins the speaker's network."
}

# 1. Ping
Write-Host "===== 1. Ping ====="
$ping = New-Object System.Net.NetworkInformation.Ping
$pr = $ping.Send($IP, 1500)
if ($pr.Status -eq 'Success') {
    W ("  OK  " + $IP + "  RTT=" + $pr.RoundtripTime + "ms")
} else {
    W ("  FAIL  " + $pr.Status)
    W "  -> IP wrong, speaker asleep, or AP isolation is on. Stop."
    exit 1
}

# 2. Port 5555
Write-Host "===== 2. TCP 5555 ====="
$c = New-Object System.Net.Sockets.TcpClient
$t = $c.ConnectAsync($IP, 5555)
$portOpen = $false
try { $portOpen = $t.Wait(1500) } catch { }
W ("  5555 " + $(if ($portOpen) { 'OPEN' } else { 'CLOSED' }))
try { $c.Close(); $c.Dispose() } catch { }
if (-not $portOpen) {
    W "  -> ADB over network is OFF on the speaker."
    W "  -> Need to enable it on-device (developer option 'Network debugging' or a terminal app)."
    exit 2
}

# 3. adb connect
Write-Host "===== 3. adb connect ====="
& $adb kill-server 2>&1 | Out-Null
& $adb start-server 2>&1 | Out-Null
$cr = & $adb connect $target 2>&1
$cr | ForEach-Object { W ("  " + $_) }
Start-Sleep -Seconds 1
$devs = & $adb devices 2>&1 | Select-Object -Skip 1 | Where-Object { $_.Trim() -ne '' }
if (-not $devs) {
    W "  -> adb connect failed. Stop."
    exit 3
}
$devs | ForEach-Object { W ("  DEVICE " + $_.Trim()) }

# 4. Wait for authorization
Write-Host "===== 4. Authorizing ====="
$state = (& $adb -s $target get-state 2>&1).Trim()
if ($state -ne 'device') {
    W ("  state=" + $state)
    W "  -> On the speaker screen, tick 'Always allow' and confirm the RSA prompt."
    exit 4
}
W "  state=device  (authorized)"

# 5. Diagnostics
Write-Host "===== 5. Diagnostics ====="
$cmds = @(
    @('model',            'shell getprop ro.product.model'),
    @('brand',            'shell getprop ro.product.brand'),
    @('android version',  'shell getprop ro.build.version.release'),
    @('sdk',              'shell getprop ro.build.version.sdk'),
    @('abistlist',        'shell getprop ro.product.cpu.abilist'),
    @('uptime',           'shell cat /proc/uptime'),
    @('boot reason',      'shell getprop sys.boot.reason'),
    @('last boot reason', 'shell getprop persist.sys.boot.reason'),
    @('bootloader reason','shell getprop ro.boot.bootreason'),
    @('wdt nodes',        'shell ls -l /dev/watchdog*'),
    @('wdt interrupts',   'shell cat /proc/interrupts'),
    @('pstore',           'shell ls -l /sys/fs/pstore/'),
    @('temperature',      'shell cat /sys/class/thermal/thermal_zone0/temp'),
    @('root check',       'shell id'),
    @('adb tcp port',     'shell getprop service.adb.tcp.port'),
    @('disk',             'shell df -h /data'),
    @('mem',              'shell cat /proc/meminfo')
)
foreach ($item in $cmds) {
    $label = $item[0]
    $args  = $item[1]
    W ""
    W ("--- " + $label + " ---")
    $out = & $adb -s $target @($args.Split(' ')) 2>&1
    if ($label -eq 'wdt interrupts') {
        $out | Where-Object { $_ -match 'wdt|watchdog' } | ForEach-Object { W ("  " + $_) }
    } else {
        $out | Select-Object -First 20 | ForEach-Object { W ("  " + $_) }
    }
}

W ""
W ("===== DONE  " + (Get-Date -Format 'HH:mm:ss') + " =====")
Write-Host ""
Write-Host ("Log saved to: " + $log)
