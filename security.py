"""Helpers for high-entropy guest capability tokens."""
import datetime
import hashlib

def guest_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def guest_expiry() -> str:
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=90)).isoformat()
