# Capture de la page http://localhost:9090/alerts de Prometheus, avec la règle PaymentErrors dépliée.
# Pilote un Chrome headless via le protocole DevTools. Prérequis : pip install websocket-client, et
#   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --remote-debugging-port=9333 \
#       --user-data-dir=/chemin/profil_jetable --window-size=1280,760 about:blank &
# Usage : python 02_cap_alertes.py <nom> <fichier.png>   (appelé par 02_test_alerte_captures.sh)
import json, sys, time, urllib.request, websocket
name = sys.argv[1]; out = sys.argv[2]
tabs = json.load(urllib.request.urlopen('http://127.0.0.1:9333/json'))
ws = websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'])
i = 0
def call(m, p=None):
    global i; i += 1
    ws.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get('id') == i: return r
call('Emulation.setDeviceMetricsOverride', {'width':1280,'height':760,'deviceScaleFactor':1,'mobile':False})
call('Page.navigate', {'url': 'http://localhost:9090/alerts'}); time.sleep(4)
call('Runtime.evaluate', {'expression': "[...document.querySelectorAll('button,[role=button]')].find(b=>b.innerText.includes('PaymentErrors'))?.click()"}); time.sleep(1.5)
r = call('Page.captureScreenshot', {'format': 'png'})
import base64; open(out,'wb').write(base64.b64decode(r['result']['data']))
print(name, 'ok')
