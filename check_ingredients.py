import sqlite3

conn = sqlite3.connect('weekmenu.db')
cursor = conn.cursor()

# Zoek naar goulash
cursor.execute('SELECT name, ingredients FROM dishes WHERE name LIKE "%Goulash%" LIMIT 1')
result = cursor.fetchone()

if result:
    print('Dish:', result[0])
    print('\nIngredients (raw):')
    print(repr(result[1]))
    
    print('\nIngredients (lines):')
    lines = result[1].split('\n')
    print(f'Total lines: {len(lines)}')
    
    for i, line in enumerate(lines[:25]):  # Eerste 25 regels
        print(f'{i:2}: {repr(line)}')

conn.close()