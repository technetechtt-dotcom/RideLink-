import os, sqlite3, json, secrets, hashlib, hmac, re, datetime, time, threading
from security import guest_digest, guest_expiry
from journey_security import boarding_code, verify_totp
from safety import CATEGORIES, OPTIONAL, eligible, blocked, strict
from database import postgres, migrate, pg_rate_limit
import marketplace
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

ROOT = Path(__file__).parent
DB = Path(os.environ.get('DB_PATH', ROOT / 'ridelink.db'))
PUBLIC = ROOT / 'public'
SAST = datetime.timezone(datetime.timedelta(hours=2))
KINDS = ('Private motorist', 'Long-distance taxi', 'Seven-seater', 'Shuttle')
METHODS = ('Cash', 'PayShap', 'EFT', 'Card (external)', 'Free')
EXPENSES = ('Fuel', 'Tolls', 'Maintenance', 'Insurance', 'Other')
ACTIVE_BOOKINGS = ('pending', 'accepted', 'boarded')
SEAT_BOOKINGS = ('accepted', 'boarded', 'completed')
CSP = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
_hits = {}
_hit_lock = threading.Lock()


def lock_trip(c, trip_id):
    if os.getenv('DATABASE_URL') and trip_id:
        c.execute('SELECT pg_advisory_xact_lock(?)', (810000000 + int(trip_id),))

class SqliteDB:
    def __init__(self, conn):
        self.conn = conn
    def __enter__(self):
        return self.conn
    def __exit__(self, typ, value, traceback):
        try:
            if typ is None:
                self.conn.commit()
            else:
                self.conn.rollback()
        finally:
            self.conn.close()

def db():
    if os.getenv('DATABASE_URL'):
        return postgres()
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('PRAGMA busy_timeout=5000')
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA synchronous=NORMAL')
    return SqliteDB(c)

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def sast_now():
    return datetime.datetime.now(SAST).replace(tzinfo=None)

def sast_stamp():
    return sast_now().isoformat(timespec='minutes')

def hashpw(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()

def ensure_column(c, table, name, definition):
    if os.getenv('DATABASE_URL'):
        c.execute(f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {definition}')
        return
    have = {row[1] for row in c.execute(f'PRAGMA table_info({table})')}
    if name not in have:
        c.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')

def init():
    with db() as c:
        if os.getenv('DATABASE_URL'):
            migrate(c)
        else:
            c.executescript('''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT,email TEXT UNIQUE,phone TEXT,salt TEXT,pw TEXT,role TEXT DEFAULT 'user');
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER REFERENCES users(id),expires TEXT);
CREATE TABLE IF NOT EXISTS vehicles(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),make TEXT,plate TEXT,seats INTEGER,kind TEXT,status TEXT DEFAULT 'pending',notes TEXT DEFAULT '',expiry TEXT);
CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),vehicle INTEGER REFERENCES vehicles(id),origin TEXT,destination TEXT,departure TEXT,seats INTEGER,price INTEGER,status TEXT DEFAULT 'open',notes TEXT);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,trip INTEGER REFERENCES trips(id),uid INTEGER REFERENCES users(id),name TEXT,phone TEXT,seats INTEGER,total INTEGER,status TEXT DEFAULT 'pending',payment TEXT DEFAULT 'unpaid',method TEXT DEFAULT '',secret TEXT UNIQUE,created TEXT);
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),name TEXT,phone TEXT,origin TEXT,destination TEXT,departure TEXT,seats INTEGER,budget INTEGER,secret TEXT UNIQUE,status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),trip INTEGER REFERENCES trips(id),category TEXT,amount INTEGER,created TEXT);
CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY,uid INTEGER,action TEXT,target INTEGER,created TEXT);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,booking INTEGER REFERENCES bookings(id),uid INTEGER,name TEXT,body TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),body TEXT,href TEXT,created TEXT,seen INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS support(id INTEGER PRIMARY KEY,uid INTEGER,name TEXT,email TEXT,message TEXT,created TEXT,status TEXT DEFAULT 'open');
CREATE INDEX IF NOT EXISTS idx_bookings_trip ON bookings(trip);
CREATE INDEX IF NOT EXISTS idx_bookings_uid ON bookings(uid);
CREATE INDEX IF NOT EXISTS idx_messages_booking ON messages(booking);
CREATE INDEX IF NOT EXISTS idx_notifications_uid ON notifications(uid, seen);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires);
''')
        if not os.getenv('DATABASE_URL'):
            c.executescript("CREATE TABLE IF NOT EXISTS compliance_reviews (vehicle INTEGER NOT NULL REFERENCES vehicles(id), category TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('approved','rejected','not_applicable')), expiry TEXT NOT NULL, reviewer INTEGER NOT NULL REFERENCES users(id), evidence_ref TEXT NOT NULL, reviewed_at TEXT NOT NULL, PRIMARY KEY(vehicle,category));\nCREATE TABLE IF NOT EXISTS incidents (ref TEXT PRIMARY KEY, reporter INTEGER NOT NULL REFERENCES users(id), booking INTEGER REFERENCES bookings(id), category TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created TEXT NOT NULL);\nCREATE TABLE IF NOT EXISTS user_blocks (blocker INTEGER NOT NULL REFERENCES users(id), blocked INTEGER NOT NULL REFERENCES users(id), created TEXT NOT NULL, PRIMARY KEY(blocker,blocked), CHECK(blocker<>blocked));\nCREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status,created);\nCREATE INDEX IF NOT EXISTS idx_demand_routes ON requests(status,departure,origin,destination);\n")
        if not os.getenv('DATABASE_URL'):
            c.executescript("CREATE TABLE IF NOT EXISTS saved_routes(uid INTEGER NOT NULL REFERENCES users(id), origin TEXT NOT NULL, destination TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(uid,origin,destination));\nCREATE TABLE IF NOT EXISTS route_alerts(uid INTEGER NOT NULL REFERENCES users(id), trip INTEGER NOT NULL REFERENCES trips(id), PRIMARY KEY(uid,trip));\nCREATE INDEX IF NOT EXISTS idx_saved_routes ON saved_routes(origin,destination);\n")
        ensure_column(c, 'bookings', 'boarding_nonce', 'TEXT')
        ensure_column(c, 'users', 'active', 'INTEGER NOT NULL DEFAULT 1')
        ensure_column(c, 'trips', 'request_id', 'INTEGER')
        ensure_column(c, 'requests', 'trip', 'INTEGER')
        for table in ('bookings', 'requests'):
            ensure_column(c, table, 'secret_expires', 'TEXT')
            for record in c.execute(f'SELECT id,secret FROM {table} WHERE secret_expires IS NULL').fetchall():
                c.execute(f'UPDATE {table} SET secret=?,secret_expires=? WHERE id=?', (guest_digest(record['secret']), guest_expiry(), record['id']))
        c.execute('DELETE FROM sessions WHERE expires<=?', (now(),))
        c.execute("CREATE TABLE IF NOT EXISTS schema_versions(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
        c.execute('INSERT OR IGNORE INTO schema_versions VALUES(1,?)', (now(),))
        marketplace.ensure(c, ensure_column)
        marketplace.retain(c)
        cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=90)).isoformat()
        c.execute('DELETE FROM notifications WHERE created<?', (cutoff,))
        email = os.getenv('ADMIN_EMAIL')
        pw = os.getenv('ADMIN_PASSWORD')
        has_admin = c.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
        if email and pw and len(pw) >= 12:
            if not c.execute('SELECT id FROM users WHERE email=?', (email.lower(),)).fetchone():
                salt = secrets.token_hex(16)
                c.execute('INSERT OR IGNORE INTO users(name,email,phone,salt,pw,role) VALUES(?,?,?,?,?,?)', ('Administrator', email.lower(), '', salt, hashpw(pw, salt), 'admin'))
        elif not has_admin:
            print('No admin bootstrap: set ADMIN_EMAIL and ADMIN_PASSWORD (12+ characters) before first start.', flush=True)

def rows(c, q, a=()):
    return [dict(r) for r in c.execute(q, a)]

def scalar(c, q, a=()):
    return c.execute(q, a).fetchone()[0]

def require(ok, msg='Not authorised', status=403):
    if not ok:
        raise ValueError((status, msg))

def txt(d, k, n=200):
    v = ' '.join(str(d.get(k, '')).split())
    require(0 < len(v) <= n, 'Invalid ' + k, 400)
    return v

def block(d, k, n=1000, required=True):
    v = str(d.get(k, '')).strip()
    require(len(v) <= n and (not required or len(v) > 0), 'Invalid ' + k, 400)
    return v

def num(d, k, lo, hi):
    v = d.get(k)
    require(type(v) is int and lo <= v <= hi, 'Invalid ' + k, 400)
    return v

def departure(d):
    v = txt(d, 'departure', 30)
    try:
        t = datetime.datetime.fromisoformat(v)
        require(t.tzinfo is None and t > sast_now(), 'Departure must be in the future (SAST)', 400)
    except ValueError as e:
        if e.args and isinstance(e.args[0], tuple):
            raise
        raise ValueError((400, 'Enter a future departure in SAST'))
    return v

def notify_user(c, uid, body, href):
    if not uid:
        return
    if not str(href).startswith('#'):
        href = '#inbox'
    c.execute('INSERT INTO notifications(uid,body,href,created,seen) VALUES(?,?,?,?,0)', (uid, body[:300], href, now()))
    try:
        marketplace.fanout(c, uid, body)
    except Exception:
        pass

def limit(key, count, window):
    if os.getenv('DATABASE_URL'):
        require(pg_rate_limit(key, count, window), 'Too many requests, try again shortly', 429)
        return
    moment = time.monotonic()
    with _hit_lock:
        arr = [t for t in _hits.get(key, []) if moment - t < window]
        if len(arr) >= count:
            raise ValueError((429, 'Too many requests, try again shortly'))
        arr.append(moment)
        _hits[key] = arr
        if len(_hits) > 10000:
            _hits.clear()

def email_ok(email):
    return re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) is not None

