"""The one way to the records: Assemble's provider, signed as the owner."""
import functools
import json
import os
import pathlib
import sys
import time
import uuid

NAMES = ("assemble", "stream", "url", "token_file", "key_file", "board",
         "owner")
# only backup and status use these
SETTINGS = ("home", "workspace", "backup_dir", "max_loss_hours", "keep",
            "bonjour")
# where Assemble's services keep what they make, under the station's home
KEPT = {"ASSEMBLE_STATION_KEY": "secrets/station.key",
        "ASSEMBLE_REGISTER_DIR": "registers",
        "ASSEMBLE_REPORT_DIR": "reports",
        "ASSEMBLE_OUTSIDE_DIR": "outbox"}


class Problem(Exception):
    """Something the operator has to put right."""


def config_path():
    return pathlib.Path(os.environ.get(
        "BABB_CONFIG", "~/.config/babb-app/config.json")).expanduser()


def load_config():
    path = config_path()
    try:
        config = json.loads(path.read_text()) if path.is_file() else {}
        if not isinstance(config, dict):
            raise ValueError
    except ValueError:
        raise Problem(f"{path} is not a JSON object of settings")
    if config.get("board"):  # before any override says otherwise
        config.setdefault("first_board", config["board"])
    for name in NAMES + SETTINGS:
        if os.environ.get("BABB_" + name.upper()):
            config[name] = os.environ["BABB_" + name.upper()]
    return config


def boards(station):
    """Every board this station's Writer holds. A Writer without child
    boards cannot answer, and must not be asked to open one."""
    reply = station.writer("/api/writer/boards/tree", {})
    if "boards" not in reply:
        raise Problem("this station's Stream has no child boards")
    return reply["boards"]


def use_board(station, name):
    """The one current board, for the command line and the app alike."""
    if name not in {r["board"] for r in boards(station)}:
        raise Problem(f"no board {name}")
    path = config_path()
    kept = json.loads(path.read_text())
    kept.setdefault("first_board", kept.get("board"))
    kept["board"] = name
    path.write_text(json.dumps(kept, indent=2) + "\n")


class Station:
    def __init__(self, config):
        missing = [n for n in NAMES if not config.get(n)]
        if missing:
            raise Problem(f"set {', '.join(missing)} (see app/README.md)")
        self.config = config
        self.wrote = False
        key = pathlib.Path(config["key_file"]).expanduser()
        if key.stat().st_mode & 0o077:
            raise Problem(f"{key} must be readable by you only (chmod 600)")
        self.seed = key.read_bytes()
        if config.get("home"):
            for name, part in KEPT.items():
                os.environ.setdefault(
                    name, str(pathlib.Path(config["home"]) / part))
        assemble = pathlib.Path(config["assemble"]).expanduser()
        app = pathlib.Path(config["stream"]).expanduser() / "kernel/v0.1c/app"
        sys.path[:0] = [str(assemble / "provider"), str(app)]
        import backend
        import bonjour_identity
        import provider
        import viewer_auth
        self.provider, self.claims, self.viewer = \
            provider, bonjour_identity, viewer_auth
        self.http_call = backend.http_call

    @functools.cached_property
    def writer(self):
        """The Writer, reached with the token it is running with."""
        path = pathlib.Path(self.config["token_file"]).expanduser()
        try:
            token = path.read_text().strip()
        except FileNotFoundError:
            raise Problem("the station is not running (babb-app up)")
        return self.http_call(self.config["url"], token)

    def backend(self, path, body):
        """The station stands as Bonjour: every act it submits carries the
        operator's signed claim, which the Writer checks. A device's own
        signature stays inside the act."""
        if path == "/api/writer/receipt":
            # Assemble would compare the earlier receipt with an unsigned
            # envelope and see a conflict. A claim differs each time it is
            # made, so leave retries to the Writer, which compares the act.
            return {"receipt": None}
        if path == "/api/writer/submit":
            body = {**body, "envelope": self._claimed(body["envelope"])}
        return self.writer(path, body)

    def _claimed(self, env):
        owner, now = self.config["owner"], int(time.time())
        return {**env, "identity": self.claims.make_claim(
            env, operator=owner, agent=None,
            operator_stance=env["operator_stance"],
            scope_pin=env["scope_pin"], session_id="babb-app",
            issued_at=now - 5, expires_at=now + 300, os_uid=None,
            secret_seed=self.seed)}

    def _viewer_envelope(self):
        board, owner = self.config["board"], self.config["owner"]
        env = self.viewer.make_viewer_envelope(
            board, owner, "export-assemble", {"board": board})
        return self._claimed(env)

    def _send(self, route, body, /):
        body.update(board=self.config["board"],
                    viewer_envelope=self._viewer_envelope())
        result = self.provider.handle(
            {"path": f"/api/{route}", "body": body}, backend=self.backend)
        if result.get("status") == "unknown" \
                and "backend" in str(result.get("reason")):
            result["reason"] += " (is the station running? babb-app up)"
        return result

    def _add_through_bonjour(self, body):
        """With Bonjour here, everything made gets its id and number there."""
        from babb_app import bonjour
        from records.service import KINDS
        if body.get("kind") not in KINDS:
            return {"status": "refused", "reason": f"kinds are {list(KINDS)}"}
        self.writer  # do not make what cannot be sent
        return bonjour.add(self.config, body["kind"],
                           str(body.get("name") or "").strip(),
                           body["request_key"])

    def read(self, route, /, **body):
        result = self._send(route, body)
        if result.get("status") != "read":
            raise Problem(f"{route}: {result.get('reason', result)}")
        return result

    def act(self, route, /, **body):
        """Write once. Pass the same request_key to repeat safely."""
        self.wrote = True
        body.setdefault("request_key", "u" + uuid.uuid4().hex[:20])
        if route == "records/create" and self.config.get("bonjour") \
                and self.config.get("home") and "origin" not in body \
                and self.config.get("first_board") \
                in (None, self.config["board"]):
            return self._add_through_bonjour(body)
        body.update(principal=self.config["owner"], declare_kinds=True)
        return self._send(route, body)
