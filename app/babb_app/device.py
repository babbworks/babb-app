"""The small device, over USB: its work goes out, its time comes back.

It speaks the device firmware's own serial lines: `T` sets the clock, `j0`
clears the jobs and `j<day>|start|end|meet|meet place|customer|place|what` adds
one. Time comes from `babb-pi records`, which reads the device's own log."""
import datetime
import fcntl
import glob
import json
import os
import struct
import termios
import time

from babb_app import views
from babb_app.station import Problem

PORTS = "/dev/serial/by-id/*Espressif*"  # never a bare tty: that may be a GPS
MAX_JOBS, FIELD, CUSTOMER = 16, 40, 24
DONE = ("accepted", "done", "closed", "cancelled")


def fit(text, limit=FIELD):
    """What the device's screen and line format can take."""
    plain = str(text or "").replace("|", "/").encode(
        "ascii", "replace").decode()
    # no control character may end a line early or reach the device
    return "".join(c if " " <= c <= "~" else " " for c in plain)[:limit]


def job_lines(station, device):
    """The open work of a device and of whoever holds it, soonest first."""
    things = views.things(station)
    names = {t["id"]: t["name"] for t in things}
    held_by = next((t.get("paired_to") for t in things
                    if t["id"] == device), None)
    mine = [j for j in views.jobs(station)
            if j["assignee"] in (device, held_by) and j["status"] not in DONE]
    today = datetime.date.today().isoformat()
    lines = []
    for job in sorted(mine, key=lambda j: j.get("due") or today)[:MAX_JOBS]:
        day = datetime.date.fromisoformat(job.get("due") or today)
        lines.append("j" + "|".join([
            str((day - datetime.date(1970, 1, 1)).days), "", "", "", "",
            fit(names.get(job.get("customer")) or "-", CUSTOMER),
            fit(names.get(job.get("place")) or "-"),
            fit(job["instruction"])]))
    return lines, len(mine) - len(lines)


def port_named(port):
    found = [port] if port else sorted(glob.glob(PORTS))
    if not found:
        raise Problem("no device found on USB")
    return found[0]


def read_line(fd, start, limit=10):
    """The first answer line beginning `start`; other chatter is passed over."""
    held, deadline = b"", time.time() + limit
    while time.time() < deadline:
        try:
            held += os.read(fd, 4096)
        except BlockingIOError:
            time.sleep(0.02)
        *whole, held = held.split(b"\n")
        for line in whole:
            if line.startswith(start):
                return line.decode(errors="replace").strip()
    raise Problem("the device did not answer")


def send(port, lines, wait=5):
    """Set the clock and replace the device's jobs. Opening the port restarts
    the device, and setting the clock adds an entry to its log."""
    fd = os.open(port_named(port), os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        a = termios.tcgetattr(fd)
        a[0] = a[1] = a[3] = 0
        a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        a[4] = a[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, a)
        try:
            fcntl.ioctl(fd, termios.TIOCMBIC, struct.pack(
                "I", termios.TIOCM_DTR | termios.TIOCM_RTS))
        except OSError:
            pass  # not every serial line has these
        time.sleep(wait)  # let it start up again
        termios.tcflush(fd, termios.TCIFLUSH)
        now = time.time()
        offset = datetime.datetime.fromtimestamp(now).astimezone().utcoffset()
        os.write(fd, b"T%d %d\n" % (int(now), offset.total_seconds() // 60))
        time.sleep(min(wait, 1))
        for line in ["j0", *lines]:
            os.write(fd, line.encode() + b"\n")
            said = read_line(fd, b"JOBS ")
            if said == "JOBS REFUSED":
                raise Problem(f"the device refused: {line}")
    finally:
        os.close(fd)
    return int(said.split()[1])


def stamp(ms):
    """Records are in UTC; the station writes this computer's local time."""
    return datetime.datetime.fromtimestamp(ms / 1000).strftime(
        "%Y-%m-%dT%H:%M")


def take_time(station, device, name, records):
    """Each finished record of a minute or more becomes one time report. The
    same record is never entered twice."""
    entered, problems = 0, []
    for one in records:
        start, end = one.get("start"), one.get("end")
        if one.get("open") or not start or not end or end - start < 60000:
            continue
        said = {"kind": "time", "start": stamp(start), "end": stamp(end),
                "text": f"{one.get('kind', 'work')} on {name}"}
        # it came from the device and the device did not sign it, so
        # Assemble holds it until the owner accepts it
        result = station.act(
            "jobs/report", **said,
            origin={"action": "report", "device": device,
                    "record": one["key"], **said},
            request_key=f"tqt-{device[7:19]}-{one['key']}-{start}")
        if result["status"] == "accepted":
            entered += 1
        else:
            problems.append(f"{stamp(start)}: {result.get('reason')}")
    return entered, problems


def read_records(source):
    try:
        found = json.load(source)
        assert isinstance(found, list)
    except (ValueError, AssertionError):
        raise Problem("expected the list that `babb-pi records` prints")
    return found
