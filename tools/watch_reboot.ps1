# Monitor speaker uptime; log every reboot with timestamp.
# Usage: watch_reboot.ps1 -Minutes 40
param([int]$Minutes = 40)
$adb = 'D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe'
$T = '192.168.137.74:5555'
$log = 'D:\workbuddy\2026-11-19-10-59-25\tools\reboot_watch.log'
$end = (Get-Date).AddMinutes($Minutes)
$lastUp = -1

"=== Reboot monitor start $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') for $Minutes min ===" | Out-File $log -Encoding utf8

while ((Get-Date) -lt $end) {
    try {
        & $adb connect $T 2>&1 | Out-Null
        $raw = & $adb -s $T shell 'cat /proc/uptime' 2>&1
        $line = ($raw | Select-Object -First 1) -replace '[^0-9\.].*$',''
        $up = 0.0
        [double]::TryParse($line, [ref]$up) | Out-Null
        if ($up -gt 0) {
            $ts = Get-Date -Format 'HH:mm:ss'
            if ($lastUp -ge 0 -and $up -lt ($lastUp - 30)) {
                "[$ts] *** REBOOT DETECTED *** uptime $lastUp -> $up" | Out-File $log -Append -Encoding utf8
            }
            "[$ts] uptime=$up" | Out-File $log -Append -Encoding utf8
            $lastUp = $up
        } else {
            "[$ts] (adb unreachable)" | Out-File $log -Append -Encoding utf8
        }
    } catch {
        "[(Get-Date -Format 'HH:mm:ss')] error" | Out-File $log -Append -Encoding utf8
    }
    Start-Sleep -Seconds 20
}
"=== End $(Get-Date -Format 'HH:mm:ss') ===" | Out-File $log -Append -Encoding utf8
