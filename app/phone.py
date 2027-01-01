"""Zeta's phone page. It only listens inside this PC; Tailscale carries it to your own devices."""
import hashlib, hmac, io, json, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8326
PAGE = Path(__file__).with_name("phone.html")
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # nothing that is easy to mix up


class Phone:
    def __init__(self, folder, get_state, send):
        self.get_state, self.send, self.server, self.fails, self.locked_until = get_state, send, None, 0, 0
        self.pass_file, self.token_file, self.on_file = (folder / n for n in ("phone_password.txt", "phone_logins.json",
                                                                              "phone_on.txt"))
        self.guard = threading.Lock()
        try:
            self.password = self.pass_file.read_text("utf-8").strip()
        except OSError:
            self.password = ""
        if len(self.password) < 8:
            self.password = "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(3))
            self.pass_file.write_text(self.password, "utf-8")
        try:
            self.tokens = set(json.loads(self.token_file.read_text("utf-8")))
        except (OSError, ValueError):
            self.tokens = set()

    @property
    def wanted(self):
        return self.on_file.exists()

    def start(self):
        if not self.server:
            phone = self

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def do_GET(self):
                    phone.get(self)

                def do_POST(self):
                    phone.post(self)

            self.server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
            self.server.daemon_threads = True
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.on_file.write_text("on")

    def stop(self):
        self.on_file.unlink(missing_ok=True)
        self.tokens = set()
        self.token_file.unlink(missing_ok=True)
        if self.server:
            server, self.server = self.server, None
            threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()

    # ---------- requests ----------
    def reply(self, r, code, body, kind="application/json", cookie=None):
        body = json.dumps(body).encode() if not isinstance(body, bytes) else body
        r.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'")):
            r.send_header(k, v)
        if cookie:
            r.send_header("Set-Cookie", cookie)
        r.end_headers()
        r.wfile.write(body)

    def good_host(self, r):  # stops other web pages from reaching in through a made-up address
        host = (r.headers.get("Host") or "").split(":")[0].lower()
        return host in ("localhost", "127.0.0.1") or host.endswith(".ts.net")

    def signed_in(self, r):
        for part in (r.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "zeta" and hashlib.sha256(value.encode()).hexdigest() in self.tokens:
                return True
        return False

    def get(self, r):
        path, _, query = r.path.partition("?")
        if not self.good_host(r):
            return self.reply(r, 403, {"error": "address"})
        if path == "/":
            return self.reply(r, 200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if path == "/icon.png":
            return self.reply(r, 200, icon(), "image/png")
        if path == "/app.webmanifest":
            return self.reply(r, 200, {"name": "Zeta", "short_name": "Zeta", "display": "standalone", "start_url": "/",
                                       "background_color": "#0a35f0", "theme_color": "#0a35f0",
                                       "icons": [{"src": "/icon.png", "sizes": "180x180", "type": "image/png"}]})
        if path == "/state":
            if not self.signed_in(r):
                return self.reply(r, 401, {"error": "sign in"})
            since = query.partition("since=")[2]
            return self.reply(r, 200, self.get_state(int(since) if since.isdigit() else 0))
        self.reply(r, 404, {"error": "not found"})

    def post(self, r):
        size = r.headers.get("Content-Length") or "0"
        if not self.good_host(r) or r.headers.get("Content-Type") != "application/json" or not size.isdigit() or int(size) > 5000:
            return self.reply(r, 400, {"error": "bad request"})
        try:
            data = json.loads(r.rfile.read(int(size)))
            text = str(data.get("text", "")).strip()[:1000]
        except (ValueError, AttributeError):
            return self.reply(r, 400, {"error": "bad request"})
        if r.path == "/login":
            with self.guard:
                if time.time() < self.locked_until:
                    return self.reply(r, 429, {"error": "Too many tries. Wait five minutes."})
                if not hmac.compare_digest(text.lower().replace(" ", "").encode(), self.password.lower().encode()):
                    self.fails += 1
                    if self.fails >= 5:
                        self.fails, self.locked_until = 0, time.time() + 300
                    return self.reply(r, 401, {"error": "That's not the phone password."})
                self.fails, token = 0, secrets.token_urlsafe(32)
                self.tokens.add(hashlib.sha256(token.encode()).hexdigest())
                self.token_file.write_text(json.dumps(sorted(self.tokens)), "utf-8")
            secure = "; Secure" if r.headers.get("X-Forwarded-Proto") == "https" else ""
            return self.reply(r, 200, {"ok": True}, cookie=f"zeta={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=7776000" + secure)
        if r.path == "/say":
            if not self.signed_in(r):
                return self.reply(r, 401, {"error": "sign in"})
            if text:
                self.send(text)
            return self.reply(r, 200, {"ok": True})
        self.reply(r, 404, {"error": "not found"})


def icon():
    """Zeta's picture, or a glowing orb if the picture is missing."""
    picture = Path(__file__).with_name("art") / "phone_icon.png"
    if picture.exists():
        return picture.read_bytes()
    import numpy as np
    from PIL import Image
    y, x = np.mgrid[0:180, 0:180].astype("float32")
    d = np.hypot(x - 90, y - 90)
    f = np.ones((180, 180, 3)) * (10, 53, 240)
    for color, a in (((224, 123, 255), np.exp(-(d / 62) ** 2)), ((255, 244, 251), 1 / (1 + np.exp((d - 30) / 5)))):
        f += (np.array(color) - f) * a[..., None]
    out = io.BytesIO()
    Image.fromarray(f.clip(0, 255).astype("uint8")).save(out, "PNG")
    return out.getvalue()
