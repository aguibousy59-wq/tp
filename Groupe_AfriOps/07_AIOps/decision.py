import json, math
from datetime import datetime, timezone

def decide(cpu, latency, error):
    vals = (cpu, latency, error)
    if any(v is None or not math.isfinite(v) for v in vals):
        return 'UNKNOWN', ['Check telemetry']
    if min(vals) < 0 or error > 1:
        return 'UNKNOWN', ['Check units and data quality']
    actions = []
    if cpu > 85: actions.append('Inspect CPU')
    if latency > 1000: actions.append('Inspect dependencies')
    if error > .10: actions.append('Open incident')
    if actions: return 'CRITICAL', actions
    if cpu > 70 or latency > 500 or error > .05:
        return 'WARNING', ['Increase monitoring']
    return 'NORMAL', ['Observe']

def audit(cpu, latency, error, approver=None, executed=None, proof=None, path='/tmp/decisions.jsonl'):
    state, actions = decide(cpu, latency, error)
    event = dict(time=datetime.now(timezone.utc).isoformat(),
                 inputs=dict(cpu=cpu, latency_ms=latency, error=error),
                 state=state, actions=actions,
                 approval=('not_required' if state == 'NORMAL' else (('approved by ' + approver) if approver else 'pending')),
                 executed_action=executed, proof_of_recovery=proof)
    with open(path, 'a') as f:
        f.write(json.dumps(event) + '\n')
    return event

if __name__ == '__main__':
    for sample in [(35,120,.01),(75,600,.06),(97,1850,.25),(None,120,.01)]:
        print(audit(*sample))
