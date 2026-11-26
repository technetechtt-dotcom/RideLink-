import os, sqlite3, json, secrets, hashlib, hmac, re, datetime, mimetypes
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
ROOT=Path(__file__).parent; DB=Path(os.environ.get('DB_PATH',ROOT/'ridelink.db')); PUBLIC=ROOT/'public'
def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def hashpw(p,s): return hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT,email TEXT UNIQUE,phone TEXT,salt TEXT,pw TEXT,role TEXT DEFAULT 'user');
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER REFERENCES users(id),expires TEXT);
CREATE TABLE IF NOT EXISTS vehicles(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),make TEXT,plate TEXT,seats INTEGER,kind TEXT,status TEXT DEFAULT 'pending',notes TEXT DEFAULT '',expiry TEXT);
CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),vehicle INTEGER REFERENCES vehicles(id),origin TEXT,destination TEXT,departure TEXT,seats INTEGER,price INTEGER,status TEXT DEFAULT 'open',notes TEXT);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,trip INTEGER REFERENCES trips(id),uid INTEGER REFERENCES users(id),name TEXT,phone TEXT,seats INTEGER,total INTEGER,status TEXT DEFAULT 'pending',payment TEXT DEFAULT 'unpaid',method TEXT DEFAULT '',secret TEXT UNIQUE,created TEXT);
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),name TEXT,phone TEXT,origin TEXT,destination TEXT,departure TEXT,seats INTEGER,budget INTEGER,secret TEXT UNIQUE,status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),trip INTEGER REFERENCES trips(id),category TEXT,amount INTEGER,created TEXT);
CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY,uid INTEGER,action TEXT,target INTEGER,created TEXT);''')
  email=os.getenv('ADMIN_EMAIL'); pw=os.getenv('ADMIN_PASSWORD')
  if email and pw and len(pw)>=12:
   s=secrets.token_hex(16); c.execute('INSERT OR IGNORE INTO users(name,email,phone,salt,pw,role) VALUES(?,?,?,?,?,?)',('Administrator',email.lower(),'',s,hashpw(pw,s),'admin'))
def rows(c,q,a=()): return [dict(r) for r in c.execute(q,a)]
def require(ok,msg='Not authorised',status=403):
 if not ok: raise ValueError((status,msg))
def txt(d,k,n=200):
 v=str(d.get(k,'')).strip(); require(0<len(v)<=n,'Invalid '+k,400); return v
def num(d,k,lo,hi):
 v=d.get(k); require(type(v)==int and lo<=v<=hi,'Invalid '+k,400); return v
def departure(d):
 v=txt(d,'departure',30)
 try: t=datetime.datetime.fromisoformat(v); require(t.tzinfo is None and t>datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).replace(tzinfo=None),'Departure must be in the future (SAST)',400)
 except ValueError: raise ValueError((400,'Enter a future departure in SAST'))
 return v
class Handler(BaseHTTPRequestHandler):
 def reply(self,data,status=200,cookie=None):
  b=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Length',str(len(b)))
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers(); self.wfile.write(b)
 def do_GET(self): self.handle_request()
 def do_POST(self): self.handle_request()
 def handle_request(self):
  p=urlparse(self.path); path=p.path
  if not path.startswith('/api/'):
   if self.command!='GET': return self.reply({'error':'Method not allowed'},405)
   f=(PUBLIC/(path.lstrip('/') or 'index.html')).resolve()
   if not f.is_relative_to(PUBLIC) or not f.is_file(): return self.reply({'error':'Not found'},404)
   b=f.read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(f)[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(b))); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"); self.end_headers(); self.wfile.write(b); return
  try:
   d={}; post=self.command=='POST'
   if post:
    origin=self.headers.get('Origin'); require(not origin or urlparse(origin).netloc==self.headers.get('Host'),'Invalid origin'); require(self.headers.get('Content-Type','').split(';')[0]=='application/json','JSON required',415); size=int(self.headers.get('Content-Length',0)); require(0<size<=65536,'Invalid request size',400); d=json.loads(self.rfile.read(size)); require(isinstance(d,dict),'Invalid body',400)
   with db() as c:
    token=next((x.strip()[4:] for x in self.headers.get('Cookie','').split(';') if x.strip().startswith('sid=')),''); u=c.execute('SELECT users.id,name,email,phone,role FROM sessions JOIN users ON users.id=sessions.uid WHERE token=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),now())).fetchone(); uid=u['id'] if u else None
    if post and path in ['/api/register','/api/login']:
     email=txt(d,'email').lower(); pw=txt(d,'password',128)
     if path.endswith('register'):
      require(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) and len(pw)>=10,'Valid email and password of at least 10 characters required',400); s=secrets.token_hex(16); c.execute('INSERT INTO users(name,email,phone,salt,pw) VALUES(?,?,?,?,?)',(txt(d,'name'),email,txt(d,'phone',30),s,hashpw(pw,s)))
     a=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone(); require(a and hmac.compare_digest(hashpw(pw,a['salt']),a['pw']),'Invalid credentials',401); token=secrets.token_urlsafe(32); c.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),a['id'],(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=7)).isoformat())); c.commit(); return self.reply({'ok':True},cookie='sid='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800'+('; Secure' if os.getenv('SECURE_COOKIE')=='1' else ''))
    if post and path=='/api/logout': c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),)); c.commit(); return self.reply({'ok':True},cookie='sid=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict')
    if not post and path=='/api/me': return self.reply(dict(u) if u else None)
    if not post and path=='/api/trips':
     return self.reply(rows(c,"SELECT t.*,v.make,v.kind,u.name AS driver,t.seats-COALESCE((SELECT SUM(seats) FROM bookings b WHERE b.trip=t.id AND b.status IN ('accepted','boarded','completed')),0) AS available FROM trips t JOIN vehicles v ON v.id=t.vehicle JOIN users u ON u.id=t.uid WHERE t.status='open' AND v.status='approved' AND v.expiry>=substr(t.departure,1,10) AND t.departure>? ORDER BY departure",(datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).replace(tzinfo=None).isoformat(timespec='minutes'),)))
    if not post and path=='/api/requests': return self.reply(rows(c,"SELECT id,origin,destination,departure,seats,budget FROM requests WHERE status='open' ORDER BY departure"))
    if post and path in ['/api/book','/api/request']:
     c.execute('BEGIN IMMEDIATE'); name=u['name'] if u else txt(d,'name'); phone=u['phone'] if u else txt(d,'phone',30); seats=num(d,'seats',1,22); secret=secrets.token_urlsafe(24)
     if path.endswith('book'):
      t=c.execute("SELECT t.*,v.status AS verification,v.expiry FROM trips t JOIN vehicles v ON v.id=t.vehicle WHERE t.id=?",(num(d,'trip',1,2**31),)).fetchone(); require(t and t['status']=='open' and t['verification']=='approved' and t['expiry']>=t['departure'][:10] and t['departure']>datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).replace(tzinfo=None).isoformat(timespec='minutes'),'Trip unavailable',409); require(t['uid']!=uid,'Cannot book your own trip',400); used=c.execute("SELECT COALESCE(SUM(seats),0) FROM bookings WHERE trip=? AND status IN ('accepted','boarded','completed')",(t['id'],)).fetchone()[0]; require(seats<=t['seats']-used,'Not enough seats',409); cur=c.execute('INSERT INTO bookings(trip,uid,name,phone,seats,total,secret,created) VALUES(?,?,?,?,?,?,?,?)',(t['id'],uid,name,phone,seats,seats*t['price'],secret,now()))
     else: cur=c.execute('INSERT INTO requests(uid,name,phone,origin,destination,departure,seats,budget,secret) VALUES(?,?,?,?,?,?,?,?,?)',(uid,name,phone,txt(d,'origin'),txt(d,'destination'),departure(d),seats,num(d,'budget',0,10000000),secret))
     c.commit(); return self.reply({'reference':cur.lastrowid,'secret':secret,'type':'booking' if path.endswith('book') else 'request'})
    if post and path=='/api/guest':
     secret=txt(d,'secret'); b=c.execute('SELECT b.id,b.status,b.seats,b.total,b.payment,t.origin,t.destination,t.departure FROM bookings b JOIN trips t ON t.id=b.trip WHERE b.secret=?',(secret,)).fetchone(); r=c.execute('SELECT id,status,origin,destination,departure,seats,budget FROM requests WHERE secret=?',(secret,)).fetchone(); require(b or r,'Reference not found',404); return self.reply(dict(b or r))
    require(u,'Sign in required',401)
    if not post and path=='/api/dashboard':
     return self.reply({'vehicles':rows(c,'SELECT * FROM vehicles WHERE uid=?',(uid,)),'trips':rows(c,'SELECT * FROM trips WHERE uid=? ORDER BY departure DESC',(uid,)),'bookings':rows(c,'SELECT b.id,b.trip,b.seats,b.total,b.status,b.payment,b.method,t.origin,t.destination,t.departure FROM bookings b JOIN trips t ON t.id=b.trip WHERE b.uid=? ORDER BY b.id DESC',(uid,)),'incoming':rows(c,'SELECT b.id,b.trip,b.name,b.seats,b.total,b.status,b.payment,b.method,t.origin,t.destination FROM bookings b JOIN trips t ON t.id=b.trip WHERE t.uid=? ORDER BY b.id DESC',(uid,)),'expenses':rows(c,'SELECT * FROM expenses WHERE uid=?',(uid,)),'requests':rows(c,'SELECT id,origin,destination,departure,seats,budget,status FROM requests WHERE uid=?',(uid,))})
    if post and path=='/api/vehicle':
     kind=txt(d,'kind'); require(kind in ['Private motorist','Long-distance taxi','Seven-seater','Shuttle'],'Invalid type',400); c.execute('INSERT INTO vehicles(uid,make,plate,seats,kind,notes) VALUES(?,?,?,?,?,?)',(uid,txt(d,'make'),txt(d,'plate',20).upper(),num(d,'seats',1,22),kind,txt(d,'notes',1000))); return self.reply({'ok':True})
    if not post and path=='/api/admin': require(u['role']=='admin'); return self.reply(rows(c,'SELECT v.*,u.name,u.email FROM vehicles v JOIN users u ON u.id=v.uid ORDER BY v.id DESC'))
    if post and path=='/api/verify':
     require(u['role']=='admin'); status=txt(d,'status'); require(status in ['approved','rejected','suspended'],'Invalid status',400); expiry=txt(d,'expiry',10); require(re.fullmatch(r'\d{4}-\d{2}-\d{2}',expiry) and datetime.date.fromisoformat(expiry)>=datetime.date.today(),'Valid expiry required',400); vid=num(d,'vehicle',1,2**31); c.execute('UPDATE vehicles SET status=?,expiry=? WHERE id=?',(status,expiry,vid)); c.execute('INSERT INTO audits(uid,action,target,created) VALUES(?,?,?,?)',(uid,status,vid,now())); return self.reply({'ok':True})
    if post and path=='/api/trip':
     v=c.execute('SELECT * FROM vehicles WHERE id=? AND uid=?',(num(d,'vehicle',1,2**31),uid)).fetchone(); dep=departure(d); require(v and v['status']=='approved' and v['expiry']>=dep[:10],'Approved vehicle with current verification required'); c.execute('INSERT INTO trips(uid,vehicle,origin,destination,departure,seats,price,notes) VALUES(?,?,?,?,?,?,?,?)',(uid,v['id'],txt(d,'origin'),txt(d,'destination'),dep,num(d,'seats',1,v['seats']),num(d,'price',0,10000000),str(d.get('notes',''))[:1000])); return self.reply({'ok':True})
    if post and path=='/api/booking-action':
     c.execute('BEGIN IMMEDIATE'); b=c.execute('SELECT b.*,t.uid AS owner,t.seats AS capacity,t.status AS tripstatus,v.status AS verification,v.expiry,t.departure FROM bookings b JOIN trips t ON t.id=b.trip JOIN vehicles v ON v.id=t.vehicle WHERE b.id=?',(num(d,'id',1,2**31),)).fetchone(); require(b,'Booking not found',404); action=txt(d,'action'); require(b['owner']==uid or (action=='cancelled' and b['uid']==uid)); transitions={'pending':['accepted','rejected','cancelled'],'accepted':['boarded','cancelled'],'boarded':['completed']}; require(action in transitions.get(b['status'],[]),'Invalid transition',409)
     if action=='accepted':
      used=c.execute("SELECT COALESCE(SUM(seats),0) FROM bookings WHERE trip=? AND status IN ('accepted','boarded','completed')",(b['trip'],)).fetchone()[0]; require(b['tripstatus']=='open' and b['verification']=='approved' and b['expiry']>=b['departure'][:10] and used+b['seats']<=b['capacity'],'No seats or verification unavailable',409)
     c.execute('UPDATE bookings SET status=? WHERE id=?',(action,b['id'])); return self.reply({'ok':True})
    if post and path=='/api/payment':
     bid=num(d,'id',1,2**31); method=txt(d,'method'); require(method in ['Cash','PayShap','EFT','Card (external)','Free'],'Invalid method',400); b=c.execute('SELECT b.*,t.uid AS owner FROM bookings b JOIN trips t ON t.id=b.trip WHERE b.id=?',(bid,)).fetchone(); require(b and b['owner']==uid and b['status'] in ['accepted','boarded','completed']); require(method!='Free' or b['total']==0,'Nonzero fare',400); c.execute("UPDATE bookings SET payment='recorded',method=? WHERE id=?",(method,bid)); return self.reply({'ok':True})
    if post and path=='/api/expense':
     tid=num(d,'trip',1,2**31); require(c.execute('SELECT id FROM trips WHERE id=? AND uid=?',(tid,uid)).fetchone()); c.execute('INSERT INTO expenses(uid,trip,category,amount,created) VALUES(?,?,?,?,?)',(uid,tid,txt(d,'category'),num(d,'amount',1,100000000),now())); return self.reply({'ok':True})
    if post and path=='/api/complete-trip':
     tid=num(d,'id',1,2**31); c.execute('BEGIN IMMEDIATE'); require(c.execute("SELECT id FROM trips WHERE id=? AND uid=? AND status='open'",(tid,uid)).fetchone()); c.execute("UPDATE trips SET status='completed' WHERE id=?",(tid,)); c.execute("UPDATE bookings SET status='completed' WHERE trip=? AND status='boarded'",(tid,)); c.execute("UPDATE bookings SET status='cancelled' WHERE trip=? AND status IN ('pending','accepted')",(tid,)); return self.reply({'ok':True})
    return self.reply({'error':'Not found'},404)
  except ValueError as e:
   arg=e.args[0] if e.args else ''; status,msg=arg if isinstance(arg,tuple) else (400,'Invalid request'); self.reply({'error':msg},status)
  except sqlite3.IntegrityError: self.reply({'error':'Duplicate or invalid record'},409)
  except Exception as e: print(type(e).__name__,flush=True); self.reply({'error':'Server error'},500)
if __name__=='__main__': init(); ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
