#!/usr/bin/env python3
"""Copy babb-app and the code it calls, at named commits, under a prefix.

Settings and keys stay in ~/.config/babb-app and are not touched. Nothing is
scheduled. Earlier installs are kept until you remove them.
"""
import argparse
import io
import json
import os
import pathlib
import subprocess
import sys
import tarfile

HERE = pathlib.Path(__file__).resolve().parent
PARTS = {  # name -> folders wanted from its checkout
    "babb-app": ["app/babb_app"],
    "assemble": ["."],
    # the Writer: its app and tools, the later seed it imports, and the
    # reference kernel it judges with
    "stream": ["kernel", "design/gen-spec-2-reference-pack"],
    "bonjour": ["src"],  # only when asked for
}
# the installed copy uses its own code unless told otherwise
COMMAND = """#!/bin/sh
home="{home}"
: "${{BABB_ASSEMBLE:=$home/assemble}}" "${{BABB_STREAM:=$home/stream}}"
export BABB_ASSEMBLE BABB_STREAM
[ ! -d "$home/bonjour" ] || {{ : "${{BABB_BONJOUR:=$home/bonjour}}"; export BABB_BONJOUR; }}
# -I: neither the current folder nor PYTHON* settings can supply code
exec {python} -I -B "$home/launch.py" "$@"
"""
LAUNCH = """import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "babb-app/app"))
from babb_app.cli import main
sys.exit(main())
"""


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True).stdout


def main(argv=None):
    top = argparse.ArgumentParser(description=__doc__)
    top.add_argument("--prefix", default="~/.local")
    top.add_argument("--assemble", required=True)
    top.add_argument("--stream", required=True)
    top.add_argument("--bonjour")
    for name in ("babb-app", "assemble", "stream", "bonjour"):
        top.add_argument(f"--{name}-rev", default="HEAD")
    args = top.parse_args(argv)
    prefix = pathlib.Path(args.prefix).expanduser().resolve()
    repos = {"babb-app": HERE.parent, "assemble": args.assemble,
             "stream": args.stream}
    if args.bonjour:
        repos["bonjour"] = args.bonjour
    revisions = {
        name: git(repo, "rev-parse", "--verify",
                  getattr(args, name.replace("-", "_") + "_rev")
                  + "^{commit}").decode().strip()
        for name, repo in repos.items()}
    base = prefix / "opt/babb-app"
    home = base / "-".join(revisions[n][:8] for n in sorted(revisions))
    for name, repo in repos.items():
        data = git(repo, "archive", revisions[name], "--", *PARTS[name])
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            tar.extractall(home / name, filter="data") \
                if hasattr(tarfile, "data_filter") \
                else tar.extractall(home / name)
    (home / "launch.py").write_text(LAUNCH)
    (home / "provenance.json").write_text(json.dumps(
        {"revisions": revisions}, indent=2) + "\n")
    link = base / "current"
    new = base / ".current"
    new.unlink(missing_ok=True)
    new.symlink_to(home.name)
    os.replace(new, link)
    command = prefix / "bin/babb-app"
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(COMMAND.format(home=link, python=sys.executable))
    command.chmod(0o755)
    print(f"installed {home}\ncommand   {command}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
