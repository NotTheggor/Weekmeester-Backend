# WeekMeester Backend - GitHub Ready

## Files voor GitHub Repository:

### ✅ Core Application:
- `main.py` - FastAPI application
- `requirements.txt` - Python dependencies
- `database.py` - Database connection
- `models.py` - Database models

### ✅ Deployment Configuration:
- `Procfile` - Start command (Render/Railway compatible)
- `railway.json` - Railway config (backup)
- `RENDER-DEPLOY.md` - Render instructions

### ✅ Data & Utils:
- `weekmenu.db` - SQLite database
- `ingredient_utils.py` - Helper functions
- `classifier.py` - Recipe classification
- All other `.py` files

### ❌ Exclude from GitHub:
- `__pycache__/` - Python cache
- `datasets_nl/` - Large dataset files
- `Desktop/` - Unrelated files
- `.env` files (if any)

## GitHub Repository Setup:

### Option A: GitHub Desktop (Recommended)
1. Download GitHub Desktop
2. Add existing repository
3. Publish to GitHub

### Option B: Manual Upload
1. Create new repo on github.com
2. Upload files via web interface
3. Ready for Render deployment

### Option C: Git CLI (if available)
```bash
git init
git add .
git commit -m "Initial WeekMeester backend"
git branch -M main
git remote add origin https://github.com/username/weekmeester-backend.git
git push -u origin main
```

## Render Deployment:
After GitHub setup:
- Connect Render to GitHub repo
- Auto-deploy on every push
- HTTPS URL: `https://weekmeester-backend.onrender.com`