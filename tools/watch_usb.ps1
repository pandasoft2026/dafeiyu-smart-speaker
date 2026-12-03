# 监听 USB 总线变化，捕捉音箱插拔/切模式的瞬间
# 用法：powershell -ExecutionPolicy Bypass -File watch_usb.ps1 -Minutes 15
param([int]$Minutes = 15)

$adb    = 'D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe'
$log    = 'D:\workbuddy\2026-11-19-10-59-25\tools\usb_watch.log'
$end    = (Get-Date).AddMinutes($Minutes)
$last   = ''

"[{0}] 开始监听，持续 {1} 分钟" -f (Get-Date -Format 'HH:mm:ss'), $Minutes | Out-File $log -Encoding utf8

while ((Get-Date) -lt $end) {
    # 1) 所有 MTK / ADB 相关设备
    $snap = @()
    $mtk = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
           Where-Object { $_.InstanceId -match 'VID_0E8D' -or $_.InstanceId -match 'VID_18D1' }
    foreach ($d in $mtk) {
        $snap += ("{0} | {1} | {2} | Problem={3}" -f $d.Status, $d.FriendlyName, $d.InstanceId, $d.Problem)
    }

    # 2) 串口（Preloader VCOM 会占一个 COM）
    $ports = Get-PnpDevice -Class Ports -PresentOnly -ErrorAction SilentlyContinue
    foreach ($p in $ports) { $snap += ("PORT | {0} | {1}" -f $p.FriendlyName, $p.InstanceId) }

    # 3) adb 侧
    $devs = & $adb devices -l 2>$null | Select-Object -Skip 1 | Where-Object { $_.Trim() -ne '' }
    foreach ($x in $devs) { $snap += ("ADB  | " + $x.Trim()) }

    $now = ($snap -join "`n")
    if ($now -ne $last) {
        "`n[{0}] ===== 状态变化 =====" -f (Get-Date -Format 'HH:mm:ss') | Out-File $log -Append -Encoding utf8
        if ($now.Trim() -eq '') { "  (总线上没有任何 MTK/ADB 设备)" | Out-File $log -Append -Encoding utf8 }
        else { $now | Out-File $log -Append -Encoding utf8 }
        $last = $now
    }
    Start-Sleep -Milliseconds 1500
}

"" | Out-File $log -Append -Encoding utf8
"[{0}] 监听结束" -f (Get-Date -Format 'HH:mm:ss') | Out-File $log -Append -Encoding utf8
