#!/bin/bash
# Test de la version EXACTE des règles du groupe (alerts_proposees.yml, non modifiée) sur un Prometheus JETABLE,
# sans toucher à celui du lab. Variante de 02_test_regles_supplementaires.sh : mêmes pannes, autre fichier de règles.
# Le fichier de règles impose lui-même un intervalle d'évaluation de 10 s (champ `interval` du groupe).
#   A. PaymentDown            : arrêt de payment
#   B. PaymentLatencyP95High  : wallet "gelé" (docker pause) => chaque paiement attend le timeout de 4 s
#      (bonus) PaymentErrorRateHigh et PaymentErrors se déclenchent aussi pendant B.
# Le Prometheus jetable évalue les règles toutes les 5 s (au lieu de 60 s) : on vérifie la LOGIQUE des règles,
# pas les délais réels du lab.
# Usage : KIT=/chemin/AfriOps_Ready_To_Run [RULES=/chemin/alerts_proposees.yml] bash 02_test_regles_proposees_exactes.sh chronologie.txt
# Le lab doit être démarré. En sortie (même en cas d'erreur) : wallet dégelé, payment/wallet relancés, Prometheus jetable supprimé.
HERE=$(cd "$(dirname "$0")" && pwd)
KIT=${KIT:-/Users/admin/Documents/managementOperationnel/AfriOps_Ready_To_Run}
RULES=${RULES:-$HERE/../alerts_proposees.yml}
OUT="$1"; [ -n "$OUT" ] || { echo "usage: $0 fichier_de_sortie"; exit 1; }
WORK=${WORK:-$(mktemp -d)}
PORT=9091; NAME=afriops-rules-test; API=http://localhost:$PORT
cd "$KIT" || exit 1
: > "$OUT"

