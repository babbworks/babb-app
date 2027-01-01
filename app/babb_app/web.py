"""A page on this computer only. Every button is one call to a service."""
import datetime
import hmac
import json
import os
import pathlib
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from babb_app import views
from babb_app.station import Problem

PAGE = pathlib.Path(__file__).parent / "ui" / "index.html"
MAX_BODY = 65536
# what the page may ask for, and with which fields; nothing else is passed on
ACTS = {
    "records/create": {"kind", "name"},
    "records/include": {"profile", "thing"},
    "records/exclude": {"profile", "thing"},
    "jobs/assign": {"instruction", "assignee", "customer", "place", "due",
                    "ack_required"},
    "jobs/accept": {"report"},
    "jobs/choose": {"report", "over"},
    "jobs/refuse_report": {"report", "reason"},
    "review/accept": {"return_digest", "reason"},
    "review/refuse": {"return_digest", "reason"},
    "sync/send": {"device", "start", "end"},
    "records/period": {"days", "anchor", "thing"},
    "records/screen": {"width", "height", "fields", "thing"},
    "money/currency": {"code"},
    "money/enter": {"phrase", "amount", "date", "note", "party",
                    "first_account", "second_account"},
    "money/reverse": {"entry", "reason"},
    "jobs/report": {"kind", "text", "start", "end", "job", "customer"},
    "genero/include": {"thing", "inside", "detail", "max_items", "max_bytes"},
    "genero/exclude": {"thing"},
    "genero/rules": {"rules"},
    "genero/route": {"kind", "item", "to", "detail", "public", "text"},
    "genero/run": set(),
    "genero/deliver": {"to", "by_hand"},
    "genero/ack": {"which", "state", "on_behalf", "reason"},
    "genero/withdraw": {"which", "reason"},
}
READS = {
    "/api/inventory": lambda station: {"items": views.things(station)},
    "/api/jobs": lambda station: {"items": views.jobs(station)},
    "/api/incoming": views.incoming,
    "/api/clashes": lambda station: {"items": views.clashes(station)},
    "/api/participants": lambda station: {
        "items": views.participants(station)},
    "/api/routing": views.routing,
    "/api/money": lambda station: {
        **station.read("money/journal"), "phrases": views.phrases()},
    "/api/hours": lambda station: station.read(
        "jobs/hours", on=datetime.date.today().isoformat()),
}


def preview(station, query):
    """Only these names, once each; sizes as whole numbers."""
    pairs = urllib.parse.parse_qsl(query)
    asked = dict(pairs)
    if len(asked) != len(pairs) or \
            set(asked) - {"device", "start", "end", "width", "height"}:
        raise Problem("not a preview")
    for name in ("width", "height"):
        if name in asked:
            if not asked[name].isdigit():
                raise Problem("sizes are whole numbers")
            asked[name] = int(asked[name])
    return station.read("sync/preview", **asked)


def make_server(station, port, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else \
                json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            """Right host name (not a rebound one) and the run's token."""
            port_ = self.server.server_port
            if self.headers.get("Host") not in (
                    f"127.0.0.1:{port_}", f"localhost:{port_}"):
                self.reply(403, {"error": "wrong host"})
                return False
            sent = self.headers.get("X-Babb-Token", "")
            if not hmac.compare_digest(sent.encode(), token.encode()):
                self.reply(401, {"error": "token needed"})
                return False
            return True

        def answer(self, call):
            try:
                self.reply(200, call())
            except Problem as exc:
                self.reply(400, {"error": str(exc)})
            except Exception as exc:  # no traceback reaches the page
                self.reply(502, {"error": type(exc).__name__})

        def do_GET(self):
            if self.path == "/":
                self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/favicon.ico":
                self.reply(204, b"", "image/x-icon")
            elif self.allowed():
                path, _, query = self.path.partition("?")
                if path == "/api/preview":
                    self.answer(lambda: preview(station, query))
                elif self.path in READS:
                    self.answer(lambda: READS[self.path](station))
                else:
                    self.reply(404, {"error": "no such page"})

        def do_POST(self):
            if not self.allowed():
                return
            if self.headers.get("Content-Type") != "application/json":
                return self.reply(415, {"error": "send JSON"})
            try:
                size = int(self.headers.get("Content-Length", ""))
                if not 0 < size <= MAX_BODY:
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                route = body.pop("route")
                key = body.pop("request_key", None)
                if self.path != "/api/act" or set(body) - ACTS[route]:
                    raise ValueError
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.reply(400, {"error": "not an operation here"})
            # "route" names the operation here; Genero's own is "which"
            if "which" in body:
                body["route"] = body.pop("which")
            if key is not None:
                body["request_key"] = str(key)
            self.answer(lambda: station.act(route, **body))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def address_file(config):
    """Where the page's address is kept while it is served."""
    return pathlib.Path(config["home"]) / "secrets/page.url" \
        if config.get("home") else None


def run(station, port):
    token = secrets.token_urlsafe(24)
    server = make_server(station, port, token)
    url = f"http://127.0.0.1:{server.server_port}/#{token}"
    kept = address_file(getattr(station, "config", {}))
    if kept:
        with open(os.open(kept, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
                  "w") as out:
            out.write(url + "\n")
    # a service's output goes to the system log: keep the key out of it
    print("page address: run babb-app url"
          if os.environ.get("BABB_QUIET_URL") else url, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if kept:
            kept.unlink(missing_ok=True)
        server.server_close()
