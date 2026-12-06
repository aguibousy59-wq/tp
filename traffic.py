import urllib.request,time
for i in range(60):
    try:
        with urllib.request.urlopen(urllib.request.Request(__import__('os').getenv('PAYMENT_URL','http://localhost:8000/payment/1'),method='POST'),timeout=10) as r: print(r.status)
    except Exception as e: print(e)
    time.sleep(1)
