#!/bin/bash
# Test contrôlé de l'alerte PaymentErrors : arrêt de wallet, trafic, reprise, retour à la normale.
# Écrit une chronologie horodatée dans le fichier passé en argument.
# Usage : KIT=/chemin/vers/AfriOps_Ready_To_Run bash 02_test_alerte.sh chronologie.txt
# Le lab doit être démarré. Le script arrête wallet quelques minutes et le relance en sortie.
KIT=${KIT:-/Users/admin/Documents/managementOperationnel/AfriOps_Ready_To_Run}
OUT="$1"
cd "$KIT" || exit 1
: > "$OUT"

ts()  { date '+%H:%M:%S'; }
log() { echo "$(ts) $*" | tee -a "$OUT"; }

alert_state() {
  curl -s http://localhost:9090/api/v1/alerts | python3 -I -c '
import json,sys
d=json.load(sys.stdin)["data"]["alerts"]
print(" | ".join(a["labels"]["alertname"]+"="+a["state"]+" (activeAt "+a["activeAt"][11:19]+"Z)" for a in d) if d else "aucune alerte (inactive)")'
}
rule_eval() {
  curl -s http://localhost:9090/api/v1/rules | python3 -I -c '
import json,sys
r=json.load(sys.stdin)["data"]["groups"][0]["rules"][0]
print("dernière éval règle", r["lastEvaluation"][11:19]+"Z")'
}
errcount() { curl -s http://localhost:8000/metrics | grep 'status="error"' | awk '{print $2}'; }

# Sécurité : quoi qu'il arrive, wallet est relancé en sortie.
trap 'log "[sécurité] sortie du script : relance de wallet"; docker compose start wallet >/dev/null 2>&1' EXIT

log "=== ÉTAT INITIAL ==="
log "alerte : $(alert_state)"
log "compteur d'erreurs payment : $(errcount)"
log "paiement : $(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/payment/1)"

log "=== T0 : arrêt de wallet ==="
docker compose stop wallet >/dev/null 2>&1
log "wallet arrêté : $(docker compose ps -a --format '{{.Service}} {{.Status}}' wallet)"
T0=$(date +%s)
log "paiement avec wallet arrêté : $(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/payment/1)"

log "=== trafic : 2 x 60 paiements pendant la panne ==="
docker compose exec -T payment sh -c 'python traffic.py; python traffic.py' > "$OUT.traffic" 2>&1 &
TRAFFIC_PID=$!

last=""
while kill -0 $TRAFFIC_PID 2>/dev/null; do
  s=$(alert_state)
  [ "$s" != "$last" ] && { log "CHANGEMENT d'état -> $s  [T0+$(( $(date +%s)-T0 ))s]"; last="$s"; }
  sleep 5
done
log "fin du trafic [T0+$(( $(date +%s)-T0 ))s] ; $(rule_eval)"
log "résumé réponses : $(sort "$OUT.traffic" | uniq -c | tr '\n' ';')"
log "compteur d'erreurs payment : $(errcount)"

log "=== REPRISE : démarrage de wallet ==="
T1=$(date +%s)
docker compose start wallet >/dev/null 2>&1
until [ "$(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/payment/1)" = "200" ]; do
  [ $(( $(date +%s)-T1 )) -gt 120 ] && { log "ÉCHEC : pas de reprise après 120 s"; break; }
  sleep 1
done
log "paiement 200 de nouveau, délai de reprise = $(( $(date +%s)-T1 )) s après start wallet"

log "=== SUIVI du retour à la normale (max 5 min) ==="
calm=0
while [ $(( $(date +%s)-T1 )) -lt 300 ]; do
  s=$(alert_state)
  [ "$s" != "$last" ] && { log "CHANGEMENT d'état -> $s  [reprise+$(( $(date +%s)-T1 ))s]"; last="$s"; }
  if [ "$s" = "aucune alerte (inactive)" ]; then calm=$((calm+1)); else calm=0; fi
  [ $calm -ge 2 ] && break
  sleep 5
done
log "alerte finale : $(alert_state)  [reprise+$(( $(date +%s)-T1 ))s]"
log "paiement final : $(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/payment/1)"
log "services : $(docker compose ps --format '{{.Service}}={{.Status}}' | tr '\n' ' ')"
log "=== FIN ==="
