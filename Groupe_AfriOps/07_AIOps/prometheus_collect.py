import json, math
from urllib.request import urlopen
from urllib.parse import urlencode

def query(expr, base='http://prometheus:9090'):
    with urlopen(base + '/api/v1/query?' + urlencode({'query': expr}), timeout=5) as r:
        data = json.load(r)
    if data['status'] != 'success':
        raise RuntimeError(data)
    rows = data['data']['result']
    if len(rows) != 1:
        return None
    value = float(rows[0]['value'][1])
    return value if math.isfinite(value) else None

CPU = '100*rate(process_cpu_seconds_total{job="payment"}[1m])'
P95_MS = '1000*histogram_quantile(0.95,sum by (le)(rate(afriops_latency_seconds_bucket[5m])))'
ERR = '(sum(rate(afriops_requests_total{status="error"}[1m])) or vector(0)) / (sum(rate(afriops_requests_total[1m])) > 0)'

if __name__ == '__main__':
    print('UP:', query('up{job="payment"}'))
    print('CPU:', query(CPU))
    print('P95 ms:', query(P95_MS))
    print('Erreur (fraction):', query(ERR))
