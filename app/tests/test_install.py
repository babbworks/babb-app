"""Installing from named commits into a prefix, never linking a checkout."""
import json
import os
import pathlib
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


if __name__ == "__main__":
    unittest.main()
