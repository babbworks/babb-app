"""The Stream app, served by the station. The browser holds a key for this run
only; the station holds the Writer's token and the owner's signing key, passes
the app's calls on, and proves who is asking."""
import copy
import hmac
import json
import os
import pathlib
import secrets
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from babb_app.station import Problem, boards, load_config, use_board

MAX_BODY = 1 << 20
CAS = "/api/writer/cas/read"
# reads the Writer lets an owner make of private entries, when proven
PROVEN = {"/api/writer/act", "/api/writer/board-nature", "/api/writer/refusals",
          "/api/writer/rows", "/api/questions/read", "/api/questions/list",
          "/api/logger/read", "/api/logger/list"}
# Assemble operations that only look, where the catalog does not say
LOOKS = {"list", "read", "item", "awaiting", "export", "preview", "status",
         "verify", "describe"}
# the page may not say who it is: the station does
OURS = ("principal", "identity", "viewer_envelope")
# the page's address carries the key once; it is kept for this tab and then
# taken out of the address bar, where the page keeps its own place
KEYED = ("<script>(()=>{const h=location.hash.slice(1),m=h.match(/^key=([\\w-]+)$/);"
         "if(m){sessionStorage.setItem('babb.key',m[1]);history.replaceState(null,'',location.pathname)}"
         "window.STATION_KEY=sessionStorage.getItem('babb.key')||'';"
         # a new address opened in this tab changes only the part after #
         "addEventListener('hashchange',()=>{if(location.hash.startsWith('#key='))location.reload()})})()</script>")


def app_dir(station):
    return pathlib.Path(station.config["stream"]).expanduser() / "kernel/v0.1c/app"


def screens(station):
    """The station's screens by the address each is served at."""
    return {f"/screens/{p.name}": p
            for p in sorted((app_dir(station) / "screens").glob("*.js"))}


def page(station):
    html = (app_dir(station) / "index.html").read_text(encoding="utf-8")
    html = html.replace("'__STREAM_TOKEN__'", "window.STATION_KEY")
    # the app's stand-in names give way to this station's own
    html = html.replace("'morgen'", "window.STATION_OWNER") \
        .replace("let serviceBoard='babb-work'",
                 "let serviceBoard=window.STATION_BOARD")
    # read afresh: the command line may have switched since we started
    current = load_config().get("board") or station.config["board"]
    here = (f"window.STATION_BOARD={script_text(current)};"
            f"window.STATION_OWNER={script_text(station.config['owner'])};")
    head = KEYED + f"<script>{here}</script>"
    tail = "".join(f'<script src="{path}"></script>'
                   for path in screens(station))
    return html.replace("<head>", "<head>" + head, 1) \
        .replace("</body>", tail + "</body>", 1).encode()


def script_text(value):
    return json.dumps(str(value)).replace("<", "\\u003c")


def writer_call(station, path, body):
    """(status, bytes) from the Writer, with its token."""
    token = pathlib.Path(station.config["token_file"]).expanduser()
    request = urllib.request.Request(
        station.config["url"] + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"X-Stream-Token": token.read_text().strip(),
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=90) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def on(station, board):
    """The same station, looking at another of the owner's boards."""
    there = copy.copy(station)
    there.config = {**station.config, "board": board}
    return there


def assemble(station, path, body):
    """One Assemble operation for the page, signed and proven here."""
    route = str(path).removeprefix("/api/")
    body = {k: v for k, v in body.items() if k not in OURS}
    there = on(station, body.get("board") or station.config["board"])
    catalog = there.provider.handle({"path": "/api/catalog/list", "body": {}},
                                    backend=there.backend)
    known = {item["operation"]: item for item in catalog["items"]}
    if route not in known:
        return {"status": "refused", "reason": f"no operation {route}"}
    writes = known[route]["writes"]
    if writes is None:  # not declared: assume it writes unless it only looks
        writes = route.rpartition("/")[2] not in LOOKS
    body.pop("board", None)
    if body.pop("plan", None):  # a look at what writing would do
        return there._send(route, {**body, "plan": True,
                                   "principal": there.config["owner"]})
    return there.act(route, **body) if writes else there._send(route, body)