ts()  { date '+%H:%M:%S'; }
log() { echo "$(ts) $*" | tee -a "$OUT"; }
states() {
  curl -s --max-time 5 $API/api/v1/alerts | python3 -I -c '
import json,sys
d=json.load(sys.stdin)["data"]["alerts"]
print(" | ".join(sorted(a["labels"]["alertname"]+"="+a["state"] for a in d)) or "aucune alerte")'
}
p95() {
  curl -s --max-time 5 --get $API/api/v1/query --data-urlencode 'query=histogram_quantile(0.95, sum by (le) (rate(afriops_latency_seconds_bucket[2m])))' |
  python3 -I -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print(round(float(r[0]["value"][1]),2) if r else "absent")'
}
pay() { curl -s -o /dev/null -w '%{http_code}' --max-time 8 -X POST http://localhost:8000/payment/1; }
last=""
watch_until() {   # $1 motif (regex) ; $2 durée max (s) ; $3 repère de temps ; $4 (option) "p95" pour tracer le P95
  local end=$(( $(date +%s)+$2 )) nextp=0 s
  while [ "$(date +%s)" -lt "$end" ]; do
    s=$(states)
    [ "$s" != "$last" ] && { log "ÉTAT -> $s  [+$(( $(date +%s)-$3 ))s]"; last="$s"; }
    if [ "$4" = "p95" ] && [ "$(date +%s)" -ge "$nextp" ]; then log "   P95 (2 min) = $(p95) s"; nextp=$(( $(date +%s)+20 )); fi
    echo "$s" | grep -Eq "$1" && return 0
    sleep 3
  done
  return 1
}

cleanup() {
  log "[nettoyage] dégel de wallet, relance des services, suppression du Prometheus jetable"
  docker compose unpause wallet >/dev/null 2>&1
  docker compose start payment wallet >/dev/null 2>&1
  docker rm -f -v $NAME >/dev/null 2>&1
}
trap cleanup EXIT

NET=$(docker inspect "$(docker compose ps -q payment)" --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}')
cp "$RULES" "$WORK/alerts_extra.yml"
cat > "$WORK/prometheus.yml" <<'EOF'
global:
  scrape_interval: 5s
  evaluation_interval: 5s
rule_files: [/etc/prometheus/alerts_extra.yml]
scrape_configs:
  - job_name: payment
    static_configs:
      - targets: ['payment:8000']
EOF

log "=== PRÉPARATION ==="
log "règles testées : $RULES"
log "paiement avant test : $(pay)"
docker rm -f -v $NAME >/dev/null 2>&1
docker run -d --name $NAME --network "$NET" -p 127.0.0.1:$PORT:9090 \
  -v "$WORK/prometheus.yml:/etc/prometheus/prometheus.yml:ro" \
  -v "$WORK/alerts_extra.yml:/etc/prometheus/alerts_extra.yml:ro" prom/prometheus:v3.0.1 >/dev/null || { log "ÉCHEC du démarrage du Prometheus jetable"; exit 1; }
for i in $(seq 1 30); do curl -s --max-time 2 "$API/-/ready" | grep -q Ready && break; sleep 2; done
for i in $(seq 1 30); do [ "$(curl -s --max-time 3 --get $API/api/v1/query --data-urlencode 'query=up{job="payment"}' | python3 -I -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "")')" = "1" ] && break; sleep 2; done
log "règles chargées : $(curl -s $API/api/v1/rules | python3 -I -c 'import json,sys; print([(r["name"],r["health"]) for g in json.load(sys.stdin)["data"]["groups"] for r in g["rules"]])')"
log "cible payment up = $(curl -s --get $API/api/v1/query --data-urlencode 'query=up{job="payment"}' | python3 -I -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "absente")')"
log "alertes avant test : $(states)"
last=$(states)

log ""
log "=== A. PaymentDown : arrêt de payment ==="
TA=$(date +%s)
docker compose stop payment >/dev/null 2>&1
log "payment arrêté : $(docker compose ps -a --format '{{.Service}} {{.Status}}' payment)"
if watch_until 'PaymentDown=firing' 150 $TA; then log "RÉSULTAT A : PaymentDown en firing à +$(( $(date +%s)-TA ))s (règle : up == 0 pendant 30 s)"; else log "RÉSULTAT A : PaymentDown NON observée en 150 s"; fi
log "=== A. reprise : démarrage de payment ==="
TB=$(date +%s)
docker compose start payment >/dev/null 2>&1
until [ "$(pay)" = "200" ]; do [ $(( $(date +%s)-TB )) -gt 90 ] && { log "ÉCHEC : payment ne répond pas après 90 s"; break; }; sleep 2; done
log "paiement de nouveau en 200 : +$(( $(date +%s)-TB ))s après start payment"
if watch_until '^aucune alerte$' 120 $TB; then log "RÉSULTAT A : alerte résolue à +$(( $(date +%s)-TB ))s après le redémarrage"; else log "RÉSULTAT A : alerte pas résolue en 120 s"; fi

log ""
log "=== B. Latence : wallet gelé (docker pause), 1 paiement toutes les ~5 s (timeout interne 4 s) ==="
log "alertes avant B : $(states) ; P95 = $(p95)"
TC=$(date +%s)
docker compose pause wallet >/dev/null 2>&1
log "wallet gelé : $(docker compose ps -a --format '{{.Service}} {{.Status}}' wallet)"
docker compose exec -T payment sh -c 'timeout 300 python traffic.py' > "$OUT.traffic" 2>&1 &
TRAF=$!
if watch_until 'PaymentLatencyP95High=firing' 270 $TC p95; then
  log "RÉSULTAT B : PaymentLatencyP95High en firing à +$(( $(date +%s)-TC ))s (règle : P95 sur 2 min > 1 s, for: 1m), P95 = $(p95) s"
else
  log "RÉSULTAT B : PaymentLatencyP95High NON observée en 270 s, P95 = $(p95) s"
fi
log "alertes au moment de la conclusion de B : $(states)"
log "=== B. reprise : dégel de wallet ==="
TD=$(date +%s)
docker compose unpause wallet >/dev/null 2>&1
log "wallet dégelé : $(docker compose ps -a --format '{{.Service}} {{.Status}}' wallet) ; paiement = $(pay)"
end=$(( $(date +%s)+420 )); resolved=0; nextp=0
while [ "$(date +%s)" -lt "$end" ]; do
  s=$(states)
  [ "$s" != "$last" ] && { log "ÉTAT -> $s  [dégel+$(( $(date +%s)-TD ))s]"; last="$s"; }
  [ "$(date +%s)" -ge "$nextp" ] && { log "   P95 (2 min) = $(p95) s"; nextp=$(( $(date +%s)+30 )); }
  echo "$s" | grep -q 'PaymentLatencyP95High' || { resolved=1; break; }
  sleep 3
done
if [ $resolved = 1 ]; then log "RÉSULTAT B : PaymentLatencyP95High résolue à +$(( $(date +%s)-TD ))s après le dégel"; else log "RÉSULTAT B : PaymentLatencyP95High toujours active 420 s après le dégel"; fi
kill $TRAF 2>/dev/null
log "paiement final : $(pay) ; services : $(docker compose ps --format '{{.Service}}={{.Status}}' | tr '\n' ' ')"
log "=== FIN ==="
