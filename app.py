import os, time, logging
import httpx, psycopg
from fastapi import FastAPI, HTTPException
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
app=FastAPI(); role=os.getenv('ROLE','customer')
logging.basicConfig(level=logging.INFO)
requests=Counter('afriops_requests_total','Requests',['service','status'])
latency=Histogram('afriops_latency_seconds','Latency',['service'])
@app.get('/health')
def health(): return {'service':role,'status':'up'}
@app.get('/metrics')
def metrics(): return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
@app.get('/customer/{id}')
def customer(id:int): return {'id':id,'active':True}
@app.get('/wallet/{id}')
def wallet(id:int):
    try:
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=3) as conn:
            row=conn.execute('SELECT balance FROM wallets WHERE id=%s',(id,)).fetchone()
        if not row: raise HTTPException(404,'Unknown wallet')
        return {'id':id,'balance':row[0]}
    except psycopg.Error: raise HTTPException(503,'Database unavailable')
@app.post('/payment/{id}')
def payment(id:int):
    start=time.monotonic(); status='error'
    try:
        for service in ('customer','wallet'):
            r=httpx.get(f'http://{service}:8000/{service}/{id}',timeout=4); r.raise_for_status()
        status='success'; return {'status':'simulated_success','id':id,'note':'No money moved'}
    except httpx.HTTPError: raise HTTPException(503,'Dependency failure')
    finally:
        requests.labels(role,status).inc(); latency.labels(role).observe(time.monotonic()-start)
        logging.info('payment id=%s status=%s',id,status)
