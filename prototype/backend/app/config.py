"""Runtime settings, read once from the environment.

LIFETHREAD_DEV=1          dev mode: OTPs are printed to this terminal and echoed to the UI dev banner.
                          Never set this in production.
LIFETHREAD_DB             SQLite path (default backend/data/lifethread.db)
LIFETHREAD_DATA_KEY       base64 32-byte key for field encryption + blind indexes. If unset, a key file is
                          created at backend/data/.data_key (dev convenience only — use a KMS/secret store in prod).
LIFETHREAD_COOKIE_SECURE  1 to mark the session cookie Secure (required when served over HTTPS)
LIFETHREAD_ORIGIN         the web app's origin, e.g. https://app.example.in (default http://localhost:5173).
                          Several may be given, comma-separated; the first is the main one (used for passkeys).
LIFETHREAD_RP_ID          WebAuthn relying-party id (default: hostname of the main origin)
LIFETHREAD_TRUST_PROXY    1 to take the client IP from X-Forwarded-For (only behind a proxy you control)

On Vercel (VERCEL=1 is set by the platform): the database goes to /tmp, the cookie is Secure, the proxy is
trusted, the deployment's own URLs are allowed origins, and LIFETHREAD_DATA_KEY is required, because every
server instance must share one key.
"""
import base64
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

BACKEND = Path(__file__).resolve().parent.parent


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes")


ON_VERCEL = bool(os.environ.get("VERCEL"))


def _load_key(data_dir: Path) -> bytes:
    raw = os.environ.get("LIFETHREAD_DATA_KEY")
    if not raw and ON_VERCEL:
        raise RuntimeError("Set LIFETHREAD_DATA_KEY in the Vercel project settings (base64 of 32 random bytes). "
                           "See README, section Deploying to Vercel.")
    if raw:
        key = base64.b64decode(raw)
    else:
        path = data_dir / ".data_key"
        if not path.exists():
            data_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(base64.b64encode(secrets.token_bytes(32)).decode())
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        key = base64.b64decode(path.read_text().strip())
    if len(key) != 32:
        raise RuntimeError("LIFETHREAD_DATA_KEY must decode to exactly 32 bytes")
    return key


@dataclass(frozen=True)
class Settings:
    dev: bool
    db_path: Path
    data_key: bytes
    cookie_secure: bool
    origin: str
    origins: frozenset
    rp_id: str
    trust_proxy: bool
    rp_name: str = "LifeThread"
    otp_ttl_s: int = 300            # codes expire after 5 minutes
    otp_max_attempts: int = 5       # wrong guesses before a code is burned
    otp_resend_cooldown_s: int = 30
    otp_per_contact_per_hour: int = 5
    otp_per_ip_per_hour: int = 20
    login_per_ip_per_hour: int = 30
    session_idle_s: int = 30 * 60           # sign out after 30 min of inactivity…
    session_abs_s: int = 12 * 3600          # …or 12 h after sign-in
    session_remember_abs_s: int = 30 * 86400  # "Remember me" on a personal device
    ticket_ttl_s: int = 600         # time to finish sign-up after verifying a contact
    reauth_window_s: int = 5 * 60   # sensitive actions need a sign-in this recent


def _origins() -> list[str]:
    listed = [o.strip().rstrip("/") for o in os.environ.get("LIFETHREAD_ORIGIN", "").split(",") if o.strip()]
    if ON_VERCEL:
        # production domain first, then this deployment's own URLs (preview links work too)
        for var in ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL", "VERCEL_URL"):
            host = os.environ.get(var)
            if host:
                listed.append(f"https://{host}")
    if not listed:
        listed = ["http://localhost:5173"]
    return list(dict.fromkeys(listed))


def load() -> Settings:
    default_db = Path("/tmp/lifethread/lifethread.db") if ON_VERCEL else BACKEND / "data" / "lifethread.db"
    db = Path(os.environ.get("LIFETHREAD_DB", default_db))
    origins = _origins()
    return Settings(
        dev=_flag("LIFETHREAD_DEV"),
        db_path=db,
        data_key=_load_key(db.parent),
        cookie_secure=_flag("LIFETHREAD_COOKIE_SECURE") or ON_VERCEL,
        origin=origins[0],
        origins=frozenset(origins),
        rp_id=os.environ.get("LIFETHREAD_RP_ID") or (urlparse(origins[0]).hostname or "localhost"),
        trust_proxy=_flag("LIFETHREAD_TRUST_PROXY") or ON_VERCEL,
    )


settings = load()
