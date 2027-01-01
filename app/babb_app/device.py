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
            fit(job["instruction"]),
            job["id"]]))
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


class Link:
    """One opening of the port. Opening restarts the device, so a proof given
    on it lasts as long as this does."""

    def __init__(self, port, wait=5):
        self.port, self.wait = port, wait

    def __enter__(self):
        self.fd = os.open(port_named(self.port),
                          os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        a = termios.tcgetattr(self.fd)
        a[0] = a[1] = a[3] = 0
        a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        a[4] = a[5] = termios.B115200
        termios.tcsetattr(self.fd, termios.TCSANOW, a)
        try:
            fcntl.ioctl(self.fd, termios.TIOCMBIC, struct.pack(
                "I", termios.TIOCM_DTR | termios.TIOCM_RTS))
        except OSError:
            pass  # not every serial line has these
        time.sleep(self.wait)  # let it start up again
        termios.tcflush(self.fd, termios.TCIFLUSH)
        self.held = b""
        return self

    def __exit__(self, *_):
        os.close(self.fd)

    def write(self, line):
        data = line.encode() + b"\n"
        deadline = time.time() + 10
        while data:
            try:
                data = data[os.write(self.fd, data):]
            except BlockingIOError:
                if time.time() > deadline:
                    raise Problem("the device is not taking what is sent")
                time.sleep(0.02)

    def line(self, deadline):
        while b"\n" not in self.held:
            if time.time() > deadline:
                raise Problem("the device did not answer")
            try:
                self.held += os.read(self.fd, 4096)
            except BlockingIOError:
                time.sleep(0.02)
        one, self.held = self.held.split(b"\n", 1)
        return one.decode(errors="replace").strip()

    def reply(self, *starts, limit=10):
        """The first line beginning one of `starts`, and those passed over."""
        deadline, before = time.time() + limit, []
        while True:
            one = self.line(deadline)
            if one.startswith(starts):
                return one, before
            before.append(one)

    def ask(self, line, start, limit=10):
        self.write(line)
        said, before = self.reply(start, "REFUSED", "JOIN FAILED",
                                  limit=limit)
        if not said.startswith(start):
            raise Problem(f"the device said: {said}")
        return said, before


def set_clock(link):
    now = time.time()
    offset = datetime.datetime.fromtimestamp(now).astimezone().utcoffset()
    link.ask("T%d %d" % (int(now), offset.total_seconds() // 60), "CLOCK")


def give_jobs(link, lines):
    for line in ["j0", *lines]:
        said, _ = link.ask(line, "JOBS ")
        if said == "JOBS REFUSED":
            raise Problem(f"the device refused: {line}")
    return int(said.split()[1])


def send(port, lines, wait=5):
    """Set the clock and replace the device's jobs. Opening the port restarts
    the device, and setting the clock adds an entry to its log."""
    with Link(port, wait) as link:
        set_clock(link)
        return give_jobs(link, lines)


def station_key():
    from sync.service import station_secret
    secret = station_secret()
    if secret is None:
        raise Problem("ASSEMBLE_STATION_KEY must name the station key file")
    return secret


def join(station, ident, person, port, wait=5):
    """Pair the device's key with a person and give it the station's key."""
    from core import identity
    public = identity.public_key_hex(station_key())
    with Link(port, wait) as link:
        key = link.ask("J", "JOIN 2 ")[0].split()[2]
        thing = next(t for t in views.things(station) if t["id"] == ident)
        if not thing.get("pairing"):  # a key is paired once: a retry keeps it
            result = station.act("records/pair", thing=ident, holder=person,
                                 public_key=key, after_sync="keep")
            if result["status"] != "accepted":
                raise Problem(f"not paired: {result.get('reason')}")
        link.ask(f"K {public} {ident}", "JOINED ")


def sync(station, ident, port, wait=5):
    """Prove who we are, take the signed records, give back a receipt for what
    is in the log, then give the jobs. Returns (records, jobs, not fitted)."""
    from core import identity
    from core.submit import canonical
    secret = station_key()
    with Link(port, wait) as link:
        hello = link.ask("H", "HELLO ")[0].split()
        if len(hello) < 3:
            raise Problem("this device has not joined: babb-app device join")
        if hello[1] != ident:
            raise Problem("that is a different device")
        link.ask("U " + identity.sign_record(
            secret, {"device": ident, "nonce": hello[2]}), "PROVEN")
        set_clock(link)
        taken, mark = 0, int(hello[3]) if len(hello) > 3 else 0
        while True:
            link.write("n")
            _, before = link.reply("END ", limit=30)
            records = []
            for line in before:
                if line.startswith("REC "):
                    _, signature, origin = line.split(" ", 2)
                    records.append({"origin": json.loads(origin),
                                    "signature": signature})
            if not records:
                break
            result = station.act("sync/receive", device=ident,
                                 records=records)
            receipt = result.get("receipt")
            if not receipt:
                raise Problem(f"the station did not take them: "
                              f"{result.get('reason', result['status'])}")
            said, _ = link.ask("V %s %s" % (
                receipt["signature"], canonical(receipt["body"]).decode()),
                "SENT ", limit=30)
            now = int(said.split()[1])
            taken += len(receipt["body"]["verified"])
            if now == mark:
                refused = receipt["body"]["refused"]
                raise Problem(f"the station refused a record: {refused[:1]}")
            mark = now
        lines, left = job_lines(station, ident)
        return taken, give_jobs(link, lines), left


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
