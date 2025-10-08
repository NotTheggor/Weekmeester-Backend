#!/usr/bin/env python3
import sqlite3, os
DB = os.path.join(os.path.dirname(__file__), 'weekmenu.db')
if not os.path.exists(DB):
    print('DB not found:', DB)
    raise SystemExit(1)
conn = sqlite3.connect(DB)
cur = conn.cursor()
print('Feedback rows:')
for r in cur.execute('SELECT id, recipe_id, old_classification, new_classification, created_at FROM feedback ORDER BY created_at DESC').fetchall():
    print(r)
print('\nCategoryKeyword rows:')
for r in cur.execute('SELECT id, category, keyword, weight FROM category_keywords ORDER BY id DESC').fetchall():
    print(r)
conn.close()