def proof(station, path, body):
    """The owner's signed claim for exactly this read."""
    board = body.get("board") or station.config["board"]
    there = on(station, board)
    name, target = ("cas-read", {"digest": body.get("digest")}) \
        if path == CAS else ("board-read", {"board": board})
    return there._claimed(there.viewer.make_viewer_envelope(
        board, there.config["owner"], name, target))


def make_server(station, port, key):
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
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
                "base-uri 'none'")
            self.end_headers()
            self.wfile.write(data)

        def ours(self):
            """This machine by name, and not a page from somewhere else."""
            hosts = {f"{name}:{self.server.server_port}"
                     for name in ("127.0.0.1", "localhost")}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in hosts and (
                    not origin or origin in {f"http://{h}" for h in hosts}):
                return True
            self.reply(403, {"error": "forbidden"})
            return False

        def keyed(self):
            sent = self.headers.get("X-Stream-Token", "")
            if hmac.compare_digest(sent.encode(), key.encode()):
                return True
            self.reply(401, {"error": "open the address babb-app printed"})
            return False

        def do_GET(self):
            if not self.ours():
                return
            if self.path.partition("?")[0] == "/":
                return self.reply(200, page(station),
                                  "text/html; charset=utf-8")
            script = screens(station).get(self.path)
            if script:
                return self.reply(200, script.read_bytes(),
                                  "text/javascript; charset=utf-8")
            if not self.path.startswith("/api/"):
                return self.reply(404, {"error": "no such page"})
            if self.keyed():
                self.pass_on(None)

        def do_POST(self):
            if not (self.ours() and self.keyed()):
                return
            if self.headers.get("Content-Type") != "application/json":
                return self.reply(415, {"error": "send JSON"})
            try:
                size = int(self.headers.get("Content-Length", ""))
                if not 0 < size <= MAX_BODY or not self.path.startswith("/api/"):
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self.reply(400, {"error": "not an operation here"})
            self.pass_on(body)

        def pass_on(self, body):
            try:
                if self.path == "/api/assemble/status":
                    return self.reply(200, {"configured": True,
                                            "station": True})
                if self.path == "/api/station/board":
                    name = str(body.get("board") or "")
                    use_board(station, name)
                    station.config["board"] = name
                    return self.reply(200, {"board": name})
                if self.path == "/api/writer/boards/awaiting":
                    body = {"claims": {
                        r["board"]: proof(station, self.path,
                                          {"board": r["board"]})
                        for r in boards(station)}}
                if self.path == "/api/assemble/call":
                    asked = body.get("body")
                    if not isinstance(asked, dict):
                        return self.reply(400, {"error": "not an operation"})
                    return self.reply(200, assemble(station, body.get("path"),
                                                    asked))
                if self.path in PROVEN or self.path == CAS:
                    body = {**body, "viewer_envelope":
                            proof(station, self.path, body)}
                self.reply(*writer_call(station, self.path, body))
            except Problem as exc:
                self.reply(400, {"error": str(exc)})
            except Exception as exc:  # no traceback reaches the page
                self.reply(502, {"error": type(exc).__name__})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def run(station, port):
    key = secrets.token_urlsafe(24)
    server = make_server(station, port, key)
    url = f"http://127.0.0.1:{server.server_port}/#key={key}"
    kept = pathlib.Path(station.config["home"]) / "secrets/app.url"
    with open(os.open(kept, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
              "w") as out:
        out.write(url + "\n")
    print("app address: in " + str(kept) if os.environ.get("BABB_QUIET_URL")
          else url, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        kept.unlink(missing_ok=True)
        server.server_close()
