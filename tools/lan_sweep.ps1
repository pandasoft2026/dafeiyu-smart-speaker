# Ping sweep + ARP neighbour dump, to spot unknown devices on the LAN.
# Pure ASCII.

$ErrorActionPreference = 'SilentlyContinue'

$p = (Get-NetIPAddress -AddressFamily IPv4 |
      Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } |
      Select-Object -First 1).IPAddress
if (-not $p) { Write-Host "no IPv4"; exit }
$seg = $p.Split('.')
$base = $seg[0] + '.' + $seg[1] + '.' + $seg[2]
Write-Host ("Local IP: " + $p + "   sweeping " + $base + ".0/24")

$pingTasks = @()
foreach ($h in 1..254) {
    $t = $base + '.' + $h
    $ping = New-Object System.Net.NetworkInformation.Ping
    $pingTasks += [pscustomobject]@{ IP = $t; Ping = $ping; Task = $ping.SendPingAsync($t, 600) }
}
foreach ($pt in $pingTasks) { try { $pt.Task.Wait(900) } catch { } }

Start-Sleep -Milliseconds 800

Write-Host ""
Write-Host "===== Live neighbours (IP / MAC / State) ====="
$nb = Get-NetNeighbor -AddressFamily IPv4 |
      Where-Object { $_.IPAddress -like ($base + '.*') -and $_.LinkLayerAddress -and $_.LinkLayerAddress -ne '00-00-00-00-00-00' } |
      Select-Object IPAddress, LinkLayerAddress, State |
      Sort-Object { [int]($_.IPAddress.Split('.')[3]) }
$nb | ForEach-Object { Write-Host ("  " + $_.IPAddress.PadRight(16) + $_.LinkLayerAddress + "  " + $_.State) }

Write-Host ""
Write-Host ("Total neighbours: " + $nb.Count)
