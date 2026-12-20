# Prateekkevlog (`@prateekkevlog`) — Full-Stack Website

Official full-stack vlogging website & analytics platform for **Prateek Pathak** (`@prateekkevlog`, Jaunpur, UP · VBSPU).

## Stack (Zero External Dependencies!)
- **Backend**: Python 3 (`server.py` — `ThreadingHTTPServer`, REST API, PBKDF2-SHA256 auth, HMAC-SHA256 HttpOnly sessions, rate limiting, security headers, strict static allowlist)
- **Database**: SQLite (`data/prateekkevlog.db`, WAL mode, parameterized queries)
- **Frontend**: Responsive HTML5 + CSS3 + Vanilla JS (`index.html`, `admin.html`, interactive SVG area growth chart, official live Instagram embed)

## Run Locally (1 Command)
```bash
cd /Users/karteekm/.gemini/antigravity/scratch/prateekkevlog-website
python3 server.py
```
- Public website: `http://localhost:8000/`
- Admin dashboard: `http://localhost:8000/admin`
- First-run admin login credentials are printed in the terminal and saved to `data/.admin_credentials.txt` (gitignored). Change your password after first login inside **Admin → Profile, API & Password**.

## Free Live Deployment (Render / Railway)
1. Push this folder to a **GitHub** repo (`.gitignore` already excludes `data/` and `.env`!).
2. On [render.com](https://render.com) → **New → Blueprint** (or **Web Service**) → select the repo.
   - `render.yaml` & `Procfile` are already included!
3. Set environment variables:
   - `ADMIN_EMAIL` = `karteekpathak@gmail.com`
   - `ADMIN_PASSWORD` = your strong password
   - `COOKIE_SECURE` = `true`
   - `IG_USER_ID` & `IG_ACCESS_TOKEN` (official Meta Graph API — required for automatic views/reach/likes sync, see below).
4. Render gives you a free live `https://prateekkevlog.onrender.com` link to put in your Instagram bio!


## Instagram Auto-Sync Setup (Views / Reach / Likes khud update honge)

Bina is setup ke site sirf purane saved numbers dikhayegi — Instagram ke
private views/reach/likes koi bhi website bina official API ke nahi le sakti.
Account **Creator/Business** hona chahiye (`@prateekkevlog` already hai).
Facebook Page ki zaroorat nahi hai.

1. [developers.facebook.com](https://developers.facebook.com/apps/) par jaakar
   **Create App** karein (apne hi Facebook account se).
2. App dashboard me **Instagram → API setup with Instagram login** kholein.
3. **Add Instagram account** se `@prateekkevlog` jodein aur login karke
   permission dein. Agar "Instagram tester" invite aaye to Instagram app →
   Settings → Apps and websites → Tester invites me **Accept** karein.
4. Permissions me `instagram_business_basic` ke saath
   **`instagram_business_manage_insights`** zaroor add karein (views/reach
   isi se aate hain).
5. Wahi page par **Generate access token** dabayein. Jo token mile wo
   long-lived hota hai (60 din). Page par dikhne wala **Instagram account ID**
   hi aapka `IG_USER_ID` hai.
6. Render dashboard → apni service → **Environment** me do variables add karein:
   - `IG_USER_ID` = upar wala account ID
   - `IG_ACCESS_TOKEN` = generated token
   Phir **Save** karein — Render khud redeploy karega.
7. Deploy ke ~1 minute baad site kholein: followers, har reel ke views/reach/
   likes aur total numbers khud aa jayenge. Uske baad site **har ghante
   auto-sync** karegi aur token ko khud refresh bhi kar legi, isliye 60 din
   baad bhi sync band nahi hoga.

Token kabhi GitHub par commit na karein aur kisi ko chat me na bhejein —
sirf Render Environment (ya Admin Dashboard ke API form) me daalein.

### Notes
- Sync status Admin → **Profile, API & Password** tab me dikhta hai
  (last sync time / error).
- Render free tier par database file redeploy par reset ho sakti hai; site
  start hote hi auto-sync real numbers wapas le aata hai. Growth graph ka
  purana history reset ho sakta hai — permanent history ke liye paid
  persistent disk ya external Postgres lagega.
- Cadence badalna ho to `IG_SYNC_INTERVAL_SECONDS` set karein (default 3600).
