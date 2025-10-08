#!/usr/bin/env python3
"""
classify_recipes.py

Simple recipe classifier for the Weekmenu project.

Behavior:
- Reads `datasets_nl/leukerecepten_recepten.csv` (semicolon-separated) by default.
- Uses a rule-based keyword matcher to assign categories such as: ontbijt, lunch, avondeten, nagerecht, snack, bijgerecht, soep, salade, ontbijt.
- If scikit-learn is installed and rules don't match, an optional TF-IDF + NaiveBayes fallback will be used.
- Writes a CSV `App/exports/classified_recipes.csv` with columns: title, category, url

Usage:
  python classify_recipes.py --input datasets_nl/leukerecepten_recepten.csv --limit 500

"""
import csv
import os
import argparse
from collections import Counter
import re
import random

BASE_DIR = os.path.dirname(__file__)
DEFAULT_INPUT = os.path.join(BASE_DIR, "datasets_nl", "leukerecepten_recepten.csv")
EXPORT_DIR = os.path.join(BASE_DIR, "exports")
os.makedirs(EXPORT_DIR, exist_ok=True)


KEYWORDS = {
    "ontbijt": [
        "havermout", "yoghurt", "ontbijt", "croissant", "muesli", "eieren", "smoothie", "pap", "toast", "ontbijtgranen"
    ],
    "lunch": [
        "broodje", "wrap", "salade", "quiche", "soep", "sandwich", "panini", "omelet", "tosti"
    ],
    "hoofdgerecht": [
        "vlees", "vis", "kip", "rijst", "pasta", "aardappelen", "stoofpot", "curry", "lasagne", "ovenschotel"
    ],
    "nagerecht": [
        "ijs", "taart", "cake", "mousse", "pudding", "dessert", "vla", "tiramisu", "cheesecake"
    ],
    "tussendoortje": [
        "snack", "repen", "koekje", "fruit", "noten", "chips", "cracker", "tussendoortje"
    ],
    "avondeten": [
        "avondeten", "diner", "warme maaltijd", "maaltijdsalade", "avondgerecht", "avondmaal"
    ],
    "gebak": [
        "cake", "brownie", "muffin", "gebak", "cupcake", "scones"
    ],
    "voorgerecht": [
        "voorgerecht", "soep", "carpaccio", "bruschetta", "gazpacho", "amuse", "salade vooraf"
    ],
    "drankjes": [
        "smoothie", "cocktail", "sap", "drank", "thee", "koffie", "limonade", "milkshake"
    ],
    "bijgerecht": [
        "bijgerecht", "groenten", "saus", "aardappelpuree", "rijst", "dip"
    ],
    "ontspanningshapje": [
        "borrelhapje", "filmhapje", "nootjes", "chips", "dip", "nacho", "toastjes"
    ],
    "vegetarisch": [
        "vegetarisch", "zonder vlees", "tofu", "tempeh", "bonen", "linzen", "veg" 
    ],
    "veganistisch": [
        "vegan", "veganistisch", "zonder dierlijke producten", "plantaardig", "havermelk", "kokosyoghurt"
    ],
    "kindvriendelijk": [
        "kindvriendelijk", "mild", "pannenkoek", "knakworst", "appelmoes", "kids"
    ],
}


def normalize(text):
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.lower())


def rule_classify(title, ingredients, instructions):
    text = normalize(' '.join([title or '', ingredients or '', instructions or '']))
    scores = Counter()
    for cat, kws in KEYWORDS.items():
        for kw in kws:
            if kw in text:
                scores[cat] += 1
    if not scores:
        return None
    return scores.most_common(1)[0][0]


def try_sklearn_fallback(samples):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.naive_bayes import MultinomialNB
        from sklearn.pipeline import make_pipeline
    except Exception:
        print("scikit-learn not available — skipping ML fallback")
        return None

    texts = [s['text'] for s in samples]
    labels = [s['label'] for s in samples]
    if len(set(labels)) < 2:
        return None
    model = make_pipeline(TfidfVectorizer(max_features=5000), MultinomialNB())
    model.fit(texts, labels)
    return model


