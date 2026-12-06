"""Pipeline : Collect -> Detect -> Recommend -> Human approval (pending) -> journal.
Aucune commande n'est executee automatiquement. Donnee absente => UNKNOWN, jamais NORMAL."""
from prometheus_collect import query, CPU, P95_MS, ERR
from decision import audit

def run():
    try:
        cpu, p95, err = query(CPU), query(P95_MS), query(ERR)
    except Exception as e:
        print('Collecte impossible:', type(e).__name__)
        cpu = p95 = err = None
    event = audit(cpu, p95, err)
    print(event['state'], event['actions'], '| approbation:', event['approval'])
    if event['state'] != 'NORMAL':
        print('=> Validation humaine requise (Lead) avant toute action ; DevOps execute, SRE verifie.')
    return event

if __name__ == '__main__':
    run()
