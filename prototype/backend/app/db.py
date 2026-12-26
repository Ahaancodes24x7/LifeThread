"""SQLite storage for accounts. The Promise Graph is NOT stored here: in this prototype it stays on the
user's device. Only what an account needs is kept, and contact details are encrypted."""
import sqlite3
import threading
import time
from contextlib import contextmanager

from .config import settings

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  name_enc TEXT NOT NULL,
  password_hash TEXT,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS contacts (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('email','phone')),
  value_enc TEXT NOT NULL,
  value_idx TEXT NOT NULL UNIQUE,
  verified_at INTEGER NOT NULL,
  is_primary INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS consents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  purpose TEXT NOT NULL CHECK (purpose IN ('terms','privacy_notice','marketing')),
  version TEXT NOT NULL,
  granted INTEGER NOT NULL,
  at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS otps (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  contact_idx TEXT NOT NULL,
  purpose TEXT NOT NULL,
  code_hash TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  used INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS otps_contact ON otps(contact_idx, purpose);
CREATE TABLE IF NOT EXISTS tickets (
  hash TEXT PRIMARY KEY,
  contact_kind TEXT NOT NULL,
  contact_enc TEXT NOT NULL,
  contact_idx TEXT NOT NULL,
  purpose TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL,
  last_seen INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  auth_at INTEGER NOT NULL,
  method TEXT NOT NULL,
  device TEXT NOT NULL,
  ip_prefix TEXT NOT NULL,
  remember INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS login_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  at INTEGER NOT NULL,
  method TEXT NOT NULL,
  device TEXT NOT NULL,
  ip_prefix TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS passkeys (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  public_key BLOB NOT NULL,
  sign_count INTEGER NOT NULL,
  label TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  last_used INTEGER
);
CREATE TABLE IF NOT EXISTS webauthn_challenges (
  hash TEXT PRIMARY KEY,
  challenge BLOB NOT NULL,
  user_id TEXT,
  kind TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rate_events (
  key TEXT NOT NULL,
  at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS rate_key ON rate_events(key, at);
CREATE TABLE IF NOT EXISTS deletion_receipts (
  id TEXT PRIMARY KEY,
  deleted_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS consent_ledger (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  action TEXT NOT NULL CHECK (action IN ('given','withdrawn','recorded')),
  purpose TEXT NOT NULL,
  data TEXT NOT NULL,
  recipient TEXT NOT NULL,
  notice_version TEXT NOT NULL,
  at INTEGER NOT NULL,
  prev_hash TEXT NOT NULL,
  row_hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ledger_user ON consent_ledger(user_id, seq);
"""

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        settings.db_path.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(settings.db_path, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA secure_delete=ON")  # overwrite deleted content on disk
    return _conn


@contextmanager
def tx():
    """Serialised write transaction."""
    with _lock:
        c = conn()
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise


def now() -> int:
    return int(time.time())


def purge_expired() -> None:
    t = now()
    with tx() as c:
        c.execute("DELETE FROM otps WHERE expires_at < ? OR used = 1", (t - 3600,))
        c.execute("DELETE FROM tickets WHERE expires_at < ?", (t,))
        c.execute("DELETE FROM sessions WHERE expires_at < ?", (t,))
        c.execute("DELETE FROM webauthn_challenges WHERE expires_at < ?", (t,))
        c.execute("DELETE FROM rate_events WHERE at < ?", (t - 86400,))
        # keep 90 days of sign-in history for the user's own security review, no more
        c.execute("DELETE FROM login_events WHERE at < ?", (t - 90 * 86400,))
