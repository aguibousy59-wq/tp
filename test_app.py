from fastapi.testclient import TestClient
from app import app
c=TestClient(app)
def test_health(): assert c.get('/health').status_code==200
def test_customer(): assert c.get('/customer/1').json()['active'] is True
