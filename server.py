#!/usr/bin/env python3
"""Production-grade zero-dependency Full-Stack Server for Prateekkevlog (@prateekkevlog).

Run:
    python3 server.py

Serves:
    - Public website:  http://localhost:8000/
    - Admin dashboard: http://localhost:8000/admin
    - REST API:        http://localhost:8000/api/*
"""

import csv
import html as html_lib
import io
import json
import mimetypes
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from datetime import date
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend import auth, config, db, instagram_sync

# Simple sliding-window in-memory rate limiter
_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: Dict[str, deque] = defaultdict(deque)

ALLOWED_STATIC_ROOTS = {"assets", "css", "js"}
ALLOWED_STATIC_FILES = {"index.html", "admin.html", "portfolio.html", "manifest.json", "sw.js"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def rate_limited(key: str, max_hits: int, window_sec: int) -> bool:
    now = time.time()
    with _RATE_LOCK:
        dq = _RATE_BUCKETS[key]
        while dq and dq[0] < now - window_sec:
            dq.popleft()
        if len(dq) >= max_hits:
            return True
        dq.append(now)
        return False


def _fetch_public_ig_stats(profile_url: str) -> Tuple[int, int, int]:
    """Read standard public Open Graph description (no login or bypass)."""
    parsed = urllib.parse.urlparse(profile_url)
    if parsed.scheme not in ("https", "http") or "instagram.com" not in parsed.netloc:
        raise ValueError("Invalid Instagram URL")
    req = urllib.request.Request(
        profile_url, headers={"User-Agent": "Mozilla/5.0 (compatible; prateekkevlog/1.0)"}
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            page = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        raise RuntimeError("Could not reach Instagram public page") from e
    if not page:
        raise RuntimeError("Could not reach Instagram public page")
    m = re.search(r'<meta\s+property="og:description"\s+content="([^"]+)"', page, re.I)
    if not m:
        raise ValueError("Public Instagram metadata unavailable right now")
    desc = html_lib.unescape(m.group(1))
    # Matches: "18 Followers, 12 Following, 4 Posts - ..."
    f_m = re.search(r"([\d,]+)\s+Followers", desc, re.I)
    fg_m = re.search(r"([\d,]+)\s+Following", desc, re.I)
    p_m = re.search(r"([\d,]+)\s+Posts", desc, re.I)
    if not (f_m and fg_m and p_m):
        raise ValueError("Could not parse public counts from Instagram OG tags")
    to_int = lambda s: int(s.replace(",", ""))
    return to_int(f_m.group(1)), to_int(p_m.group(1)), to_int(fg_m.group(1))


_THUMB_CACHE = {}
_THUMB_CACHE_LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = "PrateekkevlogServer/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {self.client_address[0]} {format % args}")

    # ---------- Helpers ----------
    def _security_headers(self, is_api: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        if is_api:
            self.send_header("Cache-Control", "no-store")

    def _send_json(self, code: int, data: Any, extra_cookies: Optional[list] = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers(is_api=True)
        for c in extra_cookies or []:
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > config.MAX_BODY_BYTES:
            raise ValueError("Payload too large")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON object expected")
        return data

    def _get_cookie(self, name: str) -> Optional[str]:
        raw = self.headers.get("Cookie", "")
        if not raw:
            return None
        jar = cookies.SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return None
        morsel = jar.get(name)
        return morsel.value if morsel else None

    def _make_cookie(self, name: str, value: str, max_age: int, http_only: bool = True) -> str:
        parts = [f"{name}={value}", "Path=/", f"Max-Age={max_age}", "SameSite=Lax"]
        if http_only:
            parts.append("HttpOnly")
        if config.COOKIE_SECURE:
            parts.append("Secure")
        return "; ".join(parts)

    def _get_visitor(self) -> Tuple[str, Optional[str]]:
        vid = self._get_cookie(config.VISITOR_COOKIE)
        new_cookie = None
        if not vid or len(vid) < 12:
            vid = secrets.token_hex(16)
            new_cookie = self._make_cookie(config.VISITOR_COOKIE, vid, 60 * 60 * 24 * 365, http_only=True)
        return auth.hash_visitor(vid), new_cookie

    def _require_admin(self) -> Optional[dict]:
        tok = self._get_cookie(config.SESSION_COOKIE)
        session = auth.verify_session_token(tok)
        if not session or session.get("role") != "admin":
            self._send_json(401, {"error": "Authentication required"})
            return None
        return session

    def _client_ip(self) -> str:
        fwd = self.headers.get("X-Forwarded-For", "")
        return (fwd.split(",")[0].strip() if fwd else self.client_address[0]) or "unknown"

    # ---------- Static Serving ----------
    def _serve_static(self, raw_path: str) -> None:
        if raw_path in ("/", ""):
            rel = "index.html"
        elif raw_path in ("/admin", "/admin/"):
            rel = "admin.html"
        elif raw_path in ("/portfolio", "/portfolio/"):
            rel = "portfolio.html"
        else:
            rel = raw_path.lstrip("/")

        # Strict allowlist: never expose backend/, data/, server.py, .env, etc.
        parts = Path(rel).parts
        if not parts or ".." in parts:
            self._send_json(404, {"error": "Not found"})
            return
        if len(parts) == 1 and parts[0] in ALLOWED_STATIC_FILES:
            target = (config.BASE_DIR / parts[0]).resolve()
        elif parts[0] in ALLOWED_STATIC_ROOTS:
            target = (config.BASE_DIR / rel).resolve()
        else:
            self._send_json(404, {"error": "Not found"})
            return

        if not str(target).startswith(str(config.BASE_DIR.resolve())) or not target.is_file():
            self._send_json(404, {"error": "Not found"})
            return

        mime, _ = mimetypes.guess_type(str(target))
        if not mime:
            mime = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{mime}; charset=utf-8" if mime.startswith(("text/", "application/javascript")) else mime)
        self.send_header("Content-Length", str(len(data)))
        self._security_headers(is_api=False)
        if parts[0] == "assets":
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    # ---------- HTTP Verbs ----------
    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        if path == "/api/health":
            return self._send_json(200, {"ok": True, "service": "prateekkevlog-api"})

        if path == "/api/site":
            if config.IG_AUTO_SYNC:
                instagram_sync.sync_if_stale()
            vhash, vcookie = self._get_visitor()
            payload = db.get_public_site_data(visitor_hash=vhash)
            return self._send_json(200, payload, extra_cookies=[vcookie] if vcookie else None)

        m_thumb = re.match(r"^/thumb/([A-Za-z0-9_-]+)$", path)
        if m_thumb:
            # Instagram CDN blocks hotlinking, so serve reel thumbnails
            # through our own domain. Try the synced thumbnail URL first,
            # then Instagram's public media endpoint for the permalink.
            vid = m_thumb.group(1)
            with _THUMB_CACHE_LOCK:
                cached = _THUMB_CACHE.get(vid)
            if cached:
                data, ctype = cached
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=86400, immutable")
                self._security_headers(is_api=False)
                self.end_headers()
                self.wfile.write(data)
                return
            if vid.isdigit():
                thumb_url, ig_url = db.get_video_thumbnail(int(vid))
            else:
                thumb_url, ig_url = db.get_thumbnail_by_code(vid)
            candidates = []
            host = urllib.parse.urlparse(thumb_url).netloc
            if thumb_url and (host.endswith("cdninstagram.com") or host.endswith("fbcdn.net")):
                candidates.append(thumb_url)
            m_code = re.search(r"instagram\.com/(?:p|reel|tv)/([A-Za-z0-9_-]+)", ig_url or "")
            if m_code:
                candidates.append(
                    f"https://www.instagram.com/p/{m_code.group(1)}/media/?size=l"
                )
            data = None
            ctype = "image/jpeg"
            for cand in candidates:
                try:
                    req = urllib.request.Request(
                        cand,
                        headers={
                            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
                            "Accept": "image/avif,image/webp,image/jpeg,image/png,*/*",
                            "Referer": "https://www.instagram.com/",
                        },
                    )
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        got = resp.read(2_000_000)
                        got_type = resp.headers.get_content_type() or ""
                    if got and got_type.startswith("image/"):
                        data, ctype = got, got_type
                        break
                except Exception:
                    continue
            if not data:
                return self._send_json(502, {"error": "Thumbnail unavailable"})
            with _THUMB_CACHE_LOCK:
                if len(_THUMB_CACHE) > 60:
                    _THUMB_CACHE.clear()
                _THUMB_CACHE[vid] = (data, ctype)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400, immutable")
            self._security_headers(is_api=False)
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/auth/me":
            tok = self._get_cookie(config.SESSION_COOKIE)
            session = auth.verify_session_token(tok)
            if not session:
                return self._send_json(200, {"authenticated": False})
            return self._send_json(
                200,
                {
                    "authenticated": True,
                    "email": session["email"],
                    "role": session["role"],
                    "meta_env_configured": instagram_sync.credentials_configured(),
                    "ig_sync": instagram_sync.sync_status(),
                },
            )

        if path == "/api/admin/messages":
            if not self._require_admin():
                return
            return self._send_json(200, {"messages": db.list_messages()})

        if path == "/api/admin/comments":
            if not self._require_admin():
                return
            return self._send_json(200, {"comments": db.list_all_comments()})

        if path == "/api/admin/export-csv":
            if not self._require_admin():
                return
            rows = db.get_snapshots_for_csv()
            buf = io.StringIO()
            writer = csv.DictWriter(
                buf,
                fieldnames=["snap_date", "followers", "posts", "following", "total_views", "total_reach", "total_likes", "source", "created_at"],
            )
            writer.writeheader()
            writer.writerows(rows)
            body = buf.getvalue().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="prateekkevlog-analytics.csv"')
            self.send_header("Content-Length", str(len(body)))
            self._security_headers(is_api=True)
            self.end_headers()
            self.wfile.write(body)
            return

        if path.startswith("/api/"):
            return self._send_json(404, {"error": "API endpoint not found"})

        return self._serve_static(path)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        ip = self._client_ip()

        try:
            body = self._read_json()
        except Exception as e:
            return self._send_json(400, {"error": f"Invalid JSON: {e}"})

        # Auth: Login
        if path == "/api/auth/login":
            if rate_limited(f"login:{ip}", max_hits=10, window_sec=300):
                return self._send_json(429, {"error": "Too many login attempts. Try again in 5 minutes."})
            email = str(body.get("email", "")).strip().lower()
            password = str(body.get("password", ""))
            user = db.get_user_by_email(email)
            if not user or not auth.verify_password(password, user["password_hash"]):
                return self._send_json(401, {"error": "Invalid email or password"})
            tok = auth.create_session_token(user["id"], user["email"], user["role"])
            cookie = self._make_cookie(config.SESSION_COOKIE, tok, config.SESSION_TTL_SECONDS, http_only=True)
            return self._send_json(200, {"ok": True, "email": user["email"]}, extra_cookies=[cookie])

        # Auth: Logout
        if path == "/api/auth/logout":
            cookie = self._make_cookie(config.SESSION_COOKIE, "", 0, http_only=True)
            return self._send_json(200, {"ok": True}, extra_cookies=[cookie])

        # Public: Contact form
        if path == "/api/contact":
            if rate_limited(f"contact:{ip}", max_hits=8, window_sec=600):
                return self._send_json(429, {"error": "Please wait a few minutes before sending another message."})
            name = str(body.get("name", "")).strip()
            email = str(body.get("email", "")).strip()
            msg = str(body.get("message", "")).strip()
            if not name or len(msg) < 5:
                return self._send_json(400, {"error": "Please enter your name and message (min 5 chars)."})
            if email and not EMAIL_RE.match(email):
                return self._send_json(400, {"error": "Please enter a valid email address."})
            saved = db.create_message(name, email, msg)
            return self._send_json(201, {"ok": True, "id": saved["id"], "message": "Message saved!"})

        # Public: Comment on video
        m_com = re.match(r"^/api/videos/(\d+)/comment$", path)
        if m_com:
            if rate_limited(f"comment:{ip}", max_hits=12, window_sec=300):
                return self._send_json(429, {"error": "Slow down — too many comments."})
            vid = int(m_com.group(1))
            author = str(body.get("author", "")).strip() or "Viewer"
            text = str(body.get("body", "")).strip()
            if len(text) < 2:
                return self._send_json(400, {"error": "Comment cannot be empty."})
            created = db.add_comment(vid, author, text)
            if not created:
                return self._send_json(404, {"error": "Video not found"})
            return self._send_json(201, {"ok": True, "comment": created})

        # Public: Heart toggle
        m_heart = re.match(r"^/api/videos/(\d+)/heart$", path)
        if m_heart:
            vid = int(m_heart.group(1))
            vhash, vcookie = self._get_visitor()
            result = db.toggle_heart(vid, vhash)
            if not result:
                return self._send_json(404, {"error": "Video not found"})
            return self._send_json(200, result, extra_cookies=[vcookie] if vcookie else None)

        # Admin: Change password
        if path == "/api/admin/password":
            session = self._require_admin()
            if not session:
                return
            current_pw = str(body.get("current_password", ""))
            new_pw = str(body.get("new_password", ""))
            if len(new_pw) < 8:
                return self._send_json(400, {"error": "New password must be at least 8 characters."})
            user = db.get_user_by_email(session["email"])
            if not user or not auth.verify_password(current_pw, user["password_hash"]):
                return self._send_json(400, {"error": "Current password is incorrect."})
            db.update_user_password(user["id"], auth.hash_password(new_pw))
            return self._send_json(200, {"ok": True, "message": "Password updated!"})

        # Admin: Log snapshot + per-video stats
        if path == "/api/admin/snapshot":
            if not self._require_admin():
                return
            try:
                followers = int(body.get("followers", 0))
                posts = int(body.get("posts", 0))
                following = int(body.get("following", 0))
                snap_date = body.get("snap_date") or date.today().isoformat()
                date.fromisoformat(snap_date)
                v_updates = body.get("videos") if isinstance(body.get("videos"), list) else []
            except Exception as e:
                return self._send_json(400, {"error": f"Invalid snapshot values: {e}"})
            updated = db.save_snapshot(followers, posts, following, v_updates, source="manual", snap_date=snap_date)
            return self._send_json(200, {"ok": True, "data": updated})

        # Admin: Add video
        if path == "/api/admin/videos":
            if not self._require_admin():
                return
            title = str(body.get("title", "")).strip()
            if not title:
                return self._send_json(400, {"error": "Title is required."})
            vtype = str(body.get("type", "Reel"))
            ig_url = str(body.get("instagram_url", "")).strip()
            created = db.add_video(
                title,
                vtype,
                ig_url,
                int(body.get("views", 0) or 0),
                int(body.get("reach", 0) or 0),
                int(body.get("likes", 0) or 0),
            )
            return self._send_json(201, {"ok": True, "video": created})

        # Admin: Refresh public verified Instagram OG counts
        if path == "/api/admin/refresh-public":
            if not self._require_admin():
                return
            cur_site = db.get_public_site_data()
            try:
                followers, posts, following = _fetch_public_ig_stats(cur_site["profile"]["instagram_url"])
                updated = db.save_snapshot(followers, posts, following, source="verified")
                return self._send_json(200, {"ok": True, "data": updated, "message": f"Refreshed: {followers} followers, {posts} posts, {following} following."})
            except Exception as e:
                return self._send_json(502, {"error": str(e)})

        # Admin: Official Meta Graph API sync (also runs automatically
        # every hour when IG_USER_ID / IG_ACCESS_TOKEN are configured)
        if path == "/api/admin/sync-instagram":
            if not self._require_admin():
                return
            try:
                result = instagram_sync.sync_instagram(
                    user_id=str(body.get("user_id", "")).strip(),
                    token=str(body.get("access_token", "")).strip(),
                    persist=True,
                )
                return self._send_json(200, result)
            except instagram_sync.InstagramSyncError as e:
                return self._send_json(502, {"error": f"Meta API sync failed: {e}"})

        return self._send_json(404, {"error": "API endpoint not found"})

    def do_PUT(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json()
        except Exception as e:
            return self._send_json(400, {"error": f"Invalid JSON: {e}"})

        if path == "/api/admin/profile":
            if not self._require_admin():
                return
            updated = db.update_profile(body)
            return self._send_json(200, {"ok": True, "profile": updated})

        m_vid = re.match(r"^/api/admin/videos/(\d+)$", path)
        if m_vid:
            if not self._require_admin():
                return
            updated = db.update_video(int(m_vid.group(1)), body)
            if not updated:
                return self._send_json(404, {"error": "Video not found"})
            return self._send_json(200, {"ok": True, "video": updated})

        return self._send_json(404, {"error": "API endpoint not found"})

    def do_PATCH(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json()
        except Exception as e:
            return self._send_json(400, {"error": f"Invalid JSON: {e}"})

        m_msg = re.match(r"^/api/admin/messages/(\d+)$", path)
        if m_msg:
            if not self._require_admin():
                return
            ok = db.update_message_status(int(m_msg.group(1)), str(body.get("status", "")))
            return self._send_json(200 if ok else 400, {"ok": ok})

        return self._send_json(404, {"error": "API endpoint not found"})

    def do_DELETE(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        m_vid = re.match(r"^/api/admin/videos/(\d+)$", path)
        if m_vid:
            if not self._require_admin():
                return
            ok = db.delete_video(int(m_vid.group(1)))
            return self._send_json(200 if ok else 404, {"ok": ok})

        m_msg = re.match(r"^/api/admin/messages/(\d+)$", path)
        if m_msg:
            if not self._require_admin():
                return
            ok = db.delete_message(int(m_msg.group(1)))
            return self._send_json(200 if ok else 404, {"ok": ok})

        m_com = re.match(r"^/api/admin/comments/(\d+)$", path)
        if m_com:
            if not self._require_admin():
                return
            ok = db.delete_comment(int(m_com.group(1)))
            return self._send_json(200 if ok else 404, {"ok": ok})

        return self._send_json(404, {"error": "API endpoint not found"})


def _auto_sync_loop() -> None:
    """Sync Instagram analytics on startup, then every interval.

    Render's free tier has an ephemeral filesystem, so after a redeploy the
    database starts from the seed snapshot again; the startup sync restores
    real numbers within seconds without anyone opening the admin panel.
    """
    time.sleep(5)
    while True:
        if instagram_sync.credentials_configured():
            try:
                result = instagram_sync.sync_instagram()
                print(f"[ig-sync] {result.get('message', 'done')}", flush=True)
            except Exception as e:  # noqa: BLE001 - keep the loop alive
                print(f"[ig-sync] failed: {e}", flush=True)
        else:
            print(
                "[ig-sync] IG_USER_ID / IG_ACCESS_TOKEN not set - automatic "
                "Instagram sync is off. Set them in Render Environment."
            )
        time.sleep(config.IG_SYNC_INTERVAL_SECONDS)


def main() -> None:
    generated_pw = db.init_db()
    if config.IG_AUTO_SYNC:
        threading.Thread(target=_auto_sync_loop, name="ig-auto-sync", daemon=True).start()
    server = ThreadingHTTPServer((config.HOST, config.PORT), Handler)
    print("\n" + "=" * 58)
    print("  Prateekkevlog Full-Stack Server Running!")
    print(f"  Website:  http://localhost:{config.PORT}/")
    print(f"  Admin:    http://localhost:{config.PORT}/admin")
    print(f"  Database: {config.DB_PATH}")
    if generated_pw:
        print("-" * 58)
        print("  FIRST-RUN ADMIN LOGIN (saved in data/.admin_credentials.txt):")
        print(f"    Email:    {config.ADMIN_EMAIL}")
        print(f"    Password: {generated_pw}")
    print("=" * 58 + "\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
