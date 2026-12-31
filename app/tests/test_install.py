"""Installing from named commits into a prefix, never linking a checkout."""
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


@unittest.skipUnless(ASSEMBLE and STREAM, "needs ASSEMBLE_REPO, STREAM_REPO")
class Install(unittest.TestCase):
    def test_the_installed_command_stands_apart_from_the_checkouts(self):
        with tempfile.TemporaryDirectory() as temp:
            prefix = pathlib.Path(temp)
            done = subprocess.run(
                [sys.executable, str(APP / "install.py"), "--prefix", temp,
                 "--assemble", ASSEMBLE, "--stream", STREAM],
                capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            home = prefix / "opt/babb-app/current"
            record = json.loads((home / "provenance.json").read_text())
            self.assertEqual(sorted(record["revisions"]),
                             ["assemble", "babb-app", "stream"])
            for path in home.resolve().rglob("*"):
                self.assertFalse(path.is_symlink(), path)
            command = prefix / "bin/babb-app"
            env = {"PATH": os.environ["PATH"], "HOME": temp,
                   "BABB_BACKUP_DIR": str(prefix / "safe"),
                   "BABB_WORKSPACE": temp}
            run = subprocess.run([str(command), "status"], env=env,
                                 capture_output=True, text=True, cwd=temp)
            self.assertIn("never made", run.stdout, run.stderr)
            # a folder someone else filled must not supply the code
            planted = prefix / "planted"
            (planted / "babb_app").mkdir(parents=True)
            for name in ("babb_app/__init__.py", "babb_app/__main__.py",
                         "calendar.py", "argparse.py"):
                (planted / name).write_text("print('PLANTED')\n")
            run = subprocess.run(
                [str(command), "status"], capture_output=True, text=True,
                cwd=planted, env={**env, "PYTHONPATH": str(planted)})
            self.assertNotIn("PLANTED", run.stdout + run.stderr)
            self.assertIn("never made", run.stdout, run.stderr)
            # without settings it asks for the writer's, from installed code
            run = subprocess.run([str(command), "inventory"], env=env,
                                 capture_output=True, text=True, cwd=temp)
            self.assertIn("set url", run.stdout, run.stderr)
            self.assertNotIn("assemble", run.stdout.split("(")[0])

    def test_an_installed_station_starts_and_takes_a_record(self):
        with tempfile.TemporaryDirectory() as temp:
            prefix = pathlib.Path(temp)
            subprocess.run(
                [sys.executable, str(APP / "install.py"), "--prefix", temp,
                 "--assemble", ASSEMBLE, "--stream", STREAM],
                capture_output=True, check=True)
            command = str(prefix / "bin/babb-app")
            env = {"PATH": os.environ["PATH"], "HOME": temp}
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = str(probe.getsockname()[1])
            made = subprocess.run(
                [command, "init", "--board", "demo", "--owner", "morgen",
                 "--port", port], env=env, cwd=temp, capture_output=True,
                text=True)
            self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
            running = subprocess.Popen(
                [command, "up", "--web-port", "0"], env=env, cwd=temp,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                first = running.stdout.readline()
                self.assertTrue(first.startswith("http://127.0.0.1:"),
                                first + (prefix / "babb-station/writer.log")
                                .read_text()[-600:]
                                if not first.startswith("http") else first)
                added = subprocess.run(
                    [command, "add", "place", "Yard"], env=env, cwd=temp,
                    capture_output=True, text=True)
                self.assertEqual(added.returncode, 0,
                                 added.stdout + added.stderr)
            finally:
                running.terminate()
                running.wait(30)
                running.stdout.close()


if __name__ == "__main__":
    unittest.main()
