import sqlite3
import os

# Check if database exists
db_path = 'weekmenu.db'
if os.path.exists(db_path):
    print(f"✅ Database found: {db_path}")
    
    # Connect and check contents
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get all tables
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = cursor.fetchall()
    print(f"📊 Tables: {[table[0] for table in tables]}")
    
    # Check dishes count
    try:
        cursor.execute("SELECT COUNT(*) FROM dishes")
        count = cursor.fetchone()[0]
        print(f"🍽️  Aantal dishes: {count}")
        
        # Show first 5 dishes if any
        if count > 0:
            cursor.execute("SELECT id, name FROM dishes LIMIT 5")
            dishes = cursor.fetchall()
            print("📝 Eerste 5 dishes:")
            for dish in dishes:
                print(f"   - {dish[0]}: {dish[1]}")
    except Exception as e:
        print(f"❌ Error checking dishes: {e}")
    
    conn.close()
else:
    print(f"❌ Database not found: {db_path}")