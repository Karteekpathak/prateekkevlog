"""Offline test for the Instagram auto-sync (Meta API is mocked).

Run:  python3 tests/test_instagram_sync.py
"""

import os
import sys
import tempfile
from pathlib import Path

# Point the DB at a temp file BEFORE importing the backend (config reads env
# at import time).
_tmp = tempfile.mkdtemp(prefix="pkv-test-")
os.environ["DB_PATH"] = str(Path(_tmp) / "test.db")
os.environ["SESSION_SECRET"] = "test-secret"
os.environ.pop("IG_USER_ID", None)
os.environ.pop("IG_ACCESS_TOKEN", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import db, instagram_sync  # noqa: E402

PROFILE = {
    "id": "17841400000000000",
    "username": "prateekkevlog",
    "media_count": 3,
    "followers_count": 25,
    "follows_count": 12,
}
MEDIA = {
    "data": [
        {
            "id": "m3",
            "caption": "Dil ki baat\n#motivation",
            "media_type": "VIDEO",
            "media_product_type": "REELS",
            "permalink": "https://www.instagram.com/reel/CCC/",
            "timestamp": "2026-12-19T10:00:00+0000",
            "like_count": 9,
            "comments_count": 2,
            "thumbnail_url": "https://scontent-den2-1.cdninstagram.com/v/t51.82787-15/x_n.jpg?stp=dst-jpg_e35_tt6&" + "a=b&" * 160 + "oh=00_AQTestHash&oe=6B2E3015",
        },
        {
            "id": "m2",
            "caption": "Portrait",
            "media_type": "CAROUSEL_ALBUM",
            "media_product_type": "FEED",
            "permalink": "https://www.instagram.com/p/BBB/",
            "timestamp": "2026-12-18T10:00:00+0000",
            "like_count": 4,
            "comments_count": 0,
        },
        {
            "id": "m1",
            "caption": "First vlog",
            "media_type": "VIDEO",
            "media_product_type": "REELS",
            "permalink": "https://www.instagram.com/reel/AAA/",
            "timestamp": "2026-12-17T10:00:00+0000",
            "like_count": 6,
            "comments_count": 1,
        },
    ]
}
INSIGHTS = {
    "m3": {"views": 500, "reach": 420},
    "m2": {"views": 120, "reach": 100},
    "m1": {"views": 300, "reach": 250},
}

fail_insights_for = set()


def fake_get_json(path, params, token):
    assert token in ("TEST_TOKEN", "REFRESHED_TOKEN"), "token must be passed through"
    if path.endswith("/media"):
        return MEDIA
    if path.endswith("/insights"):
        media_id = path.split("/")[0]
        if media_id in fail_insights_for:
            raise instagram_sync.InstagramSyncError("insights unavailable")
        vals = INSIGHTS[media_id]
        return {
            "data": [
                {"name": "views", "values": [{"value": vals["views"]}]},
                {"name": "reach", "values": [{"value": vals["reach"]}]},
            ]
        }
    return PROFILE


def main() -> None:
    db.init_db()
    instagram_sync._get_json = fake_get_json
    instagram_sync._get_json_url = lambda url, token: {"access_token": "REFRESHED_TOKEN"}

    # 1. First sync: placeholder seed rows replaced by real media
    result = instagram_sync.sync_instagram("17841400000000000", "TEST_TOKEN", persist=True)
    assert result["ok"] and result["media_synced"] == 3, result
    data = db.get_public_site_data()
    assert data["profile"]["followers"] == 25, data["profile"]
    titles = [v["title"] for v in data["videos"]]
    assert titles == ["Dil ki baat", "Portrait", "First vlog"], titles
    assert [v["views"] for v in data["videos"]] == [500, 120, 300]
    assert [v["likes"] for v in data["videos"]] == [9, 4, 6]
    # Signed CDN thumbnail URLs exceed 500 chars; truncating them breaks
    # the URL hash ("Bad URL hash") and every thumbnail fails to load.
    thumb = data["videos"][0]["thumbnail_url"]
    assert len(thumb) > 500 and thumb.endswith("oe=6B2E3015"), thumb
    assert data["sync"]["configured"] is True
    assert data["sync"]["status"] == "ok"
    snap = data["history"][-1]
    assert snap["views"] == 920 and snap["reach"] == 770 and snap["likes"] == 19, snap
    print("PASS first sync replaces placeholders with real stats")

    # 2. Credentials persisted (encrypted) so hourly auto-sync can run
    uid, tok = instagram_sync.get_credentials()
    # token was auto-refreshed during sync and the new one persisted
    assert uid == "17841400000000000" and tok == "REFRESHED_TOKEN", (uid, tok)
    stored = db.get_setting("ig_access_token_enc")
    assert stored and "TEST_TOKEN" not in stored, "token must be encrypted at rest"
    print("PASS credentials persisted encrypted")

    # 3. Insights failure must NOT zero out previously synced numbers
    fail_insights_for.add("m3")
    INSIGHTS["m1"] = {"views": 350, "reach": 260}
    instagram_sync.sync_instagram()
    data = db.get_public_site_data()
    by_title = {v["title"]: v for v in data["videos"]}
    assert by_title["Dil ki baat"]["views"] == 500, by_title["Dil ki baat"]
    assert by_title["First vlog"]["views"] == 350
    print("PASS insights failure keeps old numbers, others still update")

    # 4. Media deleted on Instagram disappears from the site + totals
    fail_insights_for.clear()
    MEDIA["data"] = [m for m in MEDIA["data"] if m["id"] != "m2"]
    PROFILE["media_count"] = 2
    instagram_sync.sync_instagram()
    data = db.get_public_site_data()
    assert [v["title"] for v in data["videos"]] == ["Dil ki baat", "First vlog"]
    assert data["history"][-1]["views"] == 850, data["history"][-1]
    print("PASS deleted media removed from site and totals")

    # 5. Missing credentials -> clear error, recorded for admin dashboard
    db.set_setting("ig_access_token_enc", "")
    db.set_setting("ig_user_id", "")
    try:
        instagram_sync.sync_instagram()
        raise AssertionError("expected InstagramSyncError")
    except instagram_sync.InstagramSyncError as e:
        assert "IG_ACCESS_TOKEN" in str(e)
    assert instagram_sync.sync_status()["status"] == "error"
    print("PASS missing credentials error is clear and recorded")

    print("\nAll Instagram sync tests passed.")


if __name__ == "__main__":
    main()
