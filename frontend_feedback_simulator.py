"""
Simple simulator that mimics the frontend feedback flow:
1. POST a recipe to /recipes
2. POST a feedback correction to /recipes/{id}/feedback
3. Print responses

Adjust BASE_URL if your API runs on a different port.
"""
import requests
import time

BASE_URL = "http://localhost:8002"

def post_recipe(text):
    url = f"{BASE_URL}/recipes"
    payload = {"text": text}
    r = requests.post(url, json=payload)
    print("POST /recipes", r.status_code, r.json())
    return r.json().get("id")

def post_feedback(recipe_id, new_category, user_id=None):
    url = f"{BASE_URL}/recipes/{recipe_id}/feedback"
    payload = {"new_classification": new_category}
    if user_id is not None:
        payload["user_id"] = user_id
    r = requests.post(url, json=payload)
    print(f"POST /recipes/{recipe_id}/feedback", r.status_code, r.json())
    return r.json()

if __name__ == "__main__":
    sample_text = (
        "Pastasalade speciaal:\n200g fusilli\n100g cherrytomaatjes\n100g mozzarella\n2 el pesto\nMeng en serveer"
    )
    recipe_id = post_recipe(sample_text)
    time.sleep(0.5)
    if recipe_id:
        post_feedback(recipe_id, "lunch")
