#!/usr/bin/env python3
"""Generate statistics reports and write CSV/JSON into exports/"""
import os
import csv
import json
from collections import Counter
from datetime import datetime

BASE = os.path.dirname(__file__)
EXPORT_DIR = os.path.join(BASE, "exports")
os.makedirs(EXPORT_DIR, exist_ok=True)

from database import SessionLocal
from models import Recipe, Dish, WeekPlanItem
from ingredient_utils import canonicalize_ingredient
from sqlalchemy.sql import func


def gather_stats(limit_top=50):
    db = SessionLocal()
    try:
        # categories
        cats = db.query(Recipe.classification, func.count(Recipe.id)).group_by(Recipe.classification).all()
        categories = {c or 'onbekend': n for c, n in cats}

        # ingredients
        ing_counter = Counter()
        for d in db.query(Dish).all():
            if not d.ingredients:
                continue
            for line in d.ingredients.split('\n'):
                ing = canonicalize_ingredient(line)
                if not ing:
                    continue
                ing_counter[ing] += 1

        top_ingredients = ing_counter.most_common(limit_top)

        # popular dishes by weekplan references
        popular = []
        try:
            from sqlalchemy import func as sa_func
            q = db.query(Dish.id, Dish.name, sa_func.count(WeekPlanItem.id).label('uses'))\
                .outerjoin(WeekPlanItem, WeekPlanItem.dish_id == Dish.id)\
                .group_by(Dish.id)\
                .order_by(sa_func.count(WeekPlanItem.id).desc())\
                .limit(50)
            for did, name, uses in q:
                popular.append({'dish_id': did, 'name': name, 'uses': uses})
        except Exception:
            popular = []

        # timeline
        timeline = []
        try:
            rows = db.query(func.strftime('%Y-%m-%d', Recipe.created_at), func.count(Recipe.id)).group_by(func.strftime('%Y-%m-%d', Recipe.created_at)).order_by(func.strftime('%Y-%m-%d', Recipe.created_at)).all()
            for day, cnt in rows:
                timeline.append({'date': day, 'count': cnt})
        except Exception:
            timeline = []

        return {
            'categories': categories,
            'top_ingredients': [{'ingredient': k, 'count': v} for k, v in top_ingredients],
            'popular_dishes': popular,
            'timeline': timeline
        }
    finally:
        db.close()


def write_reports(stats):
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    # write JSON
    out_json = os.path.join(EXPORT_DIR, f'stats_{ts}.json')
    with open(out_json, 'w', encoding='utf-8') as fh:
        json.dump(stats, fh, ensure_ascii=False, indent=2)

    # write CSVs
    cat_csv = os.path.join(EXPORT_DIR, f'stats_categories_{ts}.csv')
    with open(cat_csv, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['category', 'count'])
        for k, v in stats['categories'].items():
            w.writerow([k, v])

    ing_csv = os.path.join(EXPORT_DIR, f'stats_ingredients_{ts}.csv')
    with open(ing_csv, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['ingredient', 'count'])
        for i in stats['top_ingredients']:
            w.writerow([i['ingredient'], i['count']])

    popular_csv = os.path.join(EXPORT_DIR, f'stats_popular_{ts}.csv')
    with open(popular_csv, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['dish_id', 'name', 'uses'])
        for p in stats['popular_dishes']:
            w.writerow([p.get('dish_id'), p.get('name'), p.get('uses')])

    timeline_csv = os.path.join(EXPORT_DIR, f'stats_timeline_{ts}.csv')
    with open(timeline_csv, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['date', 'count'])
        for t in stats['timeline']:
            w.writerow([t['date'], t['count']])

    return [out_json, cat_csv, ing_csv, popular_csv, timeline_csv]


if __name__ == '__main__':
    stats = gather_stats()
    files = write_reports(stats)
    print('Wrote stats files:')
    for f in files:
        print(' -', f)
