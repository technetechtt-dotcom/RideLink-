# Staging deployment
The WSGI adapter allows Gunicorn to replace the development socket server without rewriting the API. This is an intermediate architecture, still SQLite, not a PostgreSQL migration or public launch approval.
Set DOMAIN, ADMIN_EMAIL, ADMIN_PASSWORD in the environment (keep secrets outside Git). Point DNS at the host. Run docker compose up --build -d. Caddy terminates TLS; the app port is not published. Use a single Gunicorn worker until distributed rate limiting is implemented. Proxy client IPs are not trusted, so IP limits are shared behind the proxy; resolve this before public launch.
Backup: python scripts/backup.py /path/to/ridelink.db /secure/path/backup.db. Store encrypted copies off-host. Restore only with all writers stopped, preserve the original database and its WAL files, and verify restored data in a separate staging instance first.
Do not expose this staging deployment to real users until production gates are cleared.
