"""Make a station from nothing, and run it: Stream's Writer, the Assemble
services (in this process) and the local page."""
import contextlib
import json
import os
import pathlib
import re
import secrets
import select
import signal
import socket
import subprocess
import sys

from babb_app import shell, web
from babb_app.station import Problem, Station, config_path

NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,47}")


def write_private(path, data):
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
              "wb") as out:
        out.write(data)


def init(home, board, owner, port, assemble=None, stream=None,
         backup_dir=None, bonjour=None):
    """Folders, keys and settings for a new station. Never overwrites."""
    for name, value in (("board", board), ("owner", owner)):
        if not NAME.fullmatch(value):
            raise Problem(f"{name}: small letters, digits, . _ - only")
    home = pathlib.Path(home).expanduser().resolve()
    settings, keys = config_path(), home / "secrets"
    for path in (settings, keys):
        if path.exists():
            raise Problem(f"{path} already exists; nothing was changed")
    found = {"assemble": assemble or os.environ.get("BABB_ASSEMBLE"),
             "stream": stream or os.environ.get("BABB_STREAM")}
    for name, value in found.items():
        if not value or not pathlib.Path(value).expanduser().is_dir():
            raise Problem(f"say where {name} is, with --{name}")
    for path in (home, keys, home / "records", home / "registers",
                 home / "reports"):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.chmod(0o700)
    if bonjour and not (pathlib.Path(bonjour).expanduser()
                        / "src/bonjour").is_dir():
        raise Problem(f"no Bonjour at {bonjour}")
    write_private(keys / "owner.key", os.urandom(32))
    config = {
        "board": board, "owner": owner, "url": f"http://127.0.0.1:{port}",
        "home": str(home), "workspace": str(home / "records"),
        "key_file": str(keys / "owner.key"),
        "token_file": str(keys / "writer.token"),
        "backup_dir": str(pathlib.Path(
            backup_dir or f"~/backups/babb/{board}").expanduser()),
        "max_loss_hours": 24}
    # an installed command names its own code; only keep what was asked for
    for name, value in (("assemble", assemble), ("stream", stream),
                        ("bonjour", bonjour)):
        if value:
            config[name] = str(pathlib.Path(value).expanduser().resolve())
    settings.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_private(settings, (json.dumps(config, indent=2) + "\n").encode())
    return settings


def write_service(program, folder, web_port):
    """A login service for the station; switching it on is the operator's."""
    target = pathlib.Path(folder).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    lines = ["[Unit]", "Description=babb station", "", "[Service]",
             "Environment=BABB_QUIET_URL=1"]
    if os.environ.get("BABB_CONFIG"):
        lines.append(f'Environment="BABB_CONFIG={config_path()}"')
    lines += [f"ExecStart={program} up --web-port {web_port}",
              "Restart=on-failure", "RestartSec=10", "", "[Install]",
              "WantedBy=default.target", ""]
    unit = target / "babb-station.service"
    unit.write_text("\n".join(lines))
    return unit


def port_of(config):
    found = re.fullmatch(r"http://127\.0\.0\.1:(\d+)", config["url"])
    if not found:
        raise Problem("up runs a Writer on this computer: url must be "
                      "http://127.0.0.1:<port>")
    return int(found[1])


def check_free(port):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            raise Problem(f"port {port} is in use: is the station already "
                          "running?")


@contextlib.contextmanager
def writer(station):
    """Stream's Writer as a child process, stopped when we stop. Its token is
    new for this run, and written down only once the port is the child's."""
    config, port = station.config, port_of(station.config)
    check_free(port)
    app_dir = pathlib.Path(config["stream"]).expanduser() / "kernel/v0.1c/app"
    home = pathlib.Path(config["home"])
    token = secrets.token_hex(24)
    env = {**os.environ, "STREAM_READER_TOKEN": token,
           "STREAM_BONJOUR_TRUSTED_KEYS":
               f"{config['owner']}={station.claims.public_key_hex(station.seed)}"}
    ready, said = os.pipe()
    with open(home / "writer.log", "ab") as log:
        process = subprocess.Popen(
            [sys.executable, "-I", "-B",
             str(pathlib.Path(__file__).with_name("writer_host.py")),
             str(app_dir), config["workspace"], str(port), str(said)],
            env=env, stdout=log, stderr=log, pass_fds=(said,))
    os.close(said)
    token_file = pathlib.Path(config["token_file"]).expanduser()
    written = False
    try:
        with open(ready, "rb", buffering=0) as pipe:
            wait_for(pipe, home / "writer.log")
        token_file.unlink(missing_ok=True)
        write_private(token_file, token.encode())
        written = True
        yield process
    finally:
        if written:
            token_file.unlink(missing_ok=True)
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def wait_for(pipe, log):
    """Only our child holds the other end: nothing else can say it is ready,
    and its end closes if it dies."""
    if not select.select([pipe], [], [], 30)[0] or pipe.read(5) != b"ready":
        raise Problem(f"the Writer did not start; see {log}")


def open_board(station):
    """The board is made once, the first time the station runs."""
    records = pathlib.Path(station.config["workspace"]) / ".writer"
    if (records / station.config["board"] / "log.jsonl").is_file():
        return
    made = station.writer("/api/writer/provision", {
        "board": station.config["board"], "owner": station.config["owner"]})
    if made.get("status") != "accepted":
        raise Problem(f"the board was not made: {made}")


def up(config, web_port, app=False):
    if not config.get("home"):
        raise Problem("no station here; make one with: babb-app init")
    station = Station(config)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        with writer(station):
            open_board(station)
            (shell if app else web).run(station, web_port)
    except KeyboardInterrupt:
        pass