def classify_file(input_path, output_path, limit=None, per_category=False, force_ml_fraction=0.0):
    """Classify recipes. If per_category is True, write separate CSV files per category into EXPORT_DIR.
    force_ml_fraction (0.0-1.0) will randomly treat that fraction of rule-labeled items as unknowns to force ML fallback for testing.
    """
    exported = []
    unknowns = []
    with open(input_path, newline='', encoding='utf-8') as fh:
        reader = csv.DictReader(fh, delimiter=';')
        for i, row in enumerate(reader):
            if limit and i >= limit:
                break
            title = row.get('title')
            ingredients = row.get('ingredients')
            instructions = row.get('instructions')
            url = row.get('url')
            cat = rule_classify(title, ingredients, instructions)
            if cat is None:
                unknowns.append({'title': title, 'ingredients': ingredients, 'instructions': instructions, 'url': url, 'text': normalize(' '.join([title or '', ingredients or '', instructions or '']))})
            else:
                # optionally force some rule-labeled items into unknowns to exercise ML
                if force_ml_fraction and random.random() < float(force_ml_fraction):
                    unknowns.append({'title': title, 'ingredients': ingredients, 'instructions': instructions, 'url': url, 'text': normalize(' '.join([title or '', ingredients or '', instructions or '']))})
                else:
                    exported.append({'title': title, 'category': cat, 'url': url})

    print(f"Rule-based assigned: {len(exported)} recipes; unknowns: {len(unknowns)}")

    # If we have some labeled samples (from rules), try ML to classify unknowns
    samples_for_ml = []
    # Build small training set from already-labeled rules (use up to 200 per class)
    with open(input_path, newline='', encoding='utf-8') as fh:
        reader = csv.DictReader(fh, delimiter=';')
        for row in reader:
            title = row.get('title')
            ingredients = row.get('ingredients')
            instructions = row.get('instructions')
            cat = rule_classify(title, ingredients, instructions)
            if cat:
                samples_for_ml.append({'text': normalize(' '.join([title or '', ingredients or '', instructions or ''])), 'label': cat})
            if len(samples_for_ml) >= 2000:
                break

    model = try_sklearn_fallback(samples_for_ml)
    if model:
        for u in unknowns:
            pred = model.predict([u['text']])[0]
            exported.append({'title': u['title'], 'category': pred, 'url': u['url']})
        print(f"ML assigned: {len(unknowns)}")
    else:
        # label unknowns as 'onbekend'
        for u in unknowns:
            exported.append({'title': u['title'], 'category': 'onbekend', 'url': u['url']})

    # write main output CSV
    with open(output_path, 'w', newline='', encoding='utf-8') as outfh:
        writer = csv.DictWriter(outfh, fieldnames=['title', 'category', 'url'])
        writer.writeheader()
        for r in exported:
            writer.writerow(r)

    # optionally write per-category CSVs
    if per_category:
        by_cat = {}
        for r in exported:
            by_cat.setdefault(r['category'], []).append(r)
        for cat, rows in by_cat.items():
            safe_name = re.sub(r"[^a-z0-9_-]", "_", cat.lower())
            cat_path = os.path.join(EXPORT_DIR, f"{safe_name}.csv")
            with open(cat_path, 'w', newline='', encoding='utf-8') as cfh:
                writer = csv.DictWriter(cfh, fieldnames=['title', 'category', 'url'])
                writer.writeheader()
                for r in rows:
                    writer.writerow(r)
        print(f"Wrote {len(by_cat)} per-category CSVs into {EXPORT_DIR}")

    print(f"Wrote {len(exported)} rows to {output_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', default=DEFAULT_INPUT)
    ap.add_argument('--output', default=os.path.join(EXPORT_DIR, 'classified_recipes.csv'))
    ap.add_argument('--limit', type=int, default=None)
    ap.add_argument('--per-category', action='store_true', help='Also write one CSV per category into exports/')
    ap.add_argument('--force-ml-fraction', type=float, default=0.0, help='For testing: randomly hide this fraction of rule-labeled items to force ML fallback (0.0-1.0)')
    args = ap.parse_args()
    classify_file(
        args.input,
        args.output,
        limit=args.limit,
        per_category=args.per_category,
        force_ml_fraction=args.force_ml_fraction,
    )


if __name__ == '__main__':
    main()
