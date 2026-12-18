"""Pipeline AIOps : Collect -> Detect -> Recommend -> Approbation humaine -> Verification.

Utilisation :
  python main_aiops.py                                   # evalue et consigne une decision
  python main_aiops.py --approve ID --approver Lead --executed "docker compose start customer" --verify
  python main_aiops.py --approve ID --approver Lead --reject
  python main_aiops.py --history

Le programme ne lance AUCUNE commande de remediation : il consigne qui a approuve et ce qui a ete fait.
"""
import argparse
import json
import os
import sys

import decision
import prometheus_collect as pc
import train_baseline as tb


def evaluate(m):
    """Etat a partir d'un releve agrege. Retourne (etat, actions, notes). Donnee absente => UNKNOWN."""
    if m.get("error_msg"):
        return "UNKNOWN", ["Check telemetry"], [f"Prometheus injoignable ({m['error_msg']})"]
    if m.get("up") is None:
        return "UNKNOWN", ["Check telemetry"], ["cible payment absente de Prometheus"]
    if m["up"] == 0:
        return "CRITICAL", ["Open incident"], ["cible payment DOWN : la collecte ne reussit plus"]
    notes = []
    if not m.get("traffic"):
        notes.append("aucun trafic recent : latence et taux d'erreur non mesurables")
    state, actions = decision.decide(m["cpu"], m["latency_ms"], m["error"])
    return state, actions, notes


def baseline_signal(m, path="baseline_lab.json"):
    """Ecart a la reference statistique du laboratoire sain, affiche a part SANS modifier l'etat.

    Calculee par train_baseline.py sur des mesures reelles : pour chaque metrique, ecart robuste a la
    mediane ; anomalie si l'ecart depasse k. Dit QUELLE metrique devie. Une valeur hors de la plage
    observee en entrainement est signalee comme telle (ex. charge jamais vue : nouveaute, pas forcement
    panne). L'erreur n'est pas comparee (nulle en base saine) : les regles s'en chargent.
    """
    if not path or not os.path.exists(path) or any(m.get(k) is None for k in ("cpu", "latency_ms", "error")):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            info = json.load(f)
        base = {"stats": info["stats"], "k": info["k"]}
        point = [m["cpu"], m["latency_ms"], m["error"]]
        anomalous, z, worst = tb.is_anomalous(base, point)
        out_of_range = [f for i, f in enumerate(tb.FEATURES) if f in tb.SCORED
                        and not (base["stats"][f]["min"] <= point[i] <= base["stats"][f]["max"])]
        return {"anomaly": bool(anomalous), "worst_metric": worst, "z": {f: round(v, 1) for f, v in z.items()},
                "k": base["k"], "out_of_baseline_range": out_of_range, "advisory_only": True}
    except Exception as e:
        return {"anomaly": None, "error": type(e).__name__}

def run(args, collector=pc.collect_samples):
    m = collector(args.samples, args.interval, args.prom)
    state, actions, notes = evaluate(m)
    inputs = {k: m[k] for k in ("up", "cpu", "latency_ms", "error", "traffic")}
    ref = baseline_signal(m, args.baseline) if args.baseline else None
    ev = decision.log_decision(inputs, state, actions, notes, ref, args.log)
    print(f"[{ev['id']}] {state}  actions={actions}  approbation={ev['approval']}")
    for n in notes:
        print("  note :", n)
    for a, r in zip(actions, ev["runbook"]):
        print(f"  - {a} : {r}")
    if ref:
        print("  ecart a la reference saine (indicatif, sans effet sur l'etat) :", ref)
    if state != "NORMAL":
        print(f"=> Validation humaine requise. Puis : python main_aiops.py --approve {ev['id']} "
              "--approver NOM --executed \"action faite\" --verify")
    return ev


def approve(args, collector=pc.collect_samples):
    ap = decision.record_approval(args.approve, args.approver, not args.reject, args.executed, args.log)
    print(f"[{args.approve}] {'APPROUVEE' if ap['approved'] else 'REFUSEE'} par {ap['approver']}"
          + (f" ; action : {ap['executed_action']}" if ap["executed_action"] else ""))
    if args.verify and ap["approved"]:
        m = collector(args.samples, args.interval, args.prom)
        state, actions, notes = evaluate(m)
        inputs = {k: m[k] for k in ("up", "cpu", "latency_ms", "error", "traffic")}
        v = decision.record_verification(args.approve, state, inputs, args.log)
        print(f"  verification : etat={state} -> {'REPRISE PROUVEE' if v['recovered'] else 'PAS ENCORE REVENU A LA NORMALE'}")
        for n in notes:
            print("  note :", n)
    print(f"  cycle : {decision.status(args.approve, args.log)}")


def history(args):
    for e in decision.load_events(args.log):
        if e["type"] == "decision":
            print(f"{e['time'][11:19]} decision     {e['id']} {e['state']:<8} {e['actions']} [{decision.status(e['id'], args.log)}]")
        elif e["type"] == "approval":
            print(f"{e['time'][11:19]} approbation  {e['decision_id']} {'oui' if e['approved'] else 'non'} par {e['approver']}")
        else:
            print(f"{e['time'][11:19]} verification {e['decision_id']} etat={e['state_after']} reprise={e['recovered']}")


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--samples", type=int, default=3, help="nombre de releves (mediane)")
    p.add_argument("--interval", type=float, default=5, help="secondes entre releves")
    p.add_argument("--prom", default=None, help="URL Prometheus (defaut : PROM_URL)")
    p.add_argument("--log", default=None, help="fichier journal JSONL (defaut : AIOPS_LOG)")
    p.add_argument("--baseline", default="baseline_lab.json",
                   help="reference statistique indicative produite par train_baseline.py ('' pour la desactiver)")
    p.add_argument("--approve", metavar="ID", help="identifiant de la decision a approuver/refuser")
    p.add_argument("--approver", help="nom de la personne qui approuve")
    p.add_argument("--executed", help="action realisee manuellement (texte)")
    p.add_argument("--reject", action="store_true", help="refuser au lieu d'approuver")
    p.add_argument("--verify", action="store_true", help="mesurer a nouveau et consigner la preuve de reprise")
    p.add_argument("--history", action="store_true", help="afficher le journal")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.history:
            history(args)
        elif args.approve:
            approve(args)
        else:
            run(args)
    except ValueError as e:
        print("Refuse :", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
