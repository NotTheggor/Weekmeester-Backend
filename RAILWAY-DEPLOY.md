# Railway Manual Deployment Instructions

## Option A: Railway CLI (Recommended)

### Install Railway CLI
```powershell
# Install via npm (if you have Node.js)
npm install -g @railway/cli

# Or download from: https://railway.app/cli
```

### Deploy with CLI
```powershell
# Navigate to App directory
cd "C:\Users\tyamo\Desktop\Weekmenu\App"

# Login to Railway
railway login

# Initialize project
railway init

# Deploy
railway up
```

## Option B: GitHub Integration (Alternative)

### If you want to use GitHub:
1. Install Git: https://git-scm.com/download/win
2. Create GitHub repository
3. Push code to GitHub
4. Connect GitHub to Railway

## Option C: Direct File Upload

### Create deployment package:
1. **Zip the App folder contents**
2. **Upload via Railway dashboard**
3. **Configure build settings**

---

## Files Ready for Deployment:

✅ `main.py` - FastAPI app with HTTPS support
✅ `requirements.txt` - Python dependencies  
✅ `Procfile` - Start command for Railway
✅ `railway.json` - Railway configuration
✅ `CUSTOM-DOMAIN.md` - Domain setup instructions

## Railway will automatically:
- ✅ Detect Python project
- ✅ Install requirements.txt
- ✅ Run via Procfile
- ✅ Provide HTTPS URL
- ✅ Enable custom domain support

## Next Steps After Deployment:
1. **Copy Railway URL** (e.g., https://weekmenu-production.up.railway.app)
2. **Test API endpoints**
3. **Configure custom domain** (api.weekmeester.nl)
4. **Update frontend** to use production API