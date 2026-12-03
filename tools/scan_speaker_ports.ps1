# Scan the speaker's TCP ports. Pure ASCII.
param([string]$IP = '192.168.137.74')

$ErrorActionPreference = 'SilentlyContinue'
Write-Host ("Scanning " + $IP + " ...")

# Common Android / smart-device ports
$ports = @(21,22,23,53,80,81,443,554,555,587,808,873,902,993,995,
           1080,1234,1883,1900,2000,2049,3000,3128,3306,3389,4000,
           5000,5037,5060,5353,5554,5555,5556,5557,5558,5631,5900,
           6000,6666,7000,7070,8000,8008,8009,8060,8080,8081,8088,
           8090,8096,8118,8443,8888,8889,9000,9001,9090,9100,9200,
           9222,9231,10000,10001,10201,12345,27017,32768,49152,65535)

# plus 5550-5560 to catch non-standard ADB
$ports += 5550..5560
$ports = $ports | Sort-Object -Unique

$tasks = @()
foreach ($p in $ports) {
    $c = New-Object System.Net.Sockets.TcpClient
    $t = $c.ConnectAsync($IP, $p)
    $tasks += [pscustomobject]@{ Port = $p; Client = $c; Task = $t }
}

$open = @()
foreach ($x in $tasks) {
    $ok = $false; $err = $null
    try { $ok = $x.Task.Wait(700) } catch [Exception] { $err = $_.Exception.InnerException }
    if ($ok) {
        $open += $x.Port
        Write-Host ("  [OPEN]  " + $x.Port)
    }
    try { $x.Client.Close(); $x.Client.Dispose() } catch { }
}

Write-Host ""
if ($open.Count -eq 0) { Write-Host "No TCP ports open among the probed set." }
else { Write-Host ("Open ports: " + ($open -join ', ')) }

# Detailed probe of 5555: refused vs filtered
Write-Host ""
Write-Host "===== 5555 detail ====="
$c = New-Object System.Net.Sockets.TcpClient
$t = $c.ConnectAsync($IP, 5555)
try {
    $done = $t.Wait(2500)
    if ($done) { Write-Host "  5555 connected" }
} catch {
    $ie = $_.Exception.InnerException
    Write-Host ("  5555 error: " + $(if ($ie) { $ie.GetType().Name + ' - ' + $ie.Message } else { $_.Exception.Message }))
}
if (-not $t.IsCompleted) { Write-Host "  5555 FILTERED (timeout - firewall or device asleep)" }
try { $c.Close(); $c.Dispose() } catch { }
