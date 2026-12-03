# Passive/active discovery for the smart speaker on the LAN.
# Pure ASCII. SSDP M-SEARCH + common HTTP port probe.

$ErrorActionPreference = 'SilentlyContinue'

$local = (Get-NetIPAddress -AddressFamily IPv4 |
          Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } |
          Select-Object -First 1).IPAddress
$seg = $local.Split('.')
$base = $seg[0] + '.' + $seg[1] + '.' + $seg[2]
Write-Host ("Local: " + $local)

# ---------- 1. SSDP M-SEARCH ----------
Write-Host ""
Write-Host "===== SSDP M-SEARCH (3 queries) ====="
$responses = @()
try {
    $udp = New-Object System.Net.Sockets.UdpClient
    $udp.Client.ReceiveTimeout = 1500
    $udp.Client.SetSocketOption('Socket', 'ReuseAddress', $true)
    $msg = "M-SEARCH * HTTP/1.1`r`n" +
           "HOST: 239.255.255.250:1900`r`n" +
           "MAN: `"ssdp:discover`"`r`n" +
           "MX: 2`r`n" +
           "ST: ssdp:all`r`n" +
           "`r`n"
    $b = [Text.Encoding]::ASCII.GetBytes($msg)
    for ($i = 0; $i -lt 3; $i++) {
        $udp.Send($b, $b.Length, '239.255.255.250', 1900) | Out-Null
        while ($true) {
            $ep = New-Object System.Net.IPEndPoint([System.Net.IPAddress]::Any, 0)
            try {
                $r = $udp.Receive([ref]$ep)
                $text = [Text.Encoding]::ASCII.GetString($r)
                $first = ($text -split "`r`n" | Where-Object { $_.Trim() -ne '' } | Select-Object -First 6) -join ' | '
                $responses += ($ep.Address.ToString() + '  ' + $first)
            } catch { break }
        }
    }
    $udp.Close()
} catch { Write-Host ("  SSDP error: " + $_.Exception.Message) }

if ($responses.Count -eq 0) { Write-Host "  no SSDP response" }
else {
    $responses | Sort-Object -Unique | ForEach-Object { Write-Host ("  " + $_) }
    Write-Host ""
    Write-Host "  --- IPs seen via SSDP ---"
    $responses | ForEach-Object {
        if ($_ -match '(\d+\.\d+\.\d+\.\d+)') { $matches[1] }
    } | Sort-Object -Unique | ForEach-Object { Write-Host ("    " + $_) }
}

# ---------- 2. Common ports on previously seen live neighbours ----------
Write-Host ""
Write-Host "===== HTTP-ish port probe on live LAN hosts ====="
$live = Get-NetNeighbor -AddressFamily IPv4 |
        Where-Object { $_.IPAddress -like ($base + '.*') -and
                       $_.LinkLayerAddress -and
                       $_.LinkLayerAddress -ne '00-00-00-00-00-00' -and
                       $_.LinkLayerAddress -ne 'FF-FF-FF-FF-FF-FF' -and
                       $_.LinkLayerAddress -ne '00-00-5E-00-01-14' } |
        Select-Object -ExpandProperty IPAddress -Unique

Write-Host ("  probing " + @($live).Count + " hosts on 80/8080/8000/5555/9222")

foreach ($ip in $live) {
    foreach ($port in @(80, 8080, 8000, 5555, 9222)) {
        $c = New-Object System.Net.Sockets.TcpClient
        $t = $c.ConnectAsync($ip, $port)
        $ok = $false
        try { $ok = $t.Wait(300) } catch { }
        if ($ok) { Write-Host ("  [OPEN] " + $ip + ':' + $port) }
        try { $c.Close(); $c.Dispose() } catch { }
    }
}
Write-Host ""
Write-Host "done."