def qint(query, name):
    raw = str(query.get(name, '')).strip()
    require(raw.isdigit() and 1 <= int(raw) <= 2**31, 'Invalid ' + name, 400)
    return int(raw)

def message_rows(c, bid, uid, guest=False, since=0):
    out = []
    for m in rows(c, 'SELECT id,name,body,created,uid FROM messages WHERE booking=? AND id>? ORDER BY id', (bid, since)):
        m['mine'] = (m['uid'] is None) if guest else m['uid'] == uid
        del m['uid']
        out.append(m)
    return out

def public_trips(c, query):
    q = """SELECT t.*,v.make,v.kind,u.name AS driver,
      max(0, t.seats-COALESCE((SELECT SUM(seats) FROM bookings b WHERE b.trip=t.id AND b.status IN ('accepted','boarded','completed')),0)) AS available
      FROM trips t JOIN vehicles v ON v.id=t.vehicle JOIN users u ON u.id=t.uid
      WHERE u.active=1 AND t.status='open' AND v.status='approved' AND v.expiry>=substr(t.departure,1,10) AND t.departure>?"""
    args = [sast_stamp()]
    origin = str(query.get('from', '')).strip().lower().replace('%', '').replace('_', '')
    dest = str(query.get('to', '')).strip().lower().replace('%', '').replace('_', '')
    date = str(query.get('date', '')).strip()
    kind = str(query.get('kind', '')).strip()
    if origin:
        q += ' AND lower(t.origin) LIKE ?'
        args.append('%' + origin + '%')
    if dest:
        q += ' AND lower(t.destination) LIKE ?'
        args.append('%' + dest + '%')
    if date:
        require(re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) is not None, 'Invalid date', 400)
        if str(query.get('flex', '')) == '1':
            day = datetime.date.fromisoformat(date)
            q += ' AND substr(t.departure,1,10)>=? AND substr(t.departure,1,10)<?'
            args.append((day - datetime.timedelta(days=1)).isoformat())
            args.append((day + datetime.timedelta(days=2)).isoformat())
        else:
            q += ' AND t.departure LIKE ?'
            args.append(date + '%')
    q += " AND COALESCE(t.region,'National') NOT IN (SELECT code FROM regions WHERE enabled=0)"
    if kind and kind != 'All':
        require(kind in KINDS, 'Invalid kind', 400)
        q += ' AND v.kind=?'
        args.append(kind)
    q += ' ORDER BY departure'
    return [t for t in rows(c, q, args) if eligible(c, t['vehicle'], t['departure'][:10])]

def trip_detail(c, tid, uid):
    t = c.execute('''SELECT t.id,t.uid,t.origin,t.destination,t.departure,t.seats,t.price,t.notes,t.status,t.vehicle,
      t.pickup,t.dropoff,t.place_verified,t.region,t.pickup_lat,t.pickup_lng,t.drop_lat,t.drop_lng,
      v.make,v.kind,v.status AS verification,v.expiry,u.name AS driver,u.active AS driver_active,
      max(0, t.seats-COALESCE((SELECT SUM(seats) FROM bookings b WHERE b.trip=t.id AND b.status IN ('accepted','boarded','completed')),0)) AS available
      FROM trips t JOIN vehicles v ON v.id=t.vehicle JOIN users u ON u.id=t.uid WHERE t.id=?''', (tid,)).fetchone()
    require(t, 'Trip not found', 404)
    live = eligible(c, t['vehicle'], t['departure'][:10]) and t['driver_active'] == 1 and t['status'] == 'open' and t['verification'] == 'approved' and t['expiry'] and t['expiry'] >= t['departure'][:10] and t['departure'] > sast_stamp()
    passenger = bool(uid and c.execute("SELECT id FROM bookings WHERE trip=? AND uid=? AND status IN ('pending','accepted','boarded','completed')", (tid, uid)).fetchone())
    require(live or uid == t['uid'] or passenger, 'Trip not found', 404)
    return {
        'id': t['id'], 'uid': t['uid'], 'origin': t['origin'], 'destination': t['destination'], 'departure': t['departure'],
        'seats': t['seats'], 'price': t['price'], 'notes': t['notes'] or '', 'status': t['status'], 'make': t['make'],
        'kind': t['kind'], 'driver': t['driver'], 'available': t['available'], 'bookable': bool(live and t['available'] > 0 and uid != t['uid']),
        'pickup': t['pickup'] or '', 'dropoff': t['dropoff'] or '', 'place_verified': t['place_verified'] or 0, 'region': t['region'] or 'National'
    }

def load_booking(c, bid):
    return c.execute('''SELECT b.id,b.trip,b.uid AS passenger,b.name,b.phone,b.seats,b.total,b.status,b.payment,b.method,b.created,b.boarding_nonce,
      t.origin,t.destination,t.departure,t.uid AS owner,t.status AS trip_status,t.seats AS capacity,t.vehicle,v.status AS verification,v.expiry,(SELECT active FROM users WHERE id=t.uid) AS driver_active
      FROM bookings b JOIN trips t ON t.id=b.trip JOIN vehicles v ON v.id=t.vehicle WHERE b.id=?''', (bid,)).fetchone()

