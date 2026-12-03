import base64, hashlib, hmac, json, os, sqlite3, subprocess, sys, threading, time, unittest, urllib.error, urllib.request, http.cookiejar
from pathlib import Path

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')

def totp(secret):
    pad = '=' * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(secret + pad, casefold=True)
    step = int(time.time()) // 30
    digest = hmac.new(key, step.to_bytes(8, 'big'), hashlib.sha1).digest()
    code = int.from_bytes(digest[(digest[-1] & 15):(digest[-1] & 15) + 4], 'big') & 0x7fffffff
    return '%06d' % (code % 1000000)

class Platform(unittest.TestCase):
    def test_marketplace_controls(self):
        with __import__('tempfile').TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            port = '18766'
            env = {**os.environ, 'PORT': port, 'DB_PATH': tmp + '/test.db', 'ADMIN_EMAIL': 'admin@example.com', 'ADMIN_PASSWORD': 'test-admin-password', 'PAYMENT_WEBHOOK_SECRET': 'test-secret'}
            env.pop('DATABASE_URL', None)
            env.pop('APP_ENV', None)
            proc = subprocess.Popen([sys.executable, 'server.py'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=Path(__file__).parent)
            try:
                base = 'http://127.0.0.1:' + port
                def client():
                    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                def raw(c, path, payload=None):
                    data = None if payload is None else json.dumps(payload).encode()
                    req = urllib.request.Request(base + '/api/' + path, data=data, headers={'Content-Type': 'application/json'})
                    try:
                        res = c.open(req, timeout=10)
                        body = res.read()
                        parsed = json.loads(body) if body and 'json' in res.headers.get('Content-Type', '') else body
                        return res.code, parsed
                    except urllib.error.HTTPError as exc:
                        body = exc.read()
                        try:
                            parsed = json.loads(body)
                        except Exception:
                            parsed = body
                        return exc.code, parsed
                def call(c, path, payload=None, status=200):
                    code, body = raw(c, path, payload)
                    self.assertEqual(code, status, body)
                    return body
                for _ in range(50):
                    try:
                        raw(client(), 'health')
                        break
                    except OSError:
                        time.sleep(0.1)
                else:
                    self.fail(proc.stderr.read().decode() if proc.stderr else 'server did not start')
                self.assertEqual(call(client(), 'health')['status'], 'ok')
                driver, rider, friend, admin, guest = client(), client(), client(), client(), client()
                call(driver, 'register', dict(name='Driver', email='driver@example.com', phone='0821000001', password='test-password-123'))
                call(rider, 'register', dict(name='Rider', email='rider@example.com', phone='0821000002', password='test-password-123'))
                call(friend, 'register', dict(name='Friend', email='friend@example.com', phone='0821000003', password='test-password-123'))
                code = call(driver, 'email/start', {})['dev_code']
                call(driver, 'email/confirm', dict(code=code))
                call(driver, 'email/confirm', dict(code=code), 401)
                self.assertEqual(call(driver, 'me')['email_verified'], 1)
                code = call(driver, 'phone/start', {})['dev_code']
                call(driver, 'phone/confirm', dict(code=code))
                reset = client()
                call(reset, 'register', dict(name='Reset', email='reset@example.com', phone='0821000009', password='test-password-123'))
                code = call(client(), 'recover', dict(email='reset@example.com'))['dev_code']
                call(client(), 'recover/confirm', dict(email='reset@example.com', code=code, password='reset-password-123'))
                self.assertIsNone(call(reset, 'me'))
                call(reset, 'login', dict(email='reset@example.com', password='test-password-123'), 401)
                call(reset, 'login', dict(email='reset@example.com', password='reset-password-123'))
                referral = call(driver, 'me')['referral']
                call(rider, 'referrals/claim', dict(code=referral))
                call(rider, 'referrals/claim', dict(code=referral), 409)
                self.assertEqual(call(rider, 'me')['credit'], 2000)
                call(driver, 'vehicle', dict(make='Toyota', plate='CA123456', seats=4, kind='Private motorist', notes='Offline review'))
                vehicle = call(driver, 'dashboard')['vehicles'][0]['id']
                call(admin, 'login', dict(email='admin@example.com', password='test-admin-password'))
                call(admin, 'verify', dict(vehicle=vehicle, status='approved', expiry='2099-12-31'))
                def trip(origin, dest, departure, seats=2, price=15000, **extra):
                    call(driver, 'trip', dict(vehicle=vehicle, origin=origin, destination=dest, departure=departure, seats=seats, price=price, **extra))
                    return next(item['id'] for item in call(guest, 'trips') if item['origin'] == origin and item['destination'] == dest and item['departure'] == departure)
                first = trip('Kimberley', 'Bloemfontein', '2099-01-01T08:00', pickup='Station', dropoff='Rank')
                second = trip('Bloemfontein', 'Cape Town', '2099-01-01T18:00')
                call(admin, 'places/verify', dict(trip=first))
                self.assertEqual(call(guest, 'trip?id=' + str(first))['place_verified'], 1)
                call(rider, 'request', dict(origin='Kimberley', destination='Bloemfontein', departure='2099-01-01T08:30', seats=1, budget=20000))
                self.assertTrue(any(item['id'] == first for item in call(rider, 'recommendations')))
                self.assertTrue(any(item['id'] == first for item in call(guest, 'trips?date=2099-01-02&flex=1')))
                call(rider, 'journeys', dict(trips=[first, second]))
                call(driver, 'return-trip', dict(id=second))
                monday = 0
                call(driver, 'schedules', dict(vehicle=vehicle, origin='Durban', destination='Johannesburg', weekday=monday, hour=9, minute=0, seats=1, price=1000))
                schedule = call(driver, 'market')['schedules'][0]['id']
                call(driver, 'schedules/run', dict(id=schedule))
                call(driver, 'companies', dict(name='Highveld Shuttles', kind='Transport operator', region='GP'))
                company = call(driver, 'operator')['companies'][0]['id']
                call(driver, 'companies/member', dict(company=company, email='friend@example.com', role='driver'))
                call(driver, 'fleet', dict(company=company, make='Quantum', plate='GP999999', seats=7, kind='Shuttle'))
                fleet = call(driver, 'operator')['vehicles'][0]['id']
                call(driver, 'fleet/assign', dict(vehicle=fleet, driver=call(friend, 'me')['id']))
                self.assertTrue(call(driver, 'operator')['assignments'])
                call(driver, 'parcels', dict(company=company, origin='Kimberley', destination='Bloemfontein', departure='2099-02-01T09:00'), 403)
                call(admin, 'parcels/approve', dict(company=company))
                call(driver, 'parcels', dict(company=company, origin='Kimberley', destination='Bloemfontein', departure='2099-02-01T09:00'))
                call(admin, 'regions', dict(code='GP', enabled=0))
                call(driver, 'trip', dict(vehicle=vehicle, origin='Pretoria', destination='Polokwane', departure='2099-03-01T09:00', seats=1, price=1000, region='GP'), 400)
                call(admin, 'regions', dict(code='GP', enabled=1))
                paid = trip('George', 'Knysna', '2099-04-01T09:00', seats=1, price=12500)
                booking = call(rider, 'book', dict(trip=paid, seats=1))
                call(driver, 'booking-action', dict(id=booking['reference'], action='accepted'))
                intent = call(rider, 'pay', dict(booking=booking['reference']))
                call(client(), 'payments/webhook', dict(reference=intent['reference'], event='paid', amount=intent['amount'], signature='nope'), 403)
                signature = hmac.new(b'test-secret', ('%s.paid.%s' % (intent['reference'], intent['amount'])).encode(), hashlib.sha256).hexdigest()
                call(client(), 'payments/webhook', dict(reference=intent['reference'], event='paid', amount=intent['amount'], signature=signature))
                self.assertGreater(call(admin, 'reconciliation')['paid'], 0)
                payment = call(rider, 'wallet')['payments'][0]['id']
                call(rider, 'refunds', dict(payment=payment, amount=1000, reason='Plans changed'))
                refund = call(admin, 'wallet')['refunds']
                self.assertFalse(refund)
                refund_id = call(rider, 'wallet')['refunds'][0]['id']
                call(admin, 'refunds/decide', dict(id=refund_id, status='refunded'))
                self.assertGreater(call(admin, 'reconciliation')['refunded'], 0)
                call(admin, 'payouts', dict(driver=call(driver, 'me')['id'], amount=5000, note='April record'))
                call(rider, 'disputes', dict(booking=booking['reference'], reason='Pickup moved'))
                call(rider, 'subscribe', dict(plan='free'))
                statement = rider.open(base + '/api/statement', timeout=10).read()
                self.assertIn(b'payment', statement)
                guest_booking = call(guest, 'book', dict(trip=second, name='Guest', phone='0821000004', seats=1))
                recovery = call(client(), 'guest-recover', dict(phone='0821000004'))['dev_code']
                rotated = call(client(), 'guest-recover/confirm', dict(phone='0821000004', code=recovery))
                call(guest, 'guest', dict(secret=guest_booking['secret']), 404)
                self.assertEqual(call(guest, 'guest', dict(secret=rotated['secret']))['status'], 'pending')
                call(friend, 'waitlist', dict(trip=second, seats=1))
                call(friend, 'waitlist', dict(trip=second, seats=1), 409)
                tracked = trip('Upington', 'Kimberley', '2099-05-01T09:00')
                call(driver, 'trip-start', dict(id=tracked))
                call(driver, 'track', dict(trip=tracked, lat=-28.45, lng=21.26))
                share = call(driver, 'contacts', dict(trip=tracked, name='Nomsa', phone='0821000008'))
                self.assertEqual(call(client(), 'share?token=' + share['secret'])['status'], 'enroute')
                with sqlite3.connect(tmp + '/test.db') as conn:
                    conn.execute("INSERT INTO locations(trip,lat,lng,created) VALUES(?,?,?,?)", (tracked, 1, 1, '2000-01-01T00:00:00'))
                call(admin, 'retention', {})
                points = call(driver, 'track?trip=' + str(tracked))['points']
                self.assertFalse(any(point['lat'] == 1 for point in points))
                uploaded = call(driver, 'documents', dict(kind='licence', filename='card.png', content_base64=base64.b64encode(PNG).decode()))
                self.assertEqual(uploaded['ok'], True)
                document_id = call(driver, 'documents')['documents'][0]['id']
                self.assertEqual(raw(friend, 'documents/file?id=' + str(document_id))[0], 404)
                code, body = raw(admin, 'documents/file?id=' + str(document_id))
                self.assertEqual(code, 200)
                self.assertTrue(body.startswith(b'\x89PNG'))
                call(admin, 'documents/review', dict(id=document_id, status='approved'))
                call(driver, 'identity/reconfirm', dict(password='test-password-123'))
                call(driver, 'trip', dict(vehicle=vehicle, origin='Welkom', destination='Bloemfontein', departure='2099-06-01T09:00', seats=1, price=1000), 403)
                call(admin, 'identity/confirm', dict(user=call(driver, 'me')['id'], until='2099-12-31'))
                seat = trip('Mahikeng', 'Rustenburg', '2099-07-01T09:00', seats=1, price=1000)
                one = call(rider, 'book', dict(trip=seat, seats=1))
                two = call(friend, 'book', dict(trip=seat, seats=1))
                left, right = client(), client()
                call(left, 'login', dict(email='driver@example.com', password='test-password-123'))
                call(right, 'login', dict(email='driver@example.com', password='test-password-123'))
                codes = []
                def accept(person, booking_id):
                    codes.append(raw(person, 'booking-action', dict(id=booking_id, action='accepted'))[0])
                threads = [threading.Thread(target=accept, args=pair) for pair in ((left, one['reference']), (right, two['reference']))]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
                self.assertEqual(sorted(codes), [200, 409])
                done = trip('Polokwane', 'Mbombela', '2099-08-01T09:00', seats=1, price=1000)
                done_booking = call(rider, 'book', dict(trip=done, seats=1))
                call(driver, 'booking-action', dict(id=done_booking['reference'], action='accepted'))
                pin = call(rider, 'booking?id=' + str(done_booking['reference']))['boarding_code']
                call(driver, 'booking-action', dict(id=done_booking['reference'], action='boarded', pin=pin))
                with sqlite3.connect(tmp + '/test.db') as conn:
                    conn.execute("UPDATE trips SET departure='2000-01-01T08:00' WHERE id=?", (done,))
                call(driver, 'complete-trip', dict(id=done))
                call(rider, 'ratings', dict(booking=done_booking['reference'], score=5, comment='Calm trip'))
                call(rider, 'ratings', dict(booking=done_booking['reference'], score=4, comment='Again'), 409)
                started = call(admin, 'mfa/start', {})
                call(admin, 'mfa/confirm', dict(code=totp(started['secret'])))
                call(admin, 'logout', {})
                ticket = call(admin, 'login', dict(email='admin@example.com', password='test-admin-password'))
                self.assertTrue(ticket['mfa'])
                call(admin, 'login/mfa', dict(ticket=ticket['ticket'], recovery=started['recovery_codes'][0]))
                call(admin, 'logout', {})
                ticket = call(admin, 'login', dict(email='admin@example.com', password='test-admin-password'))
                call(admin, 'login/mfa', dict(ticket=ticket['ticket'], recovery=started['recovery_codes'][0]), 401)
                self.assertEqual(call(admin, 'login/mfa', dict(ticket=ticket['ticket'], recovery=started['recovery_codes'][1]))['ok'], True)
                gates = call(admin, 'compliance')
                self.assertTrue(any(gate['id'] == 'popia_approval' and gate['status'] == 'external' for gate in gates['gates']))
                call(admin, 'compliance', dict(status='approved'), 404)
                page = urllib.request.urlopen(base + '/', timeout=10).read()
                self.assertIn(b'marketplace.js', page)
                self.assertIn(b'id="lowData"', page)
                self.assertIn(b'data-lang="zu"', page)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)

if __name__ == '__main__':
    unittest.main()
