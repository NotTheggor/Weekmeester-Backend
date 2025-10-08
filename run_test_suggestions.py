from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def run():
    resp = client.get('/suggestions')
    print('status', resp.status_code)
    try:
        print(resp.json())
    except Exception as e:
        print('err', e)

if __name__ == '__main__':
    run()
