from fastapi.testclient import TestClient
from main import app
from database import SessionLocal

client = TestClient(app)

def run():
    # use an existing recipe id if present
    from models import Recipe
    db = SessionLocal()
    try:
        row = db.query(Recipe).first()
        if not row:
            print('No recipes in DB to test')
            return
        recipe_id = row.id
        print('Using recipe id', recipe_id)
    finally:
        db.close()

    payload = {'new_classification': 'lunch', 'keywords': ['pastasalade', 'fusilli']}
    resp = client.post(f'/recipes/{recipe_id}/feedback', json=payload)
    print('status', resp.status_code, resp.json())

if __name__ == '__main__':
    run()
