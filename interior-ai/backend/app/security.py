import hashlib
import hmac
import secrets
import time
from collections import defaultdict

from . import config, db

ITERATIONS = 310_000
_failures = defaultdict(list)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    test = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return hmac.compare_digest(test.hex(), digest)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    db.run("DELETE FROM sessions WHERE expires_at<?", (time.time(),))
    db.run(
        "INSERT INTO sessions (token_hash,user_id,expires_at) VALUES (?,?,?)",
        (_hash_token(token), user_id, time.time() + config.SESSION_DAYS * 86400),
    )
    return token


def user_for_token(token):
    if not token:
        return None
    return db.one(
        "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id "
        "WHERE s.token_hash=? AND s.expires_at>? AND u.disabled=0",
        (_hash_token(token), time.time()),
    )


def end_session(token) -> None:
    if token:
        db.run("DELETE FROM sessions WHERE token_hash=?", (_hash_token(token),))


def too_many_attempts(key: str) -> bool:
    now = time.time()
    _failures[key] = [t for t in _failures[key] if now - t < 300]
    return len(_failures[key]) >= 8


def record_failure(key: str) -> None:
    _failures[key].append(time.time())
