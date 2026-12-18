# TP4 - Temps de sauvegarde/restauration en fonction du volume (donnees SYNTHETIQUES).
# Pour chaque volume : cree une base de test UNIQUE, la remplit, la sauvegarde (SQL texte, comme au
# TP, puis format custom), la restaure dans une base distincte, compare (lignes, somme, md5 complet),
# puis SUPPRIME uniquement les bases qu'il a creees. N'ouvre ni ne modifie jamais la base `afriops`.
# A lancer depuis la racine du projet (dossier de compose.yaml), laboratoire demarre.
param([int[]]$Volumes = @(100000, 1000000, 3000000))
$ErrorActionPreference = "Continue"
$dossier = Join-Path (Get-Location).Path "Groupe_AfriOps\04_Backup_Restore"
$suffixe = (Get-Date).ToString("MMddHHmmss")
$lignes = New-Object System.Collections.Generic.List[object]
$creees = New-Object System.Collections.Generic.List[string]

function Psql($base, $sql) { $sql | docker compose exec -T db psql -U lab -d $base -v ON_ERROR_STOP=1 -At 2>&1 }
function Chrono($bloc) { $t = [Diagnostics.Stopwatch]::StartNew(); & $bloc | Out-Null; [math]::Round($t.Elapsed.TotalSeconds, 2) }

# Surcout fixe d'un appel `docker compose exec` (a retrancher mentalement des durees ci-dessous).
$surcout = Chrono { Psql "postgres" "SELECT 1" }
Write-Host "surcout d'un appel docker exec : $surcout s"

$controle = "SELECT count(*) || '|' || sum(amount) || '|' || md5(string_agg(id::text || ':' || wallet_id::text || ':' || amount::text, ',' ORDER BY id)) FROM tx;"

try {
    foreach ($n in $Volumes) {
        $src = "tp4_src_${n}_$suffixe"; $rst = "tp4_rst_${n}_$suffixe"; $rc = "tp4_rc_${n}_$suffixe"
        foreach ($b in $src, $rst, $rc) { $creees.Add($b) }
        docker compose exec -T db createdb -U lab $src | Out-Null
        docker compose exec -T db createdb -U lab $rst | Out-Null
        docker compose exec -T db createdb -U lab $rc | Out-Null
        $tRemplir = Chrono { Psql $src "CREATE TABLE tx(id bigserial PRIMARY KEY, wallet_id int NOT NULL, amount numeric(12,2) NOT NULL, ts timestamptz NOT NULL DEFAULT now(), ref text); INSERT INTO tx(wallet_id, amount, ref) SELECT 1 + (g % 1000), (g % 50000) / 100.0, 'REF-' || g FROM generate_series(1, $n) g; CREATE INDEX ON tx(wallet_id);" }
        $taille = (Psql $src "SELECT pg_size_pretty(pg_database_size('$src'))")

        $f = "/tmp/$src.sql"; $fc = "/tmp/$src.dump"
        $tDump = Chrono { docker compose exec -T db pg_dump -U lab -d $src -f $f }
        $tDumpC = Chrono { docker compose exec -T db pg_dump -U lab -d $src -Fc -f $fc }
        $tailleDump = (docker compose exec -T db sh -c "stat -c %s $f").Trim()
        $tailleDumpC = (docker compose exec -T db sh -c "stat -c %s $fc").Trim()
        $tRest = Chrono { docker compose exec -T db psql -U lab -d $rst -v ON_ERROR_STOP=1 -q -f $f }
        $tRestC = Chrono { docker compose exec -T db pg_restore -U lab -d $rc --exit-on-error $fc }
        $cSrc = (Psql $src $controle); $cRst = (Psql $rst $controle); $cRc = (Psql $rc $controle)
        $ok = ($cSrc -eq $cRst) -and ($cSrc -eq $cRc)

        $lignes.Add([pscustomobject]@{
            lignes = $n; taille_base = $taille; remplissage_s = $tRemplir
            dump_sql_s = $tDump; dump_sql_octets = $tailleDump; restauration_sql_s = $tRest
            dump_custom_s = $tDumpC; dump_custom_octets = $tailleDumpC; restauration_custom_s = $tRestC
            identique = $ok; controle = $cSrc })
        Write-Host ("{0,9} lignes | base {1,8} | dump SQL {2,6}s restore {3,6}s | custom dump {4,6}s restore {5,6}s | identique={6}" -f $n, $taille, $tDump, $tRest, $tDumpC, $tRestC, $ok)
        docker compose exec -T db sh -c "rm -f $f $fc" | Out-Null
    }
}
finally {
    foreach ($b in $creees) { docker compose exec -T db dropdb -U lab --if-exists $b 2>&1 | Out-Null }
    $restantes = (Psql "postgres" "SELECT string_agg(datname, ',') FROM pg_database WHERE datname LIKE 'tp4_%_$suffixe'")
    Write-Host "bases de test restantes : [$restantes]"
    "surcout_docker_exec_s=$surcout" | Set-Content (Join-Path $dossier "resultats_restauration_echelle.meta") -Encoding ascii
    $lignes | Export-Csv (Join-Path $dossier "resultats_restauration_echelle.csv") -NoTypeInformation -Encoding utf8
    Write-Host "ecrit : resultats_restauration_echelle.csv"
}
