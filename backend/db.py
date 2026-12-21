"""SQLite persistence layer with parameterized queries & safe initialization."""

import json
import os
import secrets
import sqlite3
import threading
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from .auth import hash_password
from .config import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD_ENV,
    CREDENTIALS_FILE,
    DB_PATH,
    IG_ACCESS_TOKEN_ENV,
    IG_USER_ID_ENV,
)

_LOCK = threading.RLock()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_setting(key: str) -> Optional[str]:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row[0] if row else None
        except sqlite3.OperationalError:
            return None
        finally:
            conn.close()


def set_setting(key: str, value: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, utc_now_iso()),
            )
            conn.commit()
        finally:
            conn.close()


def upsert_instagram_media(rows: List[Dict[str, Any]]) -> None:
    """Insert/update synced Instagram posts, matched by media id (never by
    list position, so stats can't land on the wrong reel).

    A views/reach value of None means insights were unavailable for that
    media; the previously stored number is kept instead of being zeroed.
    Synced media that no longer appears on Instagram is marked inactive.
    """
    now = utc_now_iso()
    with _LOCK:
        conn = _connect()
        try:
            # Drop the original placeholder seed rows (profile URL, zero
            # stats, no media id) once real media arrives, unless visitors
            # have already hearted/commented on them.
            conn.execute(
                """
                DELETE FROM videos
                WHERE instagram_media_id IS NULL
                  AND slug IN ('v1', 'v2', 'v3', 'v4', 'v5')
                  AND views = 0 AND reach = 0 AND likes = 0
                  AND id NOT IN (SELECT video_id FROM comments)
                  AND id NOT IN (SELECT video_id FROM likes_events)
                """
            )

            seen_ids = []
            for r in rows:
                media_id = str(r.get("instagram_media_id") or "").strip()
                if not media_id:
                    continue
                seen_ids.append(media_id)
                existing = conn.execute(
                    "SELECT id, views, reach FROM videos WHERE instagram_media_id = ?",
                    (media_id,),
                ).fetchone()
                if not existing and r.get("instagram_url"):
                    existing = conn.execute(
                        "SELECT id, views, reach FROM videos "
                        "WHERE instagram_url = ? AND instagram_media_id IS NULL",
                        (r["instagram_url"],),
                    ).fetchone()
                views = r.get("views")
                reach = r.get("reach")
                if existing:
                    conn.execute(
                        """
                        UPDATE videos SET
                            instagram_media_id = ?, title = ?, video_type = ?,
                            instagram_url = ?, instagram_timestamp = ?, thumbnail_url = ?,
                            views = ?, reach = ?, likes = ?,
                            sort_order = ?, is_active = 1, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            media_id,
                            str(r.get("title") or "Instagram post")[:100],
                            r.get("type") if r.get("type") in ("Reel", "Post", "Short") else "Post",
                            str(r.get("instagram_url") or "")[:300],
                            str(r.get("timestamp") or "")[:40],
                            str(r.get("thumbnail_url") or "")[:2000],
                            max(0, int(views)) if views is not None else int(existing["views"]),
                            max(0, int(reach)) if reach is not None else int(existing["reach"]),
                            max(0, int(r.get("likes") or 0)),
                            int(r.get("sort_order") or 0),
                            now,
                            existing["id"],
                        ),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO videos (
                            slug, title, video_type, instagram_url, views, reach, likes,
                            sort_order, updated_at, instagram_media_id, instagram_timestamp, is_active, thumbnail_url
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                        """,
                        (
                            f"ig-{media_id}",
                            str(r.get("title") or "Instagram post")[:100],
                            r.get("type") if r.get("type") in ("Reel", "Post", "Short") else "Post",
                            str(r.get("instagram_url") or "")[:300],
                            max(0, int(views)) if views is not None else 0,
                            max(0, int(reach)) if reach is not None else 0,
                            max(0, int(r.get("likes") or 0)),
                            int(r.get("sort_order") or 0),
                            now,
                            media_id,
                            str(r.get("timestamp") or "")[:40],
                            str(r.get("thumbnail_url") or "")[:2000],
                        ),
                    )

            if seen_ids:
                placeholders = ",".join("?" for _ in seen_ids)
                conn.execute(
                    f"UPDATE videos SET is_active = 0 "
                    f"WHERE instagram_media_id IS NOT NULL AND instagram_media_id NOT IN ({placeholders})",
                    seen_ids,
                )
            conn.commit()
        finally:
            conn.close()


