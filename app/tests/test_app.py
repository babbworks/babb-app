import datetime
"""The operator screens against the real Stream Writer, demo data only."""
import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import time
import tty
import unittest
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
ASSEMBLE = os.environ.get("ASSEMBLE_REPO")
STREAM = os.environ.get("STREAM_REPO")

from babb_app import backup, cli, station, views, web  # noqa: E402


@unittest.skipUnless(ASSEMBLE and STREAM, "needs ASSEMBLE_REPO, STREAM_REPO")
class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(pathlib.Path(ASSEMBLE) / "provider/tests"))
        import support
        cls.w = support.RealWriter(pathlib.Path(STREAM)).start()
        cls.dir = tempfile.TemporaryDirectory()
        key = pathlib.Path(cls.dir.name) / "owner.key"
        key.write_bytes(support.OWNER_SEED)
        key.chmod(0o600)
        token = pathlib.Path(cls.dir.name) / "token"
        token.write_text(cls.w.token)
        cls.config = {"assemble": ASSEMBLE, "stream": STREAM,
                      "url": f"http://127.0.0.1:{cls.w.port}",
                      "token_file": str(token), "key_file": str(key),
                      "owner": "morgen", "home": cls.dir.name + "/station"}

    @classmethod
    def tearDownClass(cls):
        cls.w.stop()
        cls.dir.cleanup()

    def setUp(self):
        board = "app-" + str(abs(hash(self.id())))[:8]
        self.assertEqual(self.w.call("/api/writer/provision", {
            "board": board, "owner": "morgen"})["status"], "accepted")
        self.config = {**type(self).config, "board": board}
        self.station = station.Station(self.config)
        path = pathlib.Path(self.dir.name) / f"{board}.json"
        path.write_text(json.dumps(self.config))
        os.environ["BABB_CONFIG"] = str(path)
        self.addCleanup(os.environ.pop, "BABB_CONFIG", None)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(args))
        return code, out.getvalue()

    def add(self, kind, name):
        code, out = self.run_cli("add", kind, name)
        self.assertEqual(code, 0, out)
        return out.split()[-1]

    def test_inventory_profiles_and_devices_from_the_command_line(self):
        ada = self.add("person", "Ada")
        crew = self.add("profile", "Field crew")
        tqt = self.add("device", "tqt")
        self.assertEqual(self.run_cli("include", "Field crew", "Ada")[0], 0)
        self.assertEqual(self.run_cli("pair", "tqt", "Ada", "ab" * 32)[0], 0)
        _, inventory = self.run_cli("inventory")
        self.assertIn("person", inventory)
        self.assertIn("Ada", inventory)
        self.assertIn("Field crew: Ada", self.run_cli("profiles")[1])
        self.assertIn("tqt: held by Ada", self.run_cli("devices")[1])
        self.assertEqual({ada, crew, tqt},
                         {t["id"] for t in views.things(self.station)})

    def test_participants_are_named_included_and_routed_to(self):
        for kind, name in (("person", "Ada"), ("customer", "Orchard Cafe"),
                           ("place", "Yard"), ("device", "tqt"),
                           ("agent", "helper"), ("outside", "Partner")):
            self.add(kind, name)
        self.run_cli("pair", "tqt", "Ada", "cd" * 32)
        self.assertEqual(self.run_cli("enroll", "tqt",
                                      "--detail", "names")[0], 0)
        self.assertEqual(self.run_cli("enroll", "helper")[0], 1)
        self.assertEqual(self.run_cli("enroll", "helper", "--inside")[0], 0)
        self.assertEqual(self.run_cli("enroll", "Partner", "--outside")[0], 0)
        _, listed = self.run_cli("participants")
        tqt = views.find(views.things(self.station), "tqt")["id"]
        self.assertIn(views.code_of(tqt), listed)
        self.assertIn("outside", listed)
        self.run_cli("assign", "Fix the gate", "--to", "Ada", "--for",
                     "Orchard Cafe", "--at", "Yard", "--due", "2026-12-31")
        self.assertEqual(self.run_cli("rule-add", "job", "assignee")[0], 0)
        self.assertIn("job -> assignee", self.run_cli("rules")[1])
        self.assertEqual(self.run_cli("route-all")[0], 0)
        _, routing = self.run_cli("routing")
        self.assertIn("routed", routing)
        self.assertIn("tqt", routing)
        code, out = self.run_cli("route", "note", "Demo note", "Partner")
        self.assertEqual(code, 1, out)
        self.assertIn("public", out)
        self.assertEqual(self.run_cli("route", "note", "Demo note",
                                      "helper")[0], 0)
        _, screen = self.run_cli("send", "tqt", "2026-12-31", "2026-12-31")
        self.assertNotIn("Fix the gate", screen)  # names, not the text
        self.assertIn("sent", self.run_cli("routing")[1])
        route = next(r for r in views.routing(self.station)["routes"]
                     if r["to"] == tqt)["id"]
        self.assertEqual(self.run_cli("answer", route[7:19], "accepted")[0], 0)
        self.assertIn("accepted", self.run_cli("routing")[1])
        self.assertEqual(self.run_cli("unenroll", "tqt")[0], 0)
        self.assertEqual(self.run_cli("route", "note", "Again", "tqt")[0], 1)
        self.assertEqual(self.run_cli("rule-clear"), (0, "accepted\n"))

    def test_things_are_looked_up_renamed_and_merged(self):
        yard = self.add("place", "Yard")
        other = self.add("place", "Back yard")
        code = views.code_of(yard)
        _, shown = self.run_cli("show", code)
        self.assertIn("Yard", shown)
        self.assertIn(code, shown)
        self.assertEqual(self.run_cli("rename", code, "North yard")[0], 0)
        self.assertEqual(self.run_cli("alias", "North yard", "Top")[0], 0)
        self.assertIn("Top", self.run_cli("show", "North yard")[1])
        status, out = self.run_cli("same", "Back yard", "North yard")
        self.assertEqual(status, 0, out)
        self.assertNotIn("Back yard  ", self.run_cli("inventory")[1])
        self.assertEqual(self.run_cli("unsame", out.split()[-1])[0], 0)
        self.assertIn("Back yard  ", self.run_cli("inventory")[1])
        listed = json.loads(self.run_cli("--json", "inventory")[1])
        self.assertEqual({yard, other}, {t["id"] for t in listed["items"]})

    def test_the_rules_of_work_are_set_and_reported(self):
        for kind, name in (("person", "Ada"), ("customer", "Orchard Cafe"),
                           ("place", "Yard")):
            self.add(kind, name)
        self.assertEqual(self.run_cli("review-rule", "required")[0], 0)
        code, out = self.run_cli("delegate", "Ada", "assign")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.run_cli("undelegate", out.split()[-1])[0], 0)
        code, out = self.run_cli(
            "schedule", "Water plants", "--to", "Ada", "--for",
            "Orchard Cafe", "--at", "Yard", "--every", "day",
            "--start", "2026-12-29")
        self.assertEqual(code, 0, out)
        code, out = self.run_cli("generate", out.split()[-1], "2026-12-29",
                                 "2026-12-31")
        self.assertEqual(code, 0, out)
        jobs = views.jobs(self.station)
        self.assertEqual(len(jobs), 3, jobs)
        self.assertEqual(
            self.run_cli("ack", jobs[0]["id"][7:19])[0], 0)
        code, out = self.run_cli("report", "2026-12-29", "2026-12-31")
        self.assertEqual(code, 0, out)
        self.assertIn("Water plants", out)

    def test_every_operation_can_be_reached(self):
        self.add("place", "Yard")
        code, out = self.run_cli("op", "records/list", "kind=place")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["items"][0]["name"], "Yard")
        code, out = self.run_cli("op", "jobs/rule", "review=required")
        self.assertEqual(code, 0, out)
        code, out = self.run_cli("op", "money/currency", "code:=12")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.run_cli("op", "writer/submit", "x=1")[0], 1)

    def test_a_participant_reads_and_answers_its_own_list(self):
        self.add("agent", "helper")
        self.run_cli("enroll", "helper", "--inside")
        self.run_cli("route", "note", "Count the stock", "helper")
        code, out = self.run_cli("mine", "helper")
        self.assertEqual(code, 0, out)
        self.assertIn("Count the stock", out)
        route = views.routing(self.station)["routes"][0]["id"][7:19]
        self.assertEqual(self.run_cli("answer", route, "received",
                                      "--as", "helper")[0], 0)
        row, = views.routing(self.station)["routes"]
        self.assertEqual((row["state"], row["on_behalf"]), ("received", False))

    def fake_device(self):
        """A pseudo-terminal that answers job lines as the firmware does."""
        master, slave = os.openpty()
        tty.setraw(slave)
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        got = []

        def answer():
            held, kept = b"", 0
            while True:
                try:
                    held += os.read(master, 4096)
                except OSError:
                    return
                while b"\n" in held:
                    line, held = held.split(b"\n", 1)
                    got.append(line.decode())
                    if line.startswith(b"T"):
                        os.write(master, b"CLOCK\r\n")
                    if line.startswith(b"j"):
                        kept = 0 if line == b"j0" else kept + 1
                        os.write(master, b"JOBS %d\r\n" % kept)
        threading.Thread(target=answer, daemon=True).start()
        return os.ttyname(slave), got

    def test_the_small_device_gets_its_work_and_gives_back_time(self):
        ada = self.add("person", "Ada")
        self.add("device", "Pocket")
        self.add("customer", "Orchard Cafe")
        self.add("place", "Yard")
        self.assertEqual(self.run_cli("pair", "Pocket", "Ada", "ab" * 32)[0], 0)
        code, out = self.run_cli(
            "assign", "Water | the\rj0\x1b plants and then every one of the beds",
            "--to", "Ada", "--for", "Orchard Cafe", "--at", "Yard",
            "--due", "2026-12-31")
        self.assertEqual(code, 0, out)
        port, got = self.fake_device()
        code, out = self.run_cli("device", "send", "Pocket", "--port", port,
                                 "--wait", "0")
        self.assertEqual(code, 0, out)
        self.assertIn("1 job", out)
        self.assertTrue(got[0].startswith("T"), got)
        self.assertEqual(got[1], "j0")
        day, start, end, meet, met_at, customer, place, what, job = \
            got[2][1:].split("|")
        # the job's own id travels out, so time can come back against it
        self.assertEqual(job, self.station.read("jobs/list")["items"][0]["id"])
        self.assertEqual((day, customer, place), ("20818", "Orchard Cafe",
                                                  "Yard"))
        self.assertLessEqual(len(what), 40)
        self.assertTrue(what.startswith("Water / the j0  plants"), what)
        self.assertNotIn("j0", got[3:])

        def record(key, start, end, **more):
            return {"key": key, "kind": "work", "open": 0, "start": start,
                    "end": end, **more}
        hour = 3600 * 1000
        at = 1798619400000  # UTC milliseconds, as babb-pi gives them
        records = [record(1, at, at + 2 * hour), record(2, at, at + 1500),
                   record(3, at, None, open=1)]
        path = pathlib.Path(self.dir.name, "records.json")
        path.write_text(json.dumps(records))
        self.assertEqual(self.run_cli("review-rule", "auto")[0], 0)
        for _ in range(2):  # a second import adds nothing
            code, out = self.run_cli("device", "time", "Pocket", str(path))
            self.assertEqual(code, 0, out)
        mine = [r for r in self.station.read("jobs/reports")["items"]
                if r.get("kind") == "time"]
        self.assertEqual(len(mine), 1, mine)
        self.assertIn("Pocket", mine[0]["text"])
        local = datetime.datetime.fromtimestamp(at / 1000)
        self.assertIn(local.strftime("%Y-%m-%dT%H:%M"), json.dumps(mine[0]))
        # the device has not signed it, so it waits for the owner's review
        self.assertIn("Pocket", self.run_cli("incoming")[1])
        self.assertEqual(self.run_cli("device", "time", "Ada", str(path))[0],
                         1)

    def test_questions_are_kept_worded_grouped_and_sent(self):
        def said(*args):
            code, out = self.run_cli("--json", *args)
            self.assertEqual(code, 0, out)
            return json.loads(out)
        who = said("question", "add", "Who", "is", "the", "customer?")
        day = said("question", "add", "When?", "--answer", "choice",
                   "--choice", "Friday", "--choice", "Monday")
        code = views.code_of(who["question"])
        said("question", "answer", code, "thing", "--thing-kind", "customer")
        new = said("question", "revise", code, "Who is it for?")
        listed = said("question", "list")["items"]
        self.assertEqual({q["text"] for q in listed},
                         {"Who is it for?", "When?"})
        self.assertEqual(listed[0]["code"], views.code_of(listed[0]["id"]))
        said("question", "group", "The basics", views.code_of(new["question"]),
             views.code_of(day["question"]))
        self.assertIn("The basics", self.run_cli("question", "groups")[1])
        self.assertEqual(said("question", "duplicates")["items"], [])
        self.assertIn("Who is it for?", self.run_cli("question", "list")[1])
        said("question", "retire", views.code_of(day["question"]), "unused")
        ops = {o["operation"]: o for o in said("ops")["items"]}
        self.assertEqual(ops["bank/add"]["required"], ["text"])
        status, out = self.run_cli("op", "bank/list")
        self.assertEqual(status, 0, out)

    def test_child_boards_are_made_listed_and_switched_between(self):
        root = self.config["board"]
        here, away = root + "-a", root + "-b"
        for args in ((here,), (away, "--own-log")):
            code, out = self.run_cli("board", "add", *args)
            self.assertEqual(code, 0, out)
        code, out = self.run_cli("board", "list")
        self.assertIn(f"* {root}", out)
        self.assertIn(f"    {here}", out)
        self.assertEqual(self.run_cli("board", "use", here)[0], 0)
        self.assertIn(f"*   {here}", self.run_cli("board", "list")[1])
        code, out = self.run_cli("question", "add", "Asked", "here?")
        self.assertIn(here, out)
        self.assertNotIn("Asked here?", self.run_cli(
            "--at", away, "question", "list")[1])
        self.assertIn("Asked here?", self.run_cli("question", "list")[1])
        self.run_cli("--at", away, "question", "add", "Asked", "away?")
        self.assertNotIn("away?", self.run_cli("question", "list")[1])
        code, out = self.run_cli("board", "use", "nowhere")
        self.assertEqual(code, 1, out)

    def signing_device(self):
        """Answers as the joined firmware does, signing with a real key."""
        from core import identity
        from core.submit import canonical, tagged_digest
        master, slave = os.openpty()
        tty.setraw(slave)
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        state = {"secret": os.urandom(32), "station": None, "self": None,
                 "proven": False, "sent": 0, "jobs": [], "records": []}

        def say(line):
            os.write(master, line.encode() + b"\r\n")

        def pending():
            return [(k, o) for k, o in state["records"] if k > state["sent"]]

        def take(line):
            cmd, rest = line[0], line[1:].strip()
            if cmd == "J":
                return say("REFUSED J already joined" if state["self"] else
                           "JOIN 2 " + identity.public_key_hex(state["secret"]))
            if cmd == "K":
                state["station"], state["self"] = rest.split()
                return say("JOINED " + state["self"])
            if cmd == "H":
                return say(f"HELLO {state['self']} abcd {state['sent']}"
                           if state["self"] else "HELLO -")
            if cmd == "U":
                state["proven"] = identity.verify_record(
                    state["station"],
                    {"device": state["self"], "nonce": "abcd"}, rest)
                return say("PROVEN" if state["proven"]
                           else "REFUSED U bad signature")
            if not state["proven"] and cmd in "Tjn":
                return say(f"REFUSED {cmd} station not proven")
            if cmd == "T":
                return say("CLOCK")
            if cmd == "j":
                if rest == "0":
                    state["jobs"] = []
                else:
                    state["jobs"].append(rest)
                return say(f"JOBS {len(state['jobs'])}")
            if cmd == "n":
                for _, origin in pending()[:2]:  # two at a time
                    say(f"REC {identity.sign_record(state['secret'], origin)} "
                        + canonical(origin).decode())
                return say(f"END {len(pending()[:2])}")
            if cmd == "V":
                signature, text = rest.split(" ", 1)
                body = json.loads(text)
                assert identity.verify_record(state["station"], body,
                                              signature)
                for key, origin in pending():
                    if tagged_digest(canonical(origin)) not in body["verified"]:
                        break
                    state["sent"] = key
                return say(f"SENT {state['sent']}")

        def answer():
            held = b""
            while True:
                try:
                    held += os.read(master, 8192)
                except OSError:
                    return
                while b"\n" in held:
                    line, held = held.split(b"\n", 1)
                    take(line.decode())

        threading.Thread(target=answer, daemon=True).start()
        return os.ttyname(slave), state

    def test_a_joined_device_syncs_signed_time_that_counts(self):
        self.add("person", "Ada")
        ident = self.add("device", "Pocket")
        self.add("customer", "Orchard Cafe")
        self.add("place", "Yard")
        self.assertEqual(self.run_cli("review-rule", "auto")[0], 0)
        os.makedirs(os.path.dirname(os.environ["ASSEMBLE_STATION_KEY"]),
                    exist_ok=True)  # `babb-app init` makes this folder
        port, state = self.signing_device()
        code, out = self.run_cli("device", "join", "Pocket", "Ada",
                                 "--port", port, "--wait", "0")
        self.assertEqual(code, 0, out)
        item = self.station.read("records/get", thing=ident)["item"]
        self.assertEqual(state["self"], item["id"])
        self.assertEqual(self.run_cli(
            "assign", "Water the beds", "--to", "Ada", "--for",
            "Orchard Cafe", "--at", "Yard", "--due", "2026-12-31")[0], 0)
        for key, hour in ((5, "07"), (9, "09"), (12, "11")):
            state["records"].append((key, {
                "action": "report", "counter": key, "device": state["self"],
                "end": f"2026-12-30T{hour}:45", "kind": "time",
                "start": f"2026-12-30T{hour}:00", "text": "work on T-QT"}))

        def times():
            return [r for r in self.station.read("jobs/reports")["items"]
                    if r.get("kind") == "time"]
        for again in (False, True):  # a second sync writes nothing new
            code, out = self.run_cli("device", "sync", "Pocket",
                                     "--port", port, "--wait", "0")
            self.assertEqual(code, 0, out)
            self.assertIn("nothing to send" if again else "3 records", out)
            self.assertEqual(len(times()), 3, times())
            self.assertEqual(state["sent"], 12)
            self.assertEqual(len(state["jobs"]), 1, state["jobs"])
        # signed by the holder's device: it needs no review
        self.assertNotIn("work on T-QT", self.run_cli("incoming")[1])

    def test_a_job_goes_out_and_its_report_is_reviewed(self):
        for kind, name in (("person", "Ada"), ("customer", "Orchard Cafe"),
                           ("place", "Yard"), ("device", "tqt")):
            self.add(kind, name)
        self.run_cli("pair", "tqt", "Ada", "cd" * 32)
        code, out = self.run_cli("assign", "Fix the gate", "--to", "Ada",
                                 "--for", "Orchard Cafe", "--at", "Yard",
                                 "--due", "2026-12-31")
        self.assertEqual(code, 0, out)
        self.assertIn("Fix the gate", self.run_cli("jobs")[1])
        _, screen = self.run_cli("send", "tqt", "2026-12-31", "2026-12-31")
        self.assertIn("| Fix the gate", screen)
        job = views.jobs(self.station)[0]["id"]
        r = self.station.act("jobs/report", job=job, kind="done", text="Fixed")
        self.assertEqual(r["status"], "accepted", r)
        _, waiting = self.run_cli("incoming")
        self.assertIn("Fixed", waiting)
        report = r["act"]["act_digest"]
        self.assertEqual(self.run_cli("accept", report[7:19])[0], 0)
        self.assertEqual(views.jobs(self.station)[0]["status"], "done")

    def test_a_screen_is_set_up_and_previewed(self):
        for kind, name in (("person", "Ada"), ("customer", "Orchard Cafe"),
                           ("place", "Yard"), ("device", "tqt")):
            self.add(kind, name)
        self.run_cli("pair", "tqt", "Ada", "ef" * 32)
        self.run_cli("assign", "Fix the gate", "--to", "Ada", "--for",
                     "Orchard Cafe", "--at", "Yard", "--due", "2026-12-31")
        self.assertEqual(self.run_cli(
            "screen", "20", "2", "--show", "customer,instruction",
            "--device", "tqt")[0], 0)
        before = len(self.w.log(self.config["board"]))
        _, shown = self.run_cli("preview", "tqt", "2026-12-31", "2026-12-31")
        self.assertIn("| Orchard Cafe         |\n| Fix the gate         |",
                      shown)
        _, tried = self.run_cli("preview", "tqt", "2026-12-31", "2026-12-31",
                                "--width", "40", "--height", "1")
        self.assertIn("(cut off)", tried)
        self.assertEqual(len(self.w.log(self.config["board"])), before)
        self.assertEqual(self.run_cli("screen", "4", "2")[0], 1)

    def test_time_is_entered_accepted_and_totalled_for_the_period(self):
        self.add("customer", "Orchard Cafe")
        self.add("device", "tqt")
        self.assertEqual(self.run_cli("period", "--start", "sunday")[0], 0)
        code, out = self.run_cli(
            "time", "2026-12-28T09:00", "2026-12-28T10:30", "mowing",
            "--for", "Orchard Cafe")
        self.assertEqual(code, 0, out)
        self.assertIn("1:30 waiting", self.run_cli("hours", "2026-12-30")[1])
        report = views.incoming(self.station)["reports"][0]["id"]
        self.run_cli("accept", report[7:19])
        _, out = self.run_cli("hours", "2026-12-30")
        self.assertIn("2026-12-27 to 2027-01-02: 1:30", out)
        self.assertIn("Orchard Cafe 1:30", out)
        self.assertEqual(self.run_cli(
            "period", "--days", "3", "--from", "2026-12-28",
            "--device", "tqt")[0], 0)
        _, out = self.run_cli("hours", "2026-12-30", "--device", "tqt")
        self.assertIn("2026-12-28 to 2026-12-30: 0:00", out)

    def test_time_entered_for_another_is_reconciled_as_a_or_b(self):
        for name in ("Lead", "Ada"):
            self.add("person", name)
        self.add("profile", "Crew A")
        for name in ("Lead", "Ada"):
            self.assertEqual(self.run_cli("include", "Crew A", name)[0], 0)
        self.assertEqual(self.run_cli("review-rule", "auto")[0], 0)
        self.assertEqual(self.run_cli(
            "delegate", "Lead", "enter", "--group", "Crew A")[0], 0)
        code, out = self.run_cli(
            "time", "2026-12-30T07:00", "2026-12-30T12:00", "beds",
            "--person", "Ada", "--by", "Lead")
        self.assertEqual(code, 0, out)
        self.assertIn("no clashes", self.run_cli("clashes")[1])
        self.assertEqual(self.run_cli(
            "time", "2026-12-30T07:20", "2026-12-30T12:00", "beds",
            "--person", "Ada", "--by", "Ada")[0], 0)
        _, out = self.run_cli("clashes")
        self.assertIn("1  Ada", out)
        self.assertIn("A  07:00 to 12:00  entered by Lead", out)
        self.assertIn("B  07:20 to 12:00  their own  (counts for now)", out)
        self.assertIn("4:40", self.run_cli("hours", "2026-12-30")[1])
        # the one not counting is a clash to settle, not a thing to review
        self.assertEqual(views.incoming(self.station)["reports"], [])
        self.assertEqual(self.run_cli("choose", "1", "a")[0], 0)
        self.assertIn("no clashes", self.run_cli("clashes")[1])
        self.assertIn("5:00", self.run_cli("hours", "2026-12-30")[1])
        self.assertEqual(self.run_cli("choose", "1", "a")[0], 1)

    def test_money_is_entered_by_phrase_and_read_as_a_journal(self):
        self.add("customer", "Orchard Cafe")
        self.assertEqual(self.run_cli("currency", "CAD")[0], 0)
        _, found = self.run_cli("phrases", "used up from")
        self.assertIn("X01-U", found)
        code, out = self.run_cli(
            "enter", "X05-U", "100", "mowing", "--party", "Orchard Cafe",
            "--on", "2026-12-29", "--second", "Bank")
        self.assertEqual(code, 0, out)
        self.run_cli("enter", "X01-U", "12.5", "seed", "--on", "2026-12-30",
                     "--second", "Bank")
        _, journal = self.run_cli("journal")
        self.assertIn("2026-12-30 Operating expense  12.50 /  Asset:Bank  seed",
                      journal)
        self.assertIn("Asset:Bank 87.50 CAD", journal)
        entry = self.station.read("money/journal")["entries"][-1]["id"]
        self.assertEqual(self.run_cli("reverse", entry[7:19], "wrong")[0], 0)
        self.assertIn("Asset:Bank 100.00 CAD", self.run_cli("journal")[1])
        for bad in ("12.345", "1e3", "abc", "0"):
            self.assertEqual(self.run_cli("enter", "X01-U", bad, "x")[0], 1,
                             bad)

    def test_the_station_signs_what_it_writes_and_retries_stay_safe(self):
        board = self.config["board"]
        ask = dict(kind="place", name="Yard", request_key="once")
        first = self.station.act("records/create", **ask)
        self.assertEqual(first["status"], "accepted", first)
        self.assertEqual(first["act"]["authentication"]["status"], "verified",
                         first["act"]["authentication"])
        self.assertIn("identity", self.w.log(board)[-1]["envelope"])
        n = len(self.w.log(board))
        time.sleep(1.1)  # a later claim for the same request
        again = self.station.act("records/create", **ask)
        self.assertEqual(again["status"], "accepted", again)
        self.assertEqual(again["thing"], first["thing"])
        other = self.station.act("records/create", **{**ask, "name": "Depot"})
        self.assertEqual(other["status"], "refused", other)
        self.assertEqual(len(self.w.log(board)), n)

    def test_a_restored_copy_reads_back_the_same_money(self):
        self.run_cli("currency", "CAD")
        self.run_cli("enter", "X05-U", "7", "mowing", "--on", "2026-12-29")
        before = self.station.read("money/journal")["entries"]
        made = backup.run({"workspace": str(self.w.workspace),
                           "backup_dir": str(pathlib.Path(self.dir.name)
                                             / "safe")})
        import support
        # large text is held outside the log; the copy must carry it too
        kept = self.w.call("/api/writer/cas/put", {"text": "long words" * 300})
        made = backup.run({"workspace": str(self.w.workspace),
                           "backup_dir": str(pathlib.Path(self.dir.name)
                                             / "safe2")})
        self.assertEqual(
            (made / ".writer/cas" / kept["digest"][7:]).read_text(),
            "long words" * 300)
        again = support.RealWriter(pathlib.Path(STREAM))
        shutil.copytree(made / ".writer", again.workspace / ".writer")
        self.addCleanup(again.cleanup)
        again.start()
        token = pathlib.Path(self.dir.name) / "token2"
        token.write_text(again.token)
        restored = station.Station({
            **self.config, "url": f"http://127.0.0.1:{again.port}",
            "token_file": str(token)})
        self.assertEqual(restored.read("money/journal")["entries"], before)

    def test_a_refusal_is_reported_and_changes_nothing(self):
        n = len(self.w.log(self.config["board"]))
        code, out = self.run_cli("add", "spaceship", "Nope")
        self.assertEqual(code, 1)
        self.assertIn("refused", out)
        self.assertEqual(self.run_cli("include", "nobody", "nothing")[0], 1)
        self.assertEqual(len(self.w.log(self.config["board"])), n)


