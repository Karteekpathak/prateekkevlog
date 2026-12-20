"""Automatic Instagram analytics sync via the official Meta Graph API.

Uses the Instagram API with Instagram Login (graph.instagram.com), which works
for Creator/Business accounts without a Facebook Page. The access token needs
the `instagram_business_basic` and `instagram_business_manage_insights`
permissions.

Credentials come from (in order):
  1. values passed in by the admin dashboard,
  2. values saved from a previous admin sync (token stored encrypted), or
  3. the IG_USER_ID / IG_ACCESS_TOKEN environment variables (recommended on
     Render, so the token survives redeploys).

Long-lived tokens last 60 days. After a successful sync this module refreshes
the token at most once a week (Meta requires the token to be at least 24 hours
old before it can be refreshed) and stores the refreshed token encrypted in
the settings table, so sync keeps working without manual token rotation.
"""

import base64
import hashlib
import hmac
import json
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from . import config, db

GRAPH_INSTAGRAM = "https://graph.instagram.com/v21.0"
GRAPH_FACEBOOK = "https://graph.facebook.com/v21.0"


def _graph_base(token: str) -> str:
    """Pick the API host that matches the token type.

    Tokens from "API setup with Instagram login" (IGAA.../IGQVJ...) work on
    graph.instagram.com. Newer Meta apps only offer "API setup with Unified
    login", whose system-user tokens (EAA...) work on graph.facebook.com and
    never expire. Sending a token to the wrong host fails with
    "Invalid OAuth access token - Cannot parse access token".
    """
    if token.startswith("EAA"):
        return GRAPH_FACEBOOK
    return GRAPH_INSTAGRAM
REFRESH_URL = "https://graph.instagram.com/refresh_access_token"
_SYNC_LOCK = threading.Lock()

# Settings keys
_K_USER_ID = "ig_user_id"
_K_TOKEN_ENC = "ig_access_token_enc"
_K_TOKEN_BASE_HASH = "ig_token_base_hash"
_K_LAST_SYNC_AT = "ig_last_sync_at"
_K_LAST_SYNC_STATUS = "ig_last_sync_status"
_K_LAST_SYNC_ERROR = "ig_last_sync_error"
_K_TOKEN_REFRESHED_AT = "ig_token_refreshed_at"
_K_TOKEN_REFRESH_ATTEMPT_AT = "ig_token_refresh_attempt_at"


class InstagramSyncError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Token encryption at rest (key derived from the session secret)
# --------------------------------------------------------------------------

def _token_key() -> bytes:
    return hashlib.sha256(b"ig-token:" + config.get_session_secret()).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < length:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return out[:length]


def _encrypt_token(token: str) -> str:
    key = _token_key()
    nonce = secrets.token_bytes(16)
    plain = token.encode("utf-8")
    stream = _keystream(key, nonce, len(plain))
    cipher = bytes(a ^ b for a, b in zip(plain, stream))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return "enc:v1:" + base64.b64encode(nonce + tag + cipher).decode("ascii")


def _decrypt_token(stored: str) -> Optional[str]:
    if not stored or not stored.startswith("enc:v1:"):
        return None
    try:
        raw = base64.b64decode(stored[len("enc:v1:"):])
        nonce, tag, cipher = raw[:16], raw[16:48], raw[48:]
        key = _token_key()
        expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            return None
        stream = _keystream(key, nonce, len(cipher))
        return bytes(a ^ b for a, b in zip(cipher, stream)).decode("utf-8")
    except Exception:
        return None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# Credentials
# --------------------------------------------------------------------------

def get_credentials(user_id: str = "", token: str = "") -> Tuple[str, str]:
    """Resolve the Instagram user id + access token to sync with."""
    uid = (user_id or "").strip() or (db.get_setting(_K_USER_ID) or "") or config.IG_USER_ID_ENV

    tok = (token or "").strip()
    if not tok:
        stored = _decrypt_token(db.get_setting(_K_TOKEN_ENC) or "")
        env_tok = config.IG_ACCESS_TOKEN_ENV
        if stored and env_tok and _token_hash(env_tok) != (db.get_setting(_K_TOKEN_BASE_HASH) or ""):
            # The env token was replaced manually; prefer it over the stored
            # (refreshed-from-the-old-env-token) one.
            tok = env_tok
        else:
            tok = stored or env_tok
    return uid, tok


def credentials_configured() -> bool:
    uid, tok = get_credentials()
    return bool(uid and tok)


def _persist_credentials(user_id: str, token: str) -> None:
    if user_id:
        db.set_setting(_K_USER_ID, user_id)
    if token:
        db.set_setting(_K_TOKEN_ENC, _encrypt_token(token))
        db.set_setting(_K_TOKEN_BASE_HASH, _token_hash(token))


