"""Bonjour, run under the station: one operator, one key, one register of ids.

Bonjour's own code is run as it is. Its state lives in the station's folder and
it signs with the station's key, because Stream trusts one key per operator."""
import json
import os
import pathlib
import subprocess
import sys

from babb_app.station import Problem

RUN = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
       "from bonjour.cli import main; sys.exit(main(sys.argv[1:]))")


def private(path, data):
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
              "wb") as out:
        out.write(data)


def folder(config):
    if not config.get("bonjour") or not config.get("home"):
        raise Problem("this station has no Bonjour; init it with --bonjour")
    return pathlib.Path(config["home"]) / "bonjour"


def _run(config, args):
    source = pathlib.Path(config["bonjour"]).expanduser() / "src"
    env = dict(os.environ)
    token = pathlib.Path(config["token_file"]).expanduser()
    if token.is_file():  # only while the station is up
        env["BONJOUR_PROVIDER_TOKEN"] = token.read_text().strip()
    return subprocess.run(
        [sys.executable, "-I", "-B", "-c", RUN, str(source),
         "--state", str(folder(config)), *args],
        env=env, capture_output=True, text=True, timeout=120)


def home_board(config):
    """The one board Bonjour sends to. Its pin is never moved: Bonjour counts
    what is sent per board, so another board would be sent everything."""
    return config.get("first_board") or config["board"]


def setup(config):
    """Once: Bonjour's state, with the station's key, board and operator."""
    state = folder(config)
    if (state / "ready").is_file():
        return
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(state / "operator.key",
            pathlib.Path(config["key_file"]).expanduser().read_bytes())
    for args in (["init", "--operator", config["owner"],
                  "--provider-url", config["url"]],
                 ["scope", "pin", home_board(config), "registry"]):
        done = _run(config, args)
        if done.returncode:
            raise Problem(f"Bonjour: {done.stderr or done.stdout}")
    private(state / "ready", b"")


def run(config, args):
    setup(config)
    if "scope" in args[:-1] and args[args.index("scope") + 1] != "show":
        raise Problem("Bonjour stays on the station's first board")
    if "send" in args:  # whatever the pin says now, put it back first
        pinned = _run(config, ["scope", "pin", home_board(config),
                               "registry"])
        if pinned.returncode:
            raise Problem(f"Bonjour: {pinned.stderr or pinned.stdout}")
    return _run(config, args)


def answer(config, args):
    done = run(config, args)
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Problem("Bonjour: "
                      + (done.stderr or done.stdout).strip()[-300:])


def add(config, kind, name, request_key):
    """Make a thing in Bonjour's register and send it to the board. The same
    request key never makes a second one."""
    setup(config)
    kept = folder(config) / "added.json"
    made = json.loads(kept.read_text()) if kept.is_file() else {}
    if request_key not in made:
        words = ["--", name] if name else []
        born = answer(config, ["new", kind, *words])
        if not born.get("id"):
            raise Problem(f"Bonjour: {born}")
        made[request_key] = {"id": born["id"], "number": born["number"]}
        private(kept, json.dumps(made).encode())
    thing = made[request_key]
    sent = answer(config, ["send"])
    result = {"status": "accepted", "thing": thing["id"],
              "number": thing["number"]}
    if sent.get("waiting"):
        result.update(status="partial", reason="made, not yet on the board: "
                      + "; ".join(map(str, sent.get("problems") or [])))
    return result
