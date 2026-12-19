#!/bin/bash
# Rejoue la panne de wallet (test PaymentErrors) et photographie la page /alerts de Prometheus
# (http://localhost:9090/alerts) à chaque changement d'état : inactive, pending, firing, retour à inactive.
# Les captures sont prises par un Chrome headless piloté par 02_cap_alertes.py (protocole DevTools, port 9333 ;
# voir l'en-tête de ce fichier pour lancer Chrome et installer websocket-client).
# Usage : KIT=/chemin/AfriOps_Ready_To_Run CAP=/chemin/02_cap_alertes.py PY=python3 \
#         bash 02_test_alerte_captures.sh dossier_sortie
# Le lab doit être démarré. Le script arrête wallet quelques minutes et le relance en sortie.
KIT=${KIT:-/Users/admin/Documents/managementOperationnel/AfriOps_Ready_To_Run}
CAP=${CAP:-02_cap_alertes.py}
PY=${PY:-python3}
OUTDIR="$1"; mkdir -p "$OUTDIR"; OUT="$OUTDIR/chronologie_captures.txt"
cd "$KIT" || exit 1
: > "$OUT"

ts()  { date '+%H:%M:%S'; }
log() { echo "$(ts) $*" | tee -a "$OUT"; }
state() {   # un seul mot : inactive | pending | firing
  curl -s http://localhost:9090/api/v1/alerts | python3 -I -c '
import json,sys
a=json.load(sys.stdin)["data"]["alerts"]
print(a[0]["state"] if a else "inactive")'
}
shot() { $PY "$CAP" "$1" "$OUTDIR/$2" | tee -a "$OUT" >/dev/null; log "capture $2 prise (état API : $(state))"; }

trap 'log "[sécurité] sortie : relance de wallet"; docker compose start wallet >/dev/null 2>&1' EXIT

log "=== ÉTAT INITIAL ==="
log "paiement : $(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/payment/1) ; état alerte : $(state)"
shot inactive 1_inactive.png

log "=== T0 : arrêt de wallet ==="
docker compose stop wallet >/dev/null 2>&1
T0=$(date +%s)
docker compose exec -T payment sh -c 'python traffic.py; python traffic.py' > "$OUT.traffic" 2>&1 &
TP=$!

got_pending=0; got_firing=0
while kill -0 $TP 2>/dev/null; do
  s=$(state)
  if [ "$s" = "pending" ] && [ $got_pending = 0 ]; then log "pending observé [T0+$(( $(date +%s)-T0 ))s]"; shot pending 2_pending.png; got_pending=1; fi
  if [ "$s" = "firing" ]  && [ $got_firing = 0 ];  then log "firing observé [T0+$(( $(date +%s)-T0 ))s]";  shot firing 3_firing.png;  got_firing=1; fi
  sleep 2
done
log "fin du trafic [T0+$(( $(date +%s)-T0 ))s] ; résumé : $(sort "$OUT.traffic" | uniq -c | tr '\n' ';')"
if [ $got_firing = 0 ]; then s=$(state); log "firing non vu pendant le trafic ; état = $s"; fi

log "=== REPRISE : démarrage de wallet ==="
T1=$(date +%s)
docker compose start wallet >/dev/null 2>&1
until [ "$(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/payment/1)" = "200" ]; do
  [ $(( $(date +%s)-T1 )) -gt 120 ] && { log "ÉCHEC : pas de reprise après 120 s"; break; }
  sleep 1
done
log "paiement 200 de nouveau, $(( $(date +%s)-T1 )) s après start wallet"
if [ $got_firing = 0 ] && [ "$(state)" = "firing" ]; then shot firing 3_firing.png; got_firing=1; fi

while [ $(( $(date +%s)-T1 )) -lt 300 ]; do
  [ "$(state)" = "inactive" ] && break
  sleep 3
done
log "retour à inactive [reprise+$(( $(date +%s)-T1 ))s]"
sleep 2
shot resolved 4_resolved.png
log "paiement final : $(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:8000/payment/1) ; services : $(docker compose ps --format '{{.Service}}={{.Status}}' | tr '\n' ' ')"
log "=== FIN ==="
