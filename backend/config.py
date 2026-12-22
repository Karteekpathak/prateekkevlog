"""Environment-driven configuration for Prateekkevlog full-stack server."""

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _load_dotenv() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv()

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8000"))
DB_PATH = Path(os.environ.get("DB_PATH", str(DATA_DIR / "prateekkevlog.db")))
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "karteekpathak@gmail.com").strip().lower()
ADMIN_PASSWORD_ENV = os.environ.get("ADMIN_PASSWORD", "").strip()
CREDENTIALS_FILE = DATA_DIR / ".admin_credentials.txt"

# Persist a stable random signing secret per installation if not set via env
_SECRET_FILE = DATA_DIR / ".session_secret"


def get_session_secret() -> bytes:
    env_secret = os.environ.get("SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    if _SECRET_FILE.is_file():
        return _SECRET_FILE.read_text(encoding="utf-8").strip().encode("utf-8")
    secret = secrets.token_hex(32)
    _SECRET_FILE.write_text(secret, encoding="utf-8")
    try:
        os.chmod(_SECRET_FILE, 0o600)
    except OSError:
        pass
    return secret.encode("utf-8")


SESSION_COOKIE = "pkv_session"
VISITOR_COOKIE = "pkv_visitor"
SESSION_TTL_SECONDS = 60 * 60 * 24  # 24 hours
MAX_BODY_BYTES = 64 * 1024  # 64 KB
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "").lower() in ("1", "true", "yes")
IG_USER_ID_ENV = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN_ENV = os.environ.get("IG_ACCESS_TOKEN", "").strip()

# Automatic Instagram sync: runs on startup, then every interval (default
# 10 minutes). Set IG_AUTO_SYNC=false to disable, IG_SYNC_INTERVAL_SECONDS to
# change the cadence (minimum 5 minutes to stay well inside API rate limits).
IG_AUTO_SYNC = os.environ.get("IG_AUTO_SYNC", "true").lower() not in ("0", "false", "no")
try:
    IG_SYNC_INTERVAL_SECONDS = max(300, int(os.environ.get("IG_SYNC_INTERVAL_SECONDS", "600")))
except ValueError:
    IG_SYNC_INTERVAL_SECONDS = 600
