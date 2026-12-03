"""WSGI bridge for existing request handlers. Gunicorn owns sockets and HTTP parsing."""
import io
import os
from email.message import Message
from http import HTTPStatus
from server import Handler, init

if os.getenv("APP_ENV") == "production":
    if len(os.getenv("BOARDING_SECRET","")) < 32 or not os.getenv("ADMIN_TOTP_SECRET"):
        raise RuntimeError("Production requires BOARDING_SECRET and ADMIN_TOTP_SECRET")
    if os.getenv("SECURE_COOKIE") != "1":
        raise RuntimeError("Production requires SECURE_COOKIE=1")
    if not os.getenv("DATABASE_URL") and not os.getenv("DB_PATH"):
        raise RuntimeError("Production requires DATABASE_URL or persistent DB_PATH")
    if os.getenv("TRUST_PROXY") == "1":
        raise RuntimeError("Forwarded client addresses are not trusted by this adapter")

class Request(Handler):
    def __init__(self, environ):
        self.command = environ["REQUEST_METHOD"]
        self.path = environ.get("PATH_INFO", "/")
        if environ.get("QUERY_STRING"):
            self.path += "?" + environ["QUERY_STRING"]
        self.headers = Message()
        for key, value in environ.items():
            if key.startswith("HTTP_"):
                self.headers[key[5:].replace("_", "-")] = value
        for key in ("CONTENT_TYPE", "CONTENT_LENGTH"):
            if environ.get(key):
                self.headers[key.replace("_", "-")] = environ[key]
        self.rfile = environ["wsgi.input"]
        self.wfile = io.BytesIO()
        self.client_address = (environ.get("REMOTE_ADDR", ""), 0)
        self.response_headers = []
        self.status = 500
    def send_response(self, code, message=None):
        self.status = code
    def send_header(self, name, value):
        self.response_headers.append((name, str(value)))
    def end_headers(self):
        pass

def application(environ, start_response):
    req = Request(environ)
    if req.command in ("GET", "POST"):
        req.handle_request()
    else:
        req.reply({"error": "Method not allowed"}, 405)
    start_response(f"{req.status} {HTTPStatus(req.status).phrase}", req.response_headers)
    return [req.wfile.getvalue()]

init()
