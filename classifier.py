import re
from collections import Counter
from datetime import datetime
from typing import Optional

from database import SessionLocal
from models import CategoryKeyword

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


def normalize(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.lower())


def rule_classify_text(text: str):
    t = normalize(text)
    scores = Counter()
    # prefer DB-driven keywords if present
    db = SessionLocal()
    try:
        # Only use approved keywords for scoring
        rows = db.query(CategoryKeyword.category, CategoryKeyword.keyword, CategoryKeyword.weight, CategoryKeyword.approved).all()
        approved_rows = [r for r in rows if getattr(r, 'approved', True) or r[3]]
        if approved_rows:
            kwmap = {}
            for cat, kw, weight, approved in approved_rows:
                if not approved:
                    continue
                kwmap.setdefault(cat, []).append((kw, weight))
            for cat, kws in kwmap.items():
                for kw, weight in kws:
                    if kw in t:
                        scores[cat] += weight
        else:
            for cat, kws in KEYWORDS.items():
                for kw in kws:
                    if kw in t:
                        scores[cat] += 1
    finally:
        db.close()
    if not scores:
        return None
    return scores.most_common(1)[0][0]


def is_recept(text: str) -> bool:
    """Ruwe heuristiek: als tekst voldoende woorden bevat en bevat woorden die vaak in recepten voorkomen."""
    t = normalize(text)
    if not t:
        return False
    # if contains ingredient-like separators or words
    cues = ["g" , "gram", "ml", "bakje", "snuf", "eetlepel", "theelepel", "oven", "minuten", "ongeveer", "snipper", "snij"]
    score = 0
    for c in cues:
        if c in t:
            score += 1
    # if it has many lines or digits it's likely a recipe
    lines = t.count('\n')
    digits = sum(ch.isdigit() for ch in t)
    if lines >= 2 or digits > 5 or score >= 1:
        return True
    # fallback: long text likely recipe
    return len(t.split()) > 15


def classificeer_maaltijd(text: str):
    # Try rule-based
    cat = rule_classify_text(text)
    return cat or "onbekend"


def add_keyword_feedback(category: str, keyword: str, weight: int = 1) -> Optional[int]:
    """Record feedback: add or bump a keyword in the DB. Returns the new id."""
    db = SessionLocal()
    try:
        # check if exists
        existing = db.query(CategoryKeyword).filter(CategoryKeyword.category == category, CategoryKeyword.keyword == keyword).first()
        PROMOTION_THRESHOLD = 3  # votes required to auto-approve
        if existing:
            existing.weight = (existing.weight or 0) + weight
            existing.votes = (existing.votes or 0) + 1
            # auto-approve when enough votes
            if (existing.votes or 0) >= PROMOTION_THRESHOLD:
                existing.approved = True
            db.commit()
            return existing.id
        # create unapproved keyword with 1 vote
        kv = CategoryKeyword(category=category, keyword=keyword, weight=weight, approved=False, votes=1)
        db.add(kv)
        db.commit()
        db.refresh(kv)
        # If threshold is 1, approve immediately
        if kv.votes >= PROMOTION_THRESHOLD:
            kv.approved = True
            db.commit()
        return kv.id
    except Exception:
        db.rollback()
        return None
    finally:
        db.close()


if __name__ == "__main__":
    sample = "2 eieren, 200g bloem, 1 tl zout\nMeng alles en bak 10 minuten in de oven"
    print(is_recept(sample), classificeer_maaltijd(sample), datetime.now())
