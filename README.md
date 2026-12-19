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
   - Optional: `IG_USER_ID` & `IG_ACCESS_TOKEN` (official Meta Graph API for automatic live sync).
4. Render gives you a free live `https://prateekkevlog.onrender.com` link to put in your Instagram bio!
