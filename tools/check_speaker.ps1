$adb = 'D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe'

Write-Output "===== 1. ADB 设备 ====="
& $adb devices -l

Write-Output "===== 2. 联发科(0E8D)USB设备当前模式 ====="
$devs = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_0E8D' }
if (-not $devs) {
    Write-Output "未发现联发科USB设备（音箱可能未接或已切换模式）"
} else {
    foreach ($d in $devs) {
        if ($d.InstanceId -match 'PID_([0-9A-F]{4})') {
            $pid = $matches[1]
            $mode = switch ($pid) {
                '20FF' { "KPOC关机充电HID / 或未开USB调试 —— 无ADB通道" }
                '2303' { "ADB模式 —— 正常！" }
                '2000' { "Preloader引导模式 —— 异常，需重启进系统" }
                '2001' { "Download刷机模式 —— 异常，需重启进系统" }
                '201C' { "Fastboot模式 —— 异常，需重启进系统" }
                default { "未知模式，PID=$pid" }
            }
            Write-Output ("{0}  Class={1}  => {2}" -f $d.InstanceId, $d.Class, $mode)
        }
    }
}

Write-Output "===== 3. 结论 ====="
$adbOut = & $adb devices 2>&1 | Out-String
if ($adbOut -match '\bdevice\b') {
    Write-Output "OK: 音箱已处于ADB模式，可以继续自动化部署"
} else {
    Write-Output "NO: 音箱未进入ADB。请在音箱上：1)按电源键真正开机进Android桌面  2)设置->开发者选项->打开USB调试  3)插数据线后屏幕点'允许USB调试'"
}
