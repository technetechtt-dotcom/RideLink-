import sqlite3, unittest, tempfile, subprocess, os, time, json, urllib.request, urllib.error, http.cookiejar, sys, re
from pathlib import Path
class Smoke(unittest.TestCase):
 def test_flow(self):
  with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
   port='18765'; env={**os.environ,'PORT':port,'DB_PATH':tmp+'/test.db','ADMIN_EMAIL':'admin@example.com','ADMIN_PASSWORD':'test-admin-password'}; p=subprocess.Popen([sys.executable,'server.py'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=Path(__file__).parent)
   try:
    base='http://127.0.0.1:'+port+'/api/'
    def client(): return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def call(c,path,d=None,status=200):
     req=urllib.request.Request(base+path,data=None if d is None else json.dumps(d).encode(),headers={'Content-Type':'application/json'}); 
     try: r=c.open(req,timeout=5)
     except urllib.error.HTTPError as e:r=e
     self.assertEqual(r.code,status);return json.load(r)
    for _ in range(50):
     try:call(client(),'me');break
     except OSError:time.sleep(.1)
    driver=client(); admin=client(); guest=client(); commuter=client()
    for c,name in [(driver,'Driver'),(commuter,'Commuter')]:call(c,'register',dict(name=name,email=name.lower()+'@example.com',phone='0821234567',password='test-password-123'))
    call(driver,'vehicle',dict(make='Toyota',plate='ABC123',seats=2,kind='Private motorist',notes='Offline review'))
    v=call(driver,'dashboard')['vehicles'][0]['id']; trip=dict(vehicle=v,origin='Kimberley',destination='Bloemfontein',departure='2099-01-01T08:00',seats=2,price=15000)
    call(driver,'trip',trip,403);call(admin,'login',dict(email='admin@example.com',password='test-admin-password'));call(driver,'verify',dict(vehicle=v,status='approved',expiry='2099-01-02'),403);call(admin,'verify',dict(vehicle=v,status='approved',expiry='2099-01-02'));call(driver,'trip',trip);t=call(guest,'trips')[0]['id'];b=call(guest,'book',dict(trip=t,name='Guest',phone='0820000000',seats=2)); b2=call(commuter,'book',dict(trip=t,seats=1));call(driver,'booking-action',dict(id=b['reference'],action='accepted'));call(driver,'booking-action',dict(id=b2['reference'],action='accepted'),409);self.assertEqual(call(guest,'guest',dict(secret=b['secret']))['status'],'accepted');call(driver,'payment',dict(id=b['reference'],method='Cash'));call(driver,'booking-action',dict(id=b['reference'],action='boarded',pin='invalid'),403);call(driver,'booking-action',dict(id=b['reference'],action='boarded',pin=call(guest,'guest',dict(secret=b['secret']))['boarding_code']));call(driver,'expense',dict(trip=t,category='Fuel',amount=5000));call(driver,'complete-trip',dict(id=t),409);
    with sqlite3.connect(tmp+'/test.db') as conn: conn.execute("UPDATE trips SET departure='2000-01-01T08:00' WHERE id=?", (t,))
    call(driver,'complete-trip',dict(id=t));self.assertEqual(call(driver,'dashboard')['incoming'][1]['status'],'completed');self.assertEqual(call(guest,'trips'),[]);r=call(guest,'request',dict(name='Guest',phone='0820000000',origin='A',destination='B',departure='2099-01-01T08:00',seats=1,budget=0));self.assertEqual(call(guest,'guest',dict(secret=r['secret']))['status'],'open')
    origin='http://127.0.0.1:'+port
    self.assertIn(b'href="#safety"', urllib.request.urlopen(origin+'/', timeout=5).read())
    self.assertIn(b'id="app"', urllib.request.urlopen(origin+'/safety', timeout=5).read())
    self.assertTrue(urllib.request.urlopen(origin+'/favicon.ico', timeout=5).headers.get('Content-Type','').startswith('image/'))
    try: urllib.request.urlopen(origin+'/missing.js', timeout=5); self.fail('expected 404')
    except urllib.error.HTTPError as e: self.assertEqual(e.code,404)
    call(driver,'nope',dict(a=1),404); call(guest,'admin',status=401); call(driver,'admin',status=403); call(guest,'trip?id=999999',status=404)
    call(commuter,'account',dict(name='Commuter Updated',phone='0821234567')); self.assertEqual(call(commuter,'me')['name'],'Commuter Updated')
    call(commuter,'password',dict(current='test-password-123',password='new-password-123'))
    trip3=dict(vehicle=v,origin='George',destination='Cape Town',departure='2099-01-02T12:00',seats=2,price=20000); call(driver,'trip',trip3)
    tid=next(x['id'] for x in call(guest,'trips') if x['origin']=='George'); self.assertEqual(call(guest,'trip?id='+str(tid))['destination'],'Cape Town')
    bk=call(commuter,'book',dict(trip=tid,seats=1)); call(driver,'booking-action',dict(id=bk['reference'],action='accepted'))
    call(commuter,'message',dict(booking=bk['reference'],body='I will wait at the station.')); self.assertEqual(call(driver,'messages?booking='+str(bk['reference']))[-1]['body'],'I will wait at the station.')
    call(commuter,'book',dict(trip=tid,seats=1),409)
    g=call(guest,'book',dict(trip=tid,name='Other',phone='0830000000',seats=1)); call(guest,'guest-action',dict(secret=g['secret'],action='cancelled')); self.assertEqual(call(guest,'guest',dict(secret=g['secret']))['status'],'cancelled')
    req=call(commuter,'request',dict(origin='Upington',destination='Kimberley',departure='2099-01-02T13:00',seats=1,budget=0))
    call(driver,'trip',dict(vehicle=v,origin='Upington',destination='Kimberley',departure='2099-01-02T13:30',seats=1,price=0,request=req['reference']))
    self.assertFalse(any(x['id']==req['reference'] for x in call(guest,'requests')))
    self.assertTrue(any(x['id']==req['reference'] and x['status']=='matched' and x['trip'] for x in call(commuter,'dashboard')['requests']))
    req2=call(commuter,'request',dict(origin='George',destination='Durban',departure='2099-01-02T16:00',seats=1,budget=0))
    call(driver,'trip',dict(vehicle=v,origin='George',destination='Cape Town',departure='2099-01-02T16:30',seats=1,price=0,request=req2['reference']),400)
    call(commuter,'request-action',dict(id=req2['reference'],action='cancelled'))
    call(driver,'trip',dict(vehicle=v,origin='Welkom',destination='Bloemfontein',departure='2099-01-02T15:00',seats=1,price=1000))
    wid=next(x['id'] for x in call(driver,'dashboard')['trips'] if x['origin']=='Welkom' and x['status']=='open'); call(driver,'cancel-trip',dict(id=wid))
    self.assertEqual(next(x['status'] for x in call(driver,'dashboard')['trips'] if x['id']==wid),'cancelled')
    self.assertFalse(any(x['id']==wid for x in call(guest,'trips')))
    call(guest,'support',dict(name='Guest',email='guest@example.com',message='Need help with a booking'))
    admin_view=call(admin,'admin'); self.assertTrue(any(s['message']=='Need help with a booking' and s['status']=='open' for s in admin_view['support']))
    call(admin,'support-close',dict(id=next(s['id'] for s in admin_view['support'] if s['message']=='Need help with a booking'),action='closed'))
    aid=call(admin,'me')['id']; call(admin,'user-status',dict(id=aid,action='suspend'),403)
    extra=client(); call(extra,'register',dict(name='Temp',email='temp@example.com',phone='0829999999',password='test-password-123'))
    call(extra,'account/delete',dict(confirm='DELETE',password='test-password-123')); self.assertIsNone(call(extra,'me'))
    call(extra,'login',dict(email='temp@example.com',password='test-password-123'),401)
    cid=call(commuter,'me')['id']; call(admin,'user-status',dict(id=cid,action='suspend')); call(commuter,'dashboard',status=401)
    call(admin,'user-status',dict(id=cid,action='restore')); call(commuter,'login',dict(email='commuter@example.com',password='new-password-123'))
    self.assertEqual(call(commuter,'me')['name'],'Commuter Updated')
   finally:p.terminate();p.wait()
class Routes(unittest.TestCase):
 def test_links_are_pages(self):
  root=Path(__file__).parent/'public'
  js=(root/'app.js').read_text(encoding='utf-8'); html=(root/'index.html').read_text(encoding='utf-8'); text=js+html
  hrefs=set(re.findall(r'href="#([a-z]+)', text))-{'app'}
  listed=set(re.findall(r"'([a-z]+)'", re.search(r'const PAGES = \[(.*?)\]', js, re.S).group(1)))
  self.assertEqual(hrefs, listed, sorted(hrefs^listed))
  for name in listed: self.assertRegex(js, r"page\s*===\s*'%s'"%name)
  self.assertIn('href="#trip/', js); self.assertIn('href="#booking/', js); self.assertNotIn('javascript:', text.lower())
if __name__=='__main__':unittest.main()
