"""Marketplace, safety, and operator features that stay inside this server.

Email and SMS are sent only when SMTP or SMS_WEBHOOK is configured. A development
server can show a one-time code. Payment webhooks are accepted only with a matching
signature. This module does not grant transport licences or POPIA approval.
"""
import os, re, json, hmac, hashlib, secrets, datetime, threading, base64, urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
SAST = datetime.timezone(datetime.timedelta(hours=2))
METRICS = {"requests": 0, "errors": 0, "alerts": 0}
_metric_lock = threading.Lock()
EXTERNAL = {
    "independent_security_assessment": "An outside assessor has to test the deployed system. This repository cannot sign that off.",
    "transport_compliance": "A transport authority has to decide which operator licences apply. The app cannot approve them.",
    "popia_approval": "The responsible party has to complete a POPIA review. The app cannot mark that review approved.",
}
PROVINCES = (
    ("EC", "Eastern Cape"), ("FS", "Free State"), ("GP", "Gauteng"), ("KZN", "KwaZulu-Natal"),
    ("LP", "Limpopo"), ("MP", "Mpumalanga"), ("NC", "Northern Cape"), ("NW", "North West"),
    ("WC", "Western Cape"), ("National", "National"),
)
COMPANY_KINDS = ("Transport operator", "Taxi association", "University", "Employer", "Community", "Corporate")
DOC_KINDS = ("identity", "licence", "pdp", "insurance")

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def today():
    return datetime.datetime.now(SAST).date().isoformat()

def stamp(minutes):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutes)).isoformat()

def rows(c, q, a=()):
    return [dict(r) for r in c.execute(q, a)]

def one(c, q, a=()):
    return c.execute(q, a).fetchone()

def fail(status, msg):
    raise ValueError((status, msg))

def text(d, k, n=200, required=True):
    v = " ".join(str(d.get(k, "")).split())
    if (required and not v) or len(v) > n:
        fail(400, "Invalid " + k)
    return v

def integer(d, k, lo, hi):
    v = d.get(k)
    if type(v) is not int or not lo <= v <= hi:
        fail(400, "Invalid " + k)
    return v

def coord(d, k):
    raw = d.get(k)
    if raw in (None, ""):
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        fail(400, "Invalid " + k)
    limit = 90 if "lat" in k else 180
    if abs(v) > limit:
        fail(400, "Invalid " + k)
    return round(v, 6)

def need(u):
    if not u:
        fail(401, "Sign in required")

def admin(u):
    need(u)
    if u["role"] != "admin":
        fail(403, "Not authorised")

def bump(name):
    with _metric_lock:
        METRICS[name] = METRICS.get(name, 0) + 1

