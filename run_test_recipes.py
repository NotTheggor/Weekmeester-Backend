from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

payload = {
    "text": "Havermout ontbijt:\n50g havermout\n200ml melk\n1 el honing\nMeng en serveer met fruit",
    "user_id": None
}

resp = client.post('/recipes', json=payload)
print('POST status:', resp.status_code)
print(resp.json())

# list recent
resp2 = client.get('/recipes?limit=5')
print('GET status:', resp2.status_code)
print(resp2.json())
