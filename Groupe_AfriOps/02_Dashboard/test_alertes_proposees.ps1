# TP2 - Mesure du delai de detection avec les regles proposees.
# Lance une instance Prometheus JETABLE (port 9091) avec alerts_proposees.yml, SANS toucher
# a l'instance du kit (9090). Arrete wallet, envoie 1 paiement/s, releve les etats d'alerte,
# redemarre wallet, releve le retour a la normale, puis supprime l'instance.
# A lancer depuis la racine du projet (dossier de compose.yaml), laboratoire demarre.
$ErrorActionPreference = "Continue"   # "Stop" fait echouer `docker rm` sur un conteneur absent (PowerShell 5.1)
$racine = (Get-Location).Path
$dossier = Join-Path $racine "Groupe_AfriOps\02_Dashboard"
$nom = "prom_test_alertes"
$out = New-Object System.Collections.Generic.List[string]
function Log($m) { $l = "{0}  {1}" -f (Get-Date).ToString("HH:mm:ss"), $m; $out.Add($l); Write-Host $l }

$image = (docker compose config --images | Where-Object { $_ -match "prometheus" } | Select-Object -First 1)
$reseau = (docker inspect (docker compose ps -q payment) --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}')
Log "image=$image reseau=$reseau"

@"
global:
  scrape_interval: 5s
rule_files: [alerts_proposees.yml]
scrape_configs:
  - job_name: payment
    static_configs:
      - targets: ['payment:8000']
"@ | Set-Content (Join-Path $env:TEMP "prom_test.yml") -Encoding ascii

docker rm -f $nom 2>$null | Out-Null
docker create --name $nom --network $reseau -p 127.0.0.1:9091:9090 $image | Out-Null
docker cp (Join-Path $env:TEMP "prom_test.yml") "${nom}:/etc/prometheus/prometheus.yml"
docker cp (Join-Path $dossier "alerts_proposees.yml") "${nom}:/etc/prometheus/alerts_proposees.yml"
Log ("promtool : " + (docker run --rm --entrypoint promtool -v "${dossier}:/r:ro" $image check rules /r/alerts_proposees.yml 2>&1 | Out-String).Trim())
docker start $nom | Out-Null

try {
    $t = Get-Date
    do { Start-Sleep 2; try { $ok = (Invoke-RestMethod "http://127.0.0.1:9091/api/v1/targets").data.activeTargets | Where-Object { $_.health -eq "up" } } catch { $ok = $null } } until ($ok -or ((Get-Date) - $t).TotalSeconds -gt 60)
    Log "cible payment collectee par l'instance de test : $([bool]$ok)"
    1..3 | ForEach-Object { Invoke-WebRequest "http://127.0.0.1:8000/payment/1" -Method POST -UseBasicParsing | Out-Null; Start-Sleep 1 }
    Start-Sleep 12

    function Etats { (Invoke-RestMethod "http://127.0.0.1:9091/api/v1/alerts").data.alerts | ForEach-Object { "$($_.labels.alertname)=$($_.state)" } }
    Log ("etat initial des alertes : [" + ((Etats) -join ", ") + "]")

    $tStop = Get-Date; docker compose stop wallet | Out-Null
    Log "T0 : wallet arrete"
    $premiereErreur = $null; $vu = @{}
    while (((Get-Date) - $tStop).TotalSeconds -lt 120) {
        try { Invoke-WebRequest "http://127.0.0.1:8000/payment/1" -Method POST -UseBasicParsing | Out-Null } catch {
            if (-not $premiereErreur) { $premiereErreur = Get-Date; Log "premiere erreur 503 cote client (T0 + $([int]($premiereErreur - $tStop).TotalSeconds) s)" } }
        foreach ($e in (Etats)) { if (-not $vu.ContainsKey($e)) { $vu[$e] = Get-Date
            $d = if ($premiereErreur) { [math]::Round(($vu[$e] - $premiereErreur).TotalSeconds, 0) } else { "?" }
            Log "alerte $e  (+$d s apres la premiere erreur)" } }
        if ($vu.Keys -contains "PaymentErrorRateHigh=firing" -and $vu.Keys -contains "PaymentErrors=firing") { break }
        Start-Sleep 1
    }
    $tStart = Get-Date; docker compose start wallet | Out-Null
    Log "wallet redemarre"
    $resolu = $false
    while (((Get-Date) - $tStart).TotalSeconds -lt 150 -and -not $resolu) {
        try { Invoke-WebRequest "http://127.0.0.1:8000/payment/1" -Method POST -UseBasicParsing | Out-Null } catch { }
        $e = @(Etats); if ($e.Count -eq 0) { $resolu = $true; Log "alertes revenues a la normale (+$([int]((Get-Date) - $tStart).TotalSeconds) s apres le redemarrage)" }
        Start-Sleep 2
    }
    if (-not $resolu) { Log "alertes encore actives 150 s apres le redemarrage : [" + ((Etats) -join ", ") + "]" }
}
finally {
    docker compose start wallet 2>$null | Out-Null
    docker rm -f $nom 2>$null | Out-Null
    Log "instance de test supprimee ; wallet : $(docker compose ps wallet --format '{{.Status}}')"
    $out | Set-Content (Join-Path $dossier "test_alertes_proposees.txt") -Encoding utf8
}
