"""Boarding capabilities and administrator TOTP checks."""
import base64
import hashlib
import hmac
import os
import struct
import time

def boarding_code(nonce):
    key = os.getenv("BOARDING_SECRET")
    if not key:
        if os.getenv("APP_ENV") == "production":
            raise RuntimeError("BOARDING_SECRET is required")
        key = "local-development-only"
    digest = hmac.new(key.encode(), nonce.encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(digest[:8], 'big') % 1000000:06d}"

def verify_totp(secret, code):
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        return False
    try:
        key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    except (ValueError, TypeError):
        return False
    if len(key) < 20:
        return False
    counter = int(time.time()) // 30
    for step in (-1, 0, 1):
        digest = hmac.new(key, struct.pack(">Q", counter + step), hashlib.sha1).digest()
        offset = digest[-1] & 15
        value = (int.from_bytes(digest[offset:offset+4], "big") & 0x7fffffff) % 1000000
        if hmac.compare_digest(f"{value:06d}", code):
            return True
    return False
