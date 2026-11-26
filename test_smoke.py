import unittest, tempfile, subprocess, os, time, json, urllib.request, urllib.error, http.cookiejar, sys
from pathlib import Path
class Smoke(unittest.TestCase):
 def test_flow(self):
  with tempfile.TemporaryDirectory() as tmp:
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
    call(driver,'trip',trip,403);call(admin,'login',dict(email='admin@example.com',password='test-admin-password'));call(driver,'verify',dict(vehicle=v,status='approved',expiry='2099-01-02'),403);call(admin,'verify',dict(vehicle=v,status='approved',expiry='2099-01-02'));call(driver,'trip',trip);t=call(guest,'trips')[0]['id'];b=call(guest,'book',dict(trip=t,name='Guest',phone='0820000000',seats=2)); b2=call(commuter,'book',dict(trip=t,seats=1));call(driver,'booking-action',dict(id=b['reference'],action='accepted'));call(driver,'booking-action',dict(id=b2['reference'],action='accepted'),409);self.assertEqual(call(guest,'guest',dict(secret=b['secret']))['status'],'accepted');call(driver,'payment',dict(id=b['reference'],method='Cash'));call(driver,'booking-action',dict(id=b['reference'],action='boarded'));call(driver,'expense',dict(trip=t,category='Fuel',amount=5000));call(driver,'complete-trip',dict(id=t));self.assertEqual(call(driver,'dashboard')['incoming'][1]['status'],'completed');self.assertEqual(call(guest,'trips'),[]);r=call(guest,'request',dict(name='Guest',phone='0820000000',origin='A',destination='B',departure='2099-01-01T08:00',seats=1,budget=0));self.assertEqual(call(guest,'guest',dict(secret=r['secret']))['status'],'open')
   finally:p.terminate();p.wait()
if __name__=='__main__':unittest.main()
