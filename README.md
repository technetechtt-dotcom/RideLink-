# RideLink SA
A runnable local-development MVP for a South African intercity ride-sharing marketplace. Python 3.11+ standard library, SQLite, responsive HTML/CSS/JS, PWA manifest and service worker. No package installation required.

## Run locally
Open the project folder in Cursor or VS Code. On Windows PowerShell:
```powershell
$env:ADMIN_EMAIL='admin@example.com'
$env:ADMIN_PASSWORD='replace-with-a-long-unique-password'
python server.py
```
On Linux/macOS:
```sh
ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD='replace-with-a-long-unique-password' python3 server.py
```
Visit http://localhost:8000. The admin is created on first startup if both values are set; changing the environment variable does not reset an existing admin password. SQLite creates ridelink.db automatically. PORT and DB_PATH are configurable. For a hosted HTTPS deployment set SECURE_COOKIE=1. This development HTTP server is not suitable as a production internet server.

## Try the workflow
1. Register a personal account and add a vehicle from Dashboard.
2. In a separate browser profile sign in as the administrator. Independently review documents offline, then approve the vehicle with an expiry date. Do not approve a real provider without completing checks.
3. In the driver account choose Offer a ride and publish a future trip. Prices are ZAR per seat; zero means free.
4. Use a separate private browser as a guest or register a commuter. Search, request a seat or publish a lift request. Save the private access code for guest status lookup.
5. Driver accepts requests, records payments received externally, marks boarding and completes the trip. Passenger and driver dashboard records update. Add fuel/toll expenses to view net recorded earnings.
6. Install from a supported browser on localhost or HTTPS. The shell is cached; API operations require internet connectivity. No sensitive records are cached by the service worker.

## Pages
Find a ride, trip detail, request a lift, offer a ride, track a guest booking, sign in, register, dashboard, booking, account, inbox, verification admin, how it works, safety, help, contact, terms, and privacy. Unknown addresses inside the app shell show a not-found page. Paths such as `/safety` load the app so a refresh still works.

## Implemented
Account registration, login, logout, profile updates, password change, and account deletion; password hashing (scrypt), hashed session tokens, expiry and HttpOnly cookies; suspension of non-admin accounts; public trip search and trip pages; lift requests that a driver can answer by publishing a matching trip; vehicle registration and manual approval, rejection, or suspension; booking lifecycle, guest tracking, guest and passenger cancellation, and trip cancellation; messages between a passenger and a driver; in-app notifications; support messages for the operator; manual external payment recording; expense ledger and recorded earnings. Amounts are stored in integer cents. Duplicate active bookings and duplicate open trips are rejected. Login, registration, messages, and support are rate limited. No fabricated listings or verification results.

Also implemented in the product, without pretending an outside authority has signed them off: email and phone codes, password reset, guest booking recovery, encrypted identity-document storage, administrator TOTP with one-time recovery codes, driver identity reconfirmation, journey start and completion rules, driver-reported live positions, trusted-contact share links, data retention, company and fleet tools, schedules, return trips, waiting lists, ratings, pickup and drop-off review, a local discovery map and demand bars, notification polling, signed payment webhooks, refund and payout records, statements, disputes, subscriptions, multi-leg journeys, referrals, region controls, and separately approved parcel requests. PostgreSQL uses a small connection pool and locks the affected trip instead of every request. Health, metrics, and an optional alert webhook cover monitoring.

## Tests
`python test_smoke.py` runs an isolated database and server, checks that every in-app link has a page, and covers the booking lifecycle plus account, messaging, request matching, cancellation, support, and suspension. `python test_platform.py` covers verification, recovery, documents, administrator MFA, concurrent seat acceptance, payments, and the marketplace tools. `node --check public/app.js` and `node --check public/marketplace.js` check JavaScript syntax.

## Before a public launch
Put the process behind HTTPS and set `SECURE_COOKIE=1`. Set a long `ADMIN_PASSWORD` before the first start and back up the database. Set `DOCUMENT_KEY` before storing identity documents. Set `SMTP_HOST` or `SMS_WEBHOOK` before relying on codes, and `PAYMENT_WEBHOOK_SECRET` before accepting provider events. `ALERT_WEBHOOK` receives short operational alerts. `PG_POOL_SIZE` defaults to 8 for PostgreSQL.

Approval is still a manual record. Encrypted documents are stored for a person to review; the app does not decide whether a document is genuine. Email and SMS are sent only when those channels are configured. A development server can show a one-time code so the flow can be tested. Card numbers are never collected. Live positions are coordinates a driver submits. Refunds and payouts are operator records, not bank transfers.

An independent security assessment, the transport decision for each operator, and the POPIA review are not completed by installing this software. The administrator page lists those three as external and there is no control that marks them approved. Do not enter real identity numbers until the operator's own review says to.
