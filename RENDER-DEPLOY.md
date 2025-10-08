# 🚀 Render Deployment - Altijd Gratis!

## Render vs Railway:
- ✅ **Render:** Geen account limits, altijd gratis voor kleine apps
- ❌ **Railway:** Account verification/upgrade nodig

## Stappen voor Render Deployment:

### 1. Account Aanmaken
- Ga naar: [render.com](https://render.com)
- **Sign Up** (gratis, geen credit card nodig)
- **Connect GitHub** (optioneel)

### 2. Web Service Aanmaken
- **"New"** → **"Web Service"**
- **"Build and deploy from a Git repository"**
- **Connect Repository** of **Public Git Repository**

### 3. Manual Upload Alternative
Als geen GitHub:
- **"Deploy from Git"** → **"Public Repository"**
- Of via Render dashboard file upload

### 4. Configuration:
```
Name: weekmeester-api
Runtime: Python 3
Build Command: pip install -r requirements.txt
Start Command: uvicorn main:app --host 0.0.0.0 --port $PORT
Auto-Deploy: Yes
```

### 5. Resultaat:
- **HTTPS URL:** `https://weekmeester-api.onrender.com`
- **Custom Domain:** Mogelijk met `api.weekmeester.nl`
- **Gratis SSL:** Automatisch via Let's Encrypt

## Voordelen Render:
- ✅ **Geen account verificatie** nodig
- ✅ **Altijd gratis** voor kleine apps
- ✅ **Custom domains** met gratis SSL
- ✅ **Auto HTTPS** 
- ✅ **Continuous deployment**
- ✅ **European data centers**

## Files Ready:
- ✅ `main.py` - FastAPI app
- ✅ `requirements.txt` - Dependencies
- ✅ `Procfile` - Start command (Railway format, werkt ook voor Render)
- ✅ All backend files ready to go!