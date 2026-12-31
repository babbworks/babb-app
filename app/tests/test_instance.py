"""A station made and started from nothing."""
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import types
import unittest
import urllib.request
from unittest import mock

APP = pathlib.Path(__file__).resolve().parent.parent
ASSEMBLE = os.environ.get("ASSEMBLE_REPO")
STREAM = os.environ.get("STREAM_REPO")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(ASSEMBLE and STREAM, "needs ASSEMBLE_REPO, STREAM_REPO")
class Instance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.home = self.root / "station"
        self.env = {"PATH": os.environ["PATH"], "HOME": temp.name,
                    "PYTHONPATH": str(APP),
                    "BABB_CONFIG": str(self.root / "config.json")}

    def run_app(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "babb_app", *args], env=self.env,
            capture_output=True, text=True, timeout=120)

    def init(self, *more):
        return self.run_app(
            "init", "--home", str(self.home), "--board", "demo",
            "--owner", "morgen", "--port", str(free_port()),
            "--assemble", ASSEMBLE, "--stream", STREAM, *more)

    def up(self):
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "babb_app", "up", "--web-port", "0"],
            env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True)
        self.addCleanup(self.stop, process)
        seen = []
        for line in process.stdout:
            seen.append(line)
            if line.startswith("http://127.0.0.1:"):
                return process
        self.fail("station did not start: " + "".join(seen))

    def stop(self, process):
        if process.poll() is None:
            process.terminate()
            process.wait(30)
        process.stdout.close()

    def test_init_makes_private_secrets_and_will_not_overwrite(self):
        done = self.init()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        secrets = self.home / "secrets"
        self.assertEqual(secrets.stat().st_mode & 0o777, 0o700)
        self.assertEqual((secrets / "owner.key").stat().st_mode & 0o777, 0o600)
        self.assertFalse((secrets / "writer.token").exists())
        key = (secrets / "owner.key").read_bytes()
        self.assertNotIn(key.hex(), done.stdout)
        config = json.loads((self.root / "config.json").read_text())
        self.assertEqual(config["board"], "demo")
        again = self.init()
        self.assertEqual(again.returncode, 1, again.stdout)
        self.assertIn("already", again.stdout)
        self.assertEqual((secrets / "owner.key").read_bytes(), key)

    def test_up_starts_everything_and_records_survive_a_restart(self):
        self.assertEqual(self.init().returncode, 0)
        process = self.up()
        done = self.run_app("add", "place", "Yard")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.stop(process)
        down = self.run_app("inventory")
        self.assertEqual(down.returncode, 1, down.stdout)
        self.assertIn("babb-app up", down.stdout)
        self.up()
        self.assertIn("Yard", self.run_app("inventory").stdout)
        self.assertIn("never made", self.run_app("status").stdout)
        self.assertEqual(self.run_app("backup").returncode, 0)

    def token(self):
        path = self.home / "secrets/writer.token"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        return path.read_text()

    def test_the_writers_port_does_not_hand_out_the_token(self):
        self.assertEqual(self.init().returncode, 0)
        self.up()
        url = json.loads((self.root / "config.json").read_text())["url"]
        with urllib.request.urlopen(url + "/", timeout=10) as reply:
            self.assertNotIn(self.token(), reply.read().decode())

    def test_the_token_lasts_one_run(self):
        self.assertEqual(self.init().returncode, 0)
        process = self.up()
        first = self.token()
        self.stop(process)
        self.assertFalse((self.home / "secrets/writer.token").exists())
        self.up()
        self.assertNotEqual(self.token(), first)

    def test_a_port_taken_after_the_check_is_sent_nothing(self):
        sys.path.insert(0, str(APP))
        from babb_app import instance
        from babb_app.station import Problem
        token = self.root / "writer.token"
        token.write_text("left by a run that crashed")
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            other.settimeout(0.5)
            station = types.SimpleNamespace(
                seed=b"0" * 32,
                claims=types.SimpleNamespace(
                    public_key_hex=lambda seed: "0" * 64),
                config={
                    "url": f"http://127.0.0.1:{other.getsockname()[1]}",
                    "stream": STREAM, "home": str(self.root), "owner": "me",
                    "workspace": str(self.root / "records"),
                    "token_file": str(token)})
            with mock.patch.object(instance, "check_free", lambda port: None,
                                   create=True):
                with self.assertRaises((Problem, OSError)):
                    with instance.writer(station):
                        pass
            with self.assertRaises(TimeoutError):
                other.accept()
        self.assertEqual(token.read_text(), "left by a run that crashed")

    def test_a_port_already_taken_is_said_not_shared(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            self.assertEqual(self.init().returncode, 0)
            path = self.root / "config.json"
            config = json.loads(path.read_text())
            config["url"] = f"http://127.0.0.1:{other.getsockname()[1]}"
            path.write_text(json.dumps(config))
            done = self.run_app("up", "--web-port", "0")
            self.assertEqual(done.returncode, 1, done.stdout)
            self.assertIn("in use", done.stdout)


if __name__ == "__main__":
    unittest.main()
