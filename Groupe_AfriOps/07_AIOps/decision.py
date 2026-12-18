"""Moteur de decision AIOps : regles explicites + journal d'audit avec validation humaine.

Aucune commande systeme n'est lancee ici. Les actions sont des recommandations ; un humain approuve,
un humain execute, puis une verification de reprise est consignee.
"""
import json
import math
import os
import uuid
from datetime import datetime, timezone

# Seuils pedagogiques (hypotheses), modifiables sans toucher a la logique.
THRESHOLDS = {"cpu_warn": 70, "cpu_crit": 85, "lat_warn": 500, "lat_crit": 1000,
              "err_warn": .05, "err_crit": .10}
DEFAULT_LOG = os.environ.get("AIOPS_LOG", "decisions.jsonl")

# Aide a l'operateur : texte uniquement, jamais execute par le programme.
RUNBOOK = {
    "Inspect CPU": "docker stats --no-stream : identifier le conteneur qui sature",
    "Inspect dependencies": "docker compose ps -a ; tester customer et wallet depuis payment",
    "Open incident": "ouvrir un ticket ; docker compose logs --since 5m --timestamps payment wallet db",
    "Increase monitoring": "surveiller 5 minutes puis reevaluer",
    "Check telemetry": "verifier http://localhost:9090/targets et la presence de trafic",
    "Check units and data quality": "verifier les unites (erreur en fraction, latence en ms)",
    "Observe": "aucune action",
}


def _bad(v):
    return v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)


def decide(cpu, latency, error, th=THRESHOLDS):
    """Retourne (etat, actions). Une donnee absente ou incoherente donne UNKNOWN, jamais NORMAL."""
    vals = (cpu, latency, error)
    if any(_bad(v) for v in vals):
        return "UNKNOWN", ["Check telemetry"]
    if min(vals) < 0 or error > 1:
        return "UNKNOWN", ["Check units and data quality"]
    actions = []
    if cpu > th["cpu_crit"]:
        actions.append("Inspect CPU")
    if latency > th["lat_crit"]:
        actions.append("Inspect dependencies")
    if error > th["err_crit"]:
        actions.append("Open incident")
    if actions:
        return "CRITICAL", actions
    if cpu > th["cpu_warn"] or latency > th["lat_warn"] or error > th["err_warn"]:
        return "WARNING", ["Increase monitoring"]
    return "NORMAL", ["Observe"]


def _now():
    return datetime.now(timezone.utc).isoformat()


def _write(event, path):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def load_events(path=None):
    path = path or DEFAULT_LOG
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def log_decision(inputs, state, actions, notes=None, baseline=None, path=None):
    """Consigne une decision. Elle reste 'pending' tant qu'un humain ne l'a pas approuvee."""
    event = {
        "type": "decision", "id": uuid.uuid4().hex[:8], "time": _now(),
        "inputs": inputs, "state": state, "actions": actions,
        "runbook": [RUNBOOK.get(a, "") for a in actions],
        "notes": notes or [], "baseline_signal": baseline,
        "approval": "not_required" if state == "NORMAL" else "pending",
    }
    _write(event, path or DEFAULT_LOG)
    return event


def audit(cpu, latency, error, path=None):
    """Raccourci : decide puis consigne."""
    state, actions = decide(cpu, latency, error)
    inputs = {"cpu": cpu, "latency_ms": latency, "error": error}
    return log_decision(inputs, state, actions, path=path)


def _find(decision_id, path):
    for e in load_events(path):
        if e.get("type") == "decision" and e.get("id") == decision_id:
            return e
    raise ValueError(f"decision inconnue : {decision_id}")


def record_approval(decision_id, approver, approved, executed=None, path=None):
    """Le responsable approuve ou refuse. L'action executee est decrite, pas lancee."""
    path = path or DEFAULT_LOG
    if not approver or not str(approver).strip():
        raise ValueError("un approbateur nomme est obligatoire")
    dec = _find(decision_id, path)
    if dec["state"] == "NORMAL":
        raise ValueError("une decision NORMAL ne necessite pas d'approbation")
    event = {"type": "approval", "decision_id": decision_id, "time": _now(),
             "approver": str(approver).strip(), "approved": bool(approved),
             "executed_action": executed if approved else None}
    _write(event, path)
    return event


def record_verification(decision_id, state_after, inputs_after, path=None):
    """Preuve de reprise. Refusee si aucune approbation n'a ete consignee (pas de raccourci)."""
    path = path or DEFAULT_LOG
    _find(decision_id, path)
    ok = [e for e in load_events(path)
          if e.get("type") == "approval" and e.get("decision_id") == decision_id and e.get("approved")]
    if not ok:
        raise ValueError("verification impossible : aucune approbation consignee pour cette decision")
    event = {"type": "verification", "decision_id": decision_id, "time": _now(),
             "state_after": state_after, "inputs_after": inputs_after,
             "recovered": state_after == "NORMAL"}
    _write(event, path)
    return event


def status(decision_id, path=None):
    """Etat du cycle : pending -> approved/rejected -> recovered/not_recovered."""
    path = path or DEFAULT_LOG
    dec = _find(decision_id, path)
    if dec["state"] == "NORMAL":
        return "not_required"
    evs = [e for e in load_events(path) if e.get("decision_id") == decision_id]
    ver = [e for e in evs if e["type"] == "verification"]
    if ver:
        return "recovered" if ver[-1]["recovered"] else "not_recovered"
    app = [e for e in evs if e["type"] == "approval"]
    if app:
        return "approved" if app[-1]["approved"] else "rejected"
    return "pending"


if __name__ == "__main__":
    for sample in [(35, 120, .01), (75, 600, .06), (97, 1850, .25), (None, 120, .01)]:
        ev = audit(*sample)
        print(ev["id"], ev["state"], ev["actions"], ev["approval"])
