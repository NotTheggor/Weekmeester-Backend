"""
Promote keywords that have reached the configured votes threshold.
Run periodically (cron/Task Scheduler) or manually.
"""
from database import SessionLocal
from models import CategoryKeyword
import os

PROMOTION_THRESHOLD = int(os.environ.get('KEYWORD_PROMOTION_THRESHOLD', '3'))

def promote():
    db = SessionLocal()
    try:
        rows = db.query(CategoryKeyword).filter(CategoryKeyword.votes >= PROMOTION_THRESHOLD, CategoryKeyword.approved == False).all()
        for r in rows:
            print(f"Promoting keyword id={r.id} '{r.keyword}' for category '{r.category}' (votes={r.votes})")
            r.approved = True
        db.commit()
        print(f"Promoted {len(rows)} keywords")
    finally:
        db.close()

if __name__ == '__main__':
    promote()