def sync_status() -> Dict[str, Any]:
    return {
        "configured": credentials_configured(),
        "last_sync_at": db.get_setting(_K_LAST_SYNC_AT),
        "status": db.get_setting(_K_LAST_SYNC_STATUS),
        "error": db.get_setting(_K_LAST_SYNC_ERROR),
    }


# --------------------------------------------------------------------------
# Graph API calls (token sent in the Authorization header, never in a URL
# that could land in logs -- except Meta's refresh endpoint, which only
# accepts it as a query parameter; that URL is never logged here).
# --------------------------------------------------------------------------

def _get_json_url(url: str, token: str) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "prateekkevlog-sync/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode("utf-8"))
        except Exception:
            raise InstagramSyncError(f"Instagram API HTTP {e.code}") from e
    except Exception as e:
        raise InstagramSyncError(f"Could not reach Instagram API: {e}") from e
    if isinstance(payload, dict) and payload.get("error"):
        err = payload["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise InstagramSyncError(msg or "Instagram API error")
    return payload


def _get_json(path: str, params: Dict[str, str], token: str) -> Dict[str, Any]:
    url = f"{_graph_base(token)}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return _get_json_url(url, token)


def _fetch_profile(user_id: str, token: str) -> Dict[str, Any]:
    profile = _get_json(
        urllib.parse.quote(user_id),
        {"fields": "id,username,media_count,followers_count,follows_count"},
        token,
    )
    if profile.get("followers_count") is None:
        raise InstagramSyncError(
            "Instagram did not return followers_count. Make sure the account is "
            "a Creator/Business account and the token has "
            "instagram_business_manage_insights permission."
        )
    return profile


def _fetch_media(user_id: str, token: str, max_items: int = 200) -> List[Dict[str, Any]]:
    fields = "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count,thumbnail_url,media_url"
    payload = _get_json(
        f"{urllib.parse.quote(user_id)}/media",
        {"fields": fields, "limit": "50"},
        token,
    )
    items: List[Dict[str, Any]] = []
    while True:
        items.extend(payload.get("data") or [])
        next_url = ((payload.get("paging") or {}).get("next") or "").strip()
        if not next_url or len(items) >= max_items:
            break
        parsed = urllib.parse.urlparse(next_url)
        if parsed.scheme != "https" or parsed.netloc not in (
            "graph.instagram.com",
            "graph.facebook.com",
        ):
            break
        payload = _get_json_url(next_url, token)
    return items[:max_items]


def _fetch_insights(media_id: str, token: str) -> Dict[str, Optional[int]]:
    """Return {'views': int|None, 'reach': int|None}; None = unavailable."""
    result: Dict[str, Optional[int]] = {"views": None, "reach": None}
    try:
        payload = _get_json(
            f"{urllib.parse.quote(media_id)}/insights",
            {"metric": "views,reach"},
            token,
        )
    except InstagramSyncError:
        return result
    for item in payload.get("data") or []:
        name = item.get("name")
        if name not in result:
            continue
        value = None
        values = item.get("values") or []
        if values and isinstance(values[0], dict):
            value = values[0].get("value")
        if value is None and isinstance(item.get("total_value"), dict):
            value = item["total_value"].get("value")
        if value is not None:
            result[name] = max(0, int(value))
    return result


def _media_title(media: Dict[str, Any], index: int) -> str:
    caption = (media.get("caption") or "").strip()
    for line in caption.splitlines():
        line = line.strip()
        if line:
            return line[:80]
    kind = "Reel" if _media_type(media) == "Reel" else "Post"
    stamp = (media.get("timestamp") or "")[:10]
    return f"{kind} {stamp}".strip() if stamp else f"{kind} #{index + 1}"


def _media_type(media: Dict[str, Any]) -> str:
    if (media.get("media_product_type") or "").upper() == "REELS":
        return "Reel"
    if (media.get("media_type") or "").upper() == "VIDEO":
        return "Reel"
    return "Post"


# --------------------------------------------------------------------------
# Token refresh (long-lived tokens last 60 days)
# --------------------------------------------------------------------------

def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _maybe_refresh_token(token: str) -> None:
    if _graph_base(token) == GRAPH_FACEBOOK:
        return  # Unified-login system-user tokens never expire
    now = datetime.now(timezone.utc)
    last_attempt = _parse_iso(db.get_setting(_K_TOKEN_REFRESH_ATTEMPT_AT))
    last_refreshed = _parse_iso(db.get_setting(_K_TOKEN_REFRESHED_AT))
    if last_attempt and now - last_attempt < timedelta(hours=24):
        return
    if last_refreshed and now - last_refreshed < timedelta(days=7):
        return
    db.set_setting(_K_TOKEN_REFRESH_ATTEMPT_AT, db.utc_now_iso())
    url = REFRESH_URL + "?" + urllib.parse.urlencode(
        {"grant_type": "ig_refresh_token", "access_token": token}
    )
    try:
        payload = _get_json_url(url, token)
    except InstagramSyncError:
        # Token may be younger than 24h; retry tomorrow. Non-fatal.
        return
    new_token = (payload.get("access_token") or "").strip()
    if new_token:
        db.set_setting(_K_TOKEN_ENC, _encrypt_token(new_token))
        db.set_setting(_K_TOKEN_REFRESHED_AT, db.utc_now_iso())


# --------------------------------------------------------------------------
# Main sync
# --------------------------------------------------------------------------

def sync_instagram(user_id: str = "", token: str = "", persist: bool = False) -> Dict[str, Any]:
    """Sync followers + every post/reel's views, reach and likes into the DB.

    Returns a summary dict. Raises InstagramSyncError on failure; the failure
    is also recorded in settings so the admin dashboard can show it.
    """
    if not _SYNC_LOCK.acquire(blocking=False):
        return {"ok": True, "skipped": True, "message": "Instagram sync already running."}
    try:
        uid, tok = get_credentials(user_id, token)
        if not uid or not tok:
            raise InstagramSyncError(
                "Instagram credentials missing. Set IG_USER_ID and "
                "IG_ACCESS_TOKEN in Render Environment (or enter them once in "
                "Admin -> Profile, API & Password)."
            )
        if persist:
            _persist_credentials(uid, tok)

        profile = _fetch_profile(uid, tok)
        media_items = _fetch_media(uid, tok)

        rows: List[Dict[str, Any]] = []
        insights_failures = 0
        for idx, media in enumerate(media_items):
            insights = _fetch_insights(str(media.get("id") or ""), tok)
            if insights["views"] is None and insights["reach"] is None:
                insights_failures += 1
            rows.append(
                {
                    "instagram_media_id": str(media.get("id") or ""),
                    "title": _media_title(media, idx),
                    "type": _media_type(media),
                    "instagram_url": media.get("permalink") or "",
                    "thumbnail_url": media.get("thumbnail_url") or (media.get("media_url") if media.get("media_type") in ("IMAGE", "CAROUSEL_ALBUM") else "") or "",
                    "timestamp": media.get("timestamp") or "",
                    # None means "insights unavailable" -> keep previous value
                    # instead of overwriting real numbers with 0.
                    "views": insights["views"],
                    "reach": insights["reach"],
                    "likes": max(0, int(media.get("like_count") or 0)),
                    "sort_order": idx + 1,
                }
            )

        db.upsert_instagram_media(rows)
        updated = db.save_snapshot(
            int(profile.get("followers_count") or 0),
            int(profile.get("media_count") or len(rows)),
            int(profile.get("follows_count") or 0),
            source="meta_api",
        )

        db.set_setting(_K_LAST_SYNC_AT, db.utc_now_iso())
        db.set_setting(_K_LAST_SYNC_STATUS, "ok")
        db.set_setting(_K_LAST_SYNC_ERROR, "")
        _maybe_refresh_token(tok)

        total_views = sum(int(v.get("views") or 0) for v in updated.get("videos", []))
        return {
            "ok": True,
            "data": updated,
            "followers": int(profile.get("followers_count") or 0),
            "media_synced": len(rows),
            "insights_failures": insights_failures,
            "total_views": total_views,
            "message": (
                f"Instagram synced: {profile.get('followers_count')} followers, "
                f"{len(rows)} posts/reels, {total_views} total views."
            ),
        }
    except InstagramSyncError as e:
        db.set_setting(_K_LAST_SYNC_AT, db.utc_now_iso())
        db.set_setting(_K_LAST_SYNC_STATUS, "error")
        db.set_setting(_K_LAST_SYNC_ERROR, str(e)[:300])
        raise
    finally:
        _SYNC_LOCK.release()


def sync_if_stale() -> bool:
    """Start a background sync if the last one is older than the interval.

    Returns True if a sync was started. Safe to call on every page load:
    the sync lock and the staleness check keep it to one run per interval.
    """
    if not credentials_configured():
        return False
    last = _parse_iso(db.get_setting(_K_LAST_SYNC_AT))
    if last and datetime.now(timezone.utc) - last < timedelta(
        seconds=config.IG_SYNC_INTERVAL_SECONDS
    ):
        return False

    def _run() -> None:
        try:
            result = sync_instagram()
            print(f"[ig-sync] {result.get('message', 'done')}", flush=True)
        except Exception as e:  # noqa: BLE001 - background thread, log only
            print(f"[ig-sync] failed: {e}", flush=True)

    threading.Thread(target=_run, name="ig-sync", daemon=True).start()
    return True
