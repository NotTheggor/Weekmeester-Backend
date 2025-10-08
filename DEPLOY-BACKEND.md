# WeekMenu Backend Deployment Guide

## Railway Deployment (Gratis tier + Automatische HTTPS)

### 🔒 Let's Encrypt HTTPS - AUTOMATISCH!
**Railway en Render hebben Let's Encrypt automatisch ingebouwd:**
- ✅ Gratis SSL certificaten
- ✅ Automatische vernieuwing  
- ✅ Geen configuratie nodig
- ✅ Wordt binnen 5 minuten actief

### Stap 1: Account maken
1. Ga naar [railway.app](https://railway.app)
2. Sign up met GitHub account
3. Klik "New Project" → "Deploy from GitHub repo"

### Stap 2: Repository connecten
1. Connect je GitHub account
2. Selecteer de WeekMenu repository
3. Kies de `/App` folder als root directory

### Stap 3: Environment configuratie
Railway detecteert automatisch Python en gebruikt:
- `requirements.txt` voor dependencies
- `Procfile` voor start command  
- `railway.json` voor deployment config
- **HTTPS wordt automatisch geconfigureerd!**

### Stap 4: Deploy & HTTPS activatie
1. Railway start automatisch deployment
2. **HTTPS URL beschikbaar:** `https://weekmenu-backend-production.up.railway.app`
3. Test de API: `https://jouw-url.railway.app/` (let op HTTPS!)
4. Test auth endpoint: `https://jouw-url.railway.app/auth/me`

### Security Features toegevoegd:
- ✅ HTTPS Security Headers
- ✅ Strict Transport Security (HSTS)
- ✅ Content Security Policy headers
- ✅ XSS Protection
- ✅ Trusted Host middleware

### Alternative: Render (Ook gratis HTTPS)

1. Ga naar [render.com](https://render.com)
2. "New" → "Web Service"
3. Connect GitHub repo
4. Settings:
   - Root Directory: `App`
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - Python Version: 3.9+
5. **HTTPS automatisch actief!**

## Na deployment:

### ✅ Je krijgt een HTTPS URL zoals:
- Railway: `https://weekmenu-production.up.railway.app`
- Render: `https://weekmenu-backend.onrender.com`

### ✅ Test endpoints:
```bash
# Health check
curl https://jouw-url/

# Auth test  
curl https://jouw-url/auth/me

# Login test
curl -X POST https://jouw-url/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"test123"}'
```

### ✅ Frontend connecten:
1. **Kopieer de HTTPS URL**
2. **Update frontend** met nieuwe API URL
3. **PWA werkt nu perfect** (HTTPS vereist!)

## Let's Encrypt Details:

### 🔒 Wat gebeurt er automatisch:
- SSL certificaat wordt uitgegeven door Let's Encrypt
- Automatische vernieuwing elke 90 dagen
- HTTP → HTTPS redirect wordt geconfigureerd
- Security headers worden toegevoegd

### 🛡️ Security Features:
- **HSTS**: Forceert HTTPS voor alle toekomstige requests
- **CSP Headers**: Beschermt tegen XSS aanvallen
- **X-Frame-Options**: Voorkomt clickjacking
- **Trusted Hosts**: Alleen toegestane domains

## Troubleshooting HTTPS:

### SSL Certificate Issues:
- Wacht 5-10 minuten na deployment
- Railway/Render configureren automatisch
- Check status in dashboard

### Mixed Content:
- Frontend moet ook HTTPS gebruiken
- Netlify geeft automatisch HTTPS voor frontend

### CORS & HTTPS:
- Al geconfigureerd voor alle origins
- HTTPS-to-HTTPS requests werken perfect

## Files voor HTTPS deployment:
- `railway.json` - Railway configuratie
- `Procfile` - Start command
- `main.py` - Security headers & HTTPS detectie
- `requirements.txt` - Dependencies