def booking_view(c, b, uid):
    data = {
        'id': b['id'], 'trip': b['trip'], 'name': b['name'], 'seats': b['seats'], 'total': b['total'], 'status': b['status'],
        'payment': b['payment'], 'method': b['method'], 'created': b['created'], 'origin': b['origin'], 'destination': b['destination'],
        'departure': b['departure'], 'trip_status': b['trip_status'], 'role': 'driver' if b['owner'] == uid else 'passenger'
    }
    if data['role'] == 'driver':
        data['phone'] = b['phone']
    if data['role'] == 'passenger' and b['status'] == 'accepted' and b['boarding_nonce']:
        data['boarding_code'] = boarding_code(b['boarding_nonce'])
    data['messages'] = message_rows(c, b['id'], uid)
    return data

def apply_booking_action(c, b, action, actor, pin=''):
    transitions = {'pending': ['accepted', 'rejected', 'cancelled'], 'accepted': ['boarded', 'cancelled'], 'boarded': ['completed']}
    require(action in transitions.get(b['status'], []), 'Invalid transition', 409)
    if actor is None:
        require(action == 'cancelled', 'Invalid transition', 409)
    else:
        require(b['owner'] == actor or (action == 'cancelled' and b['passenger'] == actor), 'Not authorised', 403)
    if action in ('accepted','boarded'):
        require(eligible(c, b['vehicle'], b['departure'][:10]) and not blocked(c, b['owner'], b['passenger']), 'Compliance or contact restriction', 409)
    if action == 'boarded':
        require(b['boarding_nonce'] and hmac.compare_digest(boarding_code(b['boarding_nonce']), str(pin)), 'Invalid boarding code', 403)
    if action == 'accepted':
        used = scalar(c, "SELECT COALESCE(SUM(seats),0) FROM bookings WHERE trip=? AND status IN ('accepted','boarded','completed')", (b['trip'],))
        require(b['driver_active'] == 1 and b['departure'] > sast_stamp() and b['trip_status'] == 'open' and b['verification'] == 'approved' and b['expiry'] and b['expiry'] >= b['departure'][:10] and used + b['seats'] <= b['capacity'], 'No seats or verification unavailable', 409)
    if action == 'accepted':
        c.execute('UPDATE bookings SET status=?,boarding_nonce=? WHERE id=?', (action, secrets.token_hex(32), b['id']))
    else:
        c.execute('UPDATE bookings SET status=? WHERE id=?', (action, b['id']))
    if action == 'cancelled' and b['status'] == 'accepted':
        marketplace.after_seat_freed(c, b['trip'])
    if actor != b['passenger']:
        notify_user(c, b['passenger'], f'Your booking was {action}.', f"#booking/{b['id']}")
    if actor != b['owner']:
        notify_user(c, b['owner'], f"{b['name']} updated a booking ({action}).", f"#booking/{b['id']}")

def create_booking(c, d, u, uid):
    c.execute('BEGIN IMMEDIATE')
    name = u['name'] if u else txt(d, 'name')
    phone = u['phone'] if u else txt(d, 'phone', 30)
    require(phone, 'Add a phone number before booking', 400)
    seats = num(d, 'seats', 1, 22)
    tid = num(d, 'trip', 1, 2**31)
    lock_trip(c, tid)
    t = c.execute("SELECT t.*,v.status AS verification,v.expiry,u.active AS driver_active FROM trips t JOIN vehicles v ON v.id=t.vehicle JOIN users u ON u.id=t.uid WHERE t.id=?", (tid,)).fetchone()
    require(t and t['driver_active'] == 1 and t['status'] == 'open' and t['verification'] == 'approved' and t['expiry'] and t['expiry'] >= t['departure'][:10] and t['departure'] > sast_stamp(), 'Trip unavailable', 409)
    require(t['uid'] != uid, 'Cannot book your own trip', 400)
    require(eligible(c, t['vehicle'], t['departure'][:10]) and not blocked(c, uid, t['uid']), 'Trip unavailable', 409)
    if uid:
        require(not c.execute("SELECT id FROM bookings WHERE trip=? AND uid=? AND status IN ('pending','accepted','boarded')", (tid, uid)).fetchone(), 'You already have an active booking on this trip', 409)
    require(not c.execute("SELECT id FROM bookings WHERE trip=? AND phone=? AND status IN ('pending','accepted','boarded')", (tid, phone)).fetchone(), 'You already have an active booking on this trip', 409)
    used = scalar(c, "SELECT COALESCE(SUM(seats),0) FROM bookings WHERE trip=? AND status IN ('accepted','boarded','completed')", (tid,))
    require(seats <= t['seats'] - used, 'Not enough seats', 409)
    secret = secrets.token_urlsafe(24)
    cur = c.execute('INSERT INTO bookings(trip,uid,name,phone,seats,total,secret,created,secret_expires) VALUES(?,?,?,?,?,?,?,?,?)', (tid, uid, name, phone, seats, seats * t['price'], guest_digest(secret), now(), guest_expiry()))
    notify_user(c, t['uid'], f'New seat request from {name}.', f"#booking/{cur.lastrowid}")
    return {'reference': cur.lastrowid, 'secret': secret, 'type': 'booking'}

def session_cookie(value, max_age):
    bits = [f'sid={value}', 'HttpOnly', 'SameSite=Strict', 'Path=/', f'Max-Age={max_age}']
    if os.getenv('SECURE_COOKIE') == '1':
        bits.append('Secure')
    return '; '.join(bits)

def content_type(path):
    if path.name == 'manifest.json':
        return 'application/manifest+json'
    return {
        '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
        '.json': 'application/json', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.txt': 'text/plain; charset=utf-8'
    }.get(path.suffix.lower(), 'application/octet-stream')

class Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

