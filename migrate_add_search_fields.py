#!/usr/bin/env python3
"""Migration: add category, prep_time, difficulty to dishes table (SQLite safe migration)."""
import sqlite3
import os
import shutil

DB = os.path.join(os.path.dirname(__file__), 'weekmenu.db')

def backup_db():
    bak = DB + '.search.bak'
    shutil.copy2(DB, bak)
    print('Backup written to', bak)

def migrate():
    if not os.path.exists(DB):
        print('DB not found')
        return
    backup_db()
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # Check if columns exist
    cur.execute("PRAGMA table_info(dishes)")
    cols = [r[1] for r in cur.fetchall()]
    if 'category' in cols and 'prep_time' in cols and 'difficulty' in cols:
        print('Columns already exist, nothing to do')
        return

    # Create new table with the extra columns
    cur.execute('''CREATE TABLE dishes_new (
        id INTEGER PRIMARY KEY,
        name TEXT UNIQUE,
        description TEXT,
        ingredients TEXT,
        servings INTEGER,
        created_at DATETIME,
        updated_at DATETIME,
        views INTEGER DEFAULT 0,
        likes INTEGER DEFAULT 0,
        category TEXT,
        prep_time INTEGER,
        difficulty TEXT
    )''')

    # Copy existing data
    existing_cols = [c for c in ['id','name','description','ingredients','servings','created_at','updated_at','views','likes'] if c in cols]
    sel = ','.join(existing_cols)
    cur.execute(f"INSERT INTO dishes_new ({sel}) SELECT {sel} FROM dishes")

    cur.execute('DROP TABLE dishes')
    cur.execute('ALTER TABLE dishes_new RENAME TO dishes')
    conn.commit()
    conn.close()
    print('Migration completed')

if __name__ == '__main__':
    migrate()
