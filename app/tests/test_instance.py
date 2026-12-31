"""A station made and started from nothing."""
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import unittest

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
        for name in ("owner.key", "writer.token"):
            self.assertEqual((secrets / name).stat().st_mode & 0o777, 0o600)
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
