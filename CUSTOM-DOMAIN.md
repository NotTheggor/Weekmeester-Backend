# WeekMeester.nl Domain Configuration

## Domain Structure Planning

### 🌐 Suggested Setup:
- **Frontend:** `https://weekmeester.nl` (hoofdsite)
- **Backend API:** `https://api.weekmeester.nl` (API endpoints)
- **Alternative:** `https://backend.weekmeester.nl`

## Railway Custom Domain Setup

### Stap 1: Deploy eerst naar Railway
1. Deploy zoals normaal naar Railway URL
2. Test dat alles werkt op `https://weekmenu-production.up.railway.app`

### Stap 2: Domain configureren
1. **Railway Dashboard** → je project → **Settings** → **Domains**
2. **Add Custom Domain:** `api.weekmeester.nl`
3. Railway geeft je DNS instructies

### Stap 3: DNS Records instellen (bij je domain provider)
```
# Voor api.weekmeester.nl
Type: CNAME
Name: api
Value: weekmenu-production.up.railway.app

# Voor hoofddomain (optioneel)
Type: A
Name: @
Value: (Railway IP - krijg je in dashboard)
```

### Stap 4: SSL Certificaat
- **Automatisch!** Railway configureert Let's Encrypt voor je custom domain
- Wacht 5-15 minuten na DNS configuratie
- `https://api.weekmeester.nl` wordt automatisch actief

## Domain Provider Opties

### Nederlandse providers:
- **TransIP** (Nederlandse provider)
- **Hostnet** 
- **Versio**

### Internationale providers:
- **Namecheap** (goedkoop)
- **Cloudflare** (gratis DNS + proxy)
- **Google Domains**

## DNS Configuratievoorbeeld:

```dns
# Railway backend
api.weekmeester.nl → CNAME → weekmenu-production.up.railway.app

# Netlify frontend  
www.weekmeester.nl → CNAME → clever-app-123.netlify.app
weekmeester.nl → A → 75.2.60.5 (Netlify IP)
```

## Security Benefits:
- ✅ Custom domain met Let's Encrypt SSL
- ✅ Professionele URLs
- ✅ Eigen branding
- ✅ HTTPS garantie voor PWA

## Kosten:
- **Railway:** Gratis (custom domain included)
- **Domain:** €8-15/jaar voor .nl domain
- **SSL:** Gratis via Let's Encrypt
- **Total:** Alleen domain kosten!