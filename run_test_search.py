from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_search():
    resp = client.get('/search', params={'q': 'pastasalade', 'fuzzy': 'true'})
    print('status', resp.status_code)
    try:
        print(resp.json()[:5])
    except Exception as e:
        print('err parsing json', e)

if __name__ == '__main__':
    test_search()
