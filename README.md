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

## Implemented
Account registration/login/logout; password hashing (scrypt), hashed session tokens, expiry and HttpOnly cookies; public trip search and request board; personal account with commuter and driver capabilities; vehicle registration and manual approval/suspension with expiry; server-side permission and capacity checks; guest request/booking status via random secret; booking lifecycle; trip completion; manual external payment recording; trip expense ledger and all-time financial summaries. Amounts stored in integer cents. No fabricated listings or verification results.

## Tests
`python test_smoke.py` runs an isolated database and server; covers registration, admin restrictions, unapproved listing denial, vehicle approval, public listing, guest booking, capacity enforcement, payment recording, boarding, expense, completion and guest lift request. `node --check public/app.js` checks JavaScript syntax.

## Not production-ready
No real identity, licence, ownership, insurance or biometric checks; admin approval is manual and offline. No SMS OTP, email verification, password reset, document upload, banking/payment gateway, refunds, live GPS, SOS, boarding PIN/QR, messaging, external notifications, automated route matching, commercial fleet management, recurring trips, guest cancellation, guest history linking, or downloadable statements. Public driver request board is visible to signed-in providers, but responding to a request directly is not implemented; providers publish a matching trip. Financial totals are manually recorded amounts, not audited financial statements. No payment is actually transferred. The application requires production authentication hardening, rate limits, duplicate prevention, financial reconciliation/refund workflow, privacy controls, accessibility and browser testing, deployment infrastructure, backup/restore testing, and applicable transport and POPIA review before a public launch. Do not enter real identity information or deploy publicly as-is.