class Handler(BaseHTTPRequestHandler):
    def headers_common(self, mime, length, cache):
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(length))
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Permissions-Policy', 'geolocation=(self), camera=(), microphone=()')
        self.send_header('Content-Security-Policy', CSP)
        if os.getenv('SECURE_COOKIE') == '1':
            self.send_header('Strict-Transport-Security', 'max-age=31536000')

    def reply(self, data, status=200, cookie=None):
        if getattr(self, '_sent', False):
            return
        self._sent = True
        body = json.dumps(data).encode()
        self.send_response(status)
        self.headers_common('application/json; charset=utf-8', len(body), 'no-store')
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def reply_raw(self, body, status=200, mime='application/octet-stream', extra=None):
        if getattr(self, '_sent', False):
            return
        self._sent = True
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.headers_common(mime, len(body), 'no-store')
        for name, value in extra or []:
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def write(self, c, data, status=200, cookie=None):
        c.commit()
        self.reply(data, status, cookie)

    def serve_file(self, path):
        if getattr(self, '_sent', False):
            return
        self._sent = True
        body = path.read_bytes()
        cache = 'public, max-age=86400' if path.suffix.lower() in {'.png', '.webp', '.svg'} else 'no-cache'
        self.send_response(200)
        self.headers_common(content_type(path), len(body), cache)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def serve_static(self, path):
        if path == '/favicon.ico':
            path = '/icon-192.png'
        rel = path.lstrip('/') or 'index.html'
        target = (PUBLIC / rel).resolve()
        try:
            inside = target.is_relative_to(PUBLIC)
        except ValueError:
            inside = False
        if inside and target.is_file():
            return self.serve_file(target)
        if self.command == 'GET' and '.' not in Path(rel).name:
            return self.serve_file(PUBLIC / 'index.html')
        self.reply({'error': 'Not found'}, 404)

    def client_ip(self):
        if os.getenv('TRUST_PROXY') == '1':
            fwd = (self.headers.get('X-Forwarded-For') or '').split(',')[0].strip()
            if fwd:
                return fwd[:64]
        return self.client_address[0]

    def read_json(self, limit=65536):
        origin = self.headers.get('Origin')
        require(not origin or urlparse(origin).netloc == (self.headers.get('Host') or ''), 'Invalid origin', 403)
        require(self.headers.get('Content-Type', '').split(';')[0] == 'application/json', 'JSON required', 415)
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            raise ValueError((400, 'Invalid request size'))
        require(0 < size <= limit, 'Invalid request size', 400)
        try:
            d = json.loads(self.rfile.read(size))
        except json.JSONDecodeError:
            raise ValueError((400, 'Invalid JSON'))
        require(isinstance(d, dict), 'Invalid body', 400)
        return d

    def issue_session(self, c, user):
        token = secrets.token_urlsafe(32)
        c.execute('INSERT INTO sessions VALUES(?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), user['id'], (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).isoformat()))
        self.write(c, {'ok': True}, cookie=session_cookie(token, 604800))

    def dispatch(self, c, path, post, query, d, u, uid, hashed, disabled, ip):
        if marketplace.route(self, c, path, post, query, d, u, uid, ip):
            return
        if post and path in ('/api/register', '/api/login'):
            limit(('reg:' if path.endswith('register') else 'login:') + ip, 8 if path.endswith('register') else 30, 600)
            email = txt(d, 'email').lower()
            pw = txt(d, 'password', 128)
            if path.endswith('register'):
                require(email_ok(email) and len(pw) >= 10, 'Valid email and password of at least 10 characters required', 400)
                require(not c.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone(), 'An account with that email already exists', 409)
                salt = secrets.token_hex(16)
                c.execute('INSERT INTO users(name,email,phone,salt,pw) VALUES(?,?,?,?,?)', (txt(d, 'name'), email, txt(d, 'phone', 30), salt, hashpw(pw, salt)))
            user = c.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
            if path.endswith('register'):
                marketplace.after_register(c, user, d.get('referral') if isinstance(d.get('referral'), str) else '')
            if user:
                ok = hmac.compare_digest(hashpw(pw, user['salt']), user['pw'])
            else:
                hashpw(pw, '00' * 16)
                ok = False
            require(ok, 'Invalid credentials', 401)
            require(user['active'] != 0, 'Account disabled', 403)
            if marketplace.mfa_required(c, user):
                return self.write(c, {'mfa': True, 'ticket': marketplace.begin_mfa(c, user['id'])})
            if user['role']=='admin' and (strict() or os.getenv('ADMIN_TOTP_SECRET')):
                require(verify_totp(os.getenv('ADMIN_TOTP_SECRET',''),str(d.get('otp',''))), 'Administrator authentication code required or invalid', 403)
            return self.issue_session(c, user)
        if post and path == '/api/session/renew':
            require(u, 'Sign in required', 401)
            c.execute('DELETE FROM sessions WHERE token=?', (hashed,))
            return self.issue_session(c, u)
        if post and path == '/api/logout':
            if hashed:
                c.execute('DELETE FROM sessions WHERE token=?', (hashed,))
            return self.write(c, {'ok': True}, cookie=session_cookie('', 0))
        if not post and path == '/api/me':
            if not u:
                return self.reply(None)
            return self.reply({'id': u['id'], 'name': u['name'], 'email': u['email'], 'phone': u['phone'], 'role': u['role'], 'unseen': scalar(c, 'SELECT COUNT(*) FROM notifications WHERE uid=? AND seen=0', (uid,)), **marketplace.profile(c, uid)})
        if not post and path == '/api/health':
            return self.reply(marketplace.health(c))
        if not post and path == '/api/trips':
            return self.reply(public_trips(c, query))
        if not post and path == '/api/trip':
            return self.reply(trip_detail(c, qint(query, 'id'), uid))
        if not post and path == '/api/reliability':
            driver = qint(query,'id')
            require(c.execute('SELECT id FROM users WHERE id=? AND active=1',(driver,)).fetchone(),'Driver unavailable',404)
            return self.reply({'completed_trips':scalar(c,"SELECT COUNT(*) FROM trips WHERE uid=? AND status='completed'",(driver,)), 'cancelled_trips':scalar(c,"SELECT COUNT(*) FROM trips WHERE uid=? AND status='cancelled'",(driver,)), 'completed_bookings':scalar(c,"SELECT COUNT(*) FROM bookings b JOIN trips t ON t.id=b.trip WHERE t.uid=? AND b.status='completed'",(driver,))})
        if not post and path == '/api/demand':
            return self.reply(rows(c,"SELECT origin,destination,COUNT(*) AS requests,SUM(seats) AS seats FROM requests WHERE status='open' AND departure>? GROUP BY origin,destination HAVING COUNT(*)>=3 ORDER BY SUM(seats) DESC LIMIT 30",(sast_stamp(),)))
        if not post and path == '/api/requests':
            return self.reply(rows(c, "SELECT id,origin,destination,departure,seats,budget FROM requests WHERE status='open' AND departure>? ORDER BY departure", (sast_stamp(),)))
        if post and path == '/api/book':
            require(not disabled, 'Account disabled', 403)
            limit('book:' + ip, 20, 600)
            result = create_booking(c, d, u, uid)
            return self.write(c, result)
        if post and path == '/api/request':
            require(not disabled, 'Account disabled', 403)
            limit('request:' + ip, 12, 600)
            name = u['name'] if u else txt(d, 'name')
            phone = u['phone'] if u else txt(d, 'phone', 30)
            secret = secrets.token_urlsafe(24)
            cur = c.execute('INSERT INTO requests(uid,name,phone,origin,destination,departure,seats,budget,secret,secret_expires) VALUES(?,?,?,?,?,?,?,?,?,?)', (uid, name, phone, txt(d, 'origin'), txt(d, 'destination'), departure(d), num(d, 'seats', 1, 22), num(d, 'budget', 0, 10000000), guest_digest(secret), guest_expiry()))
            return self.write(c, {'reference': cur.lastrowid, 'secret': secret, 'type': 'request'})
        if post and path == '/api/guest':
            limit('guest:' + ip, 60, 600)
            secret = guest_digest(txt(d, 'secret', 200))
            b = c.execute('''SELECT b.id,b.status,b.seats,b.total,b.payment,b.boarding_nonce,t.origin,t.destination,t.departure,u.name AS driver,u.phone AS driver_phone
              FROM bookings b JOIN trips t ON t.id=b.trip JOIN users u ON u.id=t.uid WHERE b.secret=? AND b.secret_expires>?''', (secret, now())).fetchone()
            if b:
                data = dict(b)
                nonce = data.pop('boarding_nonce', None)
                if data['status']=='accepted' and nonce:
                    data['boarding_code']=boarding_code(nonce)
                if data['status'] not in ('accepted', 'boarded', 'completed'):
                    data.pop('driver_phone', None)
                data['messages'] = message_rows(c, b['id'], None, guest=True)
                data['cancellable'] = b['status'] in ('pending', 'accepted')
                return self.reply(data)
            r = c.execute('SELECT id,status,origin,destination,departure,seats,budget FROM requests WHERE secret=? AND secret_expires>?', (secret, now())).fetchone()
            require(r, 'Reference not found', 404)
            data = dict(r)
            data['cancellable'] = r['status'] in ('open', 'matched')
            return self.reply(data)
        if post and path == '/api/guest-action':
            limit('guest-action:' + ip, 30, 600)
            c.execute('BEGIN IMMEDIATE')
            secret = guest_digest(txt(d, 'secret', 200))
            require(txt(d, 'action') == 'cancelled', 'Invalid action', 400)
            b = c.execute('SELECT b.*,t.uid AS owner FROM bookings b JOIN trips t ON t.id=b.trip WHERE b.secret=? AND b.secret_expires>?', (secret, now())).fetchone()
            if b:
                require(b['status'] in ('pending', 'accepted'), 'Invalid transition', 409)
                lock_trip(c, b['trip'])
                c.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (b['id'],))
                if b['status'] == 'accepted':
                    marketplace.after_seat_freed(c, b['trip'])
                notify_user(c, b['owner'], f"{b['name']} cancelled a booking.", f"#booking/{b['id']}")
                return self.write(c, {'ok': True})
            r = c.execute('SELECT * FROM requests WHERE secret=? AND secret_expires>?', (secret, now())).fetchone()
            require(r, 'Reference not found', 404)
            require(r['status'] in ('open', 'matched'), 'Invalid transition', 409)
            c.execute("UPDATE requests SET status='cancelled' WHERE id=?", (r['id'],))
            return self.write(c, {'ok': True})
        if post and path == '/api/guest-message':
            limit('msg:' + ip, 40, 600)
            secret = guest_digest(txt(d, 'secret', 200))
            body = block(d, 'body', 1000)
            b = c.execute('SELECT b.id,b.name,b.uid AS passenger,t.uid AS owner FROM bookings b JOIN trips t ON t.id=b.trip WHERE b.secret=? AND b.secret_expires>?', (secret, now())).fetchone()
            require(b, 'Reference not found', 404)
            require(not blocked(c,b['owner'],b['passenger']), 'Messaging restricted',403)
            c.execute('INSERT INTO messages(booking,uid,name,body,created) VALUES(?,?,?,?,?)', (b['id'], None, b['name'], body, now()))
            notify_user(c, b['owner'], f"New message from {b['name']}.", f"#booking/{b['id']}")
            return self.write(c, {'ok': True})
        if post and path == '/api/support':
            limit('support:' + ip, 8, 3600)
            if u:
                name, email = u['name'], u['email']
            else:
                name = txt(d, 'name')
                email = txt(d, 'email').lower()
                require(email_ok(email), 'Invalid email', 400)
            c.execute('INSERT INTO support(uid,name,email,message,created) VALUES(?,?,?,?,?)', (uid, name, email, block(d, 'message', 2000), now()))
            for admin in rows(c, "SELECT id FROM users WHERE role='admin' AND active=1"):
                notify_user(c, admin['id'], 'New support message.', '#admin')
            return self.write(c, {'ok': True})
        if not u:
            require(False, 'Account disabled' if disabled else 'Sign in required', 403 if disabled else 401)
        if not post and path == '/api/safety-center':
            return self.reply({'incidents': rows(c,'SELECT ref,category,status,created FROM incidents WHERE reporter=? ORDER BY created DESC LIMIT 50',(uid,)), 'blocks':rows(c,'SELECT blocked FROM user_blocks WHERE blocker=?',(uid,)), 'reviews': rows(c,'SELECT cr.vehicle,cr.category,cr.decision,cr.expiry FROM compliance_reviews cr JOIN vehicles v ON v.id=cr.vehicle WHERE v.uid=?',(uid,))})
        if post and path == '/api/incident':
            limit('incident:'+str(uid), 10, 3600)
            category = txt(d,'category',40)
            require(category in ('Safety concern','Harassment','Fraud','Transport complaint','Other'), 'Invalid category',400)
            bid = d.get('booking')
            if bid not in (None,''):
                bid = num(d,'booking',1,2**31)
                b = load_booking(c,bid)
                require(b and uid in (b['owner'],b['passenger']), 'Booking not found',404)
            else:
                bid = None
            ref = secrets.token_hex(16)
            c.execute('INSERT INTO incidents(ref,reporter,booking,category,description,created) VALUES(?,?,?,?,?,?)',(ref,uid,bid,category,block(d,'description',2000),now()))
            for admin in rows(c,"SELECT id FROM users WHERE role='admin' AND active=1"):
                notify_user(c,admin['id'],'A safety report requires human review.','#admin')
            return self.write(c,{'reference':ref})
        if post and path == '/api/block-user':
            target = num(d,'id',1,2**31)
            require(target != uid and c.execute('SELECT id FROM users WHERE id=? AND active=1',(target,)).fetchone(),'Invalid user',400)
            require(txt(d,'action') in ('block','unblock'),'Invalid action',400)
            if d['action']=='block':
                c.execute('INSERT OR IGNORE INTO user_blocks VALUES(?,?,?)',(uid,target,now()))
            else:
                c.execute('DELETE FROM user_blocks WHERE blocker=? AND blocked=?',(uid,target))
            return self.write(c,{'ok':True})
        if post and path == '/api/compliance-review':
            require(u['role']=='admin')
            vid = num(d,'vehicle',1,2**31)
            require(c.execute('SELECT id FROM vehicles WHERE id=?',(vid,)).fetchone(),'Vehicle not found',404)
            category, decision = txt(d,'category'), txt(d,'decision')
            require(category in CATEGORIES and decision in ('approved','rejected','not_applicable') and (decision!='not_applicable' or category in OPTIONAL),'Invalid review',400)
            expiry = datetime.date.fromisoformat(txt(d,'expiry',10)).isoformat()
            require(expiry >= sast_now().date().isoformat(),'Review expiry must be current',400)
            evidence = txt(d,'evidence_ref',120)
            c.execute('INSERT INTO compliance_reviews VALUES(?,?,?,?,?,?,?) ON CONFLICT(vehicle,category) DO UPDATE SET decision=excluded.decision,expiry=excluded.expiry,reviewer=excluded.reviewer,evidence_ref=excluded.evidence_ref,reviewed_at=excluded.reviewed_at',(vid,category,decision,expiry,uid,evidence,now()))
            if decision=='rejected':
                c.execute("UPDATE vehicles SET status='suspended' WHERE id=?",(vid,))
            c.execute('INSERT INTO audits(uid,action,target,created) VALUES(?,?,?,?)',(uid,'compliance:'+category+':'+decision,vid,now()))
            return self.write(c,{'ok':True})
        if post and path == '/api/incident-review':
            require(u['role']=='admin')
            ref,status=txt(d,'ref',40),txt(d,'status',30)
            require(status in ('reviewing','resolved'),'Invalid status',400)
            require(c.execute('SELECT ref FROM incidents WHERE ref=?',(ref,)).fetchone(),'Report not found',404)
            c.execute('UPDATE incidents SET status=? WHERE ref=?',(status,ref))
            c.execute('INSERT INTO audits(uid,action,target,created) VALUES(?,?,?,?)',(uid,'incident:'+ref+':'+status,0,now()))
            return self.write(c,{'ok':True})
        if not post and path == '/api/saved-routes':
            return self.reply(rows(c,'SELECT origin,destination,created FROM saved_routes WHERE uid=? ORDER BY created DESC',(uid,)))
        if post and path == '/api/saved-route':
            origin,dest=txt(d,'origin',100).casefold(),txt(d,'destination',100).casefold()
            require(origin!=dest,'Origin and destination must differ',400)
            action=txt(d,'action')
            require(action in ('save','remove'),'Invalid action',400)
            if action=='save':
                require(scalar(c,'SELECT COUNT(*) FROM saved_routes WHERE uid=?',(uid,))<50,'Maximum 50 saved routes',409)
                c.execute('INSERT OR IGNORE INTO saved_routes VALUES(?,?,?,?)',(uid,origin,dest,now()))
            else:
                c.execute('DELETE FROM saved_routes WHERE uid=? AND origin=? AND destination=?',(uid,origin,dest))
            return self.write(c,{'ok':True})
        if not post and path == '/api/operator-insights':
            trips=rows(c,"SELECT t.id,t.origin,t.destination,t.departure,t.seats,t.price,t.status,COALESCE((SELECT SUM(b.seats) FROM bookings b WHERE b.trip=t.id AND b.status IN ('accepted','boarded','completed')),0) AS reserved,COALESCE((SELECT SUM(b.total) FROM bookings b WHERE b.trip=t.id AND b.payment='recorded' AND b.status!='cancelled'),0) AS receipts,COALESCE((SELECT SUM(e.amount) FROM expenses e WHERE e.trip=t.id),0) AS costs FROM trips t WHERE t.uid=? ORDER BY t.departure DESC LIMIT 100",(uid,))
            return self.reply({'trips':trips,'demand':rows(c,"SELECT origin,destination,COUNT(*) AS requests,SUM(seats) AS seats FROM requests WHERE status='open' AND departure>? GROUP BY origin,destination HAVING COUNT(*)>=3 ORDER BY SUM(seats) DESC LIMIT 30",(sast_stamp(),))})
        if not post and path == '/api/dashboard':
            return self.reply({
                'vehicles': rows(c, 'SELECT * FROM vehicles WHERE uid=?', (uid,)),
                'trips': rows(c, 'SELECT * FROM trips WHERE uid=? ORDER BY departure DESC', (uid,)),
                'bookings': rows(c, 'SELECT b.id,b.trip,b.seats,b.total,b.status,b.payment,b.method,t.origin,t.destination,t.departure FROM bookings b JOIN trips t ON t.id=b.trip WHERE b.uid=? ORDER BY b.id DESC', (uid,)),
                'incoming': rows(c, 'SELECT b.id,b.trip,b.name,b.phone,b.seats,b.total,b.status,b.payment,b.method,t.origin,t.destination FROM bookings b JOIN trips t ON t.id=b.trip WHERE t.uid=? ORDER BY b.id DESC', (uid,)),
                'expenses': rows(c, 'SELECT * FROM expenses WHERE uid=?', (uid,)),
                'requests': rows(c, 'SELECT id,origin,destination,departure,seats,budget,status,trip FROM requests WHERE uid=? ORDER BY id DESC', (uid,))
            })
        if not post and path == '/api/booking':
            b = load_booking(c, qint(query, 'id'))
            require(b and (b['passenger'] == uid or b['owner'] == uid), 'Booking not found', 404)
            return self.reply(booking_view(c, b, uid))
        if not post and path == '/api/messages':
            b = load_booking(c, qint(query, 'booking'))
            require(b and (b['passenger'] == uid or b['owner'] == uid), 'Booking not found', 404)
            since = int(query['since']) if str(query.get('since', '')).isdigit() else 0
            return self.reply(message_rows(c, b['id'], uid, since=since))
        if not post and path == '/api/notifications':
            return self.reply(rows(c, 'SELECT id,body,href,created,seen FROM notifications WHERE uid=? ORDER BY id DESC LIMIT 50', (uid,)))
        if post and path == '/api/notifications/read':
            c.execute('UPDATE notifications SET seen=1 WHERE uid=?', (uid,))
            return self.write(c, {'ok': True})
        if post and path == '/api/account':
            c.execute('UPDATE users SET name=?, phone=? WHERE id=?', (txt(d, 'name'), txt(d, 'phone', 30), uid))
            return self.write(c, {'ok': True})
        if post and path == '/api/password':
            limit('pw:' + str(uid), 10, 3600)
            current = txt(d, 'current', 128)
            password = txt(d, 'password', 128)
            require(len(password) >= 10, 'Password must be at least 10 characters', 400)
            user = c.execute('SELECT salt,pw FROM users WHERE id=?', (uid,)).fetchone()
            require(hmac.compare_digest(hashpw(current, user['salt']), user['pw']), 'Current password is incorrect', 401)
            salt = secrets.token_hex(16)
            c.execute('UPDATE users SET salt=?, pw=? WHERE id=?', (salt, hashpw(password, salt), uid))
            c.execute('DELETE FROM sessions WHERE uid=? AND token!=?', (uid, hashed))
            return self.write(c, {'ok': True})
        if post and path == '/api/account/delete':
            require(u['role'] != 'admin', 'Admin accounts cannot be deleted here', 403)
            require(txt(d, 'confirm') == 'DELETE', 'Type DELETE to confirm', 400)
            user = c.execute('SELECT salt,pw FROM users WHERE id=?', (uid,)).fetchone()
            require(hmac.compare_digest(hashpw(txt(d, 'password', 128), user['salt']), user['pw']), 'Current password is incorrect', 401)
            c.execute("UPDATE trips SET status='cancelled' WHERE uid=? AND status='open'", (uid,))
            c.execute("UPDATE bookings SET status='cancelled' WHERE uid=? AND status IN ('pending','accepted')", (uid,))
            c.execute("UPDATE bookings SET status='cancelled' WHERE status IN ('pending','accepted') AND trip IN (SELECT id FROM trips WHERE uid=?)", (uid,))
            c.execute("UPDATE requests SET status='cancelled' WHERE uid=? AND status IN ('open','matched')", (uid,))
            c.execute("UPDATE bookings SET name='Deleted user', phone='' WHERE uid=?", (uid,))
            c.execute("UPDATE requests SET name='Deleted user',phone='' WHERE uid=?", (uid,))
            c.execute("UPDATE messages SET name='Deleted user' WHERE uid=?", (uid,))
            c.execute("UPDATE support SET name='Deleted user',email='' WHERE uid=?", (uid,))
            c.execute('DELETE FROM notifications WHERE uid=?', (uid,))
            c.execute('DELETE FROM user_blocks WHERE blocker=? OR blocked=?',(uid,uid))
            c.execute('DELETE FROM route_alerts WHERE uid=?',(uid,))
            c.execute('DELETE FROM saved_routes WHERE uid=?',(uid,))
            salt = secrets.token_hex(16)
            c.execute("UPDATE users SET name='Deleted user', email=?, phone='', salt=?, pw=?, active=0 WHERE id=?", (f'deleted-{uid}@users.invalid', salt, hashpw(secrets.token_urlsafe(32), salt), uid))
            c.execute('DELETE FROM sessions WHERE uid=?', (uid,))
            return self.write(c, {'ok': True}, cookie=session_cookie('', 0))
        if post and path == '/api/vehicle':
            c.execute('BEGIN IMMEDIATE')
            kind = txt(d, 'kind')
            require(kind in KINDS, 'Invalid type', 400)
            plate = txt(d, 'plate', 20).upper()
            require(len(plate) >= 2, 'Invalid plate', 400)
            if os.getenv('DATABASE_URL'):
                c.execute('SELECT pg_advisory_xact_lock(?)', (int(hashlib.sha256(plate.encode()).hexdigest()[:8], 16),))
            require(not c.execute("SELECT id FROM vehicles WHERE replace(upper(plate),' ','')=replace(upper(?),' ','') AND status!='rejected'", (plate,)).fetchone(), 'This vehicle is already registered', 409)
            c.execute('INSERT INTO vehicles(uid,make,plate,seats,kind,notes) VALUES(?,?,?,?,?,?)', (uid, txt(d, 'make'), plate, num(d, 'seats', 1, 22), kind, block(d, 'notes', 1000)))
            return self.write(c, {'ok': True})
        if not post and path == '/api/admin':
            require(u['role'] == 'admin')
            return self.reply({
                'incidents': rows(c,'SELECT ref,reporter,booking,category,description,status,created FROM incidents ORDER BY created DESC LIMIT 100'),
                'reviews': rows(c,'SELECT vehicle,category,decision,expiry FROM compliance_reviews'),
                'vehicles': rows(c, 'SELECT v.*,u.name,u.email FROM vehicles v JOIN users u ON u.id=v.uid ORDER BY v.id DESC'),
                'audits': rows(c, 'SELECT a.action,a.target,a.created,u.email FROM audits a LEFT JOIN users u ON u.id=a.uid ORDER BY a.id DESC LIMIT 50'),
                'support': rows(c, 'SELECT id,name,email,message,created,status FROM support ORDER BY id DESC LIMIT 50'),
                'users': rows(c, 'SELECT id,name,email,phone,role,active FROM users ORDER BY id DESC'),
                'counts': {
                    'users': scalar(c, 'SELECT COUNT(*) FROM users WHERE active=1'),
                    'trips': scalar(c, "SELECT COUNT(*) FROM trips WHERE status='open'"),
                    'requests': scalar(c, "SELECT COUNT(*) FROM requests WHERE status='open'"),
                    'bookings': scalar(c, "SELECT COUNT(*) FROM bookings WHERE status IN ('pending','accepted','boarded')")
                }
            })
        if post and path == '/api/verify':
            require(u['role'] == 'admin')
            status = txt(d, 'status')
            require(status in ('approved', 'rejected', 'suspended'), 'Invalid status', 400)
            if status == 'approved':
                expiry = txt(d, 'expiry', 10)
                require(re.fullmatch(r'\d{4}-\d{2}-\d{2}', expiry) and datetime.date.fromisoformat(expiry) >= sast_now().date(), 'Valid expiry required', 400)
            else:
                expiry = str(d.get('expiry') or '')[:10]
            vid = num(d, 'vehicle', 1, 2**31)
            owner = c.execute('SELECT uid FROM vehicles WHERE id=?', (vid,)).fetchone()
            require(owner, 'Vehicle not found', 404)
            if status == 'approved':
                require(eligible(c, vid, expiry), 'Complete all required compliance reviews first', 409)
            c.execute('UPDATE vehicles SET status=?,expiry=? WHERE id=?', (status, expiry, vid))
            c.execute('INSERT INTO audits(uid,action,target,created) VALUES(?,?,?,?)', (uid, status, vid, now()))
            notify_user(c, owner['uid'], f'Vehicle verification updated: {status}.', '#dashboard')
            return self.write(c, {'ok': True})
        if post and path == '/api/user-status':
            require(u['role'] == 'admin')
            action = txt(d, 'action')
            require(action in ('suspend', 'restore'), 'Invalid action', 400)
            target = c.execute('SELECT id,role FROM users WHERE id=?', (num(d, 'id', 1, 2**31),)).fetchone()
            require(target, 'User not found', 404)
            require(target['role'] != 'admin' and target['id'] != uid, 'That account cannot be changed here', 403)
            c.execute('UPDATE users SET active=? WHERE id=?', (0 if action == 'suspend' else 1, target['id']))
            if action == 'suspend':
                c.execute('DELETE FROM sessions WHERE uid=?', (target['id'],))
            c.execute('INSERT INTO audits(uid,action,target,created) VALUES(?,?,?,?)', (uid, action, target['id'], now()))
            return self.write(c, {'ok': True})
        if post and path == '/api/support-close':
            require(u['role'] == 'admin')
            require(txt(d, 'action') == 'closed', 'Invalid action', 400)
            sid = num(d, 'id', 1, 2**31)
            require(c.execute('SELECT id FROM support WHERE id=?', (sid,)).fetchone(), 'Message not found', 404)
            c.execute("UPDATE support SET status='closed' WHERE id=?", (sid,))
            return self.write(c, {'ok': True})
        if post and path == '/api/trip':
            c.execute('BEGIN IMMEDIATE')
            marketplace.assert_driver(c, uid)
            vehicle = c.execute('SELECT * FROM vehicles WHERE id=? AND uid=?', (num(d, 'vehicle', 1, 2**31), uid)).fetchone()
            dep = departure(d)
            require(vehicle and vehicle['status'] == 'approved' and vehicle['expiry'] and vehicle['expiry'] >= dep[:10], 'Approved vehicle with current verification required')
            require(eligible(c, vehicle['id'], dep[:10]), 'Required compliance reviews are missing or expired', 409)
            origin, dest = txt(d, 'origin'), txt(d, 'destination')
            require(origin.casefold() != dest.casefold(), 'Origin and destination must differ', 400)
            seats = num(d, 'seats', 1, vehicle['seats'])
            require(not c.execute("SELECT id FROM trips WHERE vehicle=? AND status='open' AND departure=?", (vehicle['id'], dep)).fetchone(), 'Vehicle already scheduled at this departure', 409)
            require(not c.execute("SELECT id FROM trips WHERE uid=? AND lower(origin)=lower(?) AND lower(destination)=lower(?) AND departure=? AND status='open'", (uid, origin, dest, dep)).fetchone(), 'You already listed this trip', 409)
            req_id = None
            if d.get('request') not in (None, ''):
                req_id = num(d, 'request', 1, 2**31)
                req = c.execute("SELECT * FROM requests WHERE id=? AND status='open'", (req_id,)).fetchone()
                require(req, 'Request unavailable', 409)
                require(req['uid'] != uid, 'Cannot answer your own request', 400)
                require(req['departure'] > sast_stamp() and abs((datetime.datetime.fromisoformat(dep)-datetime.datetime.fromisoformat(req['departure'])).total_seconds()) <= 7200, 'Departure must be within two hours of the requested time', 400)
                require(seats >= req['seats'] and num(d, 'price', 0, 10000000) <= req['budget'], 'Offer must meet requested seats and budget', 400)
                require(req['origin'].casefold() == origin.casefold() and req['destination'].casefold() == dest.casefold(), 'Use the same towns as the request', 400)
            cur = c.execute('INSERT INTO trips(uid,vehicle,origin,destination,departure,seats,price,notes,request_id) VALUES(?,?,?,?,?,?,?,?,?)', (uid, vehicle['id'], origin, dest, dep, seats, num(d, 'price', 0, 10000000), block(d, 'notes', 1000, required=False), req_id))
            marketplace.save_trip_extra(c, cur.lastrowid, d)
            for watcher in rows(c,'SELECT sr.uid FROM saved_routes sr JOIN users u ON u.id=sr.uid WHERE sr.origin=? AND sr.destination=? AND sr.uid<>? AND u.active=1',(origin.casefold(),dest.casefold(),uid)):
                if not blocked(c,watcher['uid'],uid):
                    c.execute('INSERT OR IGNORE INTO route_alerts VALUES(?,?)',(watcher['uid'],cur.lastrowid))
                    notify_user(c,watcher['uid'],'A journey is available on a saved route.',f"#trip/{cur.lastrowid}")
            if req_id:
                c.execute("UPDATE requests SET status='matched', trip=? WHERE id=?", (cur.lastrowid, req_id))
                req = c.execute('SELECT uid FROM requests WHERE id=?', (req_id,)).fetchone()
                notify_user(c, req['uid'], 'A driver published a trip for your lift request.', f"#trip/{cur.lastrowid}")
            return self.write(c, {'ok': True})
        if post and path == '/api/booking-action':
            c.execute('BEGIN IMMEDIATE')
            b = load_booking(c, num(d, 'id', 1, 2**31))
            require(b, 'Booking not found', 404)
            if d.get('action') == 'boarded':
                limit('boarding:'+str(uid), 15, 600)
            lock_trip(c, b['trip'])
            apply_booking_action(c, b, txt(d, 'action'), uid, d.get('pin',''))
            return self.write(c, {'ok': True})
        if post and path == '/api/request-action':
            action = txt(d, 'action')
            require(action == 'cancelled', 'Invalid action', 400)
            req = c.execute('SELECT * FROM requests WHERE id=? AND uid=?', (num(d, 'id', 1, 2**31), uid)).fetchone()
            require(req, 'Request not found', 404)
            require(req['status'] in ('open', 'matched'), 'Invalid transition', 409)
            c.execute("UPDATE requests SET status='cancelled' WHERE id=?", (req['id'],))
            return self.write(c, {'ok': True})
        if post and path == '/api/payment':
            c.execute('BEGIN IMMEDIATE')
            method = txt(d, 'method')
            require(method in METHODS, 'Invalid method', 400)
            b = c.execute('SELECT b.*,t.uid AS owner FROM bookings b JOIN trips t ON t.id=b.trip WHERE b.id=?', (num(d, 'id', 1, 2**31),)).fetchone()
            require(b and b['owner'] == uid and b['status'] in ('accepted', 'boarded', 'completed'), 'Booking not found', 404)
            lock_trip(c, b['trip'])
            require(method != 'Free' or b['total'] == 0, 'Nonzero fare', 400)
            require(b['payment'] != 'recorded' or b['method'] == method, 'Payment already recorded; contact support for corrections', 409)
            if b['payment'] != 'recorded':
                c.execute('INSERT INTO audits(uid,action,target,created) VALUES(?,?,?,?)', (uid, 'payment_recorded:' + method, b['id'], now()))
            c.execute("UPDATE bookings SET payment='recorded', method=? WHERE id=?", (method, b['id']))
            return self.write(c, {'ok': True})
        if post and path == '/api/expense':
            tid = num(d, 'trip', 1, 2**31)
            require(c.execute('SELECT id FROM trips WHERE id=? AND uid=?', (tid, uid)).fetchone(), 'Trip not found', 404)
            category = txt(d, 'category')
            require(category in EXPENSES, 'Invalid category', 400)
            c.execute('INSERT INTO expenses(uid,trip,category,amount,created) VALUES(?,?,?,?,?)', (uid, tid, category, num(d, 'amount', 1, 100000000), now()))
            return self.write(c, {'ok': True})
        if post and path == '/api/message':
            limit('msg:' + str(uid), 40, 600)
            body = block(d, 'body', 1000)
            b = load_booking(c, num(d, 'booking', 1, 2**31))
            require(b and (b['passenger'] == uid or b['owner'] == uid), 'Booking not found', 404)
            require(not blocked(c,b['owner'],b['passenger']), 'Messaging restricted',403)
            c.execute('INSERT INTO messages(booking,uid,name,body,created) VALUES(?,?,?,?,?)', (b['id'], uid, u['name'], body, now()))
            target = b['passenger'] if uid == b['owner'] else b['owner']
            notify_user(c, target, f"New message from {u['name']}.", f"#booking/{b['id']}")
            return self.write(c, {'ok': True})
        if post and path == '/api/cancel-trip':
            c.execute('BEGIN IMMEDIATE')
            tid = num(d, 'id', 1, 2**31)
            lock_trip(c, tid)
            t = c.execute('SELECT id,status,request_id FROM trips WHERE id=? AND uid=?', (tid, uid)).fetchone()
            require(t, 'Trip not found', 404)
            require(t['status'] == 'open', 'Trip is not open', 409)
            require(not c.execute("SELECT id FROM bookings WHERE trip=? AND status IN ('boarded','completed')", (tid,)).fetchone(), 'This trip already has boarded or completed passengers. Complete it instead.', 409)
            people = rows(c, "SELECT id,uid FROM bookings WHERE trip=? AND status IN ('pending','accepted')", (tid,))
            c.execute("UPDATE trips SET status='cancelled' WHERE id=?", (tid,))
            c.execute("UPDATE bookings SET status='cancelled' WHERE trip=? AND status IN ('pending','accepted')", (tid,))
            if t['request_id']:
                c.execute("UPDATE requests SET status='open', trip=NULL WHERE id=? AND status='matched'", (t['request_id'],))
            for person in people:
                notify_user(c, person['uid'], 'A trip you booked was cancelled.', f"#booking/{person['id']}")
            return self.write(c, {'ok': True})
        if post and path == '/api/complete-trip':
            tid = num(d, 'id', 1, 2**31)
            c.execute('BEGIN IMMEDIATE')
            lock_trip(c, tid)
            require(c.execute("SELECT id FROM trips WHERE id=? AND uid=? AND status IN ('open','enroute')", (tid, uid)).fetchone(), 'Trip not found', 404)
            require(c.execute('SELECT departure FROM trips WHERE id=?', (tid,)).fetchone()['departure'] <= sast_stamp(), 'Cannot complete before departure', 409)
            c.execute("UPDATE requests SET status='fulfilled' WHERE trip=? AND status='matched'", (tid,))
            c.execute("UPDATE trips SET status='completed' WHERE id=?", (tid,))
            c.execute("UPDATE bookings SET status='completed' WHERE trip=? AND status='boarded'", (tid,))
            c.execute("UPDATE bookings SET status='cancelled' WHERE trip=? AND status IN ('pending','accepted')", (tid,))
            return self.write(c, {'ok': True})
        self.reply({'error': 'Not found'}, 404)

    def handle_request(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if not path.startswith('/api/'):
            if self.command != 'GET':
                return self.reply({'error': 'Method not allowed'}, 405)
            return self.serve_static(path)
        try:
            post = self.command == 'POST'
            d = self.read_json(2000000 if path == '/api/documents' else 65536) if post else {}
            query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
            with db() as c:
                if path.startswith('/api/'):
                    marketplace.bump('requests')
                raw = ''
                for part in (self.headers.get('Cookie') or '').split(';'):
                    part = part.strip()
                    if part.startswith('sid='):
                        raw = part[4:]
                        break
                hashed = hashlib.sha256(raw.encode()).hexdigest() if raw else ''
                u = c.execute('SELECT users.id,name,email,phone,role,active FROM sessions JOIN users ON users.id=sessions.uid WHERE token=? AND expires>?', (hashed, now())).fetchone() if raw else None
                disabled = False
                if u and u['active'] == 0:
                    c.execute('DELETE FROM sessions WHERE token=?', (hashed,))
                    c.commit()
                    u = None
                    disabled = True
                uid = u['id'] if u else None
                self.dispatch(c, path, post, query, d, u, uid, hashed, disabled, self.client_ip())
        except ValueError as e:
            arg = e.args[0] if e.args else ''
            status, msg = arg if isinstance(arg, tuple) and len(arg) == 2 else (400, 'Invalid request')
            self.reply({'error': str(msg)}, int(status))
        except sqlite3.IntegrityError:
            self.reply({'error': 'Duplicate or invalid record'}, 409)
        except Exception as e:
            marketplace.bump('errors')
            marketplace.alert('%s %s' % (type(e).__name__, path))
            print(type(e).__name__, path, flush=True)
            self.reply({'error': 'Server error'}, 500)

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def do_PUT(self):
        self.reply({'error': 'Method not allowed'}, 405)

    def do_PATCH(self):
        self.reply({'error': 'Method not allowed'}, 405)

    def do_DELETE(self):
        self.reply({'error': 'Method not allowed'}, 405)

    def log_message(self, fmt, *args):
        print('%s - %s' % (self.address_string(), fmt % args), flush=True)

if __name__ == '__main__':
    if os.getenv('APP_ENV') == 'production':
        raise SystemExit('Use the WSGI entry point in production')
    init()
    port = int(os.getenv('PORT', '8000'))
    httpd = Server(('0.0.0.0', port), Handler)
    print(f'RideLink listening on http://127.0.0.1:{port}', flush=True)
    httpd.serve_forever()
