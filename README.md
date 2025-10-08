# Weekmenu App — local developer notes

Quick steps to run locally (development):

1. Create and activate virtualenv (example):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Run migrations (SQLite):

```powershell
python migrate_add_keyword_approval.py
```

3. Start the backend (dev):

```powershell
& .venv\Scripts\python.exe -m uvicorn main:app --port 8002
```

4. Run the frontend (separate terminal):

```powershell
cd ..\Frontend
npm start
```

Useful scripts:

- `frontend_feedback_simulator.py` — posts a sample recipe and sends feedback to test the flow.
- `promote_keywords.py` — promotes keywords with votes >= KEYWORD_PROMOTION_THRESHOLD (can run from Task Scheduler/cron).
- `stats_report.py` — writes stats JSON/CSV to `App/exports/`.

Files added recently:

- `migrate_add_keyword_approval.py` — migration to add approval/votes columns to keywords.
- `promote_keywords.py` — promotion utility.
- `README_API.md` — API quick reference.
- `DEPLOYMENT.md` — production checklist.
Weekmenu App - quick usage

This folder contains utility scripts for the Weekmenu project.

Prerequisites
- Python 3.11+ and a virtual environment. Activate your project's venv before running commands.
- Install dependencies listed in `requirements.txt`:

```powershell
# from project App/ folder
C:/Users/tyamo/.virtualenvs/.venv-1/Scripts/python.exe -m pip install -r requirements.txt
```

Classifier (`classify_recipes.py`)
- Basic usage (writes `App/exports/classified_recipes.csv`):

```powershell
C:/Users/tyamo/.virtualenvs/.venv-1/Scripts/python.exe classify_recipes.py --input datasets_nl\leukerecepten_recepten.csv --output exports\classified_recipes.csv --limit 1000
```

- Write one CSV per category:

```powershell
C:/Users/tyamo/.virtualenvs/.venv-1/Scripts/python.exe classify_recipes.py --per-category --output exports\classified_percat.csv --limit 1000
```

- Force ML fallback for testing (randomly hide fraction of rule-labeled items):

```powershell
# force ~10% into ML fallback
C:/Users/tyamo/.virtualenvs/.venv-1/Scripts/python.exe classify_recipes.py --per-category --force-ml-fraction 0.1 --limit 500
```

Notes:
- The script uses a rule-based keyword matcher first. If scikit-learn is installed and there are unknown items, it trains a TF-IDF + Naive Bayes model on rule-labeled samples and predicts labels for unknowns.
- `requirements.txt` now includes `scikit-learn`.

Backup script (`backup_db.py`)
- Create a timestamped backup (gzip compressed):

```powershell
C:/Users/tyamo/.virtualenvs/.venv-1/Scripts/python.exe backup_db.py --db weekmenu.db --dest backups --compress --keep 5
```

Contact
- If you want me to run a full classification on the entire dataset (~156k rows) or schedule periodic backups, tell me and I will run it and report progress/output files.

Categories used by the classifier
---------------------------------

The classifier now uses the following categories (emoji = visual guide):

- 🥣 ontbijt
- 🥪 lunch
- 🍽️ hoofdgerecht
- 🍰 nagerecht
- 🍏 tussendoortje
- 🍕 avondeten
- 🧁 gebak
- 🥗 voorgerecht
- 🍹 drankjes
- 🥬 bijgerecht
- 🧃 ontspanningshapje
- 🥘 vegetarisch
- 🌱 veganistisch
- 🧒 kindvriendelijk

If you want the category labels adjusted (different canonical names or additional synonyms), tell me and I'll update the keyword lists.