class Backup(unittest.TestCase):
    """Copying the Writer's records, without a Writer."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.records = self.root / "work/.writer/demo"
        self.records.mkdir(parents=True)
        (self.records / "log.jsonl").write_text('{"a":1}\n{"b":2}\n')
        self.config = {"workspace": str(self.root / "work"),
                       "backup_dir": str(self.root / "safe")}

    def test_a_copy_is_whole_lines_only_and_private(self):
        with open(self.records / "log.jsonl", "a") as log:
            log.write('{"half')
        made = backup.run(self.config, now=1000)
        copy = made / ".writer/demo/log.jsonl"
        self.assertEqual(copy.read_text(), '{"a":1}\n{"b":2}\n')
        self.assertEqual(copy.stat().st_mode & 0o777, 0o600)
        self.assertEqual(made.stat().st_mode & 0o777, 0o700)

    def test_a_damaged_record_is_not_called_a_backup(self):
        (self.records / "log.jsonl").write_text('{"a":1}\nnonsense\n{}\n')
        with self.assertRaises(station.Problem):
            backup.run(self.config, now=1000)
        self.assertIsNone(backup.newest(self.config))

    def test_old_copies_are_dropped_and_others_left(self):
        (self.root / "safe").mkdir()
        (self.root / "safe/keep-me").mkdir()
        for hour in range(5):
            backup.run({**self.config, "keep": 3}, now=hour * 3600)
        names = sorted(p.name for p in (self.root / "safe").iterdir())
        self.assertEqual(len(names), 4, names)
        self.assertIn("keep-me", names)

    def test_the_timer_runs_at_least_as_often_as_the_limit(self):
        for limit, when in ((24, "*-*-* 02:00:00"), (72, "*-*-* 02:00:00"),
                            (6, "*-*-* 00/6:00:00"), (0.5, "*:0/30")):
            units = backup.units({"max_loss_hours": limit}, "/x/babb-app")
            self.assertIn(f"OnCalendar={when}\n", units["babb-backup.timer"])
            self.assertIn("Persistent=true", units["babb-backup.timer"])
            self.assertIn('ExecStart="/x/babb-app" backup\n',
                          units["babb-backup.service"])
        for limit in (0, -1, 0.001):
            with self.assertRaises(station.Problem):
                backup.units({"max_loss_hours": limit}, "/x/babb-app")

    def test_writing_the_timer_enables_nothing(self):
        out = self.root / "units"
        written = backup.write_units(self.config, "/x/babb-app", out)
        self.assertEqual(sorted(p.name for p in written),
                         ["babb-backup.service", "babb-backup.timer"])
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["babb-backup.service", "babb-backup.timer"])

    def test_a_mistyped_setting_is_said_plainly(self):
        path = self.root / "config.json"
        for text in ('{"keep": "lots"', "[1]", json.dumps(
                {**self.config, "keep": "lots"})):
            path.write_text(text)
            os.environ["BABB_CONFIG"] = str(path)
            self.addCleanup(os.environ.pop, "BABB_CONFIG", None)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["backup"]), 1, text)
            self.assertIn("refused:", out.getvalue())

    def test_lateness_is_judged_by_the_chosen_limit(self):
        self.assertIn("never", backup.state(self.config, now=0))
        backup.run(self.config, now=1000)
        later = 1000 + 25 * 3600
        self.assertIn("OVERDUE", backup.state(self.config, now=later))
        self.assertNotIn("OVERDUE", backup.state(
            {**self.config, "max_loss_hours": 48}, now=later))
        self.assertIn("same disk", backup.state(self.config, now=1000))


class Web(unittest.TestCase):
    """The local page's gate, with a stand-in station."""

    class Fake:
        def __init__(self):
            self.done = []
            self.asked = []

        def act(self, route, /, **body):
            self.done.append((route, body))
            return {"status": "accepted"}

        def read(self, route, /, **body):
            self.asked.append((route, body))
            return {"status": "read", "items": []}

    def setUp(self):
        self.fake = self.Fake()
        self.server = web.make_server(self.fake, 0, "secret-token")
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def ask(self, path, body=None, token="secret-token", headers=None):
        head = {"Content-Type": "application/json", **(headers or {})}
        if token:
            head["X-Babb-Token"] = token
        data = None if body is None else json.dumps(body).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    self.base + path, data=data, headers=head)) as reply:
                return reply.status, reply.read(), reply.headers
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    def test_the_page_loads_but_data_needs_the_token(self):
        status, page, headers = self.ask("/", token=None)
        self.assertEqual(status, 200)
        self.assertIn(b"Inventory", page)
        self.assertNotIn(b"innerHTML", page)
        self.assertIn("default-src", headers["Content-Security-Policy"])
        for token in (None, "wrong"):
            self.assertEqual(self.ask("/api/inventory", token=token)[0], 401)
        self.assertEqual(self.ask("/api/inventory")[0], 200)

    def test_the_page_can_manage_participants_and_routing(self):
        status, page, _ = self.ask("/", token=None)
        self.assertIn(b"Participants", page)
        self.assertIn(b"Routing", page)
        for path in ("/api/participants", "/api/routing"):
            self.assertEqual(self.ask(path, token=None)[0], 401)
        self.assertEqual(self.ask("/api/participants")[0], 200)
        for route, body in (
                ("genero/include", {"thing": "t", "inside": False,
                                    "detail": "code", "max_items": 3}),
                ("genero/route", {"kind": "note", "text": "x", "to": "t",
                                  "public": True}),
                ("genero/run", {}),
                ("genero/ack", {"which": "r", "state": "accepted",
                                "on_behalf": True})):
            status, _, _ = self.ask("/api/act", {"route": route, **body})
            self.assertEqual(status, 200, route)
        self.assertEqual(self.ask("/api/act", {
            "route": "genero/sent", "route_id": "r"})[0], 400)

    def test_the_time_screen_can_read_hours_and_set_the_period(self):
        status, page, _ = self.ask("/", token=None)
        self.assertIn(b'"Time"', page)
        self.assertEqual(self.ask("/api/hours", token=None)[0], 401)
        self.assertEqual(self.ask("/api/hours")[0], 200)
        status, _, _ = self.ask("/api/act", {
            "route": "records/period", "days": 7, "anchor": "2026-12-27"})
        self.assertEqual((status, self.fake.done[0][0]),
                         (200, "records/period"))

    def test_the_page_offers_a_or_b_for_two_entries(self):
        _, page, _ = self.ask("/", token=None)
        self.assertIn(b"Keep A", page)
        self.assertIn(b"Keep B", page)
        self.assertEqual(self.ask("/api/clashes", token=None)[0], 401)
        self.assertEqual(self.ask("/api/clashes")[0], 200)
        self.assertEqual(self.ask("/api/act", {
            "route": "jobs/choose", "report": "a", "over": "b"})[0], 200)
        self.assertEqual(self.fake.done[-1][0], "jobs/choose")

    def test_the_money_screen_reads_and_writes_listed_things_only(self):
        _, page, _ = self.ask("/", token=None)
        self.assertIn(b'"Money"', page)
        self.assertEqual(self.ask("/api/money", token=None)[0], 401)
        for route in ("money/enter", "money/currency", "money/reverse"):
            self.assertEqual(self.ask("/api/act", {"route": route})[0], 200)

    def test_the_screen_setup_can_be_saved_and_previewed(self):
        status, _, _ = self.ask("/api/act", {
            "route": "records/screen", "width": 20, "height": 4})
        self.assertEqual(status, 200)
        query = "?device=abc&start=2026-12-31&end=2026-12-31&width=20&height=4"
        self.assertEqual(self.ask("/api/preview" + query, token=None)[0], 401)
        self.assertEqual(self.ask("/api/preview" + query)[0], 200)
        self.assertEqual(self.fake.asked[-1], ("sync/preview", {
            "device": "abc", "start": "2026-12-31", "end": "2026-12-31",
            "width": 20, "height": 4}))
        for bad in ("?board=x", "?width=wide", "?device=a&device=b"):
            self.assertEqual(self.ask("/api/preview" + bad)[0], 400)

    def test_the_browsers_icon_request_is_not_an_error(self):
        self.assertEqual(self.ask("/favicon.ico", token=None)[0], 204)

    def test_another_site_cannot_reach_or_write(self):
        self.assertEqual(self.ask("/api/inventory", headers={
            "Host": "evil.example"})[0], 403)
        body = {"route": "records/create", "kind": "place", "name": "Yard"}
        self.assertEqual(self.ask("/api/act", body, headers={
            "Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.ask("/api/act", body, token=None)[0], 401)
        self.assertEqual(self.fake.done, [])

    def test_only_listed_operations_and_fields_are_passed_on(self):
        for body in ({"route": "writer/provision", "board": "x"},
                     {"route": "records/create", "kind": "place",
                      "name": "Yard", "principal": "eve"},
                     {"route": "records/create", "board": "other"}, [1]):
            self.assertEqual(self.ask("/api/act", body)[0], 400)
        self.assertEqual(self.fake.done, [])
        status, _, _ = self.ask("/api/act", {
            "route": "records/create", "kind": "place", "name": "Yard"})
        self.assertEqual((status, self.fake.done[0][0]),
                         (200, "records/create"))


if __name__ == "__main__":
    unittest.main()
