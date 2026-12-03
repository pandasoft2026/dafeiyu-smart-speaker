$adb = 'D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe'
$sep = "=" + ("=" * 60)

Write-Output $sep
Write-Output "京鱼座 SD-DP02 自动重启根因诊断"
Write-Output $sep

function Shell($cmd, $title) {
    Write-Output ""
    Write-Output "--- $title ---"
    & $adb shell $cmd 2>&1
}

Shell "getprop sys.boot.reason" "1. 本次启动原因 (sys.boot.reason)"
Shell "getprop persist.sys.boot.reason" "2. 上次启动原因 (persist.sys.boot.reason)"
Shell "getprop ro.boot.bootreason" "3. bootloader 上报原因"
Shell "cat /proc/uptime" "4. 当前开机时长 (秒)"
Shell "dmesg | grep -iE 'watchdog|panic|soft.lockup|hard.lockup|rcu.stall|reset|reboot|wdt'" "5. 内核日志中的看门狗/崩溃关键词"
Shell "logcat -d -b all | grep -iE 'bootstat|BootReason|watchdog|Watchdog' | tail -50" "6. Android 启动原因日志"
Shell "ls -l /dev/watchdog* /dev/watchdog" "7. 内核看门狗设备节点"
Shell "getprop | grep -iE 'watchdog|wdt|reboot'" "8. 看门狗相关系统属性"
Shell "ls /sys/fs/pstore/ 2>/dev/null; echo '--'; ls /sys/kernel/debug/pstore/ 2>/dev/null" "9. pstore 崩溃日志留存"
Shell "dumpsys power | grep -iE 'wake|hold|sleep' | head -20" "10. 唤醒锁状态"
Shell "cat /proc/interrupts | grep -iE 'wdt|watchdog'" "11. 看门狗中断计数"
Shell "dmesg | tail -40" "12. 内核日志末尾"

Write-Output ""
Write-Output $sep
Write-Output "判读指南:"
Write-Output "  watchdog / kernel_panic  -> 看门狗或内核崩溃，需喂狗守护或禁看门狗"
Write-Output "  thermal_shutdown         -> 过热，与看门狗无关"
Write-Output "  /dev/watchdog 存在       -> 内核看门狗，可用 feed 守护进程续命"
Write-Output "  无节点但每十几分钟重启   -> 疑似片外 MCU 看门狗(I2C)，需逆向喂狗协议"
Write-Output $sep
