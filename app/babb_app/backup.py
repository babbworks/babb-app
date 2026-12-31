"""Copies of the Writer's records, and whether the newest is recent enough.

Keys and tokens are never copied: keep those yourself.
"""
import calendar
import json
import os
import pathlib
import re
import shutil
import time

from babb_app.station import Problem

NAME = re.compile(r"babb-\d{8}T\d{6}Z")
STAMP = "babb-%Y%m%dT%H%M%SZ"


def folder(config, name):
    if not config.get(name):
        raise Problem(f"set {name} (see app/README.md)")
    return pathlib.Path(config[name]).expanduser()


def made(config):
    """Finished copies, oldest first."""
    try:
        found = folder(config, "backup_dir").iterdir()
        return sorted(p for p in found if NAME.fullmatch(p.name))
    except FileNotFoundError:
        return []


def newest(config):
    return (made(config) or [None])[-1]


def whole_lines(source):
    """A log's complete records. A half line at the end is a write still in
    progress; anything else that does not parse is damage."""
    data = source.read_bytes()
    data = data[:data.rfind(b"\n") + 1]
    for number, line in enumerate(data.split(b"\n")[:-1], 1):
        try:
            json.loads(line)
        except ValueError:
            raise Problem(f"{source} line {number} is damaged; not copied")
    return data


def private_folder(path, root):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    while path != root.parent:
        path.chmod(0o700)
        path = path.parent


def run(config, now=None):
    source = folder(config, "workspace") / ".writer"
    if not source.is_dir():
        raise Problem(f"no records at {source}")
    target = folder(config, "backup_dir")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = time.strftime(STAMP, time.gmtime(now))
    partial = target / f".{name}.partial"
    shutil.rmtree(partial, ignore_errors=True)
    try:
        private_folder(partial, partial)
        for path in sorted(source.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            copy = partial / ".writer" / path.relative_to(source)
            private_folder(copy.parent, partial)
            data = whole_lines(path) if path.suffix == ".jsonl" \
                else path.read_bytes()
            with open(os.open(copy, os.O_WRONLY | os.O_CREAT, 0o600),
                      "wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
        shutil.rmtree(target / name, ignore_errors=True)
        partial.rename(target / name)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    keep = max(1, int(config.get("keep", 30)))
    for old in made(config)[:-keep]:
        shutil.rmtree(old)
    return target / name


def state(config, now=None):
    """One line: how old the newest copy is against the chosen limit."""
    limit = float(config.get("max_loss_hours", 24))
    last = newest(config)
    if not last:
        return "backup: never made  OVERDUE"
    taken = time.strptime(last.name, STAMP)
    age = ((time.time() if now is None else now)
           - calendar.timegm(taken)) / 3600
    line = f"backup: {age:.1f} hours old, limit {limit:g}"
    if age > limit:
        line += "  OVERDUE"
    records = folder(config, "workspace")
    if records.exists() and records.stat().st_dev == last.stat().st_dev:
        line += "  (same disk as the records: copy it elsewhere)"
    return line


def units(config, command):
    """systemd user units that back up at least as often as the limit."""
    limit = float(config.get("max_loss_hours", 24))
    if limit >= 24:
        when = "*-*-* 02:00:00"
    elif limit >= 1:
        when = f"*-*-* 00/{int(limit)}:00:00"
    elif limit * 60 >= 1:
        when = f"*:0/{int(limit * 60)}"
    else:
        raise Problem("max_loss_hours must be at least a minute")
    return {
        "babb-backup.service": "[Unit]\nDescription=Copy babb records\n\n"
        f'[Service]\nType=oneshot\nExecStart="{command}" backup\n',
        "babb-backup.timer": "[Unit]\nDescription=Copy babb records in time\n\n"
        f"[Timer]\nOnCalendar={when}\nPersistent=true\n\n"
        "[Install]\nWantedBy=timers.target\n",
    }


def write_units(config, command, folder_):
    """Write them; switching them on is the operator's own step."""
    target = pathlib.Path(folder_).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in units(config, command).items():
        (target / name).write_text(text)
        written.append(target / name)
    return written
