# Grab HTTP response headers + first bytes of body from candidate hosts.
# Pure ASCII.

$hosts = @('10.20.120.252', '10.20.120.253', '10.20.120.207')

foreach ($h in $hosts) {
    Write-Host ""
    Write-Host ("===== " + $h + " =====")
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $t = $c.ConnectAsync($h, 80)
        if (-not $t.Wait(1500)) { Write-Host "  connect timeout"; continue }

        $stream = $c.GetStream()
        $stream.ReadTimeout = 2000
        $req = "GET / HTTP/1.1`r`nHost: $h`r`nConnection: close`r`nUser-Agent: Mozilla/5.0`r`n`r`n"
        $b = [Text.Encoding]::ASCII.GetBytes($req)
        $stream.Write($b, 0, $b.Length)
        $stream.Flush()

        $buf = New-Object byte[] 8192
        $sb = New-Object System.Text.StringBuilder
        while ($true) {
            try {
                $n = $stream.Read($buf, 0, $buf.Length)
                if ($n -le 0) { break }
                [void]$sb.Append([Text.Encoding]::ASCII.GetString($buf, 0, $n))
                if ($sb.Length -gt 6000) { break }
            } catch { break }
        }
        $text = $sb.ToString()
        $head = ($text -split "`r`n`r`n")[0]
        $body = ($text -split "`r`n`r`n")[1]

        Write-Host "  --- Headers ---"
        $head -split "`r`n" | Select-Object -First 15 | ForEach-Object { Write-Host ("  " + $_) }
        Write-Host "  --- Body (first 600 chars) ---"
        if ($body) {
            $clean = $body.Substring(0, [Math]::Min(600, $body.Length)) -replace '\s+', ' '
            Write-Host ("  " + $clean)
        }
        $c.Close()
    } catch { Write-Host ("  error: " + $_.Exception.Message) }
}
