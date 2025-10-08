"""
Safe SQLite migration: add `approved` and `votes` columns to `category_keywords`.
This script creates a backup of the DB, then creates a new table, copies data and preserves existing rows as approved=True
so current behaviour doesn't regress. Run once.
"""
import shutil
import sqlite3
from pathlib import Path

DB = Path(__file__).parent / 'weekmenu.db'
BACKUP = DB.with_suffix('.keyword_approval.bak')

if not DB.exists():
    print("DB not found at", DB)
    raise SystemExit(1)

print("Backing up DB to", BACKUP)
shutil.copy2(DB, BACKUP)

conn = sqlite3.connect(str(DB))
cur = conn.cursor()

# Create new table with extra columns if it doesn't exist
cur.execute('''
CREATE TABLE IF NOT EXISTS category_keywords_new (
    id INTEGER PRIMARY KEY,
    category VARCHAR(100),
    keyword VARCHAR(200),
    weight INTEGER DEFAULT 1,
    approved BOOLEAN DEFAULT 0,
    votes INTEGER DEFAULT 0
);
''')

# Copy existing rows into new table, marking them approved (back-compat)
cur.execute('SELECT id, category, keyword, weight FROM category_keywords')
rows = cur.fetchall()
for r in rows:
    cur.execute('INSERT OR REPLACE INTO category_keywords_new (id, category, keyword, weight, approved, votes) VALUES (?, ?, ?, ?, ?, ?)',
                (r[0], r[1], r[2], r[3] or 1, 1, 1))

conn.commit()

# Drop old table and rename new
cur.execute('DROP TABLE IF EXISTS category_keywords')
cur.execute('ALTER TABLE category_keywords_new RENAME TO category_keywords')
conn.commit()
conn.close()

print('Migration completed. Original DB backed up at', BACKUP)
