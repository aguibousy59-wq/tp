param([ValidateSet("amd64","arm64")][string]$Arch="amd64")
Set-Location $PSScriptRoot
function Run-Docker { & docker @args; if ($LASTEXITCODE -ne 0) { throw "Docker failed: $args" } }
Run-Docker buildx build --platform "linux/$Arch" --load -t afriops-lab:1.0 .
foreach ($Image in @("postgres:16","prom/prometheus:v3.0.1","grafana/grafana:11.4.0")) { Run-Docker pull --platform "linux/$Arch" $Image }
Run-Docker save -o "afriops-$Arch.tar" afriops-lab:1.0 postgres:16 prom/prometheus:v3.0.1 grafana/grafana:11.4.0
