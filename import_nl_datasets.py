import os
import glob
import json
import csv
from database import SessionLocal, engine
from models import Base, Dish

DATASET_DIR = os.path.join(os.path.dirname(__file__), 'datasets_nl')

def read_csv(filepath):
    with open(filepath, encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter=';')
        # Normaliseer kolomnamen: lowercase en strip spaties
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        rows = []
        for row in reader:
            # Maak ook de keys van elke rij lowercase en strip spaties, sla None keys over
            norm_row = {k.strip().lower(): v for k, v in row.items() if k is not None}
            rows.append(norm_row)
        return rows

def read_json(filepath):
    with open(filepath, encoding='utf-8') as f:
        return json.load(f)

def normalize_name(name):
    return name.strip().lower()

def collect_recipes():
    recipes = {}
    for file in glob.glob(os.path.join(DATASET_DIR, '*.csv')):
        print(f'CSV gevonden: {file}')
        rows = read_csv(file)
        print('Eerste 3 rijen:', rows[:3])
        for row in rows:
            # Gebruik specifieke kolomnamen voor deze dataset
            name = normalize_name(row.get('name') or row.get('titel') or row.get('title') or '')
            if not name:
                continue
            if name not in recipes:
                recipes[name] = {
                    'name': row.get('name') or row.get('titel') or row.get('title'),
                    'ingredients': row.get('recipeingredientparts') or row.get('ingredients') or row.get('ingredienten') or '',
                    'description': row.get('recipeinstructions') or row.get('instructions') or row.get('bereidingswijze') or row.get('description') or ''
                }
    for file in glob.glob(os.path.join(DATASET_DIR, '*.json')):
        print(f'JSON gevonden: {file}')
        data = read_json(file)
        if isinstance(data, dict):
            data = data.get('recipes') or data.get('recepten') or []
        for row in data:
            name = normalize_name(row.get('name') or row.get('titel') or row.get('title') or '')
            if not name:
                continue
            if name not in recipes:
                recipes[name] = {
                    'name': row.get('name') or row.get('titel') or row.get('title'),
                    'ingredients': row.get('ingredients') or row.get('ingredienten') or '',
                    'description': row.get('instructions') or row.get('bereidingswijze') or row.get('description') or ''
                }
    return list(recipes.values())

def import_to_db(recipes):
    session = SessionLocal()
    # Voeg alleen toe als het nog niet bestaat
    existing = {normalize_name(d.name) for d in session.query(Dish).all()}
    to_add = []
    for r in recipes:
        if normalize_name(r['name']) not in existing:
            to_add.append(Dish(name=r['name'], ingredients=r['ingredients'], description=r['description']))
    if to_add:
        session.bulk_save_objects(to_add)
        session.commit()
        print(f'{len(to_add)} recepten toegevoegd.')
    else:
        print('Geen nieuwe recepten gevonden.')
    session.close()

if __name__ == '__main__':
    Base.metadata.create_all(bind=engine)
    recipes = collect_recipes()
    print(f'Totaal gevonden recepten: {len(recipes)}')
    import_to_db(recipes)