def init_db() -> Optional[str]:
    """Create schema and seed real baseline profile + admin account.

    Returns newly generated admin password if one was created on first run.
    """
    generated_pw: Optional[str] = None
    with _LOCK:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS profile (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    name TEXT NOT NULL,
                    brand_name TEXT NOT NULL,
                    handle TEXT NOT NULL,
                    instagram_url TEXT NOT NULL,
                    instagram_embed_url TEXT NOT NULL,
                    email TEXT NOT NULL,
                    city TEXT NOT NULL,
                    college TEXT NOT NULL,
                    bio TEXT NOT NULL,
                    categories_json TEXT NOT NULL,
                    logo_image TEXT NOT NULL,
                    hero_image TEXT NOT NULL,
                    intro_image TEXT NOT NULL,
                    followers INTEGER NOT NULL DEFAULT 0,
                    posts INTEGER NOT NULL DEFAULT 0,
                    following INTEGER NOT NULL DEFAULT 0,
                    last_verified TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS videos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    slug TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    video_type TEXT NOT NULL DEFAULT 'Reel',
                    instagram_url TEXT NOT NULL DEFAULT '',
                    views INTEGER NOT NULL DEFAULT 0,
                    reach INTEGER NOT NULL DEFAULT 0,
                    likes INTEGER NOT NULL DEFAULT 0,
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS analytics_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    snap_date TEXT UNIQUE NOT NULL,
                    followers INTEGER NOT NULL DEFAULT 0,
                    posts INTEGER NOT NULL DEFAULT 0,
                    following INTEGER NOT NULL DEFAULT 0,
                    total_views INTEGER NOT NULL DEFAULT 0,
                    total_reach INTEGER NOT NULL DEFAULT 0,
                    total_likes INTEGER NOT NULL DEFAULT 0,
                    source TEXT NOT NULL DEFAULT 'manual',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender_name TEXT NOT NULL,
                    sender_email TEXT NOT NULL DEFAULT '',
                    message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'new',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS comments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    video_id INTEGER NOT NULL,
                    author TEXT NOT NULL,
                    body TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS likes_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    video_id INTEGER NOT NULL,
                    visitor_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(video_id, visitor_hash),
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'admin',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

            # Migrations for databases created by older versions
            video_cols = {r[1] for r in conn.execute("PRAGMA table_info(videos)").fetchall()}
            if "instagram_media_id" not in video_cols:
                conn.execute("ALTER TABLE videos ADD COLUMN instagram_media_id TEXT")
            if "instagram_timestamp" not in video_cols:
                conn.execute("ALTER TABLE videos ADD COLUMN instagram_timestamp TEXT NOT NULL DEFAULT ''")
            if "is_active" not in video_cols:
                conn.execute("ALTER TABLE videos ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
            if "thumbnail_url" not in video_cols:
                conn.execute("ALTER TABLE videos ADD COLUMN thumbnail_url TEXT NOT NULL DEFAULT ''")
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_videos_ig_media "
                "ON videos(instagram_media_id) WHERE instagram_media_id IS NOT NULL"
            )

            now = utc_now_iso()

            # Seed real profile baseline once
            if not conn.execute("SELECT 1 FROM profile WHERE id = 1").fetchone():
                conn.execute(
                    """
                    INSERT INTO profile (
                        id, name, brand_name, handle, instagram_url, instagram_embed_url,
                        email, city, college, bio, categories_json,
                        logo_image, hero_image, intro_image,
                        followers, posts, following, last_verified, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        1,
                        "Prateek Pathak",
                        "Prateekkevlog",
                        "@prateekkevlog",
                        "https://www.instagram.com/prateekkevlog?evlk=MWJobXF2dnJtd2w5bw==",
                        "https://www.instagram.com/prateekkevlog/embed/",
                        "karteekpathak@gmail.com",
                        "Jaunpur, UP",
                        "VBSPU, Jaunpur",
                        "Hello Everyone! Welcome to my official vlogging home — Vlogs, Travel, Lifestyle & Tech from Jaunpur (VBSPU).",
                        json.dumps(["Vlogs", "Travel", "Lifestyle", "Tech"]),
                        "assets/images/prateek-dp.jpg",
                        "assets/images/prateek-hd-hero.jpg",
                        "assets/images/prateek-intro.jpg",
                        18,
                        5,
                        12,
                        "19 Dec 2026",
                        now,
                    ),
                )

            # Seed Prateek's 5 real Instagram posts/reels once
            if conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0] == 0:
                ig_url = "https://www.instagram.com/prateekkevlog?evlk=MWJobXF2dnJtd2w5bw=="
                seed_videos = [
                    ("v1", "Reel 1 — Hello Guys Vlog", "Reel", ig_url, 1),
                    ("v2", "Post 2 — Portrait Carousel", "Post", ig_url, 2),
                    ("v3", "Reel 3 — 2nd Vlog", "Reel", ig_url, 3),
                    ("v4", "Reel 4 — First Vlog Intro", "Reel", ig_url, 4),
                    ("v5", "Post 5 — Introducing PrateekkeVlog", "Post", ig_url, 5),
                ]
                conn.executemany(
                    """
                    INSERT INTO videos (slug, title, video_type, instagram_url, views, reach, likes, sort_order, updated_at)
                    VALUES (?, ?, ?, ?, 0, 0, 0, ?, ?)
                    """,
                    [(s, t, vt, u, so, now) for (s, t, vt, u, so) in seed_videos],
                )

            # Seed verified public baseline snapshot once
            if conn.execute("SELECT COUNT(*) FROM analytics_snapshots").fetchone()[0] == 0:
                conn.execute(
                    """
                    INSERT INTO analytics_snapshots
                    (snap_date, followers, posts, following, total_views, total_reach, total_likes, source, created_at)
                    VALUES (?, ?, ?, ?, 0, 0, 0, 'verified', ?)
                    """,
                    ("2026-12-19", 18, 5, 12, now),
                )

            # Seed admin user safely. When ADMIN_PASSWORD is set in the
            # environment it is the source of truth, so the owner can always
            # reset the admin password from the hosting dashboard.
            if ADMIN_PASSWORD_ENV and conn.execute(
                "SELECT 1 FROM users WHERE email = ?", (ADMIN_EMAIL,)
            ).fetchone():
                conn.execute(
                    "UPDATE users SET password_hash = ? WHERE email = ?",
                    (hash_password(ADMIN_PASSWORD_ENV), ADMIN_EMAIL),
                )
            if not conn.execute("SELECT 1 FROM users WHERE email = ?", (ADMIN_EMAIL,)).fetchone():
                pw = ADMIN_PASSWORD_ENV or secrets.token_urlsafe(12)
                conn.execute(
                    "INSERT INTO users (email, password_hash, role, created_at) VALUES (?, ?, 'admin', ?)",
                    (ADMIN_EMAIL, hash_password(pw), now),
                )
                if not ADMIN_PASSWORD_ENV:
                    generated_pw = pw
                    CREDENTIALS_FILE.write_text(
                        f"Admin Login URL: /admin.html\nEmail: {ADMIN_EMAIL}\nPassword: {pw}\n"
                        f"Change this password inside the Admin Dashboard after first login.\n",
                        encoding="utf-8",
                    )
                    try:
                        os.chmod(CREDENTIALS_FILE, 0o600)
                    except OSError:
                        pass

            conn.commit()
        finally:
            conn.close()
    return generated_pw


def _format_snap_label(iso_date: str) -> str:
    try:
        dt = date.fromisoformat(iso_date)
        return dt.strftime("%d %b")
    except Exception:
        return iso_date


def get_public_site_data(visitor_hash: Optional[str] = None) -> Dict[str, Any]:
    with _LOCK:
        conn = _connect()
        try:
            prow = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
            profile = dict(prow)
            profile["categories"] = json.loads(profile.pop("categories_json"))

            vrows = conn.execute(
                "SELECT id, slug, title, video_type, instagram_url, thumbnail_url, views, reach, likes, sort_order, updated_at "
                "FROM videos WHERE is_active = 1 ORDER BY sort_order ASC, id ASC"
            ).fetchall()

            like_counts = {
                r["video_id"]: r["cnt"]
                for r in conn.execute("SELECT video_id, COUNT(*) AS cnt FROM likes_events GROUP BY video_id").fetchall()
            }
            liked_set = set()
            if visitor_hash:
                liked_set = {
                    r["video_id"]
                    for r in conn.execute(
                        "SELECT video_id FROM likes_events WHERE visitor_hash = ?", (visitor_hash,)
                    ).fetchall()
                }

            comment_rows = conn.execute(
                "SELECT id, video_id, author, body, created_at FROM comments ORDER BY id DESC LIMIT 100"
            ).fetchall()
            comments_by_vid: Dict[int, List[Dict[str, Any]]] = {}
            for c in comment_rows:
                comments_by_vid.setdefault(c["video_id"], []).append(dict(c))

            videos = []
            for r in vrows:
                vd = dict(r)
                vd["type"] = vd.pop("video_type")
                vd["web_hearts"] = like_counts.get(vd["id"], 0)
                vd["liked_by_me"] = vd["id"] in liked_set
                vd["comments"] = comments_by_vid.get(vd["id"], [])
                videos.append(vd)

            hrows = conn.execute(
                "SELECT snap_date, followers, posts, following, total_views, total_reach, total_likes, source "
                "FROM analytics_snapshots ORDER BY snap_date ASC"
            ).fetchall()
            history = [
                {
                    "date": r["snap_date"],
                    "label": _format_snap_label(r["snap_date"]),
                    "followers": r["followers"],
                    "posts": r["posts"],
                    "following": r["following"],
                    "views": r["total_views"],
                    "reach": r["total_reach"],
                    "likes": r["total_likes"],
                    "source": r["source"],
                }
                for r in hrows
            ]

            settings = {
                r["key"]: r["value"]
                for r in conn.execute(
                    "SELECT key, value FROM settings WHERE key IN "
                    "('ig_last_sync_at', 'ig_last_sync_status', 'ig_last_sync_error', 'ig_user_id', 'ig_access_token_enc')"
                ).fetchall()
            }
            sync = {
                "configured": bool(
                    (settings.get("ig_user_id") or IG_USER_ID_ENV)
                    and (settings.get("ig_access_token_enc") or IG_ACCESS_TOKEN_ENV)
                ),
                "last_sync_at": settings.get("ig_last_sync_at"),
                "status": settings.get("ig_last_sync_status"),
                # Meta's error message only (never the token) so sync
                # problems are diagnosable without admin login.
                "error": settings.get("ig_last_sync_error") or None,
            }

            return {
                "profile": profile,
                "videos": videos,
                "history": history,
                "sync": sync,
            }
        finally:
            conn.close()


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def update_user_password(user_id: int, new_hash: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
            conn.commit()
        finally:
            conn.close()


def update_profile(fields: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        conn = _connect()
        try:
            cur = dict(conn.execute("SELECT * FROM profile WHERE id = 1").fetchone())
            cats = fields.get("categories")
            cats_json = json.dumps(cats) if isinstance(cats, list) else cur["categories_json"]
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE profile SET
                    name = ?, brand_name = ?, handle = ?, instagram_url = ?,
                    email = ?, city = ?, college = ?, bio = ?, categories_json = ?,
                    followers = ?, posts = ?, following = ?, last_verified = ?, updated_at = ?
                WHERE id = 1
                """,
                (
                    str(fields.get("name", cur["name"]))[:80],
                    str(fields.get("brand_name", cur["brand_name"]))[:60],
                    str(fields.get("handle", cur["handle"]))[:60],
                    str(fields.get("instagram_url", cur["instagram_url"]))[:300],
                    str(fields.get("email", cur["email"]))[:120],
                    str(fields.get("city", cur["city"]))[:80],
                    str(fields.get("college", cur["college"]))[:100],
                    str(fields.get("bio", cur["bio"]))[:400],
                    cats_json,
                    max(0, int(fields.get("followers", cur["followers"]))),
                    max(0, int(fields.get("posts", cur["posts"]))),
                    max(0, int(fields.get("following", cur["following"]))),
                    str(fields.get("last_verified", cur["last_verified"]))[:40],
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()
    return get_public_site_data()["profile"]


def save_snapshot(
    followers: int,
    posts: int,
    following: int,
    videos_updates: Optional[List[Dict[str, Any]]] = None,
    source: str = "manual",
    snap_date: Optional[str] = None,
) -> Dict[str, Any]:
    now = utc_now_iso()
    today_iso = snap_date or date.today().isoformat()
    verified_label = date.fromisoformat(today_iso).strftime("%d %b %Y")

    with _LOCK:
        conn = _connect()
        try:
            if videos_updates:
                for u in videos_updates:
                    vid = int(u["id"])
                    conn.execute(
                        """
                        UPDATE videos SET views = ?, reach = ?, likes = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            max(0, int(u.get("views", 0))),
                            max(0, int(u.get("reach", 0))),
                            max(0, int(u.get("likes", 0))),
                            now,
                            vid,
                        ),
                    )

            totals = conn.execute(
                "SELECT COALESCE(SUM(views),0) v, COALESCE(SUM(reach),0) r, COALESCE(SUM(likes),0) l "
                "FROM videos WHERE is_active = 1"
            ).fetchone()

            conn.execute(
                """
                UPDATE profile SET followers = ?, posts = ?, following = ?, last_verified = ?, updated_at = ?
                WHERE id = 1
                """,
                (max(0, followers), max(0, posts), max(0, following), verified_label, now),
            )

            conn.execute(
                """
                INSERT INTO analytics_snapshots
                    (snap_date, followers, posts, following, total_views, total_reach, total_likes, source, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(snap_date) DO UPDATE SET
                    followers = excluded.followers,
                    posts = excluded.posts,
                    following = excluded.following,
                    total_views = excluded.total_views,
                    total_reach = excluded.total_reach,
                    total_likes = excluded.total_likes,
                    source = excluded.source
                """,
                (
                    today_iso,
                    max(0, followers),
                    max(0, posts),
                    max(0, following),
                    int(totals["v"]),
                    int(totals["r"]),
                    int(totals["l"]),
                    source,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()
    return get_public_site_data()


def add_video(title: str, video_type: str, instagram_url: str, views: int = 0, reach: int = 0, likes: int = 0) -> Dict[str, Any]:
    now = utc_now_iso()
    slug = f"v-{secrets.token_hex(4)}"
    with _LOCK:
        conn = _connect()
        try:
            max_order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM videos").fetchone()[0]
            cur = conn.execute(
                """
                INSERT INTO videos (slug, title, video_type, instagram_url, views, reach, likes, sort_order, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    slug,
                    title.strip()[:100],
                    video_type if video_type in ("Reel", "Post", "Short") else "Reel",
                    instagram_url.strip()[:300],
                    max(0, int(views)),
                    max(0, int(reach)),
                    max(0, int(likes)),
                    int(max_order) + 1,
                    now,
                ),
            )
            vid = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM videos WHERE id = ?", (vid,)).fetchone()
            out = dict(row)
            out["type"] = out.pop("video_type")
            return out
        finally:
            conn.close()


def update_video(vid: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    now = utc_now_iso()
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM videos WHERE id = ?", (vid,)).fetchone()
            if not row:
                return None
            cur = dict(row)
            vt = str(fields.get("type", cur["video_type"]))
            if vt not in ("Reel", "Post", "Short"):
                vt = cur["video_type"]
            conn.execute(
                """
                UPDATE videos SET title = ?, video_type = ?, instagram_url = ?, views = ?, reach = ?, likes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    str(fields.get("title", cur["title"]))[:100],
                    vt,
                    str(fields.get("instagram_url", cur["instagram_url"]))[:300],
                    max(0, int(fields.get("views", cur["views"]))),
                    max(0, int(fields.get("reach", cur["reach"]))),
                    max(0, int(fields.get("likes", cur["likes"]))),
                    now,
                    vid,
                ),
            )
            conn.commit()
            out = dict(conn.execute("SELECT * FROM videos WHERE id = ?", (vid,)).fetchone())
            out["type"] = out.pop("video_type")
            return out
        finally:
            conn.close()


def delete_video(vid: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM videos WHERE id = ?", (vid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def create_message(sender_name: str, sender_email: str, message: str) -> Dict[str, Any]:
    now = utc_now_iso()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "INSERT INTO messages (sender_name, sender_email, message, status, created_at) VALUES (?, ?, ?, 'new', ?)",
                (sender_name.strip()[:80], sender_email.strip()[:120], message.strip()[:1500], now),
            )
            mid = cur.lastrowid
            conn.commit()
            return dict(conn.execute("SELECT * FROM messages WHERE id = ?", (mid,)).fetchone())
        finally:
            conn.close()


def list_messages() -> List[Dict[str, Any]]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM messages ORDER BY id DESC LIMIT 200").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def update_message_status(mid: int, status: str) -> bool:
    if status not in ("new", "read", "replied"):
        return False
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("UPDATE messages SET status = ? WHERE id = ?", (status, mid))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def delete_message(mid: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM messages WHERE id = ?", (mid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def add_comment(video_id: int, author: str, body: str) -> Optional[Dict[str, Any]]:
    now = utc_now_iso()
    with _LOCK:
        conn = _connect()
        try:
            if not conn.execute("SELECT 1 FROM videos WHERE id = ?", (video_id,)).fetchone():
                return None
            cur = conn.execute(
                "INSERT INTO comments (video_id, author, body, created_at) VALUES (?, ?, ?, ?)",
                (video_id, author.strip()[:40], body.strip()[:300], now),
            )
            cid = cur.lastrowid
            conn.commit()
            return dict(conn.execute("SELECT * FROM comments WHERE id = ?", (cid,)).fetchone())
        finally:
            conn.close()


def list_all_comments() -> List[Dict[str, Any]]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                """
                SELECT c.id, c.video_id, c.author, c.body, c.created_at, v.title AS video_title
                FROM comments c
                JOIN videos v ON v.id = c.video_id
                ORDER BY c.id DESC LIMIT 200
                """
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def delete_comment(cid: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM comments WHERE id = ?", (cid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def toggle_heart(video_id: int, visitor_hash: str) -> Optional[Dict[str, Any]]:
    now = utc_now_iso()
    with _LOCK:
        conn = _connect()
        try:
            if not conn.execute("SELECT 1 FROM videos WHERE id = ?", (video_id,)).fetchone():
                return None
            existing = conn.execute(
                "SELECT id FROM likes_events WHERE video_id = ? AND visitor_hash = ?",
                (video_id, visitor_hash),
            ).fetchone()
            if existing:
                conn.execute("DELETE FROM likes_events WHERE id = ?", (existing["id"],))
                liked = False
            else:
                conn.execute(
                    "INSERT INTO likes_events (video_id, visitor_hash, created_at) VALUES (?, ?, ?)",
                    (video_id, visitor_hash, now),
                )
                liked = True
            cnt = conn.execute("SELECT COUNT(*) FROM likes_events WHERE video_id = ?", (video_id,)).fetchone()[0]
            conn.commit()
            return {"video_id": video_id, "liked": liked, "web_hearts": int(cnt)}
        finally:
            conn.close()


def get_snapshots_for_csv() -> List[Dict[str, Any]]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT snap_date, followers, posts, following, total_views, total_reach, total_likes, source, created_at "
                "FROM analytics_snapshots ORDER BY snap_date ASC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_video_thumbnail(video_id: int):
    """Return (thumbnail_url, instagram_url) for the thumbnail proxy."""
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT thumbnail_url, instagram_url FROM videos WHERE id = ? AND is_active = 1",
                (video_id,),
            ).fetchone()
            if not row:
                return "", ""
            return str(row["thumbnail_url"] or ""), str(row["instagram_url"] or "")
        finally:
            conn.close()


def get_thumbnail_by_code(code: str):
    """Return (thumbnail_url, instagram_url) for an Instagram shortcode.

    Shortcodes never change, unlike row ids (which shift when the free-tier
    database resets), so thumbnail URLs keyed by shortcode can be cached
    forever without ever showing another post's photo.
    """
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT thumbnail_url, instagram_url FROM videos "
                "WHERE is_active = 1 AND instagram_url LIKE ?",
                ("%" + code + "%",),
            ).fetchone()
            if not row:
                return "", ""
            return str(row["thumbnail_url"] or ""), str(row["instagram_url"] or "")
        finally:
            conn.close()