def alert(message):
    bump("alerts")
    print("ALERT " + str(message)[:300], flush=True)
    url = os.getenv("ALERT_WEBHOOK", "")
    if not url:
        return
    try:
        req = urllib.request.Request(url, data=json.dumps({"text": str(message)[:500]}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass

def data_root():
    base = os.getenv("DATA_DIR")
    if not base:
        db_path = os.getenv("DB_PATH")
        base = str(Path(db_path).parent / "rl-data") if db_path else str(ROOT / "data")
    path = Path(base)
    path.mkdir(parents=True, exist_ok=True)
    return path

def document_key():
    env = os.getenv("DOCUMENT_KEY", "")
    if len(env) >= 16:
        material = env.encode()
    else:
        path = data_root() / "document.key"
        if not path.exists():
            path.write_bytes(secrets.token_bytes(32))
        material = path.read_bytes()
    return hashlib.scrypt(material, salt=b"ridelink-doc-v1", n=16384, r=8, p=1, dklen=32)

def seal(data):
    key = document_key()
    nonce = secrets.token_bytes(16)
    stream = b"".join(hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest() for i in range((len(data) // 32) + 1))
    body = bytes(a ^ b for a, b in zip(data, stream))
    mac = hmac.new(key, nonce + body, hashlib.sha256).digest()
    return nonce + mac + body

def open_sealed(blob):
    if len(blob) < 48:
        fail(400, "Document is unreadable")
    key = document_key()
    nonce, mac, body = blob[:16], blob[16:48], blob[48:]
    if not hmac.compare_digest(mac, hmac.new(key, nonce + body, hashlib.sha256).digest()):
        fail(400, "Document is unreadable")
    stream = b"".join(hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest() for i in range((len(body) // 32) + 1))
    return bytes(a ^ b for a, b in zip(body, stream))

def local_mail():
    return os.getenv("APP_ENV") != "production" and not os.getenv("SMTP_HOST")

def local_sms():
    return os.getenv("APP_ENV") != "production" and not os.getenv("SMS_WEBHOOK")

def send_email(to, code):
    if local_mail():
        return "local"
    if not os.getenv("SMTP_HOST"):
        fail(503, "Email delivery is not configured")
    import smtplib
    from email.message import EmailMessage
    msg = EmailMessage()
    msg["Subject"] = "Your RideLink code"
    msg["From"] = os.getenv("SMTP_FROM", "noreply@localhost")
    msg["To"] = to
    msg.set_content("Your RideLink code is %s. It expires in 15 minutes." % code)
    try:
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=10) as smtp:
            if os.getenv("SMTP_USER"):
                smtp.starttls()
                smtp.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(msg)
    except Exception:
        fail(502, "Email could not be sent")
    return "sent"

def send_sms(phone, code):
    if local_sms():
        return "local"
    url = os.getenv("SMS_WEBHOOK", "")
    if not url:
        fail(503, "SMS delivery is not configured")
    try:
        req = urllib.request.Request(url, data=json.dumps({"to": phone, "code": code}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
    except Exception:
        fail(502, "SMS could not be sent")
    return "sent"

def issue_code(c, purpose, subject, uid=None):
    raw = "%06d" % secrets.randbelow(1000000)
    digest = hashlib.sha256(("%s:%s:%s" % (purpose, subject, raw)).encode()).hexdigest()
    c.execute("INSERT INTO verifications(uid,purpose,subject,digest,expires,used) VALUES(?,?,?,?,?,0)", (uid, purpose, subject, digest, stamp(15)))
    channel = send_sms(subject, raw) if purpose in ("phone", "guest") else send_email(subject, raw)
    return raw if channel == "local" else None

def check_code(c, purpose, subject, raw):
    if not re.fullmatch(r"\d{6}", str(raw or "")):
        fail(401, "Code is invalid or expired")
    digest = hashlib.sha256(("%s:%s:%s" % (purpose, subject, raw)).encode()).hexdigest()
    row = one(c, "SELECT id FROM verifications WHERE purpose=? AND subject=? AND digest=? AND used=0 AND expires>? ORDER BY id DESC", (purpose, subject, digest, now()))
    if not row:
        fail(401, "Code is invalid or expired")
    c.execute("UPDATE verifications SET used=1 WHERE id=?", (row["id"],))
    return row

def totp_at(secret, step):
    digest = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    off = digest[-1] & 15
    code = int.from_bytes(digest[off:off + 4], "big") & 0x7fffffff
    return "%06d" % (code % 1000000)

def b32(raw):
    return base64.b32encode(raw).decode().rstrip("=")

def b32decode(value):
    pad = "=" * ((8 - len(value) % 8) % 8)
    return base64.b32decode(value + pad, casefold=True)

def audit(c, uid, action, target):
    c.execute("INSERT INTO audits(uid,action,target,created) VALUES(?,?,?,?)", (uid, action, target or 0, now()))

def ensure(c, ensure_column):
    pg = bool(os.getenv("DATABASE_URL"))
    ident = "INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY" if pg else "INTEGER PRIMARY KEY"
    for table, name, definition in (
        ("users", "email_verified", "INTEGER NOT NULL DEFAULT 0"),
        ("users", "phone_verified", "INTEGER NOT NULL DEFAULT 0"),
        ("users", "mfa_enabled", "INTEGER NOT NULL DEFAULT 0"),
        ("users", "mfa_secret", "TEXT"),
        ("users", "identity_until", "TEXT"),
        ("users", "identity_pending", "INTEGER NOT NULL DEFAULT 0"),
        ("users", "referral", "TEXT"),
        ("users", "credit", "INTEGER NOT NULL DEFAULT 0"),
        ("vehicles", "company_id", "INTEGER"),
        ("trips", "region", "TEXT NOT NULL DEFAULT 'National'"),
        ("trips", "return_of", "INTEGER"),
        ("trips", "schedule_id", "INTEGER"),
        ("trips", "pickup", "TEXT"),
        ("trips", "dropoff", "TEXT"),
        ("trips", "pickup_lat", "REAL"),
        ("trips", "pickup_lng", "REAL"),
        ("trips", "drop_lat", "REAL"),
        ("trips", "drop_lng", "REAL"),
        ("trips", "place_verified", "INTEGER NOT NULL DEFAULT 0"),
    ):
        ensure_column(c, table, name, definition)
    for sql in (
        "CREATE TABLE IF NOT EXISTS verifications(id %s,uid INTEGER,purpose TEXT,subject TEXT,digest TEXT,expires TEXT,used INTEGER NOT NULL DEFAULT 0)" % ident,
        "CREATE TABLE IF NOT EXISTS documents(id %s,uid INTEGER,kind TEXT,filename TEXT,mime TEXT,bytes INTEGER,stored TEXT,status TEXT DEFAULT 'pending',created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS recovery_codes(id %s,uid INTEGER,digest TEXT,used INTEGER NOT NULL DEFAULT 0)" % ident,
        "CREATE TABLE IF NOT EXISTS mfa_replay(uid INTEGER NOT NULL,step INTEGER NOT NULL,PRIMARY KEY(uid,step))",
        "CREATE TABLE IF NOT EXISTS mfa_tickets(id %s,digest TEXT,uid INTEGER,expires TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS locations(id %s,trip INTEGER,lat REAL,lng REAL,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS shares(id %s,trip INTEGER,name TEXT,phone TEXT,digest TEXT,expires TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS companies(id %s,name TEXT,kind TEXT,owner INTEGER,region TEXT,status TEXT DEFAULT 'pending',parcel_ok INTEGER NOT NULL DEFAULT 0,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS memberships(id %s,company INTEGER,uid INTEGER,role TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS assignments(id %s,vehicle INTEGER,driver INTEGER,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS schedules(id %s,uid INTEGER,vehicle INTEGER,origin TEXT,destination TEXT,weekday INTEGER,hour INTEGER,minute INTEGER,seats INTEGER,price INTEGER,region TEXT,active INTEGER NOT NULL DEFAULT 1)" % ident,
        "CREATE TABLE IF NOT EXISTS waitlist(id %s,trip INTEGER,uid INTEGER,name TEXT,phone TEXT,seats INTEGER,status TEXT DEFAULT 'open',created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS ratings(id %s,booking INTEGER,uid INTEGER,score INTEGER,comment TEXT,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS payments(id %s,booking INTEGER,uid INTEGER,amount INTEGER,status TEXT,provider TEXT,reference TEXT,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS refunds(id %s,payment INTEGER,uid INTEGER,amount INTEGER,reason TEXT,status TEXT,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS payouts(id %s,driver INTEGER,amount INTEGER,note TEXT,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS disputes(id %s,booking INTEGER,uid INTEGER,reason TEXT,status TEXT DEFAULT 'open',created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS subscriptions(id %s,uid INTEGER,plan TEXT,status TEXT,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS plans(id %s,slug TEXT UNIQUE,name TEXT,amount INTEGER)" % ident,
        "CREATE TABLE IF NOT EXISTS journeys(id %s,uid INTEGER,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS legs(id %s,journey INTEGER,trip INTEGER,position INTEGER)" % ident,
        "CREATE TABLE IF NOT EXISTS credits(id %s,uid INTEGER,amount INTEGER,reason TEXT,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS devices(id %s,uid INTEGER,token TEXT,created TEXT)" % ident,
        "CREATE TABLE IF NOT EXISTS regions(id %s,code TEXT UNIQUE,name TEXT,enabled INTEGER NOT NULL DEFAULT 1)" % ident,
        "CREATE TABLE IF NOT EXISTS retention_runs(id %s,removed INTEGER,created TEXT)" % ident,
    ):
        c.execute(sql)
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_referral ON users(referral)")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ratings_once ON ratings(booking, uid)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_locations_trip ON locations(trip, id)")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_devices_token ON devices(token)")
    for code, name in PROVINCES:
        c.execute("INSERT OR IGNORE INTO regions(code,name,enabled) VALUES(?,?,1)", (code, name))
    c.execute("INSERT OR IGNORE INTO plans(slug,name,amount) VALUES('free','Personal',0)")
    c.execute("INSERT OR IGNORE INTO plans(slug,name,amount) VALUES('operator','Operator tools',0)")
    c.execute("INSERT OR IGNORE INTO schema_versions VALUES(2,?)", (now(),))

def profile(c, uid):
    row = one(c, "SELECT email_verified,phone_verified,mfa_enabled,identity_until,identity_pending,referral,credit,role FROM users WHERE id=?", (uid,))
    if not row:
        return {}
    if not row["referral"]:
        c.execute("UPDATE users SET referral=? WHERE id=? AND referral IS NULL", (secrets.token_hex(4), uid))
        row = one(c, "SELECT email_verified,phone_verified,mfa_enabled,identity_until,identity_pending,referral,credit,role FROM users WHERE id=?", (uid,))
    return {
        "email_verified": row["email_verified"], "phone_verified": row["phone_verified"], "mfa_enabled": row["mfa_enabled"],
        "identity_until": row["identity_until"], "identity_pending": row["identity_pending"], "referral": row["referral"],
        "credit": row["credit"],
    }

def after_register(c, user, referral):
    if not user:
        return
    if not one(c, "SELECT referral FROM users WHERE id=?", (user["id"],))["referral"]:
        c.execute("UPDATE users SET referral=? WHERE id=? AND referral IS NULL", (secrets.token_hex(4), user["id"]))
    if referral:
        try:
            claim_referral(c, user, str(referral).strip(), quiet=True)
        except ValueError:
            pass

def claim_referral(c, user, code, quiet=False):
    if not code:
        if quiet:
            return
        fail(400, "Invalid code")
    owner = one(c, "SELECT id FROM users WHERE referral=? AND id<>?", (code, user["id"]))
    if not owner:
        if quiet:
            return
        fail(404, "Referral code not found")
    if one(c, "SELECT id FROM credits WHERE uid=? AND reason LIKE 'referral:%'", (user["id"],)):
        if quiet:
            return
        fail(409, "A referral was already applied")
    for person in (user["id"], owner["id"]):
        c.execute("INSERT INTO credits(uid,amount,reason,created) VALUES(?,?,?,?)", (person, 2000, "referral:" + code, now()))
        c.execute("UPDATE users SET credit=credit+2000 WHERE id=?", (person,))

def assert_driver(c, uid):
    row = one(c, "SELECT identity_pending,identity_until FROM users WHERE id=?", (uid,))
    if not row:
        return
    if row["identity_pending"]:
        fail(403, "Identity reconfirmation is waiting for an administrator")
    if row["identity_until"] and str(row["identity_until"]) < today():
        fail(403, "Identity reconfirmation is due")

def save_trip_extra(c, trip_id, d):
    region = " ".join(str(d.get("region") or "").split())[:16]
    if region:
        if not one(c, "SELECT code FROM regions WHERE code=? AND enabled=1", (region,)):
            fail(400, "Region is not available")
        c.execute("UPDATE trips SET region=? WHERE id=?", (region, trip_id))
    pickup = " ".join(str(d.get("pickup") or "").split())[:200]
    dropoff = " ".join(str(d.get("dropoff") or "").split())[:200]
    plat, plng = coord(d, "pickup_lat"), coord(d, "pickup_lng")
    dlat, dlng = coord(d, "drop_lat"), coord(d, "drop_lng")
    if pickup or dropoff or plat is not None:
        c.execute("UPDATE trips SET pickup=?,dropoff=?,pickup_lat=?,pickup_lng=?,drop_lat=?,drop_lng=? WHERE id=?", (pickup, dropoff, plat, plng, dlat, dlng, trip_id))

def after_seat_freed(c, trip_id):
    row = one(c, "SELECT uid FROM waitlist WHERE trip=? AND status='open' ORDER BY id LIMIT 1", (trip_id,))
    if row and row["uid"]:
        import server
        server.notify_user(c, row["uid"], "A seat opened on a trip you are waiting for.", "#trip/%s" % trip_id)

def fanout(c, uid, body):
    url = os.getenv("PUSH_WEBHOOK", "")
    if not url or not uid:
        return
    try:
        req = urllib.request.Request(url, data=json.dumps({"uid": uid, "body": str(body)[:300]}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass

def mfa_required(c, user):
    row = one(c, "SELECT mfa_enabled FROM users WHERE id=?", (user["id"],))
    return bool(row and row["mfa_enabled"])

def begin_mfa(c, uid):
    token = secrets.token_urlsafe(32)
    c.execute("INSERT INTO mfa_tickets(digest,uid,expires) VALUES(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), uid, stamp(5)))
    return token

def accept_step(c, uid, secret, code):
    if not re.fullmatch(r"\d{6}", str(code or "")):
        fail(401, "Invalid authentication code")
    import sqlite3
    current = int(datetime.datetime.now(datetime.timezone.utc).timestamp()) // 30
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(totp_at(secret, step), str(code)):
            try:
                c.execute("INSERT INTO mfa_replay(uid,step) VALUES(?,?)", (uid, step))
            except sqlite3.IntegrityError:
                fail(401, "Code already used")
            return
    fail(401, "Invalid authentication code")

def health(c):
    c.execute("SELECT 1").fetchone()
    import database
    return {"status": "ok", "database": "up", "pool": database.pool_size()}

def retain(c):
    removed = 0
    day = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).isoformat()
    year = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=365)).isoformat()
    for sql, args in (
        ("DELETE FROM locations WHERE created<?", (day,)),
        ("DELETE FROM verifications WHERE expires<?", (now(),)),
        ("DELETE FROM mfa_tickets WHERE expires<?", (now(),)),
        ("DELETE FROM shares WHERE expires<?", (now(),)),
        ("DELETE FROM messages WHERE created<? AND booking IN (SELECT id FROM bookings WHERE status IN ('completed','cancelled'))", (year,)),
        ("DELETE FROM support WHERE status='closed' AND created<?", (year,)),
    ):
        cur = c.execute(sql, args)
        removed += getattr(cur, "rowcount", 0) or 0
    cur = c.execute("UPDATE bookings SET name='Redacted guest', phone='' WHERE secret_expires<? AND uid IS NULL AND status IN ('completed','cancelled') AND name<>'Redacted guest'", (now(),))
    removed += getattr(cur, "rowcount", 0) or 0
    c.execute("INSERT INTO retention_runs(removed,created) VALUES(?,?)", (removed, now()))
    return removed

def company_ids(c, uid):
    owned = [r["id"] for r in rows(c, "SELECT id FROM companies WHERE owner=?", (uid,))]
    joined = [r["company"] for r in rows(c, "SELECT company FROM memberships WHERE uid=?", (uid,))]
    return sorted(set(owned + joined))

def route(handler, c, path, post, query, d, u, uid, ip):
    key = ("POST " if post else "GET ") + path
    fn = ROUTES.get(key)
    if not fn:
        return False
    fn(handler, c, query, d, u, uid, ip)
    return True

def email_start(handler, c, query, d, u, uid, ip):
    import server
    need(u)
    server.limit("email:" + str(uid), 5, 3600)
    code = issue_code(c, "email", u["email"], uid)
    handler.write(c, {"ok": True, **({"dev_code": code} if code else {})})

def email_confirm(handler, c, query, d, u, uid, ip):
    need(u)
    check_code(c, "email", u["email"], d.get("code"))
    c.execute("UPDATE users SET email_verified=1 WHERE id=?", (uid,))
    handler.write(c, {"ok": True})

def phone_start(handler, c, query, d, u, uid, ip):
    import server
    need(u)
    server.limit("phone:" + str(uid), 5, 3600)
    if not u["phone"]:
        fail(400, "Add a phone number first")
    code = issue_code(c, "phone", u["phone"], uid)
    handler.write(c, {"ok": True, **({"dev_code": code} if code else {})})

def phone_confirm(handler, c, query, d, u, uid, ip):
    need(u)
    check_code(c, "phone", u["phone"], d.get("code"))
    c.execute("UPDATE users SET phone_verified=1 WHERE id=?", (uid,))
    handler.write(c, {"ok": True})

def recover_start(handler, c, query, d, u, uid, ip):
    import server
    server.limit("recover:" + ip, 8, 3600)
    email = text(d, "email").lower()
    user = one(c, "SELECT id,email FROM users WHERE email=? AND active=1", (email,))
    code = issue_code(c, "reset", email, user["id"] if user else None) if user else None
    handler.write(c, {"ok": True, **({"dev_code": code} if code else {})})

def recover_confirm(handler, c, query, d, u, uid, ip):
    import server
    email = text(d, "email").lower()
    password = text(d, "password", 128)
    if len(password) < 10:
        fail(400, "Password must be at least 10 characters")
    check_code(c, "reset", email, d.get("code"))
    user = one(c, "SELECT id FROM users WHERE email=? AND active=1", (email,))
    if not user:
        fail(401, "Code is invalid or expired")
    salt = secrets.token_hex(16)
    c.execute("UPDATE users SET salt=?, pw=? WHERE id=?", (salt, server.hashpw(password, salt), user["id"]))
    c.execute("DELETE FROM sessions WHERE uid=?", (user["id"],))
    audit(c, user["id"], "password_reset", user["id"])
    handler.write(c, {"ok": True})

def guest_recover(handler, c, query, d, u, uid, ip):
    import server
    server.limit("guest-recover:" + ip, 8, 3600)
    phone = text(d, "phone", 30)
    booking = one(c, "SELECT id FROM bookings WHERE phone=? AND status IN ('pending','accepted','boarded') AND secret_expires>? ORDER BY id DESC", (phone, now()))
    code = issue_code(c, "guest", phone, None) if booking else None
    handler.write(c, {"ok": True, **({"dev_code": code} if code else {})})

def guest_recover_confirm(handler, c, query, d, u, uid, ip):
    from security import guest_digest, guest_expiry
    phone = text(d, "phone", 30)
    check_code(c, "guest", phone, d.get("code"))
    booking = one(c, "SELECT id FROM bookings WHERE phone=? AND status IN ('pending','accepted','boarded') AND secret_expires>? ORDER BY id DESC", (phone, now()))
    if not booking:
        fail(404, "No active booking for that phone")
    secret = secrets.token_urlsafe(24)
    c.execute("UPDATE bookings SET secret=?, secret_expires=? WHERE id=?", (guest_digest(secret), guest_expiry(), booking["id"]))
    handler.write(c, {"ok": True, "reference": booking["id"], "secret": secret, "type": "booking"})

def upload_document(handler, c, query, d, u, uid, ip):
    import server
    need(u)
    server.limit("doc:" + str(uid), 10, 3600)
    kind = text(d, "kind", 20)
    if kind not in DOC_KINDS:
        fail(400, "Invalid kind")
    filename = text(d, "filename", 120)
    try:
        raw = base64.b64decode(str(d.get("content_base64") or ""), validate=True)
    except Exception:
        fail(400, "Invalid document")
    if not 32 <= len(raw) <= 1_200_000:
        fail(400, "Invalid document")
    if raw.startswith(b"%PDF"):
        mime = "application/pdf"
    elif raw.startswith(b"\x89PNG"):
        mime = "image/png"
    elif raw.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    else:
        fail(400, "Upload a PDF, PNG, or JPEG")
    if c.execute("SELECT COUNT(*) FROM documents WHERE uid=?", (uid,)).fetchone()[0] >= 8:
        fail(409, "Document limit reached")
    stored = secrets.token_hex(16)
    (data_root() / "documents").mkdir(parents=True, exist_ok=True)
    (data_root() / "documents" / stored).write_bytes(seal(raw))
    c.execute("INSERT INTO documents(uid,kind,filename,mime,bytes,stored,status,created) VALUES(?,?,?,?,?,?, 'pending', ?)", (uid, kind, filename, mime, len(raw), stored, now()))
    handler.write(c, {"ok": True})

def list_documents(handler, c, query, d, u, uid, ip):
    need(u)
    own = rows(c, "SELECT id,kind,filename,mime,bytes,status,created FROM documents WHERE uid=? ORDER BY id DESC", (uid,))
    queue = rows(c, "SELECT d.id,d.kind,d.filename,d.status,d.created,u.name,u.email FROM documents d JOIN users u ON u.id=d.uid ORDER BY d.id DESC LIMIT 50") if u["role"] == "admin" else []
    handler.reply({"documents": own, "queue": queue})

def download_document(handler, c, query, d, u, uid, ip):
    need(u)
    import server
    row = one(c, "SELECT * FROM documents WHERE id=?", (server.qint(query, "id"),))
    if not row or (row["uid"] != uid and u["role"] != "admin"):
        fail(404, "Document not found")
    path = data_root() / "documents" / row["stored"]
    if not path.is_file():
        fail(404, "Document not found")
    name = re.sub(r"[^A-Za-z0-9._-]", "", row["filename"])[:80] or "document"
    handler.reply_raw(open_sealed(path.read_bytes()), 200, row["mime"], [("Content-Disposition", 'attachment; filename="%s"' % name)])

def review_document(handler, c, query, d, u, uid, ip):
    admin(u)
    status = text(d, "status", 20)
    if status not in ("approved", "rejected"):
        fail(400, "Invalid status")
    row = one(c, "SELECT id,uid FROM documents WHERE id=?", (integer(d, "id", 1, 2**31),))
    if not row:
        fail(404, "Document not found")
    c.execute("UPDATE documents SET status=? WHERE id=?", (status, row["id"]))
    audit(c, uid, "document_" + status, row["id"])
    import server
    server.notify_user(c, row["uid"], "An identity document was %s." % status, "#documents")
    handler.write(c, {"ok": True})

def mfa_start(handler, c, query, d, u, uid, ip):
    admin(u)
    if one(c, "SELECT mfa_enabled FROM users WHERE id=?", (uid,))["mfa_enabled"]:
        fail(409, "MFA is already on")
    secret = secrets.token_bytes(20)
    encoded = b32(secret)
    c.execute("UPDATE users SET mfa_secret=? WHERE id=?", (encoded, uid))
    codes = [secrets.token_hex(4) for _ in range(8)]
    c.execute("DELETE FROM recovery_codes WHERE uid=?", (uid,))
    for code in codes:
        c.execute("INSERT INTO recovery_codes(uid,digest,used) VALUES(?,?,0)", (uid, hashlib.sha256(code.encode()).hexdigest()))
    handler.write(c, {"ok": True, "secret": encoded, "uri": "otpauth://totp/RideLink:%s?secret=%s&issuer=RideLink" % (u["email"], encoded), "recovery_codes": codes})

def mfa_confirm(handler, c, query, d, u, uid, ip):
    admin(u)
    row = one(c, "SELECT mfa_secret,mfa_enabled FROM users WHERE id=?", (uid,))
    if not row or not row["mfa_secret"]:
        fail(400, "Start MFA enrolment first")
    accept_step(c, uid, b32decode(row["mfa_secret"]), d.get("code"))
    c.execute("UPDATE users SET mfa_enabled=1 WHERE id=?", (uid,))
    audit(c, uid, "mfa_enabled", uid)
    handler.write(c, {"ok": True})

def mfa_disable(handler, c, query, d, u, uid, ip):
    import server
    admin(u)
    row = one(c, "SELECT salt,pw,mfa_secret FROM users WHERE id=?", (uid,))
    if not hmac.compare_digest(server.hashpw(text(d, "password", 128), row["salt"]), row["pw"]):
        fail(401, "Invalid credentials")
    accept_step(c, uid, b32decode(row["mfa_secret"]), d.get("code"))
    c.execute("UPDATE users SET mfa_enabled=0, mfa_secret=NULL WHERE id=?", (uid,))
    c.execute("DELETE FROM recovery_codes WHERE uid=?", (uid,))
    audit(c, uid, "mfa_disabled", uid)
    handler.write(c, {"ok": True})

def login_mfa(handler, c, query, d, u, uid, ip):
    import server
    server.limit("mfa:" + ip, 10, 600)
    ticket = str(d.get("ticket") or "")
    row = one(c, "SELECT id,uid FROM mfa_tickets WHERE digest=? AND expires>?", (hashlib.sha256(ticket.encode()).hexdigest(), now()))
    if not row:
        fail(401, "Sign-in step expired")
    user = one(c, "SELECT * FROM users WHERE id=? AND active=1", (row["uid"],))
    if not user or not user["mfa_enabled"] or not user["mfa_secret"]:
        fail(401, "Invalid authentication code")
    recovery = str(d.get("recovery") or "").strip()
    if recovery:
        match = one(c, "SELECT id FROM recovery_codes WHERE uid=? AND digest=? AND used=0", (user["id"], hashlib.sha256(recovery.encode()).hexdigest()))
        if not match:
            fail(401, "Invalid recovery code")
        c.execute("UPDATE recovery_codes SET used=1 WHERE id=?", (match["id"],))
    else:
        accept_step(c, user["id"], b32decode(user["mfa_secret"]), d.get("code"))
    c.execute("DELETE FROM mfa_tickets WHERE id=?", (row["id"],))
    handler.issue_session(c, user)

def identity_reconfirm(handler, c, query, d, u, uid, ip):
    import server
    need(u)
    row = one(c, "SELECT salt,pw FROM users WHERE id=?", (uid,))
    if not hmac.compare_digest(server.hashpw(text(d, "password", 128), row["salt"]), row["pw"]):
        fail(401, "Invalid credentials")
    if not one(c, "SELECT id FROM documents WHERE uid=? AND status='approved'", (uid,)):
        fail(409, "An administrator must approve an identity document first")
    c.execute("UPDATE users SET identity_pending=1, identity_until=NULL WHERE id=?", (uid,))
    handler.write(c, {"ok": True})

def identity_confirm(handler, c, query, d, u, uid, ip):
    admin(u)
    person = integer(d, "user", 1, 2**31)
    until = text(d, "until", 10)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", until) or until < today():
        fail(400, "Valid until date required")
    if not one(c, "SELECT id FROM documents WHERE uid=? AND status='approved'", (person,)):
        fail(409, "No approved identity document")
    c.execute("UPDATE users SET identity_pending=0, identity_until=? WHERE id=?", (until, person))
    audit(c, uid, "identity_confirmed", person)
    import server
    server.notify_user(c, person, "Identity reconfirmation was recorded until %s." % until, "#documents")
    handler.write(c, {"ok": True})

def trip_start(handler, c, query, d, u, uid, ip):
    need(u)
    c.execute("BEGIN IMMEDIATE")
    trip = one(c, "SELECT id,status FROM trips WHERE id=? AND uid=?", (integer(d, "id", 1, 2**31), uid))
    if not trip:
        fail(404, "Trip not found")
    if trip["status"] != "open":
        fail(409, "Only an open trip can start")
    c.execute("UPDATE trips SET status='enroute' WHERE id=?", (trip["id"],))
    audit(c, uid, "trip_started", trip["id"])
    handler.write(c, {"ok": True})

def track_post(handler, c, query, d, u, uid, ip):
    need(u)
    trip = integer(d, "trip", 1, 2**31)
    row = one(c, "SELECT status FROM trips WHERE id=? AND uid=?", (trip, uid))
    if not row:
        fail(404, "Trip not found")
    if row["status"] != "enroute":
        fail(409, "Tracking is available only while the journey is en route")
    lat, lng = coord(d, "lat"), coord(d, "lng")
    if lat is None or lng is None:
        fail(400, "Latitude and longitude are required")
    c.execute("INSERT INTO locations(trip,lat,lng,created) VALUES(?,?,?,?)", (trip, lat, lng, now()))
    handler.write(c, {"ok": True})

def track_get(handler, c, query, d, u, uid, ip):
    import server
    trip = server.qint(query, "trip")
    row = one(c, "SELECT uid,status,origin,destination,departure FROM trips WHERE id=?", (trip,))
    if not row:
        fail(404, "Trip not found")
    passenger = uid and one(c, "SELECT id FROM bookings WHERE trip=? AND uid=? AND status IN ('accepted','boarded','completed')", (trip, uid))
    if uid != row["uid"] and not passenger:
        fail(404, "Trip not found")
    points = rows(c, "SELECT lat,lng,created FROM locations WHERE trip=? ORDER BY id DESC LIMIT 20", (trip,))
    handler.reply({"status": row["status"], "origin": row["origin"], "destination": row["destination"], "departure": row["departure"], "points": points})

def share_create(handler, c, query, d, u, uid, ip):
    from security import guest_digest
    need(u)
    trip = integer(d, "trip", 1, 2**31)
    if not one(c, "SELECT id FROM trips WHERE id=? AND uid=? AND status IN ('open','enroute')", (trip, uid)):
        fail(404, "Trip not found")
    token = secrets.token_urlsafe(24)
    c.execute("INSERT INTO shares(trip,name,phone,digest,expires) VALUES(?,?,?,?,?)", (trip, text(d, "name"), text(d, "phone", 30), guest_digest(token), stamp(60 * 48)))
    handler.write(c, {"ok": True, "secret": token})

def share_get(handler, c, query, d, u, uid, ip):
    from security import guest_digest
    token = str(query.get("token") or "")
    if len(token) < 10:
        fail(404, "Share not found")
    row = one(c, "SELECT s.trip,t.origin,t.destination,t.departure,t.status,u.name AS driver FROM shares s JOIN trips t ON t.id=s.trip JOIN users u ON u.id=t.uid WHERE s.digest=? AND s.expires>?", (guest_digest(token), now()))
    if not row:
        fail(404, "Share not found")
    point = one(c, "SELECT lat,lng,created FROM locations WHERE trip=? ORDER BY id DESC LIMIT 1", (row["trip"],))
    handler.reply({"origin": row["origin"], "destination": row["destination"], "departure": row["departure"], "status": row["status"], "driver": row["driver"], "point": dict(point) if point else None})

def retention_route(handler, c, query, d, u, uid, ip):
    admin(u)
    handler.write(c, {"ok": True, "removed": retain(c)})

def metrics_route(handler, c, query, d, u, uid, ip):
    import database
    admin(u)
    with _metric_lock:
        snapshot = dict(METRICS)
    handler.reply({"metrics": snapshot, "pool": database.pool_size(), "retention": rows(c, "SELECT removed,created FROM retention_runs ORDER BY id DESC LIMIT 5")})

def compliance_route(handler, c, query, d, u, uid, ip):
    admin(u)
    handler.reply({"gates": [{"id": k, "status": "external", "detail": v} for k, v in EXTERNAL.items()], "note": "Implemented controls are in the product. External gates cannot be marked approved from this API."})

def create_company(handler, c, query, d, u, uid, ip):
    need(u)
    kind = text(d, "kind", 40)
    if kind not in COMPANY_KINDS:
        fail(400, "Invalid kind")
    c.execute("INSERT INTO companies(name,kind,owner,region,status,created) VALUES(?,?,?,?, 'pending', ?)", (text(d, "name"), kind, uid, text(d, "region", 16) if d.get("region") else "National", now()))
    handler.write(c, {"ok": True})

def add_member(handler, c, query, d, u, uid, ip):
    need(u)
    company = integer(d, "company", 1, 2**31)
    if not one(c, "SELECT id FROM companies WHERE id=? AND owner=?", (company, uid)):
        fail(403, "Not authorised")
    person = one(c, "SELECT id FROM users WHERE email=?", (text(d, "email").lower(),))
    if not person:
        fail(404, "Account not found")
    role = text(d, "role", 40)
    if one(c, "SELECT id FROM memberships WHERE company=? AND uid=?", (company, person["id"])):
        fail(409, "Already a member")
    c.execute("INSERT INTO memberships(company,uid,role) VALUES(?,?,?)", (company, person["id"], role))
    handler.write(c, {"ok": True})

def add_fleet(handler, c, query, d, u, uid, ip):
    import server
    need(u)
    company = integer(d, "company", 1, 2**31)
    if not one(c, "SELECT id FROM companies WHERE id=? AND owner=?", (company, uid)):
        fail(403, "Not authorised")
    kind = text(d, "kind", 40)
    if kind not in server.KINDS:
        fail(400, "Invalid type")
    plate = text(d, "plate", 20).upper()
    c.execute("INSERT INTO vehicles(uid,make,plate,seats,kind,notes,company_id) VALUES(?,?,?,?,?,?,?)", (uid, text(d, "make"), plate, integer(d, "seats", 1, 22), kind, "Fleet vehicle", company))
    handler.write(c, {"ok": True})

def assign_driver(handler, c, query, d, u, uid, ip):
    need(u)
    vehicle = integer(d, "vehicle", 1, 2**31)
    driver = integer(d, "driver", 1, 2**31)
    row = one(c, "SELECT company_id FROM vehicles WHERE id=?", (vehicle,))
    if not row or not row["company_id"] or not one(c, "SELECT id FROM companies WHERE id=? AND owner=?", (row["company_id"], uid)):
        fail(403, "Not authorised")
    if not one(c, "SELECT id FROM memberships WHERE company=? AND uid=?", (row["company_id"], driver)) and not one(c, "SELECT id FROM companies WHERE id=? AND owner=?", (row["company_id"], driver)):
        fail(409, "Driver is not in this company")
    c.execute("INSERT INTO assignments(vehicle,driver,created) VALUES(?,?,?)", (vehicle, driver, now()))
    handler.write(c, {"ok": True})

def operator_route(handler, c, query, d, u, uid, ip):
    need(u)
    ids = company_ids(c, uid)
    if not ids:
        handler.reply({"companies": [], "vehicles": [], "assignments": [], "trips": []})
        return
    marks = ",".join("?" for _ in ids)
    handler.reply({
        "companies": rows(c, "SELECT id,name,kind,region,status,parcel_ok FROM companies WHERE id IN (%s)" % marks, ids),
        "vehicles": rows(c, "SELECT id,make,plate,seats,kind,status,company_id FROM vehicles WHERE company_id IN (%s)" % marks, ids),
        "assignments": rows(c, "SELECT a.vehicle,a.driver,u.name FROM assignments a JOIN users u ON u.id=a.driver WHERE a.vehicle IN (SELECT id FROM vehicles WHERE company_id IN (%s))" % marks, ids),
        "trips": rows(c, "SELECT id,origin,destination,departure,status,vehicle FROM trips WHERE vehicle IN (SELECT id FROM vehicles WHERE company_id IN (%s)) ORDER BY id DESC LIMIT 50" % marks, ids),
    })

def create_schedule(handler, c, query, d, u, uid, ip):
    need(u)
    vehicle = integer(d, "vehicle", 1, 2**31)
    if not one(c, "SELECT id FROM vehicles WHERE id=? AND uid=?", (vehicle, uid)):
        fail(404, "Vehicle not found")
    c.execute("INSERT INTO schedules(uid,vehicle,origin,destination,weekday,hour,minute,seats,price,region,active) VALUES(?,?,?,?,?,?,?,?,?,?,1)", (
        uid, vehicle, text(d, "origin"), text(d, "destination"), integer(d, "weekday", 0, 6), integer(d, "hour", 0, 23), integer(d, "minute", 0, 59), integer(d, "seats", 1, 22), integer(d, "price", 0, 10000000), text(d, "region", 16) if d.get("region") else "National"))
    handler.write(c, {"ok": True})

def run_schedule(handler, c, query, d, u, uid, ip):
    need(u)
    row = one(c, "SELECT * FROM schedules WHERE id=? AND uid=? AND active=1", (integer(d, "id", 1, 2**31), uid))
    if not row:
        fail(404, "Schedule not found")
    vehicle = one(c, "SELECT * FROM vehicles WHERE id=?", (row["vehicle"],))
    if not vehicle or vehicle["status"] != "approved":
        fail(403, "Approved vehicle required")
    base = datetime.datetime.now(SAST).replace(tzinfo=None)
    departure = None
    for add in range(0, 14):
        day = base.date() + datetime.timedelta(days=add)
        if day.weekday() != row["weekday"]:
            continue
        when = datetime.datetime.combine(day, datetime.time(row["hour"], row["minute"]))
        if when > base:
            departure = when.isoformat(timespec="minutes")
            break
    if not departure:
        fail(409, "No upcoming departure")
    if one(c, "SELECT id FROM trips WHERE schedule_id=? AND departure=? AND status='open'", (row["id"], departure)):
        fail(409, "That departure is already listed")
    c.execute("INSERT INTO trips(uid,vehicle,origin,destination,departure,seats,price,notes,region,schedule_id) VALUES(?,?,?,?,?,?,?,?,?,?)", (uid, row["vehicle"], row["origin"], row["destination"], departure, row["seats"], row["price"], "Recurring schedule", row["region"] or "National", row["id"]))
    handler.write(c, {"ok": True, "departure": departure})

def return_trip(handler, c, query, d, u, uid, ip):
    need(u)
    row = one(c, "SELECT * FROM trips WHERE id=? AND uid=?", (integer(d, "id", 1, 2**31), uid))
    if not row:
        fail(404, "Trip not found")
    when = datetime.datetime.fromisoformat(row["departure"]) + datetime.timedelta(hours=8)
    if when <= datetime.datetime.now(SAST).replace(tzinfo=None):
        fail(400, "Return departure would be in the past")
    departure = when.isoformat(timespec="minutes")
    if one(c, "SELECT id FROM trips WHERE return_of=? AND status IN ('open','enroute')", (row["id"],)):
        fail(409, "A return trip already exists")
    c.execute("INSERT INTO trips(uid,vehicle,origin,destination,departure,seats,price,notes,region,return_of) VALUES(?,?,?,?,?,?,?,?,?,?)", (uid, row["vehicle"], row["destination"], row["origin"], departure, row["seats"], row["price"], "Return trip", row["region"] or "National", row["id"]))
    handler.write(c, {"ok": True, "departure": departure})

def join_waitlist(handler, c, query, d, u, uid, ip):
    need(u)
    trip = integer(d, "trip", 1, 2**31)
    if not one(c, "SELECT id FROM trips WHERE id=? AND status='open'", (trip,)):
        fail(404, "Trip not found")
    if one(c, "SELECT id FROM waitlist WHERE trip=? AND uid=? AND status='open'", (trip, uid)):
        fail(409, "Already on the waiting list")
    c.execute("INSERT INTO waitlist(trip,uid,name,phone,seats,status,created) VALUES(?,?,?,?,?,'open',?)", (trip, uid, u["name"], u["phone"], integer(d, "seats", 1, 22), now()))
    handler.write(c, {"ok": True})

def rate_booking(handler, c, query, d, u, uid, ip):
    need(u)
    import server
    booking = server.load_booking(c, integer(d, "booking", 1, 2**31))
    if not booking or booking["status"] != "completed" or uid not in (booking["passenger"], booking["owner"]):
        fail(404, "Completed booking not found")
    if one(c, "SELECT id FROM ratings WHERE booking=? AND uid=?", (booking["id"], uid)):
        fail(409, "Already rated")
    c.execute("INSERT INTO ratings(booking,uid,score,comment,created) VALUES(?,?,?,?,?)", (booking["id"], uid, integer(d, "score", 1, 5), text(d, "comment", 500, required=False), now()))
    handler.write(c, {"ok": True})

def verify_place(handler, c, query, d, u, uid, ip):
    admin(u)
    trip = integer(d, "trip", 1, 2**31)
    row = one(c, "SELECT pickup,dropoff FROM trips WHERE id=?", (trip,))
    if not row or not row["pickup"] or not row["dropoff"]:
        fail(409, "Pickup and drop-off are required")
    c.execute("UPDATE trips SET place_verified=1 WHERE id=?", (trip,))
    audit(c, uid, "place_verified", trip)
    handler.write(c, {"ok": True})

def market_route(handler, c, query, d, u, uid, ip):
    need(u)
    handler.reply({
        "schedules": rows(c, "SELECT id,origin,destination,weekday,hour,minute,seats,price,active FROM schedules WHERE uid=?", (uid,)),
        "waitlist": rows(c, "SELECT w.id,w.trip,w.seats,w.status,t.origin,t.destination FROM waitlist w JOIN trips t ON t.id=w.trip WHERE w.uid=? ORDER BY w.id DESC", (uid,)),
        "ratings": rows(c, "SELECT booking,score,comment,created FROM ratings WHERE uid=? ORDER BY id DESC LIMIT 20", (uid,)),
        "returns": rows(c, """SELECT id,origin,destination,departure FROM trips t WHERE uid=? AND status IN ('open','completed')
            AND NOT EXISTS (SELECT 1 FROM trips r WHERE r.uid=t.uid AND lower(r.origin)=lower(t.destination) AND lower(r.destination)=lower(t.origin) AND r.departure>=t.departure) ORDER BY id DESC LIMIT 20""", (uid,)),
    })

def discover_route(handler, c, query, d, u, uid, ip):
    import server
    trips = server.public_trips(c, query)
    demand = rows(c, "SELECT origin, COUNT(*) AS n FROM requests WHERE status='open' GROUP BY lower(origin) ORDER BY n DESC LIMIT 12")
    handler.reply({"trips": trips, "demand": demand, "regions": rows(c, "SELECT code,name,enabled FROM regions ORDER BY name")})

def recommendations_route(handler, c, query, d, u, uid, ip):
    if not u:
        handler.reply([])
        return
    requests = rows(c, "SELECT origin,destination,departure FROM requests WHERE uid=? AND status='open'", (uid,))
    found = []
    for req in requests:
        found.extend(rows(c, """SELECT t.id,t.origin,t.destination,t.departure,t.price FROM trips t JOIN users u ON u.id=t.uid
            WHERE t.status='open' AND u.active=1 AND lower(t.origin)=lower(?) AND lower(t.destination)=lower(?) AND t.uid<>? LIMIT 5""", (req["origin"], req["destination"], uid)))
    handler.reply(found[:10])

def pay_start(handler, c, query, d, u, uid, ip):
    need(u)
    import server
    booking = server.load_booking(c, integer(d, "booking", 1, 2**31))
    if not booking or booking["passenger"] != uid or booking["status"] not in ("accepted", "boarded", "completed"):
        fail(404, "Booking not found")
    if booking["total"] <= 0:
        fail(400, "Nothing to pay")
    existing = one(c, "SELECT reference,status,amount FROM payments WHERE booking=? AND status IN ('pending','paid') ORDER BY id DESC", (booking["id"],))
    if existing:
        handler.write(c, {"ok": True, "reference": existing["reference"], "status": existing["status"], "amount": existing["amount"]})
        return
    reference = secrets.token_hex(8)
    provider = "webhook" if os.getenv("PAYMENT_WEBHOOK_SECRET") else "test"
    c.execute("INSERT INTO payments(booking,uid,amount,status,provider,reference,created) VALUES(?,?,?,'pending',?,?,?)", (booking["id"], uid, booking["total"], provider, reference, now()))
    handler.write(c, {"ok": True, "reference": reference, "status": "pending", "amount": booking["total"], "provider": provider})

def pay_signature(reference, event, amount):
    secret = os.getenv("PAYMENT_WEBHOOK_SECRET", "")
    return hmac.new(secret.encode(), ("%s.%s.%s" % (reference, event, amount)).encode(), hashlib.sha256).hexdigest()

def pay_webhook(handler, c, query, d, u, uid, ip):
    secret = os.getenv("PAYMENT_WEBHOOK_SECRET", "")
    if not secret:
        fail(503 if os.getenv("APP_ENV") == "production" else 403, "Payment webhook is not configured")
    reference = text(d, "reference", 64)
    event = text(d, "event", 20)
    amount = integer(d, "amount", 0, 100000000)
    if event not in ("paid", "refunded", "subscription.paid"):
        fail(400, "Invalid event")
    if not hmac.compare_digest(pay_signature(reference, event, amount), str(d.get("signature") or "")):
        fail(403, "Invalid signature")
    if event == "subscription.paid":
        sub = one(c, "SELECT id,uid FROM subscriptions WHERE id=? AND status='pending'", (amount,))
        if sub:
            c.execute("UPDATE subscriptions SET status='active' WHERE id=?", (sub["id"],))
        handler.write(c, {"ok": True})
        return
    payment = one(c, "SELECT * FROM payments WHERE reference=?", (reference,))
    if not payment or payment["amount"] != amount:
        fail(404, "Payment not found")
    if event == "paid":
        c.execute("UPDATE payments SET status='paid' WHERE id=?", (payment["id"],))
        c.execute("UPDATE bookings SET payment='recorded', method='Card (external)' WHERE id=? AND payment<>'recorded'", (payment["booking"],))
    else:
        c.execute("UPDATE payments SET status='refunded' WHERE id=?", (payment["id"],))
        c.execute("INSERT INTO refunds(payment,uid,amount,reason,status,created) VALUES(?,?,?,?, 'refunded', ?)", (payment["id"], payment["uid"], amount, "Provider refund", now()))
    audit(c, payment["uid"], "payment_" + event, payment["id"])
    handler.write(c, {"ok": True})

def pay_confirm(handler, c, query, d, u, uid, ip):
    need(u)
    if os.getenv("APP_ENV") == "production" or os.getenv("PAYMENT_WEBHOOK_SECRET"):
        fail(403, "Use the payment provider")
    payment = one(c, "SELECT * FROM payments WHERE reference=? AND uid=? AND status='pending'", (text(d, "reference", 64), uid))
    if not payment:
        fail(404, "Payment not found")
    c.execute("UPDATE payments SET status='paid' WHERE id=?", (payment["id"],))
    c.execute("UPDATE bookings SET payment='recorded', method='Card (external)' WHERE id=?", (payment["booking"],))
    handler.write(c, {"ok": True})

def request_refund(handler, c, query, d, u, uid, ip):
    need(u)
    payment = one(c, "SELECT p.*,b.uid AS passenger,t.uid AS owner FROM payments p JOIN bookings b ON b.id=p.booking JOIN trips t ON t.id=b.trip WHERE p.id=?", (integer(d, "payment", 1, 2**31),))
    if not payment or uid not in (payment["passenger"], payment["owner"]) or payment["status"] != "paid":
        fail(404, "Payment not found")
    amount = integer(d, "amount", 1, payment["amount"])
    c.execute("INSERT INTO refunds(payment,uid,amount,reason,status,created) VALUES(?,?,?,?, 'requested', ?)", (payment["id"], uid, amount, text(d, "reason", 500), now()))
    handler.write(c, {"ok": True})

def decide_refund(handler, c, query, d, u, uid, ip):
    admin(u)
    status = text(d, "status", 20)
    if status not in ("refunded", "rejected"):
        fail(400, "Invalid status")
    row = one(c, "SELECT * FROM refunds WHERE id=? AND status='requested'", (integer(d, "id", 1, 2**31),))
    if not row:
        fail(404, "Refund not found")
    c.execute("UPDATE refunds SET status=? WHERE id=?", (status, row["id"]))
    if status == "refunded":
        c.execute("UPDATE payments SET status='refunded' WHERE id=?", (row["payment"],))
    audit(c, uid, "refund_" + status, row["id"])
    handler.write(c, {"ok": True})

def reconciliation_route(handler, c, query, d, u, uid, ip):
    admin(u)
    handler.reply({
        "paid": one(c, "SELECT COALESCE(SUM(amount),0) AS n FROM payments WHERE status='paid'")["n"],
        "refunded": one(c, "SELECT COALESCE(SUM(amount),0) AS n FROM refunds WHERE status='refunded'")["n"],
        "pending": one(c, "SELECT COALESCE(SUM(amount),0) AS n FROM payments WHERE status='pending'")["n"],
        "payouts": one(c, "SELECT COALESCE(SUM(amount),0) AS n FROM payouts")["n"],
    })

def record_payout(handler, c, query, d, u, uid, ip):
    admin(u)
    driver = integer(d, "driver", 1, 2**31)
    if not one(c, "SELECT id FROM users WHERE id=?", (driver,)):
        fail(404, "Driver not found")
    amount = integer(d, "amount", 1, 100000000)
    c.execute("INSERT INTO payouts(driver,amount,note,created) VALUES(?,?,?,?)", (driver, amount, text(d, "note", 300, required=False), now()))
    audit(c, uid, "payout_recorded", driver)
    import server
    server.notify_user(c, driver, "A payout record was added to your statement.", "#wallet")
    handler.write(c, {"ok": True})

def statement_route(handler, c, query, d, u, uid, ip):
    need(u)
    lines = ["kind,description,amount_cents,created"]
    for row in rows(c, "SELECT reference,amount,status,created FROM payments WHERE uid=? ORDER BY id", (uid,)):
        lines.append("payment,%s %s,%s,%s" % (row["reference"], row["status"], row["amount"], row["created"]))
    for row in rows(c, "SELECT amount,reason,created FROM credits WHERE uid=? ORDER BY id", (uid,)):
        lines.append("credit,%s,%s,%s" % (str(row["reason"]).replace(",", " "), row["amount"], row["created"]))
    for row in rows(c, "SELECT amount,note,created FROM payouts WHERE driver=? ORDER BY id", (uid,)):
        lines.append("payout,%s,%s,%s" % (str(row["note"] or "").replace(",", " "), row["amount"], row["created"]))
    for row in rows(c, "SELECT category,amount,created FROM expenses WHERE uid=? ORDER BY id", (uid,)):
        lines.append("expense,%s,%s,%s" % (row["category"], row["amount"], row["created"]))
    handler.reply_raw("\n".join(lines) + "\n", 200, "text/csv; charset=utf-8", [("Content-Disposition", 'attachment; filename="ridelink-statement.csv"')])

def open_dispute(handler, c, query, d, u, uid, ip):
    need(u)
    import server
    booking = server.load_booking(c, integer(d, "booking", 1, 2**31))
    if not booking or uid not in (booking["passenger"], booking["owner"]):
        fail(404, "Booking not found")
    c.execute("INSERT INTO disputes(booking,uid,reason,status,created) VALUES(?,?,?,'open',?)", (booking["id"], uid, text(d, "reason", 1000), now()))
    handler.write(c, {"ok": True})

def update_dispute(handler, c, query, d, u, uid, ip):
    admin(u)
    status = text(d, "status", 20)
    if status not in ("reviewing", "resolved"):
        fail(400, "Invalid status")
    if not one(c, "SELECT id FROM disputes WHERE id=?", (integer(d, "id", 1, 2**31),)):
        fail(404, "Dispute not found")
    c.execute("UPDATE disputes SET status=? WHERE id=?", (status, integer(d, "id", 1, 2**31)))
    handler.write(c, {"ok": True})

def subscribe(handler, c, query, d, u, uid, ip):
    need(u)
    slug = text(d, "plan", 40)
    plan = one(c, "SELECT slug FROM plans WHERE slug=?", (slug,))
    if not plan:
        fail(404, "Plan not found")
    status = "active" if slug == "free" else "pending"
    c.execute("INSERT INTO subscriptions(uid,plan,status,created) VALUES(?,?,?,?)", (uid, slug, status, now()))
    handler.write(c, {"ok": True, "status": status})

def wallet_route(handler, c, query, d, u, uid, ip):
    need(u)
    handler.reply({
        "payments": rows(c, "SELECT id,booking,amount,status,provider,reference,created FROM payments WHERE uid=? ORDER BY id DESC", (uid,)),
        "refunds": rows(c, "SELECT id,payment,amount,reason,status,created FROM refunds WHERE uid=? ORDER BY id DESC", (uid,)),
        "payouts": rows(c, "SELECT amount,note,created FROM payouts WHERE driver=? ORDER BY id DESC", (uid,)),
        "disputes": rows(c, "SELECT id,booking,reason,status,created FROM disputes WHERE uid=? ORDER BY id DESC", (uid,)),
        "subscription": dict(sub) if (sub := one(c, "SELECT plan,status,created FROM subscriptions WHERE uid=? ORDER BY id DESC LIMIT 1", (uid,))) else None,
        "plans": rows(c, "SELECT slug,name,amount FROM plans ORDER BY amount"),
        "credit": dict(one(c, "SELECT credit,referral FROM users WHERE id=?", (uid,))),
    })

def create_journey(handler, c, query, d, u, uid, ip):
    need(u)
    raw = d.get("trips")
    if not isinstance(raw, list) or not 2 <= len(raw) <= 6 or any(type(x) is not int for x in raw):
        fail(400, "Choose two or more trips")
    previous = None
    for trip_id in raw:
        trip = one(c, "SELECT origin,destination,status FROM trips WHERE id=? AND status='open'", (trip_id,))
        if not trip:
            fail(404, "Trip not found")
        if previous and previous.casefold() != trip["origin"].casefold():
            fail(400, "Each leg must start where the previous leg ends")
        previous = trip["destination"]
    cur = c.execute("INSERT INTO journeys(uid,created) VALUES(?,?)", (uid, now()))
    for index, trip_id in enumerate(raw):
        c.execute("INSERT INTO legs(journey,trip,position) VALUES(?,?,?)", (cur.lastrowid, trip_id, index))
    handler.write(c, {"ok": True, "id": cur.lastrowid})

def create_parcel(handler, c, query, d, u, uid, ip):
    from security import guest_digest, guest_expiry
    import server
    need(u)
    company = integer(d, "company", 1, 2**31)
    row = one(c, "SELECT parcel_ok FROM companies WHERE id=? AND owner=?", (company, uid))
    if not row:
        fail(403, "Not authorised")
    if not row["parcel_ok"]:
        fail(403, "Parcel delivery is not approved for this company")
    c.execute("INSERT INTO requests(uid,name,phone,origin,destination,departure,seats,budget,secret,status,secret_expires) VALUES(?,?,?,?,?,?,1,0,?,'parcel',?)", (
        uid, "Parcel", u["phone"] or "", text(d, "origin"), text(d, "destination"), server.departure(d), guest_digest(secrets.token_urlsafe(24)), guest_expiry()))
    handler.write(c, {"ok": True})

def approve_parcel(handler, c, query, d, u, uid, ip):
    admin(u)
    company = integer(d, "company", 1, 2**31)
    if not one(c, "SELECT id FROM companies WHERE id=?", (company,)):
        fail(404, "Company not found")
    c.execute("UPDATE companies SET parcel_ok=1, status='approved' WHERE id=?", (company,))
    audit(c, uid, "parcel_approved", company)
    handler.write(c, {"ok": True})

def set_region(handler, c, query, d, u, uid, ip):
    admin(u)
    code = text(d, "code", 16)
    enabled = integer(d, "enabled", 0, 1)
    if code == "National" and enabled == 0:
        fail(400, "National cannot be disabled")
    if not one(c, "SELECT id FROM regions WHERE code=?", (code,)):
        fail(404, "Region not found")
    c.execute("UPDATE regions SET enabled=? WHERE code=?", (enabled, code))
    audit(c, uid, "region_" + str(enabled), 0)
    handler.write(c, {"ok": True})

def join_programme(handler, c, query, d, u, uid, ip):
    need(u)
    company = one(c, "SELECT id,owner FROM companies WHERE id=?", (integer(d, "company", 1, 2**31),))
    if not company:
        fail(404, "Programme not found")
    if one(c, "SELECT id FROM memberships WHERE company=? AND uid=?", (company["id"], uid)):
        fail(409, "Already joined")
    c.execute("INSERT INTO memberships(company,uid,role) VALUES(?,?,'member')", (company["id"], uid))
    handler.write(c, {"ok": True})

def referral_claim(handler, c, query, d, u, uid, ip):
    need(u)
    claim_referral(c, u, text(d, "code", 32))
    handler.write(c, {"ok": True})

def programmes_route(handler, c, query, d, u, uid, ip):
    companies = rows(c, "SELECT id,name,kind,region,status,parcel_ok FROM companies ORDER BY id DESC LIMIT 50")
    mine = company_ids(c, uid) if u else []
    handler.reply({"companies": companies, "mine": mine, "kinds": list(COMPANY_KINDS), "regions": rows(c, "SELECT code,name,enabled FROM regions ORDER BY name")})

def register_device(handler, c, query, d, u, uid, ip):
    need(u)
    token = text(d, "token", 200)
    if one(c, "SELECT id FROM devices WHERE token=?", (token,)):
        handler.write(c, {"ok": True})
        return
    c.execute("INSERT INTO devices(uid,token,created) VALUES(?,?,?)", (uid, token, now()))
    handler.write(c, {"ok": True})

def poll_push(handler, c, query, d, u, uid, ip):
    if not u:
        handler.reply({"unseen": 0, "items": []})
        return
    import server
    since = int(query["since"]) if str(query.get("since", "")).isdigit() else 0
    items = rows(c, "SELECT id,body,href,created FROM notifications WHERE uid=? AND id>? ORDER BY id LIMIT 20", (uid, since))
    handler.reply({"unseen": server.scalar(c, "SELECT COUNT(*) FROM notifications WHERE uid=? AND seen=0", (uid,)), "items": items})

def security_route(handler, c, query, d, u, uid, ip):
    need(u)
    row = one(c, "SELECT mfa_enabled,role,email_verified,phone_verified,identity_until,identity_pending FROM users WHERE id=?", (uid,))
    handler.reply(dict(row))

ROUTES = {
    "POST /api/email/start": email_start, "POST /api/email/confirm": email_confirm,
    "POST /api/phone/start": phone_start, "POST /api/phone/confirm": phone_confirm,
    "POST /api/recover": recover_start, "POST /api/recover/confirm": recover_confirm,
    "POST /api/guest-recover": guest_recover, "POST /api/guest-recover/confirm": guest_recover_confirm,
    "POST /api/documents": upload_document, "GET /api/documents": list_documents,
    "GET /api/documents/file": download_document, "POST /api/documents/review": review_document,
    "POST /api/mfa/start": mfa_start, "POST /api/mfa/confirm": mfa_confirm, "POST /api/mfa/disable": mfa_disable,
    "POST /api/login/mfa": login_mfa, "GET /api/security": security_route,
    "POST /api/identity/reconfirm": identity_reconfirm, "POST /api/identity/confirm": identity_confirm,
    "POST /api/trip-start": trip_start, "POST /api/track": track_post, "GET /api/track": track_get,
    "POST /api/contacts": share_create, "GET /api/share": share_get, "POST /api/retention": retention_route,
    "GET /api/metrics": metrics_route, "GET /api/compliance": compliance_route,
    "POST /api/companies": create_company, "POST /api/companies/member": add_member,
    "POST /api/fleet": add_fleet, "POST /api/fleet/assign": assign_driver, "GET /api/operator": operator_route,
    "POST /api/schedules": create_schedule, "POST /api/schedules/run": run_schedule, "POST /api/return-trip": return_trip,
    "POST /api/waitlist": join_waitlist, "POST /api/ratings": rate_booking, "POST /api/places/verify": verify_place,
    "GET /api/market": market_route, "GET /api/discover": discover_route, "GET /api/recommendations": recommendations_route,
    "POST /api/pay": pay_start, "POST /api/payments/webhook": pay_webhook, "POST /api/pay/confirm": pay_confirm,
    "POST /api/refunds": request_refund, "POST /api/refunds/decide": decide_refund, "GET /api/reconciliation": reconciliation_route,
    "POST /api/payouts": record_payout, "GET /api/statement": statement_route,
    "POST /api/disputes": open_dispute, "POST /api/disputes/update": update_dispute, "POST /api/subscribe": subscribe,
    "GET /api/wallet": wallet_route, "POST /api/journeys": create_journey, "POST /api/parcels": create_parcel,
    "POST /api/parcels/approve": approve_parcel, "POST /api/regions": set_region, "POST /api/groups/join": join_programme,
    "POST /api/referrals/claim": referral_claim, "GET /api/programmes": programmes_route,
    "POST /api/push": register_device, "GET /api/push": poll_push,
}
