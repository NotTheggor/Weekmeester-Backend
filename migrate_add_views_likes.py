#!/usr/bin/env python3
"""SQLite migration: add views and likes integer columns to dishes and recipes.

This script performs a safe ALTER by creating a new table with the extra columns,
copying data, dropping the old table and renaming the new table. Backup is created.
"""
import sqlite3
import os
import shutil

DB = os.path.join(os.path.dirname(__file__), 'weekmenu.db')


def backup_db():
    bak = DB + '.bak'
    shutil.copy2(DB, bak)
    print('Backup written to', bak)


def column_exists(conn, table, column):
    cur = conn.execute(f"PRAGMA table_info({table})")
    cols = [r[1] for r in cur.fetchall()]
    return column in cols


def migrate_table(conn, table, create_sql, select_cols):
    cur = conn.cursor()
    print('Migrating', table)
    if column_exists(conn, table, 'views') and column_exists(conn, table, 'likes'):
        print(' - already has views/likes, skipping')
        return

    temp = table + '_new'
    cur.execute(f"{create_sql}")
    # copy columns that exist
    cols = [c for c in select_cols if column_exists(conn, table, c)]
    cols_sql = ','.join(cols)
    cur.execute(f"INSERT INTO {temp} ({cols_sql}) SELECT {cols_sql} FROM {table}")
    cur.execute(f"DROP TABLE {table}")
    cur.execute(f"ALTER TABLE {temp} RENAME TO {table}")
    conn.commit()
    print(' - migrated', table)


def main():
    if not os.path.exists(DB):
        print('DB not found at', DB)
        return
    backup_db()
    conn = sqlite3.connect(DB)

    # Migrate dishes
    create_dishes = '''CREATE TABLE dishes_new (
        id INTEGER PRIMARY KEY,
        name TEXT UNIQUE,
        description TEXT,
        ingredients TEXT,
        servings INTEGER,
        created_at DATETIME,
        updated_at DATETIME,
        views INTEGER DEFAULT 0,
        likes INTEGER DEFAULT 0
    )'''
    migrate_table(conn, 'dishes', create_dishes, ['id','name','description','ingredients','servings','created_at','updated_at'])

    # Migrate recipes
    create_recipes = '''CREATE TABLE recipes_new (
        id INTEGER PRIMARY KEY,
        original_text TEXT NOT NULL,
        classification TEXT,
        user_id INTEGER,
        created_at DATETIME,
        views INTEGER DEFAULT 0,
        likes INTEGER DEFAULT 0
    )'''
    migrate_table(conn, 'recipes', create_recipes, ['id','original_text','classification','user_id','created_at'])

    conn.close()
    print('Migration completed')


if __name__ == '__main__':
    main()
